"""Unit tests for the pure scoring/planning engines."""
from datetime import date, datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.fernet import Fernet

from app.engines import attestation, confidence, crypto, discovery, finance, graph, lifetime, scheduler, scoring
from app.engines import defaults as D
from app.engines.model import AssetSnap, EdgeSnap, EvidenceSnap, NodeSnap, Snapshot, SupplierSnap

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def asset(i, sid, alg="RSA", usage="key_exchange", status="not_started", life=10, exposure="internet"):
    return AssetSnap(i, sid, f"a{i}", "tls_endpoint", alg, 2048, usage, exposure, life, crypto.is_quantum_vulnerable(alg), status)


def ev(i, sid, etype, ver="verified", days_ago=10, valid=365, scope=None, claims=False):
    issued = NOW - timedelta(days=days_ago)
    return EvidenceSnap(i, sid, etype, etype, "platform", ver, issued, issued + timedelta(days=valid), scope or ["technical"], claims)


def supplier(sid, assets=None, evidence=None, crit=4, entity=None, target=None, assessed=True, years=2, life=10):
    return SupplierSnap(sid, f"S{sid}", 1, crit, "software_vendor", "x", True, "restricted", life, years, target, assessed, NOW, NOW + timedelta(days=60), entity,
                        questionnaire_completeness=0.8, assets=assets or [], evidence=evidence or [])


def snapshot(sups, nodes, edges):
    return Snapshot(1, "Test", NOW, {s.id: s for s in sups}, nodes, edges, dict(D.RISK_WEIGHTS), dict(D.RISK_THRESHOLDS), D.merged(D.CONFIDENCE_CONFIG, {}),
                    D.merged(D.LIFETIME_SCENARIO, {}), {**D.BLAST_CONFIG, "saturation": 5.0}, dict(D.FINANCIAL_DEFAULTS), dict(D.MONITORING_SCHEDULE))


# --- crypto classification ------------------------------------------------------------
def test_classification():
    assert crypto.classify("RSA") == "quantum_vulnerable"
    assert crypto.classify("ECDHE") == "quantum_vulnerable"
    assert crypto.classify("Ed25519") == "quantum_vulnerable"
    assert crypto.classify("ML-KEM-768") == "pqc"
    assert crypto.classify("ML-DSA-65") == "pqc"
    assert crypto.classify("SLH-DSA-SHA2-128s") == "pqc"
    assert crypto.classify("X25519MLKEM768") == "hybrid"
    assert crypto.classify("AES-256-GCM") == "symmetric_ok"
    assert crypto.classify("AES-128-GCM") == "symmetric_review"
    assert "ML-KEM" in crypto.recommended_target("ECDHE", "key_exchange")
    assert "ML-DSA" in crypto.recommended_target("RSA", "signature")


# --- confidence ------------------------------------------------------------------------
def test_missing_evidence_is_unknown_not_safe():
    r = confidence.compute_confidence(supplier(1), NOW, D.CONFIDENCE_CONFIG)
    assert r.level == "unknown" and r.score <= 10


def test_self_declaration_alone_is_low_confidence():
    s = supplier(1, evidence=[ev(1, 1, "self_declaration", "unverified", scope=["migration_plan"])])
    r = confidence.compute_confidence(s, NOW, D.CONFIDENCE_CONFIG)
    assert r.level == "low"
    assert "migration_plan" in r.missing_scope  # weak declarations do not count as coverage


def test_independent_verified_evidence_is_high_confidence():
    s = supplier(1, assets=[asset(1, 1, "ML-KEM-768")], evidence=[ev(1, 1, "independent_audit", scope=["inventory", "technical", "migration_plan", "attestation"]), ev(2, 1, "technical_scan")])
    r = confidence.compute_confidence(s, NOW, D.CONFIDENCE_CONFIG)
    assert r.level == "high" and r.score >= 80


def test_expired_evidence_contributes_nothing():
    s = supplier(1, evidence=[ev(1, 1, "technical_scan", days_ago=400, valid=365)])
    r = confidence.compute_confidence(s, NOW, D.CONFIDENCE_CONFIG)
    assert r.expired_count == 1 and r.contributions[0].strength == 0 and r.level == "unknown"


def test_contradiction_auto_detected_and_penalised():
    base = [ev(1, 1, "technical_scan"), ev(2, 1, "cryptographic_inventory", scope=["inventory"])]
    clean = supplier(1, assets=[asset(1, 1)], evidence=base)
    contra = supplier(1, assets=[asset(1, 1)], evidence=base + [EvidenceSnap(3, 1, "self_declaration", "decl", "supplier", "unverified", NOW, NOW + timedelta(days=365), ["migration_plan"], True)])
    a = confidence.compute_confidence(clean, NOW, D.CONFIDENCE_CONFIG)
    b = confidence.compute_confidence(contra, NOW, D.CONFIDENCE_CONFIG)
    assert b.contradiction_count == 1 and b.score < a.score


# --- Mosca -----------------------------------------------------------------------------
def test_mosca_inequality():
    s = supplier(1, assets=[asset(1, 1, life=12)], years=3)
    r = lifetime.assess_supplier(s, 10, D.LIFETIME_SCENARIO["urgency_bands"])
    assert r.margin == 5 and r.urgency == "critical"  # 3 + 12 - 10 = 5 > 3
    s2 = supplier(2, assets=[asset(2, 2, life=2)], years=1)
    r2 = lifetime.assess_supplier(s2, 10, D.LIFETIME_SCENARIO["urgency_bands"])
    assert r2.margin == -7 and r2.urgency == "low"
    s3 = supplier(3, assets=[asset(3, 3, "ML-KEM-768", life=30)], years=3)
    assert lifetime.assess_supplier(s3, 10, D.LIFETIME_SCENARIO["urgency_bands"]).urgency_factor == 0  # migrated / PQC data is not urgent


# --- graph / blast radius -----------------------------------------------------------------
def _graph():
    nodes = {1: NodeSnap(1, "Lib", "software_vendor", 4, 1), 2: NodeSnap(2, "IdP", "identity_provider", 5, 2), 3: NodeSnap(3, "App", "application", 5, None),
             4: NodeSnap(4, "Svc", "business_service", 5, None), 5: NodeSnap(5, "App2", "application", 3, None)}
    edges = [EdgeSnap(1, 1, 2, "supplies", 0.8, False, 5), EdgeSnap(2, 2, 3, "authenticates_through", 0.9, False, 5), EdgeSnap(3, 3, 4, "depends_on", 1.0, False, 5),
             EdgeSnap(4, 1, 5, "supplies", 0.5, True, 3)]
    return graph.Graph(nodes, edges)


def test_blast_radius_traversal_and_spof():
    g = _graph()
    st = g.best_strengths(1)
    assert abs(st[4] - 0.8 * 0.9 * 1.0) < 1e-9
    b = graph.blast_radius(g, 1, 1.0, {**D.BLAST_CONFIG, "saturation": 5.0})
    assert set(b.affected_services) == {4} and set(b.affected_applications) == {3, 5}
    assert 3 in b.spof_for and 5 not in b.spof_for  # redundant edge -> not a SPOF
    zero = graph.blast_radius(g, 1, 0.0, {**D.BLAST_CONFIG, "saturation": 5.0})
    assert zero.score == 0 and zero.structural_factor == b.structural_factor
    assert g.upstream(4) == {3: 1, 2: 2, 1: 3}
    assert graph.shared_dependencies(g) == []  # one supplier consumer + one app is not concentration
    g2 = graph.Graph({**g.nodes, 6: NodeSnap(6, "Pay", "payment_gateway", 5, 3)}, g.edges + [EdgeSnap(5, 1, 6, "supplies", 0.7, False, 5)])
    shared = graph.shared_dependencies(g2)
    assert shared and shared[0]["node_id"] == 1 and shared[0]["supplier_consumers"] == 2


def test_risk_scores_bounded_and_unknown_not_safe():
    g = _graph()
    unknown = supplier(1, crit=4, entity=1)
    verified = supplier(2, crit=5, entity=2, assets=[asset(9, 2, "ML-KEM-768")], evidence=[ev(1, 2, "independent_audit", scope=["inventory", "technical", "migration_plan", "attestation"])])
    snap = snapshot([unknown, verified], g.nodes, g.edges)
    scores = scoring.score_all(snap)
    for sc in scores.values():
        assert 0 <= sc.risk_score <= 100
        assert abs(sum(f["contribution"] for f in sc.factors) - sc.risk_score) < 0.5
    assert scores[1].risk_score > scores[2].risk_score
    assert scores[2].status == "verified_ready"
    assert scores[1].confidence.level == "unknown"
    # weights are configurable and normalised
    snap.risk_weights = {k: (1.0 if k == "business_criticality" else 0.0) for k in D.RISK_WEIGHTS}
    assert scoring.score_all(snap)[2].risk_score == 100.0


# --- finance --------------------------------------------------------------------------------
def test_financial_calculator_no_double_counting():
    r = finance.calculate({}, 100, 1000, 80)
    for s in r["scenarios"].values():
        assert s["total"] == sum(s["breakdown"].values()) or abs(s["total"] - sum(s["breakdown"].values())) <= 9
    p = r["scenarios"]["planned"]["breakdown"]
    assert p["engineering"] == 1000 * 14 * 140
    assert p["assessment"] == 100 * 24 * 160
    assert r["scenarios"]["planned"]["total"] < r["scenarios"]["reactive"]["total"] < r["scenarios"]["delayed"]["total"]
    custom = finance.calculate({"engineering_hourly_cost": 0, "technology_upgrade_cost_per_supplier": 0}, 100, 1000, 80)
    assert custom["scenarios"]["planned"]["breakdown"]["engineering"] == 0


# --- scheduler ------------------------------------------------------------------------------
def test_scheduler_respects_dependencies_and_capacity():
    nodes = {10: NodeSnap(10, "Lib", "software_vendor", 4, 1), 20: NodeSnap(20, "IdP", "identity_provider", 5, 2), 30: NodeSnap(30, "App", "application", 5, None)}
    edges = [EdgeSnap(1, 10, 20, "supplies", 0.8, False, 5), EdgeSnap(2, 20, 30, "authenticates_through", 0.9, False, 5)]
    lib = supplier(1, crit=4, entity=10, assets=[asset(i, 1) for i in range(1, 6)])
    idp = supplier(2, crit=5, entity=20, assets=[asset(i, 2) for i in range(6, 16)], target=date(2027, 1, 31))
    others = [supplier(k, crit=3, assets=[asset(100 * k + j, k) for j in range(4)]) for k in range(3, 9)]
    snap = snapshot([lib, idp] + others, nodes, edges)
    scores = scoring.score_all(snap)
    params = {"horizon_months": 8, "monthly_capacity_hours": 400, "maintenance_freeze_months": [], "time_limit_s": 10}
    res = scheduler.plan(snap, scores, params)
    pk = {p["key"]: p for p in res["packages"]}
    assert "S1-key_establishment" in pk["S2-key_establishment"]["depends_on"]
    assert pk["S2-key_establishment"]["month"] > pk["S1-key_establishment"]["month"]
    for m in res["monthly"]:
        assert m["milp_effort"] <= m["capacity"] + 1e-6
    assert res["milp"]["risk_exposure_months"] <= res["fcfs"]["risk_exposure_months"] + 1e-6
    assert "HiGHS" in res["solver"]


# --- attestations ----------------------------------------------------------------------------
def test_ml_dsa_attestation_sign_verify_and_selective_disclosure():
    f = Fernet(Fernet.generate_key())
    pub, enc, _ = attestation.generate_keypair(f)
    payload, salted = attestation.build_payload({"scope": "test", "expires_at": (NOW + timedelta(days=30)).isoformat()}, {"pqc_ready": True, "secret_host": "10.0.0.1"})
    sig = attestation.sign(payload, enc, f)
    pj = attestation.canonical(payload).decode()
    disclosed = {"pqc_ready": salted["pqc_ready"]}
    ok = attestation.verify(pj, sig, pub, disclosed, now=NOW)
    assert ok["valid"] and ok["signature_valid"] and ok["claims_verified"] == {"pqc_ready": True}
    assert "10.0.0.1" not in pj  # undisclosed claim values never appear in the signed payload (only salted digests)
    forged = attestation.verify(pj, sig, pub, {"pqc_ready": {"value": False, "salt": salted["pqc_ready"]["salt"]}}, now=NOW)
    assert not forged["valid"]
    tampered = attestation.verify(pj.replace("test", "tost"), sig, pub, disclosed, now=NOW)
    assert not tampered["signature_valid"]
    assert attestation.verify(pj, sig, pub, disclosed, now=NOW + timedelta(days=60))["expired"]


# --- discovery ------------------------------------------------------------------------------
def test_discovery_text_cert_and_cbom():
    found = discovery.scan_text("app.py", "key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\nkem = 'X25519MLKEM768'\n")
    algs = {f["algorithm"] for f in found}
    assert "RSA" in algs and "ML-KEM-768" in algs
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "demo.example")])
    cert = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(NOW - timedelta(days=1)).not_valid_after(NOW + timedelta(days=90)).sign(key, hashes.SHA256())
    parsed = discovery.parse_certificate(cert.public_bytes(Encoding.PEM), "c.pem")
    assert parsed[0]["algorithm"] == "ECDSA" and parsed[0]["quantum_vulnerable"]
    rk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert2 = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(rk.public_key()).serial_number(2).not_valid_before(NOW).not_valid_after(NOW + timedelta(days=9)).sign(rk, hashes.SHA256())
    assert discovery.parse_certificate(cert2.public_bytes(Encoding.DER), "c.der")[0]["key_size"] == 2048
    cbom = b'{"bomFormat":"CycloneDX","specVersion":"1.6","components":[{"type":"cryptographic-asset","name":"RSA-2048","bom-ref":"rsa1","cryptoProperties":{"assetType":"algorithm","algorithmProperties":{"primitive":"signature"}}},{"type":"cryptographic-asset","name":"ML-KEM-768","cryptoProperties":{"assetType":"algorithm","algorithmProperties":{"primitive":"kem"}}}]}'
    items = discovery.parse_cbom(cbom)
    assert len(items) == 2 and items[0]["quantum_vulnerable"] and not items[1]["quantum_vulnerable"] and items[1]["usage"] == "key_exchange"
