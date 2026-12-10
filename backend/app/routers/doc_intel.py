"""AI Document Intelligence API (/api/documents/*)."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import CryptographicAsset, DocumentAnalysis, Supplier
from ..security import Principal, audit, require
from ..serializers import iso
from ..services.doc_intel import ALLOWED_DOC_EXT, analyze_document_bytes, read_validated_upload
from .common import changed, get_supplier

router = APIRouter(prefix="/api/documents", tags=["documents"])


class ImportFindingsIn(BaseModel):
    supplier_id: int
    finding_indices: list[int] | None = None


def _doc_row(d: DocumentAnalysis, supplier_name: str = "") -> dict:
    return {
        "id": d.id,
        "supplier_id": d.supplier_id,
        "supplier_name": supplier_name,
        "file_name": d.file_name,
        "file_ext": d.file_ext,
        "file_size_bytes": d.file_size_bytes,
        "file_sha256": d.file_sha256,
        "status": d.status,
        "error_message": d.error_message,
        "summary": d.summary,
        "extracted_metadata": d.extracted_metadata,
        "findings": d.findings,
        "missing_info": d.missing_info,
        "recommendations": d.recommendations,
        "confidence_level": d.confidence_level,
        "imported_count": d.imported_count,
        "created_at": iso(d.created_at),
    }


@router.get("/formats")
def supported_formats(principal: Principal = Depends(require("read"))):
    return {
        "extensions": sorted(ALLOWED_DOC_EXT),
        "categories": ["PDF", "DOCX", "CSV", "XLSX", "CycloneDX CBOM (JSON)", "X.509 Certificates (PEM/CRT/CER/DER)", "Config / Text"],
    }


@router.get("")
def list_documents(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.organisation_id == principal.organisation_id)
        .order_by(desc(DocumentAnalysis.created_at), desc(DocumentAnalysis.id))
        .limit(60)
    ).all()
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    return [_doc_row(r, sups.get(r.supplier_id or -1, "")) for r in rows]


@router.post("/analyze")
async def analyze_document(
    request: Request,
    file: UploadFile = File(...),
    supplier_id: int | None = Form(None),
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    sup_name = ""
    if supplier_id is not None:
        sup = get_supplier(db, principal, supplier_id)
        sup_name = sup.name

    file_name, ext, data = await read_validated_upload(file)
    parsed = analyze_document_bytes(principal.organisation_id, file_name, ext, data)

    rec = DocumentAnalysis(
        organisation_id=principal.organisation_id,
        supplier_id=supplier_id,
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
        imported_count=0,
    )
    db.add(rec)
    db.flush()
    audit(
        db,
        principal,
        "document.analyze",
        "document_analysis",
        rec.id,
        {"file_name": file_name, "ext": ext, "status": rec.status, "findings": len(parsed["findings"])},
        request,
    )
    db.commit()
    return _doc_row(rec, sup_name)


@router.get("/{doc_id}")
def get_document(doc_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rec = db.get(DocumentAnalysis, doc_id)
    if not rec or rec.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Document analysis not found in active workspace.")
    sup = db.get(Supplier, rec.supplier_id) if rec.supplier_id else None
    return _doc_row(rec, sup.name if sup else "")


@router.post("/{doc_id}/import")
def import_findings(
    doc_id: int,
    body: ImportFindingsIn,
    request: Request,
    principal: Principal = Depends(require("evidence.write")),
    db: Session = Depends(get_db),
):
    rec = db.get(DocumentAnalysis, doc_id)
    if not rec or rec.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Document analysis not found in active workspace.")
    if rec.status == "failed" or not rec.findings:
        raise HTTPException(422, "No valid extracted findings are available to import from this document.")

    sup = get_supplier(db, principal, body.supplier_id)
    selected_idx = set(body.finding_indices) if body.finding_indices is not None else {f.get("id", i) for i, f in enumerate(rec.findings)}

    existing_assets = list(
        db.scalars(
            select(CryptographicAsset).where(
                CryptographicAsset.organisation_id == principal.organisation_id,
                CryptographicAsset.supplier_id == sup.id,
            )
        )
    )
    existing_map = {(a.asset_name.strip().lower(), a.algorithm.strip().lower()): a for a in existing_assets}

    imported = 0
    skipped_verified = 0
    skipped_duplicate = 0

    for i, f in enumerate(rec.findings):
        fid = f.get("id", i)
        if fid not in selected_idx:
            continue
        aname = str(f.get("asset_name") or f"Asset {i + 1}")[:255]
        alg = str(f.get("algorithm") or "Unknown")[:60]
        key = (aname.strip().lower(), alg.strip().lower())
        existing = existing_map.get(key)
        if existing:
            if existing.verification_status == "verified":
                skipped_verified += 1
            else:
                skipped_duplicate += 1
            continue

        cert_exp = None
        if f.get("cert_expires_at"):
            try:
                cert_exp = datetime.fromisoformat(str(f["cert_expires_at"]).replace("Z", "+00:00"))
            except ValueError:
                cert_exp = None

        asset = CryptographicAsset(
            organisation_id=principal.organisation_id,
            supplier_id=sup.id,
            asset_name=aname,
            asset_type=str(f.get("asset_type") or "protocol")[:40],
            algorithm=alg,
            key_size=f.get("key_size"),
            usage=str(f.get("usage") or "key_exchange")[:30],
            location=str(f.get("location") or rec.file_name)[:255],
            exposure="external" if sup.internet_exposed else "internal",
            data_lifetime_years=float(sup.data_lifetime_years or 5),
            quantum_vulnerable=bool(f.get("quantum_vulnerable", True)),
            discovery_source=f"doc_intel:{rec.file_ext.lstrip('.') or 'file'}",
            verification_status="unverified" if f.get("certainty") == "possible" else "self_reported",
            cert_expires_at=cert_exp,
            migration_status="not_started" if f.get("quantum_vulnerable", True) else "completed",
            target_algorithm="ML-KEM-768 / ML-DSA-65" if f.get("quantum_vulnerable", True) else "",
        )
        db.add(asset)
        existing_map[key] = asset
        imported += 1

    rec.supplier_id = sup.id
    rec.imported_count += imported
    if imported > 0:
        rec.status = "imported"
    audit(
        db,
        principal,
        "document.import",
        "document_analysis",
        rec.id,
        {"supplier_id": sup.id, "imported": imported, "skipped_verified": skipped_verified, "skipped_duplicate": skipped_duplicate},
        request,
    )
    db.commit()
    if imported > 0:
        changed(db, principal.organisation_id)
    return {
        "document_id": rec.id,
        "supplier_id": sup.id,
        "supplier_name": sup.name,
        "imported": imported,
        "skipped_verified": skipped_verified,
        "skipped_duplicate": skipped_duplicate,
        "status": rec.status,
    }
