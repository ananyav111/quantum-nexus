"""Integration tests: API workflows, consistency across pages, RBAC and isolation."""
import json

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login


def sid_by_name(c: TestClient, name: str) -> int:
    items = c.get("/api/suppliers", params={"search": name}).json()["items"]
    return next(s["id"] for s in items if s["name"] == name)


# --- authentication ---------------------------------------------------------------------
def test_login_and_me(client):
    assert client.post("/api/auth/login", json={"email": "ciso@apexbank.demo", "password": "wrong"}).status_code == 401
    login(client, "ciso@apexbank.demo")
    me = client.get("/api/auth/me").json()
    assert me["role"] == "ciso" and me["organisation"]["name"] == "Apex National Bank"


def test_unauthenticated_rejected(client):
    assert client.get("/api/overview").status_code == 401


# --- demo ecosystem & consistency -----------------------------------------------------------
def test_overview_metrics(ciso):
    m = ciso.get("/api/overview").json()["metrics"]
    assert m["total_suppliers"] == 120 and m["assessed_suppliers"] == 85 and m["unassessed_suppliers"] == 35
    assert m["crypto_assets"] > 2000 and m["supplier_tiers"] == 4
    assert m["critical_downstream_services"] > 0


def test_scores_consistent_across_pages(ciso):
    sid = sid_by_name(ciso, "SecureID Systems")
    lst = next(s for s in ciso.get("/api/suppliers").json()["items"] if s["id"] == sid)
    passport = ciso.get(f"/api/suppliers/{sid}/passport").json()
    risk = next(r for r in ciso.get("/api/risk").json()["items"] if r["id"] == sid)
    top = ciso.get("/api/overview").json()["top_risky"][0]
    assert lst["risk_score"] == passport["score"]["risk_score"] == risk["risk_score"] == top["risk_score"]
    assert lst["confidence_score"] == passport["score"]["confidence"]["score"]
    assert top["name"] == "SecureID Systems" and risk["rank"] == 1
    assert passport["score"]["status"] == "high_risk_dependency"
    assert passport["score"]["confidence"]["contradictions"], "self-declared readiness vs inventory must be flagged"
    services = {s["name"] for s in passport["business_services"]}
    assert {"Customer Identity & Onboarding", "Retail Online Banking"} <= services


def test_supplier_create_and_filters(ciso):
    ents = ciso.get("/api/entities").json()
    target = next(e["id"] for e in ents if e["name"] == "API Gateway")
    r = ciso.post("/api/suppliers", json={"name": "Test Vendor Alpha", "category": "software_vendor", "tier": 1, "criticality": 4, "provides_to": [target]})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "not_yet_assessed" and body["confidence_level"] == "unknown"
    assert body["risk_score"] > 40, "unknown suppliers must not look safe"
    assert ciso.post("/api/suppliers", json={"name": "Test Vendor Alpha"}).status_code == 409
    assert ciso.post("/api/suppliers", json={"name": "X", "category": "nope"}).status_code == 422
    found = ciso.get("/api/suppliers", params={"search": "alpha", "status": "not_yet_assessed"}).json()["items"]
    assert any(s["name"] == "Test Vendor Alpha" for s in found)


def test_csv_import_gives_immediate_results(ciso):
    csv_text = "name,industry,category,tier,criticality,provides_to\nCSV Vendor One,Analytics,analytics,1,3,Enterprise Data Lake\nCSV Vendor Two,IT,managed_service,2,2,CSV Vendor One\n,missing,,1,1,\n"
    r = ciso.post("/api/suppliers/import", files={"file": ("s.csv", csv_text, "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] == 2 and len(d["errors"]) == 1 and not d["unresolved_links"]
    assert d["recommended_next_action"] and d["initial_risk_distribution"] and "assessment_coverage_pct" in d
    assert "CSV Vendor One" in d["missing_information"]


# --- evidence & confidence ----------------------------------------------------------------
def test_cbom_upload_runs_discovery_and_changes_confidence(ciso):
    sid = sid_by_name(ciso, "Test Vendor Alpha")
    before = ciso.get(f"/api/suppliers/{sid}/passport").json()["score"]
    cbom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [
        {"type": "cryptographic-asset", "name": "RSA-2048", "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {"primitive": "signature"}}},
        {"type": "cryptographic-asset", "name": "ECDH-P256", "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {"primitive": "key-agree"}}},
        {"type": "cryptographic-asset", "name": "ML-KEM-768", "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {"primitive": "kem"}}}]}
    r = ciso.post("/api/evidence", data={"supplier_id": sid, "evidence_type": "cryptographic_inventory", "title": "Vendor CBOM"},
                  files={"file": ("cbom.json", json.dumps(cbom), "application/json")})
    assert r.status_code == 201, r.text
    disc = r.json()["discovery"]
    assert disc["method"] == "cbom_upload" and disc["assets_created"] == 3 and disc["vulnerable_found"] == 2
    ev_id = r.json()["evidence"]["id"]
    assert ciso.post(f"/api/evidence/{ev_id}/verify", json={"status": "verified"}).status_code == 200
    after = ciso.get(f"/api/suppliers/{sid}/passport").json()["score"]
    assert after["asset_total"] == 3 and after["open_vulnerable"] == 2
    assert after["confidence"]["score"] > before["confidence"]["score"]
    dl = ciso.get(f"/api/evidence/{ev_id}/download")
    assert dl.status_code == 200 and b"CycloneDX" in dl.content


def test_upload_rejects_bad_file_type(ciso):
    sid = sid_by_name(ciso, "Test Vendor Alpha")
    r = ciso.post("/api/evidence", data={"supplier_id": sid, "evidence_type": "technical_scan", "title": "bad"}, files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415


def test_self_declaration_cannot_be_verified(ciso):
    items = ciso.get("/api/evidence", params={"evidence_type": "self_declaration"}).json()["items"]
    r = ciso.post(f"/api/evidence/{items[0]['id']}/verify", json={"status": "verified"})
    assert r.status_code == 422


def test_confidence_overview(ciso):
    d = ciso.get("/api/confidence").json()
    assert set(d["distribution"]) == {"high", "medium", "low", "unknown"}
    assert d["contradictory"] and d["missing"] and d["principles"]


# --- lifetime, network, risk ------------------------------------------------------------
def test_record_lifetime_scenarios(ciso):
    base = ciso.get("/api/lifetime").json()
    early = ciso.get("/api/lifetime", params={"z": 4}).json()
    assert base["z"] == 10 and early["z"] == 4
    assert early["urgency_counts"]["critical"] >= base["urgency_counts"]["critical"]
    s = next(x for x in base["suppliers"] if x["name"] == "HealthVault Systems")
    assert s["margin"] == round(s["x"] + s["y"] - s["z"], 2)


def test_network_and_blast_radius(ciso):
    g = ciso.get("/api/network").json()
    ids = {n["id"] for n in g["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    sec = next(n for n in g["nodes"] if n["name"] == "SecureID Systems")
    b = ciso.get(f"/api/network/blast/{sec['id']}").json()
    assert b["score"] > 50 and len(b["affected_services"]) >= 5
    assert b["critical_paths"] and b["critical_paths"][0]["nodes"][0]["name"] == "SecureID Systems"
    assert any(u["name"] == "CryptoLib Solutions" for u in b["upstream"])
    lib = next(n for n in g["nodes"] if n["name"] == "CryptoLib Solutions")
    assert lib["shared"]


def test_risk_ranking_sorted_and_explained(ciso):
    d = ciso.get("/api/risk").json()
    scores = [r["risk_score"] for r in d["items"]]
    assert scores == sorted(scores, reverse=True)
    assert all(r["factors"] and r["explanation"] for r in d["items"][:5])
    assert "not an official NIST" in d["disclaimer"].lower() or "not an official nist" in d["disclaimer"].lower()


def test_settings_weights_change_scores(ciso):
    sid = sid_by_name(ciso, "SecureID Systems")
    before = ciso.get(f"/api/risk/{sid}").json()["supplier"]["risk_score"]
    w = ciso.get("/api/settings").json()["effective"]["risk_weights"]
    w2 = {**w, "business_criticality": 0.5}
    assert ciso.put("/api/settings", json={"risk_weights": w2}).status_code == 200
    after = ciso.get(f"/api/risk/{sid}").json()["supplier"]["risk_score"]
    assert after != before
    assert ciso.put("/api/settings", json={"risk_thresholds": {"medium": 70, "high": 50, "critical": 90}}).status_code == 422
    assert ciso.post("/api/settings/reset").status_code == 200
    assert ciso.get(f"/api/risk/{sid}").json()["supplier"]["risk_score"] == before


# --- finance, migration, drift, what-if -------------------------------------------------------
def test_financial_calculation(ciso):
    d = ciso.get("/api/finance/defaults").json()
    assert d["scenarios"]["planned"]["total"] < d["scenarios"]["delayed"]["total"]
    r = ciso.post("/api/finance/calculate", json={"assumptions": {"engineering_hourly_cost": 0}}).json()
    assert r["scenarios"]["planned"]["breakdown"]["engineering"] == 0
    assert ciso.post("/api/finance/calculate", json={"assumptions": {"engineering_hourly_cost": -5}}).status_code == 422
    assert ciso.post("/api/finance/scenarios", json={"scenario_name": "Test scenario", "assumptions": {}}).status_code == 201


def test_migration_plan_generation(ciso):
    r = ciso.post("/api/migration/plans", json={"horizon_months": 12, "monthly_capacity_hours": 3000, "maintenance_freeze_months": [6]})
    assert r.status_code == 201, r.text
    p = r.json()
    months = {t["package_key"]: t["period"] for t in p["tasks"]}
    for t in p["tasks"]:
        for dep in t["depends_on"]:
            if t["period"] and dep in months:
                assert months[dep] is not None and months[dep] < t["period"]
    for m in p["comparison"]["monthly"]:
        assert m["milp_effort"] <= m["capacity"] + 1e-6
    assert p["comparison"]["milp"]["risk_exposure_months"] <= p["comparison"]["fcfs"]["risk_exposure_months"]
    assert "No quantum advantage" in p["disclaimer"]
    task = next(t for t in p["tasks"] if t["period"])
    assert ciso.patch(f"/api/migration/tasks/{task['id']}", json={"status": "completed"}).status_code == 200


def test_drift_scan_is_deduplicated(ciso):
    first = ciso.post("/api/monitoring/scan").json()
    second = ciso.post("/api/monitoring/scan").json()
    assert first["candidates"] > 0 and second["created"] == 0  # re-scanning never duplicates events
    ev = ciso.get("/api/monitoring/events", params={"status": "open"}).json()["items"][0]
    users = ciso.get("/api/monitoring/events").json()["assignees"]
    assert ciso.post(f"/api/monitoring/events/{ev['id']}", json={"action": "assign", "assignee_id": users[0]["id"]}).json()["status"] == "assigned"
    assert ciso.post(f"/api/monitoring/events/{ev['id']}", json={"action": "resolve", "note": "done"}).json()["status"] == "resolved"


def test_what_if_simulation(ciso):
    sid = sid_by_name(ciso, "CryptoLib Solutions")
    r = ciso.post("/api/whatif/run", json={"changes": [{"type": "shared_dependency_vulnerable", "supplier_id": sid}]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["simulated"]["open_vulnerable_assets"] > d["baseline"]["open_vulnerable_assets"]
    assert d["supplier_deltas"]
    before = ciso.get("/api/overview").json()["metrics"]["open_vulnerable_assets"]
    assert before == d["baseline"]["open_vulnerable_assets"], "simulation must not persist"
    assert ciso.post("/api/whatif/run", json={"changes": [{"type": "bogus"}]}).status_code == 422


# --- reports, analyst ------------------------------------------------------------------------
def test_reports_export(ciso):
    sid = sid_by_name(ciso, "SecureID Systems")
    for rtype in ("executive", "supplier_assessment", "asset_inventory", "network_risk", "financial", "migration_roadmap", "evidence"):
        pdf = ciso.get(f"/api/reports/{rtype}.pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF", rtype
        csv_r = ciso.get(f"/api/reports/{rtype}.csv")
        assert csv_r.status_code == 200 and "Data source" in csv_r.text
    assert ciso.get(f"/api/reports/passport.pdf?supplier_id={sid}").content[:4] == b"%PDF"
    assert ciso.get("/api/reports/passport.pdf").status_code == 422


def test_analyst_is_grounded(ciso):
    r = ciso.post("/api/analyst/ask", json={"question": "Why is SecureID Systems critical?"}).json()
    assert r["intent"] == "explain_risk" and r["references"][0]["label"] == "SecureID Systems"
    risk = next(x for x in ciso.get("/api/risk").json()["items"] if x["name"] == "SecureID Systems")["risk_score"]
    assert str(risk) in r["answer"]
    r2 = ciso.post("/api/analyst/ask", json={"question": "Which evidence is missing?"}).json()
    assert r2["intent"] == "missing_evidence" and all(a["requires_approval"] for a in r2["proposed_actions"])


# --- security: RBAC, isolation, scans, invitations ---------------------------------------------
def test_rbac_role_restrictions():
    with TestClient(app) as cio:
        login(cio, "cio@apexbank.demo")
        sid = sid_by_name(cio, "Test Vendor Alpha")
        assert cio.delete(f"/api/suppliers/{sid}").status_code == 403
        assert cio.put("/api/settings", json={"risk_weights": {"crypto_exposure": 1}}).status_code == 403
        assert cio.post("/api/workspaces", json={"name": "Nope Org"}).status_code == 403


def test_supplier_user_isolation():
    with TestClient(app) as sup:
        login(sup, "supplier@secureid.demo")
        assert sup.get("/api/suppliers").status_code == 403
        assert sup.get("/api/network").status_code == 403
        me = sup.get("/api/portal/me").json()
        assert me["supplier"]["name"] == "SecureID Systems"
        assert "business_services" not in json.dumps(me)
        att = sup.post("/api/portal/attestations", json={"scope": "test", "claims": {"pqc_ready": False, "private_note": "x"}, "disclosed": ["pqc_ready"]}).json()
        assert att["verification"]["signature_valid"]
        other = sup.post("/api/portal/remediation/999999", json={"note": "hello there"})
        assert other.status_code == 404
    with TestClient(app) as ciso:
        login(ciso, "ciso@apexbank.demo")
        atts = [a for a in ciso.get("/api/attestations").json() if a["scope"] == "test"]
        assert atts and "private_note" not in atts[0]["disclosed_claims"] and atts[0]["undisclosed_count"] == 1


def test_organisation_isolation():
    with TestClient(app) as apex:
        login(apex, "ciso@apexbank.demo")
        apex_sid = sid_by_name(apex, "SecureID Systems")
        apex_id = apex.get("/api/auth/me").json()["organisation"]["id"]
    with TestClient(app) as mer:
        login(mer, "ciso@meridianhealth.demo")
        assert mer.get("/api/overview").json()["organisation"] == "Meridian Health Trust"
        assert mer.get(f"/api/suppliers/{apex_sid}/passport").status_code == 404
        names = {s["name"] for s in mer.get("/api/suppliers").json()["items"]}
        assert "SecureID Systems" not in names
        assert mer.post("/api/auth/switch-workspace", json={"organisation_id": apex_id}).status_code == 403


def test_consultant_workspaces_and_creation():
    with TestClient(app) as c:
        login(c, "consultant@nexus.demo")
        ws = c.get("/api/workspaces").json()
        assert {w["name"] for w in ws} >= {"Apex National Bank", "Meridian Health Trust"}
        r = c.post("/api/workspaces", json={"name": "Contoso Test Utility", "industry": "Energy"})
        assert r.status_code == 201
        assert c.post("/api/auth/switch-workspace", json={"organisation_id": r.json()["id"]}).status_code == 200
        assert c.get("/api/overview").json()["metrics"]["total_suppliers"] == 0


def test_scan_requires_authorisation(ciso):
    sid = sid_by_name(ciso, "SecureID Systems")
    assert ciso.post(f"/api/suppliers/{sid}/scan", json={"target": "login.secureid.demo"}).status_code == 403  # role lacks scan.run
    with TestClient(app) as arch:
        login(arch, "architect@apexbank.demo")
        r = arch.post(f"/api/suppliers/{sid}/scan", json={"target": "login.secureid.demo"})
        assert r.status_code == 403 and "authorised scan list" in r.json()["detail"]
    audit = ciso.get("/api/audit").json()
    assert any(a["action"] == "scan.denied" for a in audit)


def test_invitation_flow():
    with TestClient(app) as ciso:
        login(ciso, "tprm@apexbank.demo")
        sid = sid_by_name(ciso, "HealthVault Systems")
        inv = ciso.post(f"/api/suppliers/{sid}/invite", json={"email": "newcontact@healthvault.demo"}).json()
        token = inv["accept_path"].split("token=")[1]
    with TestClient(app) as sup:
        assert sup.get(f"/api/auth/invite/{token}").json()["supplier_name"] == "HealthVault Systems"
        r = sup.post("/api/auth/accept-invite", json={"token": token, "name": "New Contact", "password": "a-long-password-1"})
        assert r.status_code == 200
        assert sup.get("/api/portal/me").json()["supplier"]["name"] == "HealthVault Systems"
        q = sup.post("/api/portal/questionnaire", json={"answers": {"pqc_roadmap": "draft", "target_date": "2028-01-31", "data_retention_years": 30}, "submit": True}).json()
        assert q["status"] == "submitted"
        assert sup.post("/api/auth/accept-invite", json={"token": token, "name": "Again", "password": "a-long-password-1"}).status_code == 404
