"""Phase 8 Services: Enterprise Governance, Compliance, Collaboration, Attestations, Scorecard, Audit, Knowledge, Alternatives, Cert Watchboard, Concentration Heatboard, Webhooks, Procurement Clauses, & Remediation SLAs."""
from __future__ import annotations

import csv
import io
import json
import threading
from datetime import date, datetime, timezone
from typing import Any

import httpx
from fastapi import HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..engines import governance as gov_engine
from ..models import (
    Attestation,
    AuditLog,
    ComplianceControl,
    CryptographicAsset,
    CryptoDiscovery,
    EarlyWarningAlert,
    Entity,
    Evidence,
    EvidenceTask,
    ExecutiveDecision,
    MigrationBudgetScenario,
    MigrationPlan,
    MigrationRecommendation,
    Organisation,
    ProcurementClauseDraft,
    RagChunk,
    RagDocument,
    ReadinessScoreSnapshot,
    RemediationSlaTask,
    Supplier,
    SupplierCollabRequest,
    SupplierComparisonEntry,
    WebhookConnector,
    WebhookDeliveryLog,
)
from ..security import Principal, audit, verify_audit_chain
from ..serializers import iso
from ..services.ai_orchestrator import retrieve_kb
from ..services.ai_providers import synthesise_with_fallback
from ..services.attest import create_attestation, disclosed_view, verify_attestation
from ..services.keys import get_fernet
from ..services import pipeline

_LOCKS_GUARD = threading.Lock()
_ORG_LOCKS: dict[int, threading.RLock] = {}

VALID_COLLAB_STATUSES = ("requested", "submitted", "under_review", "approved", "rejected", "changes_requested")
VALID_DECISION_STATUSES = ("draft", "pending_approval", "approved", "rejected", "implemented", "closed")
VALID_COMPLIANCE_STATUSES = ("not_assessed", "not_applicable", "not_implemented", "partially_implemented", "implemented", "evidence_required")
VALID_TRUST_LEVELS = ("self_declared", "evidence_supported", "independently_verified")
VALID_SLA_STATUSES = ("open", "in_progress", "pending_verification", "closed", "escalated")
SEVERITY_ORDER = {"informational": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def _org_lock(org_id: int) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _ORG_LOCKS.get(org_id)
        if lock is None:
            lock = threading.RLock()
            _ORG_LOCKS[org_id] = lock
        return lock


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


# ---------------------------------------------------------------------------
# #27 Enterprise Supplier Collaboration Portal
# ---------------------------------------------------------------------------
def _collab_row(r: SupplierCollabRequest, supplier_name: str = "") -> dict[str, Any]:
    overdue = bool(r.due_date and r.due_date < date.today() and r.status in ("requested", "changes_requested"))
    return {
        "id": r.id,
        "supplier_id": r.supplier_id,
        "supplier_name": supplier_name,
        "title": r.title,
        "description": r.description,
        "request_type": r.request_type,
        "status": r.status,
        "due_date": iso(r.due_date),
        "overdue": overdue,
        "submitted_at": iso(r.submitted_at),
        "supplier_payload": r.supplier_payload or {},
        "evidence_id": r.evidence_id,
        "attestation_id": r.attestation_id,
        "reviewer_notes": r.reviewer_notes,
        "reviewed_by": r.reviewed_by,
        "reviewed_at": iso(r.reviewed_at),
        "updated_at": iso(r.updated_at),
    }


def list_collab_requests(db: Session, org_id: int, supplier_id: int | None = None) -> dict[str, Any]:
    suppliers = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    q = select(SupplierCollabRequest).where(SupplierCollabRequest.organisation_id == org_id)
    if supplier_id is not None:
        q = q.where(SupplierCollabRequest.supplier_id == supplier_id)
    rows = db.scalars(q.order_by(desc(SupplierCollabRequest.updated_at), desc(SupplierCollabRequest.id))).all()
    items = [_collab_row(r, suppliers[r.supplier_id].name if r.supplier_id in suppliers else "") for r in rows]
    overdue_count = sum(1 for i in items if i["overdue"])
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "requested": sum(1 for i in items if i["status"] == "requested"),
            "submitted": sum(1 for i in items if i["status"] in ("submitted", "under_review")),
            "approved": sum(1 for i in items if i["status"] == "approved"),
            "changes_requested": sum(1 for i in items if i["status"] == "changes_requested"),
            "overdue": overdue_count,
        },
        "notice": "External email invitations are not dispatched automatically unless SMTP/notification webhooks are explicitly configured.",
    }


def create_collab_request(
    db: Session,
    principal: Principal,
    *,
    supplier_id: int,
    title: str,
    description: str,
    request_type: str,
    due_date: date | None,
    request: Request | None = None,
) -> dict[str, Any]:
    s = db.get(Supplier, supplier_id)
    if not s or s.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Supplier not found")
    req_row = SupplierCollabRequest(
        organisation_id=principal.organisation_id,
        supplier_id=supplier_id,
        title=title.strip(),
        description=description.strip(),
        request_type=request_type or "pqc_readiness",
        status="requested",
        due_date=due_date,
        created_by=principal.user.id,
    )
    db.add(req_row)
    db.flush()
    audit(db, principal, "collab.request_create", "supplier_collab_request", req_row.id, {"supplier_id": supplier_id, "title": req_row.title}, request)
    db.commit()
    return _collab_row(req_row, s.name)


def submit_collab_response(
    db: Session,
    principal: Principal,
    *,
    req_id: int,
    supplier_id: int,
    supported_algorithms: list[str],
    migration_timeline: str,
    crypto_inventory_notes: str,
    evidence_id: int | None,
    notes: str,
    request: Request | None = None,
) -> dict[str, Any]:
    req_row = db.get(SupplierCollabRequest, req_id)
    if not req_row or req_row.supplier_id != supplier_id or req_row.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Information request not found")
    if evidence_id is not None:
        ev = db.get(Evidence, evidence_id)
        if not ev or ev.supplier_id != supplier_id or ev.organisation_id != principal.organisation_id:
            raise HTTPException(404, "Referenced evidence not found for supplier")
    req_row.supplier_payload = {
        "supported_algorithms": [a.strip() for a in supported_algorithms if a.strip()][:20],
        "migration_timeline": migration_timeline.strip()[:400],
        "crypto_inventory_notes": crypto_inventory_notes.strip()[:2000],
        "notes": notes.strip()[:2000],
    }
    if evidence_id is not None:
        req_row.evidence_id = evidence_id
    req_row.status = "submitted"
    req_row.submitted_at = datetime.now(timezone.utc)
    audit(db, principal, "portal.collab_submit", "supplier_collab_request", req_row.id, {"supplier_id": supplier_id, "evidence_id": evidence_id}, request)
    db.commit()
    s = db.get(Supplier, supplier_id)
    return _collab_row(req_row, s.name if s else "")


def review_collab_request(
    db: Session,
    principal: Principal,
    *,
    req_id: int,
    decision: str,
    reviewer_notes: str,
    issue_attestation_flag: bool = False,
    trust_level: str = "evidence_supported",
    request: Request | None = None,
) -> dict[str, Any]:
    if decision not in ("under_review", "approved", "rejected", "changes_requested"):
        raise HTTPException(422, "Invalid review decision")
    if trust_level not in VALID_TRUST_LEVELS:
        raise HTTPException(422, "Invalid trust level")
    req_row = db.get(SupplierCollabRequest, req_id)
    if not req_row or req_row.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Information request not found")
    if decision == "approved" and not principal.can("evidence.verify"):
        raise HTTPException(403, "Only authorised evidence reviewers can approve supplier submissions")

    s = db.get(Supplier, req_row.supplier_id)
    if not s or s.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Supplier not found")

    if decision == "approved" and trust_level == "independently_verified" and not req_row.evidence_id:
        raise HTTPException(422, "Cannot mark independently_verified without attached supporting evidence")

    req_row.status = decision
    req_row.reviewer_notes = reviewer_notes.strip()
    req_row.reviewed_by = principal.user.id
    req_row.reviewed_at = datetime.now(timezone.utc)

    if decision == "approved":
        if req_row.evidence_id:
            ev = db.get(Evidence, req_row.evidence_id)
            if ev and ev.organisation_id == principal.organisation_id:
                if ev.evidence_type != "self_declaration" or trust_level == "independently_verified":
                    ev.verification_status = "verified"
                    ev.confidence_contribution = max(ev.confidence_contribution or 0.0, 22.0)
        if issue_attestation_flag:
            claims = {
                "supplier_name": s.name,
                "request_title": req_row.title,
                "supported_algorithms": req_row.supplier_payload.get("supported_algorithms", []),
                "migration_timeline": req_row.supplier_payload.get("migration_timeline", ""),
                "evidence_id": req_row.evidence_id,
            }
            att = create_attestation(
                db,
                s,
                scope=f"collab:{req_row.request_type}",
                claims=claims,
                disclosed=["supplier_name", "request_title", "supported_algorithms", "migration_timeline"],
                link_evidence=bool(req_row.evidence_id),
            )
            att.trust_level = trust_level if req_row.evidence_id else "self_declared"
            att.claim_category = req_row.request_type
            att.verification_history = [
                {
                    "timestamp": iso(datetime.now(timezone.utc)),
                    "actor": principal.user.email,
                    "event": "issued_from_collab_review",
                    "trust_level": att.trust_level,
                }
            ]
            db.flush()
            req_row.attestation_id = att.id

    pipeline.invalidate(principal.organisation_id)
    pipeline.recompute(db, principal.organisation_id)
    audit(db, principal, f"collab.review_{decision}", "supplier_collab_request", req_row.id, {"decision": decision, "attestation_id": req_row.attestation_id}, request)
    db.commit()
    return _collab_row(req_row, s.name)


# ---------------------------------------------------------------------------
# #28 Privacy-Preserving Attestations
# ---------------------------------------------------------------------------
def _attestation_row(att: Attestation, supplier_name: str, db: Session, include_private: bool = False) -> dict[str, Any]:
    ver = verify_attestation(db, att, include_private=include_private)
    return {
        **ver,
        "supplier_id": att.supplier_id,
        "supplier_name": supplier_name,
        "trust_level": att.trust_level or "self_declared",
        "claim_category": att.claim_category or "pqc_readiness",
        "expires_at": iso(att.expires_at),
        "revoked_at": iso(att.revoked_at),
        "disclosed_claim_keys": att.disclosed_claim_keys or [],
        "verification_history": att.verification_history or [],
        "zkp_disclaimer": "Uses ML-DSA-65 cryptographic signatures with selective field disclosure (salted private claims). Zero-knowledge proofs are not claimed.",
    }


def list_org_attestations(db: Session, org_id: int, supplier_id: int | None = None, include_private: bool = False) -> dict[str, Any]:
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    q = select(Attestation).where(Attestation.organisation_id == org_id)
    if supplier_id is not None:
        q = q.where(Attestation.supplier_id == supplier_id)
    rows = db.scalars(q.order_by(desc(Attestation.issued_at), desc(Attestation.id))).all()
    items = [_attestation_row(a, sups[a.supplier_id].name if a.supplier_id in sups else f"Supplier #{a.supplier_id}", db, include_private=include_private) for a in rows]
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "valid": sum(1 for i in items if i["valid"]),
            "revoked": sum(1 for i in items if i["revoked"]),
            "independently_verified": sum(1 for i in items if i["trust_level"] == "independently_verified"),
            "evidence_supported": sum(1 for i in items if i["trust_level"] == "evidence_supported"),
            "self_declared": sum(1 for i in items if i["trust_level"] == "self_declared"),
        },
    }


def issue_attestation_record(
    db: Session,
    principal: Principal,
    *,
    supplier_id: int,
    claim_category: str,
    scope: str,
    claims: dict[str, Any],
    disclosed_keys: list[str],
    trust_level: str,
    valid_days: int = 365,
    request: Request | None = None,
) -> dict[str, Any]:
    if trust_level not in VALID_TRUST_LEVELS:
        raise HTTPException(422, "Invalid trust level")
    s = db.get(Supplier, supplier_id)
    if not s or s.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Supplier not found")
    if principal.role == "supplier_user":
        if trust_level != "self_declared":
            raise HTTPException(403, "Supplier self-service claims can only be issued as self_declared")
    elif trust_level == "independently_verified" and not principal.can("evidence.verify"):
        raise HTTPException(403, "Only authorised verifiers can issue independently_verified attestations")

    # Verify supporting evidence exists when claiming evidence_supported/independently_verified
    has_evidence = db.scalar(select(Evidence.id).where(Evidence.organisation_id == principal.organisation_id, Evidence.supplier_id == supplier_id)) is not None
    if trust_level in ("evidence_supported", "independently_verified") and not has_evidence:
        raise HTTPException(422, f"Cannot set trust_level={trust_level} when the supplier has zero uploaded evidence")

    att = create_attestation(
        db,
        s,
        scope=scope.strip() or claim_category,
        claims=claims,
        disclosed=disclosed_keys or list(claims.keys())[:3],
        valid_days=max(7, min(1825, valid_days)),
        link_evidence=False,
    )
    att.trust_level = trust_level
    att.claim_category = claim_category.strip() or "pqc_readiness"
    att.verification_history = [
        {
            "timestamp": iso(datetime.now(timezone.utc)),
            "actor": principal.user.email,
            "event": "issued",
            "trust_level": trust_level,
        }
    ]
    db.flush()
    audit(db, principal, "attestation.issue", "attestation", att.id, {"supplier_id": supplier_id, "trust_level": trust_level, "claim_category": att.claim_category}, request)
    db.commit()
    return _attestation_row(att, s.name, db, include_private=principal.role != "supplier_user")


def verify_and_log_attestation(db: Session, principal: Principal, att_id: int, request: Request | None = None) -> dict[str, Any]:
    att = db.get(Attestation, att_id)
    if not att or att.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Attestation not found")
    res = verify_attestation(db, att, include_private=principal.role != "supplier_user")
    hist = list(att.verification_history or [])
    hist.append({
        "timestamp": iso(datetime.now(timezone.utc)),
        "actor": principal.user.email,
        "event": "verified_signature",
        "valid": res["valid"],
    })
    att.verification_history = hist[-30:]
    audit(db, principal, "attestation.verify", "attestation", att.id, {"valid": res["valid"]}, request)
    db.commit()
    s = db.get(Supplier, att.supplier_id)
    return _attestation_row(att, s.name if s else "", db, include_private=principal.role != "supplier_user")


def revoke_attestation_record(db: Session, principal: Principal, att_id: int, reason: str = "", request: Request | None = None) -> dict[str, Any]:
    att = db.get(Attestation, att_id)
    if not att or att.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Attestation not found")
    if principal.role == "supplier_user" and att.supplier_id != principal.supplier_id:
        raise HTTPException(403, "Forbidden")
    att.revoked = True
    att.revoked_at = datetime.now(timezone.utc)
    hist = list(att.verification_history or [])
    hist.append({"timestamp": iso(att.revoked_at), "actor": principal.user.email, "event": "revoked", "reason": reason.strip()[:200]})
    att.verification_history = hist[-30:]
    audit(db, principal, "attestation.revoke", "attestation", att.id, {"reason": reason.strip()[:200]}, request)
    db.commit()
    s = db.get(Supplier, att.supplier_id)
    return _attestation_row(att, s.name if s else "", db, include_private=False)


# ---------------------------------------------------------------------------
# #29 Enterprise Decision Centre & Decision Workflow
# ---------------------------------------------------------------------------
def _decision_row(d: ExecutiveDecision) -> dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "problem_statement": d.problem_statement,
        "business_justification": d.business_justification,
        "supporting_evidence": d.supporting_evidence or [],
        "proposed_actions": d.proposed_actions or [],
        "owner": d.owner,
        "deadline_date": iso(d.deadline_date),
        "status": d.status,
        "decision_notes": d.decision_notes,
        "approved_by": d.approved_by,
        "approved_at": iso(d.approved_at),
        "history": d.history or [],
        "updated_at": iso(d.updated_at),
    }


def get_decision_centre(db: Session, org_id: int) -> dict[str, Any]:
    state = pipeline.get_state(db, org_id)
    m = state.metrics
    assets = db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)).all()
    recs = db.scalars(select(MigrationRecommendation).where(MigrationRecommendation.organisation_id == org_id)).all()
    controls = ensure_compliance_seeded(db, org_id)
    alerts = db.scalars(select(EarlyWarningAlert).where(EarlyWarningAlert.organisation_id == org_id, EarlyWarningAlert.status.in_(("new", "acknowledged", "investigating")))).all()
    slas = db.scalars(select(RemediationSlaTask).where(RemediationSlaTask.organisation_id == org_id)).all()
    decisions = db.scalars(select(ExecutiveDecision).where(ExecutiveDecision.organisation_id == org_id).order_by(desc(ExecutiveDecision.updated_at))).all()
    budgets = db.scalars(select(MigrationBudgetScenario).where(MigrationBudgetScenario.organisation_id == org_id).order_by(desc(MigrationBudgetScenario.updated_at))).all()

    rsa_ecc = sum(1 for a in assets if a.quantum_vulnerable and any(k in a.algorithm.upper() for k in ("RSA", "ECDSA", "ECDH", "ECC", "DH", "DSA")))
    ml_kem = sum(1 for a in assets if "ML-KEM" in a.algorithm.upper() or "ML-KEM" in a.target_algorithm.upper())
    ml_dsa = sum(1 for a in assets if "ML-DSA" in a.algorithm.upper() or "ML-DSA" in a.target_algorithm.upper())
    slh_dsa = sum(1 for a in assets if "SLH-DSA" in a.algorithm.upper() or "SLH-DSA" in a.target_algorithm.upper())
    hybrid_cnt = sum(1 for a in assets if "HYBRID" in a.algorithm.upper() or "+" in a.algorithm)
    unknown_cnt = sum(1 for a in assets if "UNKNOWN" in a.algorithm.upper())

    now = datetime.now(timezone.utc)
    expiring_30d = 0
    for a in assets:
        if a.cert_expires_at:
            exp = a.cert_expires_at if a.cert_expires_at.tzinfo else a.cert_expires_at.replace(tzinfo=timezone.utc)
            if (exp - now).days <= 30:
                expiring_30d += 1

    today = date.today()
    overdue_slas = sum(1 for s in slas if s.status != "closed" and s.due_date and s.due_date < today)
    compliance_gaps = sum(1 for c in controls if c.status in ("not_assessed", "not_implemented", "evidence_required", "partially_implemented"))
    completed_recs = sum(1 for r in recs if r.workflow_status == "completed")
    mig_progress = round((completed_recs / len(recs)) * 100.0, 1) if recs else 0.0
    latest_budget_util = budgets[0].budget_utilisation_pct if budgets else None

    scorecard = compute_readiness_scorecard_payload(db, org_id)

    return {
        "executive_view": {
            "overall_readiness_score": scorecard["overall_score"],
            "readiness_status": scorecard["status_label"],
            "critical_vulnerable_assets": m["open_vulnerable_assets"],
            "high_risk_suppliers": sum(1 for sc in state.scores.values() if sc.risk_category in ("critical", "high")),
            "total_suppliers": m["total_suppliers"],
            "migration_progress_pct": mig_progress,
            "migration_budget_utilisation_pct": latest_budget_util,
            "outstanding_compliance_gaps": compliance_gaps,
            "cert_expiry_risks_30d": expiring_30d,
            "overdue_remediations": overdue_slas,
            "critical_unresolved_alerts": sum(1 for a in alerts if a.severity == "critical"),
            "unresolved_alerts_total": len(alerts),
        },
        "technical_view": {
            "total_assets": len(assets),
            "rsa_ecc_exposure": rsa_ecc,
            "ml_kem_assets_or_targets": ml_kem,
            "ml_dsa_assets_or_targets": ml_dsa,
            "slh_dsa_assets_or_targets": slh_dsa,
            "hybrid_crypto_count": hybrid_cnt,
            "unknown_algorithms": unknown_cnt,
            "cert_expiring_30d_or_expired": expiring_30d,
            "migration_recommendations_total": len(recs),
            "migration_completed": completed_recs,
            "migration_in_progress": sum(1 for r in recs if r.workflow_status in ("planned", "in_progress", "testing")),
        },
        "decisions": [_decision_row(d) for d in decisions],
    }


def create_executive_decision(
    db: Session,
    principal: Principal,
    *,
    title: str,
    problem_statement: str,
    business_justification: str,
    supporting_evidence: list[dict[str, Any]],
    proposed_actions: list[str],
    owner: str,
    deadline_date: date | None,
    request: Request | None = None,
) -> dict[str, Any]:
    if not supporting_evidence:
        raise HTTPException(422, "Every enterprise decision must reference at least one real workspace evidence/alert/asset record")
    d = ExecutiveDecision(
        organisation_id=principal.organisation_id,
        title=title.strip(),
        problem_statement=problem_statement.strip(),
        business_justification=business_justification.strip(),
        supporting_evidence=supporting_evidence,
        proposed_actions=[a.strip() for a in proposed_actions if a.strip()],
        owner=owner.strip(),
        deadline_date=deadline_date,
        status="pending_approval",
        history=[{"timestamp": iso(datetime.now(timezone.utc)), "actor": principal.user.email, "event": "created", "status": "pending_approval"}],
        created_by=principal.user.id,
    )
    db.add(d)
    db.flush()
    audit(db, principal, "decision.create", "executive_decision", d.id, {"title": d.title, "owner": d.owner}, request)
    db.commit()
    return _decision_row(d)


def update_executive_decision_status(
    db: Session,
    principal: Principal,
    *,
    decision_id: int,
    status: str,
    decision_notes: str = "",
    request: Request | None = None,
) -> dict[str, Any]:
    if status not in VALID_DECISION_STATUSES:
        raise HTTPException(422, "Invalid decision status")
    if status in ("approved", "rejected") and not principal.can("plan.approve"):
        raise HTTPException(403, "Only authorised approvers (CISO/CIO/Admin) can approve or reject executive decisions")
    d = db.get(ExecutiveDecision, decision_id)
    if not d or d.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Decision not found")
    d.status = status
    if decision_notes.strip():
        d.decision_notes = decision_notes.strip()
    if status == "approved":
        d.approved_by = principal.user.id
        d.approved_at = datetime.now(timezone.utc)
    hist = list(d.history or [])
    hist.append({"timestamp": iso(datetime.now(timezone.utc)), "actor": principal.user.email, "event": f"status->{status}", "notes": decision_notes.strip()[:240]})
    d.history = hist[-30:]
    audit(db, principal, f"decision.{status}", "executive_decision", d.id, {"status": status}, request)
    db.commit()
    return _decision_row(d)


# ---------------------------------------------------------------------------
# #30 Quantum Readiness Scorecard
# ---------------------------------------------------------------------------
def compute_readiness_scorecard_payload(
    db: Session,
    org_id: int,
    custom_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    state = pipeline.get_state(db, org_id)
    apps_all = db.scalars(select(Entity).where(Entity.organisation_id == org_id, Entity.entity_type == "application")).all()
    assets = db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)).all()
    discoveries = db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id)).all()
    ev_tasks = db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)).all()
    decisions = db.scalars(select(ExecutiveDecision).where(ExecutiveDecision.organisation_id == org_id)).all()
    slas = db.scalars(select(RemediationSlaTask).where(RemediationSlaTask.organisation_id == org_id)).all()
    controls = ensure_compliance_seeded(db, org_id)

    covered_app_ids = {d.application_entity_id for d in discoveries if d.application_entity_id}
    apps_inventoried = max(len(covered_app_ids), min(len(apps_all), len({a.supplier_id for a in assets})))
    vuln_open = sum(1 for a in assets if a.quantum_vulnerable and a.migration_status != "completed")
    pqc_migrated = sum(1 for a in assets if (not a.quantum_vulnerable) or a.migration_status == "completed")

    sups = list(state.snap.suppliers.values())
    sup_assessed = sum(1 for s in sups if s.assessed)
    sup_high_conf = sum(1 for s in sups if state.scores.get(s.id) and state.scores[s.id].confidence.level in ("high", "medium"))

    certs = [a for a in assets if a.asset_type == "certificate" or a.cert_expires_at is not None]
    now = datetime.now(timezone.utc)
    certs_healthy = 0
    for c in certs:
        exp = c.cert_expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        not_soon = True if not exp else ((exp - now).total_seconds() // 86400) > 60
        if not_soon and ((not c.quantum_vulnerable) or c.migration_status in ("planned", "in_progress", "completed")):
            certs_healthy += 1

    assessed_controls = [c for c in controls if c.status != "not_applicable"]
    comp_impl = sum(1 for c in assessed_controls if c.status == "implemented")
    comp_part = sum(1 for c in assessed_controls if c.status == "partially_implemented")

    scorecard = gov_engine.calculate_readiness_scorecard(
        apps_total=len(apps_all),
        apps_inventoried=apps_inventoried,
        crypto_assets_total=len(assets),
        vuln_open=vuln_open,
        pqc_migrated=pqc_migrated,
        suppliers_total=len(sups),
        suppliers_assessed=sup_assessed,
        suppliers_high_conf=sup_high_conf,
        ev_tasks_total=len(ev_tasks),
        ev_tasks_approved=sum(1 for e in ev_tasks if e.status == "approved"),
        certs_total=len(certs),
        certs_healthy=certs_healthy,
        decisions_governed=sum(1 for d in decisions if d.status in ("approved", "implemented", "closed")),
        slas_closed=sum(1 for s in slas if s.status == "closed"),
        slas_total=len(slas),
        compliance_total=len(assessed_controls),
        compliance_implemented=comp_impl,
        compliance_partial=comp_part,
        custom_weights=custom_weights,
    )
    snaps = db.scalars(
        select(ReadinessScoreSnapshot)
        .where(ReadinessScoreSnapshot.organisation_id == org_id)
        .order_by(desc(ReadinessScoreSnapshot.created_at), desc(ReadinessScoreSnapshot.id))
        .limit(12)
    ).all()
    history = [
        {
            "id": sn.id,
            "overall_score": sn.overall_score,
            "status_label": sn.status_label,
            "data_completeness_pct": sn.data_completeness_pct,
            "confidence_level": sn.confidence_level,
            "created_at": iso(sn.created_at),
        }
        for sn in snaps
    ]
    delta = round(scorecard["overall_score"] - history[0]["overall_score"], 1) if history else None
    return {**scorecard, "history": history, "delta_vs_latest_snapshot": delta}


def capture_scorecard_snapshot(
    db: Session,
    principal: Principal,
    custom_weights: dict[str, float] | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    payload = compute_readiness_scorecard_payload(db, principal.organisation_id, custom_weights=custom_weights)
    snap = ReadinessScoreSnapshot(
        organisation_id=principal.organisation_id,
        overall_score=payload["overall_score"],
        status_label=payload["status_label"],
        data_completeness_pct=payload["data_completeness_pct"],
        confidence_level=payload["confidence_level"],
        weights=payload["weights"],
        dimensions=payload["dimensions"],
        captured_by=principal.user.id,
    )
    db.add(snap)
    db.flush()
    audit(db, principal, "scorecard.snapshot", "readiness_scorecard", snap.id, {"overall_score": snap.overall_score, "status_label": snap.status_label}, request)
    db.commit()
    return compute_readiness_scorecard_payload(db, principal.organisation_id, custom_weights=custom_weights)


def export_scorecard_csv(db: Session, org_id: int) -> str:
    sc = compute_readiness_scorecard_payload(db, org_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Quantum Nexus Readiness Scorecard Export"])
    w.writerow(["Overall Score", sc["overall_score"], "Status", sc["status_label"], "Completeness %", sc["data_completeness_pct"], "Confidence", sc["confidence_level"]])
    w.writerow([])
    w.writerow(["Dimension Key", "Label", "Weight %", "Score (0-100)", "Weighted Contribution", "Has Data", "Rationale", "Missing Info"])
    for d in sc["dimensions"]:
        w.writerow([_csv_safe(d["key"]), _csv_safe(d["label"]), d["weight_pct"], d["score"], d["weighted_contribution"], d["has_data"], _csv_safe(d["rationale"]), _csv_safe(d["missing_hint"])])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# #31 Enterprise Audit Trail Explorer & Integrity Verification
# ---------------------------------------------------------------------------
def search_audit_logs(
    db: Session,
    org_id: int,
    *,
    q: str = "",
    action: str = "",
    entity_type: str = "",
    user_email: str = "",
    limit: int = 200,
) -> dict[str, Any]:
    stmt = select(AuditLog).where(AuditLog.organisation_id == org_id).order_by(desc(AuditLog.id))
    rows = db.scalars(stmt.limit(min(max(limit, 20), 1000))).all()
    ql = q.strip().lower()
    al = action.strip().lower()
    el = entity_type.strip().lower()
    ul = user_email.strip().lower()

    items: list[dict[str, Any]] = []
    for r in rows:
        if al and al not in (r.action or "").lower():
            continue
        if el and el not in (r.entity_type or "").lower():
            continue
        if ul and ul not in (r.user_email or "").lower():
            continue
        if ql:
            hay = f"{r.action} {r.user_email} {r.entity_type} {r.entity_id} {json.dumps(r.details or {})}".lower()
            if ql not in hay:
                continue
        items.append({
            "id": r.id,
            "action": r.action,
            "user_email": r.user_email,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details or {},
            "ip": r.ip,
            "result": r.result or "success",
            "correlation_id": r.correlation_id or "",
            "prev_hash": r.prev_hash or "",
            "entry_hash": r.entry_hash or "",
            "created_at": iso(r.created_at),
        })
    integrity = verify_audit_chain(db, org_id)
    return {"items": items, "total_matched": len(items), "integrity": integrity}


def export_audit_csv(db: Session, org_id: int, limit: int = 500) -> str:
    data = search_audit_logs(db, org_id, limit=limit)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "Timestamp", "Actor Email", "Action", "Result", "Resource Type", "Resource ID", "Correlation ID", "Entry Hash", "Details"])
    for r in data["items"]:
        w.writerow([
            r["id"], r["created_at"], _csv_safe(r["user_email"]), _csv_safe(r["action"]), _csv_safe(r["result"]),
            _csv_safe(r["entity_type"]), _csv_safe(r["entity_id"]), _csv_safe(r["correlation_id"]),
            _csv_safe(r["entry_hash"]), _csv_safe(json.dumps(r["details"])),
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# #32 Compliance Intelligence
# ---------------------------------------------------------------------------
def ensure_compliance_seeded(db: Session, org_id: int) -> list[ComplianceControl]:
    with _org_lock(org_id):
        existing = db.scalars(select(ComplianceControl).where(ComplianceControl.organisation_id == org_id)).all()
        have = {(c.framework, c.requirement_id) for c in existing}
        added = False
        for item in gov_engine.COMPLIANCE_CATALOG:
            if (item["framework"], item["requirement_id"]) not in have:
                db.add(ComplianceControl(organisation_id=org_id, **item))
                added = True
        if added:
            try:
                db.flush()
                db.commit()
            except IntegrityError:
                db.rollback()
        return db.scalars(select(ComplianceControl).where(ComplianceControl.organisation_id == org_id).order_by(ComplianceControl.framework, ComplianceControl.requirement_id)).all()


def get_compliance_dashboard(db: Session, org_id: int) -> dict[str, Any]:
    rows = ensure_compliance_seeded(db, org_id)
    items = []
    frameworks: dict[str, dict[str, Any]] = {}
    for c in rows:
        row_d = {
            "id": c.id,
            "framework": c.framework,
            "framework_version": c.framework_version,
            "source_url": c.source_url,
            "requirement_id": c.requirement_id,
            "title": c.title,
            "description": c.description,
            "applicability": c.applicability,
            "status": c.status,
            "supporting_evidence_ids": c.supporting_evidence_ids or [],
            "verification_status": c.verification_status,
            "owner": c.owner,
            "last_assessed_at": iso(c.last_assessed_at),
            "next_review_date": iso(c.next_review_date),
            "gap_summary": c.gap_summary,
            "remediation_note": c.remediation_note,
        }
        items.append(row_d)
        fw = frameworks.setdefault(c.framework, {"framework": c.framework, "version": c.framework_version, "source_url": c.source_url, "total": 0, "implemented": 0, "partial": 0, "gaps": 0})
        fw["total"] += 1
        if c.status == "implemented":
            fw["implemented"] += 1
        elif c.status == "partially_implemented":
            fw["partial"] += 1
        elif c.status in ("not_assessed", "not_implemented", "evidence_required"):
            fw["gaps"] += 1

    return {
        "frameworks": list(frameworks.values()),
        "controls": items,
        "summary": {
            "total": len(items),
            "implemented": sum(1 for i in items if i["status"] == "implemented"),
            "partially_implemented": sum(1 for i in items if i["status"] == "partially_implemented"),
            "gaps_open": sum(1 for i in items if i["status"] in ("not_assessed", "not_implemented", "evidence_required")),
            "internally_verified": sum(1 for i in items if i["verification_status"] == "internal_verified"),
        },
        "disclaimer": (
            "Tracks internal organisational readiness against authoritative NIST, CISA, and NSA CNSA 2.0 guidance. "
            "Internal control status does NOT constitute formal external audit accreditation or regulatory certification."
        ),
    }


def update_compliance_control(
    db: Session,
    principal: Principal,
    *,
    control_id: int,
    status: str | None = None,
    applicability: str | None = None,
    supporting_evidence_ids: list[int] | None = None,
    verification_status: str | None = None,
    owner: str | None = None,
    next_review_date: date | None = None,
    gap_summary: str | None = None,
    remediation_note: str | None = None,
    create_sla_if_gap: bool = False,
    request: Request | None = None,
) -> dict[str, Any]:
    c = db.get(ComplianceControl, control_id)
    if not c or c.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Compliance control not found")
    if status is not None:
        if status not in VALID_COMPLIANCE_STATUSES:
            raise HTTPException(422, "Invalid compliance status")
        c.status = status
    if applicability is not None:
        c.applicability = applicability.strip()[:40]
    if supporting_evidence_ids is not None:
        if supporting_evidence_ids:
            valid_ids = set(db.scalars(select(Evidence.id).where(Evidence.organisation_id == principal.organisation_id, Evidence.id.in_(supporting_evidence_ids))).all())
            c.supporting_evidence_ids = [eid for eid in supporting_evidence_ids if eid in valid_ids]
        else:
            c.supporting_evidence_ids = []
    if verification_status is not None:
        if verification_status not in ("unverified", "evidence_supported", "internal_verified"):
            raise HTTPException(422, "Invalid verification status")
        if verification_status == "internal_verified" and not principal.can("evidence.verify"):
            raise HTTPException(403, "Only authorised reviewers can mark controls internal_verified")
        c.verification_status = verification_status
    if owner is not None:
        c.owner = owner.strip()[:160]
    if next_review_date is not None:
        c.next_review_date = next_review_date
    if gap_summary is not None:
        c.gap_summary = gap_summary.strip()
    if remediation_note is not None:
        c.remediation_note = remediation_note.strip()
    c.last_assessed_at = datetime.now(timezone.utc)

    created_sla_id = None
    if create_sla_if_gap and c.status in ("not_implemented", "evidence_required", "partially_implemented"):
        sla = RemediationSlaTask(
            organisation_id=principal.organisation_id,
            title=f"Close compliance gap: {c.framework} {c.requirement_id} — {c.title}",
            source_type="compliance",
            source_id=str(c.id),
            priority="high" if c.status == "not_implemented" else "medium",
            owner=c.owner,
            due_date=c.next_review_date,
            remediation_notes=c.gap_summary or c.remediation_note or c.description,
            audit_history=[{"timestamp": iso(datetime.now(timezone.utc)), "actor": principal.user.email, "event": "auto_created_from_compliance_gap"}],
            created_by=principal.user.id,
        )
        db.add(sla)
        db.flush()
        created_sla_id = sla.id

    audit(db, principal, "compliance.update", "compliance_control", c.id, {"status": c.status, "verification_status": c.verification_status, "created_sla_id": created_sla_id}, request)
    db.commit()
    return {
        "id": c.id,
        "framework": c.framework,
        "requirement_id": c.requirement_id,
        "status": c.status,
        "verification_status": c.verification_status,
        "supporting_evidence_ids": c.supporting_evidence_ids,
        "created_sla_id": created_sla_id,
    }


# ---------------------------------------------------------------------------
# #34 Quantum Security Knowledge Centre
# ---------------------------------------------------------------------------
def get_knowledge_centre(db: Session, org_id: int, q: str = "", mode: str = "beginner") -> dict[str, Any]:
    ql = q.strip().lower()
    topics = [
        t for t in gov_engine.KNOWLEDGE_TOPICS
        if not ql or ql in f"{t['title']} {t['category']} {t[mode if mode in ('beginner', 'analyst', 'executive') else 'beginner']} {t['source']}".lower()
    ]
    faqs = [f for f in gov_engine.KNOWLEDGE_FAQS if not ql or ql in (f["q"] + " " + f["a"]).lower()]
    kb_hits = retrieve_kb(db, org_id, q or "post quantum cryptography ML-KEM ML-DSA", top_k=6)
    kb_items = [
        {
            "chunk_id": k.chunk_id,
            "document_id": k.document_id,
            "title": k.title,
            "publisher": k.publisher,
            "publication_date": k.publication_date,
            "version": k.version,
            "source_url": k.source_url,
            "section": k.section,
            "excerpt": k.content[:480],
        }
        for k in kb_hits
    ]
    return {
        "mode": mode if mode in ("beginner", "analyst", "executive") else "beginner",
        "topics": topics,
        "faqs": faqs,
        "authoritative_kb": kb_items,
    }


# ---------------------------------------------------------------------------
# #35 Alternative Supplier Intelligence
# ---------------------------------------------------------------------------
def _comp_row(e: SupplierComparisonEntry) -> dict[str, Any]:
    return {
        "id": e.id,
        "candidate_name": e.candidate_name,
        "linked_supplier_id": e.linked_supplier_id,
        "source_label": e.source_label,
        "weights_used": e.weights_used or {},
        "factors": e.factors or {},
        "total_score": e.total_score,
        "missing_info": e.missing_info or [],
        "shortlisted": e.shortlisted,
        "notes": e.notes,
        "updated_at": iso(e.updated_at),
    }


def list_alternative_suppliers(db: Session, org_id: int) -> dict[str, Any]:
    rows = db.scalars(
        select(SupplierComparisonEntry)
        .where(SupplierComparisonEntry.organisation_id == org_id)
        .order_by(desc(SupplierComparisonEntry.shortlisted), desc(SupplierComparisonEntry.total_score), SupplierComparisonEntry.candidate_name)
    ).all()
    state = pipeline.get_state(db, org_id)
    workspace_candidates = [
        {
            "supplier_id": s.id,
            "name": s.name,
            "category": s.category,
            "risk_score": round(state.scores[s.id].risk_score, 1) if s.id in state.scores else None,
            "confidence_level": state.scores[s.id].confidence.level if s.id in state.scores else "low",
        }
        for s in sorted(state.snap.suppliers.values(), key=lambda x: x.name)
    ]
    return {
        "factors_catalog": {k: {"default_weight": v[0], "description": v[1]} for k, v in gov_engine.COMPARISON_FACTORS.items()},
        "entries": [_comp_row(r) for r in rows],
        "workspace_suppliers": workspace_candidates,
        "notice": "Never guesses missing vendor scores: unprovided comparison criteria count as 0 and appear in Missing Information. Workspace-verified suppliers are explicitly separated from manually entered candidates.",
    }


def create_alternative_supplier(
    db: Session,
    principal: Principal,
    *,
    candidate_name: str,
    linked_supplier_id: int | None,
    source_label: str,
    factors: dict[str, float | None],
    custom_weights: dict[str, float] | None,
    shortlisted: bool,
    notes: str,
    request: Request | None = None,
) -> dict[str, Any]:
    if source_label not in ("workspace_verified", "self_reported", "manual_entry"):
        raise HTTPException(422, "Invalid source_label")
    if linked_supplier_id is not None:
        sup = db.get(Supplier, linked_supplier_id)
        if not sup or sup.organisation_id != principal.organisation_id:
            raise HTTPException(404, "Linked supplier not found")
    score, norm_w, missing = gov_engine.score_supplier_comparison(factors, custom_weights=custom_weights)
    clean_factors = {k: float(v) for k, v in factors.items() if k in gov_engine.COMPARISON_FACTORS and v is not None}
    entry = SupplierComparisonEntry(
        organisation_id=principal.organisation_id,
        candidate_name=candidate_name.strip(),
        linked_supplier_id=linked_supplier_id,
        source_label=source_label,
        weights_used=norm_w,
        factors=clean_factors,
        total_score=score,
        missing_info=missing,
        shortlisted=shortlisted,
        notes=notes.strip(),
        created_by=principal.user.id,
    )
    db.add(entry)
    db.flush()
    audit(db, principal, "alternatives.create", "supplier_comparison", entry.id, {"candidate": entry.candidate_name, "score": score, "source_label": source_label}, request)
    db.commit()
    return _comp_row(entry)


def toggle_alternative_shortlist(db: Session, principal: Principal, entry_id: int, shortlisted: bool, request: Request | None = None) -> dict[str, Any]:
    entry = db.get(SupplierComparisonEntry, entry_id)
    if not entry or entry.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Comparison entry not found")
    entry.shortlisted = shortlisted
    audit(db, principal, "alternatives.shortlist", "supplier_comparison", entry.id, {"shortlisted": shortlisted}, request)
    db.commit()
    return _comp_row(entry)


# ---------------------------------------------------------------------------
# #36 Certificate & Key Expiry Watchboard + #37 Concentration / SPOF Heatboard
# ---------------------------------------------------------------------------
def get_certificate_watchboard(db: Session, org_id: int) -> dict[str, Any]:
    assets = db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)).all()
    discoveries = db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id)).all()
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    apps = {e.id: e for e in db.scalars(select(Entity).where(Entity.organisation_id == org_id, Entity.entity_type == "application"))}
    recs = {r.asset_id: r for r in db.scalars(select(MigrationRecommendation).where(MigrationRecommendation.organisation_id == org_id)) if r.asset_id}
    return gov_engine.analyse_certificate_watchboard(assets, discoveries, sups, apps, recs)


def get_concentration_heatboard(db: Session, org_id: int) -> dict[str, Any]:
    state = pipeline.get_state(db, org_id)
    return gov_engine.analyse_concentration_heatboard(state.snap, state.scores)


# ---------------------------------------------------------------------------
# #38 Alert & Webhook Connector Config (SSRF + HMAC + Redacted Secrets)
# ---------------------------------------------------------------------------
def _webhook_row(c: WebhookConnector) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "url": c.url,
        "has_secret": bool(c.secret_encrypted),
        "event_subscriptions": c.event_subscriptions or [],
        "min_severity": c.min_severity,
        "recipient_emails": c.recipient_emails or [],
        "enabled": c.enabled,
        "confirmed_active": c.confirmed_active,
        "max_retries": c.max_retries,
        "timeout_seconds": c.timeout_seconds,
        "updated_at": iso(c.updated_at),
    }


def list_webhooks(db: Session, org_id: int) -> dict[str, Any]:
    connectors = db.scalars(select(WebhookConnector).where(WebhookConnector.organisation_id == org_id).order_by(desc(WebhookConnector.id))).all()
    logs = db.scalars(select(WebhookDeliveryLog).where(WebhookDeliveryLog.organisation_id == org_id).order_by(desc(WebhookDeliveryLog.id)).limit(40)).all()
    return {
        "connectors": [_webhook_row(c) for c in connectors],
        "deliveries": [
            {
                "id": d.id,
                "connector_id": d.connector_id,
                "event_type": d.event_type,
                "severity": d.severity,
                "payload_summary": d.payload_summary or {},
                "signature_header": d.signature_header,
                "attempt_count": d.attempt_count,
                "status": d.status,
                "http_status": d.http_status,
                "error_message": d.error_message,
                "created_at": iso(d.created_at),
            }
            for d in logs
        ],
        "notice": "External webhook HTTP calls remain skipped_inactive until explicitly enabled AND confirmed active. Signing secrets are encrypted at rest and never returned in API responses.",
    }


def create_webhook_connector(
    db: Session,
    principal: Principal,
    *,
    name: str,
    url: str,
    secret: str,
    event_subscriptions: list[str],
    min_severity: str,
    recipient_emails: list[str],
    enabled: bool,
    confirmed_active: bool,
    max_retries: int,
    timeout_seconds: int,
    request: Request | None = None,
) -> dict[str, Any]:
    if min_severity not in SEVERITY_ORDER:
        raise HTTPException(422, "Invalid severity threshold")
    try:
        clean_url = gov_engine.validate_webhook_url(url, resolve_dns=True)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    enc_secret = get_fernet().encrypt(secret.encode("utf-8")).decode("utf-8") if secret.strip() else ""
    conn = WebhookConnector(
        organisation_id=principal.organisation_id,
        name=name.strip(),
        url=clean_url,
        secret_encrypted=enc_secret,
        event_subscriptions=[e.strip() for e in event_subscriptions if e.strip()],
        min_severity=min_severity,
        recipient_emails=[e.strip() for e in recipient_emails if e.strip()],
        enabled=enabled,
        confirmed_active=confirmed_active,
        max_retries=max(1, min(5, max_retries)),
        timeout_seconds=max(1, min(15, timeout_seconds)),
        created_by=principal.user.id,
    )
    db.add(conn)
    db.flush()
    audit(db, principal, "webhook.create", "webhook_connector", conn.id, {"name": conn.name, "url": conn.url, "has_secret": bool(enc_secret)}, request)
    db.commit()
    return _webhook_row(conn)


def update_webhook_state(
    db: Session,
    principal: Principal,
    *,
    connector_id: int,
    enabled: bool | None = None,
    confirmed_active: bool | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    conn = db.get(WebhookConnector, connector_id)
    if not conn or conn.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Webhook connector not found")
    if enabled is not None:
        conn.enabled = enabled
    if confirmed_active is not None:
        conn.confirmed_active = confirmed_active
    audit(db, principal, "webhook.update", "webhook_connector", conn.id, {"enabled": conn.enabled, "confirmed_active": conn.confirmed_active}, request)
    db.commit()
    return _webhook_row(conn)


def trigger_webhook_event(
    db: Session,
    principal: Principal,
    *,
    connector_id: int,
    event_type: str,
    severity: str,
    summary: dict[str, Any],
    request: Request | None = None,
) -> dict[str, Any]:
    conn = db.get(WebhookConnector, connector_id)
    if not conn or conn.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Webhook connector not found")
    if severity not in SEVERITY_ORDER:
        raise HTTPException(422, "Invalid event severity")

    payload = {
        "event_type": event_type,
        "severity": severity,
        "organisation_id": principal.organisation_id,
        "timestamp": iso(datetime.now(timezone.utc)),
        "summary": summary,
    }
    payload_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = ""
    if conn.secret_encrypted:
        raw_secret = get_fernet().decrypt(conn.secret_encrypted.encode("utf-8")).decode("utf-8")
        sig = gov_engine.sign_webhook_payload(raw_secret, payload_bytes)

    if SEVERITY_ORDER[severity] < SEVERITY_ORDER.get(conn.min_severity, 2):
        log = WebhookDeliveryLog(
            organisation_id=principal.organisation_id,
            connector_id=conn.id,
            event_type=event_type,
            severity=severity,
            payload_summary=summary,
            signature_header=sig[:24] + "..." if sig else "",
            attempt_count=0,
            status="skipped_below_threshold",
            error_message=f"Severity '{severity}' is below configured threshold '{conn.min_severity}'.",
        )
        db.add(log)
        db.commit()
        return {"status": log.status, "delivery_id": log.id, "signature_preview": log.signature_header}

    if not (conn.enabled and conn.confirmed_active):
        log = WebhookDeliveryLog(
            organisation_id=principal.organisation_id,
            connector_id=conn.id,
            event_type=event_type,
            severity=severity,
            payload_summary=summary,
            signature_header=sig[:24] + "..." if sig else "",
            attempt_count=0,
            status="skipped_inactive",
            error_message="Connector is disabled or not confirmed_active; outbound HTTP dispatch skipped safely.",
        )
        db.add(log)
        audit(db, principal, "webhook.test_skipped", "webhook_connector", conn.id, {"event_type": event_type, "status": "skipped_inactive"}, request)
        db.commit()
        return {"status": log.status, "delivery_id": log.id, "signature_preview": log.signature_header, "message": log.error_message}

    # Live validated dispatch when explicitly enabled AND confirmed_active
    try:
        gov_engine.validate_webhook_url(conn.url, resolve_dns=True)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    headers = {"Content-Type": "application/json", "X-QuantumNexus-Event": event_type}
    if sig:
        headers["X-QuantumNexus-Signature"] = sig

    attempts = 0
    http_code: int | None = None
    err_msg = ""
    delivered = False
    for attempt in range(1, max(1, conn.max_retries) + 1):
        attempts = attempt
        try:
            with httpx.Client(timeout=float(conn.timeout_seconds or 5)) as client:
                resp = client.post(conn.url, content=payload_bytes, headers=headers)
            http_code = resp.status_code
            if 200 <= resp.status_code < 300:
                delivered = True
                break
            err_msg = f"HTTP {resp.status_code}"
        except Exception as exc:
            err_msg = str(exc)[:300]

    log = WebhookDeliveryLog(
        organisation_id=principal.organisation_id,
        connector_id=conn.id,
        event_type=event_type,
        severity=severity,
        payload_summary=summary,
        signature_header=sig[:24] + "..." if sig else "",
        attempt_count=attempts,
        status="delivered" if delivered else "failed",
        http_status=http_code,
        error_message=err_msg,
    )
    db.add(log)
    audit(db, principal, "webhook.dispatch", "webhook_connector", conn.id, {"event_type": event_type, "status": log.status, "http_status": http_code}, request)
    db.commit()
    return {"status": log.status, "delivery_id": log.id, "http_status": http_code, "attempts": attempts, "error": err_msg}


# ---------------------------------------------------------------------------
# #39 PQC Procurement & Contract Clause Generator
# ---------------------------------------------------------------------------
def _clause_row(d: ProcurementClauseDraft) -> dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "industry_key": d.industry_key,
        "supplier_type": d.supplier_type,
        "clause_category": d.clause_category,
        "standards": d.standards or [],
        "migration_expectations": d.migration_expectations,
        "purpose": d.purpose,
        "draft_text": d.draft_text,
        "assumptions": d.assumptions or [],
        "negotiation_notes": d.negotiation_notes or [],
        "missing_info": d.missing_info or [],
        "status": d.status,
        "approved_by": d.approved_by,
        "approved_at": iso(d.approved_at),
        "updated_at": iso(d.updated_at),
    }


def list_procurement_clauses(db: Session, org_id: int) -> dict[str, Any]:
    rows = db.scalars(select(ProcurementClauseDraft).where(ProcurementClauseDraft.organisation_id == org_id).order_by(desc(ProcurementClauseDraft.updated_at), desc(ProcurementClauseDraft.id))).all()
    return {
        "categories": gov_engine.CLAUSE_CATEGORIES,
        "items": [_clause_row(r) for r in rows],
        "legal_disclaimer": "Generated procurement clauses are structured drafts for legal and vendor-risk review only; they do not constitute formal legal advice.",
    }


def generate_procurement_clause(
    db: Session,
    principal: Principal,
    *,
    supplier_type: str,
    clause_category: str,
    standards: list[str],
    migration_expectations: str,
    requested_provider: str | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    org = db.get(Organisation, principal.organisation_id)
    ind_key = (org.industry if org and org.industry else "banking")
    kb_hits = retrieve_kb(db, principal.organisation_id, f"{clause_category} {' '.join(standards)} post quantum supplier CBOM", top_k=3)
    excerpts = [f"[{k.title} — {k.section}] {k.content[:320]}" for k in kb_hits]
    base = gov_engine.generate_procurement_clause_draft(
        industry_key=ind_key,
        supplier_type=supplier_type,
        clause_category=clause_category,
        standards=standards,
        migration_expectations=migration_expectations,
        rag_excerpts=excerpts,
    )
    ai_res = synthesise_with_fallback(
        db=db,
        org_id=principal.organisation_id,
        user_id=principal.user.id,
        feature="procurement_clause",
        system=(
            "You draft clear enterprise procurement PQC contract clauses for legal review. "
            "Do NOT present drafts as legal advice or guarantee compliance. Cite only retrieved NIST/CISA/CNSA standards."
        ),
        prompt=json.dumps({"clause_category": clause_category, "supplier_type": supplier_type, "standards": base["standards"], "excerpts": excerpts, "baseline_draft": base["draft_text"]}),
        deterministic_text=base["draft_text"],
        requested_provider=requested_provider,
    )
    row = ProcurementClauseDraft(
        organisation_id=principal.organisation_id,
        title=base["title"],
        industry_key=ind_key,
        supplier_type=supplier_type,
        clause_category=clause_category,
        standards=base["standards"],
        migration_expectations=migration_expectations,
        purpose=base["purpose"],
        draft_text=ai_res.text,
        assumptions=base["assumptions"],
        negotiation_notes=base["negotiation_notes"],
        missing_info=base["missing_info"],
        status="draft",
        created_by=principal.user.id,
    )
    db.add(row)
    db.flush()
    audit(db, principal, "procurement.draft", "procurement_clause", row.id, {"category": clause_category, "provider": ai_res.provider}, request)
    db.commit()
    return _clause_row(row)


def update_procurement_clause(
    db: Session,
    principal: Principal,
    *,
    clause_id: int,
    draft_text: str | None = None,
    status: str | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    row = db.get(ProcurementClauseDraft, clause_id)
    if not row or row.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Clause draft not found")
    if draft_text is not None:
        row.draft_text = draft_text.strip()
    if status is not None:
        if status not in ("draft", "reviewed", "approved"):
            raise HTTPException(422, "Invalid status")
        if status == "approved" and not principal.can("plan.approve"):
            raise HTTPException(403, "Only authorised approvers can approve procurement clauses")
        row.status = status
        if status == "approved":
            row.approved_by = principal.user.id
            row.approved_at = datetime.now(timezone.utc)
    audit(db, principal, f"procurement.{row.status}", "procurement_clause", row.id, {"status": row.status}, request)
    db.commit()
    return _clause_row(row)


# ---------------------------------------------------------------------------
# #40 Continuous Verification & Remediation SLA Tracker
# ---------------------------------------------------------------------------
def _sla_row(s: RemediationSlaTask, supplier_name: str = "") -> dict[str, Any]:
    today = date.today()
    days_remaining = (s.due_date - today).days if s.due_date else None
    overdue = bool(days_remaining is not None and days_remaining < 0 and s.status != "closed")
    escalation = s.escalation_level
    if overdue and days_remaining is not None:
        if days_remaining <= -14:
            escalation = max(escalation, 2)
        else:
            escalation = max(escalation, 1)
    return {
        "id": s.id,
        "title": s.title,
        "source_type": s.source_type,
        "source_id": s.source_id,
        "supplier_id": s.supplier_id,
        "supplier_name": supplier_name,
        "priority": s.priority,
        "owner": s.owner,
        "due_date": iso(s.due_date),
        "days_remaining": days_remaining,
        "overdue": overdue,
        "escalation_level": escalation,
        "status": "escalated" if overdue and s.status not in ("pending_verification", "closed") else s.status,
        "remediation_notes": s.remediation_notes,
        "closure_evidence": s.closure_evidence,
        "verified_by": s.verified_by,
        "resolved_at": iso(s.resolved_at),
        "audit_history": s.audit_history or [],
        "updated_at": iso(s.updated_at),
    }


def list_slas(db: Session, org_id: int) -> dict[str, Any]:
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    rows = db.scalars(select(RemediationSlaTask).where(RemediationSlaTask.organisation_id == org_id).order_by(RemediationSlaTask.due_date.asc().nullslast(), desc(RemediationSlaTask.id))).all()
    items = [_sla_row(r, sups[r.supplier_id].name if r.supplier_id in sups else "") for r in rows]
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "open": sum(1 for i in items if i["status"] in ("open", "in_progress", "escalated")),
            "overdue": sum(1 for i in items if i["overdue"]),
            "pending_verification": sum(1 for i in items if i["status"] == "pending_verification"),
            "closed_verified": sum(1 for i in items if i["status"] == "closed"),
        },
        "verification_rule": "SLAs never close automatically on deadline passage; verified closure requires documented closure evidence and reviewer sign-off.",
    }


def create_sla_task(
    db: Session,
    principal: Principal,
    *,
    title: str,
    source_type: str,
    source_id: str,
    supplier_id: int | None,
    priority: str,
    owner: str,
    due_date: date | None,
    remediation_notes: str,
    request: Request | None = None,
) -> dict[str, Any]:
    if priority not in ("critical", "high", "medium", "low"):
        raise HTTPException(422, "Invalid priority")
    sup_name = ""
    if supplier_id is not None:
        sup = db.get(Supplier, supplier_id)
        if not sup or sup.organisation_id != principal.organisation_id:
            raise HTTPException(404, "Supplier not found")
        sup_name = sup.name
    task = RemediationSlaTask(
        organisation_id=principal.organisation_id,
        title=title.strip(),
        source_type=source_type or "risk",
        source_id=str(source_id or ""),
        supplier_id=supplier_id,
        priority=priority,
        owner=owner.strip(),
        due_date=due_date,
        status="open",
        remediation_notes=remediation_notes.strip(),
        audit_history=[{"timestamp": iso(datetime.now(timezone.utc)), "actor": principal.user.email, "event": "created", "priority": priority}],
        created_by=principal.user.id,
    )
    db.add(task)
    db.flush()
    audit(db, principal, "sla.create", "remediation_sla", task.id, {"title": task.title, "priority": priority, "source_type": source_type}, request)
    db.commit()
    return _sla_row(task, sup_name)


def update_sla_task(
    db: Session,
    principal: Principal,
    *,
    sla_id: int,
    status: str | None = None,
    owner: str | None = None,
    due_date: date | None = None,
    remediation_notes: str | None = None,
    closure_evidence: str | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    task = db.get(RemediationSlaTask, sla_id)
    if not task or task.organisation_id != principal.organisation_id:
        raise HTTPException(404, "SLA task not found")
    if status is not None:
        if status == "closed":
            raise HTTPException(422, "Use the verified-closure endpoint (/verify-close) with closure evidence to close an SLA")
        if status not in ("open", "in_progress", "pending_verification", "escalated"):
            raise HTTPException(422, "Invalid status")
        task.status = status
    if owner is not None:
        task.owner = owner.strip()[:160]
    if due_date is not None:
        task.due_date = due_date
    if remediation_notes is not None:
        task.remediation_notes = remediation_notes.strip()
    if closure_evidence is not None:
        task.closure_evidence = closure_evidence.strip()
    hist = list(task.audit_history or [])
    hist.append({"timestamp": iso(datetime.now(timezone.utc)), "actor": principal.user.email, "event": f"updated ({task.status})"})
    task.audit_history = hist[-30:]
    audit(db, principal, "sla.update", "remediation_sla", task.id, {"status": task.status}, request)
    db.commit()
    sup = db.get(Supplier, task.supplier_id) if task.supplier_id else None
    return _sla_row(task, sup.name if sup else "")


def verify_and_close_sla(
    db: Session,
    principal: Principal,
    *,
    sla_id: int,
    closure_evidence: str,
    verification_note: str = "",
    request: Request | None = None,
) -> dict[str, Any]:
    if not (principal.can("evidence.verify") or principal.can("monitoring.manage")):
        raise HTTPException(403, "Verification privilege required to close SLA tasks")
    task = db.get(RemediationSlaTask, sla_id)
    if not task or task.organisation_id != principal.organisation_id:
        raise HTTPException(404, "SLA task not found")
    ev_txt = closure_evidence.strip() or task.closure_evidence.strip()
    if len(ev_txt) < 5:
        raise HTTPException(422, "Verified SLA closure requires concrete closure_evidence reference or summary")
    task.closure_evidence = ev_txt
    if verification_note.strip():
        task.remediation_notes = (task.remediation_notes + "\n" if task.remediation_notes else "") + f"[Verified Close] {verification_note.strip()}"
    task.status = "closed"
    task.verified_by = principal.user.id
    task.resolved_at = datetime.now(timezone.utc)
    hist = list(task.audit_history or [])
    hist.append({"timestamp": iso(task.resolved_at), "actor": principal.user.email, "event": "verified_closed", "evidence": ev_txt[:180]})
    task.audit_history = hist[-30:]
    audit(db, principal, "sla.verify_close", "remediation_sla", task.id, {"closure_evidence": ev_txt[:180]}, request)
    db.commit()
    sup = db.get(Supplier, task.supplier_id) if task.supplier_id else None
    return _sla_row(task, sup.name if sup else "")
