"""Phase 3F tests: Enterprise AI Report Generator (all 7 report types, PDF/CSV exports, citations, isolation)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login


EXPECTED_TYPES = {
    "quantum_readiness",
    "cryptographic_vulnerability",
    "supplier_risk",
    "pqc_migration",
    "executive_summary",
    "industry_risk",
    "certificate_asset",
}


def test_ai_reports_all_seven_types_and_exports(ciso):
    types_r = ciso.get("/api/ai/reports/types")
    assert types_r.status_code == 200
    keys = {t["key"] for t in types_r.json()}
    assert EXPECTED_TYPES == keys

    bad = ciso.post("/api/ai/reports/generate", json={"report_type": "invalid_type"})
    assert bad.status_code == 422

    generated_ids: list[int] = []
    for rtype in sorted(EXPECTED_TYPES):
        r = ciso.post("/api/ai/reports/generate", json={"report_type": rtype, "mode": "executive"})
        assert r.status_code == 200, f"{rtype}: {r.text}"
        data = r.json()
        content = data["content"]
        assert content["report_type"] == rtype
        assert content["verified_facts"]
        assert content["ai_analysis"]
        assert content["assumptions"]
        assert content["recommendations"]
        assert content["limitations"]
        assert content["citations"]
        generated_ids.append(data["id"])

    first_id = generated_ids[0]
    pdf_r = ciso.get(f"/api/ai/reports/{first_id}/pdf")
    assert pdf_r.status_code == 200
    assert pdf_r.headers["content-type"].startswith("application/pdf")
    assert pdf_r.content.startswith(b"%PDF")

    csv_r = ciso.get(f"/api/ai/reports/{first_id}/csv")
    assert csv_r.status_code == 200
    assert "Verified Facts" in csv_r.text
    assert "AI Analysis" in csv_r.text
    assert "Authoritative References" in csv_r.text

    history = ciso.get("/api/ai/reports").json()
    assert len(history) >= 7


def test_ai_reports_tenant_isolation_and_rbac(client, ciso):
    rep = ciso.post("/api/ai/reports/generate", json={"report_type": "executive_summary", "mode": "executive"}).json()
    rep_id = rep["id"]

    reg = client.post("/api/auth/register", json={"name": "Report Iso", "email": "repiso@corp.com", "password": "StrongPassword#2026"})
    assert reg.status_code == 201
    client.post("/api/workspaces/initialize", json={"name": "Telecom Workspace", "industry_key": "telecommunications"})

    assert client.get(f"/api/ai/reports/{rep_id}").status_code == 404
    assert client.get(f"/api/ai/reports/{rep_id}/pdf").status_code == 404
    assert client.get(f"/api/ai/reports/{rep_id}/csv").status_code == 404
    assert all(r["id"] != rep_id for r in client.get("/api/ai/reports").json())

    # Empty telecom workspace report still generates honestly without Apex data
    tel = client.post("/api/ai/reports/generate", json={"report_type": "industry_risk", "mode": "beginner"})
    assert tel.status_code == 200
    assert tel.json()["content"]["industry"] == "Telecommunications"
    assert tel.json()["content"]["missing_info"]
    assert "Apex National Bank" not in str(tel.json())

    with TestClient(app) as sup_client:
        login(sup_client, "supplier@secureid.demo")
        assert sup_client.post("/api/ai/reports/generate", json={"report_type": "executive_summary"}).status_code == 403
