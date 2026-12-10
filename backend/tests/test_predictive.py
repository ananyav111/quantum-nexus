"""Phase 6 tests: Early Warning System, Risk Propagation, Predictive Data-Sufficiency, What-If Extensions, Digital Twin, AI & Isolation."""
from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient

from app.engines import defaults as D
from app.engines import predictive as predictive_engine
from app.engines import scoring
from app.engines.model import AssetSnap, EdgeSnap, NodeSnap, Snapshot, SupplierSnap
from app.main import app
from tests.conftest import login


def test_propagation_cycle_safety_and_non_double_counting():
    """Verify cyclic dependencies terminate cleanly and diamond graphs take max simple path rather than summing."""
    now = dt.datetime.now(dt.timezone.utc)
    s1 = SupplierSnap(
        id=1, name="Root CA", tier=1, criticality=5, category="certificate_authority",
        industry="Technology", internet_exposed=True, data_sensitivity="confidential",
        data_lifetime_years=15, migration_years_estimate=2, migration_target_date=None,
        assessed=True, last_assessed_at=now, next_assessment_at=now + dt.timedelta(days=180), entity_id=10,
        assets=[AssetSnap(id=1, supplier_id=1, name="CA Root", asset_type="certificate", algorithm="RSA-2048", key_size=2048, usage="signature", exposure="public", data_lifetime_years=15, quantum_vulnerable=True, migration_status="not_started")],
    )
    snap = Snapshot(
        organisation_id=999,
        organisation_name="Cycle & Diamond Test",
        now=now,
        suppliers={1: s1},
        nodes={
            10: NodeSnap(id=10, name="Root CA", entity_type="supplier", criticality=5, supplier_id=1),
            20: NodeSnap(id=20, name="Path A App", entity_type="application", criticality=4, supplier_id=None),
            21: NodeSnap(id=21, name="Path B App", entity_type="application", criticality=4, supplier_id=None),
            30: NodeSnap(id=30, name="Core Checkout Service", entity_type="business_service", criticality=5, supplier_id=None),
        },
        edges=[
            # Diamond: 10 -> 20 -> 30 and 10 -> 21 -> 30
            EdgeSnap(id=1, source=10, target=20, relationship_type="supports", strength=1.0, redundant=False, criticality=4),
            EdgeSnap(id=2, source=10, target=21, relationship_type="supports", strength=1.0, redundant=False, criticality=4),
            EdgeSnap(id=3, source=20, target=30, relationship_type="supports", strength=1.0, redundant=False, criticality=5),
            EdgeSnap(id=4, source=21, target=30, relationship_type="supports", strength=1.0, redundant=False, criticality=5),
            # Cycle: 20 -> 21 -> 20 and 30 -> 10
            EdgeSnap(id=5, source=20, target=21, relationship_type="depends_on", strength=0.9, redundant=False, criticality=3),
            EdgeSnap(id=6, source=21, target=20, relationship_type="depends_on", strength=0.9, redundant=False, criticality=3),
            EdgeSnap(id=7, source=30, target=10, relationship_type="depends_on", strength=0.9, redundant=False, criticality=3),
        ],
        risk_weights=dict(D.RISK_WEIGHTS),
        risk_thresholds=dict(D.RISK_THRESHOLDS),
        confidence_config=dict(D.CONFIDENCE_CONFIG),
        lifetime_scenario=dict(D.LIFETIME_SCENARIO),
        blast_config={**D.BLAST_CONFIG, "saturation": 5.0},
        financial_defaults=dict(D.FINANCIAL_DEFAULTS),
        monitoring_schedule=dict(D.MONITORING_SCHEDULE),
    )
    scores = scoring.score_all(snap)
    res = predictive_engine.propagate_risk(snap, scores, attenuation=0.72)
    nodes = {n["node_id"]: n for n in res["nodes"]}

    svc = nodes[30]
    root = nodes[10]
    assert svc["direct_risk"] == 0.0
    # Indirect risk from Root CA (10 -> 20/21 -> 30) should be Root_risk * 0.72^2, NOT summed twice!
    expected_single_path = round(root["direct_risk"] * (0.72 ** 2), 1)
    assert abs(svc["indirect_risk"] - expected_single_path) <= 0.2
    assert len([p for p in svc["propagated_from"] if p["source_id"] == 10]) == 1


def test_predictive_data_sufficiency_guard_for_fresh_org(client):
    """Fresh workspace without >= 3 historical RiskSnapshots must refuse fabricated trends and explain missing data."""
    reg = client.post(
        "/api/auth/register",
        json={"name": "Priya Nair", "email": "priya@aero6.com", "password": "StrongPassword#2026"},
    )
    assert reg.status_code == 201
    init = client.post(
        "/api/workspaces/initialize",
        json={"name": "AeroDef Dynamics", "industry_key": "aerospace_defence", "region": "India"},
    )
    assert init.status_code == 201

    f = client.get("/api/predictive/forecast?horizon_months=6")
    assert f.status_code == 200
    data = f.json()
    assert data["sufficient_data"] is False
    assert "projected_point" not in data
    assert data["confidence_level"] == "low"
    assert ">= 3" in data["required_data"].lower() or "historical" in data["summary"].lower()

    # Onboarding + Discovery feeds live Digital Twin accurately
    svc = client.post(
        "/api/automation/onboarding/services",
        json={"name": "Telemetry Ground Control", "criticality": 5},
    )
    assert svc.status_code == 201
    app_r = client.post(
        "/api/automation/onboarding/applications",
        json={"name": "Satellite Command Bus", "criticality": 5, "deployment_environment": "on-prem", "data_sensitivity": "restricted", "service_ids": [svc.json()["id"]]},
    )
    assert app_r.status_code == 201
    sup_r = client.post(
        "/api/suppliers",
        json={"name": "AeroHSM Corp", "tier": 1, "criticality": 5, "category": "certificate_authority"},
    )
    assert sup_r.status_code == 201
    sup_id = sup_r.json()["id"]
    disc = client.post(
        "/api/automation/crypto-discovery/manual",
        json={
            "asset_name": "CmdLink TLS Cert",
            "asset_type": "certificate",
            "algorithm": "RSA-2048",
            "key_size": 2048,
            "supplier_id": sup_id,
            "application_entity_id": app_r.json()["id"],
        },
    )
    assert disc.status_code == 201
    app_disc = client.post(f"/api/automation/crypto-discovery/{disc.json()['id']}/review", json={"decision": "approve", "supplier_id": sup_id})
    assert app_disc.status_code == 200

    # Early Warning evaluation detects critical app vulnerable crypto & missing evidence
    ew = client.post("/api/predictive/alerts/evaluate")
    assert ew.status_code == 200
    cats = {a["category"] for a in ew.json()["alerts"]}
    assert "critical_app_vuln_crypto" in cats
    assert "app_missing_evidence" in cats

    # Digital Twin mirrors live onboarding services, apps, and algorithms
    twin = client.get("/api/predictive/digital-twin")
    assert twin.status_code == 200
    td = twin.json()
    assert td["organisation"] == "AeroDef Dynamics"
    assert td["summary"]["services_total"] >= 1
    assert td["summary"]["applications_total"] >= 1
    assert any(a["algorithm"] == "RSA-2048" for a in td["algorithms"])


def test_early_warnings_forecast_whatif_and_twin_on_seeded_org(ciso: TestClient):
    """Test all Phase 6 endpoints against the multi-snapshot seeded workspace without mutating operational records."""
    # 1. Early Warning evaluation, deduplication, and workflow state transitions
    eval_r = ciso.post("/api/predictive/alerts/evaluate")
    assert eval_r.status_code == 200
    alerts = eval_r.json()["alerts"]
    assert len(alerts) >= 4
    first_id = alerts[0]["id"]

    # Patch first alert to acknowledged
    patch_r = ciso.patch(
        f"/api/predictive/alerts/{first_id}",
        json={"status": "acknowledged", "reviewer_notes": "Assigned to PKI engineering lead"},
    )
    assert patch_r.status_code == 200
    assert patch_r.json()["status"] == "acknowledged"

    # Re-evaluate must deduplicate and preserve human 'acknowledged' status
    eval2 = ciso.post("/api/predictive/alerts/evaluate")
    assert eval2.status_code == 200
    assert len(eval2.json()["alerts"]) == len(alerts)
    preserved = [a for a in eval2.json()["alerts"] if a["id"] == first_id][0]
    assert preserved["status"] == "acknowledged"

    # 2. Predictive Forecast with >= 3 historical snapshots
    f_run = ciso.post("/api/predictive/forecast", json={"horizon_months": 12})
    assert f_run.status_code == 200
    fd = f_run.json()
    assert fd["sufficient_data"] is True
    assert fd["horizon_months"] == 12
    assert len(fd["forecasts"]) == 7
    assert "projected_point" in fd

    hist = ciso.get("/api/predictive/forecast/history")
    assert hist.status_code == 200
    assert len(hist.json()) >= 1

    # 3. Extended What-If Scenarios (non-persistent) + Save/Rename/Delete
    sups = ciso.get("/api/suppliers").json()["items"]
    target_sup = sups[0]
    baseline_risk_before = target_sup["risk_score"]

    sim_run = ciso.post(
        "/api/predictive/simulations/run",
        json={
            "changes": [
                {"type": "mark_rsa_for_migration", "supplier_id": target_sup["id"]},
                {"type": "budget_increase", "percent": 35},
            ]
        },
    )
    assert sim_run.status_code == 200
    assert sim_run.json()["is_simulated"] is True
    assert sim_run.json()["simulated"]["avg_risk"] <= sim_run.json()["baseline"]["avg_risk"]

    # Live supplier score MUST remain untouched after simulation
    sups_after = ciso.get("/api/suppliers").json()["items"]
    sup_after = [s for s in sups_after if s["id"] == target_sup["id"]][0]
    assert sup_after["risk_score"] == baseline_risk_before

    # Save -> Rename -> Compare in Digital Twin -> Delete
    save_r = ciso.post(
        "/api/predictive/simulations",
        json={
            "name": "Migrate Critical Suppliers First +30% Budget",
            "description": "Prioritise tier-1 critical vendors with expanded engineering hours",
            "changes": [
                {"type": "migrate_critical_first"},
                {"type": "budget_increase", "percent": 30},
            ],
        },
    )
    assert save_r.status_code == 201
    sim_id = save_r.json()["id"]

    twin_cmp = ciso.get(f"/api/predictive/digital-twin?scenario_id={sim_id}")
    assert twin_cmp.status_code == 200
    overlay = twin_cmp.json()["simulation_overlay"]
    assert overlay is not None
    assert overlay["is_simulated"] is True
    assert overlay["scenario_id"] == sim_id

    ren = ciso.patch(f"/api/predictive/simulations/{sim_id}", json={"name": "Q3 Priority Migration Plan"})
    assert ren.status_code == 200
    assert ren.json()["name"] == "Q3 Priority Migration Plan"

    del_r = ciso.delete(f"/api/predictive/simulations/{sim_id}")
    assert del_r.status_code == 200

    # 4. Propagation API with severity & entity filters
    prop = ciso.get("/api/predictive/propagation?max_depth=5&attenuation=0.72")
    assert prop.status_code == 200
    assert len(prop.json()["nodes"]) >= 3

    # 5. Phase 6 AI Assistant integration (predictions + facts + assumptions + recommendations)
    ai_fut = ciso.post("/api/ai/ask", json={"question": "Which risks are likely to become critical in the next 6 months?", "mode": "analyst"})
    assert ai_fut.status_code == 200
    assert ai_fut.json()["predictions"]

    ai_prop = ciso.post("/api/ai/ask", json={"question": "Which supplier creates the largest dependency risk?", "mode": "executive"})
    assert ai_prop.status_code == 200
    assert ai_prop.json()["facts"]


def test_predictive_rbac_and_cross_org_isolation():
    """Verify supplier_user is blocked (403), CIO cannot mutate alerts (403), and cross-org access is blocked (404)."""
    with TestClient(app) as c_sup:
        login(c_sup, "supplier@secureid.demo")
        assert c_sup.get("/api/predictive/alerts").status_code == 403
        assert c_sup.get("/api/predictive/digital-twin").status_code == 403
        assert c_sup.get("/api/predictive/forecast").status_code == 403

    with TestClient(app) as c_cio:
        login(c_cio, "cio@apexbank.demo")
        assert c_cio.get("/api/predictive/alerts").status_code == 200
        assert c_cio.post("/api/predictive/alerts/evaluate").status_code == 403

    # Create scenario in Org 1 and verify Org 2 user ('priya@aero6.com' created above) cannot access/modify it
    with TestClient(app) as c1, TestClient(app) as c2:
        login(c1, "ciso@apexbank.demo")
        alerts1 = c1.get("/api/predictive/alerts").json()["alerts"]
        sim1 = c1.post(
            "/api/predictive/simulations",
            json={"name": "Apex Secret Sim", "changes": [{"type": "budget_increase", "percent": 20}]},
        ).json()

        r2 = c2.post("/api/auth/login", json={"email": "priya@aero6.com", "password": "StrongPassword#2026"})
        assert r2.status_code == 200
        if alerts1:
            assert c2.patch(f"/api/predictive/alerts/{alerts1[0]['id']}", json={"status": "resolved"}).status_code == 404
        assert c2.patch(f"/api/predictive/simulations/{sim1['id']}", json={"name": "Stolen"}).status_code == 404
        assert c2.delete(f"/api/predictive/simulations/{sim1['id']}").status_code == 404
