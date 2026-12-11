"""Phase 7 tests: Algorithm Intelligence, Direct HiGHS MILP Verification, Budget Simulator, Priority Explainability, AI Copilot, RBAC & Isolation."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.engines import copilot as copilot_engine
from app.main import app
from tests.conftest import login


def test_algorithm_purpose_compatibility():
    kex = copilot_engine.recommend_pqc_target(algorithm="RSA-2048", usage="key_exchange", asset_type="tls", data_lifetime_years=10)
    assert "ML-KEM" in kex["recommended_target"]
    assert "FIPS 203" in kex["target_standard"]
    assert kex["needs_migration"] is True
    assert "ML-DSA" not in kex["recommended_target"]

    sig = copilot_engine.recommend_pqc_target(algorithm="ECDSA P-256", usage="signature", asset_type="code_signing", data_lifetime_years=15)
    assert "ML-DSA" in sig["recommended_target"] or "SLH-DSA" in sig["recommended_target"]
    assert "ML-KEM" not in sig["recommended_target"]
    assert sig["needs_migration"] is True

    aes = copilot_engine.recommend_pqc_target(algorithm="AES-256", usage="encryption", asset_type="kms", data_lifetime_years=10)
    assert aes["needs_migration"] is False

    pqc = copilot_engine.recommend_pqc_target(algorithm="ML-KEM-768", usage="key_exchange", asset_type="tls")
    assert pqc["needs_migration"] is False


def test_highs_mathematical_optimisation_and_infeasibility():
    """Manually verifiable 3-item problem confirming exact HiGHS optimality, dependencies, capacity, budget & infeasibility detection."""
    items = [
        copilot_engine.OptItem(id=1, asset_name="Core Auth Key", cost=100.0, effort_hours=40.0, risk_score=90.0, priority_tier="critical", critical=True),
        copilot_engine.OptItem(id=2, asset_name="Upstream PKI Prereq", cost=80.0, effort_hours=30.0, risk_score=55.0, priority_tier="high", critical=False),
        copilot_engine.OptItem(id=3, asset_name="Payment API Cert", cost=200.0, effort_hours=40.0, risk_score=85.0, priority_tier="critical", critical=True, depends_on_ids=[2]),
    ]

    # Case 1: Optimal minimum-cost feasible schedule requiring all 3 items with dependency 2 -> 3
    res_all = copilot_engine.optimise_with_highs(
        items,
        objective_mode="min_cost",
        horizon_months=4,
        budget_limit=400.0,
        monthly_capacity_hours=60.0,
        require_all=True,
        respect_dependencies=True,
    )
    assert res_all["solver_status"] == "optimal"
    assert res_all["summary"]["total_cost"] == 380.0
    assert res_all["summary"]["constraints_satisfied"] is True
    by_id = {s["recommendation_id"]: s for s in res_all["schedule"]}
    assert set(by_id.keys()) == {1, 2, 3}
    # Dependency rule: prerequisite item 2 strictly precedes dependent item 3
    assert by_id[2]["month"] < by_id[3]["month"]
    # Capacity rule respected per month (sum effort in each month <= 60)
    for m in range(1, 5):
        used = sum(s["effort_hours"] for s in res_all["schedule"] if s["month"] == m)
        assert used <= 60.0 + 1e-6

    # Case 2: Constrained budget ($280) with max_critical_within_budget -> can afford 2 + 3 ($280) OR just 1 ($100)
    res_budget = copilot_engine.optimise_with_highs(
        items,
        objective_mode="max_critical_within_budget",
        horizon_months=4,
        budget_limit=285.0,
        monthly_capacity_hours=60.0,
        respect_dependencies=True,
    )
    assert res_budget["solver_status"] == "optimal"
    assert res_budget["summary"]["total_cost"] <= 285.0

    # Case 3: Provably infeasible problem (mandatory critical cost $300 > budget limit $120)
    res_inf = copilot_engine.optimise_with_highs(
        items,
        objective_mode="min_cost",
        horizon_months=4,
        budget_limit=120.0,
        monthly_capacity_hours=60.0,
        must_include_critical=True,
    )
    assert res_inf["solver_status"] == "infeasible"
    assert res_inf["schedule"] == []
    assert res_inf["summary"]["constraints_satisfied"] is False
    assert any("budget conflict" in c.lower() for c in res_inf["summary"]["infeasibility_conflicts"])

    # Case 4: Minimum makespan with unconstrained budget (min_duration)
    res_dur = copilot_engine.optimise_with_highs(
        items,
        objective_mode="min_duration",
        horizon_months=6,
        monthly_capacity_hours=70.0,
        require_all=True,
        respect_dependencies=True,
    )
    assert res_dur["solver_status"] == "optimal"
    # Item 1 (40h) & Item 2 (30h) fit in Month 1 (70h total), then Item 3 (40h) completes in Month 2!
    assert res_dur["summary"]["total_months"] == 2


def test_copilot_end_to_end_discovery_to_optimise_and_budget(client, ciso: TestClient):
    """Test Phase 5->6->7 pipeline on fresh org + seeded org: explainable priorities, manual override audit, workflow, HiGHS & Budget."""
    # Fresh Healthcare org using Phase 5 onboarding + crypto discovery feeding Copilot
    client.post("/api/auth/register", json={"name": "Dr. Kavya Rao", "email": "kavya@health7.com", "password": "StrongPassword#2026"})
    client.post("/api/workspaces/initialize", json={"name": "MedSecure Health", "industry_key": "healthcare"})
    sup = client.post("/api/suppliers", json={"name": "MedPKI Vault", "tier": 1, "criticality": 5, "category": "certificate_authority"}).json()
    svc = client.post("/api/automation/onboarding/services", json={"name": "Clinical EHR Portal", "criticality": 5}).json()
    app_r = client.post(
        "/api/automation/onboarding/applications",
        json={"name": "Patient Identity API", "criticality": 5, "service_ids": [svc["id"]]},
    ).json()
    disc = client.post(
        "/api/automation/crypto-discovery/manual",
        json={"asset_name": "EHR Auth Signing Key", "asset_type": "certificate", "algorithm": "RSA-2048", "key_size": 2048, "usage": "signature", "supplier_id": sup["id"], "application_entity_id": app_r["id"]},
    ).json()
    client.post(f"/api/automation/crypto-discovery/{disc['id']}/review", json={"decision": "approve", "supplier_id": sup["id"]})

    # Copilot dashboard & recommendations reflect live approved discovery
    dash = client.get("/api/copilot/dashboard")
    assert dash.status_code == 200
    assert dash.json()["summary"]["total_crypto_assets"] >= 1
    recs = client.get("/api/copilot/recommendations").json()["items"]
    ehr_rec = next(r for r in recs if r["asset_name"] == "EHR Auth Signing Key")
    assert "ML-DSA" in ehr_rec["recommended_target"] or "SLH-DSA" in ehr_rec["recommended_target"]
    assert ehr_rec["priority_breakdown"]["factors"]
    assert ehr_rec["priority_breakdown"]["observed_risk"]
    assert ehr_rec["priority_breakdown"]["delay_consequence"]

    # Manual priority override requires justification
    bad_ovr = client.patch(f"/api/copilot/recommendations/{ehr_rec['id']}", json={"priority_override": "critical", "override_justification": "no"})
    assert bad_ovr.status_code == 422
    good_ovr = client.patch(
        f"/api/copilot/recommendations/{ehr_rec['id']}",
        json={"priority_override": "critical", "override_justification": "Hospital accreditation audit deadline requires Wave 1 priority.", "workflow_status": "in_progress", "owner": "PKI Team"},
    )
    assert good_ovr.status_code == 200
    assert good_ovr.json()["effective_priority"] == "critical"
    assert good_ovr.json()["workflow_status"] == "in_progress"

    # Seeded CISO workspace: approve recommendation, run HiGHS optimisation & save/compare Budgets
    ciso_recs = ciso.get("/api/copilot/recommendations").json()["items"]
    assert len(ciso_recs) >= 5
    first_rec = ciso_recs[0]
    appv = ciso.patch(f"/api/copilot/recommendations/{first_rec['id']}", json={"approve": True})
    assert appv.status_code == 200
    assert "Approved target plan" in appv.json()["approved_production_config"]

    opt = ciso.post(
        "/api/copilot/optimise",
        json={"name": "CISO Balanced PQC Rollout", "objective_mode": "balanced", "horizon_months": 12, "monthly_capacity_hours": 500, "budget_limit": 250000},
    )
    assert opt.status_code == 200
    assert opt.json()["solver_status"] in ("optimal", "feasible")
    assert opt.json()["summary"]["total_cost"] <= 250000.0
    assert opt.json()["mathematical_model"]["objective"]

    # Budget Simulator 10 categories + presets + save + side-by-side compare + delete
    presets = ciso.get("/api/copilot/budget/presets").json()
    assert len(presets["cost_categories"]) == 10
    s_cons = ciso.post("/api/copilot/budget/scenarios", json={"name": "Conservative Rollout", "scenario_type": "conservative", "assumptions": presets["default_assumptions"]})
    s_acc = ciso.post("/api/copilot/budget/scenarios", json={"name": "Accelerated Rollout", "scenario_type": "accelerated", "assumptions": presets["default_assumptions"]})
    assert s_cons.status_code == 201 and s_acc.status_code == 201
    cmp_r = ciso.post("/api/copilot/budget/compare", json={"scenario_ids": [s_cons.json()["id"], s_acc.json()["id"]]})
    assert cmp_r.status_code == 200
    assert cmp_r.json()["max_potential_savings"] > 0

    # AI Copilot Conversational Queries
    ai_cheapest = ciso.post("/api/ai/ask", json={"question": "What is the cheapest feasible migration plan?", "mode": "executive"})
    assert ai_cheapest.status_code == 200
    assert ai_cheapest.json()["optimisation_results"]

    ai_budget = ciso.post("/api/ai/ask", json={"question": "How much would accelerated migration cost and what happens if our budget decreases by 20%?", "mode": "analyst"})
    assert ai_budget.status_code == 200
    assert ai_budget.json()["optimisation_results"]

    assert ciso.delete(f"/api/copilot/budget/scenarios/{s_cons.json()['id']}").status_code == 200


def test_copilot_rbac_and_cross_org_isolation():
    with TestClient(app) as c_sup:
        login(c_sup, "supplier@secureid.demo")
        assert c_sup.get("/api/copilot/dashboard").status_code == 403
        assert c_sup.post("/api/copilot/optimise", json={"objective_mode": "balanced"}).status_code == 403

    # TPRM Manager cannot save budget scenarios or approve migration plans
    with TestClient(app) as c_tprm:
        login(c_tprm, "tprm@apexbank.demo")
        assert c_tprm.get("/api/copilot/dashboard").status_code == 200
        recs = c_tprm.get("/api/copilot/recommendations").json()["items"]
        assert c_tprm.patch(f"/api/copilot/recommendations/{recs[0]['id']}", json={"approve": True}).status_code == 403
        assert c_tprm.post("/api/copilot/budget/scenarios", json={"name": "Blocked Save", "scenario_type": "custom", "assumptions": {}}).status_code == 403

    # Cross-org isolation: kavya@health7.com cannot access Apex Bank recommendations or budget scenarios
    with TestClient(app) as c_apex, TestClient(app) as c_health:
        login(c_apex, "ciso@apexbank.demo")
        apex_rec_id = c_apex.get("/api/copilot/recommendations").json()["items"][0]["id"]
        apex_b = c_apex.post("/api/copilot/budget/scenarios", json={"name": "Apex Budget 7", "scenario_type": "standard", "assumptions": {}}).json()["id"]

        login_r = c_health.post("/api/auth/login", json={"email": "kavya@health7.com", "password": "StrongPassword#2026"})
        assert login_r.status_code == 200
        assert c_health.patch(f"/api/copilot/recommendations/{apex_rec_id}", json={"workflow_status": "blocked"}).status_code == 404
        assert c_health.delete(f"/api/copilot/budget/scenarios/{apex_b}").status_code == 404
