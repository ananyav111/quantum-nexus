"""Load an organisation's ecosystem from the database into an in-memory Snapshot."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..engines import defaults as D
from ..engines.model import AssetSnap, CompatSnap, EdgeSnap, EvidenceSnap, NodeSnap, Snapshot, SupplierSnap
from ..models import (
    Assessment,
    CompatibilityTest,
    CryptographicAsset,
    Dependency,
    Entity,
    Evidence,
    Organisation,
    OrgSettings,
    Supplier,
)


def _tz(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_org_settings(db: Session, org_id: int) -> OrgSettings:
    st = db.get(OrgSettings, org_id)
    if st is None:
        st = OrgSettings(organisation_id=org_id, risk_weights={}, confidence_config={}, lifetime_scenario={}, monitoring_schedule={}, financial_defaults={}, blast_config={})
        db.add(st)
        db.flush()
    return st


def effective_config(st: OrgSettings) -> dict:
    return {
        "risk_weights": D.merged(D.RISK_WEIGHTS, st.risk_weights.get("weights") if st.risk_weights else None),
        "risk_thresholds": D.merged(D.RISK_THRESHOLDS, st.risk_weights.get("thresholds") if st.risk_weights else None),
        "confidence_config": D.merged(D.CONFIDENCE_CONFIG, st.confidence_config),
        "lifetime_scenario": D.merged(D.LIFETIME_SCENARIO, st.lifetime_scenario),
        "blast_config": D.merged({**D.BLAST_CONFIG, "saturation": 5.0}, st.blast_config),
        "financial_defaults": D.merged(D.FINANCIAL_DEFAULTS, st.financial_defaults),
        "monitoring_schedule": D.merged(D.MONITORING_SCHEDULE, st.monitoring_schedule),
    }


def load_snapshot(db: Session, org_id: int, now: datetime | None = None) -> Snapshot:
    org = db.get(Organisation, org_id)
    st = get_org_settings(db, org_id)
    cfg = effective_config(st)
    now = now or datetime.now(timezone.utc)

    entities = list(db.scalars(select(Entity).where(Entity.organisation_id == org_id)))
    ent_by_sup = {e.supplier_id: e.id for e in entities if e.supplier_id}
    completeness = dict(
        db.execute(
            select(Assessment.supplier_id, func.max(Assessment.completeness))
            .where(Assessment.organisation_id == org_id, Assessment.status == "submitted")
            .group_by(Assessment.supplier_id)
        ).all()
    )
    suppliers: dict[int, SupplierSnap] = {}
    for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id)):
        suppliers[s.id] = SupplierSnap(
            id=s.id,
            name=s.name,
            tier=s.tier,
            criticality=s.criticality,
            category=s.category,
            industry=s.industry,
            internet_exposed=s.internet_exposed,
            data_sensitivity=s.data_sensitivity,
            data_lifetime_years=s.data_lifetime_years,
            migration_years_estimate=s.migration_years_estimate,
            migration_target_date=s.migration_target_date,
            assessed=s.assessed,
            last_assessed_at=_tz(s.last_assessed_at),
            next_assessment_at=_tz(s.next_assessment_at),
            entity_id=ent_by_sup.get(s.id),
            questionnaire_completeness=float(completeness.get(s.id, 0) or 0),
        )
    for a in db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)):
        if a.supplier_id in suppliers:
            suppliers[a.supplier_id].assets.append(
                AssetSnap(
                    id=a.id,
                    supplier_id=a.supplier_id,
                    name=a.asset_name,
                    asset_type=a.asset_type,
                    algorithm=a.algorithm,
                    key_size=a.key_size,
                    usage=a.usage,
                    exposure=a.exposure,
                    data_lifetime_years=a.data_lifetime_years,
                    quantum_vulnerable=a.quantum_vulnerable,
                    migration_status=a.migration_status,
                    cert_expires_at=_tz(a.cert_expires_at),
                    discovery_source=a.discovery_source,
                    verification_status=a.verification_status,
                    location=a.location,
                    discovered_at=_tz(a.discovered_at),
                )
            )
    for e in db.scalars(select(Evidence).where(Evidence.organisation_id == org_id)):
        if e.supplier_id in suppliers:
            suppliers[e.supplier_id].evidence.append(
                EvidenceSnap(
                    id=e.id,
                    supplier_id=e.supplier_id,
                    evidence_type=e.evidence_type,
                    title=e.title,
                    source=e.source,
                    verification_status=e.verification_status,
                    issued_at=_tz(e.issued_at),
                    expires_at=_tz(e.expires_at),
                    scope=list(e.scope or []),
                    claims_pqc_ready=e.claims_pqc_ready,
                    contradiction=e.contradiction,
                    contradiction_note=e.contradiction_note,
                    signed=e.signature_reference is not None,
                )
            )
    for c in db.scalars(select(CompatibilityTest).where(CompatibilityTest.organisation_id == org_id)):
        if c.supplier_id in suppliers:
            suppliers[c.supplier_id].compat.append(CompatSnap(c.id, c.supplier_id, c.test_type, c.result, _tz(c.executed_at), c.source))

    nodes = {e.id: NodeSnap(e.id, e.name, e.entity_type, e.criticality, e.supplier_id) for e in entities}
    edges = [
        EdgeSnap(d.id, d.source_entity_id, d.target_entity_id, d.relationship_type, d.strength, d.redundant, d.criticality)
        for d in db.scalars(select(Dependency).where(Dependency.organisation_id == org_id))
    ]
    return Snapshot(
        organisation_id=org_id,
        organisation_name=org.name if org else "",
        now=now,
        suppliers=suppliers,
        nodes=nodes,
        edges=edges,
        is_demo=bool(org and org.is_demo),
        **cfg,
    )
