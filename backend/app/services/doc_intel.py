"""AI Document Intelligence: safe parsing and cryptographic analysis of PDF, DOCX, CSV, XLSX, CBOM, and X.509 files."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed448, ed25519, rsa
from docx import Document as DocxDocument
from fastapi import HTTPException, UploadFile
from openpyxl import load_workbook
from pypdf import PdfReader

from ..config import get_settings
from ..engines.crypto import is_quantum_vulnerable
from ..engines.discovery import parse_cbom, scan_text
from ..engines.rag import sanitize_untrusted_text

ALLOWED_DOC_EXT = {
    ".pdf", ".docx", ".csv", ".xlsx", ".json", ".pem", ".crt", ".cer", ".der", ".txt", ".conf", ".yaml", ".yml", ".log", ".md",
}

EXPIRY_RE = re.compile(r"\b(20\d{2}[-/](?:0[1-9]|1[0-2])[-/](?:0[1-9]|[12]\d|3[01]))\b")
VENDOR_RE = re.compile(r"(?:supplier|vendor|provider|partner)\s*[:\-]\s*([A-Za-z0-9][A-Za-z0-9 &.,'-]{2,60})", re.I)


def _store_doc_bytes(org_id: int, filename: str, data: bytes) -> tuple[str, str]:
    s = get_settings()
    base = Path(s.storage_dir).resolve()
    target_dir = base / "documents" / str(org_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    safe = Path(filename or "upload.bin").name
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in safe)
    dest = target_dir / f"{uuid.uuid4().hex[:12]}-{safe}"
    dest.write_bytes(data)
    rel = dest.relative_to(base).as_posix()
    digest = hashlib.sha256(data).hexdigest()
    return rel, digest


async def read_validated_upload(file: UploadFile) -> tuple[str, str, bytes]:
    raw_name = Path(file.filename or "upload.txt").name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_DOC_EXT:
        raise HTTPException(
            422,
            f"Unsupported file type '{ext or 'none'}'. Supported: {', '.join(sorted(ALLOWED_DOC_EXT))}.",
        )
    data = await file.read()
    if not data:
        raise HTTPException(422, "Uploaded file is empty.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit.")
    return raw_name, ext, data


def _infer_usage(alg: str) -> str:
    a = (alg or "").lower()
    if any(k in a for k in ("kem", "kyber", "ecdh", "dh", "diffie", "tls")):
        return "key_exchange"
    if any(k in a for k in ("dsa", "dilithium", "sphincs", "slh", "ecdsa", "ed25519", "ed448")):
        return "signature"
    if "aes" in a or "chacha" in a:
        return "encryption"
    return "authentication"


def _parse_x509_detailed(data: bytes, filename: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    certs = []
    if b"-----BEGIN CERTIFICATE-----" in data:
        blocks = re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", data, re.S)
        if not blocks:
            raise ValueError("PEM certificate markers found but block could not be decoded.")
        for block in blocks:
            certs.append(x509.load_pem_x509_certificate(block))
    else:
        certs.append(x509.load_der_x509_certificate(data))

    now = datetime.now(timezone.utc)
    findings: list[dict[str, Any]] = []
    cert_meta: list[dict[str, Any]] = []
    for idx, c in enumerate(certs):
        pk = c.public_key()
        if isinstance(pk, rsa.RSAPublicKey):
            alg, size = "RSA", pk.key_size
        elif isinstance(pk, ec.EllipticCurvePublicKey):
            alg, size = "ECDSA", pk.curve.key_size
        elif isinstance(pk, ed25519.Ed25519PublicKey):
            alg, size = "Ed25519", 256
        elif isinstance(pk, ed448.Ed448PublicKey):
            alg, size = "Ed448", 448
        elif isinstance(pk, dsa.DSAPublicKey):
            alg, size = "DSA", pk.key_size
        else:
            alg, size = type(pk).__name__, None
        try:
            cn = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
        except IndexError:
            cn = filename
        not_before = c.not_valid_before_utc.astimezone(timezone.utc)
        not_after = c.not_valid_after_utc.astimezone(timezone.utc)
        expired = not_after < now
        vuln = is_quantum_vulnerable(alg)
        sig_alg = getattr(c.signature_algorithm_oid, "_name", str(c.signature_algorithm_oid))
        cert_info = {
            "subject": sanitize_untrusted_text(c.subject.rfc4514_string(), 300),
            "issuer": sanitize_untrusted_text(c.issuer.rfc4514_string(), 300),
            "common_name": sanitize_untrusted_text(str(cn), 150),
            "serial_number": format(c.serial_number, "x"),
            "not_valid_before": not_before.isoformat(),
            "not_valid_after": not_after.isoformat(),
            "expired": expired,
            "public_key_algorithm": alg,
            "key_size": size,
            "signature_algorithm": sig_alg,
            "quantum_vulnerable": vuln,
        }
        cert_meta.append(cert_info)
        findings.append(
            {
                "id": idx,
                "asset_name": f"Certificate {cert_info['common_name']}",
                "asset_type": "certificate",
                "algorithm": f"{alg}-{size}" if size else alg,
                "key_size": size,
                "usage": "authentication",
                "location": filename,
                "quantum_vulnerable": vuln,
                "certainty": "confirmed",
                "expired": expired,
                "cert_expires_at": not_after.isoformat(),
                "evidence": f"X.509 parsed: sig={sig_alg}, valid until {not_after.date().isoformat()}",
            }
        )
    return findings, {"certificates": cert_meta}


def _scan_structured_rows(rows: list[dict[str, Any]], source_label: str) -> tuple[list[dict[str, Any]], list[str], list[str], list[str]]:
    findings: list[dict[str, Any]] = []
    missing: list[str] = []
    suppliers_mentioned: list[str] = []
    expiry_dates: list[str] = []

    for ridx, row in enumerate(rows[:500]):
        norm = {str(k).strip().lower().replace(" ", "_"): str(v).strip() for k, v in row.items() if k is not None and v is not None}
        sup = norm.get("supplier") or norm.get("supplier_name") or norm.get("vendor") or ""
        if sup and sup not in suppliers_mentioned:
            suppliers_mentioned.append(sanitize_untrusted_text(sup, 120))
        alg = norm.get("algorithm") or norm.get("cipher") or norm.get("crypto_algorithm") or norm.get("key_algorithm") or ""
        asset_name = norm.get("asset_name") or norm.get("asset") or norm.get("component") or norm.get("service") or ""
        exp = norm.get("expires_at") or norm.get("expiry") or norm.get("expiration") or norm.get("cert_expires_at") or ""
        if exp:
            expiry_dates.append(exp[:32])
        if alg:
            size_raw = norm.get("key_size") or ""
            size_m = re.search(r"(\d{3,4})", size_raw or alg)
            key_size = int(size_m.group(1)) if size_m else None
            usage = (norm.get("usage") or _infer_usage(alg)).lower()
            if usage not in {"key_exchange", "signature", "encryption", "authentication"}:
                usage = _infer_usage(alg)
            findings.append(
                {
                    "id": len(findings),
                    "asset_name": sanitize_untrusted_text(asset_name or f"{alg} dependency", 180),
                    "asset_type": sanitize_untrusted_text(norm.get("asset_type") or "protocol", 40),
                    "algorithm": sanitize_untrusted_text(alg, 60),
                    "key_size": key_size,
                    "usage": usage,
                    "location": f"{source_label}:row {ridx + 1}",
                    "quantum_vulnerable": is_quantum_vulnerable(alg),
                    "certainty": "confirmed",
                    "expired": False,
                    "cert_expires_at": None,
                    "evidence": sanitize_untrusted_text(f"Structured record row {ridx + 1}" + (f" (supplier: {sup})" if sup else ""), 220),
                }
            )
        else:
            joined = " | ".join(f"{k}: {v}" for k, v in norm.items() if v)
            for hit in scan_text(f"{source_label}:row_{ridx + 1}", joined):
                findings.append(
                    {
                        "id": len(findings),
                        "asset_name": sanitize_untrusted_text(asset_name or hit["asset_name"], 180),
                        "asset_type": hit["asset_type"],
                        "algorithm": hit["algorithm"],
                        "key_size": hit["key_size"],
                        "usage": hit["usage"],
                        "location": hit["location"],
                        "quantum_vulnerable": hit["quantum_vulnerable"],
                        "certainty": "possible",
                        "expired": False,
                        "cert_expires_at": None,
                        "evidence": sanitize_untrusted_text(hit["snippet"], 220),
                    }
                )
    if not findings:
        missing.append("No explicit cryptographic algorithm columns or recognised algorithm tokens found in structured rows.")
    if not expiry_dates:
        missing.append("Certificate or key expiration dates were not specified in tabular records.")
    return findings, missing, suppliers_mentioned[:20], expiry_dates[:20]


def _scan_unstructured_text(text: str, filename: str) -> tuple[list[dict[str, Any]], list[str], list[str], list[str]]:
    clean = sanitize_untrusted_text(text, max_len=200000)
    raw_hits = scan_text(filename, clean)
    findings: list[dict[str, Any]] = []
    for idx, hit in enumerate(raw_hits):
        exact_param = hit.get("key_size") is not None or any(tok in (hit.get("snippet") or "").lower() for tok in ("ml-kem", "ml-dsa", "slh-dsa", "tlsv1", "rsa-", "ecdsa"))
        findings.append(
            {
                "id": idx,
                "asset_name": sanitize_untrusted_text(hit["asset_name"], 180),
                "asset_type": hit["asset_type"],
                "algorithm": hit["algorithm"],
                "key_size": hit["key_size"],
                "usage": hit["usage"],
                "location": hit["location"],
                "quantum_vulnerable": hit["quantum_vulnerable"],
                "certainty": "confirmed" if exact_param else "possible",
                "expired": False,
                "cert_expires_at": None,
                "evidence": sanitize_untrusted_text(hit["snippet"], 220),
            }
        )
    vendors = list(dict.fromkeys(sanitize_untrusted_text(m.strip(), 100) for m in VENDOR_RE.findall(clean)))[:15]
    expiries = list(dict.fromkeys(EXPIRY_RE.findall(clean)))[:15]
    missing: list[str] = []
    if not findings:
        missing.append("No cryptographic algorithms or TLS/cipher identifiers detected in extracted document text.")
    elif all(f["key_size"] is None for f in findings):
        missing.append("Key sizes (e.g. RSA-2048 vs RSA-3072 or ECC curve sizes) are missing from the text.")
    if not expiries:
        missing.append("No certificate or key expiration dates identified in the document.")
    return findings, missing, vendors, expiries


def analyze_document_bytes(org_id: int, filename: str, ext: str, data: bytes) -> dict[str, Any]:
    storage_ref, sha256 = _store_doc_bytes(org_id, filename, data)
    findings: list[dict[str, Any]] = []
    missing_info: list[str] = []
    metadata: dict[str, Any] = {"file_name": filename, "ext": ext, "size_bytes": len(data)}
    confidence = "medium"

    try:
        if ext in {".pem", ".crt", ".cer", ".der"}:
            findings, cert_meta = _parse_x509_detailed(data, filename)
            metadata.update(cert_meta)
            confidence = "high" if findings else "low"
            if any(f.get("expired") for f in findings):
                missing_info.append("One or more X.509 certificates in this file are already expired.")

        elif ext == ".json":
            parsed_cbom = parse_cbom(data)
            if parsed_cbom:
                for idx, item in enumerate(parsed_cbom):
                    findings.append(
                        {
                            "id": idx,
                            "asset_name": sanitize_untrusted_text(item["asset_name"], 180),
                            "asset_type": item["asset_type"],
                            "algorithm": sanitize_untrusted_text(item["algorithm"], 60),
                            "key_size": item["key_size"],
                            "usage": item["usage"],
                            "location": sanitize_untrusted_text(item.get("location") or filename, 220),
                            "quantum_vulnerable": item["quantum_vulnerable"],
                            "certainty": "confirmed",
                            "expired": False,
                            "cert_expires_at": None,
                            "evidence": "Parsed from CycloneDX CBOM cryptographic-asset component.",
                        }
                    )
                metadata["format"] = "CycloneDX CBOM"
                confidence = "high"
            else:
                obj = json.loads(data.decode("utf-8"))
                rows = obj if isinstance(obj, list) else (obj.get("assets") or obj.get("suppliers") or obj.get("items") or [])
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    findings, missing_info, vends, exps = _scan_structured_rows(rows, filename)
                    metadata.update({"format": "Structured JSON", "suppliers_mentioned": vends, "expiration_dates": exps})
                    confidence = "medium" if findings else "low"
                else:
                    findings, missing_info, vends, exps = _scan_unstructured_text(json.dumps(obj, indent=2), filename)
                    metadata.update({"format": "JSON", "suppliers_mentioned": vends, "expiration_dates": exps})
                    confidence = "low"

        elif ext == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            pages = [(p.extract_text() or "") for p in reader.pages[:60]]
            text = "\n\n".join(pages)
            findings, missing_info, vends, exps = _scan_unstructured_text(text, filename)
            metadata.update({
                "format": "PDF",
                "page_count": len(reader.pages),
                "suppliers_mentioned": vends,
                "expiration_dates": exps,
                "text_chars": len(text),
            })
            if len(text.strip()) < 20:
                missing_info.append("PDF appears scanned/image-only or contains minimal selectable text.")
                confidence = "low"
            else:
                confidence = "medium" if findings else "low"

        elif ext == ".docx":
            doc = DocxDocument(io.BytesIO(data))
            blocks = [p.text for p in doc.paragraphs if p.text.strip()]
            table_rows: list[dict[str, Any]] = []
            for tbl in doc.tables:
                if not tbl.rows:
                    continue
                headers = [c.text.strip() for c in tbl.rows[0].cells]
                for row in tbl.rows[1:]:
                    vals = [c.text.strip() for c in row.cells]
                    blocks.append(" | ".join(vals))
                    if headers and any(vals):
                        table_rows.append(dict(zip(headers, vals)))
            text = "\n".join(blocks)
            t_findings, t_miss, t_vend, t_exp = _scan_structured_rows(table_rows, filename) if table_rows else ([], [], [], [])
            u_findings, u_miss, u_vend, u_exp = _scan_unstructured_text(text, filename)
            # Deduplicate by (algorithm, location) keeping confirmed structured rows first
            seen_keys: set[tuple[str, str]] = set()
            for item in t_findings + u_findings:
                k = (item["algorithm"].lower(), item["asset_name"].lower())
                if k not in seen_keys:
                    seen_keys.add(k)
                    item["id"] = len(findings)
                    findings.append(item)
            missing_info = list(dict.fromkeys([m for m in (u_miss if not findings else t_miss) if m]))
            metadata.update({
                "format": "DOCX",
                "paragraphs": len(doc.paragraphs),
                "tables": len(doc.tables),
                "suppliers_mentioned": list(dict.fromkeys(t_vend + u_vend))[:15],
                "expiration_dates": list(dict.fromkeys(t_exp + u_exp))[:15],
            })
            confidence = "medium" if findings else "low"

        elif ext == ".csv":
            decoded = data.decode("utf-8", errors="replace")
            reader = csv.DictReader(io.StringIO(decoded))
            rows = list(reader)
            headers = list(reader.fieldnames or [])
            findings, missing_info, vends, exps = _scan_structured_rows(rows, filename)
            metadata.update({
                "format": "CSV",
                "headers": [sanitize_untrusted_text(str(h), 80) for h in headers[:30]],
                "row_count": len(rows),
                "suppliers_mentioned": vends,
                "expiration_dates": exps,
            })
            confidence = "medium" if findings else "low"

        elif ext == ".xlsx":
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                all_rows: list[dict[str, Any]] = []
                sheet_names = list(wb.sheetnames)
                headers_out: list[str] = []
                for sname in sheet_names[:8]:
                    ws = wb[sname]
                    it = ws.iter_rows(values_only=True)
                    hdr = next(it, None)
                    if not hdr:
                        continue
                    cols = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(hdr)]
                    headers_out.extend(cols)
                    for row in it:
                        if any(v is not None for v in row):
                            all_rows.append(dict(zip(cols, row)))
                findings, missing_info, vends, exps = _scan_structured_rows(all_rows, filename)
                metadata.update({
                    "format": "XLSX",
                    "sheets": sheet_names,
                    "headers": list(dict.fromkeys(sanitize_untrusted_text(h, 80) for h in headers_out))[:30],
                    "row_count": len(all_rows),
                    "suppliers_mentioned": vends,
                    "expiration_dates": exps,
                })
                confidence = "medium" if findings else "low"
            finally:
                wb.close()

        else:  # .txt, .conf, .yaml, .yml, .log, .md
            text = data.decode("utf-8", errors="replace")
            findings, missing_info, vends, exps = _scan_unstructured_text(text, filename)
            metadata.update({
                "format": ext.lstrip(".").upper(),
                "suppliers_mentioned": vends,
                "expiration_dates": exps,
                "text_chars": len(text),
            })
            confidence = "medium" if findings else "low"

        vuln_count = sum(1 for f in findings if f.get("quantum_vulnerable"))
        confirmed_count = sum(1 for f in findings if f.get("certainty") == "confirmed")
        possible_count = len(findings) - confirmed_count
        recommendations: list[str] = []
        if vuln_count:
            recommendations.append(
                f"Review {vuln_count} quantum-vulnerable finding(s) and schedule NIST FIPS 203/204 hybrid replacements where long-term confidentiality or trust anchors apply."
            )
        if any(f.get("expired") for f in findings):
            recommendations.append("Renew expired certificates immediately and prefer ML-DSA/hybrid transition plans.")
        if possible_count:
            recommendations.append(f"Confirm {possible_count} text-inferred ('possible') finding(s) using authoritative CBOM or certificate inspection before changing supplier scores.")
        if missing_info:
            recommendations.append("Request complete CBOM or certificate metadata from the supplier to close identified evidence gaps.")
        if not recommendations:
            recommendations.append("No classical PQC vulnerabilities flagged in this file; archive alongside supplier evidence if independent verification is attached.")

        summary = (
            f"Extracted {len(findings)} cryptographic finding(s) ({confirmed_count} confirmed, {possible_count} possible; {vuln_count} quantum-vulnerable) from {filename}."
            if findings
            else f"Processed {filename} ({metadata.get('format', ext)}); no cryptographic algorithms matched automatically."
        )
        return {
            "status": "completed",
            "error_message": "",
            "storage_ref": storage_ref,
            "sha256": sha256,
            "summary": summary,
            "extracted_metadata": metadata,
            "findings": findings,
            "missing_info": missing_info,
            "recommendations": recommendations,
            "confidence_level": confidence,
        }
    except Exception as exc:
        err = sanitize_untrusted_text(f"{type(exc).__name__}: {str(exc)}", max_len=400)
        return {
            "status": "failed",
            "error_message": err,
            "storage_ref": storage_ref,
            "sha256": sha256,
            "summary": f"Could not parse {filename}: malformed or corrupt {ext} structure.",
            "extracted_metadata": metadata,
            "findings": [],
            "missing_info": ["Document parsing failed before cryptographic metadata could be extracted."],
            "recommendations": ["Verify the file is not encrypted/corrupt and re-upload in a supported standard encoding."],
            "confidence_level": "low",
        }
