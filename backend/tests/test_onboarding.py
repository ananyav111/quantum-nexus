"""Tests for first-time user onboarding, industry initialization, persistence, and isolation."""
from tests.conftest import PW


def test_new_user_has_no_default_apex_workspace(client):
    r = client.post(
        "/api/auth/register",
        json={"name": "Priya Verma", "email": "priya@newcorp.com", "password": "StrongPassword#2026"},
    )
    assert r.status_code == 201
    data = r.json()["user"]
    assert data["organisation"] is None
    assert data["workspaces"] == []

    # Without an initialised workspace, overview cannot leak Apex National Bank
    ov = client.get("/api/overview")
    assert ov.status_code == 400
    assert "workspace" in ov.json()["detail"].lower()

    # Onboarding templates are still available before workspace setup
    tpls = client.get("/api/industries/templates")
    assert tpls.status_code == 200
    keys = {t["key"] for t in tpls.json()["onboarding_templates"]}
    assert {
        "banking_finance",
        "healthcare",
        "government",
        "telecommunications",
        "manufacturing",
        "energy",
        "retail_ecommerce",
        "aerospace_defence",
        "it_technology",
        "education",
        "custom",
    } == keys


def test_workspace_initialization_healthcare_manufacturing_banking_and_persistence(client):
    # Register fresh user
    reg = client.post(
        "/api/auth/register",
        json={"name": "Dr. Kavya Nair", "email": "kavya@medcare.com", "password": "StrongPassword#2026"},
    )
    assert reg.status_code == 201

    # Initialize Healthcare workspace (TEST 3)
    init = client.post(
        "/api/workspaces/initialize",
        json={
            "name": "St. Jude Regional Health",
            "industry_key": "healthcare",
            "size_band": "1001-5000",
            "region": "India",
            "description": "Multi-hospital clinical network",
        },
    )
    assert init.status_code == 201
    me = init.json()["user"]
    org_id = me["organisation"]["id"]
    assert me["organisation"]["name"] == "St. Jude Regional Health"
    assert me["organisation"]["industry_key"] == "healthcare"
    assert me["organisation"]["is_demo"] is False

    # Overview loads Healthcare starter services, zero Apex suppliers (TEST 3 & TEST 6)
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["organisation"] == "St. Jude Regional Health"
    assert body["is_demo"] is False
    assert body["industry_profile"]["industry_key"] == "healthcare"
    assert body["metrics"]["total_suppliers"] == 0
    assert body["metrics"]["business_services"] >= 3

    # Log out and log back in -> Healthcare workspace persists (TEST 7)
    client.post("/api/auth/logout")
    me_unauth = client.get("/api/auth/me")
    assert me_unauth.status_code == 401
    login_r = client.post("/api/auth/login", json={"email": "kavya@medcare.com", "password": "StrongPassword#2026"})
    assert login_r.status_code == 200
    assert login_r.json()["user"]["organisation"]["id"] == org_id
    assert login_r.json()["user"]["organisation"]["industry_key"] == "healthcare"

    # Change industry safely through Settings -> Manufacturing (TEST 8 & TEST 5)
    upd = client.put("/api/industry", json={"industry_key": "manufacturing"})
    assert upd.status_code == 200
    assert upd.json()["industry_key"] == "manufacturing"
    assert client.get("/api/overview").json()["industry_profile"]["industry_key"] == "manufacturing"

    # Switch to Banking workspace created separately (TEST 4)
    bank_init = client.post(
        "/api/workspaces/initialize",
        json={"name": "Horizon Treasury Corp", "industry_key": "banking_finance", "region": "United Kingdom"},
    )
    assert bank_init.status_code == 201
    assert bank_init.json()["user"]["organisation"]["industry_key"] == "banking_finance"

    # Enter Demo explicitly (TEST 9)
    demo = client.post("/api/auth/enter-demo")
    assert demo.status_code == 200
    assert demo.json()["user"]["organisation"]["is_demo"] is True
    assert "Apex National Bank" in demo.json()["user"]["organisation"]["name"]

    # Switch back to own workspace and verify persistence after re-login
    sw = client.post("/api/auth/switch-workspace", json={"organisation_id": org_id})
    assert sw.status_code == 200
    client.post("/api/auth/logout")
    relogin = client.post("/api/auth/login", json={"email": "kavya@medcare.com", "password": "StrongPassword#2026"})
    assert relogin.json()["user"]["organisation"]["id"] == org_id


def test_seeded_newuser_and_existing_ciso_compatibility(client):
    # Seeded unconfigured user lands without workspace
    r = client.post("/api/auth/login", json={"email": "newuser@nexus.demo", "password": PW})
    assert r.status_code == 200
    assert r.json()["user"]["organisation"] is None

    # Existing CISO user continues opening Apex National Bank directly
    r2 = client.post("/api/auth/login", json={"email": "ciso@apexbank.demo", "password": PW})
    assert r2.status_code == 200
    assert r2.json()["user"]["organisation"]["name"] == "Apex National Bank"
