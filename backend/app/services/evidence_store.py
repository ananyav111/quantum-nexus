"""Secure evidence file storage and discovery-on-upload."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..engines import discovery
from ..engines.crypto import recommended_target
from ..models import CryptographicAsset, Supplier

ALLOWED_EXT = {".pdf", ".json", ".csv", ".txt", ".xml", ".pem", ".crt", ".cer", ".der", ".md", ".yaml", ".yml", ".py", ".js", ".ts", ".java",
               ".go", ".c", ".h", ".cs", ".conf", ".cfg", ".ini", ".toml", ".properties", ".tf"}
PRIVATE_KEY_RE = re.compile(rb"-----BEGIN[A-Z0-9 ]*PRIVATE KEY-----", re.I)


async def store_upload(file: UploadFile, org_id: int, supplier_id: int) -> tuple[str, str, bytes, str]:
    s = get_settings()
    name = Path(file.filename or "upload.bin").name[:200]
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(415, f"File type '{ext}' not allowed. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {s.max_upload_mb} MB limit")
    if not data:
        raise HTTPException(422, "Empty file")
    if PRIVATE_KEY_RE.search(data):
        raise HTTPException(422, "Security block: uploaded file appears to contain private key material, which must never be uploaded.")
    digest = hashlib.sha256(data).hexdigest()
    rel = Path("evidence") / str(org_id) / str(supplier_id) / f"{uuid.uuid4().hex}{ext}"
    full = Path(s.storage_dir) / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(data)
    return str(rel), name, data, digest


def resolve_path(rel: str) -> Path:
    base = Path(get_settings().storage_dir).resolve()
    p = (base / rel).resolve()
    if base not in p.parents:
        raise HTTPException(400, "Invalid file reference")
    return p


def discover_from_upload(db: Session, supplier: Supplier, filename: str, data: bytes, evidence_type: str) -> dict:
    """Run real discovery on the uploaded artefact where its format supports it."""
    ext = Path(filename).suffix.lower()
    findings: list[dict] = []
    method = None
    try:
        if ext in (".pem", ".crt", ".cer", ".der"):
            findings, method = discovery.parse_certificate(data, filename), "certificate_upload"
        elif ext == ".json" and evidence_type in ("cryptographic_inventory", "technical_scan"):
            try:
                doc = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                doc = None
            if isinstance(doc, dict) and (doc.get("bomFormat") == "CycloneDX" or "components" in doc):
                findings, method = discovery.parse_cbom(data), "cbom_upload"
        if method is None and ext in discovery.ALLOWED_TEXT_EXT and evidence_type in ("technical_scan", "cryptographic_inventory"):
            findings, method = discovery.scan_text(filename, data.decode("utf-8", errors="ignore")), "code_scan"
    except Exception as exc:  # noqa: BLE001 - parsing errors are reported to the user
        return {"method": method, "error": f"Could not parse file for discovery: {type(exc).__name__}", "assets_created": 0, "findings": []}
    created = 0
    for f in findings[:500]:
        db.add(
            CryptographicAsset(
                organisation_id=supplier.organisation_id, supplier_id=supplier.id, asset_name=f["asset_name"][:255], asset_type=f["asset_type"][:40],
                algorithm=f["algorithm"][:60], key_size=f.get("key_size"), usage=f.get("usage", "authentication"), location=(f.get("location") or "")[:255],
                exposure="internal", data_lifetime_years=supplier.data_lifetime_years, quantum_vulnerable=f["quantum_vulnerable"], discovery_source=method,
                verification_status="unverified" if method == "code_scan" else "verified", cert_expires_at=f.get("cert_expires_at"),
                migration_status="not_started" if f["quantum_vulnerable"] else "not_applicable", target_algorithm=recommended_target(f["algorithm"], f.get("usage", "")),
            )
        )
        created += 1
    if created:
        supplier.assessed = True
    return {
        "method": method,
        "assets_created": created,
        "vulnerable_found": sum(1 for f in findings if f["quantum_vulnerable"]),
        "findings": [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in f.items()} for f in findings[:50]],
        "note": "Pattern-based code scanning is heuristic (possible false positives/negatives)." if method == "code_scan" else "",
    }
