"""Phase 9 Security Hardening Tests: Production JWT & Cookie Guards, Private Key Upload Rejection, and Clause Copy Fix."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.config import Settings, get_settings, validate_production_security
from app.engines import governance as gov_engine
from app.main import app
from app.routers.auth import _set_cookie
from tests.conftest import login


def test_production_jwt_and_cookie_validation(monkeypatch):
    # Default placeholder (whether from Settings default or env) must be rejected in production
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_security(
            Settings(_env_file=None, environment="production", cookie_secure=True)
        )

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_security(
            Settings(_env_file=None, environment="production", jwt_secret="dev-only-change-me-please-0123456789abcdef", cookie_secure=True)
        )

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_security(Settings(environment="production", jwt_secret="short-secret", cookie_secure=True))

    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        validate_production_security(
            Settings(
                environment="production",
                jwt_secret="prod-very-strong-random-jwt-secret-0123456789abcdef",
                cookie_secure=False,
            )
        )

    # Valid production config passes cleanly
    validate_production_security(
        Settings(
            environment="production",
            jwt_secret="prod-very-strong-random-jwt-secret-0123456789abcdef",
            cookie_secure=True,
        )
    )

    # _set_cookie enforces Secure, HttpOnly, SameSite=strict in production
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    get_settings.cache_clear()
    try:
        resp = Response()
        _set_cookie(resp, "tok_abc")
        header = resp.headers.get("set-cookie", "")
        assert "HttpOnly" in header
        assert "SameSite=strict" in header or "samesite=strict" in header.lower()
        assert "Secure" in header
    finally:
        get_settings.cache_clear()


def test_evidence_upload_rejects_private_keys_without_writing(ciso: TestClient):
    sups = ciso.get("/api/suppliers").json()["items"]
    sup_id = sups[0]["id"]
    storage_dir = Path(get_settings().storage_dir) / "evidence"
    before_files = set(storage_dir.rglob("*")) if storage_dir.exists() else set()

    pem_priv = b"-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n-----END RSA PRIVATE KEY-----\n"

    # Org evidence upload route rejects private key before writing
    r_org = ciso.post(
        "/api/evidence",
        data={"supplier_id": str(sup_id), "evidence_type": "certificate_inspection", "title": "Accidental Private Key"},
        files={"file": ("key.pem", pem_priv, "application/x-pem-file")},
    )
    assert r_org.status_code == 422, r_org.text
    assert "private key" in r_org.text.lower()

    # Supplier portal evidence upload route rejects private key before writing
    with TestClient(app) as sup_client:
        login(sup_client, "supplier@secureid.demo")
        r_portal = sup_client.post(
            "/api/portal/evidence",
            data={"evidence_type": "certificate_inspection", "title": "Portal Private Key"},
            files={"file": ("portal_key.pem", pem_priv, "application/x-pem-file")},
        )
        assert r_portal.status_code == 422, r_portal.text
        assert "private key" in r_portal.text.lower()

    after_files = set(storage_dir.rglob("*")) if storage_dir.exists() else set()
    assert after_files == before_files, "Private key rejection must not write any file to storage"

    # Normal evidence upload & existing validation still work
    bad_ext = ciso.post(
        "/api/evidence",
        data={"supplier_id": str(sup_id), "evidence_type": "cryptographic_inventory", "title": "Bad Ext"},
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 415

    empty_up = ciso.post(
        "/api/evidence",
        data={"supplier_id": str(sup_id), "evidence_type": "cryptographic_inventory", "title": "Empty"},
        files={"file": ("empty.json", b"", "application/json")},
    )
    assert empty_up.status_code == 422

    ok_up = ciso.post(
        "/api/evidence",
        data={"supplier_id": str(sup_id), "evidence_type": "cryptographic_inventory", "title": "Valid CBOM"},
        files={"file": ("cbom.json", b'{"bomFormat":"CycloneDX","specVersion":"1.6","components":[]}', "application/json")},
    )
    assert ok_up.status_code == 201, ok_up.text


def test_procurement_clause_no_duplicate_commitments():
    res = gov_engine.generate_procurement_clause_draft(
        industry_key="banking",
        supplier_type="cloud_provider",
        clause_category="pqc_migration_commitments",
        standards=["NIST FIPS 203"],
        migration_expectations="Q4 2027 hybrid TLS",
        rag_excerpts=[],
    )
    assert "commitments commitments" not in res["draft_text"].lower()
    assert "agreed pqc migration commitments" in res["draft_text"].lower()
