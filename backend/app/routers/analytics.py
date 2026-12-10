"""Overview, ecosystem scale, Confidence, Record Lifetime, Network View and Risk Ranking."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import graph as graph_engine
from ..engines import lifetime as life_engine
from ..engines.industries import get_industry_template
from ..engines.scoring import FACTOR_LABELS, STATUS_LABELS
from ..models import MigrationPlan, MonitoringEvent, Organisation, RiskSnapshot, Supplier
from ..security import Principal, require
from ..serializers import event_row, iso, score_detail, supplier_row
from .common import get_supplier, state

router = APIRouter(prefix="/api", tags=["analytics"])


def _trend(db: Session, org_id: int) -> list[dict]:
    rows = db.scalars(select(RiskSnapshot).where(RiskSnapshot.organisation_id == org_id).order_by(RiskSnapshot.captured_on))
    return [
        {"date": r.captured_on.isoformat(), "avg_risk": r.avg_risk, "critical": r.critical, "high": r.high, "medium": r.medium, "low": r.low,
         "avg_confidence": r.avg_confidence, "migration_progress": r.readiness_pct, "vulnerable_assets": r.vulnerable_assets, "is_demo": r.is_demo}
        for r in rows
    ]


@router.get("/overview")
def overview(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ranked = sorted(st.scores.values(), key=lambda s: -s.risk_score)
    top5 = [supplier_row(sups[sc.supplier_id], sc) | {"top_factors": sc.factors[:3]} for sc in ranked[:5]]
    critical_alerts = [
        supplier_row(sups[sc.supplier_id], sc) | {"reason": sc.explanation}
        for sc in ranked if sc.risk_category == "critical" or sc.status == "high_risk_dependency"
    ][:8]
    events = [
        event_row(e, sups[e.supplier_id].name if e.supplier_id in sups else "")
        for e in db.scalars(select(MonitoringEvent).where(MonitoringEvent.organisation_id == principal.organisation_id).order_by(MonitoringEvent.detected_at.desc()).limit(8))
    ]
    m = st.metrics
    actions = []
    if m["unassessed_suppliers"]:
        crit_unassessed = sum(1 for s in st.snap.suppliers.values() if not s.assessed and s.criticality >= 4)
        actions.append({"priority": 1, "action": f"Assess {m['unassessed_suppliers']} unassessed suppliers ({crit_unassessed} high-criticality)", "link": "/suppliers?status=not_yet_assessed"})
    if ranked:
        r0 = ranked[0]
        actions.append({"priority": 1, "action": f"Address {sups[r0.supplier_id].name}: {r0.recommended_actions[0] if r0.recommended_actions else 'review risk drivers'}", "link": f"/suppliers/{r0.supplier_id}"})
    if m["suppliers_incomplete_evidence"]:
        actions.append({"priority": 2, "action": f"Raise evidence confidence for {m['suppliers_incomplete_evidence']} suppliers with low/unknown confidence", "link": "/confidence"})
    if m["hndl_sensitive_assets"]:
        actions.append({"priority": 2, "action": f"Prioritise {m['hndl_sensitive_assets']} HNDL-sensitive assets where Mosca X+Y>Z", "link": "/record-lifetime"})
    open_events = sum(1 for _ in db.scalars(select(MonitoringEvent.id).where(MonitoringEvent.organisation_id == principal.organisation_id, MonitoringEvent.status == "open")))
    if open_events:
        actions.append({"priority": 3, "action": f"Triage {open_events} open drift events", "link": "/drift"})
    actions.append({"priority": 3, "action": "Generate or refresh the dependency-aware migration plan", "link": "/upgrade-priorities"})
    plan = db.scalar(select(MigrationPlan).where(MigrationPlan.organisation_id == principal.organisation_id).order_by(MigrationPlan.created_at.desc()))
    from ..engines import finance

    in_scope = sum(1 for x in st.scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
    fin = finance.calculate(st.snap.financial_defaults, m["total_suppliers"], m["open_vulnerable_assets"], in_scope)
    org = db.get(Organisation, principal.organisation_id)
    ind = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)
    return {
        "organisation": st.snap.organisation_name,
        "is_demo": st.snap.is_demo,
        "industry_profile": {
            "industry_key": ind["key"],
            "label": ind["label"],
            "impact_explanation": ind["impact_explanation"],
            "hndl_focus": ind["hndl_focus"],
            "criticality_scale": ind["criticality_scale"],
            "evidence_priorities": ind["evidence_priorities"],
        },
        "metrics": m,
        "financial_exposure": {"planned": fin["scenarios"]["planned"]["total"], "reactive": fin["scenarios"]["reactive"]["total"], "delayed": fin["scenarios"]["delayed"]["total"], "currency": fin["assumptions"]["currency"]},
        "top_risky": top5,
        "critical_alerts": critical_alerts,
        "recent_events": events,
        "recommended_actions": actions,
        "trend": _trend(db, principal.organisation_id),
        "migration_summary": {
            "plan_id": plan.id, "name": plan.name, "status": plan.status, "total_cost": plan.total_estimated_cost, "total_effort": plan.total_effort,
            "residual_risk_pct": plan.residual_risk, "risk_reduced_by_month": plan.baseline_comparison.get("milp", {}).get("risk_reduced_by_month", {}), "created_at": iso(plan.created_at),
        } if plan else None,
        "status_labels": STATUS_LABELS,
    }


@router.get("/ecosystem-scale")
def ecosystem_scale(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    g = graph_engine.build_graph(st.snap)
    shared = graph_engine.shared_dependencies(g)
    tiers = graph_engine.infer_tiers(g, set())
    max_depth = max(tiers.values(), default=0)
    by_type: dict[str, int] = {}
    for n in st.snap.nodes.values():
        by_type[n.entity_type] = by_type.get(n.entity_type, 0) + 1
    alg: dict[str, int] = {}
    for s in st.snap.suppliers.values():
        for a in s.assets:
            if a.open_vulnerability:
                alg[a.algorithm] = alg.get(a.algorithm, 0) + 1
    return {
        "metrics": st.metrics,
        "graph_depth_tiers": max_depth,
        "entities_by_type": by_type,
        "shared_dependencies": [{"name": st.snap.nodes[x["node_id"]].name, "consumers": len(x["consumers"]), "supplier_consumers": x["supplier_consumers"]} for x in shared[:15]],
        "vulnerable_by_algorithm": alg,
        "relationship_count": len(st.snap.edges),
    }


@router.get("/confidence")
def confidence_overview(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    rows, sources, expired, missing, contradictory = [], {}, [], [], []
    for sid, sc in st.scores.items():
        s = st.snap.suppliers[sid]
        c = sc.confidence
        for ct in c.contributions:
            key = ct.evidence_type
            sources.setdefault(key, {"valid": 0, "expired": 0, "rejected": 0, "strength_sum": 0.0})
            sources[key][ct.status] += 1
            sources[key]["strength_sum"] += ct.strength
            if ct.status == "expired":
                expired.append({"supplier_id": sid, "supplier_name": s.name, "evidence_id": ct.evidence_id, "title": ct.title, "type": ct.evidence_type})
        if not s.evidence:
            missing.append({"supplier_id": sid, "supplier_name": s.name, "criticality": s.criticality, "missing": ["all evidence"]})
        elif c.missing_scope:
            missing.append({"supplier_id": sid, "supplier_name": s.name, "criticality": s.criticality, "missing": c.missing_scope})
        for note in c.contradictions:
            contradictory.append({"supplier_id": sid, "supplier_name": s.name, "note": note})
        rows.append({
            "supplier_id": sid, "name": s.name, "tier": s.tier, "criticality": s.criticality, "score": c.score, "level": c.level,
            "strength": c.strength, "freshness": c.freshness, "coverage": c.coverage, "completeness": c.completeness,
            "contradictions": c.contradiction_count, "expired": c.expired_count, "risk_score": sc.risk_score, "risk_category": sc.risk_category,
            "explanation": c.explanation, "evidence_count": len(s.evidence),
        })
    rows.sort(key=lambda r: r["score"])
    with_evidence = sum(1 for s in st.snap.suppliers.values() if any(e for e in s.evidence))
    total = len(st.snap.suppliers) or 1
    quadrant = [{"supplier_id": r["supplier_id"], "name": r["name"], "risk": r["risk_score"], "confidence": r["score"], "criticality": r["criticality"]} for r in rows]
    return {
        "coverage_pct": round(100 * with_evidence / total, 1),
        "avg_confidence": st.metrics["avg_confidence"],
        "distribution": st.metrics["confidence_distribution"],
        "source_breakdown": [{"type": k, **{kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()}} for k, v in sorted(sources.items())],
        "expired": expired,
        "missing": sorted(missing, key=lambda m: -m["criticality"])[:60],
        "contradictory": contradictory,
        "suppliers": rows,
        "risk_confidence_quadrant": quadrant,
        "model": st.snap.confidence_config,
        "principles": [
            "Risk and confidence are separate measures.",
            "Missing evidence never increases confidence and is never treated as safe.",
            "Self-declarations carry low weight and are not independent verification.",
            "A valid ML-DSA signature proves record origin and integrity, not the truth of every claim.",
        ],
    }


@router.get("/confidence/{supplier_id}")
def confidence_detail(supplier_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    st = state(db, principal)
    return {"supplier": supplier_row(s, st.scores[s.id]), "confidence": asdict(st.scores[s.id].confidence), "model": st.snap.confidence_config}


@router.get("/lifetime")
def lifetime(scenario: str | None = None, z: float | None = Query(None, ge=1, le=50), principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    cfg = dict(st.snap.lifetime_scenario)
    if scenario:
        if scenario not in cfg["scenarios"]:
            raise HTTPException(422, "Unknown scenario")
        cfg = {**cfg, "active": scenario}
    zval = life_engine.active_z(cfg, z)
    bands = cfg["urgency_bands"]
    sup_rows, hndl_assets = [], []
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for s in st.snap.suppliers.values():
        res = life_engine.assess_supplier(s, zval, bands)
        counts[res.urgency] += 1
        sup_rows.append({
            "supplier_id": s.id, "name": s.name, "tier": s.tier, "criticality": s.criticality, "data_sensitivity": s.data_sensitivity,
            "x": res.x, "y": res.y, "z": res.z, "margin": res.margin, "urgency": res.urgency, "reason": res.reason, "hndl_assets": res.hndl_assets,
            "risk_score": st.scores[s.id].risk_score, "inventory_known": bool(s.assets),
        })
        for al in res.assets:
            if al.urgency in ("critical", "high"):
                hndl_assets.append({"supplier_id": s.id, "supplier_name": s.name, **asdict(al)})
    sup_rows.sort(key=lambda r: -r["margin"])
    hndl_assets.sort(key=lambda a: (-a["margin"], not a["hndl_relevant"]))
    return {
        "z": zval,
        "scenario": cfg["active"] if z is None else "custom",
        "scenarios": cfg["scenarios"],
        "bands": bands,
        "urgency_counts": counts,
        "suppliers": sup_rows,
        "hndl_assets": hndl_assets[:300],
        "hndl_asset_total": len(hndl_assets),
        "explanation": "Mosca's inequality X + Y > Z: if migration time (X) plus required confidentiality lifetime (Y) exceeds the time until a "
                       "cryptographically relevant quantum computer may exist (Z), data harvested today could be decrypted while it still matters. "
                       "Z is an uncertain planning scenario, not a prediction.",
    }


@router.get("/network")
def network(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    g = graph_engine.build_graph(st.snap)
    shared = {x["node_id"]: x for x in graph_engine.shared_dependencies(g)}
    spof_nodes = set()
    nodes = []
    for n in st.snap.nodes.values():
        sc = st.scores.get(n.supplier_id) if n.supplier_id else None
        s = st.snap.suppliers.get(n.supplier_id) if n.supplier_id else None
        if sc and sc.blast and sc.blast.spof_for:
            spof_nodes.add(n.id)
        nodes.append({
            "id": n.id, "name": n.name, "entity_type": n.entity_type, "criticality": n.criticality, "supplier_id": n.supplier_id,
            "tier": s.tier if s else None,
            "risk_score": sc.risk_score if sc else None, "risk_category": sc.risk_category if sc else None,
            "status": sc.status if sc else None, "confidence_level": sc.confidence.level if sc else None,
            "blast_score": sc.blast.score if sc and sc.blast else None, "open_vulnerable": sc.open_vulnerable if sc else None,
            "shared": n.id in shared, "shared_consumers": len(shared[n.id]["consumers"]) if n.id in shared else 0,
            "spof": bool(sc and sc.blast and sc.blast.spof_for),
            "key": bool(s and (s.criticality >= 5 or (s.criticality >= 4 and (sc.risk_category in ("critical", "high") or n.id in shared)) or sc.risk_category == "critical" or (n.id in shared and len(shared[n.id]["consumers"]) >= 3))) if s else True,
        })
    edges = [{"id": e.id, "source": e.source, "target": e.target, "relationship_type": e.relationship_type, "strength": e.strength, "redundant": e.redundant} for e in st.snap.edges]
    return {"nodes": nodes, "edges": edges, "shared_count": len(shared), "spof_count": len(spof_nodes), "is_demo": st.snap.is_demo}


@router.get("/network/blast/{entity_id}")
def blast(entity_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    if entity_id not in st.snap.nodes:
        raise HTTPException(404, "Entity not found")
    g = graph_engine.build_graph(st.snap)
    node = st.snap.nodes[entity_id]
    exposure = 1.0
    sc = None
    if node.supplier_id:
        sc = st.scores[node.supplier_id]
        from ..engines.scoring import crypto_exposure

        exposure = crypto_exposure(st.snap.suppliers[node.supplier_id])
    b = graph_engine.blast_radius(g, entity_id, exposure, st.snap.blast_config)
    up = g.upstream(entity_id)
    critical_targets = {nid for nid, n in st.snap.nodes.items() if n.entity_type == "business_service" and n.criticality >= 4}
    paths = g.paths_to(entity_id, critical_targets, limit=8)
    return {
        "entity": {"id": node.id, "name": node.name, "entity_type": node.entity_type, "supplier_id": node.supplier_id},
        "score": b.score, "raw": b.raw, "exposure": b.exposure, "structural_factor": b.structural_factor,
        "downstream": [{"id": a["node_id"], "name": st.snap.nodes[a["node_id"]].name, "entity_type": st.snap.nodes[a["node_id"]].entity_type,
                        "criticality": st.snap.nodes[a["node_id"]].criticality, "strength": a["strength"], "contribution": a["contribution"]} for a in b.affected_nodes],
        "upstream": [{"id": nid, "name": st.snap.nodes[nid].name, "entity_type": st.snap.nodes[nid].entity_type, "hops": h} for nid, h in sorted(up.items(), key=lambda kv: kv[1])],
        "affected_services": [{"id": n, "name": st.snap.nodes[n].name, "criticality": st.snap.nodes[n].criticality} for n in b.affected_services],
        "affected_applications": [{"id": n, "name": st.snap.nodes[n].name, "criticality": st.snap.nodes[n].criticality} for n in b.affected_applications],
        "affected_suppliers": [{"id": n, "name": st.snap.nodes[n].name} for n in b.affected_suppliers],
        "spof_for": [{"id": n, "name": st.snap.nodes[n].name} for n in b.spof_for],
        "critical_paths": [{"nodes": [{"id": x, "name": st.snap.nodes[x].name} for x in p], "strength": round(s, 3)} for p, s in paths],
        "risk_score": sc.risk_score if sc else None,
        "model": "Blast = 100 x (1 - exp(-sum(criticality/5 x path_strength x exposure) / k)); proposed, configurable model.",
        "saturation_k": st.snap.blast_config.get("saturation"),
    }


@router.get("/risk")
def risk(tier: int | None = None, criticality: int | None = None, status: str | None = None, category: str | None = None,
         principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    rows = []
    for sc in sorted(st.scores.values(), key=lambda s: -s.risk_score):
        s = sups[sc.supplier_id]
        if tier and s.tier != tier or criticality and s.criticality != criticality or status and sc.status != status or category and sc.risk_category != category:
            continue
        rows.append(supplier_row(s, sc) | {"factors": sc.factors, "explanation": sc.explanation, "recommended_actions": sc.recommended_actions})
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    critical_deps = []
    for sc in sorted(st.scores.values(), key=lambda s: -(s.blast.score if s.blast else 0)):
        if sc.blast and sc.blast.spof_for and sc.open_vulnerable:
            critical_deps.append({"supplier_id": sc.supplier_id, "name": sups[sc.supplier_id].name, "blast_radius": sc.blast.score,
                                  "spof_for": [st.snap.nodes[n].name for n in sc.blast.spof_for][:6], "risk_score": sc.risk_score})
    hist: dict[int, int] = {}
    for sc in st.scores.values():
        b = int(sc.risk_score // 10) * 10
        hist[b] = hist.get(b, 0) + 1
    return {
        "items": rows,
        "distribution": st.metrics["risk_distribution"],
        "histogram": [{"bucket": f"{b}-{b + 9}", "count": hist.get(b, 0)} for b in range(0, 100, 10)],
        "critical_dependencies": critical_deps[:12],
        "trend": _trend(db, principal.organisation_id),
        "weights": st.snap.risk_weights,
        "thresholds": st.snap.risk_thresholds,
        "factor_labels": FACTOR_LABELS,
        "disclaimer": "Configurable weighted model defined by Quantum Nexus. Not an official NIST or standards-body formula.",
    }


@router.get("/risk/{supplier_id}")
def risk_detail(supplier_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    st = state(db, principal)
    sc = st.scores[s.id]
    rank = sorted(st.scores.values(), key=lambda x: -x.risk_score).index(sc) + 1
    return {"supplier": supplier_row(s, sc), "rank": rank, "of": len(st.scores), "detail": score_detail(sc, st.snap.nodes), "weights": st.snap.risk_weights}
