"""Response shaping helpers shared by routers and reports."""
from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime

from .engines.scoring import STATUS_LABELS, SupplierScore
from .models import CryptographicAsset, Evidence, MonitoringEvent, Supplier


def iso(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def supplier_row(s: Supplier, sc: SupplierScore | None) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "industry": s.industry,
        "category": s.category,
        "tier": s.tier,
        "criticality": s.criticality,
        "country": s.country,
        "internet_exposed": s.internet_exposed,
        "data_sensitivity": s.data_sensitivity,
        "data_lifetime_years": s.data_lifetime_years,
        "migration_years_estimate": s.migration_years_estimate,
        "migration_target_date": iso(s.migration_target_date),
        "assessed": s.assessed,
        "last_assessed_at": iso(s.last_assessed_at),
        "next_assessment_at": iso(s.next_assessment_at),
        "contact_email": s.contact_email,
        "description": s.description,
        "is_demo": s.is_demo,
        "status": sc.status if sc else s.status,
        "status_label": STATUS_LABELS.get(sc.status if sc else s.status, s.status),
        "risk_score": sc.risk_score if sc else s.risk_score,
        "risk_category": sc.risk_category if sc else s.risk_category,
        "confidence_score": sc.confidence.score if sc else s.confidence_score,
        "confidence_level": sc.confidence.level if sc else s.confidence_level,
        "readiness_score": sc.readiness_score if sc else s.readiness_score,
        "migration_progress": sc.migration_progress if sc else s.migration_progress,
        "blast_radius": (sc.blast.score if sc and sc.blast else 0),
        "lifetime_urgency": sc.lifetime.urgency if sc else "unknown",
        "open_vulnerable": sc.open_vulnerable if sc else 0,
        "asset_total": sc.asset_total if sc else 0,
        "top_action": sc.recommended_actions[0] if sc and sc.recommended_actions else "",
    }


def asset_row(a: CryptographicAsset, supplier_name: str = "") -> dict:
    return {
        "id": a.id,
        "supplier_id": a.supplier_id,
        "supplier_name": supplier_name,
        "asset_name": a.asset_name,
        "asset_type": a.asset_type,
        "algorithm": a.algorithm,
        "key_size": a.key_size,
        "usage": a.usage,
        "location": a.location,
        "exposure": a.exposure,
        "data_lifetime_years": a.data_lifetime_years,
        "quantum_vulnerable": a.quantum_vulnerable,
        "discovery_source": a.discovery_source,
        "verification_status": a.verification_status,
        "cert_expires_at": iso(a.cert_expires_at),
        "migration_status": a.migration_status,
        "target_algorithm": a.target_algorithm,
        "discovered_at": iso(a.discovered_at),
        "is_demo": a.is_demo,
    }


def evidence_row(e: Evidence, supplier_name: str = "", now: datetime | None = None) -> dict:
    expired = bool(e.expires_at and now and (e.expires_at if e.expires_at.tzinfo else e.expires_at.replace(tzinfo=now.tzinfo)) <= now)
    return {
        "id": e.id,
        "supplier_id": e.supplier_id,
        "supplier_name": supplier_name,
        "evidence_type": e.evidence_type,
        "title": e.title,
        "source": e.source,
        "file_name": e.file_name,
        "file_sha256": e.file_sha256,
        "has_file": bool(e.file_reference),
        "verification_status": e.verification_status,
        "issued_at": iso(e.issued_at),
        "expires_at": iso(e.expires_at),
        "expired": expired,
        "scope": e.scope,
        "claims_pqc_ready": e.claims_pqc_ready,
        "contradiction": e.contradiction,
        "contradiction_note": e.contradiction_note,
        "signature_reference": e.signature_reference,
        "confidence_contribution": e.confidence_contribution,
        "notes": e.notes,
        "is_demo": e.is_demo,
        "created_at": iso(e.created_at),
    }


def event_row(ev: MonitoringEvent, supplier_name: str = "", assignee: str = "") -> dict:
    return {
        "id": ev.id,
        "supplier_id": ev.supplier_id,
        "supplier_name": supplier_name,
        "event_type": ev.event_type,
        "severity": ev.severity,
        "title": ev.title,
        "description": ev.description,
        "detected_at": iso(ev.detected_at),
        "status": ev.status,
        "assigned_to": ev.assigned_to,
        "assignee_name": assignee,
        "resolved_at": iso(ev.resolved_at),
        "resolution_note": ev.resolution_note,
        "trigger": ev.trigger,
        "reassessment_required": ev.reassessment_required,
        "is_demo": ev.is_demo,
    }


def score_detail(sc: SupplierScore, nodes: dict) -> dict:
    conf = asdict(sc.confidence)
    life = asdict(sc.lifetime)
    blast = None
    if sc.blast:
        blast = {
            "score": sc.blast.score,
            "raw": sc.blast.raw,
            "structural_factor": sc.blast.structural_factor,
            "exposure": sc.blast.exposure,
            "affected_services": [{"id": n, "name": nodes[n].name, "criticality": nodes[n].criticality} for n in sc.blast.affected_services],
            "affected_applications": [{"id": n, "name": nodes[n].name, "criticality": nodes[n].criticality} for n in sc.blast.affected_applications],
            "affected_suppliers": [{"id": n, "name": nodes[n].name} for n in sc.blast.affected_suppliers],
            "spof_for": [{"id": n, "name": nodes[n].name} for n in sc.blast.spof_for],
            "concentration": sc.blast.concentration,
        }
    return {
        "risk_score": sc.risk_score,
        "risk_category": sc.risk_category,
        "factors": sc.factors,
        "explanation": sc.explanation,
        "status": sc.status,
        "status_label": STATUS_LABELS.get(sc.status, sc.status),
        "readiness_score": sc.readiness_score,
        "migration_progress": sc.migration_progress,
        "open_vulnerable": sc.open_vulnerable,
        "vulnerable_total": sc.vulnerable_total,
        "asset_total": sc.asset_total,
        "recommended_actions": sc.recommended_actions,
        "confidence": conf,
        "lifetime": life,
        "blast": blast,
    }
