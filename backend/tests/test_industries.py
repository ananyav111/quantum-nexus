"""Tests for Phase 2 Multi-Industry Architecture (#13, #14)."""
from tests.conftest import login


EXPECTED_INDUSTRIES = {
    "banking_finance",
    "healthcare",
    "aerospace",
    "defence",
    "pharmaceuticals",
    "telecommunications",
    "manufacturing",
    "energy",
    "logistics",
    "government",
    "custom",
}


def test_all_11_industry_templates_present(ciso):
    r = ciso.get("/api/industries")
    assert r.status_code == 200
    data = r.json()
    keys = {t["key"] for t in data["templates"]}
    assert EXPECTED_INDUSTRIES.issubset(keys)
    assert data["active"]["industry_key"] == "banking_finance"


def test_industry_switch_preserves_data_and_crypto_scores(ciso):
    before_ov = ciso.get("/api/overview").json()
    before_risk = ciso.get("/api/risk").json()["items"][0]

    r = ciso.put("/api/industry", json={"industry_key": "healthcare"})
    assert r.status_code == 200
    assert r.json()["industry_key"] == "healthcare"

    after_ov = ciso.get("/api/overview").json()
    after_risk = ciso.get("/api/risk").json()["items"][0]

    # Zero supplier/asset data loss and zero distortion of cryptographic risk score
    assert after_ov["metrics"]["total_suppliers"] == before_ov["metrics"]["total_suppliers"]
    assert after_ov["metrics"]["open_vulnerable_assets"] == before_ov["metrics"]["open_vulnerable_assets"]
    assert after_risk["id"] == before_risk["id"]
    assert after_risk["risk_score"] == before_risk["risk_score"]
    assert after_ov["industry_profile"]["industry_key"] == "healthcare"

    # Restore banking_finance cleanly for subsequent tests
    restore = ciso.put("/api/industry", json={"industry_key": "banking_finance"})
    assert restore.status_code == 200


def test_custom_industry_and_industry_category_supplier(ciso):
    r = ciso.put(
        "/api/industry",
        json={
            "industry_key": "custom",
            "custom_label": "Maritime Robotics",
            "impact_explanation": "Autonomous vessel navigation links and firmware signing require long-term PQC integrity.",
            "custom_categories": [
                {
                    "key": "marine_navigation",
                    "label": "Marine Navigation Systems",
                    "default_criticality": 5,
                    "typical_lifetime_years": 20,
                    "impact_note": "Controls vessel routing and telemetry.",
                }
            ],
        },
    )
    assert r.status_code == 200
    assert r.json()["label"] == "Maritime Robotics"

    sup = ciso.post(
        "/api/suppliers",
        json={
            "name": "Nordic Marine Guidance",
            "industry": "Maritime Robotics",
            "category": "marine_navigation",
            "tier": 1,
            "criticality": 5,
            "data_lifetime_years": 20,
        },
    )
    assert sup.status_code == 201
    sid = sup.json()["id"]

    # Clean up test supplier and restore banking_finance
    ciso.put("/api/industry", json={"industry_key": "banking_finance"})
    # Delete via admin/tprm or verify it exists in passport
    p = ciso.get(f"/api/suppliers/{sid}/passport")
    assert p.status_code == 200
    assert p.json()["industry_context"]["industry_key"] == "banking_finance"


def test_industry_rbac_and_portal_questions(client):
    login(client, "architect@apexbank.demo")
    r = client.put("/api/industry", json={"industry_key": "aerospace"})
    assert r.status_code == 403

    login(client, "supplier@secureid.demo")
    pm = client.get("/api/portal/me")
    assert pm.status_code == 200
    q_keys = {q["key"] for q in pm.json()["questionnaire"]["questions"]}
    assert "ind_payment_rails" in q_keys
