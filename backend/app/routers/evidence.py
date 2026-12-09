"""Evidence repository, verification workflow, attestations and the Crypto-Agility & Compatibility Lab."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines.crypto import PQC_STANDARDS
from ..models import Attestation, AuditLog, CompatibilityTest, Evidence, MonitoringEvent, Supplier
from ..security import Principal, audit, require
from ..serializers import evidence_row, iso
from ..services.attest import disclosed_view, verify_attestation
from ..services.evidence_store import discover_from_upload, resolve_path, store_upload
from .common import changed, get_supplier

router = APIRouter(prefix="/api", tags=["evidence"])

EVIDENCE_TYPES = ["technical_scan", "cryptographic_inventory", "certificate_inspection", "signed_migration_report", "compatibility_test", "independent_audit", "self_declaration"]
DEFAULT_SCOPE = {
    "independent_audit": ["inventory", "technical", "migration_plan", "attestation"],
    "technical_scan": ["technical"],
    "cryptographic_inventory": ["inventory"],
    "certificate_inspection": ["technical"],
    "signed_migration_report": ["migration_plan", "attestation"],
    "self_declaration": ["migration_plan"],
    "compatibility_test": ["technical"],
}


@router.get("/evidence")
def list_evidence(supplier_id: int | None = None, verification_status: str | None = None, evidence_type: str | None = None, expired: bool | None = None,
                  principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(Evidence, Supplier.name).join(Supplier, Supplier.id == Evidence.supplier_id).where(Evidence.organisation_id == principal.organisation_id)
    if supplier_id:
        q = q.where(Evidence.supplier_id == supplier_id)
    if verification_status:
        q = q.where(Evidence.verification_status == verification_status)
    if evidence_type:
        q = q.where(Evidence.evidence_type == evidence_type)
    now = datetime.now(timezone.utc)
    rows = [evidence_row(e, n, now) for e, n in db.execute(q.order_by(Evidence.issued_at.desc())).all()]
    if expired is not None:
        rows = [r for r in rows if r["expired"] == expired]
    expiring = [r for r in rows if not r["expired"] and r["expires_at"] and datetime.fromisoformat(r["expires_at"]) <= now + timedelta(days=30)]
    return {"items": rows, "total": len(rows), "types": EVIDENCE_TYPES, "expiring_soon": len(expiring)}


@router.post("/evidence", status_code=201)
async def upload_evidence(
    request: Request,
    supplier_id: int = Form(...),
    evidence_type: str = Form(...),
    title: str = Form(..., min_length=3, max_length=255),
    issued_at: str | None = Form(None),
    expires_at: str | None = Form(None),
    claims_pqc_ready: bool = Form(False),
    source: Literal["supplier", "independent", "platform"] = Form("supplier"),
    notes: str = Form("", max_length=2000),
    file: UploadFile | None = File(None),
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    if evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(422, f"evidence_type must be one of {EVIDENCE_TYPES}")
    s = get_supplier(db, principal, supplier_id)
    return await _create_evidence(db, principal, request, s, evidence_type, title, issued_at, expires_at, claims_pqc_ready, source, notes, file)


async def _create_evidence(db, principal, request, s: Supplier, evidence_type, title, issued_at, expires_at, claims_pqc_ready, source, notes, file):
    try:
        issued = datetime.fromisoformat(issued_at).replace(tzinfo=timezone.utc) if issued_at else datetime.now(timezone.utc)
        expires = datetime.fromisoformat(expires_at).replace(tzinfo=timezone.utc) if expires_at else issued + timedelta(days=365)
    except ValueError:
        raise HTTPException(422, "Dates must be ISO format (YYYY-MM-DD)") from None
    if expires <= issued:
        raise HTTPException(422, "Expiry must be after issue date")
    rel = name = digest = None
    discovery_result = None
    ev = Evidence(organisation_id=s.organisation_id, supplier_id=s.id, evidence_type=evidence_type, title=title, source=source,
                  verification_status="pending" if evidence_type != "self_declaration" else "unverified", issued_at=issued, expires_at=expires,
                  scope=DEFAULT_SCOPE[evidence_type], claims_pqc_ready=claims_pqc_ready, notes=notes, uploaded_by=principal.user.id)
    if file is not None and file.filename:
        rel, name, data, digest = await store_upload(file, s.organisation_id, s.id)
        ev.file_reference, ev.file_name, ev.file_sha256 = rel, name, digest
        discovery_result = discover_from_upload(db, s, name, data, evidence_type)
    db.add(ev)
    s.assessed = True
    s.last_assessed_at = datetime.now(timezone.utc)
    db.add(MonitoringEvent(organisation_id=s.organisation_id, supplier_id=s.id, event_type="evidence_submitted", severity="info",
                           title=f"{s.name}: new evidence submitted", description=f"{title} ({evidence_type.replace('_', ' ')}) awaiting verification.", trigger="event"))
    audit(db, principal, "evidence.upload", "evidence", "", {"supplier_id": s.id, "type": evidence_type, "file": name, "sha256": digest}, request)
    db.commit()
    changed(db, s.organisation_id)
    return {"evidence": evidence_row(ev, s.name, datetime.now(timezone.utc)), "discovery": discovery_result}


class VerifyIn(BaseModel):
    status: Literal["verified", "rejected", "pending"]
    note: str = Field(default="", max_length=1000)


@router.post("/evidence/{evidence_id}/verify")
def verify_evidence(evidence_id: int, body: VerifyIn, request: Request, principal: Principal = Depends(require("evidence.verify")), db: Session = Depends(get_db)):
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence not found")
    if ev.evidence_type == "self_declaration" and body.status == "verified":
        raise HTTPException(422, "A self-declaration cannot be marked independently verified. Upload corroborating technical evidence instead.")
    ev.verification_status = body.status
    if body.note:
        ev.notes = (ev.notes + "\n" if ev.notes else "") + f"[{body.status} by {principal.user.email}] {body.note}"
    audit(db, principal, f"evidence.{body.status}", "evidence", ev.id, {"note": body.note}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True, "verification_status": ev.verification_status}


class ContradictionIn(BaseModel):
    contradiction: bool
    note: str = Field(default="", max_length=1000)


@router.post("/evidence/{evidence_id}/contradiction")
def flag_contradiction(evidence_id: int, body: ContradictionIn, request: Request, principal: Principal = Depends(require("evidence.verify")), db: Session = Depends(get_db)):
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence not found")
    ev.contradiction, ev.contradiction_note = body.contradiction, body.note
    audit(db, principal, "evidence.contradiction", "evidence", ev.id, body.model_dump(), request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True}


@router.get("/evidence/{evidence_id}/download")
def download_evidence(evidence_id: int, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.organisation_id != principal.organisation_id or not ev.file_reference:
        raise HTTPException(404, "File not found")
    audit(db, principal, "evidence.download", "evidence", ev.id, {}, request)
    db.commit()
    return FileResponse(resolve_path(ev.file_reference), filename=ev.file_name or "evidence", media_type="application/octet-stream")


@router.delete("/evidence/{evidence_id}")
def delete_evidence(evidence_id: int, request: Request, principal: Principal = Depends(require("evidence.verify")), db: Session = Depends(get_db)):
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence not found")
    audit(db, principal, "evidence.delete", "evidence", ev.id, {"title": ev.title}, request)
    db.delete(ev)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True}


@router.get("/evidence/audit-timeline")
def evidence_audit(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AuditLog).where(AuditLog.organisation_id == principal.organisation_id, AuditLog.action.like("evidence.%")).order_by(AuditLog.created_at.desc()).limit(100)
    )
    return [{"id": r.id, "action": r.action, "user_email": r.user_email, "entity_id": r.entity_id, "details": r.details, "created_at": iso(r.created_at)} for r in rows]


# ---------------------------------------------------------------------------
# Attestations
# ---------------------------------------------------------------------------
@router.get("/attestations")
def list_attestations(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(Attestation, Supplier.name).join(Supplier, Supplier.id == Attestation.supplier_id).where(Attestation.organisation_id == principal.organisation_id)
    return [
        {"id": a.id, "supplier_id": a.supplier_id, "supplier_name": n, "scope": a.scope, "algorithm": a.algorithm, "issued_at": iso(a.issued_at),
         "expires_at": iso(a.expires_at), "revoked": a.revoked, "disclosed_claims": {k: v["value"] for k, v in disclosed_view(a, False).items()},
         "undisclosed_count": len(a.salted_claims) - len(a.disclosed_claim_keys), "is_demo": a.is_demo}
        for a, n in db.execute(q.order_by(Attestation.issued_at.desc())).all()
    ]


@router.post("/attestations/{att_id}/verify")
def verify_att(att_id: int, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    a = db.get(Attestation, att_id)
    if not a or a.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Attestation not found")
    res = verify_attestation(db, a, include_private=False)
    audit(db, principal, "attestation.verify", "attestation", a.id, {"valid": res["valid"]}, request)
    db.commit()
    return res


# ---------------------------------------------------------------------------
# Crypto-Agility & Compatibility Lab
# ---------------------------------------------------------------------------
TEST_TYPES = ["tls_hybrid_kex", "ml_kem_support", "ml_dsa_signing", "ml_dsa_cert_chain", "slh_dsa_signing", "downgrade_resistance", "rollback_readiness", "application_compatibility"]


@router.get("/compat")
def list_compat(supplier_id: int | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(CompatibilityTest, Supplier.name).join(Supplier, Supplier.id == CompatibilityTest.supplier_id).where(CompatibilityTest.organisation_id == principal.organisation_id)
    if supplier_id:
        q = q.where(CompatibilityTest.supplier_id == supplier_id)
    items = [
        {"id": c.id, "supplier_id": c.supplier_id, "supplier_name": n, "test_type": c.test_type, "target": c.target, "algorithm": c.algorithm, "result": c.result,
         "details": c.details, "source": c.source, "executed_at": iso(c.executed_at), "is_demo": c.is_demo}
        for c, n in db.execute(q.order_by(CompatibilityTest.executed_at.desc())).all()
    ]
    summary: dict[str, int] = {}
    for i in items:
        summary[i["result"]] = summary.get(i["result"], 0) + 1
    return {"items": items, "summary": summary, "test_types": TEST_TYPES, "standards": PQC_STANDARDS}


class CompatIn(BaseModel):
    supplier_id: int
    test_type: str
    target: str = Field(default="", max_length=255)
    algorithm: str = Field(default="", max_length=60)
    result: Literal["pass", "fail", "partial", "not_run"]
    details: str = Field(default="", max_length=2000)


@router.post("/compat", status_code=201)
def record_compat(body: CompatIn, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    if body.test_type not in TEST_TYPES:
        raise HTTPException(422, f"test_type must be one of {TEST_TYPES}")
    s = get_supplier(db, principal, body.supplier_id)
    c = CompatibilityTest(organisation_id=s.organisation_id, supplier_id=s.id, test_type=body.test_type, target=body.target, algorithm=body.algorithm,
                          result=body.result, details=body.details, source="manual_record")
    db.add(c)
    if body.result == "fail":
        db.add(MonitoringEvent(organisation_id=s.organisation_id, supplier_id=s.id, event_type="compatibility_failed", severity="high",
                               title=f"{s.name}: PQC compatibility test failed", description=f"{body.test_type.replace('_', ' ')} failed (manually recorded).",
                               trigger="event", reassessment_required=True))
    audit(db, principal, "compat.record", "supplier", s.id, body.model_dump(), request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": c.id}
