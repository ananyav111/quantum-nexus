"""What-If Ecosystem Simulator.

Applies hypothetical changes to a deep copy of the snapshot (nothing is persisted) and re-runs the
same engines used for live scoring, so baseline and simulated results are directly comparable.
"""
from __future__ import annotations

import copy
from datetime import timedelta

from . import finance, graph as graph_engine, scheduler, scoring
from .model import AssetSnap, CompatSnap, Snapshot

SCENARIOS = {
    "supplier_misses_deadline": "A supplier misses its migration deadline",
    "supplier_unavailable": "A critical supplier becomes unavailable",
    "shared_dependency_vulnerable": "A shared dependency is found to be vulnerable",
    "cloud_compat_failure": "A cloud provider fails a PQC compatibility test",
    "capacity_reduced": "Migration capacity is reduced",
    "cost_increase": "Migration costs increase",
    "new_vulnerability": "A new cryptographic vulnerability is discovered in a supplier library",
    "evidence_expires": "Supplier evidence expires",
    "crqc_earlier": "CRQC scenario arrives earlier",
    "mark_rsa_for_migration": "All RSA assets migrate / enter remediation",
    "migrate_critical_first": "Migrate highest-criticality applications & suppliers first",
    "cert_expiry_before_migration": "Certificates expire before planned PQC migration",
    "replace_supplier": "Replace a high-risk supplier with a PQC-ready alternative",
    "budget_increase": "Increase migration budget & engineering capacity",
}

_next_id = [10_000_000]


def _nid() -> int:
    _next_id[0] += 1
    return _next_id[0]


def apply(snap: Snapshot, changes: list[dict], sched_params: dict, fin_assumptions: dict) -> tuple[Snapshot, dict, dict, list[str]]:
    sim = copy.deepcopy(snap)
    sp = copy.deepcopy(sched_params)
    fa = copy.deepcopy(fin_assumptions)
    notes: list[str] = []
    g = graph_engine.build_graph(sim)
    for ch in changes:
        kind = ch.get("type")
        sid = ch.get("supplier_id")
        s = sim.suppliers.get(sid) if sid is not None else None
        if kind in {"supplier_misses_deadline", "supplier_unavailable", "shared_dependency_vulnerable", "cloud_compat_failure", "new_vulnerability", "evidence_expires", "replace_supplier"} and s is None:
            raise ValueError(f"Scenario '{kind}' requires a valid supplier_id")
        if kind == "supplier_misses_deadline":
            delay = int(ch.get("delay_months", 6))
            s.migration_target_date = sim.now.date() - timedelta(days=30)
            s.migration_years_estimate += delay / 12
            for a in s.assets:
                if a.migration_status == "in_progress":
                    a.migration_status = "not_started"
            notes.append(f"{s.name} misses its milestone; migration estimate +{delay} months; in-flight work paused.")
        elif kind == "supplier_unavailable":
            s.available = False
            notes.append(f"{s.name} removed from the ecosystem graph (unavailable); its downstream services lose that provider.")
        elif kind in ("shared_dependency_vulnerable", "new_vulnerability"):
            targets = [s]
            if s.entity_id:
                down = g.downstream(s.entity_id, max_depth=3)
                targets += [x for x in sim.suppliers.values() if x.entity_id in down]
            alg = ch.get("algorithm", "RSA")
            for t in targets:
                t.assets.append(
                    AssetSnap(
                        id=_nid(), supplier_id=t.id, name=f"{s.name} library component (simulated finding)", asset_type="library",
                        algorithm=alg, key_size=2048 if alg == "RSA" else 256, usage=ch.get("usage", "key_exchange"),
                        exposure="internet" if t.internet_exposed else "internal", data_lifetime_years=max(t.data_lifetime_years, 7),
                        quantum_vulnerable=True, migration_status="not_started", discovery_source="what_if_simulation",
                    )
                )
                for a in t.assets:
                    if a.migration_status == "verified" and t.id == s.id:
                        a.migration_status = "in_progress"
            notes.append(f"Simulated vulnerable {alg} component in {s.name} propagated to {len(targets) - 1} downstream supplier(s).")
        elif kind == "cloud_compat_failure":
            s.compat.append(CompatSnap(_nid(), s.id, "tls_hybrid_kex", "fail", sim.now, "what_if_simulation"))
            for a in s.assets:
                if a.migration_status in ("in_progress", "migrated") and a.quantum_vulnerable:
                    a.migration_status = "not_started"
            notes.append(f"{s.name} fails hybrid ML-KEM TLS test; partially migrated assets revert to not started.")
        elif kind == "capacity_reduced":
            pct = float(ch.get("percent", 30)) / 100
            sp["monthly_capacity_hours"] = sp["monthly_capacity_hours"] * (1 - pct)
            notes.append(f"Monthly migration capacity reduced by {pct:.0%}.")
        elif kind == "cost_increase":
            pct = float(ch.get("percent", 25)) / 100
            for k in ("engineering_hourly_cost", "technology_upgrade_cost_per_supplier", "testing_cost_per_asset", "deployment_cost_per_asset", "supplier_coordination_cost_per_supplier"):
                fa[k] = fa[k] * (1 + pct)
            sp["hourly_cost"] = sp["hourly_cost"] * (1 + pct)
            notes.append(f"Migration unit costs increased by {pct:.0%}.")
        elif kind == "evidence_expires":
            for ev in s.evidence:
                ev.expires_at = sim.now - timedelta(days=1)
            notes.append(f"All evidence for {s.name} treated as expired.")
        elif kind == "crqc_earlier":
            years = float(ch.get("years", 3))
            scen = sim.lifetime_scenario["scenarios"][sim.lifetime_scenario["active"]]
            scen["z_years"] = max(1.0, scen["z_years"] - years)
            notes.append(f"CRQC scenario brought forward by {years:g} years (Z = {scen['z_years']:g}).")
        elif kind == "mark_rsa_for_migration":
            target_status = ch.get("target_status", "migrated")
            if target_status not in {"in_progress", "migrated"}:
                target_status = "migrated"
            affected_count = 0
            for sup_item in sim.suppliers.values():
                if sid is not None and sup_item.id != sid:
                    continue
                for a in sup_item.assets:
                    if "rsa" in (a.algorithm or "").lower() and a.open_vulnerability:
                        a.migration_status = target_status
                        affected_count += 1
            notes.append(f"Marked {affected_count} open RSA asset(s) as '{target_status}' across {'selected supplier' if sid else 'all suppliers'}.")
        elif kind == "migrate_critical_first":
            crit_sups = sorted([sup_item for sup_item in sim.suppliers.values() if sup_item.criticality >= 4], key=lambda x: -x.criticality)[:5]
            moved = 0
            for sup_item in crit_sups:
                for a in sup_item.assets:
                    if a.open_vulnerability:
                        a.migration_status = "migrated"
                        moved += 1
            notes.append(f"Prioritised top {len(crit_sups)} critical supplier(s); simulated completion of {moved} vulnerable asset(s).")
        elif kind == "cert_expiry_before_migration":
            targets = [s] if s is not None else [sup_item for sup_item in sim.suppliers.values() if any(a.asset_type == "certificate" for a in sup_item.assets)]
            expired_n = 0
            for sup_item in targets:
                for a in sup_item.assets:
                    if a.asset_type == "certificate":
                        a.cert_expires_at = sim.now - timedelta(days=5)
                        expired_n += 1
                for ev in sup_item.evidence:
                    if "cert" in ev.evidence_type or "scan" in ev.evidence_type:
                        ev.expires_at = sim.now - timedelta(days=5)
            notes.append(f"Simulated {expired_n} certificate asset(s) expiring prior to migration across {len(targets)} supplier(s).")
        elif kind == "replace_supplier":
            replaced_assets = 0
            for a in s.assets:
                if a.open_vulnerability:
                    a.algorithm = "ML-KEM-768" if a.usage in {"key_exchange", "encryption"} else "ML-DSA-65"
                    a.quantum_vulnerable = False
                    a.migration_status = "verified"
                    replaced_assets += 1
            fa["supplier_coordination_cost_per_supplier"] = fa.get("supplier_coordination_cost_per_supplier", 25000) * 1.2
            notes.append(f"Simulated replacing {s.name} with a PQC-ready alternative ({replaced_assets} asset(s) upgraded; +20% supplier transition cost assumed).")
        elif kind == "budget_increase":
            pct = float(ch.get("percent", 30)) / 100
            sp["monthly_capacity_hours"] = sp["monthly_capacity_hours"] * (1 + pct)
            notes.append(f"Increased migration engineering capacity & budget allocation by {pct:.0%}.")
        else:
            raise ValueError(f"Unknown scenario type '{kind}'")
    return sim, sp, fa, notes


def summarise(snap: Snapshot, scores: dict, plan: dict, fin: dict, focus_supplier: int | None) -> dict:
    metrics = scoring.org_metrics(snap, scores)
    focus = None
    if focus_supplier and focus_supplier in scores:
        sc = scores[focus_supplier]
        focus = {
            "risk_score": sc.risk_score,
            "risk_category": sc.risk_category,
            "blast_radius": sc.blast.score if sc.blast else 0,
            "affected_services": [snap.nodes[n].name for n in (sc.blast.affected_services if sc.blast else [])],
            "status": sc.status,
            "confidence": sc.confidence.score,
        }
    return {
        "avg_risk": metrics["avg_risk"],
        "risk_distribution": metrics["risk_distribution"],
        "open_vulnerable_assets": metrics["open_vulnerable_assets"],
        "critical_downstream_services": metrics["critical_downstream_services"],
        "avg_confidence": metrics["avg_confidence"],
        "migration": {
            "risk_reduced_by_month": plan["milp"]["risk_reduced_by_month"],
            "deadline_misses": plan["milp"]["deadline_misses"],
            "unscheduled_packages": plan["milp"]["unscheduled_packages"],
            "residual_risk_pct": plan["milp"]["residual_risk_pct"],
            "total_effort": plan["total_effort"],
            "curve": plan["milp"]["curve"],
        },
        "financial": {k: v["total"] for k, v in fin["scenarios"].items()},
        "focus": focus,
    }


def run(snap: Snapshot, baseline_scores: dict, changes: list[dict], sched_params: dict, fin_assumptions: dict, baseline_plan: dict | None = None) -> dict:
    sim, sp, fa, notes = apply(snap, changes, sched_params, fin_assumptions)
    sim_scores = scoring.score_all(sim)
    sp_fast = {**sp, "time_limit_s": min(sp.get("time_limit_s", 20), 8)}
    base_plan = baseline_plan or scheduler.plan(snap, baseline_scores, {**sched_params, "time_limit_s": 8})
    sim_plan = scheduler.plan(sim, sim_scores, sp_fast)

    def fin_for(s: Snapshot, sc: dict, assumptions: dict):
        in_scope = sum(1 for x in sc.values() if x.open_vulnerable > 0 or x.asset_total == 0)
        assets = sum(x.open_vulnerable for x in sc.values())
        return finance.calculate({k: v for k, v in assumptions.items() if k not in ("supplier_count", "asset_count", "suppliers_in_scope")}, len(s.suppliers), assets, in_scope)

    base_fin = fin_for(snap, baseline_scores, fin_assumptions)
    sim_fin = fin_for(sim, sim_scores, fa)
    focus = next((c.get("supplier_id") for c in changes if c.get("supplier_id")), None)
    deltas = []
    for sid, b in baseline_scores.items():
        s2 = sim_scores.get(sid)
        if s2 and abs(s2.risk_score - b.risk_score) >= 0.5:
            deltas.append(
                {
                    "supplier_id": sid,
                    "name": snap.suppliers[sid].name,
                    "baseline": b.risk_score,
                    "simulated": s2.risk_score,
                    "delta": round(s2.risk_score - b.risk_score, 1),
                    "baseline_category": b.risk_category,
                    "simulated_category": s2.risk_category,
                }
            )
    deltas.sort(key=lambda d: -abs(d["delta"]))
    disrupted = []
    for c in changes:
        if c.get("type") == "supplier_unavailable":
            b = baseline_scores.get(c["supplier_id"])
            if b and b.blast:
                disrupted = [snap.nodes[n].name for n in b.blast.affected_services + b.blast.affected_applications]
    return {
        "notes": notes,
        "baseline": summarise(snap, baseline_scores, base_plan, base_fin, focus),
        "simulated": summarise(sim, sim_scores, sim_plan, sim_fin, focus),
        "supplier_deltas": deltas[:25],
        "disrupted_services": disrupted,
        "disclaimer": "Simulation only — nothing has been persisted. Results depend on the configured models and assumptions.",
    }
