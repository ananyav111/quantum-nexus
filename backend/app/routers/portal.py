"""Supplier-facing portal. Supplier users can only ever see and change their own supplier record.

The customer's internal graph (applications, business services, other suppliers) is never exposed here.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines.industries import get_industry_template
from ..models import Assessment, Attestation, CryptographicAsset, Evidence, MonitoringEvent, Organisation, Supplier
from ..security import Principal, audit, require_supplier_user
from ..seed_data import QUESTIONNAIRE
from ..serializers import asset_row, evidence_row, iso
from ..services.attest import create_attestation, verify_attestation
from ..services import governance_service as gov_svc
from .common import changed, state
from .evidence import EVIDENCE_TYPES, _create_evidence

router = APIRouter(prefix="/api/portal", tags=["supplier-portal"])


def _sup(db: Session, p: Principal) -> Supplier:
    s = db.get(Supplier, p.supplier_id)
    if not s:
        raise HTTPException(404, "Supplier record not found")
    return s


@router.get("/me")
def portal_me(principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    s = _sup(db, principal)
    st = state(db, principal)
    sc = st.scores[s.id]
    org = db.get(Organisation, s.organisation_id)
    now = datetime.now(timezone.utc)
    q = db.scalar(select(Assessment).where(Assessment.supplier_id == s.id).order_by(Assessment.created_at.desc()))
    remediation = [
        {"id": e.id, "title": e.title, "description": e.description, "severity": e.severity, "status": e.status, "detected_at": iso(e.detected_at)}
        for e in db.scalars(select(MonitoringEvent).where(MonitoringEvent.supplier_id == s.id, MonitoringEvent.status != "resolved").order_by(MonitoringEvent.detected_at.desc()))
    ]
    tpl = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)
    questions = list(QUESTIONNAIRE) + list(tpl.get("assessment_questions", []))
    return {
        "customer": org.name,
        "customer_industry": tpl["label"],
        "supplier": {"id": s.id, "name": s.name, "industry": s.industry, "tier": s.tier, "migration_target_date": iso(s.migration_target_date),
                     "data_lifetime_years": s.data_lifetime_years, "next_assessment_at": iso(s.next_assessment_at), "is_demo": s.is_demo},
        "passport": {
            "status": sc.status, "readiness_score": sc.readiness_score, "migration_progress": sc.migration_progress,
            "confidence_score": sc.confidence.score, "confidence_level": sc.confidence.level, "confidence_explanation": sc.confidence.explanation,
            "missing_scope": sc.confidence.missing_scope, "contradictions": sc.confidence.contradictions,
            "open_vulnerable": sc.open_vulnerable, "asset_total": sc.asset_total, "lifetime_reason": sc.lifetime.reason,
        },
        "requested_actions": [a for a in sc.recommended_actions if "redundancy" not in a.lower()],
        "remediation_items": remediation,
        "questionnaire": {"questions": questions, "answers": q.answers if q else {}, "status": q.status if q else "not_started", "completeness": q.completeness if q else 0},
        "evidence": [evidence_row(e, s.name, now) for e in db.scalars(select(Evidence).where(Evidence.supplier_id == s.id).order_by(Evidence.issued_at.desc()))],
        "assets": [asset_row(a, s.name) for a in db.scalars(select(CryptographicAsset).where(CryptographicAsset.supplier_id == s.id).limit(300))],
        "attestations": [
            {"id": a.id, "scope": a.scope, "issued_at": iso(a.issued_at), "expires_at": iso(a.expires_at), "revoked": a.revoked,
             "trust_level": a.trust_level or "self_declared", "claim_category": a.claim_category or "pqc_readiness",
             "verification_history": a.verification_history or [],
             "claims": {k: v["value"] for k, v in a.salted_claims.items()}, "disclosed": a.disclosed_claim_keys}
            for a in db.scalars(select(Attestation).where(Attestation.supplier_id == s.id))
        ],
        "collab_requests": gov_svc.list_collab_requests(db, s.organisation_id, supplier_id=s.id)["items"],
        "evidence_types": EVIDENCE_TYPES,
        "privacy": "Only your organisation's own records are shown. Undisclosed attestation claims are never shared with the customer.",
    }


class QuestionnaireIn(BaseModel):
    answers: dict[str, Any]
    submit: bool = False


@router.post("/questionnaire")
def save_questionnaire(body: QuestionnaireIn, request: Request, principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    s = _sup(db, principal)
    org = db.get(Organisation, s.organisation_id)
    tpl = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)
    all_q = list(QUESTIONNAIRE) + list(tpl.get("assessment_questions", []))
    keys = {q["key"]: q for q in all_q}
    clean: dict[str, Any] = {}
    for k, v in body.answers.items():
        if k not in keys:
            continue
        q = keys[k]
        if q["type"] == "choice" and v not in q["options"] and v not in (None, ""):
            raise HTTPException(422, f"Invalid answer for {k}")
        if q["type"] == "multi":
            v = [x for x in (v or []) if x in q["options"]]
        if q["type"] == "number" and v not in (None, ""):
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise HTTPException(422, f"{k} must be a number") from None
            if v < 0 or v > 100:
                raise HTTPException(422, f"{k} out of range")
        if q["type"] == "date" and v:
            try:
                date.fromisoformat(v)
            except ValueError:
                raise HTTPException(422, f"{k} must be YYYY-MM-DD") from None
        if q["type"] == "text":
            v = str(v or "")[:1000]
        clean[k] = v
    answered = sum(1 for k in keys if clean.get(k) not in (None, "", []))
    completeness = round(answered / len(keys), 2)
    a = db.scalar(select(Assessment).where(Assessment.supplier_id == s.id, Assessment.status == "draft"))
    if a is None:
        a = Assessment(organisation_id=s.organisation_id, supplier_id=s.id, answers={}, status="draft")
        db.add(a)
    a.answers, a.completeness = clean, completeness
    if body.submit:
        a.status, a.submitted_at, a.submitted_by = "submitted", datetime.now(timezone.utc), principal.user.id
        s.assessed = True
        s.last_assessed_at = datetime.now(timezone.utc)
        s.next_assessment_at = datetime.now(timezone.utc) + timedelta(days=90)
        if clean.get("target_date"):
            s.migration_target_date = date.fromisoformat(clean["target_date"])
        if clean.get("data_retention_years") not in (None, ""):
            s.data_lifetime_years = float(clean["data_retention_years"])
        db.add(Evidence(organisation_id=s.organisation_id, supplier_id=s.id, evidence_type="self_declaration", title="Supplier PQC readiness questionnaire (self-declaration)",
                        source="supplier", verification_status="unverified", issued_at=datetime.now(timezone.utc), expires_at=datetime.now(timezone.utc) + timedelta(days=365),
                        scope=["migration_plan"], claims_pqc_ready=clean.get("pqc_ready_claim") == "yes", uploaded_by=principal.user.id,
                        notes="Self-declared answers; not independent verification."))
        db.add(MonitoringEvent(organisation_id=s.organisation_id, supplier_id=s.id, event_type="assessment_submitted", severity="info",
                               title=f"{s.name}: readiness questionnaire submitted", description=f"Completeness {completeness:.0%}.", trigger="event"))
    audit(db, principal, "portal.questionnaire_submit" if body.submit else "portal.questionnaire_save", "supplier", s.id, {"completeness": completeness}, request)
    db.commit()
    if body.submit:
        changed(db, s.organisation_id)
    return {"ok": True, "status": a.status, "completeness": completeness}


@router.post("/evidence", status_code=201)
async def portal_evidence(
    request: Request,
    evidence_type: str = Form(...),
    title: str = Form(..., min_length=3, max_length=255),
    issued_at: str | None = Form(None),
    expires_at: str | None = Form(None),
    claims_pqc_ready: bool = Form(False),
    notes: str = Form("", max_length=2000),
    file: UploadFile | None = File(None),
    principal: Principal = Depends(require_supplier_user),
    db: Session = Depends(get_db),
):
    if evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(422, "Invalid evidence type")
    s = _sup(db, principal)
    # Supplier-submitted evidence is always recorded with source 'supplier' and requires customer verification.
    return await _create_evidence(db, principal, request, s, evidence_type, title, issued_at, expires_at, claims_pqc_ready, "supplier", notes, file)


class AttestIn(BaseModel):
    scope: str = Field(min_length=3, max_length=255)
    claims: dict[str, Any] = Field(min_length=1, max_length=30)
    disclosed: list[str] = Field(default_factory=list)
    valid_days: int = Field(default=365, ge=7, le=730)


@router.post("/attestations", status_code=201)
def portal_attest(body: AttestIn, request: Request, principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    s = _sup(db, principal)
    for k in body.claims:
        if not isinstance(k, str) or len(k) > 60:
            raise HTTPException(422, "Claim keys must be short strings")
    att = create_attestation(db, s, body.scope, body.claims, body.disclosed, body.valid_days)
    audit(db, principal, "portal.attestation_signed", "attestation", att.id, {"scope": body.scope, "disclosed": att.disclosed_claim_keys}, request)
    db.commit()
    changed(db, s.organisation_id)
    return {"id": att.id, "algorithm": att.algorithm, "verification": verify_attestation(db, att, include_private=True)}


@router.post("/attestations/{att_id}/revoke")
def portal_revoke(att_id: int, request: Request, principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    a = db.get(Attestation, att_id)
    if not a or a.supplier_id != principal.supplier_id:
        raise HTTPException(404, "Attestation not found")
    a.revoked, a.revoked_at = True, datetime.now(timezone.utc)
    for ev in db.scalars(select(Evidence).where(Evidence.signature_reference == a.id)):
        ev.verification_status = "rejected"
        ev.notes += "\nAttestation revoked by supplier."
    audit(db, principal, "portal.attestation_revoked", "attestation", a.id, {}, request)
    db.commit()
    changed(db, a.organisation_id)
    return {"ok": True}


class RemediationUpdate(BaseModel):
    note: str = Field(min_length=3, max_length=1000)
    status: Literal["acknowledged"] = "acknowledged"


@router.post("/remediation/{event_id}")
def portal_remediation(event_id: int, body: RemediationUpdate, request: Request, principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    e = db.get(MonitoringEvent, event_id)
    if not e or e.supplier_id != principal.supplier_id:
        raise HTTPException(404, "Item not found")
    e.status = "acknowledged"
    e.resolution_note = (e.resolution_note + "\n" if e.resolution_note else "") + f"[supplier] {body.note}"
    audit(db, principal, "portal.remediation_update", "event", e.id, {"note": body.note}, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Phase 8: Supplier Collaboration Portal Requests & Submissions
# ---------------------------------------------------------------------------
@router.get("/requests")
def portal_collab_requests(principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    s = _sup(db, principal)
    return gov_svc.list_collab_requests(db, s.organisation_id, supplier_id=s.id)


class CollabSubmitIn(BaseModel):
    supported_algorithms: list[str] = Field(default_factory=list)
    migration_timeline: str = Field(default="", max_length=400)
    crypto_inventory_notes: str = Field(default="", max_length=2000)
    evidence_id: int | None = None
    notes: str = Field(default="", max_length=2000)


@router.post("/requests/{req_id}/submit")
def portal_submit_collab_request(req_id: int, body: CollabSubmitIn, request: Request, principal: Principal = Depends(require_supplier_user), db: Session = Depends(get_db)):
    s = _sup(db, principal)
    return gov_svc.submit_collab_response(
        db,
        principal,
        req_id=req_id,
        supplier_id=s.id,
        supported_algorithms=body.supported_algorithms,
        migration_timeline=body.migration_timeline,
        crypto_inventory_notes=body.crypto_inventory_notes,
        evidence_id=body.evidence_id,
        notes=body.notes,
        request=request,
    )
