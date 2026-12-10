"""Phase 6 Pure Engines: Cycle-safe Direct vs Indirect Risk Propagation & Data-Sufficiency-Guarded Forecasting."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from . import graph as graph_engine
from .model import Snapshot
from .scoring import SupplierScore


def _category_from_score(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


@dataclass
class NodePropagation:
    node_id: int
    name: str
    entity_type: str
    supplier_id: int | None
    criticality: int
    direct_risk: float
    indirect_risk: float
    combined_risk: float
    risk_category: str
    propagated_from: list[dict[str, Any]]
    downstream_impacted_count: int
    mitigation_actions: list[str]


def propagate_risk(
    snap: Snapshot,
    scores: dict[int, SupplierScore],
    *,
    max_depth: int = 6,
    attenuation: float = 0.72,
    severity_filter: str | None = None,
    focus_node_id: int | None = None,
) -> dict[str, Any]:
    """Traverse the ecosystem graph without circular loops or diamond-path double-counting.

    Each node gets:
    - direct_risk: its intrinsic risk (from scored supplier or connected app asset exposure)
    - indirect_risk: max simple-path attenuated upstream risk (never summed across duplicate paths)
    """
    g = graph_engine.build_graph(snap)

    # Compute direct risk per node
    direct: dict[int, float] = {}
    for nid, node in snap.nodes.items():
        if node.supplier_id is not None and node.supplier_id in scores:
            direct[nid] = round(scores[node.supplier_id].risk_score, 1)
        elif node.entity_type == "business_service":
            direct[nid] = 0.0
        elif node.entity_type == "organisation":
            direct[nid] = 0.0
        else:
            # Infrastructure or application without dedicated supplier score scales softly with criticality
            direct[nid] = round(min(40.0, node.criticality * 6.0), 1)

    # For every target node, find best simple path from each upstream source without cycles or double counting
    best_incoming: dict[int, dict[int, tuple[float, list[int]]]] = {nid: {} for nid in snap.nodes}

    for src_id, src_risk in direct.items():
        if src_risk <= 0:
            continue
        # Iterative bounded BFS carrying visited path to prevent cycles; keep max contribution per (src -> dst) pair
        queue: list[tuple[int, float, list[int]]] = [(src_id, src_risk, [src_id])]
        best_from_src: dict[int, float] = {src_id: src_risk}
        while queue:
            u, eff, path = queue.pop(0)
            if len(path) > max_depth:
                continue
            for edge in g.out.get(u, []):
                v = edge.target
                if v in path:  # cycle guard
                    continue
                next_eff = eff * max(0.1, min(1.0, edge.strength)) * attenuation
                if next_eff < 2.0:
                    continue
                if next_eff > best_from_src.get(v, 0.0) + 0.05:
                    best_from_src[v] = next_eff
                    new_path = path + [v]
                    best_incoming[v][src_id] = (next_eff, new_path)
                    queue.append((v, next_eff, new_path))

    nodes_out: list[dict[str, Any]] = []
    node_map: dict[int, dict[str, Any]] = {}

    for nid, node in snap.nodes.items():
        d_risk = direct[nid]
        incoming_items = sorted(best_incoming[nid].items(), key=lambda kv: -kv[1][0])
        # Use strongest upstream path (no double-counting) + mild concentration boost only for distinct direct sources
        top_eff = incoming_items[0][1][0] if incoming_items else 0.0
        indirect_risk = round(min(100.0, top_eff), 1)
        combined = round(max(d_risk, min(100.0, d_risk + 0.35 * indirect_risk)) if d_risk > 0 else indirect_risk, 1)
        cat = _category_from_score(combined)

        paths_formatted = []
        for src_id, (eff, p_ids) in incoming_items[:4]:
            paths_formatted.append(
                {
                    "source_id": src_id,
                    "source_name": snap.nodes[src_id].name,
                    "propagated_score": round(eff, 1),
                    "hops": len(p_ids) - 1,
                    "path": [{"id": pid, "name": snap.nodes[pid].name, "entity_type": snap.nodes[pid].entity_type} for pid in p_ids],
                    "why": (
                        f"{snap.nodes[src_id].name} carries {direct[src_id]}/100 direct exposure and propagates "
                        f"{round(eff, 1)} pts over {len(p_ids) - 1} dependency hop(s)."
                    ),
                }
            )

        down = g.downstream(nid, max_depth=max_depth)
        mitigations: list[str] = []
        if d_risk >= 50 and node.supplier_id in scores:
            mitigations.extend(scores[node.supplier_id].recommended_actions[:2])
        if indirect_risk >= 40 and paths_formatted:
            mitigations.append(f"Add redundant path or require verified PQC attestation from upstream '{paths_formatted[0]['source_name']}'.")
        if not mitigations:
            mitigations.append("Monitor upstream certificate validity and dependency changes.")

        row = {
            "node_id": nid,
            "name": node.name,
            "entity_type": node.entity_type,
            "supplier_id": node.supplier_id,
            "criticality": node.criticality,
            "direct_risk": d_risk,
            "indirect_risk": indirect_risk,
            "combined_risk": combined,
            "risk_category": cat,
            "propagated_from": paths_formatted,
            "downstream_impacted_count": len(down),
            "downstream_nodes": [{"id": d_id, "name": snap.nodes[d_id].name, "entity_type": snap.nodes[d_id].entity_type, "hops": h} for d_id, h in list(down.items())[:12]],
            "mitigation_actions": mitigations,
        }
        node_map[nid] = row

    for nid, row in node_map.items():
        if focus_node_id is not None:
            focus_down = set(g.downstream(focus_node_id, max_depth=max_depth).keys()) | {focus_node_id}
            focus_up = set(g.upstream(focus_node_id, max_depth=max_depth).keys())
            if nid not in (focus_down | focus_up):
                continue
        if severity_filter and row["risk_category"] != severity_filter:
            continue
        nodes_out.append(row)

    nodes_out.sort(key=lambda r: (-r["combined_risk"], -r["indirect_risk"], r["name"]))
    return {
        "nodes": nodes_out,
        "summary": {
            "total_evaluated": len(node_map),
            "direct_high_or_critical": sum(1 for r in node_map.values() if r["direct_risk"] >= 50),
            "indirect_high_or_critical": sum(1 for r in node_map.values() if r["indirect_risk"] >= 50 and r["direct_risk"] < 50),
            "max_depth": max_depth,
            "attenuation": attenuation,
        },
        "disclaimer": (
            "Propagated risk indicates potential operational or cryptographic exposure along mapped dependency paths. "
            "It is an analytical estimate — not proof of active exploitation or compromise."
        ),
    }


def _linear_regression(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    """Return (slope, intercept, r_squared) over >= 2 points."""
    n = len(xs)
    if n < 2:
        return 0.0, (ys[0] if ys else 0.0), 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    ss_xx = sum((x - mx) ** 2 for x in xs)
    ss_yy = sum((y - my) ** 2 for y in ys)
    ss_xy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if ss_xx <= 1e-9:
        return 0.0, my, 0.0
    slope = ss_xy / ss_xx
    intercept = my - slope * mx
    r2 = (ss_xy ** 2) / (ss_xx * ss_yy) if ss_yy > 1e-9 else 1.0
    return slope, intercept, min(1.0, max(0.0, r2))


def run_predictive_analysis(
    *,
    snapshots: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    total_suppliers: int,
    assessed_suppliers: int,
    critical_suppliers: int,
    high_risk_suppliers: int,
    ev_tasks_total: int,
    ev_tasks_approved: int,
    horizon_months: int = 6,
) -> dict[str, Any]:
    """Produce data-sufficiency-guarded risk, migration, certificate expiry & readiness forecasts."""
    now = datetime.now(timezone.utc)
    horizon_days = horizon_months * 30.0
    horizon_end = now + timedelta(days=horizon_days)

    ordered = sorted(snapshots, key=lambda r: r["date"])
    n_pts = len(ordered)
    sufficient_data = n_pts >= 3

    expiring_in_horizon = 0
    already_expired = 0
    vuln_open = 0
    migrated = 0
    for a in assets:
        if a.get("quantum_vulnerable") and a.get("migration_status") not in {"migrated", "verified", "completed"}:
            vuln_open += 1
        elif a.get("migration_status") in {"migrated", "verified", "completed"}:
            migrated += 1
        exp = a.get("cert_expires_at")
        if exp:
            if isinstance(exp, str):
                try:
                    exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                except ValueError:
                    exp_dt = None
            else:
                exp_dt = exp
            if exp_dt:
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt < now:
                    already_expired += 1
                elif exp_dt <= horizon_end:
                    expiring_in_horizon += 1

    ev_pct = round((ev_tasks_approved / ev_tasks_total) * 100.0, 1) if ev_tasks_total else 0.0
    mig_pct = round((migrated / len(assets)) * 100.0, 1) if assets else 0.0
    coverage_pct = round((assessed_suppliers / total_suppliers) * 100.0, 1) if total_suppliers else 0.0

    horizon_label = f"Next {horizon_months} month(s)"
    limitations = [
        "Forecasts extrapolate historical Quantum Nexus snapshots and currently recorded certificate expiry dates.",
        "Estimates are not guarantees of future security posture or cryptographically relevant quantum computer arrival dates.",
    ]

    if not sufficient_data:
        msg = (
            f"Insufficient historical snapshot data for statistical forecasting ({n_pts} snapshot(s) found; "
            "at least 3 dated risk snapshots are required for regression or moving-average forecasts)."
        )
        req = "Capture periodic assessments, discovery scans, or risk snapshots on >= 3 distinct dates."
        forecasts = [
            {
                "key": "risk_trend",
                "title": "Risk Trend Forecast",
                "prediction": "Statistical trend forecast unavailable due to insufficient history.",
                "current_value": ordered[-1]["avg_risk"] if ordered else None,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{n_pts} historical snapshot(s); {total_suppliers} supplier(s); {len(assets)} asset(s).",
                "methodology": "Data-sufficiency gate (requires >= 3 snapshots before fitting OLS trend).",
                "confidence_level": "low",
                "assumptions": ["Minimum 3 dated snapshots required before statistical trend extrapolation."],
                "limitations": [req],
                "recommended_action": "Complete initial onboarding, supplier assessments, and evidence verification across multiple assessment cycles.",
            },
            {
                "key": "emerging_risks",
                "title": "Emerging Exposure Indicators (Rule-Based)",
                "prediction": f"{already_expired} expired and {expiring_in_horizon} certificate(s) expiring within {horizon_months} months; {total_suppliers - assessed_suppliers} supplier(s) unassessed.",
                "current_value": already_expired + expiring_in_horizon,
                "projected_value": already_expired + expiring_in_horizon,
                "horizon": horizon_label,
                "sufficient_data": bool(assets or total_suppliers),
                "supporting_data": f"{len(assets)} inventoried asset(s) and {total_suppliers} supplier(s).",
                "methodology": "Deterministic inspection of recorded certificate expiry dates and assessment backlog.",
                "confidence_level": "medium" if assets else "low",
                "assumptions": ["Assumes recorded expiration dates accurately reflect live production certificates."],
                "limitations": ["Uninventoried certificates are not included in expiry counts."],
                "recommended_action": "Rotate expiring/expired RSA/ECC certificates towards ML-DSA or hybrid TLS.",
            },
            {
                "key": "high_priority_forecast",
                "title": "High-Priority Risk Forecast",
                "prediction": "High-priority supplier trajectory cannot be statistically projected yet.",
                "current_value": critical_suppliers + high_risk_suppliers,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{critical_suppliers} critical, {high_risk_suppliers} high-risk supplier(s) currently recorded.",
                "methodology": "Data-sufficiency gate (insufficient historical points).",
                "confidence_level": "low",
                "assumptions": ["Static counts reflect current snapshot only."],
                "limitations": [req],
                "recommended_action": "Prioritise critical unassessed suppliers in Partner Readiness.",
            },
            {
                "key": "supplier_risk_trend",
                "title": "Supplier Verification & Risk Trend",
                "prediction": f"Assessment coverage is {coverage_pct}% ({assessed_suppliers}/{total_suppliers} suppliers); historical drift velocity unavailable.",
                "current_value": coverage_pct,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{assessed_suppliers} assessed of {total_suppliers} suppliers.",
                "methodology": "Current coverage baseline (insufficient time-series).",
                "confidence_level": "low",
                "assumptions": ["Requires multi-date historical snapshots to project verification velocity."],
                "limitations": [req],
                "recommended_action": "Approve discovered suppliers in Smart Discovery and issue portal invitations.",
            },
            {
                "key": "migration_progress_forecast",
                "title": "Cryptographic Migration Forecast",
                "prediction": f"Migration stands at {mig_pct}% across {len(assets)} recorded asset(s); velocity forecast unavailable.",
                "current_value": mig_pct,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{migrated} migrated, {vuln_open} open vulnerable asset(s).",
                "methodology": "Inventory ratio baseline (insufficient history).",
                "confidence_level": "low",
                "assumptions": ["Assumes current asset inventory represents active scope."],
                "limitations": [req],
                "recommended_action": "Generate a MILP migration roadmap under Upgrade Priorities.",
            },
            {
                "key": "evidence_completion_forecast",
                "title": "Evidence Completion Forecast",
                "prediction": f"Evidence task completion is {ev_pct}% ({ev_tasks_approved}/{ev_tasks_total} tasks approved).",
                "current_value": ev_pct,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{ev_tasks_total} evidence task(s), {ev_tasks_approved} approved.",
                "methodology": "Checklist completion ratio baseline.",
                "confidence_level": "low",
                "assumptions": ["Requires historical completion checkpoints to estimate closure rate."],
                "limitations": [req],
                "recommended_action": "Upload supporting proofs under Collection Checklist and complete human reviews.",
            },
            {
                "key": "readiness_trend",
                "title": "Overall Readiness Trajectory",
                "prediction": "Multi-month readiness trend is unavailable until >= 3 historical snapshots exist.",
                "current_value": mig_pct,
                "projected_value": None,
                "horizon": horizon_label,
                "sufficient_data": False,
                "supporting_data": f"{n_pts} snapshot(s) recorded.",
                "methodology": "Data-sufficiency gate.",
                "confidence_level": "low",
                "assumptions": ["Avoids fabricated linear projections over < 3 points."],
                "limitations": [req],
                "recommended_action": "Capture weekly snapshots after each assessment/remediation batch.",
            },
        ]
        return {
            "horizon_months": horizon_months,
            "sufficient_data": False,
            "snapshot_count": n_pts,
            "confidence_level": "low",
            "methodology": "Rule-based baseline with strict data-sufficiency guard (insufficient history for regression)",
            "summary": msg,
            "required_data": req,
            "series": ordered,
            "forecasts": forecasts,
            "assumptions": ["No synthetic trend lines generated when historical snapshot count < 3."],
            "limitations": limitations,
        }

    # Sufficient historical snapshots (>= 3): fit OLS regression + 3-pt moving average
    dates = [datetime.fromisoformat(r["date"]).timestamp() for r in ordered]
    t0 = dates[0]
    days_x = [(t - t0) / 86400.0 for t in dates]
    target_x = days_x[-1] + horizon_days

    risk_ys = [float(r["avg_risk"]) for r in ordered]
    conf_ys = [float(r["avg_confidence"]) for r in ordered]
    mig_ys = [float(r.get("migration_progress", r.get("readiness_pct", 0.0))) for r in ordered]
    vuln_ys = [float(r["vulnerable_assets"]) for r in ordered]

    r_slope, _, r_r2 = _linear_regression(days_x, risk_ys)
    c_slope, _, _ = _linear_regression(days_x, conf_ys)
    m_slope, _, _ = _linear_regression(days_x, mig_ys)
    v_slope, _, _ = _linear_regression(days_x, vuln_ys)

    proj_risk = round(max(0.0, min(100.0, risk_ys[-1] + r_slope * horizon_days)), 1)
    proj_conf = round(max(0.0, min(100.0, conf_ys[-1] + c_slope * horizon_days)), 1)
    proj_mig = round(max(0.0, min(100.0, mig_ys[-1] + m_slope * horizon_days)), 1)
    proj_vuln = max(0, int(round(vuln_ys[-1] + v_slope * horizon_days)))

    ma3_risk = round(sum(risk_ys[-3:]) / 3.0, 1)
    direction = "decreasing" if r_slope < -0.02 else ("increasing" if r_slope > 0.02 else "stable")
    conf_label = "high" if n_pts >= 6 and r_r2 >= 0.6 else "medium"
    if not any(abs(y - risk_ys[0]) > 0.01 for y in risk_ys):
        direction = "flat"

    forecasts = [
        {
            "key": "risk_trend",
            "title": "Risk Trend Analysis",
            "prediction": f"Average portfolio risk is {direction} ({risk_ys[-1]} -> projected {proj_risk}/100 over {horizon_months} months; 3-pt MA {ma3_risk}).",
            "current_value": risk_ys[-1],
            "projected_value": proj_risk,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{n_pts} snapshots ({ordered[0]['date']} to {ordered[-1]['date']}); R²={round(r_r2, 2)}.",
            "methodology": "Ordinary Least Squares (OLS) linear trend + 3-point moving average",
            "confidence_level": conf_label,
            "assumptions": ["Assumes current remediation/drift cadence continues linearly."],
            "limitations": ["Sudden supply-chain disclosures or drift events may shift slope sharply."],
            "recommended_action": "Target top critical suppliers with active HNDL exposure to bend risk curve downward.",
        },
        {
            "key": "emerging_risks",
            "title": "Emerging Risk Indicators",
            "prediction": f"{already_expired} expired and {expiring_in_horizon} certificate(s) expire within {horizon_months} months; projected open vulnerable assets: {proj_vuln} (from {int(vuln_ys[-1])}).",
            "current_value": already_expired + expiring_in_horizon,
            "projected_value": proj_vuln,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"Certificate inventory + {n_pts} asset count snapshots.",
            "methodology": "Certificate expiry schedule + OLS vulnerable-asset trend",
            "confidence_level": "medium",
            "assumptions": ["Certificate renewal timing follows recorded expiry dates."],
            "limitations": ["Uninventoried endpoints excluded until discovered."],
            "recommended_action": "Schedule proactive ML-DSA / hybrid rotations before recorded expiration dates.",
        },
        {
            "key": "high_priority_forecast",
            "title": "High-Priority Risk Forecast",
            "prediction": f"Critical/high supplier cluster ({critical_suppliers + high_risk_suppliers} suppliers) expected near risk {proj_risk}/100 unless unassessed dependencies close.",
            "current_value": critical_suppliers + high_risk_suppliers,
            "projected_value": proj_risk,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{critical_suppliers} critical & {high_risk_suppliers} high-risk suppliers across {n_pts} snapshots.",
            "methodology": "Weighted historical risk distribution + OLS delta",
            "confidence_level": conf_label,
            "assumptions": ["No unscheduled tier-1 breaches occur within horizon."],
            "limitations": ["Small absolute sample shifts affect percentages."],
            "recommended_action": "Run MILP prioritisation in Upgrade Priorities on all critical-category suppliers.",
        },
        {
            "key": "supplier_risk_trend",
            "title": "Supplier Verification & Risk Trend",
            "prediction": f"Evidence confidence projected from {conf_ys[-1]} to {proj_conf}/100 across {horizon_months} months (current assessment coverage {coverage_pct}%).",
            "current_value": conf_ys[-1],
            "projected_value": proj_conf,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{n_pts} confidence snapshots; {assessed_suppliers}/{total_suppliers} suppliers assessed.",
            "methodology": "OLS regression over historical evidence confidence snapshots",
            "confidence_level": conf_label,
            "assumptions": ["Assumes ongoing evidence collection offsets expiring attestations."],
            "limitations": ["Confidence drops sharply if existing annual evidence expires unrenewed."],
            "recommended_action": "Automate follow-ups in Collection Checklist for low/unknown suppliers.",
        },
        {
            "key": "migration_progress_forecast",
            "title": "Cryptographic Migration Progress Forecast",
            "prediction": f"PQC migration readiness projected from {mig_ys[-1]}% to {proj_mig}% over {horizon_months} months.",
            "current_value": mig_ys[-1],
            "projected_value": proj_mig,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{migrated}/{len(assets)} assets migrated; OLS over {n_pts} checkpoints.",
            "methodology": "OLS trajectory over historical readiness_pct checkpoints",
            "confidence_level": conf_label,
            "assumptions": ["Assumes constant engineering hours per month."],
            "limitations": ["Complex HSM or third-party vendor upgrades are non-linear."],
            "recommended_action": "Simulate capacity increases in What-If Simulator if projected readiness falls short.",
        },
        {
            "key": "evidence_completion_forecast",
            "title": "Evidence Completion Forecast",
            "prediction": f"Checklist completion is currently {ev_pct}% ({ev_tasks_approved}/{ev_tasks_total} tasks approved); projected portfolio confidence {proj_conf}/100.",
            "current_value": ev_pct,
            "projected_value": proj_conf,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{ev_tasks_approved}/{ev_tasks_total} checklist tasks approved + confidence series.",
            "methodology": "Current task completion combined with confidence OLS",
            "confidence_level": "medium",
            "assumptions": ["Checklist approvals directly reinforce portfolio confidence scores."],
            "limitations": ["Human verification throughput varies by security team capacity."],
            "recommended_action": "Review awaiting 'Under Review' proofs in Evidence & Discovery.",
        },
        {
            "key": "readiness_trend",
            "title": "Overall Readiness Trajectory",
            "prediction": f"Combined readiness projected to reach {proj_mig}% migration with {proj_risk}/100 avg risk in {horizon_months} months.",
            "current_value": mig_ys[-1],
            "projected_value": proj_mig,
            "horizon": horizon_label,
            "sufficient_data": True,
            "supporting_data": f"{n_pts} time-series snapshots.",
            "methodology": "Composite OLS trend + moving average check",
            "confidence_level": conf_label,
            "assumptions": ["Represents trajectory estimate, not guaranteed compliance."],
            "limitations": limitations,
            "recommended_action": "Review Digital Twin Simulation view before approving annual transition budget.",
        },
    ]

    return {
        "horizon_months": horizon_months,
        "sufficient_data": True,
        "snapshot_count": n_pts,
        "confidence_level": conf_label,
        "methodology": f"OLS regression + 3-point moving average over {n_pts} historical snapshots (target +{horizon_months}m)",
        "summary": (
            f"Based on {n_pts} historical snapshot(s), average risk is {direction} ({risk_ys[-1]} -> projected {proj_risk}/100) "
            f"and migration readiness is projected from {mig_ys[-1]}% to {proj_mig}% over the next {horizon_months} month(s)."
        ),
        "required_data": "",
        "series": ordered,
        "projected_point": {
            "date": horizon_end.date().isoformat(),
            "avg_risk": proj_risk,
            "avg_confidence": proj_conf,
            "migration_progress": proj_mig,
            "vulnerable_assets": proj_vuln,
        },
        "forecasts": forecasts,
        "assumptions": [
            "Forecasts assume observed historical rates of drift and migration remain steady.",
            "Projected values represent model estimates, never guaranteed future outcomes.",
        ],
        "limitations": limitations,
    }
