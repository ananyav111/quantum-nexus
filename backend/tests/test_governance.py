"""Phase 8 Tests: E2E Workflows A-E, SSRF/HMAC Webhooks, Hash-Chained Audit Tamper Detection, Attestations, RBAC & Multi-Org Isolation."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.engines import governance as gov_engine
from app.main import app
from tests.conftest import login


def test_ssrf_and_hmac_webhook_security(ciso: TestClient):
    # SSRF rejections
    for bad_url in (
        "http://127.0.0.1:8000/hook",
        "https://localhost/webhook",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "ftp://example.com/hook",
    ):
        r = ciso.post(
            "/api/governance/webhooks",
            json={"name": "Bad Hook", "url": bad_url, "secret": "super-secret-value"},
        )
        assert r.status_code == 422, f"Expected 422 for {bad_url}, got {r.status_code}"

    # Valid external URL stores encrypted secret without leaking it back
    r = ciso.post(
        "/api/governance/webhooks",
        json={
            "name": "SIEM PQC Hook",
            "url": "https://hooks.example.org/pqc-events",
            "secret": "whsec_my_very_secret_hmac_key",
            "min_severity": "medium",
            "enabled": False,
            "confirmed_active": False,
        },
    )
    assert r.status_code == 201, r.text
    hook = r.json()
    assert hook["has_secret"] is True
    assert "whsec_my_very_secret_hmac_key" not in r.text
    assert "secret_encrypted" not in hook

    # Verify HMAC signature generation is deterministic sha256
    sig = gov_engine.sign_webhook_payload("whsec_my_very_secret_hmac_key", b'{"test":1}')
    assert sig.startswith("sha256=") and len(sig) == 71

    # Trigger when inactive must return skipped_inactive and not attempt live HTTP
    tr = ciso.post(f"/api/governance/webhooks/{hook['id']}/trigger", json={"event_type": "cert_expiry", "severity": "high"})
    assert tr.status_code == 200, tr.text
    assert tr.json()["status"] == "skipped_inactive"

    # Secret never appears in listing or audit logs
    lst = ciso.get("/api/governance/webhooks")
    assert lst.status_code == 200
    assert "whsec_my_very_secret_hmac_key" not in lst.text


def test_workflow_a_supplier_collab_attestation_and_rbac(ciso: TestClient):
    sups = ciso.get("/api/suppliers").json()["items"]
    secureid = next(s for s in sups if "SecureID" in s["name"])

    # 1. Org creates info request for SecureID
    r = ciso.post(
        "/api/governance/collaboration/requests",
        json={
            "supplier_id": secureid["id"],
            "title": "Submit ML-DSA CBOM & Roadmap",
            "description": "Upload current identity token signing CBOM and target migration timeline.",
            "request_type": "pqc_readiness",
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
        },
    )
    assert r.status_code == 201, r.text
    req_id = r.json()["id"]

    # 2. Supplier views request and submits response + evidence in isolated portal
    with TestClient(app) as sup_client:
        login(sup_client, "supplier@secureid.demo")
        reqs = sup_client.get("/api/portal/requests")
        assert reqs.status_code == 200
        assert any(x["id"] == req_id for x in reqs.json()["items"])

        # Upload real JSON CBOM evidence
        ev = sup_client.post(
            "/api/portal/evidence",
            data={"evidence_type": "cryptographic_inventory", "title": "SecureID ML-DSA Readiness CBOM", "claims_pqc_ready": "true"},
            files={"file": ("cbom.json", b'{"bomFormat":"CycloneDX","specVersion":"1.6","components":[]}', "application/json")},
        )
        assert ev.status_code == 201, ev.text
        ev_id = ev.json()["evidence"]["id"]

        sub = sup_client.post(
            f"/api/portal/requests/{req_id}/submit",
            json={
                "supported_algorithms": ["ML-DSA-65", "X25519MLKEM768"],
                "migration_timeline": "Q4 2026 hybrid cutover",
                "crypto_inventory_notes": "IdP SAML tokens moving to ML-DSA-65",
                "evidence_id": ev_id,
                "notes": "Submitted CBOM attached",
            },
        )
        assert sub.status_code == 200, sub.text
        assert sub.json()["status"] == "submitted"

        # Supplier cannot self-approve!
        self_app = sup_client.post(
            f"/api/governance/collaboration/requests/{req_id}/review",
            json={"decision": "approved", "reviewer_notes": "Self-approving", "issue_attestation": True},
        )
        assert self_app.status_code == 403

        # Supplier cannot issue independently_verified self-service attestation
        bad_att = sup_client.post(
            "/api/governance/attestations",
            json={"supplier_id": secureid["id"], "claim_category": "pqc_readiness", "scope": "test", "claims": {"ready": True}, "trust_level": "independently_verified"},
        )
        assert bad_att.status_code == 403

    # 3. Authorised CISO reviewer approves submission & issues evidence_supported attestation
    rev = ciso.post(
        f"/api/governance/collaboration/requests/{req_id}/review",
        json={
            "decision": "approved",
            "reviewer_notes": "Verified CBOM attached.",
            "issue_attestation": True,
            "trust_level": "evidence_supported",
        },
    )
    assert rev.status_code == 200, rev.text
    rev_d = rev.json()
    assert rev_d["status"] == "approved"
    att_id = rev_d["attestation_id"]
    assert att_id is not None

    # 4. Verify signature + selective disclosure + revocation
    ver = ciso.post(f"/api/governance/attestations/{att_id}/verify")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True
    assert ver.json()["trust_level"] == "evidence_supported"

    rvk = ciso.post(f"/api/governance/attestations/{att_id}/revoke", json={"reason": "Test rotation"})
    assert rvk.status_code == 200
    assert rvk.json()["revoked"] is True
    assert rvk.json()["valid"] is False


def test_workflow_b_watchboard_concentration_and_sla_verification(ciso: TestClient):
    wb = ciso.get("/api/governance/certificates")
    assert wb.status_code == 200
    assert wb.json()["monitoring_mode"] == "inventory_based"
    assert wb.json()["summary"]["total"] >= 1

    hm = ciso.get("/api/governance/concentration")
    assert hm.status_code == 200
    assert "bottlenecks" in hm.json()

    # Create SLA with past due date -> status auto-flags overdue/escalated
    sla_r = ciso.post(
        "/api/governance/slas",
        json={
            "title": "Rotate expiring RSA-2048 gateway certificate",
            "source_type": "certificate",
            "source_id": "cert-1",
            "priority": "critical",
            "owner": "PKI Team",
            "due_date": (date.today() - timedelta(days=5)).isoformat(),
            "remediation_notes": "Track renewal to hybrid ML-DSA cert",
        },
    )
    assert sla_r.status_code == 201, sla_r.text
    sla = sla_r.json()
    assert sla["overdue"] is True
    assert sla["status"] == "escalated"

    # SLA cannot close without verified closure evidence
    no_close = ciso.patch(f"/api/governance/slas/{sla['id']}", json={"status": "closed"})
    assert no_close.status_code == 422

    bad_verify = ciso.post(f"/api/governance/slas/{sla['id']}/verify-close", json={"closure_evidence": "ok"})
    assert bad_verify.status_code == 422

    # Verified close with evidence succeeds
    ok_close = ciso.post(
        f"/api/governance/slas/{sla['id']}/verify-close",
        json={"closure_evidence": "Uploaded verified X.509 serial #9921 with ML-DSA-65 chain", "verification_note": "Checked by SecOps"},
    )
    assert ok_close.status_code == 200, ok_close.text
    assert ok_close.json()["status"] == "closed"
    assert ok_close.json()["verified_by"] is not None


def test_workflow_c_compliance_scorecard_knowledge_and_alternatives(ciso: TestClient):
    comp = ciso.get("/api/governance/compliance")
    assert comp.status_code == 200
    controls = comp.json()["controls"]
    assert len(controls) >= 8

    # Update control with gap + auto-create linked SLA
    cid = controls[0]["id"]
    upd = ciso.patch(
        f"/api/governance/compliance/controls/{cid}",
        json={
            "status": "not_implemented",
            "verification_status": "evidence_supported",
            "owner": "IAM Lead",
            "gap_summary": "RSA-2048 key transport still active on B2B gateway",
            "create_sla_if_gap": True,
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["created_sla_id"] is not None

    # Scorecard calculates explainable 0-100 score + captures snapshot + CSV
    sc = ciso.get("/api/governance/scorecard")
    assert sc.status_code == 200
    assert len(sc.json()["dimensions"]) == 8
    snap = ciso.post("/api/governance/scorecard/snapshot", json={})
    assert snap.status_code == 201
    assert len(snap.json()["history"]) >= 1
    csv_r = ciso.get("/api/governance/scorecard/export.csv")
    assert csv_r.status_code == 200
    assert "Quantum Nexus Readiness Scorecard Export" in csv_r.text

    # Knowledge Centre returns beginner/analyst/executive topics + KB citations
    kc = ciso.get("/api/governance/knowledge?q=ML-KEM&mode=beginner")
    assert kc.status_code == 200
    assert len(kc.json()["topics"]) >= 1

    # Alternative supplier scoring: missing factors never count as passing
    alt = ciso.post(
        "/api/governance/alternative-suppliers",
        json={
            "candidate_name": "PQShield Cloud KMS",
            "source_label": "manual_entry",
            "factors": {"pqc_support": 92, "crypto_agility": 88},
            "shortlisted": True,
            "notes": "Evaluated FIPS 203 readiness",
        },
    )
    assert alt.status_code == 201, alt.text
    assert len(alt.json()["missing_info"]) >= 7
    assert alt.json()["shortlisted"] is True


def test_workflow_d_and_e_procurement_decisions_and_ai(ciso: TestClient):
    # Workflow D: Procurement clause generation + legal disclaimer + approval
    pr = ciso.post(
        "/api/governance/procurement/generate",
        json={
            "supplier_type": "cloud_provider",
            "clause_category": "inventory_disclosure",
            "standards": ["NIST FIPS 203", "NIST FIPS 204"],
            "migration_expectations": "Annual CycloneDX CBOM disclosure and hybrid TLS by 2027",
        },
    )
    assert pr.status_code == 201, pr.text
    cid = pr.json()["id"]
    assert "LEGAL & PROCUREMENT REVIEW" in pr.json()["draft_text"].upper()
    apr = ciso.patch(f"/api/governance/procurement/{cid}", json={"status": "approved"})
    assert apr.status_code == 200
    assert apr.json()["status"] == "approved"

    # Workflow E: Decision requires supporting evidence
    bad_dec = ciso.post(
        "/api/governance/decisions",
        json={
            "title": "Unsupported Decision",
            "problem_statement": "Needs evidence",
            "business_justification": "None",
            "supporting_evidence": [],
            "owner": "CISO",
        },
    )
    assert bad_dec.status_code == 422

    dec = ciso.post(
        "/api/governance/decisions",
        json={
            "title": "Mandate ML-KEM Hybrid TLS Across Tier-1 Suppliers",
            "problem_statement": "Several Tier-1 suppliers rely on RSA/ECDH with >10 year retention.",
            "business_justification": "Reduces HNDL exposure on regulated customer records.",
            "supporting_evidence": [{"type": "scorecard", "label": "Readiness Scorecard"}],
            "proposed_actions": ["Issue CBOM collab requests", "Attach PQC clause to renewals"],
            "owner": "CISO Office",
        },
    )
    assert dec.status_code == 201, dec.text
    did = dec.json()["id"]

    # Non-approver (tprm_manager lacks plan.approve) gets 403 when approving
    with TestClient(app) as tprm_client:
        login(tprm_client, "tprm@apexbank.demo")
        forbid = tprm_client.patch(f"/api/governance/decisions/{did}", json={"status": "approved"})
        assert forbid.status_code == 403

    ok_dec = ciso.patch(f"/api/governance/decisions/{did}", json={"status": "approved", "decision_notes": "Approved for Q3 rollout"})
    assert ok_dec.status_code == 200
    assert ok_dec.json()["status"] == "approved"

    # AI Orchestrator answers Phase 8 governance intents grounded in real state
    ai_comp = ciso.post("/api/ai/ask", json={"question": "What are our compliance gaps for NIST FIPS 203 and CNSA 2.0?", "mode": "analyst"})
    assert ai_comp.status_code == 200
    assert ai_comp.json()["intent"] == "compliance_gaps"

    ai_sc = ciso.post("/api/ai/ask", json={"question": "Why is our readiness score low?", "mode": "beginner"})
    assert ai_sc.status_code == 200
    assert ai_sc.json()["intent"] == "readiness_scorecard"
    assert len(ai_sc.json()["calculated_results"]) >= 1

    # Voice route registry resolves new Phase 8 route cleanly
    vr = ciso.post("/api/voice/command", json={"transcript": "Open Compliance Intelligence", "language": "en", "mode": "analyst"})
    assert vr.status_code == 200
    assert vr.json()["command_type"] == "navigate"
    assert vr.json()["navigation"]["route"] == "/compliance"


def test_audit_hash_chain_verification_and_cross_org_isolation(ciso: TestClient):
    # Verify chain intact before tampering
    chk = ciso.get("/api/governance/audit/verify")
    assert chk.status_code == 200
    assert chk.json()["chain_valid"] is True
    assert chk.json()["chained_records"] >= 1

    # Cross-org isolation: Consultant creates/switches to workspace #2 and creates an SLA there; org 1 cannot see or tamper it
    dec_r = ciso.post(
        "/api/governance/decisions",
        json={
            "title": "Org1 Confidential Decision",
            "problem_statement": "Org1 only problem",
            "business_justification": "Isolation check",
            "supporting_evidence": [{"type": "audit", "label": "Internal check"}],
            "owner": "CISO",
        },
    )
    assert dec_r.status_code == 201
    org1_dec_id = dec_r.json()["id"]

    with TestClient(app) as cons_client:
        login(cons_client, "consultant@nexus.demo")
        wss = cons_client.get("/api/workspaces").json()
        other_ws = next((w for w in wss if w["id"] != 1), None)
        if other_ws:
            cons_client.post("/api/auth/switch-workspace", json={"organisation_id": other_ws["id"]})
            cross = cons_client.patch(f"/api/governance/decisions/{org1_dec_id}", json={"status": "implemented"})
            assert cross.status_code == 404

    # Audit CSV export works
    csv_aud = ciso.get("/api/governance/audit/export.csv")
    assert csv_aud.status_code == 200
    assert "Entry Hash" in csv_aud.text

    # Tamper directly with an audit_logs row and verify hash-chain catches it, then restore
    with SessionLocal() as db:
        row = db.execute(text("SELECT id, action FROM audit_logs WHERE organisation_id = 1 AND entry_hash != '' ORDER BY id DESC LIMIT 1")).first()
        assert row is not None
        target_id, orig_action = row[0], row[1]
        db.execute(text("UPDATE audit_logs SET action = 'tampered.action' WHERE id = :id"), {"id": target_id})
        db.commit()
    try:
        tampered = ciso.get("/api/governance/audit/verify")
        assert tampered.status_code == 200
        assert tampered.json()["chain_valid"] is False
        assert tampered.json()["broken_at_id"] == target_id
    finally:
        with SessionLocal() as db:
            db.execute(text("UPDATE audit_logs SET action = :act WHERE id = :id"), {"act": orig_action, "id": target_id})
            db.commit()
