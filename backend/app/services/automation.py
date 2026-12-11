"""Phase 5 Smart Automation services: 7-step onboarding, supplier & crypto discovery, and evidence collection."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..engines import crypto as crypto_engine
from ..engines.industries import STARTER_BLUEPRINTS, get_industry_template, resolve_industry_key
from ..engines.rag import sanitize_untrusted_text
from ..models import (
    CryptographicAsset,
    CryptoDiscovery,
    Dependency,
    DiscoveredSupplier,
    DocumentAnalysis,
    Entity,
    Evidence,
    EvidenceTask,
    OnboardingState,
    Organisation,
    Supplier,
)
from ..security import Principal
from ..serializers import iso
from ..services.doc_intel import analyze_document_bytes

PRIVATE_KEY_RE = re.compile(r"-----BEGIN[A-Z0-9 ]*PRIVATE KEY-----", re.I)

EVIDENCE_CATEGORIES = (
    "cryptographic_inventory",
    "application_inventory",
    "supplier_inventory",
    "certificate_inventory",
    "security_policy",
    "key_management",
    "encryption_config",
    "risk_assessment",
    "migration_plan",
    "compliance_doc",
)

EVIDENCE_TASK_STATUSES = (
    "not_requested",
    "requested",
    "submitted",
    "under_review",
    "approved",
    "rejected",
    "expired",
)

INTEGRATION_STATUS = [
    {"key": "csv_import", "label": "CSV Supplier & Inventory Import", "configured": True, "type": "built_in", "status": "Active"},
    {"key": "doc_intel", "label": "Document Intelligence Extraction (PDF/DOCX/XLSX/CBOM/X.509)", "configured": True, "type": "built_in", "status": "Active"},
    {"key": "servicenow_tprm", "label": "ServiceNow TPRM / Procurement Sync", "configured": False, "type": "external_connector", "status": "Requires external API credentials (not active)"},
    {"key": "coupa_suppliers", "label": "Coupa Vendor Discovery Feed", "configured": False, "type": "external_connector", "status": "Requires external API credentials (not active)"},
]

CRYPTO_TOOLTIPS = {
    "RSA": "Widely used for encryption and signatures; vulnerable to Shor's algorithm on future quantum computers.",
    "ECC": "Elliptic-curve cryptography (ECDSA, ECDH, X25519); compact keys today, also vulnerable to Shor's algorithm.",
    "ML-KEM": "NIST FIPS 203 post-quantum key encapsulation standard replacing classical RSA/ECDH key exchange.",
    "ML-DSA": "NIST FIPS 204 post-quantum digital signature standard for certificates and software signing.",
    "SLH-DSA": "NIST FIPS 205 hash-based post-quantum backup signature standard for long-lived anchors.",
    "AES": "Symmetric encryption; NOT broken by Shor's algorithm. AES-256 remains strong against Grover's search.",
    "TLS": "Transport Layer Security protecting web/API traffic; upgrade toward hybrid X25519MLKEM768.",
    "HNDL": "Harvest Now, Decrypt Later: encrypted data intercepted today could be decrypted once quantum computers mature.",
}


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def explain_algorithm(alg: str, key_size: int | None = None, usage: str = "key_exchange") -> tuple[str, bool, str]:
    cls = crypto_engine.classify(alg, key_size)
    if cls == "quantum_vulnerable":
        target = crypto_engine.recommended_target(alg, usage)
        return (
            "quantum_vulnerable",
            True,
            f"Public-key scheme vulnerable to Shor's algorithm on a future cryptographically relevant quantum computer. Recommended target: {target}.",
        )
    if cls == "hybrid":
        return (
            "hybrid",
            False,
            "Hybrid classical + NIST FIPS 203 (ML-KEM) key establishment; protects against Harvest-Now-Decrypt-Later confidentiality attacks.",
        )
    if cls == "pqc":
        return (
            "quantum_resistant",
            False,
            "Post-quantum algorithm aligned with NIST FIPS 203 / 204 / 205 standards.",
        )
    if cls == "symmetric_ok":
        return (
            "symmetric",
            False,
            "Symmetric/hash primitive (AES-256 / SHA-256+): NOT broken by Shor's algorithm (not equivalent to RSA/ECC risk); retains ~128-bit security margin against Grover's search.",
        )
    if cls == "symmetric_review":
        return (
            "symmetric",
            False,
            "Legacy or 128-bit symmetric algorithm (not equivalent to RSA/ECC Shor break, but Grover's algorithm halves effective strength). Schedule review/upgrade to AES-256.",
        )
    return (
        "unknown",
        True,
        "Unclassified algorithm string; treat as unverified until exact cipher specification and key size are reviewed.",
    )


# ---------------------------------------------------------------------------
# Feature 15: 7-Step AI-Powered Guided Onboarding
# ---------------------------------------------------------------------------
def build_onboarding_summary(db: Session, org_id: int, user_id: int | None) -> dict[str, Any]:
    org = db.get(Organisation, org_id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    st = db.scalar(select(OnboardingState).where(OnboardingState.organisation_id == org_id))
    if not st:
        st = OnboardingState(
            organisation_id=org_id,
            current_step=1,
            completed_steps=[],
            skipped_steps=[],
            step_data={},
            updated_by=user_id,
        )
        db.add(st)
        db.flush()

    ind = get_industry_template(org.industry_key, org.industry_config)
    blueprint = STARTER_BLUEPRINTS.get(ind["key"], STARTER_BLUEPRINTS["custom"])

    services = list(
        db.scalars(
            select(Entity).where(Entity.organisation_id == org_id, Entity.entity_type == "business_service").order_by(Entity.id)
        )
    )
    apps = list(
        db.scalars(
            select(Entity).where(Entity.organisation_id == org_id, Entity.entity_type == "application").order_by(Entity.id)
        )
    )
    deps = list(db.scalars(select(Dependency).where(Dependency.organisation_id == org_id)))
    suppliers = list(db.scalars(select(Supplier).where(Supplier.organisation_id == org_id).order_by(Supplier.id)))
    disc_suppliers = list(db.scalars(select(DiscoveredSupplier).where(DiscoveredSupplier.organisation_id == org_id)))
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)))
    crypto_disc = list(db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id)))
    ev_tasks = list(db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)))
    ev_count = db.scalar(select(func.count(Evidence.id)).where(Evidence.organisation_id == org_id)) or 0

    svc_ids = {s.id for s in services}
    app_service_links: dict[int, list[int]] = {}
    for d in deps:
        if d.target_entity_id in svc_ids:
            app_service_links.setdefault(d.source_entity_id, []).append(d.target_entity_id)

    profile_complete = bool(org.name and org.industry_key and org.region)
    assessed_sups = sum(1 for s in suppliers if s.assessed)
    vuln_assets = sum(1 for a in assets if a.quantum_vulnerable and a.migration_status != "completed")
    pending_disc_sup = sum(1 for d in disc_suppliers if d.status in {"discovered", "pending_review"})
    pending_crypto = sum(1 for c in crypto_disc if c.status == "pending_review")
    approved_tasks = sum(1 for t in ev_tasks if t.status == "approved")

    missing_info: list[str] = []
    recommended: list[str] = []
    if not services:
        missing_info.append("No business services registered yet (Step 2).")
        recommended.append("Add your core business services (e.g., customer portal, payment processing, or clinical systems).")
    if not apps:
        missing_info.append("No critical applications mapped to services yet (Step 3).")
        recommended.append("Register key applications along with their business owner and data sensitivity.")
    if not assets:
        missing_info.append("No cryptographic assets inventoried yet (Step 4).")
        recommended.append("Upload a CBOM, X.509 certificate, or CSV inventory in Smart Discovery to identify RSA/ECC usage.")
    if not suppliers:
        missing_info.append("No external suppliers registered yet (Step 5).")
        recommended.append("Register or import external technology, cloud, and identity suppliers.")
    if not ev_tasks:
        missing_info.append("No industry-tailored evidence checklist generated yet (Step 6).")
        recommended.append("Generate your evidence checklist and assign owners.")
    elif approved_tasks < len(ev_tasks):
        missing_info.append(f"{len(ev_tasks) - approved_tasks} of {len(ev_tasks)} evidence checklist item(s) still require collection or human approval.")
    if pending_disc_sup:
        recommended.append(f"Review {pending_disc_sup} pending supplier discovery candidate(s).")
    if pending_crypto:
        recommended.append(f"Review {pending_crypto} pending cryptographic discovery finding(s).")

    completed = sorted(set(st.completed_steps or []))
    skipped = sorted(set(st.skipped_steps or []))
    progress_pct = round((len(set(completed) | set(skipped)) / 7) * 100)

    return {
        "state": {
            "current_step": st.current_step,
            "completed_steps": completed,
            "skipped_steps": skipped,
            "progress_pct": min(100, progress_pct),
            "step_data": st.step_data or {},
            "completed_at": iso(st.completed_at),
            "onboarding_completed": org.onboarding_completed,
        },
        "profile": {
            "id": org.id,
            "name": org.name,
            "industry": org.industry,
            "industry_key": org.industry_key,
            "industry_label": ind["label"],
            "size_band": org.size_band,
            "region": org.region,
            "description": org.description,
        },
        "suggested_services": [{"name": n, "criticality": c} for n, c in blueprint.get("services", [])],
        "suggested_applications": [{"name": n, "criticality": c, "targets": t} for n, c, t in blueprint.get("apps", [])],
        "tooltips": CRYPTO_TOOLTIPS,
        "services": [
            {"id": s.id, "name": s.name, "criticality": s.criticality, "description": s.description, "metadata": s.metadata_json or {}}
            for s in services
        ],
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "criticality": a.criticality,
                "description": a.description,
                "service_ids": app_service_links.get(a.id, []),
                "metadata": a.metadata_json or {},
            }
            for a in apps
        ],
        "summary": {
            "profile_complete": profile_complete,
            "services_count": len(services),
            "applications_count": len(apps),
            "crypto_assets_count": len(assets),
            "quantum_vulnerable_assets_count": vuln_assets,
            "pending_crypto_discoveries": pending_crypto,
            "suppliers_count": len(suppliers),
            "assessed_suppliers_count": assessed_sups,
            "pending_supplier_discoveries": pending_disc_sup,
            "evidence_items_count": ev_count,
            "evidence_tasks_total": len(ev_tasks),
            "evidence_tasks_approved": approved_tasks,
            "readiness_assessed": assessed_sups > 0 and len(assets) > 0,
            "missing_info": missing_info,
            "recommended_actions": recommended or ["Continue verifying supplier evidence and scheduling priority migrations."],
            "honest_notice": (
                "Initial readiness reflects actual recorded entities, assets, and verified evidence only. Zero unverified assessments are fabricated."
            ),
        },
    }


def save_onboarding_step(
    db: Session,
    principal: Principal,
    *,
    current_step: int,
    mark_completed: int | None = None,
    mark_skipped: int | None = None,
    profile_patch: dict[str, Any] | None = None,
    step_data_patch: dict[str, Any] | None = None,
    finish: bool = False,
) -> OnboardingState:
    org = db.get(Organisation, principal.organisation_id)
    st = db.scalar(select(OnboardingState).where(OnboardingState.organisation_id == principal.organisation_id))
    if not st:
        st = OnboardingState(organisation_id=principal.organisation_id, current_step=1, completed_steps=[], skipped_steps=[], step_data={})
        db.add(st)
        db.flush()

    if profile_patch and org:
        if profile_patch.get("name"):
            org.name = profile_patch["name"].strip()[:200]
        if profile_patch.get("industry_key"):
            key = resolve_industry_key(profile_patch["industry_key"])
            ind = get_industry_template(key, org.industry_config)
            org.industry_key = key
            org.industry = ind["label"]
        if profile_patch.get("size_band") is not None:
            org.size_band = str(profile_patch["size_band"])[:40]
        if profile_patch.get("region") is not None:
            org.region = str(profile_patch["region"]).strip()[:100] or "Global"
        if profile_patch.get("description") is not None:
            org.description = str(profile_patch["description"]).strip()[:2000]

    completed = set(st.completed_steps or [])
    skipped = set(st.skipped_steps or [])
    if mark_completed and 1 <= mark_completed <= 7:
        completed.add(mark_completed)
        skipped.discard(mark_completed)
    if mark_skipped and 1 <= mark_skipped <= 7:
        skipped.add(mark_skipped)
        completed.discard(mark_skipped)
    if step_data_patch:
        merged = dict(st.step_data or {})
        merged.update(step_data_patch)
        st.step_data = merged

    st.current_step = max(1, min(7, current_step))
    st.completed_steps = sorted(completed)
    st.skipped_steps = sorted(skipped)
    st.updated_by = principal.user.id
    if finish:
        st.completed_at = datetime.now(timezone.utc)
        if org:
            org.onboarding_completed = True
    return st


# ---------------------------------------------------------------------------
# Feature 16: Automated Supplier & Dependency Discovery
# ---------------------------------------------------------------------------
def _check_duplicate_supplier(db: Session, org_id: int, name: str) -> tuple[int | None, str]:
    target = _norm_name(name)
    if not target:
        return None, ""
    for sup in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id)):
        if _norm_name(sup.name) == target:
            return sup.id, sup.name
    return None, ""


def stage_discovered_supplier(
    db: Session,
    org_id: int,
    *,
    name: str,
    industry: str = "Technology",
    category: str = "software_vendor",
    country: str = "",
    criticality: int = 3,
    services_provided: list[str] | None = None,
    applications_supported: list[str] | None = None,
    crypto_dependencies: list[str] | None = None,
    data_source: str = "manual",
    source_document_id: int | None = None,
    confidence_score: float = 55.0,
    confidence_level: str = "medium",
) -> DiscoveredSupplier:
    clean_name = sanitize_untrusted_text(name.strip(), 200)
    dup_id, _ = _check_duplicate_supplier(db, org_id, clean_name)

    existing_cand = db.scalar(
        select(DiscoveredSupplier).where(
            DiscoveredSupplier.organisation_id == org_id,
            func.lower(DiscoveredSupplier.name) == clean_name.lower(),
            DiscoveredSupplier.status.in_(["discovered", "pending_review"]),
        )
    )
    if existing_cand:
        existing_cand.duplicate_of_supplier_id = dup_id
        if services_provided:
            existing_cand.services_provided = list(dict.fromkeys((existing_cand.services_provided or []) + services_provided))
        if applications_supported:
            existing_cand.applications_supported = list(dict.fromkeys((existing_cand.applications_supported or []) + applications_supported))
        if crypto_dependencies:
            existing_cand.crypto_dependencies = list(dict.fromkeys((existing_cand.crypto_dependencies or []) + crypto_dependencies))
        return existing_cand

    row = DiscoveredSupplier(
        organisation_id=org_id,
        name=clean_name,
        industry=sanitize_untrusted_text(industry or "Technology", 100),
        category=re.sub(r"[^a-z0-9_]", "_", (category or "software_vendor").lower())[:50] or "software_vendor",
        country=sanitize_untrusted_text(country or "", 80),
        criticality=max(1, min(5, int(criticality or 3))),
        services_provided=[sanitize_untrusted_text(s, 140) for s in (services_provided or []) if str(s).strip()],
        applications_supported=[sanitize_untrusted_text(a, 140) for a in (applications_supported or []) if str(a).strip()],
        crypto_dependencies=[sanitize_untrusted_text(c, 80) for c in (crypto_dependencies or []) if str(c).strip()],
        data_source=sanitize_untrusted_text(data_source, 120),
        source_document_id=source_document_id,
        confidence_score=confidence_score,
        confidence_level=confidence_level,
        status="pending_review" if dup_id else "discovered",
        duplicate_of_supplier_id=dup_id,
    )
    db.add(row)
    db.flush()
    return row


def extract_supplier_candidates_from_csv(db: Session, org_id: int, filename: str, data: bytes) -> list[DiscoveredSupplier]:
    text = data.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    created: list[DiscoveredSupplier] = []
    for row in list(reader)[:250]:
        norm = {str(k).strip().lower().replace(" ", "_"): str(v or "").strip() for k, v in row.items() if k}
        name = norm.get("supplier") or norm.get("supplier_name") or norm.get("vendor") or norm.get("name") or ""
        if not name:
            continue
        crit_raw = norm.get("criticality") or "3"
        crit = int(crit_raw) if crit_raw.isdigit() else 3
        svcs = [x.strip() for x in re.split(r"[;|,]", norm.get("services") or norm.get("services_provided") or norm.get("provides_to") or "") if x.strip()]
        apps = [x.strip() for x in re.split(r"[;|,]", norm.get("applications") or norm.get("applications_supported") or "") if x.strip()]
        alg = [x.strip() for x in re.split(r"[;|,]", norm.get("algorithm") or norm.get("crypto_dependencies") or "") if x.strip()]
        created.append(
            stage_discovered_supplier(
                db,
                org_id,
                name=name,
                industry=norm.get("industry") or "Technology",
                category=norm.get("category") or "software_vendor",
                country=norm.get("country") or "",
                criticality=crit,
                services_provided=svcs,
                applications_supported=apps,
                crypto_dependencies=alg,
                data_source=f"csv:{filename}",
                confidence_score=70.0,
                confidence_level="medium",
            )
        )
    return created


def extract_supplier_candidates_from_document(db: Session, org_id: int, doc: DocumentAnalysis) -> list[DiscoveredSupplier]:
    meta = doc.extracted_metadata or {}
    vendors = list(meta.get("suppliers_mentioned") or [])
    if not vendors:
        return []
    algs = list(dict.fromkeys(str(f.get("algorithm")) for f in (doc.findings or []) if f.get("algorithm")))[:6]
    out: list[DiscoveredSupplier] = []
    for v in vendors[:25]:
        out.append(
            stage_discovered_supplier(
                db,
                org_id,
                name=str(v),
                crypto_dependencies=algs,
                data_source=f"document:{doc.file_name}",
                source_document_id=doc.id,
                confidence_score=48.0,
                confidence_level="low",
            )
        )
    return out


# ---------------------------------------------------------------------------
# Feature 17: Cryptographic Discovery Scanning & Staging
# ---------------------------------------------------------------------------
def stage_crypto_discoveries_from_bytes(
    db: Session,
    principal: Principal,
    *,
    file_name: str,
    ext: str,
    data: bytes,
    supplier_id: int | None = None,
    application_entity_id: int | None = None,
    service_entity_id: int | None = None,
    tls_reference: str = "",
) -> tuple[DocumentAnalysis, list[CryptoDiscovery]]:
    raw_preview = data[:250000].decode("utf-8", errors="ignore")
    if PRIVATE_KEY_RE.search(raw_preview):
        raise HTTPException(
            422,
            "Security block: private key material detected (BEGIN PRIVATE KEY). Quantum Nexus never accepts or stores private keys.",
        )

    parsed = analyze_document_bytes(principal.organisation_id, file_name, ext, data)
    doc = DocumentAnalysis(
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
    db.add(doc)
    db.flush()
    if doc.status == "failed":
        raise HTTPException(422, f"Discovery parsing failed: {doc.error_message}")

    cert_list = list((parsed.get("extracted_metadata") or {}).get("certificates") or [])
    src_type = (
        "certificate" if ext in {".pem", ".crt", ".cer", ".der"}
        else "cbom" if (parsed.get("extracted_metadata") or {}).get("format") == "CycloneDX CBOM"
        else ext.lstrip(".") or "document"
    )

    staged: list[CryptoDiscovery] = []
    for idx, f in enumerate(parsed.get("findings") or []):
        alg = str(f.get("algorithm") or "unknown")
        usage = str(f.get("usage") or "key_exchange")
        key_size = f.get("key_size")
        cls_name, q_vuln, explanation = explain_algorithm(alg, key_size, usage)
        cert_meta = cert_list[idx] if idx < len(cert_list) else {}
        not_before = None
        expires_at = None
        if cert_meta.get("not_valid_before"):
            try:
                not_before = datetime.fromisoformat(str(cert_meta["not_valid_before"]).replace("Z", "+00:00"))
            except ValueError:
                not_before = None
        exp_str = cert_meta.get("not_valid_after") or f.get("cert_expires_at")
        if exp_str:
            try:
                expires_at = datetime.fromisoformat(str(exp_str).replace("Z", "+00:00"))
            except ValueError:
                expires_at = None

        row = CryptoDiscovery(
            organisation_id=principal.organisation_id,
            supplier_id=supplier_id,
            application_entity_id=application_entity_id,
            service_entity_id=service_entity_id,
            source_type=src_type,
            source_name=file_name[:255],
            source_document_id=doc.id,
            asset_name=str(f.get("asset_name") or alg)[:255],
            asset_type=str(f.get("asset_type") or "algorithm")[:40],
            algorithm=alg[:80],
            key_size=key_size,
            usage=usage[:30],
            location=str(f.get("location") or file_name)[:255],
            cert_subject=str(cert_meta.get("subject") or "")[:300],
            cert_issuer=str(cert_meta.get("issuer") or "")[:300],
            cert_not_before=not_before,
            cert_expires_at=expires_at,
            signature_algorithm=str(cert_meta.get("signature_algorithm") or "")[:120],
            public_key_algorithm=str(cert_meta.get("public_key_algorithm") or "")[:80],
            tls_reference=sanitize_untrusted_text(tls_reference or ("TLS" if "tls" in (f.get("asset_name") or "").lower() else ""), 120),
            classification=cls_name,
            quantum_vulnerable=q_vuln,
            explanation=explanation,
            confidence_level="high" if f.get("certainty") == "confirmed" else "medium",
            evidence_snippet=str(f.get("evidence") or "")[:300],
            status="pending_review",
        )
        db.add(row)
        staged.append(row)
    db.flush()
    return doc, staged


# ---------------------------------------------------------------------------
# Feature 18: Smart Evidence Collection Workflow
# ---------------------------------------------------------------------------
def generate_smart_evidence_checklist(db: Session, org_id: int) -> tuple[int, list[EvidenceTask]]:
    org = db.get(Organisation, org_id)
    ind = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)

    apps = list(db.scalars(select(Entity).where(Entity.organisation_id == org_id, Entity.entity_type == "application")))
    sups = list(db.scalars(select(Supplier).where(Supplier.organisation_id == org_id)))
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)))
    existing_tasks = list(db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id)))
    existing_keys = {(t.category, t.title.lower(), t.supplier_id, t.application_entity_id) for t in existing_tasks}

    desired: list[dict[str, Any]] = [
        {
            "title": "Organisational Cryptographic Asset & CBOM Inventory",
            "description": f"Complete CBOM or cipher inventory covering core {ind['label']} workloads.",
            "category": "cryptographic_inventory",
            "related_risk": ind["hndl_focus"][:190],
            "required": True,
        },
        {
            "title": "Critical Application Cryptographic Usage Mapping",
            "description": "Map TLS endpoints, key-exchange mechanisms, and stored sensitive data lifetimes per application.",
            "category": "application_inventory",
            "related_risk": "Unmapped applications hide Harvest-Now-Decrypt-Later exposure.",
            "required": True,
        },
        {
            "title": "External Supplier & Dependency Verification Register",
            "description": "Document key suppliers, SaaS identity providers, and infrastructure dependencies.",
            "category": "supplier_inventory",
            "related_risk": "Blind spots across Tier-1 / Tier-2 supplier dependencies.",
            "required": True,
        },
        {
            "title": "Public X.509 Certificate & Root CA Inventory",
            "description": "Export active leaf, intermediate, and root certificates with validity dates.",
            "category": "certificate_inventory",
            "related_risk": "Long-lived RSA/ECC trust anchors require early ML-DSA planning.",
            "required": True,
        },
        {
            "title": "Cryptographic Transition & Post-Quantum Security Policy",
            "description": f"Governance policy tailored to {ind['label']} PQC agility standards.",
            "category": "security_policy",
            "related_risk": "Lack of approved algorithm transition policy delays migration.",
            "required": True,
        },
        {
            "title": "Key Management & HSM Crypto-Agility Procedures",
            "description": "Document HSM firmware/key-rotation readiness for FIPS 203 (ML-KEM) and FIPS 204 (ML-DSA).",
            "category": "key_management",
            "related_risk": "Legacy HSMs may block post-quantum algorithm deployment.",
            "required": False,
        },
        {
            "title": "TLS / Hybrid Cipher Configuration Baseline",
            "description": "Evidence of hybrid X25519MLKEM768 or TLS 1.3 cipher policy testing.",
            "category": "encryption_config",
            "related_risk": "Classical ECDHE/RSA key exchange exposed to HNDL interception.",
            "required": any(a.quantum_vulnerable for a in assets) or not assets,
        },
        {
            "title": "Quantum Risk & Record Lifetime Assessment",
            "description": "Assessment linking data confidentiality duration to CRQC arrival horizons.",
            "category": "risk_assessment",
            "related_risk": "Mosca X+Y>Z active HNDL exposure.",
            "required": True,
        },
        {
            "title": "Prioritised PQC Migration Roadmap",
            "description": "Sequenced wave plan covering critical applications and suppliers.",
            "category": "migration_plan",
            "related_risk": "Reactive post-CRQC migration elevates breach cost and downtime.",
            "required": False,
        },
        {
            "title": f"{ind['label']} Regulatory & NIST PQC Alignment Mapping",
            "description": f"Industry guidance record: {ind['evidence_priorities'][0] if ind['evidence_priorities'] else 'NIST FIPS 203/204/205 alignment'}.",
            "category": "compliance_doc",
            "related_risk": "Regulatory audit readiness across sector controls.",
            "required": False,
        },
    ]

    # Add targeted tasks for applications without discovered assets and critical unverified suppliers
    for app in apps[:5]:
        desired.append(
            {
                "title": f"Application Crypto & Certificate Proof: {app.name}",
                "description": f"Upload CBOM, certificate, or configuration baseline for application '{app.name}'.",
                "category": "application_inventory",
                "application_entity_id": app.id,
                "related_risk": f"Application criticality {app.criticality}/5 requires verified crypto baseline.",
                "required": app.criticality >= 4,
            }
        )
    for sup in sorted([s for s in sups if not s.assessed or s.confidence_level in {"low", "unknown"}], key=lambda x: -x.criticality)[:4]:
        desired.append(
            {
                "title": f"Supplier Readiness & Certificate Evidence: {sup.name}",
                "description": f"Collect signed attestation, CBOM, or certificate inspection from {sup.name}.",
                "category": "supplier_inventory",
                "supplier_id": sup.id,
                "related_risk": f"{sup.name} has {sup.confidence_level} confidence / criticality {sup.criticality}/5.",
                "required": sup.criticality >= 4,
            }
        )

    created = 0
    for item in desired:
        key = (item["category"], item["title"].lower(), item.get("supplier_id"), item.get("application_entity_id"))
        if key in existing_keys:
            continue
        db.add(
            EvidenceTask(
                organisation_id=org_id,
                title=item["title"][:255],
                description=item["description"],
                category=item["category"],
                supplier_id=item.get("supplier_id"),
                application_entity_id=item.get("application_entity_id"),
                related_risk=item.get("related_risk", "")[:200],
                required=bool(item.get("required", True)),
                status="not_requested",
                version_history=[],
            )
        )
        existing_keys.add(key)
        created += 1

    db.flush()
    all_tasks = list(
        db.scalars(select(EvidenceTask).where(EvidenceTask.organisation_id == org_id).order_by(desc(EvidenceTask.required), EvidenceTask.id))
    )
    return created, all_tasks
