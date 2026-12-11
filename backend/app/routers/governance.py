"""Phase 8 Router: Governance, Compliance, Supplier Collaboration, Attestations, Scorecard, Audit, Knowledge, Alternatives, Cert Watchboard, Concentration, Webhooks, Procurement, & SLAs."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..security import Principal, require, verify_audit_chain
from ..services import governance_service as gov_svc

router = APIRouter(prefix="/api/governance", tags=["governance"])


# ---------------------------------------------------------------------------
# #27 Supplier Collaboration (Organisation Reviewer Side)
# ---------------------------------------------------------------------------
@router.get("/collaboration")
def list_collaboration(supplier_id: int | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_collab_requests(db, principal.organisation_id, supplier_id=supplier_id)


class CollabRequestIn(BaseModel):
    supplier_id: int
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(default="", max_length=3000)
    request_type: str = Field(default="pqc_readiness", max_length=50)
    due_date: date | None = None


@router.post("/collaboration/requests", status_code=201)
def create_collaboration_request(body: CollabRequestIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.create_collab_request(
        db,
        principal,
        supplier_id=body.supplier_id,
        title=body.title,
        description=body.description,
        request_type=body.request_type,
        due_date=body.due_date,
        request=request,
    )


class CollabReviewIn(BaseModel):
    decision: str
    reviewer_notes: str = Field(default="", max_length=3000)
    issue_attestation: bool = False
    trust_level: str = "evidence_supported"


@router.post("/collaboration/requests/{req_id}/review")
def review_collaboration_request(req_id: int, body: CollabReviewIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.review_collab_request(
        db,
        principal,
        req_id=req_id,
        decision=body.decision,
        reviewer_notes=body.reviewer_notes,
        issue_attestation_flag=body.issue_attestation,
        trust_level=body.trust_level,
        request=request,
    )


# ---------------------------------------------------------------------------
# #28 Privacy-Preserving Attestations
# ---------------------------------------------------------------------------
@router.get("/attestations")
def list_attestations(supplier_id: int | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_org_attestations(db, principal.organisation_id, supplier_id=supplier_id, include_private=True)


class AttestationIssueIn(BaseModel):
    supplier_id: int
    claim_category: str = Field(default="pqc_readiness", max_length=60)
    scope: str = Field(default="pqc_readiness", max_length=255)
    claims: dict[str, Any] = Field(default_factory=dict)
    disclosed_keys: list[str] = Field(default_factory=list)
    trust_level: str = "evidence_supported"
    valid_days: int = Field(default=365, ge=7, le=1825)


@router.post("/attestations", status_code=201)
def issue_attestation(body: AttestationIssueIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.issue_attestation_record(
        db,
        principal,
        supplier_id=body.supplier_id,
        claim_category=body.claim_category,
        scope=body.scope,
        claims=body.claims,
        disclosed_keys=body.disclosed_keys,
        trust_level=body.trust_level,
        valid_days=body.valid_days,
        request=request,
    )


@router.post("/attestations/{att_id}/verify")
def verify_attestation_ep(att_id: int, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.verify_and_log_attestation(db, principal, att_id, request=request)


class RevokeIn(BaseModel):
    reason: str = Field(default="Revoked by authorised administrator", max_length=240)


@router.post("/attestations/{att_id}/revoke")
def revoke_attestation_ep(att_id: int, body: RevokeIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.revoke_attestation_record(db, principal, att_id, reason=body.reason, request=request)


# ---------------------------------------------------------------------------
# #29 Enterprise Decision Centre
# ---------------------------------------------------------------------------
@router.get("/decisions")
def decision_centre(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.get_decision_centre(db, principal.organisation_id)


class DecisionIn(BaseModel):
    title: str = Field(min_length=4, max_length=255)
    problem_statement: str = Field(min_length=5, max_length=4000)
    business_justification: str = Field(min_length=5, max_length=4000)
    supporting_evidence: list[dict[str, Any]] = Field(min_length=1)
    proposed_actions: list[str] = Field(default_factory=list)
    owner: str = Field(min_length=2, max_length=160)
    deadline_date: date | None = None


@router.post("/decisions", status_code=201)
def create_decision(body: DecisionIn, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    return gov_svc.create_executive_decision(
        db,
        principal,
        title=body.title,
        problem_statement=body.problem_statement,
        business_justification=body.business_justification,
        supporting_evidence=body.supporting_evidence,
        proposed_actions=body.proposed_actions,
        owner=body.owner,
        deadline_date=body.deadline_date,
        request=request,
    )


class DecisionPatch(BaseModel):
    status: str
    decision_notes: str = Field(default="", max_length=3000)


@router.patch("/decisions/{decision_id}")
def patch_decision(decision_id: int, body: DecisionPatch, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    return gov_svc.update_executive_decision_status(
        db,
        principal,
        decision_id=decision_id,
        status=body.status,
        decision_notes=body.decision_notes,
        request=request,
    )


# ---------------------------------------------------------------------------
# #30 Quantum Readiness Scorecard
# ---------------------------------------------------------------------------
@router.get("/scorecard")
def get_scorecard(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.compute_readiness_scorecard_payload(db, principal.organisation_id)


class ScorecardSnapshotIn(BaseModel):
    custom_weights: dict[str, float] | None = None


@router.post("/scorecard/snapshot", status_code=201)
def snapshot_scorecard(body: ScorecardSnapshotIn | None = None, request: Request = None, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    return gov_svc.capture_scorecard_snapshot(db, principal, custom_weights=body.custom_weights if body else None, request=request)


@router.get("/scorecard/export.csv")
def export_scorecard_csv(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    csv_text = gov_svc.export_scorecard_csv(db, principal.organisation_id)
    return Response(content=csv_text, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="quantum-readiness-scorecard.csv"'})


# ---------------------------------------------------------------------------
# #31 Enterprise Audit Trail Explorer & Integrity Verification
# ---------------------------------------------------------------------------
@router.get("/audit")
def explore_audit(
    q: str = "",
    action: str = "",
    entity_type: str = "",
    user_email: str = "",
    limit: int = 200,
    principal: Principal = Depends(require("audit.read")),
    db: Session = Depends(get_db),
):
    return gov_svc.search_audit_logs(db, principal.organisation_id, q=q, action=action, entity_type=entity_type, user_email=user_email, limit=limit)


@router.get("/audit/verify")
def verify_audit(principal: Principal = Depends(require("audit.read")), db: Session = Depends(get_db)):
    return verify_audit_chain(db, principal.organisation_id)


@router.get("/audit/export.csv")
def export_audit_csv(limit: int = 500, principal: Principal = Depends(require("audit.read")), db: Session = Depends(get_db)):
    csv_text = gov_svc.export_audit_csv(db, principal.organisation_id, limit=limit)
    return Response(content=csv_text, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="quantum-nexus-audit-log.csv"'})


# ---------------------------------------------------------------------------
# #32 Compliance Intelligence
# ---------------------------------------------------------------------------
@router.get("/compliance")
def get_compliance(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.get_compliance_dashboard(db, principal.organisation_id)


class ComplianceControlPatch(BaseModel):
    status: str | None = None
    applicability: str | None = None
    supporting_evidence_ids: list[int] | None = None
    verification_status: str | None = None
    owner: str | None = None
    next_review_date: date | None = None
    gap_summary: str | None = None
    remediation_note: str | None = None
    create_sla_if_gap: bool = False


@router.patch("/compliance/controls/{control_id}")
def patch_compliance_control(control_id: int, body: ComplianceControlPatch, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    return gov_svc.update_compliance_control(
        db,
        principal,
        control_id=control_id,
        status=body.status,
        applicability=body.applicability,
        supporting_evidence_ids=body.supporting_evidence_ids,
        verification_status=body.verification_status,
        owner=body.owner,
        next_review_date=body.next_review_date,
        gap_summary=body.gap_summary,
        remediation_note=body.remediation_note,
        create_sla_if_gap=body.create_sla_if_gap,
        request=request,
    )


# ---------------------------------------------------------------------------
# #34 Quantum Security Knowledge Centre
# ---------------------------------------------------------------------------
@router.get("/knowledge")
def get_knowledge(q: str = "", mode: str = "beginner", principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.get_knowledge_centre(db, principal.organisation_id, q=q, mode=mode)


# ---------------------------------------------------------------------------
# #35 Alternative Supplier Intelligence
# ---------------------------------------------------------------------------
@router.get("/alternative-suppliers")
def list_alternatives(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_alternative_suppliers(db, principal.organisation_id)


class AlternativeSupplierIn(BaseModel):
    candidate_name: str = Field(min_length=2, max_length=200)
    linked_supplier_id: int | None = None
    source_label: str = "manual_entry"
    factors: dict[str, float | None] = Field(default_factory=dict)
    custom_weights: dict[str, float] | None = None
    shortlisted: bool = False
    notes: str = Field(default="", max_length=2000)


@router.post("/alternative-suppliers", status_code=201)
def create_alternative(body: AlternativeSupplierIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.create_alternative_supplier(
        db,
        principal,
        candidate_name=body.candidate_name,
        linked_supplier_id=body.linked_supplier_id,
        source_label=body.source_label,
        factors=body.factors,
        custom_weights=body.custom_weights,
        shortlisted=body.shortlisted,
        notes=body.notes,
        request=request,
    )


class ShortlistPatch(BaseModel):
    shortlisted: bool


@router.patch("/alternative-suppliers/{entry_id}/shortlist")
def shortlist_alternative(entry_id: int, body: ShortlistPatch, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    return gov_svc.toggle_alternative_shortlist(db, principal, entry_id, body.shortlisted, request=request)


# ---------------------------------------------------------------------------
# #36 Certificate & Key Expiry Watchboard + #37 Concentration/SPOF Heatboard
# ---------------------------------------------------------------------------
@router.get("/certificates")
def certificate_watchboard(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.get_certificate_watchboard(db, principal.organisation_id)


@router.get("/concentration")
def concentration_heatboard(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.get_concentration_heatboard(db, principal.organisation_id)


# ---------------------------------------------------------------------------
# #38 Alert & Webhook Connector Config
# ---------------------------------------------------------------------------
@router.get("/webhooks")
def list_webhooks(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_webhooks(db, principal.organisation_id)


class WebhookIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    url: str = Field(min_length=8, max_length=500)
    secret: str = Field(default="", max_length=256)
    event_subscriptions: list[str] = Field(default_factory=lambda: ["critical_warning", "cert_expiry", "sla_overdue"])
    min_severity: str = "medium"
    recipient_emails: list[str] = Field(default_factory=list)
    enabled: bool = False
    confirmed_active: bool = False
    max_retries: int = Field(default=3, ge=1, le=5)
    timeout_seconds: int = Field(default=5, ge=1, le=15)


@router.post("/webhooks", status_code=201)
def create_webhook(body: WebhookIn, request: Request, principal: Principal = Depends(require("settings.write")), db: Session = Depends(get_db)):
    return gov_svc.create_webhook_connector(
        db,
        principal,
        name=body.name,
        url=body.url,
        secret=body.secret,
        event_subscriptions=body.event_subscriptions,
        min_severity=body.min_severity,
        recipient_emails=body.recipient_emails,
        enabled=body.enabled,
        confirmed_active=body.confirmed_active,
        max_retries=body.max_retries,
        timeout_seconds=body.timeout_seconds,
        request=request,
    )


class WebhookPatch(BaseModel):
    enabled: bool | None = None
    confirmed_active: bool | None = None


@router.patch("/webhooks/{connector_id}")
def patch_webhook(connector_id: int, body: WebhookPatch, request: Request, principal: Principal = Depends(require("settings.write")), db: Session = Depends(get_db)):
    return gov_svc.update_webhook_state(db, principal, connector_id=connector_id, enabled=body.enabled, confirmed_active=body.confirmed_active, request=request)


class WebhookTriggerIn(BaseModel):
    event_type: str = Field(default="test_alert", max_length=80)
    severity: str = "high"
    summary: dict[str, Any] = Field(default_factory=lambda: {"message": "Quantum Nexus verification event"})


@router.post("/webhooks/{connector_id}/trigger")
def trigger_webhook(connector_id: int, body: WebhookTriggerIn, request: Request, principal: Principal = Depends(require("settings.write")), db: Session = Depends(get_db)):
    return gov_svc.trigger_webhook_event(db, principal, connector_id=connector_id, event_type=body.event_type, severity=body.severity, summary=body.summary, request=request)


# ---------------------------------------------------------------------------
# #39 PQC Procurement & Contract Clause Generator
# ---------------------------------------------------------------------------
@router.get("/procurement")
def list_clauses(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_procurement_clauses(db, principal.organisation_id)


class ClauseGenerateIn(BaseModel):
    supplier_type: str = Field(default="software_vendor", max_length=80)
    clause_category: str = Field(default="pqc_migration_commitments", max_length=80)
    standards: list[str] = Field(default_factory=lambda: ["NIST FIPS 203", "NIST FIPS 204", "NIST FIPS 205"])
    migration_expectations: str = Field(default="", max_length=2000)
    provider: str | None = None


@router.post("/procurement/generate", status_code=201)
def generate_clause(body: ClauseGenerateIn, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    return gov_svc.generate_procurement_clause(
        db,
        principal,
        supplier_type=body.supplier_type,
        clause_category=body.clause_category,
        standards=body.standards,
        migration_expectations=body.migration_expectations,
        requested_provider=body.provider,
        request=request,
    )


class ClausePatch(BaseModel):
    draft_text: str | None = Field(default=None, max_length=15000)
    status: str | None = None


@router.patch("/procurement/{clause_id}")
def patch_clause(clause_id: int, body: ClausePatch, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    return gov_svc.update_procurement_clause(db, principal, clause_id=clause_id, draft_text=body.draft_text, status=body.status, request=request)


# ---------------------------------------------------------------------------
# #40 Continuous Verification & Remediation SLA Tracker
# ---------------------------------------------------------------------------
@router.get("/slas")
def list_slas(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return gov_svc.list_slas(db, principal.organisation_id)


class SlaIn(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    source_type: str = Field(default="risk", max_length=50)
    source_id: str = Field(default="", max_length=80)
    supplier_id: int | None = None
    priority: str = "high"
    owner: str = Field(default="", max_length=160)
    due_date: date | None = None
    remediation_notes: str = Field(default="", max_length=3000)


@router.post("/slas", status_code=201)
def create_sla(body: SlaIn, request: Request, principal: Principal = Depends(require("monitoring.manage")), db: Session = Depends(get_db)):
    return gov_svc.create_sla_task(
        db,
        principal,
        title=body.title,
        source_type=body.source_type,
        source_id=body.source_id,
        supplier_id=body.supplier_id,
        priority=body.priority,
        owner=body.owner,
        due_date=body.due_date,
        remediation_notes=body.remediation_notes,
        request=request,
    )


class SlaPatch(BaseModel):
    status: str | None = None
    owner: str | None = None
    due_date: date | None = None
    remediation_notes: str | None = None
    closure_evidence: str | None = None


@router.patch("/slas/{sla_id}")
def patch_sla(sla_id: int, body: SlaPatch, request: Request, principal: Principal = Depends(require("monitoring.manage")), db: Session = Depends(get_db)):
    return gov_svc.update_sla_task(
        db,
        principal,
        sla_id=sla_id,
        status=body.status,
        owner=body.owner,
        due_date=body.due_date,
        remediation_notes=body.remediation_notes,
        closure_evidence=body.closure_evidence,
        request=request,
    )


class SlaVerifyCloseIn(BaseModel):
    closure_evidence: str = Field(min_length=5, max_length=3000)
    verification_note: str = Field(default="", max_length=2000)


@router.post("/slas/{sla_id}/verify-close")
def verify_close_sla(sla_id: int, body: SlaVerifyCloseIn, request: Request, principal: Principal = Depends(require("monitoring.manage")), db: Session = Depends(get_db)):
    return gov_svc.verify_and_close_sla(db, principal, sla_id=sla_id, closure_evidence=body.closure_evidence, verification_note=body.verification_note, request=request)
