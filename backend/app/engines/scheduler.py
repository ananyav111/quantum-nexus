"""Dependency-aware PQC migration scheduler.

Decision model (Mixed-Integer Linear Programme solved with HiGHS via scipy.optimize.milp):

  x[i,t] = 1 if migration package i is executed in month t (t = 1..T)

  minimise  sum_i sum_t x[i,t] * ( alpha*r_i*t + beta*cost_i + gamma*d_i(t) + delta*r_i*max(0, t - deadline_i) )
          + sum_i (1 - sum_t x[i,t]) * ( alpha*r_i*(T+U) + delta*r_i*max(0, T+U - deadline_i) )

  s.t.      sum_t x[i,t] <= 1                                   (each package migrated at most once)
            sum_i effort_i * x[i,t] <= capacity_t               (resource capacity, reduced in change-freeze months)
            sum_{s<=t} x[j,s] <= sum_{s<=t-1} x[i,s]  for all t (precedence: i strictly before j)

r_i is the risk carried by the package (supplier risk score apportioned to its open assets, boosted by
record-lifetime urgency), so alpha*r_i*t is residual risk accumulated while the package waits.
d_i(t) is a service-disruption proxy that is doubled inside change-freeze months (maintenance windows).

The comparison baseline is a first-come-first-served (FCFS) greedy schedule in supplier onboarding order.
This is classical optimisation; no quantum or quantum-inspired advantage is claimed.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from .defaults import SCHEDULER_DEFAULTS, merged

PKI_RELATIONS = {"issues_certificates_for", "supplies"}
KEX_RELATIONS = {"supplies", "provides_infrastructure_to", "hosts"}


@dataclass
class Package:
    key: str
    supplier_id: int
    supplier_name: str
    name: str
    usage_class: str
    asset_ids: list[int]
    effort: float
    cost: float
    risk: float
    disruption: float
    deadline: int | None
    depends_on: list[str] = field(default_factory=list)


def build_packages(snap, scores: dict, params: dict) -> list[Package]:
    hrs, rate, overhead = params["hours_per_asset"], params["hourly_cost"], params["testing_rollback_overhead"]
    cap_limit = params["monthly_capacity_hours"] * 0.9
    horizon = params["horizon_months"]
    packages: list[Package] = []
    for s in sorted(snap.suppliers.values(), key=lambda x: x.id):
        if not s.available:
            continue
        open_assets = [a for a in s.assets if a.open_vulnerability]
        if not open_assets:
            continue
        sc = scores[s.id]
        deadline = None
        if s.migration_target_date:
            months = math.ceil((s.migration_target_date - snap.now.date()).days / 30.4)
            deadline = max(1, months)
        complexity = 1.3 if s.category in ("identity_provider", "certificate_authority", "payment_gateway") else 1.0
        groups = {
            "key_establishment": [a for a in open_assets if a.usage in ("key_exchange", "encryption")],
            "signatures_pki": [a for a in open_assets if a.usage not in ("key_exchange", "encryption")],
        }
        for cls, assets in groups.items():
            if not assets:
                continue
            boost = 1 + sc.lifetime.urgency_factor if cls == "key_establishment" else 1.0
            risk_total = sc.risk_score * (len(assets) / len(open_assets)) * boost
            effort_total = len(assets) * hrs * (1 + overhead) * complexity
            chunks = max(1, math.ceil(effort_total / cap_limit))
            per = math.ceil(len(assets) / chunks)
            prev_key = None
            for c in range(chunks):
                ids = [a.id for a in assets[c * per : (c + 1) * per]]
                if not ids:
                    continue
                key = f"S{s.id}-{cls}" + (f"-p{c + 1}" if chunks > 1 else "")
                effort = len(ids) * hrs * (1 + overhead) * complexity
                label = "Key establishment → ML-KEM (hybrid)" if cls == "key_establishment" else "Signatures/PKI → ML-DSA"
                pk = Package(
                    key=key,
                    supplier_id=s.id,
                    supplier_name=s.name,
                    name=f"{s.name}: {label}" + (f" (part {c + 1}/{chunks})" if chunks > 1 else ""),
                    usage_class=cls,
                    asset_ids=ids,
                    effort=round(effort, 1),
                    cost=round(effort * rate, 0),
                    risk=round(risk_total * len(ids) / len(assets), 3),
                    disruption=round(s.criticality / 5 * (1.0 if s.internet_exposed else 0.6), 3),
                    deadline=min(deadline, horizon + 6) if deadline else None,
                )
                if prev_key:
                    pk.depends_on.append(prev_key)
                prev_key = key
                packages.append(pk)
    # Cross-supplier precedence from ecosystem edges (provider must migrate first)
    by_sup_cls: dict[tuple[int, str], list[Package]] = {}
    for p in packages:
        by_sup_cls.setdefault((p.supplier_id, p.usage_class), []).append(p)
    ent_to_sup = {s.entity_id: s.id for s in snap.suppliers.values() if s.entity_id}
    for e in snap.edges:
        src, tgt = ent_to_sup.get(e.source), ent_to_sup.get(e.target)
        if src is None or tgt is None or src == tgt:
            continue
        for cls, rels in (("signatures_pki", PKI_RELATIONS), ("key_establishment", KEX_RELATIONS)):
            if e.relationship_type in rels and (src, cls) in by_sup_cls and (tgt, cls) in by_sup_cls:
                last_src = by_sup_cls[(src, cls)][-1].key
                first_tgt = by_sup_cls[(tgt, cls)][0]
                if last_src not in first_tgt.depends_on:
                    first_tgt.depends_on.append(last_src)
    _break_cycles(packages)
    return packages


def _break_cycles(packages: list[Package]) -> None:
    idx = {p.key: p for p in packages}
    state: dict[str, int] = {}

    def visit(k: str):
        state[k] = 1
        p = idx[k]
        for d in list(p.depends_on):
            if d not in idx:
                p.depends_on.remove(d)
                continue
            if state.get(d) == 1:
                p.depends_on.remove(d)  # drop back-edge
            elif state.get(d) is None:
                visit(d)
        state[k] = 2

    for p in packages:
        if p.key not in state:
            visit(p.key)


def _capacities(params: dict) -> list[float]:
    T = params["horizon_months"]
    freeze = set(params.get("maintenance_freeze_months", []))
    return [params["monthly_capacity_hours"] * (params["freeze_capacity_factor"] if t in freeze else 1.0) for t in range(1, T + 1)]


def _coef(p: Package, t: int, params: dict) -> float:
    a, b, g, d = params["alpha_residual_risk"], params["beta_cost"], params["gamma_disruption"], params["delta_deadline"]
    freeze = set(params.get("maintenance_freeze_months", []))
    late = max(0, t - p.deadline) if p.deadline else 0
    return a * p.risk * t + b * p.cost + g * p.disruption * (2.0 if t in freeze else 1.0) + d * p.risk * late


def _unscheduled_cost(p: Package, params: dict) -> float:
    T = params["horizon_months"]
    U = T + 6
    late = max(0, U - p.deadline) if p.deadline else 0
    return params["alpha_residual_risk"] * p.risk * U + params["delta_deadline"] * p.risk * late


def evaluate(packages: list[Package], assignment: dict[str, int | None], params: dict) -> dict:
    T = params["horizon_months"]
    total_risk = sum(p.risk for p in packages) or 1.0
    exposure = 0.0
    misses = 0
    cost = 0.0
    disruption = 0.0
    curve = []
    for t in range(0, T + 1):
        reduced = sum(p.risk for p in packages if assignment.get(p.key) is not None and assignment[p.key] <= t)
        curve.append(round(100 * reduced / total_risk, 1))
    freeze = set(params.get("maintenance_freeze_months", []))
    for p in packages:
        t = assignment.get(p.key)
        done = t if t is not None else T + 6
        exposure += p.risk * done
        if p.deadline and done > p.deadline:
            misses += 1
        if t is not None:
            cost += p.cost
            disruption += p.disruption * (2.0 if t in freeze else 1.0)
    objective = sum(_coef(p, assignment[p.key], params) if assignment.get(p.key) else _unscheduled_cost(p, params) for p in packages)
    unscheduled = [p.key for p in packages if assignment.get(p.key) is None]
    return {
        "risk_exposure_months": round(exposure, 1),
        "deadline_misses": misses,
        "scheduled_cost": round(cost),
        "disruption_index": round(disruption, 2),
        "unscheduled_packages": len(unscheduled),
        "residual_risk_pct": round(100 * sum(p.risk for p in packages if p.key in unscheduled) / total_risk, 1),
        "risk_reduced_by_month": {str(m): curve[m] for m in (3, 6, 12, T) if m <= T},
        "curve": curve,
        "objective": round(objective, 2),
    }


def greedy_fcfs(packages: list[Package], params: dict) -> dict[str, int | None]:
    caps = _capacities(params)
    done_at: dict[str, int | None] = {p.key: None for p in packages}
    remaining = list(packages)  # onboarding order (supplier id), then package order
    for t, cap in enumerate(caps, start=1):
        used = 0.0
        for p in list(remaining):
            if all(done_at.get(d) is not None and done_at[d] < t for d in p.depends_on) and used + p.effort <= cap:
                done_at[p.key] = t
                used += p.effort
                remaining.remove(p)
    return done_at


def solve_milp(packages: list[Package], params: dict) -> tuple[dict[str, int | None], str, float | None]:
    T = params["horizon_months"]
    n = len(packages)
    if n == 0:
        return {}, "No open quantum-vulnerable packages", 0.0
    idx = {p.key: i for i, p in enumerate(packages)}
    nv = n * T

    def v(i: int, t: int) -> int:  # t 1-based
        return i * T + (t - 1)

    c = np.zeros(nv)
    for i, p in enumerate(packages):
        u = _unscheduled_cost(p, params)
        for t in range(1, T + 1):
            c[v(i, t)] = _coef(p, t, params) - u
    prec = [(idx[d], idx[p.key]) for p in packages for d in p.depends_on if d in idx]
    rows = n + T + len(prec) * T
    A = lil_matrix((rows, nv))
    lb = np.full(rows, -np.inf)
    ub = np.zeros(rows)
    r = 0
    for i in range(n):
        for t in range(1, T + 1):
            A[r, v(i, t)] = 1
        ub[r] = 1
        r += 1
    caps = _capacities(params)
    for t in range(1, T + 1):
        for i, p in enumerate(packages):
            A[r, v(i, t)] = p.effort
        ub[r] = caps[t - 1]
        r += 1
    for i, j in prec:
        for t in range(1, T + 1):
            for s in range(1, t + 1):
                A[r, v(j, s)] = 1
            for s in range(1, t):
                A[r, v(i, s)] = -1
            ub[r] = 0
            r += 1
    res = milp(
        c=c,
        constraints=LinearConstraint(A.tocsr(), lb, ub),
        integrality=np.ones(nv),
        bounds=Bounds(0, 1),
        options={"time_limit": params.get("time_limit_s", 20), "mip_rel_gap": 0.005, "disp": False},
    )
    if res.x is None:
        return greedy_fcfs(packages, params), f"MILP returned no solution ({res.message}); FCFS fallback used", None
    assignment: dict[str, int | None] = {}
    for i, p in enumerate(packages):
        chosen = None
        for t in range(1, T + 1):
            if res.x[v(i, t)] > 0.5:
                chosen = t
                break
        assignment[p.key] = chosen
    status = {0: "Optimal (within 0.5% gap)", 1: "Time/iteration limit reached — best feasible solution returned"}.get(res.status, res.message)
    return assignment, status, float(res.fun) + sum(_unscheduled_cost(p, params) for p in packages)


def plan(snap, scores: dict, scenario: dict | None = None) -> dict:
    params = merged(SCHEDULER_DEFAULTS, scenario or {})
    started = time.perf_counter()
    packages = build_packages(snap, scores, params)
    milp_assign, status, obj = solve_milp(packages, params)
    milp_time = round(time.perf_counter() - started, 2)
    fcfs_assign = greedy_fcfs(packages, params)
    milp_eval = evaluate(packages, milp_assign, params)
    fcfs_eval = evaluate(packages, fcfs_assign, params)
    T = params["horizon_months"]
    caps = _capacities(params)
    wl = params["wave_length_months"]
    waves = []
    for w in range(math.ceil(T / wl)):
        months = list(range(w * wl + 1, min(T, (w + 1) * wl) + 1))
        in_wave = [p for p in packages if milp_assign.get(p.key) in months]
        waves.append(
            {
                "wave_number": w + 1,
                "months": months,
                "capacity": round(sum(caps[m - 1] for m in months)),
                "used_effort": round(sum(p.effort for p in in_wave), 1),
                "estimated_cost": round(sum(p.cost for p in in_wave)),
                "risk_reduction": round(sum(p.risk for p in in_wave), 2),
                "packages": [p.key for p in in_wave],
            }
        )
    monthly = [
        {
            "month": t,
            "capacity": round(caps[t - 1]),
            "milp_effort": round(sum(p.effort for p in packages if milp_assign.get(p.key) == t), 1),
            "fcfs_effort": round(sum(p.effort for p in packages if fcfs_assign.get(p.key) == t), 1),
            "milp_reduction_pct": milp_eval["curve"][t],
            "fcfs_reduction_pct": fcfs_eval["curve"][t],
            "freeze": t in set(params.get("maintenance_freeze_months", [])),
        }
        for t in range(1, T + 1)
    ]
    return {
        "params": params,
        "solver": "HiGHS MILP (scipy.optimize.milp)",
        "solver_status": status,
        "solve_seconds": milp_time,
        "objective": obj,
        "packages": [
            {
                "key": p.key,
                "supplier_id": p.supplier_id,
                "supplier_name": p.supplier_name,
                "name": p.name,
                "usage_class": p.usage_class,
                "asset_ids": p.asset_ids,
                "effort": p.effort,
                "cost": p.cost,
                "risk": p.risk,
                "deadline": p.deadline,
                "depends_on": p.depends_on,
                "month": milp_assign.get(p.key),
                "fcfs_month": fcfs_assign.get(p.key),
            }
            for p in packages
        ],
        "waves": waves,
        "monthly": monthly,
        "milp": milp_eval,
        "fcfs": fcfs_eval,
        "total_effort": round(sum(p.effort for p in packages if milp_assign.get(p.key)), 1),
        "total_cost": round(sum(p.cost for p in packages if milp_assign.get(p.key))),
    }
