"""Phase 5 tests: 7-Step Onboarding, Supplier/Crypto Discovery, Evidence Checklist Workflow, AI Integration, Security & Isolation."""
from __future__ import annotations

import datetime as dt
import json

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login


def _sample_pem() -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sub = iss = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ehr.medvault.com")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(sub)
        .issuer_name(iss)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=180))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM)


def test_phase5_7step_onboarding_and_no_fabricated_readiness(client):
    reg = client.post(
        "/api/auth/register",
        json={"name": "Dr. Ritu Sen", "email": "ritu@medvault5.com", "password": "StrongPassword#2026"},
    )
    assert reg.status_code == 201
    init = client.post(
        "/api/workspaces/initialize",
        json={"name": "MedVault Regional", "industry_key": "healthcare", "region": "India"},
    )
    assert init.status_code == 201

    ob = client.get("/api/automation/onboarding").json()
    assert ob["state"]["current_step"] == 1
    assert ob["summary"]["readiness_assessed"] is False
    assert ob["summary"]["missing_info"]

    # Step 1 update + save progress
    s1 = client.put(
        "/api/automation/onboarding/step",
        json={"current_step": 2, "mark_completed": 1, "profile_patch": {"size_band": "251-1000", "description": "Clinical diagnostics & EHR"}},
    )
    assert s1.status_code == 200
    assert 1 in s1.json()["state"]["completed_steps"]

    # Step 2 Business Service CRUD
    svc = client.post(
        "/api/automation/onboarding/services",
        json={"name": "Patient EHR Delivery", "criticality": 5, "description": "Core patient records"},
    )
    assert svc.status_code == 201
    svc_id = svc.json()["id"]
    assert client.post("/api/automation/onboarding/services", json={"name": "Patient EHR Delivery", "criticality": 5}).status_code == 409

    # Step 3 Critical Application linked to Business Service
    app_r = client.post(
        "/api/automation/onboarding/applications",
        json={
            "name": "EHR Identity Gateway",
            "criticality": 5,
            "purpose": "Clinician OIDC & FHIR API",
            "business_owner": "VP Clinical IT",
            "deployment_environment": "Hybrid Cloud",
            "data_sensitivity": "restricted",
            "service_ids": [svc_id],
        },
    )
    assert app_r.status_code == 201
    app_id = app_r.json()["id"]
    assert app_r.json()["service_ids"] == [svc_id]

    # Skip Step 6, resume check, and Step 7 completion
    skip = client.put("/api/automation/onboarding/step", json={"current_step": 7, "mark_skipped": 6, "finish": True})
    assert skip.status_code == 200
    data = skip.json()
    assert 6 in data["state"]["skipped_steps"]
    assert data["state"]["completed_at"] is not None
    assert data["summary"]["applications_count"] >= 1
    assert data["summary"]["readiness_assessed"] is False  # Still false because 0 crypto assets verified

    # Re-fetch persists progress
    persisted = client.get("/api/automation/onboarding").json()
    assert persisted["state"]["current_step"] == 7
    assert any(a["id"] == app_id and a["metadata"]["business_owner"] == "VP Clinical IT" for a in persisted["applications"])


def test_phase5_supplier_discovery_dedup_crypto_discovery_and_evidence_workflow(client, ciso):
    # Work inside an isolated fresh workspace with an application
    client.post("/api/auth/register", json={"name": "Samir Mehta", "email": "samir@aerophase5.com", "password": "StrongPassword#2026"})
    client.post("/api/workspaces/initialize", json={"name": "AeroPhase Systems", "industry_key": "aerospace_defence"})
    app_r = client.post(
        "/api/automation/onboarding/applications",
        json={"name": "Avionics Telemetry Hub", "criticality": 5, "purpose": "Flight log signing", "data_sensitivity": "restricted"},
    )
    assert app_r.status_code == 201
    app_id = app_r.json()["id"]

    # 1. Supplier Discovery: manual candidate + reject + approve with application link + dedup check
    ds_res = client.get("/api/automation/supplier-discovery").json()
    assert any(i["configured"] is False for i in ds_res["integrations"])

    m_cand = client.post(
        "/api/automation/supplier-discovery/manual",
        json={
            "name": "Orbital HSM Labs",
            "category": "certificate_authority",
            "country": "DE",
            "criticality": 5,
            "applications_supported": ["Avionics Telemetry Hub"],
            "crypto_dependencies": ["RSA-2048"],
        },
    )
    assert m_cand.status_code == 201
    cand = m_cand.json()
    assert cand["status"] == "discovered"  # Never auto-verified!
    assert cand["duplicate_of_supplier_id"] is None

    # Approve promotes to real Supplier + connects dependency to Avionics Telemetry Hub
    appv = client.post(f"/api/automation/supplier-discovery/{cand['id']}/review", json={"decision": "approve", "reviewer_notes": "Confirmed procurement vendor"})
    assert appv.status_code == 200
    assert appv.json()["status"] == "verified"
    sup_id = appv.json()["linked_supplier_id"]
    assert sup_id is not None

    # CSV upload with duplicate name detects duplicate_of_supplier_id cleanly
    csv_data = b"supplier,category,country,criticality\nOrbital HSM Labs,certificate_authority,DE,5\nBogus Reject Vendor,software_vendor,US,2\n"
    up_csv = client.post("/api/automation/supplier-discovery/upload", files={"file": ("vendors.csv", csv_data, "text/csv")})
    assert up_csv.status_code == 200
    items = up_csv.json()["items"]
    dup_item = next(i for i in items if i["name"] == "Orbital HSM Labs")
    assert dup_item["duplicate_of_supplier_id"] == sup_id
    rej_item = next(i for i in items if i["name"] == "Bogus Reject Vendor")
    rej_r = client.post(f"/api/automation/supplier-discovery/{rej_item['id']}/review", json={"decision": "reject"})
    assert rej_r.json()["status"] == "rejected"

    # 2. Cryptographic Discovery: security checks + AES vs RSA + X.509 metadata + approval gating
    # Reject unauthorised scan
    unauth = client.post(
        "/api/automation/crypto-discovery/scan",
        data={"authorised": "false"},
        files={"file": ("cert.pem", _sample_pem(), "application/x-pem-file")},
    )
    assert unauth.status_code == 422

    # Reject private key upload
    priv_key = b"-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----\n"
    pk_res = client.post(
        "/api/automation/crypto-discovery/scan",
        data={"authorised": "true"},
        files={"file": ("secret.pem", priv_key, "application/x-pem-file")},
    )
    assert pk_res.status_code == 422
    assert "private key" in pk_res.json()["detail"].lower()

    # Manual AES-256 discovery must NOT equate AES with RSA/ECC
    aes_disc = client.post(
        "/api/automation/crypto-discovery/manual",
        json={"asset_name": "Telemetry Disk At-Rest", "algorithm": "AES-256", "key_size": 256, "usage": "encryption", "application_entity_id": app_id},
    )
    assert aes_disc.status_code == 201
    assert aes_disc.json()["classification"] == "symmetric"
    assert aes_disc.json()["quantum_vulnerable"] is False

    # Authorised PEM scan stages pending_review discovery (not in inventory until approved)
    inv_before = client.get("/api/assets").json()["total"]
    pem_scan = client.post(
        "/api/automation/crypto-discovery/scan",
        data={"authorised": "true", "supplier_id": str(sup_id), "application_entity_id": str(app_id)},
        files={"file": ("gateway.pem", _sample_pem(), "application/x-pem-file")},
    )
    assert pem_scan.status_code == 200
    disc_item = pem_scan.json()["items"][0]
    assert disc_item["status"] == "pending_review"
    assert disc_item["classification"] == "quantum_vulnerable"
    assert disc_item["cert_subject"]
    assert disc_item["signature_algorithm"]
    assert client.get("/api/assets").json()["total"] == inv_before

    # Approve pushes to inventory cleanly
    disc_app = client.post(f"/api/automation/crypto-discovery/{disc_item['id']}/review", json={"decision": "approve", "supplier_id": sup_id})
    assert disc_app.status_code == 200
    assert disc_app.json()["item"]["status"] == "approved"
    assert client.get("/api/assets").json()["total"] == inv_before + 1

    # Unauthorised TLS probe blocked 403
    tls_blk = client.post(
        "/api/automation/crypto-discovery/authorised-tls",
        json={"supplier_id": sup_id, "host": "example.com", "port": 443, "authorised": True},
    )
    assert tls_blk.status_code == 403

    # 3. Smart Evidence Collection Workflow: generate checklist, upload, AI assists (no auto-approve), version history, human review
    gen = client.post("/api/automation/evidence-tasks/generate")
    assert gen.status_code == 200
    assert gen.json()["created"] >= 10
    tasks = gen.json()["items"]
    task_id = tasks[0]["id"]

    # Assign owner
    patched = client.patch(f"/api/automation/evidence-tasks/{task_id}", json={"assigned_owner": "secops@aerophase5.com", "status": "requested"})
    assert patched.status_code == 200
    assert patched.json()["assigned_owner"] == "secops@aerophase5.com"

    # Submit CBOM file -> AI parses & attaches analysis, status becomes 'under_review' (never auto-approved!)
    cbom_bytes = json.dumps({
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "components": [{"bom-ref": "c1", "type": "cryptographic-asset", "name": "RSA-2048", "cryptoProperties": {"assetType": "algorithm"}}],
    }).encode()
    sub = client.post(
        f"/api/automation/evidence-tasks/{task_id}/submit",
        data={"expires_at": "2028-01-01", "notes": "Q4 CBOM upload"},
        files={"file": ("cbom.json", cbom_bytes, "application/json")},
    )
    assert sub.status_code == 200
    assert sub.json()["task"]["status"] == "under_review"
    assert len(sub.json()["task"]["version_history"]) == 1
    assert sub.json()["analysis"]["findings"]

    # Human reviewer approves
    rev = client.post(f"/api/automation/evidence-tasks/{task_id}/review", json={"decision": "approved", "reviewer_notes": "Verified CBOM matches architecture"})
    assert rev.status_code == 200
    assert rev.json()["status"] == "approved"

    # 4. AI Integration uses real Phase 5 workspace data
    ai_q1 = client.post("/api/ai/ask", json={"question": "What evidence should I upload?", "mode": "beginner"}).json()
    assert ai_q1["intent"] == "evidence_checklist"
    assert any("approved" in f.lower() for f in ai_q1["facts"])

    ai_q2 = client.post("/api/ai/ask", json={"question": "Which suppliers have not been verified?", "mode": "analyst"}).json()
    assert ai_q2["intent"] == "unverified_suppliers"

    ai_q3 = client.post("/api/ai/ask", json={"question": "What should I complete next to improve readiness?", "mode": "executive"}).json()
    assert ai_q3["intent"] == "next_onboarding_steps"

    # 5. Tenant Isolation + RBAC enforcement
    # CISO at Apex Bank cannot access AeroPhase onboarding/discoveries/evidence tasks (404 / empty)
    assert ciso.post(f"/api/automation/supplier-discovery/{cand['id']}/review", json={"decision": "reject"}).status_code == 404
    assert ciso.post(f"/api/automation/crypto-discovery/{disc_item['id']}/review", json={"decision": "reject"}).status_code == 404
    assert ciso.patch(f"/api/automation/evidence-tasks/{task_id}", json={"status": "requested"}).status_code == 404

    with TestClient(app) as sup_user:
        login(sup_user, "supplier@secureid.demo")
        assert sup_user.get("/api/automation/onboarding").status_code == 403
        assert sup_user.post("/api/automation/evidence-tasks/generate").status_code == 403

    with TestClient(app) as tprm_user:
        login(tprm_user, "tprm@apexbank.demo")
        apex_tasks = tprm_user.post("/api/automation/evidence-tasks/generate").json()["items"]
        assert tprm_user.post(
            f"/api/automation/evidence-tasks/{apex_tasks[0]['id']}/review",
            json={"decision": "approved"},
        ).status_code == 403
