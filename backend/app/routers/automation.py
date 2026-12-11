"""Phase 5 Smart Automation API (/api/automation/*): 7-step onboarding, supplier/crypto discovery, and evidence tasks."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import discovery as disc_engine
from ..engines.rag import sanitize_untrusted_text
from .suppliers import ENTITY_TYPE_FOR
from ..models import (
    CryptographicAsset,
    CryptoDiscovery,
    Dependency,
    DiscoveredSupplier,
    DocumentAnalysis,
    Entity,
    Evidence,
    EvidenceTask,
    Organisation,
    Supplier,
)
from ..security import Principal, audit, require
from ..serializers import iso
from ..services.automation import (
    CRYPTO_TOOLTIPS,
    EVIDENCE_CATEGORIES,
    EVIDENCE_TASK_STATUSES,
    INTEGRATION_STATUS,
    PRIVATE_KEY_RE,
    build_onboarding_summary,
    explain_algorithm,
    extract_supplier_candidates_from_csv,
    extract_supplier_candidates_from_document,
    generate_smart_evidence_checklist,
    save_onboarding_step,
    stage_crypto_discoveries_from_bytes,
    stage_discovered_supplier,
)
from ..services.doc_intel import analyze_document_bytes, read_validated_upload
from .common import changed, get_supplier

router = APIRouter(prefix="/api/automation", tags=["automation"])


# ---------------------------------------------------------------------------
# Feature 15: 7-Step Guided Onboarding
# ---------------------------------------------------------------------------
class OnboardingStepIn(BaseModel):
    current_step: int = Field(ge=1, le=7)
    mark_completed: int | None = Field(default=None, ge=1, le=7)
    mark_skipped: int | None = Field(default=None, ge=1, le=7)
    profile_patch: dict[str, Any] | None = None
    step_data_patch: dict[str, Any] | None = None
    finish: bool = False


class ServiceIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    criticality: int = Field(default=4, ge=1, le=5)
    description: str = Field(default="", max_length=1000)


class ApplicationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    criticality: int = Field(default=4, ge=1, le=5)
    purpose: str = Field(default="", max_length=500)
    business_owner: str = Field(default="", max_length=120)
    deployment_environment: str = Field(default="cloud", max_length=80)
    data_sensitivity: Literal["public", "internal", "confidential", "restricted"] = "confidential"
    service_ids: list[int] = Field(default_factory=list)


@router.get("/onboarding")
def get_onboarding(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    out = build_onboarding_summary(db, principal.organisation_id, principal.user.id)
    db.commit()
    return out


@router.put("/onboarding/step")
def put_onboarding_step(
    body: OnboardingStepIn,
    request: Request,
    principal: Principal = Depends(require("supplier.write")),
    db: Session = Depends(get_db),
):
    st = save_onboarding_step(
        db,
        principal,
        current_step=body.current_step,
        mark_completed=body.mark_completed,
        mark_skipped=body.mark_skipped,
        profile_patch=body.profile_patch,
        step_data_patch=body.step_data_patch,
        finish=body.finish,
    )
    audit(
        db,
        principal,
        "onboarding.step",
        "onboarding_state",
        st.id,
        {"current_step": st.current_step, "completed": st.completed_steps, "skipped": st.skipped_steps, "finish": body.finish},
        request,
    )
    db.commit()
    return build_onboarding_summary(db, principal.organisation_id, principal.user.id)


@router.post("/onboarding/services", status_code=201)
def add_service(body: ServiceIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    clean = body.name.strip()
    existing = db.scalar(
        select(Entity).where(
            Entity.organisation_id == principal.organisation_id,
            Entity.entity_type == "business_service",
            Entity.name.ilike(clean),
        )
    )
    if existing:
        raise HTTPException(409, f"Business service '{clean}' already exists.")
    node = Entity(
        organisation_id=principal.organisation_id,
        name=clean,
        entity_type="business_service",
        criticality=body.criticality,
        description=sanitize_untrusted_text(body.description, 1000),
    )
    db.add(node)
    db.flush()
    org_root = db.scalar(
        select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "organisation")
    )
    if org_root:
        db.add(
            Dependency(
                organisation_id=principal.organisation_id,
                source_entity_id=node.id,
                target_entity_id=org_root.id,
                relationship_type="depends_on",
                strength=1.0,
                criticality=body.criticality,
            )
        )
    audit(db, principal, "onboarding.service_create", "entity", node.id, {"name": clean}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": node.id, "name": node.name, "criticality": node.criticality, "description": node.description}


@router.patch("/onboarding/services/{svc_id}")
def update_service(svc_id: int, body: ServiceIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    node = db.get(Entity, svc_id)
    if not node or node.organisation_id != principal.organisation_id or node.entity_type != "business_service":
        raise HTTPException(404, "Business service not found")
    node.name = body.name.strip()
    node.criticality = body.criticality
    node.description = sanitize_untrusted_text(body.description, 1000)
    audit(db, principal, "onboarding.service_update", "entity", node.id, {"name": node.name}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": node.id, "name": node.name, "criticality": node.criticality, "description": node.description}


@router.delete("/onboarding/services/{svc_id}")
def delete_service(svc_id: int, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    node = db.get(Entity, svc_id)
    if not node or node.organisation_id != principal.organisation_id or node.entity_type != "business_service":
        raise HTTPException(404, "Business service not found")
    audit(db, principal, "onboarding.service_delete", "entity", node.id, {"name": node.name}, request)
    db.delete(node)
    db.commit()
    changed(db, principal.organisation_id)
    return {"deleted": True, "id": svc_id}


@router.post("/onboarding/applications", status_code=201)
def add_application(body: ApplicationIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    clean = body.name.strip()
    existing = db.scalar(
        select(Entity).where(
            Entity.organisation_id == principal.organisation_id,
            Entity.entity_type == "application",
            Entity.name.ilike(clean),
        )
    )
    if existing:
        raise HTTPException(409, f"Application '{clean}' already exists.")
    meta = {
        "purpose": sanitize_untrusted_text(body.purpose, 500),
        "business_owner": sanitize_untrusted_text(body.business_owner, 120),
        "deployment_environment": sanitize_untrusted_text(body.deployment_environment, 80),
        "data_sensitivity": body.data_sensitivity,
    }
    node = Entity(
        organisation_id=principal.organisation_id,
        name=clean,
        entity_type="application",
        criticality=body.criticality,
        description=meta["purpose"],
        metadata_json=meta,
    )
    db.add(node)
    db.flush()
    linked = []
    for sid in body.service_ids:
        tgt = db.get(Entity, sid)
        if tgt and tgt.organisation_id == principal.organisation_id and tgt.entity_type == "business_service":
            db.add(
                Dependency(
                    organisation_id=principal.organisation_id,
                    source_entity_id=node.id,
                    target_entity_id=tgt.id,
                    relationship_type="depends_on",
                    strength=0.85,
                    criticality=tgt.criticality,
                )
            )
            linked.append(tgt.id)
    audit(db, principal, "onboarding.app_create", "entity", node.id, {"name": clean, "service_ids": linked}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": node.id, "name": node.name, "criticality": node.criticality, "metadata": meta, "service_ids": linked}


@router.patch("/onboarding/applications/{app_id}")
def update_application(app_id: int, body: ApplicationIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    node = db.get(Entity, app_id)
    if not node or node.organisation_id != principal.organisation_id or node.entity_type != "application":
        raise HTTPException(404, "Application not found")
    meta = {
        "purpose": sanitize_untrusted_text(body.purpose, 500),
        "business_owner": sanitize_untrusted_text(body.business_owner, 120),
        "deployment_environment": sanitize_untrusted_text(body.deployment_environment, 80),
        "data_sensitivity": body.data_sensitivity,
    }
    node.name = body.name.strip()
    node.criticality = body.criticality
    node.description = meta["purpose"]
    node.metadata_json = meta
    # Replace service dependencies cleanly
    db.query(Dependency).filter(
        Dependency.organisation_id == principal.organisation_id,
        Dependency.source_entity_id == node.id,
    ).delete()
    linked = []
    for sid in body.service_ids:
        tgt = db.get(Entity, sid)
        if tgt and tgt.organisation_id == principal.organisation_id and tgt.entity_type == "business_service":
            db.add(
                Dependency(
                    organisation_id=principal.organisation_id,
                    source_entity_id=node.id,
                    target_entity_id=tgt.id,
                    relationship_type="depends_on",
                    strength=0.85,
                    criticality=tgt.criticality,
                )
            )
            linked.append(tgt.id)
    audit(db, principal, "onboarding.app_update", "entity", node.id, {"name": node.name}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": node.id, "name": node.name, "criticality": node.criticality, "metadata": meta, "service_ids": linked}


@router.delete("/onboarding/applications/{app_id}")
def delete_application(app_id: int, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    node = db.get(Entity, app_id)
    if not node or node.organisation_id != principal.organisation_id or node.entity_type != "application":
        raise HTTPException(404, "Application not found")
    audit(db, principal, "onboarding.app_delete", "entity", node.id, {"name": node.name}, request)
    db.delete(node)
    db.commit()
    changed(db, principal.organisation_id)
    return {"deleted": True, "id": app_id}


# ---------------------------------------------------------------------------
# Feature 16: Automated Supplier & Dependency Discovery
# ---------------------------------------------------------------------------
class DiscoveredSupplierManualIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    industry: str = Field(default="Technology", max_length=100)
    category: str = Field(default="software_vendor", max_length=50)
    country: str = Field(default="", max_length=80)
    criticality: int = Field(default=3, ge=1, le=5)
    services_provided: list[str] = Field(default_factory=list)
    applications_supported: list[str] = Field(default_factory=list)
    crypto_dependencies: list[str] = Field(default_factory=list)


class DiscoveredSupplierReviewIn(BaseModel):
    decision: Literal["approve", "reject", "edit"]
    name: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=50)
    country: str | None = Field(default=None, max_length=80)
    criticality: int | None = Field(default=None, ge=1, le=5)
    services_provided: list[str] | None = None
    applications_supported: list[str] | None = None
    crypto_dependencies: list[str] | None = None
    reviewer_notes: str = Field(default="", max_length=1000)


def _disc_sup_row(r: DiscoveredSupplier, sup_map: dict[int, str]) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "industry": r.industry,
        "category": r.category,
        "country": r.country,
        "criticality": r.criticality,
        "services_provided": r.services_provided or [],
        "applications_supported": r.applications_supported or [],
        "crypto_dependencies": r.crypto_dependencies or [],
        "data_source": r.data_source,
        "source_document_id": r.source_document_id,
        "confidence_score": r.confidence_score,
        "confidence_level": r.confidence_level,
        "status": r.status,
        "duplicate_of_supplier_id": r.duplicate_of_supplier_id,
        "duplicate_of_name": sup_map.get(r.duplicate_of_supplier_id or -1, ""),
        "linked_supplier_id": r.linked_supplier_id,
        "reviewer_notes": r.reviewer_notes,
        "created_at": iso(r.created_at),
    }


@router.get("/supplier-discovery")
def list_supplier_discoveries(status: str | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(DiscoveredSupplier).where(DiscoveredSupplier.organisation_id == principal.organisation_id)
    if status:
        q = q.where(DiscoveredSupplier.status == status)
    rows = list(db.scalars(q.order_by(desc(DiscoveredSupplier.created_at), desc(DiscoveredSupplier.id))))
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    entities = list(db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id)))
    return {
        "items": [_disc_sup_row(r, sups) for r in rows],
        "integrations": INTEGRATION_STATUS,
        "applications": [{"id": e.id, "name": e.name} for e in entities if e.entity_type == "application"],
        "services": [{"id": e.id, "name": e.name} for e in entities if e.entity_type == "business_service"],
    }


@router.post("/supplier-discovery/manual", status_code=201)
def add_discovered_supplier(
    body: DiscoveredSupplierManualIn,
    request: Request,
    principal: Principal = Depends(require("supplier.write")),
    db: Session = Depends(get_db),
):
    row = stage_discovered_supplier(
        db,
        principal.organisation_id,
        name=body.name,
        industry=body.industry,
        category=body.category,
        country=body.country,
        criticality=body.criticality,
        services_provided=body.services_provided,
        applications_supported=body.applications_supported,
        crypto_dependencies=body.crypto_dependencies,
        data_source="manual_registration",
        confidence_score=60.0,
        confidence_level="medium",
    )
    audit(db, principal, "supplier_discovery.stage", "discovered_supplier", row.id, {"name": row.name, "duplicate": row.duplicate_of_supplier_id}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    return _disc_sup_row(row, sups)


@router.post("/supplier-discovery/upload")
async def upload_for_supplier_discovery(
    request: Request,
    file: UploadFile = File(...),
    principal: Principal = Depends(require("supplier.write")),
    db: Session = Depends(get_db),
):
    file_name, ext, data = await read_validated_upload(file)
    if PRIVATE_KEY_RE.search(data[:100000].decode("utf-8", errors="ignore")):
        raise HTTPException(422, "Security block: uploaded file appears to contain private key material.")

    if ext == ".csv":
        staged = extract_supplier_candidates_from_csv(db, principal.organisation_id, file_name, data)
    else:
        parsed = analyze_document_bytes(principal.organisation_id, file_name, ext, data)
        doc = DocumentAnalysis(
            organisation_id=principal.organisation_id,
            uploaded_by=principal.user.id,
            file_name=file_name[:255],
            file_ext=ext[:20],
            file_size_bytes=len(data),
            file_sha256=parsed["sha256"],
            storage_ref=parsed["storage_ref"],
            status=parsed["status"],
            error_message=parsed["error_message"],
            summary=parsed["summary"],
            extracted_metadata=parsed["extracted_metadata"],
            findings=parsed["findings"],
            missing_info=parsed["missing_info"],
            recommendations=parsed["recommendations"],
            confidence_level=parsed["confidence_level"],
        )
        db.add(doc)
        db.flush()
        staged = extract_supplier_candidates_from_document(db, principal.organisation_id, doc)

    audit(db, principal, "supplier_discovery.extract", "discovered_supplier", "", {"file": file_name, "candidates": len(staged)}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    return {"extracted": len(staged), "items": [_disc_sup_row(r, sups) for r in staged]}


@router.post("/supplier-discovery/{disc_id}/review")
def review_supplier_discovery(
    disc_id: int,
    body: DiscoveredSupplierReviewIn,
    request: Request,
    principal: Principal = Depends(require("supplier.write")),
    db: Session = Depends(get_db),
):
    row = db.get(DiscoveredSupplier, disc_id)
    if not row or row.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Discovered supplier candidate not found.")

    if body.name:
        row.name = sanitize_untrusted_text(body.name.strip(), 200)
    if body.category:
        row.category = re.sub(r"[^a-z0-9_]", "_", body.category.lower())[:50] or row.category
    if body.country is not None:
        row.country = sanitize_untrusted_text(body.country, 80)
    if body.criticality is not None:
        row.criticality = body.criticality
    if body.services_provided is not None:
        row.services_provided = [sanitize_untrusted_text(s, 140) for s in body.services_provided if s.strip()]
    if body.applications_supported is not None:
        row.applications_supported = [sanitize_untrusted_text(a, 140) for a in body.applications_supported if a.strip()]
    if body.crypto_dependencies is not None:
        row.crypto_dependencies = [sanitize_untrusted_text(c, 80) for c in body.crypto_dependencies if c.strip()]
    row.reviewed_by = principal.user.id
    if body.reviewer_notes:
        row.reviewer_notes = sanitize_untrusted_text(body.reviewer_notes, 1000)

    if body.decision == "reject":
        row.status = "rejected"
        audit(db, principal, "supplier_discovery.reject", "discovered_supplier", row.id, {"name": row.name}, request)
        db.commit()
        sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
        return _disc_sup_row(row, sups)

    if body.decision == "edit":
        row.status = "pending_review"
        audit(db, principal, "supplier_discovery.edit", "discovered_supplier", row.id, {"name": row.name}, request)
        db.commit()
        sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
        return _disc_sup_row(row, sups)

    # Approve -> link existing duplicate or promote cleanly into Supplier + Entity + Dependency
    sup = db.scalar(select(Supplier).where(Supplier.organisation_id == principal.organisation_id, Supplier.name.ilike(row.name)))
    if not sup and row.duplicate_of_supplier_id:
        sup = db.get(Supplier, row.duplicate_of_supplier_id)
    if not sup:
        sup = Supplier(
            organisation_id=principal.organisation_id,
            name=row.name,
            industry=row.industry or "Technology",
            category=row.category or "software_vendor",
            tier=1,
            criticality=row.criticality,
            country=row.country,
            description=f"Promoted from discovery source: {row.data_source}.",
            assessed=False,
            authorised_scan_targets=[],
        )
        db.add(sup)
        db.flush()

    sup_ent = db.scalar(select(Entity).where(Entity.supplier_id == sup.id))
    if not sup_ent:
        sup_ent = Entity(
            organisation_id=principal.organisation_id,
            name=sup.name,
            entity_type=ENTITY_TYPE_FOR.get(sup.category, "supplier"),
            supplier_id=sup.id,
            criticality=sup.criticality,
            description=sup.description,
        )
        db.add(sup_ent)
        db.flush()

    # Map supplier -> supported applications & business services
    org_entities = {
        e.name.strip().lower(): e
        for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))
    }
    for target_name in (row.applications_supported or []) + (row.services_provided or []):
        tgt = org_entities.get(target_name.strip().lower())
        if tgt and tgt.id != sup_ent.id:
            exists_edge = db.scalar(
                select(Dependency).where(
                    Dependency.source_entity_id == sup_ent.id,
                    Dependency.target_entity_id == tgt.id,
                    Dependency.relationship_type == "supplies",
                )
            )
            if not exists_edge:
                db.add(
                    Dependency(
                        organisation_id=principal.organisation_id,
                        source_entity_id=sup_ent.id,
                        target_entity_id=tgt.id,
                        relationship_type="supplies",
                        strength=0.7,
                        criticality=tgt.criticality,
                        evidence_reference=f"discovery:{row.data_source}"[:255],
                    )
                )

    row.linked_supplier_id = sup.id
    row.status = "verified"
    audit(db, principal, "supplier_discovery.approve", "discovered_supplier", row.id, {"supplier_id": sup.id, "name": sup.name}, request)
    db.commit()
    changed(db, principal.organisation_id)
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    return _disc_sup_row(row, sups)


# ---------------------------------------------------------------------------
# Feature 17: Automated Cryptographic Discovery Improvements
# ---------------------------------------------------------------------------
class ManualCryptoDiscoveryIn(BaseModel):
    asset_name: str = Field(min_length=2, max_length=255)
    algorithm: str = Field(min_length=2, max_length=80)
    key_size: int | None = Field(default=None, ge=32, le=16384)
    usage: Literal["key_exchange", "signature", "encryption", "authentication"] = "key_exchange"
    location: str = Field(default="", max_length=255)
    tls_reference: str = Field(default="", max_length=120)
    supplier_id: int | None = None
    application_entity_id: int | None = None
    service_entity_id: int | None = None


class AuthorisedTlsIn(BaseModel):
    supplier_id: int
    host: str = Field(min_length=3, max_length=255)
    port: int = Field(default=443, ge=1, le=65535)
    authorised: bool


class CryptoReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    supplier_id: int | None = None
    reviewer_notes: str = Field(default="", max_length=1000)


def _crypto_disc_row(r: CryptoDiscovery, sup_map: dict[int, str], ent_map: dict[int, str]) -> dict:
    return {
        "id": r.id,
        "supplier_id": r.supplier_id,
        "supplier_name": sup_map.get(r.supplier_id or -1, ""),
        "application_entity_id": r.application_entity_id,
        "application_name": ent_map.get(r.application_entity_id or -1, ""),
        "service_entity_id": r.service_entity_id,
        "service_name": ent_map.get(r.service_entity_id or -1, ""),
        "source_type": r.source_type,
        "source_name": r.source_name,
        "asset_name": r.asset_name,
        "asset_type": r.asset_type,
        "algorithm": r.algorithm,
        "key_size": r.key_size,
        "usage": r.usage,
        "location": r.location,
        "cert_subject": r.cert_subject,
        "cert_issuer": r.cert_issuer,
        "cert_not_before": iso(r.cert_not_before),
        "cert_expires_at": iso(r.cert_expires_at),
        "signature_algorithm": r.signature_algorithm,
        "public_key_algorithm": r.public_key_algorithm,
        "tls_reference": r.tls_reference,
        "classification": r.classification,
        "quantum_vulnerable": r.quantum_vulnerable,
        "explanation": r.explanation,
        "confidence_level": r.confidence_level,
        "evidence_snippet": r.evidence_snippet,
        "status": r.status,
        "imported_asset_id": r.imported_asset_id,
        "reviewer_notes": r.reviewer_notes,
        "created_at": iso(r.created_at),
    }


@router.get("/crypto-discovery")
def list_crypto_discoveries(status: str | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == principal.organisation_id)
    if status:
        q = q.where(CryptoDiscovery.status == status)
    rows = list(db.scalars(q.order_by(desc(CryptoDiscovery.created_at), desc(CryptoDiscovery.id))))
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ents = list(db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id)))
    ent_map = {e.id: e.name for e in ents}
    cls_counts: dict[str, int] = {}
    for r in rows:
        cls_counts[r.classification] = cls_counts.get(r.classification, 0) + 1
    return {
        "items": [_crypto_disc_row(r, sups, ent_map) for r in rows],
        "classification_counts": cls_counts,
        "tooltips": CRYPTO_TOOLTIPS,
        "suppliers": [{"id": sid, "name": sname} for sid, sname in sups.items()],
        "applications": [{"id": e.id, "name": e.name} for e in ents if e.entity_type == "application"],
        "services": [{"id": e.id, "name": e.name} for e in ents if e.entity_type == "business_service"],
    }


@router.post("/crypto-discovery/scan")
async def scan_crypto_file(
    request: Request,
    authorised: bool = Form(...),
    supplier_id: int | None = Form(None),
    application_entity_id: int | None = Form(None),
    service_entity_id: int | None = Form(None),
    tls_reference: str = Form(""),
    file: UploadFile = File(...),
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    if not authorised:
        raise HTTPException(422, "Authorisation confirmation is required before running cryptographic discovery.")
    if supplier_id is not None:
        get_supplier(db, principal, supplier_id)
    file_name, ext, data = await read_validated_upload(file)
    doc, staged = stage_crypto_discoveries_from_bytes(
        db,
        principal,
        file_name=file_name,
        ext=ext,
        data=data,
        supplier_id=supplier_id,
        application_entity_id=application_entity_id,
        service_entity_id=service_entity_id,
        tls_reference=tls_reference,
    )
    audit(
        db,
        principal,
        "crypto_discovery.scan",
        "document_analysis",
        doc.id,
        {"file": file_name, "staged": len(staged)},
        request,
    )
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ent_map = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    return {"document_id": doc.id, "staged": len(staged), "items": [_crypto_disc_row(r, sups, ent_map) for r in staged]}


@router.post("/crypto-discovery/manual", status_code=201)
def add_manual_crypto_discovery(
    body: ManualCryptoDiscoveryIn,
    request: Request,
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    if PRIVATE_KEY_RE.search(body.asset_name + " " + body.location):
        raise HTTPException(422, "Security block: private key content is prohibited.")
    if body.supplier_id is not None:
        get_supplier(db, principal, body.supplier_id)
    cls_name, q_vuln, explanation = explain_algorithm(body.algorithm, body.key_size, body.usage)
    row = CryptoDiscovery(
        organisation_id=principal.organisation_id,
        supplier_id=body.supplier_id,
        application_entity_id=body.application_entity_id,
        service_entity_id=body.service_entity_id,
        source_type="manual",
        source_name="Manual Application / Inventory Entry",
        asset_name=sanitize_untrusted_text(body.asset_name.strip(), 255),
        asset_type="algorithm",
        algorithm=sanitize_untrusted_text(body.algorithm.strip(), 80),
        key_size=body.key_size,
        usage=body.usage,
        location=sanitize_untrusted_text(body.location.strip(), 255),
        tls_reference=sanitize_untrusted_text(body.tls_reference.strip(), 120),
        classification=cls_name,
        quantum_vulnerable=q_vuln,
        explanation=explanation,
        confidence_level="medium",
        evidence_snippet="Manual onboarding / analyst entry awaiting approval",
        status="pending_review",
    )
    db.add(row)
    db.flush()
    audit(db, principal, "crypto_discovery.manual", "crypto_discovery", row.id, {"algorithm": row.algorithm}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ent_map = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    return _crypto_disc_row(row, sups, ent_map)


@router.post("/crypto-discovery/authorised-tls")
def scan_authorised_tls(
    body: AuthorisedTlsIn,
    request: Request,
    principal: Principal = Depends(require("scan.run")),
    db: Session = Depends(get_db),
):
    if not body.authorised:
        raise HTTPException(422, "Explicit authorisation confirmation is required before probing a TLS endpoint.")
    sup = get_supplier(db, principal, body.supplier_id)
    allowed_hosts = {str(h).strip().lower() for h in (sup.authorised_scan_targets or [])}
    if body.host.strip().lower() not in allowed_hosts:
        raise HTTPException(
            403,
            f"Unauthorised scan target '{body.host}'. Add it to {sup.name}'s authorised scan targets first.",
        )
    try:
        probe = disc_engine.probe_tls(body.host.strip(), body.port, timeout=4.0)
    except Exception as exc:
        raise HTTPException(502, f"TLS probe failed for {body.host}:{body.port} ({type(exc).__name__}: {str(exc)[:140]}).") from exc

    cert = probe.get("certificate") or {}
    alg = str(cert.get("algorithm") or probe.get("cipher") or "TLS")
    cls_name, q_vuln, explanation = explain_algorithm(alg, cert.get("key_size"), "key_exchange")
    row = CryptoDiscovery(
        organisation_id=principal.organisation_id,
        supplier_id=sup.id,
        source_type="authorised_tls",
        source_name=f"{body.host}:{body.port}",
        asset_name=f"TLS Endpoint {body.host}:{body.port}",
        asset_type="tls_endpoint",
        algorithm=alg,
        key_size=cert.get("key_size"),
        usage="key_exchange",
        location=f"{body.host}:{body.port}",
        cert_expires_at=cert.get("cert_expires_at"),
        signature_algorithm=str(cert.get("signature_algorithm") or ""),
        tls_reference=f"{probe.get('tls_version') or ''} · {probe.get('cipher') or ''}".strip(" ·"),
        classification=cls_name,
        quantum_vulnerable=q_vuln,
        explanation=explanation,
        confidence_level="high",
        evidence_snippet=f"Authorised TLS handshake on {body.host}:{body.port}",
        status="pending_review",
    )
    db.add(row)
    db.flush()
    audit(db, principal, "crypto_discovery.tls_probe", "crypto_discovery", row.id, {"host": body.host, "port": body.port}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ent_map = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    return _crypto_disc_row(row, sups, ent_map)


@router.post("/crypto-discovery/{disc_id}/review")
def review_crypto_discovery(
    disc_id: int,
    body: CryptoReviewIn,
    request: Request,
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    row = db.get(CryptoDiscovery, disc_id)
    if not row or row.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Cryptographic discovery item not found.")
    row.reviewed_by = principal.user.id
    if body.reviewer_notes:
        row.reviewer_notes = sanitize_untrusted_text(body.reviewer_notes, 1000)

    if body.decision == "reject":
        row.status = "rejected"
        audit(db, principal, "crypto_discovery.reject", "crypto_discovery", row.id, {"asset_name": row.asset_name}, request)
        db.commit()
        sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
        ent_map = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
        return {"skipped_verified": False, "item": _crypto_disc_row(row, sups, ent_map)}

    sup_id = body.supplier_id or row.supplier_id
    if sup_id is None:
        first_sup = db.scalar(select(Supplier).where(Supplier.organisation_id == principal.organisation_id).order_by(Supplier.id))
        if not first_sup:
            raise HTTPException(422, "Select or register a supplier before importing approved cryptographic assets.")
        sup_id = first_sup.id
    else:
        get_supplier(db, principal, sup_id)

    # Preserve existing verified assets untouched
    existing = db.scalar(
        select(CryptographicAsset).where(
            CryptographicAsset.organisation_id == principal.organisation_id,
            CryptographicAsset.supplier_id == sup_id,
            CryptographicAsset.asset_name.ilike(row.asset_name),
            CryptographicAsset.algorithm.ilike(row.algorithm),
        )
    )
    skipped_verified = False
    if existing and existing.verification_status == "verified":
        skipped_verified = True
        row.imported_asset_id = existing.id
    elif existing:
        row.imported_asset_id = existing.id
    else:
        asset = CryptographicAsset(
            organisation_id=principal.organisation_id,
            supplier_id=sup_id,
            asset_name=row.asset_name,
            asset_type=row.asset_type,
            algorithm=row.algorithm,
            key_size=row.key_size,
            usage=row.usage,
            location=row.location or row.source_name,
            exposure="internal",
            data_lifetime_years=5,
            quantum_vulnerable=row.quantum_vulnerable,
            discovery_source=f"phase5:{row.source_type}",
            verification_status="self_reported" if row.confidence_level == "medium" else "pending",
            cert_expires_at=row.cert_expires_at,
            migration_status="not_started" if row.quantum_vulnerable else "completed",
            target_algorithm="",
        )
        db.add(asset)
        db.flush()
        row.imported_asset_id = asset.id

    row.supplier_id = sup_id
    row.status = "approved"
    audit(
        db,
        principal,
        "crypto_discovery.approve",
        "crypto_discovery",
        row.id,
        {"imported_asset_id": row.imported_asset_id, "skipped_verified": skipped_verified},
        request,
    )
    db.commit()
    changed(db, principal.organisation_id)
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    ent_map = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    return {"skipped_verified": skipped_verified, "item": _crypto_disc_row(row, sups, ent_map)}


# ---------------------------------------------------------------------------
# Feature 18: Smart Evidence Collection Workflow
# ---------------------------------------------------------------------------
class EvidenceTaskCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(default="", max_length=2000)
    category: str
    supplier_id: int | None = None
    application_entity_id: int | None = None
    related_risk: str = Field(default="", max_length=200)
    required: bool = True
    assigned_owner: str = Field(default="", max_length=160)
    due_date: date | None = None


class EvidenceTaskPatchIn(BaseModel):
    assigned_owner: str | None = Field(default=None, max_length=160)
    due_date: date | None = None
    required: bool | None = None
    status: Literal["not_requested", "requested", "submitted", "under_review", "expired"] | None = None
    related_risk: str | None = Field(default=None, max_length=200)


class EvidenceTaskReviewIn(BaseModel):
    decision: Literal["approved", "rejected", "expired", "under_review"]
    reviewer_notes: str = Field(default="", max_length=2000)


def _ev_task_row(t: EvidenceTask, sup_map: dict[int, str], app_map: dict[int, str]) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "category": t.category,
        "supplier_id": t.supplier_id,
        "supplier_name": sup_map.get(t.supplier_id or -1, ""),
        "application_entity_id": t.application_entity_id,
        "application_name": app_map.get(t.application_entity_id or -1, ""),
        "related_risk": t.related_risk,
        "required": t.required,
        "assigned_owner": t.assigned_owner,
        "due_date": iso(t.due_date),
        "status": t.status,
        "evidence_id": t.evidence_id,
        "document_analysis_id": t.document_analysis_id,
        "submitted_at": iso(t.submitted_at),
        "expires_at": iso(t.expires_at),
        "reviewer_notes": t.reviewer_notes,
        "version_history": t.version_history or [],
        "created_at": iso(t.created_at),
    }


@router.get("/evidence-tasks")
def list_evidence_tasks(status: str | None = None, category: str | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(EvidenceTask).where(EvidenceTask.organisation_id == principal.organisation_id)
    if status:
        q = q.where(EvidenceTask.status == status)
    if category:
        q = q.where(EvidenceTask.category == category)
    rows = list(db.scalars(q.order_by(desc(EvidenceTask.required), EvidenceTask.id)))
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return {
        "items": [_ev_task_row(t, sups, apps) for t in rows],
        "categories": list(EVIDENCE_CATEGORIES),
        "statuses": list(EVIDENCE_TASK_STATUSES),
        "suppliers": [{"id": sid, "name": sname} for sid, sname in sups.items()],
        "applications": [{"id": aid, "name": aname} for aid, aname in apps.items()],
    }


@router.post("/evidence-tasks/generate")
def generate_tasks(request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    created, all_tasks = generate_smart_evidence_checklist(db, principal.organisation_id)
    audit(db, principal, "evidence_task.generate", "evidence_task", "", {"created": created, "total": len(all_tasks)}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return {"created": created, "items": [_ev_task_row(t, sups, apps) for t in all_tasks]}


@router.post("/evidence-tasks", status_code=201)
def create_evidence_task(body: EvidenceTaskCreateIn, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    if body.category not in EVIDENCE_CATEGORIES:
        raise HTTPException(422, f"category must be one of {EVIDENCE_CATEGORIES}")
    if body.supplier_id is not None:
        get_supplier(db, principal, body.supplier_id)
    task = EvidenceTask(
        organisation_id=principal.organisation_id,
        title=sanitize_untrusted_text(body.title.strip(), 255),
        description=sanitize_untrusted_text(body.description.strip(), 2000),
        category=body.category,
        supplier_id=body.supplier_id,
        application_entity_id=body.application_entity_id,
        related_risk=sanitize_untrusted_text(body.related_risk.strip(), 200),
        required=body.required,
        assigned_owner=sanitize_untrusted_text(body.assigned_owner.strip(), 160),
        due_date=body.due_date,
        status="requested" if body.assigned_owner.strip() else "not_requested",
        version_history=[],
    )
    db.add(task)
    db.flush()
    audit(db, principal, "evidence_task.create", "evidence_task", task.id, {"title": task.title, "category": task.category}, request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return _ev_task_row(task, sups, apps)


@router.patch("/evidence-tasks/{task_id}")
def patch_evidence_task(task_id: int, body: EvidenceTaskPatchIn, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    task = db.get(EvidenceTask, task_id)
    if not task or task.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence task not found")
    if body.assigned_owner is not None:
        task.assigned_owner = sanitize_untrusted_text(body.assigned_owner.strip(), 160)
    if body.due_date is not None:
        task.due_date = body.due_date
    if body.required is not None:
        task.required = body.required
    if body.status is not None:
        task.status = body.status
    if body.related_risk is not None:
        task.related_risk = sanitize_untrusted_text(body.related_risk.strip(), 200)
    audit(db, principal, "evidence_task.update", "evidence_task", task.id, body.model_dump(exclude_none=True, mode="json"), request)
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return _ev_task_row(task, sups, apps)


@router.post("/evidence-tasks/{task_id}/submit")
async def submit_evidence_task(
    task_id: int,
    request: Request,
    expires_at: str | None = Form(None),
    notes: str = Form("", max_length=1000),
    file: UploadFile = File(...),
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    task = db.get(EvidenceTask, task_id)
    if not task or task.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence task not found")
    file_name, ext, data = await read_validated_upload(file)
    if PRIVATE_KEY_RE.search(data[:100000].decode("utf-8", errors="ignore")):
        raise HTTPException(422, "Security block: private key content cannot be uploaded as evidence.")

    parsed = analyze_document_bytes(principal.organisation_id, file_name, ext, data)
    doc = DocumentAnalysis(
        organisation_id=principal.organisation_id,
        supplier_id=task.supplier_id,
        uploaded_by=principal.user.id,
        file_name=file_name[:255],
        file_ext=ext[:20],
        file_size_bytes=len(data),
        file_sha256=parsed["sha256"],
        storage_ref=parsed["storage_ref"],
        status=parsed["status"],
        error_message=parsed["error_message"],
        summary=parsed["summary"],
        extracted_metadata=parsed["extracted_metadata"],
        findings=parsed["findings"],
        missing_info=parsed["missing_info"],
        recommendations=parsed["recommendations"],
        confidence_level=parsed["confidence_level"],
    )
    db.add(doc)
    db.flush()

    now = datetime.now(timezone.utc)
    exp_dt = None
    if expires_at:
        try:
            exp_dt = datetime.fromisoformat(expires_at).replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(422, "expires_at must be ISO format YYYY-MM-DD") from exc

    if task.supplier_id:
        ev = Evidence(
            organisation_id=principal.organisation_id,
            supplier_id=task.supplier_id,
            evidence_type="cryptographic_inventory" if task.category in {"cryptographic_inventory", "certificate_inventory"} else "independent_audit",
            title=task.title,
            source="platform",
            file_reference=parsed["storage_ref"],
            file_name=file_name[:255],
            file_sha256=parsed["sha256"],
            verification_status="pending",
            issued_at=now,
            expires_at=exp_dt,
            scope=["inventory", "technical"],
            claims_pqc_ready=False,
            notes=sanitize_untrusted_text(notes, 1000),
            uploaded_by=principal.user.id,
        )
        db.add(ev)
        db.flush()
        task.evidence_id = ev.id

    hist = list(task.version_history or [])
    hist.append(
        {
            "version": len(hist) + 1,
            "file_name": file_name,
            "sha256": parsed["sha256"],
            "uploaded_by": principal.user.email,
            "uploaded_at": now.isoformat(),
            "analysis_summary": parsed["summary"],
            "findings_count": len(parsed["findings"]),
        }
    )
    task.document_analysis_id = doc.id
    task.submitted_at = now
    task.expires_at = exp_dt
    # AI assists analysis only — never auto-approves; moves cleanly to human review!
    task.status = "under_review"
    task.version_history = hist

    audit(
        db,
        principal,
        "evidence_task.submit",
        "evidence_task",
        task.id,
        {"file": file_name, "version": len(hist), "status": "under_review"},
        request,
    )
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return {"task": _ev_task_row(task, sups, apps), "analysis": parsed}


@router.post("/evidence-tasks/{task_id}/review")
def review_evidence_task(
    task_id: int,
    body: EvidenceTaskReviewIn,
    request: Request,
    principal: Principal = Depends(require("evidence.verify")),
    db: Session = Depends(get_db),
):
    task = db.get(EvidenceTask, task_id)
    if not task or task.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Evidence task not found")
    task.status = body.decision
    task.reviewed_by = principal.user.id
    if body.reviewer_notes:
        task.reviewer_notes = sanitize_untrusted_text(body.reviewer_notes, 2000)

    if task.evidence_id:
        ev = db.get(Evidence, task.evidence_id)
        if ev and ev.organisation_id == principal.organisation_id:
            if body.decision == "approved" and ev.evidence_type != "self_declaration":
                ev.verification_status = "verified"
            elif body.decision == "rejected":
                ev.verification_status = "rejected"
            db.flush()
            changed(db, principal.organisation_id)

    audit(
        db,
        principal,
        f"evidence_task.{body.decision}",
        "evidence_task",
        task.id,
        {"reviewer_notes": task.reviewer_notes},
        request,
    )
    db.commit()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    apps = {e.id: e.name for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.entity_type == "application"))}
    return _ev_task_row(task, sups, apps)
