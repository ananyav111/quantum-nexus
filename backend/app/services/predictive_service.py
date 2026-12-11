"""Phase 6 Services: Early Warning System, Predictive Forecasting Persistence, and Digital Twin Builder."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..engines import graph as graph_engine
from ..engines import predictive as predictive_engine
from ..engines import whatif as whatif_engine
from ..engines.industries import get_industry_template
from ..models import (
    CryptographicAsset,
    CryptoDiscovery,
    Dependency,
    EarlyWarningAlert,
    Entity,
    EvidenceTask,
    Organisation,
    PredictionSnapshot,
    RiskSnapshot,
    SimulationScenario,
    Supplier,
)
from ..security import Principal
from ..serializers import iso
from ..services.pipeline import OrgState
from ..services.snapshot import effective_config, get_org_settings

ALERT_STATUSES = ("new", "acknowledged", "investigating", "resolved", "dismissed")
ALERT_SEVERITIES = ("informational", "low", "medium", "high", "critical")

ALERT_CATEGORY_LABELS = {
    "cert_expiry": "Certificate Expiry Approaching / Overdue",
    "critical_app_vuln_crypto": "Critical App Using Quantum-Vulnerable Crypto",
    "critical_supplier_unknown": "Critical Supplier Unknown Cryptographic Posture",
    "service_unverified_supplier": "Business Service Depends on Unverified Supplier",
    "app_missing_inventory": "Incomplete Cryptographic Inventory on Application",
    "delayed_pqc_migration": "Delayed Post-Quantum Migration",
    "app_missing_evidence": "High-Impact Application Lacks Supporting Evidence",
    "dependency_concentration": "Critical Dependency Concentration / SPOF",
}


def _tz(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def alert_row(a: EarlyWarningAlert, supplier_name: str = "") -> dict[str, Any]:
    return {
        "id": a.id,
        "alert_key": a.alert_key,
        "category": a.category,
        "category_label": ALERT_CATEGORY_LABELS.get(a.category, a.category.replace("_", " ").title()),
        "title": a.title,
        "description": a.description,
        "severity": a.severity,
        "status": a.status,
        "confidence_level": a.confidence_level,
        "affected_asset_name": a.affected_asset_name,
        "supplier_id": a.supplier_id,
        "supplier_name": supplier_name,
        "application_entity_id": a.application_entity_id,
        "service_entity_id": a.service_entity_id,
        "supporting_evidence": a.supporting_evidence,
        "missing_info": a.missing_info,
        "recommended_action": a.recommended_action,
        "detected_at": iso(a.detected_at),
        "updated_at": iso(a.created_at),
        "reviewer_notes": a.reviewer_notes,
    }


def evaluate_early_warnings(db: Session, principal: Principal, st: OrgState) -> list[dict[str, Any]]:
    """Deterministically evaluate real workspace records into deduplicated EarlyWarningAlert records."""
    org_id = principal.organisation_id
    now = datetime.now(timezone.utc)
    entities = list(db.scalars(select(Entity).where(Entity.organisation_id == org_id)))
    ent_by_id = {e.id: e for e in entities}
    apps = [e for e in entities if e.entity_type == "application"]
    services = [e for e in entities if e.entity_type == "business_service"]
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)))
    deps = list(db.scalars(select(Dependency).where(Dependency.organisation_id == org_id)))
    discoveries = list(db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id)))
    ev_tasks = list(db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)))

    g = graph_engine.build_graph(st.snap)
    candidates: list[dict[str, Any]] = []

    # 1. Certificate expiry within 90 days (or already expired)
    for asset in assets:
        exp = _tz(asset.cert_expires_at)
        if exp and exp <= now + timedelta(days=90):
            days_left = int((exp - now).total_seconds() // 86400)
            sev = "critical" if days_left <= 0 else ("high" if days_left <= 30 else "medium")
            sup = sups.get(asset.supplier_id)
            candidates.append({
                "alert_key": f"cert_expiry:asset:{asset.id}",
                "category": "cert_expiry",
                "title": f"Certificate '{asset.asset_name}' {'expired' if days_left <= 0 else f'expires in {days_left}d'}",
                "description": (
                    f"{asset.asset_name} ({asset.algorithm}) linked to {sup.name if sup else 'supplier'} "
                    f"reaches expiry on {exp.date().isoformat()}. Certificate renewal should evaluate PQC/hybrid readiness."
                ),
                "severity": sev,
                "confidence_level": "high" if asset.verification_status == "verified" else "medium",
                "affected_asset_name": asset.asset_name,
                "supplier_id": asset.supplier_id,
                "supporting_evidence": f"Asset record #{asset.id} ({asset.algorithm}, expires {exp.date().isoformat()}).",
                "missing_info": "" if asset.verification_status == "verified" else "Certificate chain verification is incomplete.",
                "recommended_action": f"Plan certificate rotation for {asset.asset_name} with crypto-agile or hybrid PQC configuration prior to {exp.date().isoformat()}.",
            })

    # 2. Critical applications still relying on quantum-vulnerable public-key cryptography
    app_entity_vuln: dict[int, list[str]] = {}
    for d in discoveries:
        if d.application_entity_id and d.quantum_vulnerable and d.status != "rejected":
            app_entity_vuln.setdefault(d.application_entity_id, []).append(f"{d.asset_name} ({d.algorithm})")
    for dep in deps:
        src = ent_by_id.get(dep.source_entity_id)
        tgt = ent_by_id.get(dep.target_entity_id)
        if src and tgt and tgt.entity_type == "application" and src.supplier_id in st.scores:
            sc = st.scores[src.supplier_id]
            if sc.open_vulnerable > 0:
                app_entity_vuln.setdefault(tgt.id, []).append(f"{src.name}: {sc.open_vulnerable} open vulnerable asset(s)")
    for app in apps:
        findings = app_entity_vuln.get(app.id, [])
        if app.criticality >= 4 and findings:
            candidates.append({
                "alert_key": f"critical_app_vuln_crypto:app:{app.id}",
                "category": "critical_app_vuln_crypto",
                "title": f"Critical application '{app.name}' relies on quantum-vulnerable crypto",
                "description": f"Criticality {app.criticality}/5 application '{app.name}' is associated with {len(findings)} vulnerable cryptographic finding(s): {', '.join(findings[:3])}.",
                "severity": "critical" if app.criticality == 5 else "high",
                "confidence_level": "high" if any(d.application_entity_id == app.id and d.status == "approved" for d in discoveries) else "medium",
                "affected_asset_name": app.name,
                "application_entity_id": app.id,
                "supporting_evidence": "; ".join(findings[:4]),
                "missing_info": "",
                "recommended_action": f"Prioritise key-exchange and signature migration for '{app.name}' toward NIST FIPS 203 (ML-KEM) / FIPS 204 (ML-DSA).",
            })

    # 3. Critical supplier with unknown cryptographic posture
    for sid, sc in st.scores.items():
        sup = sups.get(sid)
        if not sup:
            continue
        if sup.criticality >= 4 and (not sup.assessed or sc.confidence.level in ("unknown", "low") or sc.asset_total == 0):
            candidates.append({
                "alert_key": f"critical_supplier_unknown:sup:{sid}",
                "category": "critical_supplier_unknown",
                "title": f"Critical supplier '{sup.name}' has unknown/low-confidence PQC posture",
                "description": (
                    f"{sup.name} has criticality {sup.criticality}/5, confidence {sc.confidence.score}/100 ({sc.confidence.level}), "
                    f"and {sc.asset_total} catalogued cryptographic asset(s). Limited visibility creates blind HNDL exposure."
                ),
                "severity": "high" if sup.criticality == 5 or not sup.assessed else "medium",
                "confidence_level": sc.confidence.level,
                "affected_asset_name": sup.name,
                "supplier_id": sid,
                "supporting_evidence": f"Supplier confidence {sc.confidence.score}/100; assessed={sup.assessed}; assets={sc.asset_total}.",
                "missing_info": "; ".join(x.replace("_", " ") for x in sc.confidence.missing_scope[:3]) if sc.confidence.missing_scope else "CBOM, certificate inventory, or independent scan missing.",
                "recommended_action": f"Issue a cryptographic evidence request and schedule review for {sup.name}.",
            })

    # 4. Business service depending on unverified supplier
    for svc in services:
        unverified_upstream: list[tuple[int, str]] = []
        # Check direct or 2-hop upstream supplier nodes
        visited = set()
        queue = [svc.id]
        while queue:
            cur = queue.pop(0)
            for edge in g.inc.get(cur, []):
                u = edge.source
                if u in visited:
                    continue
                visited.add(u)
                queue.append(u)
                ent = ent_by_id.get(u)
                if ent and ent.supplier_id and ent.supplier_id in st.scores:
                    sc = st.scores[ent.supplier_id]
                    if sc.confidence.level in ("unknown", "low") or not st.snap.suppliers[ent.supplier_id].assessed:
                        unverified_upstream.append((ent.supplier_id, ent.name))
        if unverified_upstream:
            first_sid, first_name = unverified_upstream[0]
            candidates.append({
                "alert_key": f"service_unverified_supplier:svc:{svc.id}",
                "category": "service_unverified_supplier",
                "title": f"Service '{svc.name}' relies on {len(unverified_upstream)} unverified supplier(s)",
                "description": f"Business service '{svc.name}' depends upstream on unverified/low-confidence supplier(s): {', '.join(n for _, n in unverified_upstream[:4])}.",
                "severity": "high" if svc.criticality >= 4 else "medium",
                "confidence_level": "medium",
                "affected_asset_name": svc.name,
                "supplier_id": first_sid,
                "service_entity_id": svc.id,
                "supporting_evidence": f"Upstream unverified nodes: {', '.join(n for _, n in unverified_upstream[:5])}.",
                "missing_info": "Verified PQC attestation or CBOM from upstream service providers.",
                "recommended_action": f"Obtain cryptographic verification from {first_name} and verify failover/SLAs for '{svc.name}'.",
            })

    # 5. Incomplete cryptographic inventory for critical / mapped applications
    covered_app_ids = {d.application_entity_id for d in discoveries if d.application_entity_id and d.status == "approved"}
    for app in apps:
        if app.id not in covered_app_ids and app.criticality >= 3:
            candidates.append({
                "alert_key": f"app_missing_inventory:app:{app.id}",
                "category": "app_missing_inventory",
                "title": f"Incomplete cryptographic inventory for '{app.name}'",
                "description": f"Application '{app.name}' (criticality {app.criticality}/5) has no approved Cryptographic Discovery records linked.",
                "severity": "high" if app.criticality >= 4 else "medium",
                "confidence_level": "high",
                "affected_asset_name": app.name,
                "application_entity_id": app.id,
                "supporting_evidence": "0 approved CryptoDiscovery items mapped to this application entity.",
                "missing_info": "CBOM JSON, X.509 certificate, or TLS cipher configuration upload needed.",
                "recommended_action": f"Upload CBOM or certificate evidence for '{app.name}' in Smart Discovery and approve verified findings.",
            })

    # 6. Delayed PQC migration (overdue migration_target_date or high-risk HNDL with zero progress)
    today = now.date()
    for sid, sc in st.scores.items():
        sup = sups.get(sid)
        if not sup:
            continue
        overdue = bool(sup.migration_target_date and sup.migration_target_date < today and sc.open_vulnerable > 0)
        stalled_hndl = bool(sc.open_vulnerable > 0 and sc.migration_progress < 15 and sc.lifetime.urgency in ("critical", "high"))
        if overdue or stalled_hndl:
            reason = (
                f"Target date {sup.migration_target_date.isoformat()} passed with {sc.open_vulnerable} vulnerable asset(s) open"
                if overdue and sup.migration_target_date
                else f"Mosca HNDL exposure flagged while migration progress remains {round(sc.migration_progress)}%"
            )
            candidates.append({
                "alert_key": f"delayed_pqc_migration:sup:{sid}",
                "category": "delayed_pqc_migration",
                "title": f"Delayed PQC migration for '{sup.name}'",
                "description": f"{sup.name}: {reason}. Delayed remediation widens the Harvest-Now-Decrypt-Later risk window.",
                "severity": "critical" if overdue and sup.criticality >= 4 else "high",
                "confidence_level": sc.confidence.level if sc.confidence.level != "unknown" else "medium",
                "affected_asset_name": sup.name,
                "supplier_id": sid,
                "supporting_evidence": reason,
                "missing_info": "" if sup.migration_target_date else "No supplier migration target date recorded.",
                "recommended_action": f"Schedule Wave 1/2 PQC upgrade milestones for {sup.name} in Upgrade Priorities and track vendor SLA.",
            })

    # 7. High-impact application without supporting evidence
    approved_ev_apps = {t.application_entity_id for t in ev_tasks if t.application_entity_id and t.status == "approved"}
    for app in apps:
        if app.criticality >= 4 and app.id not in approved_ev_apps:
            candidates.append({
                "alert_key": f"app_missing_evidence:app:{app.id}",
                "category": "app_missing_evidence",
                "title": f"High-impact app '{app.name}' lacks approved supporting evidence",
                "description": f"Criticality {app.criticality}/5 application '{app.name}' has no reviewer-approved Evidence Checklist item.",
                "severity": "medium",
                "confidence_level": "high",
                "affected_asset_name": app.name,
                "application_entity_id": app.id,
                "supporting_evidence": "0 approved EvidenceTask entries linked to application.",
                "missing_info": "Approved security policy, key-management doc, or cryptographic inventory proof.",
                "recommended_action": f"Create/submit an evidence artifact for '{app.name}' in the Evidence Checklist.",
            })

    # 8. Emerging concentration of critical dependencies (SPOF / high blast radius)
    for sid, sc in st.scores.items():
        sup = sups.get(sid)
        if not sup or not sc.blast:
            continue
        affected_svcs = len(sc.blast.affected_services)
        affected_apps = len(sc.blast.affected_applications)
        if sc.blast.score >= 55 or affected_svcs >= 2 or (affected_apps >= 2 and sup.criticality >= 4):
            candidates.append({
                "alert_key": f"dependency_concentration:sup:{sid}",
                "category": "dependency_concentration",
                "title": f"Dependency concentration around '{sup.name}'",
                "description": (
                    f"{sup.name} has blast radius {round(sc.blast.score, 1)}/100 reaching "
                    f"{affected_apps} application(s) and {affected_svcs} business service(s)."
                ),
                "severity": "critical" if sc.blast.score >= 75 and sc.risk_score >= 65 else ("high" if sc.blast.score >= 60 else "medium"),
                "confidence_level": "high",
                "affected_asset_name": sup.name,
                "supplier_id": sid,
                "supporting_evidence": f"Graph blast score {round(sc.blast.score, 1)} across {affected_apps} apps / {affected_svcs} services.",
                "missing_info": "",
                "recommended_action": f"Evaluate failover/secondary suppliers for {sup.name} and run a 'supplier_unavailable' What-If simulation.",
            })

    existing = {
        a.alert_key: a
        for a in db.scalars(select(EarlyWarningAlert).where(EarlyWarningAlert.organisation_id == org_id))
    }
    seen_keys: set[str] = set()
    for c in candidates:
        k = c["alert_key"]
        seen_keys.add(k)
        if k in existing:
            row = existing[k]
            row.title = c["title"]
            row.description = c["description"]
            row.severity = c["severity"]
            row.confidence_level = c["confidence_level"]
            row.supporting_evidence = c["supporting_evidence"]
            row.missing_info = c.get("missing_info", "")
            row.recommended_action = c["recommended_action"]
        else:
            db.add(
                EarlyWarningAlert(
                    organisation_id=org_id,
                    alert_key=k,
                    category=c["category"],
                    title=c["title"],
                    description=c["description"],
                    severity=c["severity"],
                    status="new",
                    confidence_level=c["confidence_level"],
                    affected_asset_name=c["affected_asset_name"],
                    supplier_id=c.get("supplier_id"),
                    application_entity_id=c.get("application_entity_id"),
                    service_entity_id=c.get("service_entity_id"),
                    supporting_evidence=c["supporting_evidence"],
                    missing_info=c.get("missing_info", ""),
                    recommended_action=c["recommended_action"],
                    detected_at=now,
                )
            )
    db.flush()

    rows = list(
        db.scalars(
            select(EarlyWarningAlert)
            .where(EarlyWarningAlert.organisation_id == org_id)
            .order_by(desc(EarlyWarningAlert.detected_at), desc(EarlyWarningAlert.id))
        )
    )
    return [alert_row(r, sups[r.supplier_id].name if r.supplier_id in sups else "") for r in rows]


def generate_and_save_forecast(
    db: Session,
    principal: Principal,
    st: OrgState,
    horizon_months: int = 6,
    *,
    persist: bool = True,
) -> dict[str, Any]:
    org_id = principal.organisation_id
    snaps = [
        {
            "date": r.captured_on.isoformat(),
            "avg_risk": r.avg_risk,
            "avg_confidence": r.avg_confidence,
            "migration_progress": r.readiness_pct,
            "readiness_pct": r.readiness_pct,
            "vulnerable_assets": r.vulnerable_assets,
        }
        for r in db.scalars(select(RiskSnapshot).where(RiskSnapshot.organisation_id == org_id).order_by(RiskSnapshot.captured_on))
    ]
    assets_list = [
        {
            "id": a.id,
            "asset_name": a.asset_name,
            "algorithm": a.algorithm,
            "quantum_vulnerable": a.quantum_vulnerable,
            "migration_status": a.migration_status,
            "cert_expires_at": a.cert_expires_at,
        }
        for a in db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id))
    ]
    ev_tasks = list(db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)))
    m = st.metrics
    analysis = predictive_engine.run_predictive_analysis(
        snapshots=snaps,
        assets=assets_list,
        total_suppliers=m["total_suppliers"],
        assessed_suppliers=m["assessed_suppliers"],
        critical_suppliers=sum(1 for s in st.snap.suppliers.values() if s.criticality >= 4),
        high_risk_suppliers=sum(1 for sc in st.scores.values() if sc.risk_category in ("critical", "high")),
        ev_tasks_total=len(ev_tasks),
        ev_tasks_approved=sum(1 for t in ev_tasks if t.status == "approved"),
        horizon_months=horizon_months,
    )
    if persist:
        rec = PredictionSnapshot(
            organisation_id=org_id,
            horizon_months=horizon_months,
            sufficient_data=analysis["sufficient_data"],
            methodology=analysis["methodology"],
            confidence_level=analysis["confidence_level"],
            summary=analysis["summary"],
            forecasts=analysis["forecasts"],
            assumptions=analysis["assumptions"],
            limitations=analysis["limitations"],
            created_by=principal.user.id,
        )
        db.add(rec)
        db.flush()
        analysis["prediction_id"] = rec.id
        analysis["generated_at"] = iso(rec.created_at)
    return analysis


def build_digital_twin(
    db: Session,
    principal: Principal,
    st: OrgState,
    scenario_id: int | None = None,
) -> dict[str, Any]:
    """Assemble the live Quantum Readiness Digital Twin directly from database & analytical engines."""
    org_id = principal.organisation_id
    org = db.get(Organisation, org_id)
    ind = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)

    entities = list(db.scalars(select(Entity).where(Entity.organisation_id == org_id)))
    deps = list(db.scalars(select(Dependency).where(Dependency.organisation_id == org_id)))
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)))
    discoveries = list(db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id, CryptoDiscovery.status == "approved")))
    ev_tasks = list(db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)))
    alerts = list(
        db.scalars(
            select(EarlyWarningAlert)
            .where(EarlyWarningAlert.organisation_id == org_id, EarlyWarningAlert.status.notin_(["resolved", "dismissed"]))
            .order_by(desc(EarlyWarningAlert.detected_at))
        )
    )

    propagation = predictive_engine.propagate_risk(st.snap, st.scores)
    prop_by_id = {n["node_id"]: n for n in propagation["nodes"]}

    # Algorithm breakdown (live)
    pqc_ready = sum(1 for a in assets if not a.quantum_vulnerable or a.migration_status in ("migrated", "verified"))
    vuln_open = sum(1 for a in assets if a.quantum_vulnerable and a.migration_status not in ("migrated", "verified"))
    disc_vuln = sum(1 for d in discoveries if d.quantum_vulnerable)
    disc_pqc = sum(1 for d in discoveries if not d.quantum_vulnerable)

    algo_counts: dict[str, dict[str, Any]] = {}
    for a in assets:
        entry = algo_counts.setdefault(a.algorithm, {"algorithm": a.algorithm, "count": 0, "quantum_vulnerable": a.quantum_vulnerable})
        entry["count"] += 1
    for d in discoveries:
        entry = algo_counts.setdefault(d.algorithm, {"algorithm": d.algorithm, "count": 0, "quantum_vulnerable": d.quantum_vulnerable})
        entry["count"] += 1

    # Evidence coverage
    approved_tasks = sum(1 for t in ev_tasks if t.status == "approved")
    evidence_pct = round((approved_tasks / len(ev_tasks)) * 100, 1) if ev_tasks else 0.0

    # Layer summary for Executive & Technical views
    layers: dict[str, list[dict[str, Any]]] = {
        "business_service": [],
        "application": [],
        "supplier": [],
        "infrastructure": [],
    }
    for e in entities:
        pnode = prop_by_id.get(e.id, {})
        bucket = e.entity_type if e.entity_type in layers else "infrastructure"
        sup_obj = sups.get(e.supplier_id) if e.supplier_id else None
        sc = st.scores.get(e.supplier_id) if e.supplier_id else None
        layers[bucket].append({
            "entity_id": e.id,
            "name": e.name,
            "entity_type": e.entity_type,
            "criticality": e.criticality,
            "supplier_id": e.supplier_id,
            "direct_risk": pnode.get("direct_risk", 0.0),
            "indirect_risk": pnode.get("indirect_risk", 0.0),
            "combined_risk": pnode.get("combined_risk", 0.0),
            "risk_category": pnode.get("risk_category", "low"),
            "confidence_level": sc.confidence.level if sc else ("medium" if bucket == "application" else "unknown"),
            "industry": sup_obj.industry if sup_obj else ind["label"],
            "propagated_paths": [[pt["name"] for pt in x.get("path", [])] for x in pnode.get("propagated_from", [])[:2]],
        })

    # High-risk dependency paths
    risk_paths: list[dict[str, Any]] = []
    for pnode in propagation["nodes"]:
        if pnode["indirect_risk"] >= 25 or pnode["combined_risk"] >= 50:
            for src in pnode["propagated_from"][:2]:
                risk_paths.append({
                    "target_node_id": pnode["node_id"],
                    "target_name": pnode["name"],
                    "target_type": pnode["entity_type"],
                    "source_name": src["source_name"],
                    "propagated_risk": src["propagated_score"],
                    "path_names": [pt["name"] for pt in src.get("path", [])],
                })
    risk_paths.sort(key=lambda x: -x["propagated_risk"])

    forecast = generate_and_save_forecast(db, principal, st, horizon_months=6, persist=False)

    # Optional simulated comparison state (never mutates database)
    saved_scenarios = list(
        db.scalars(
            select(SimulationScenario)
            .where(SimulationScenario.organisation_id == org_id)
            .order_by(desc(SimulationScenario.updated_at), desc(SimulationScenario.id))
            .limit(20)
        )
    )
    sim_overlay = None
    active_scenario = None
    if scenario_id is not None:
        active_scenario = next((scn for scn in saved_scenarios if scn.id == scenario_id), None)
        if active_scenario:
            cfg = effective_config(get_org_settings(db, org_id))
            from ..engines.defaults import SCHEDULER_DEFAULTS
            res = whatif_engine.run(
                st.snap,
                st.scores,
                active_scenario.changes,
                SCHEDULER_DEFAULTS,
                cfg["financial_defaults"],
            )
            sim_overlay = {
                "scenario_id": active_scenario.id,
                "name": active_scenario.name,
                "description": active_scenario.description,
                "baseline": res["baseline"],
                "simulated": res["simulated"],
                "supplier_deltas": res["supplier_deltas"],
                "disrupted_services": res["disrupted_services"],
                "notes": res["notes"],
                "is_simulated": True,
                "disclaimer": res["disclaimer"],
            }

    m = st.metrics
    total_crypto = pqc_ready + vuln_open + disc_vuln + disc_pqc
    readiness_pct = round(((pqc_ready + disc_pqc) / total_crypto) * 100, 1) if total_crypto else 0.0

    return {
        "organisation": st.snap.organisation_name,
        "industry": ind["label"],
        "is_demo": st.snap.is_demo,
        "generated_at": iso(datetime.now(timezone.utc)),
        "summary": {
            "avg_risk": m["avg_risk"],
            "avg_confidence": m["avg_confidence"],
            "readiness_pct": readiness_pct,
            "suppliers_total": m["total_suppliers"],
            "services_total": len(layers["business_service"]),
            "applications_total": len(layers["application"]),
            "crypto_assets_total": len(assets) + len(discoveries),
            "vulnerable_crypto_open": vuln_open + disc_vuln,
            "pqc_ready_assets": pqc_ready + disc_pqc,
            "evidence_completion_pct": evidence_pct,
            "open_early_warnings": len(alerts),
        },
        "layers": layers,
        "edges": [
            {
                "id": d.id,
                "source": d.source_entity_id,
                "target": d.target_entity_id,
                "relationship_type": d.relationship_type,
                "criticality": d.criticality,
                "strength": d.strength,
            }
            for d in deps
        ],
        "algorithms": sorted(algo_counts.values(), key=lambda x: (-int(x["quantum_vulnerable"]), -x["count"])),
        "high_risk_paths": risk_paths[:12],
        "early_warnings": [alert_row(a, sups[a.supplier_id].name if a.supplier_id in sups else "") for a in alerts[:10]],
        "forecast": forecast,
        "saved_scenarios": [
            {
                "id": scn.id,
                "name": scn.name,
                "description": scn.description,
                "baseline_summary": scn.baseline_summary,
                "simulated_summary": scn.simulated_summary,
                "updated_at": iso(scn.updated_at),
            }
            for scn in saved_scenarios
        ],
        "simulation_overlay": sim_overlay,
        "disclaimer": (
            "The Digital Twin reflects live records in this organisation workspace. Propagated risk represents "
            "potential operational exposure across mapped dependencies, not confirmed compromise."
        ),
    }
