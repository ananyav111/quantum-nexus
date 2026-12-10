"""Seed the synthetic demonstration ecosystem (Apex National Bank + a second workspace).

Usage:  python -m app.seed            # reset all data and seed
All generated records are flagged is_demo=True and labelled as demonstration data in the UI/reports.
Randomness is seeded (deterministic) so the demo is reproducible.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import seed_data as SD
from .database import Base, SessionLocal, get_engine
from .engines.crypto import is_quantum_vulnerable, recommended_target
from .models import (
    Assessment,
    CompatibilityTest,
    CryptographicAsset,
    Dependency,
    Entity,
    Evidence,
    FinancialScenario,
    Invitation,
    MarketEntry,
    MonitoringEvent,
    Organisation,
    OrgSettings,
    RiskSnapshot,
    Supplier,
    User,
    UserOrgAccess,
)
from .security import hash_password, hash_token
from .services import pipeline
from .services.attest import create_attestation
from .services.migration import generate_plan

NOW = datetime.now(timezone.utc)
PQC_TEMPLATES = [
    ("tls_endpoint", "X25519MLKEM768", 768, "key_exchange"),
    ("key_encapsulation", "ML-KEM-768", 768, "key_exchange"),
    ("token_signing", "ML-DSA-65", None, "signature"),
    ("firmware_signing", "SLH-DSA-SHA2-128s", None, "signature"),
]

EVIDENCE_SCOPE = {
    "independent_audit": ["inventory", "technical", "migration_plan", "attestation"],
    "technical_scan": ["technical"],
    "cryptographic_inventory": ["inventory"],
    "certificate_inspection": ["technical"],
    "signed_migration_report": ["migration_plan", "attestation"],
    "self_declaration": ["migration_plan"],
    "compatibility_test": ["technical"],
}

EVIDENCE_TITLES = {
    "independent_audit": "Independent PQC readiness audit (demo)",
    "technical_scan": "Authorised external TLS/crypto scan (simulated demo result)",
    "cryptographic_inventory": "Cryptographic Bill of Materials (CBOM)",
    "certificate_inspection": "Certificate chain inspection (simulated demo result)",
    "signed_migration_report": "Signed PQC migration progress report",
    "self_declaration": "Supplier PQC readiness self-declaration",
    "compatibility_test": "PQC compatibility test report (simulated demo result)",
}

# (type, verification, issued_days_ago, valid_days, claims_pqc_ready)
PROFILE_EVIDENCE = {
    "verified": [("independent_audit", "verified", 45, 365, True), ("technical_scan", "verified", 20, 180, False), ("cryptographic_inventory", "verified", 30, 365, False), ("self_declaration", "unverified", 30, 365, True)],
    "in_progress": [("technical_scan", "verified", 75, 180, False), ("cryptographic_inventory", "verified", 90, 365, False), ("signed_migration_report", "pending", 60, 365, False), ("self_declaration", "unverified", 90, 365, False)],
    "cryptolib": [("technical_scan", "verified", 40, 180, False), ("cryptographic_inventory", "verified", 40, 365, False), ("compatibility_test", "verified", 30, 180, False), ("self_declaration", "unverified", 60, 365, False)],
    "nettrust": [("independent_audit", "verified", 120, 365, False), ("cryptographic_inventory", "verified", 120, 365, False), ("self_declaration", "unverified", 100, 365, False)],
    "secureid": [("self_declaration", "unverified", 30, 365, True), ("technical_scan", "verified", 430, 370, False), ("cryptographic_inventory", "unverified", 200, 365, False)],
    "classical_med": [("cryptographic_inventory", "verified", 150, 365, False), ("certificate_inspection", "verified", 120, 180, False), ("self_declaration", "unverified", 150, 365, False)],
    "classical_low": [("self_declaration", "unverified", 200, 365, False), ("certificate_inspection", "pending", 180, 180, False)],
    "incomplete": [("self_declaration", "unverified", 250, 365, False)],
    "stale": [("self_declaration", "unverified", 420, 365, False), ("technical_scan", "verified", 500, 365, False)],
}


def reset(db: Session) -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    db.commit()
    pipeline._cache.clear()


def _days(n: float) -> timedelta:
    return timedelta(days=n)


def _asset_status(profile: str, rng: random.Random, vulnerable: bool) -> str:
    if not vulnerable:
        return "not_applicable"
    r = rng.random()
    if profile == "verified":
        return "verified" if r < 0.8 else "migrated"
    if profile in ("in_progress", "cryptolib"):
        return "migrated" if r < 0.3 else "in_progress" if r < 0.55 else "not_started"
    if profile == "nettrust":
        return "in_progress" if r < 0.3 else "not_started"
    return "not_started"


def make_assets(db: Session, org: Organisation, sup: Supplier, profile: str, count: int, rng: random.Random) -> None:
    templates = SD.ASSET_TEMPLATES.get(sup.category, SD.ASSET_TEMPLATES["default"])
    pqc_share = {"verified": 0.4, "cryptolib": 0.3, "nettrust": 0.12, "in_progress": 0.1}.get(profile, 0.0)
    if sup.name == "SecureID Systems":
        templates = SD.ASSET_TEMPLATES["identity_provider"]
    for i in range(count):
        if rng.random() < pqc_share:
            t = rng.choice(PQC_TEMPLATES)
        else:
            t = templates[i % len(templates)] if i < len(templates) else rng.choice(templates)
        atype, alg, size, usage = t
        vuln = is_quantum_vulnerable(alg)
        exposure = "internet" if (sup.internet_exposed and atype in ("tls_endpoint", "api_gateway", "certificate", "mfa_channel", "token_signing", "saml_signing") and rng.random() < 0.8) else "internal"
        lifetime = sup.data_lifetime_years
        if atype in ("root_ca",):
            lifetime = max(lifetime, 20)
        elif usage == "signature":
            lifetime = max(2, round(lifetime * rng.uniform(0.3, 0.8), 1))
        else:
            lifetime = max(1, round(lifetime * rng.uniform(0.7, 1.1), 1))
        status = _asset_status(profile, rng, vuln)
        cert_exp = None
        if atype in ("certificate", "issuing_ca", "ocsp_signing", "tls_endpoint"):
            cert_exp = NOW + _days(rng.randint(-20, 420))
        if atype == "root_ca":
            cert_exp = NOW + _days(365 * 12)
        src = rng.choice(["cbom_import_demo", "simulated_scan_demo", "supplier_declared_demo"]) if profile not in ("incomplete", "classical_low") else "supplier_declared_demo"
        db.add(
            CryptographicAsset(
                organisation_id=org.id,
                supplier_id=sup.id,
                asset_name=f"{sup.name.split()[0]}-{atype.replace('_', '-')}-{i + 1:03d}",
                asset_type=atype,
                algorithm=alg,
                key_size=size,
                usage=usage,
                location=f"{sup.name.split()[0].lower()}.{rng.choice(['eu-west', 'us-east', 'ap-south', 'dc1', 'dc2'])}.demo/{atype}",
                exposure=exposure,
                data_lifetime_years=lifetime,
                quantum_vulnerable=vuln,
                discovery_source=src,
                verification_status="verified" if src != "supplier_declared_demo" and profile not in ("secureid",) else "unverified",
                cert_expires_at=cert_exp,
                migration_status=status,
                target_algorithm=recommended_target(alg, usage),
                discovered_at=NOW - _days(rng.randint(20, 400)),
                is_demo=True,
            )
        )


def make_evidence(db: Session, org: Organisation, sup: Supplier, profile: str, rng: random.Random) -> None:
    for etype, ver, ago, valid, claims in PROFILE_EVIDENCE[profile]:
        jitter = rng.randint(-8, 8)
        issued = NOW - _days(max(1, ago + jitter))
        db.add(
            Evidence(
                organisation_id=org.id,
                supplier_id=sup.id,
                evidence_type=etype,
                title=EVIDENCE_TITLES[etype],
                source="independent" if etype in ("independent_audit",) else "platform" if etype in ("technical_scan", "certificate_inspection", "compatibility_test") else "supplier",
                verification_status=ver,
                issued_at=issued,
                expires_at=issued + _days(valid),
                scope=EVIDENCE_SCOPE[etype],
                claims_pqc_ready=claims,
                file_name=None,
                notes="Demonstration evidence record — no real file or real assessment.",
                is_demo=True,
            )
        )


def make_assessment(db: Session, org: Organisation, sup: Supplier, profile: str, rng: random.Random) -> None:
    completeness = {"verified": 1.0, "in_progress": 0.9, "cryptolib": 0.95, "nettrust": 0.9, "secureid": 0.7, "classical_med": 0.8, "classical_low": 0.6, "incomplete": 0.4, "stale": 0.5}[profile]
    claims_ready = any(c for (_t, _v, _a, _d, c) in PROFILE_EVIDENCE[profile] if _t == "self_declaration")
    answers = {
        "has_crypto_inventory": "yes_complete" if profile in ("verified", "cryptolib") else "yes_partial" if profile not in ("incomplete", "stale") else "no",
        "pqc_roadmap": "yes_approved" if profile in ("verified", "in_progress", "cryptolib", "nettrust") else "draft" if profile != "incomplete" else "no",
        "hybrid_tls_supported": "yes_all" if profile == "verified" else "yes_some" if profile in ("in_progress", "cryptolib") else "planned",
        "data_retention_years": sup.data_lifetime_years,
        "target_date": sup.migration_target_date.isoformat() if sup.migration_target_date else None,
        "pqc_ready_claim": "yes" if claims_ready else "no",
    }
    db.add(
        Assessment(
            organisation_id=org.id,
            supplier_id=sup.id,
            answers=answers,
            status="submitted",
            completeness=round(min(1.0, completeness + rng.uniform(-0.05, 0.05)), 2),
            submitted_at=sup.last_assessed_at,
        )
    )


def add_supplier_entity(db: Session, org: Organisation, sup: Supplier) -> Entity:
    etype = {"cloud_provider": "cloud_provider", "identity_provider": "identity_provider", "certificate_authority": "certificate_authority",
             "payment_gateway": "payment_gateway", "data_centre": "data_centre", "software_vendor": "software_vendor"}.get(sup.category, "supplier")
    e = Entity(organisation_id=org.id, name=sup.name, entity_type=etype, supplier_id=sup.id, criticality=sup.criticality, description=sup.description, is_demo=True)
    db.add(e)
    db.flush()
    return e


def seed_apex(db: Session) -> Organisation:
    rng = random.Random(20260303)
    org = Organisation(name="Apex National Bank", industry="Banking & Financial Services", industry_key="banking_finance", region="Multi-region", criticality="critical_infrastructure", is_demo=True)
    db.add(org)
    db.flush()
    db.add(OrgSettings(organisation_id=org.id, risk_weights={}, confidence_config={}, lifetime_scenario={}, monitoring_schedule={}, financial_defaults={}, blast_config={}))

    # Internal graph -----------------------------------------------------------
    ents: dict[str, Entity] = {}
    org_node = Entity(organisation_id=org.id, name="Apex National Bank", entity_type="organisation", criticality=5, is_demo=True)
    db.add(org_node)
    for name, crit in SD.BUSINESS_SERVICES:
        ents[name] = Entity(organisation_id=org.id, name=name, entity_type="business_service", criticality=crit, is_demo=True)
        db.add(ents[name])
    for name, crit, _ in SD.APPLICATIONS:
        ents[name] = Entity(organisation_id=org.id, name=name, entity_type="application", criticality=crit, is_demo=True)
        db.add(ents[name])
    for name, crit, _ in SD.INFRASTRUCTURE:
        ents[name] = Entity(organisation_id=org.id, name=name, entity_type="infrastructure", criticality=crit, is_demo=True)
        db.add(ents[name])
    db.flush()

    def edge(src: Entity, tgt: Entity, rel: str, strength: float, redundant: bool = False, crit: int | None = None):
        db.add(Dependency(organisation_id=org.id, source_entity_id=src.id, target_entity_id=tgt.id, relationship_type=rel, strength=strength,
                          redundant=redundant, criticality=crit or tgt.criticality, evidence_reference="demo-architecture-register", is_demo=True))

    for name, _crit in SD.BUSINESS_SERVICES:
        edge(ents[name], org_node, "depends_on", 1.0)
    for name, _crit, services in SD.APPLICATIONS:
        for svc in services:
            edge(ents[name], ents[svc], "depends_on", 0.9 if services.index(svc) == 0 else 0.7)
    for name, _crit, apps in SD.INFRASTRUCTURE:
        for app in apps:
            edge(ents[name], ents[app], "hosts" if name != "HSM Cluster" else "provides_infrastructure_to", 0.85)

    # Named suppliers -----------------------------------------------------------
    sups: dict[str, Supplier] = {}
    sup_ent: dict[str, Entity] = {}
    profiles: dict[int, str] = {}
    for spec in SD.NAMED_SUPPLIERS:
        last = NOW - _days(rng.randint(20, 70))
        nxt = last + _days(90)
        if spec["profile"] == "stale":
            last = NOW - _days(300)
            nxt = NOW - _days(30)
        s = Supplier(
            organisation_id=org.id, name=spec["name"], industry=spec["industry"], category=spec["category"], tier=spec["tier"], criticality=spec["criticality"],
            description=spec["description"], country=spec["country"], contact_email=f"pqc-office@{spec['name'].split()[0].lower()}.demo",
            internet_exposed=spec["internet_exposed"], data_sensitivity=spec["data_sensitivity"], data_lifetime_years=spec["data_lifetime_years"],
            migration_years_estimate=spec["migration_years_estimate"], migration_target_date=date.fromisoformat(spec["target"]) if spec["target"] else None,
            assessed=True, last_assessed_at=last, next_assessment_at=nxt, authorised_scan_targets=[], is_demo=True,
        )
        db.add(s)
        db.flush()
        sups[s.name] = s
        sup_ent[s.name] = add_supplier_entity(db, org, s)
        profiles[s.id] = spec["profile"]
    for spec in SD.NAMED_SUPPLIERS:
        for rel, target, strength, redundant in spec.get("edges", []):
            edge(sup_ent[spec["name"]], ents[target], rel, strength, redundant)
        for rel, target, strength in spec.get("supplier_edges", []):
            edge(sup_ent[spec["name"]], sup_ent[target], rel, strength, False, sups[target].criticality)
    # NetTrust also issues certificates for two Tier-1 suppliers (precedence for PKI migration)
    edge(sup_ent["NetTrust Certificate Services"], sup_ent["SecureID Systems"], "issues_certificates_for", 0.6, True, 5)
    edge(sup_ent["NetTrust Certificate Services"], sup_ent["PaymentCore Services"], "issues_certificates_for", 0.6, True, 5)

    # Long-tail suppliers ---------------------------------------------------------
    categories = list(SD.CATEGORY_SUFFIX.keys())
    tiers = [1] * 45 + [2] * 38 + [3] * 20 + [4] * 7
    long_profiles = ["verified"] * 8 + ["in_progress"] * 20 + ["classical_med"] * 15 + ["classical_low"] * 12 + ["incomplete"] * 13 + ["stale"] * 7
    rng.shuffle(long_profiles)
    # Unassessed suppliers sit mostly in deeper tiers (the typical multi-tier visibility gap)
    idx_by_tier = {t: [i for i, x in enumerate(tiers) if x == t] for t in (1, 2, 3, 4)}
    deep = idx_by_tier[3] + idx_by_tier[4]
    unassessed_idx = set(rng.sample(deep, 20) + rng.sample(idx_by_tier[2], 10) + rng.sample(idx_by_tier[1], 5))
    it = iter(long_profiles)
    pairs = [(t, "unassessed" if i in unassessed_idx else next(it)) for i, t in enumerate(tiers)]
    rng.shuffle(pairs)
    used_names = set(sups)
    long_by_tier: dict[int, list[Supplier]] = {1: [], 2: [], 3: [], 4: []}
    app_names = [a[0] for a in SD.APPLICATIONS] + [i[0] for i in SD.INFRASTRUCTURE]
    for idx, (tier, prof) in enumerate(pairs):
        cat = rng.choice(categories)
        while True:
            name = f"{rng.choice(SD.PREFIXES)} {rng.choice(SD.CATEGORY_SUFFIX[cat])}"
            if name not in used_names:
                used_names.add(name)
                break
        crit = rng.choices([1, 2, 3, 4, 5], weights=[10, 30, 35, 20, 5])[0]
        assessed = prof != "unassessed"
        last = NOW - _days(rng.randint(10, 85)) if assessed else None
        nxt = (last + _days(90)) if assessed else NOW + _days(rng.randint(5, 60))
        if prof == "stale":
            last = NOW - _days(rng.randint(200, 400))
            nxt = NOW - _days(rng.randint(5, 90))
        target = None
        if prof in ("verified",):
            target = (NOW - _days(rng.randint(30, 200))).date()
        elif prof in ("in_progress", "classical_med"):
            target = (NOW + _days(rng.randint(-60, 900))).date()
        elif prof == "classical_low" and rng.random() < 0.5:
            target = (NOW + _days(rng.randint(200, 1100))).date()
        s = Supplier(
            organisation_id=org.id, name=name, industry=SD.CATEGORY_INDUSTRY[cat], category=cat, tier=tier, criticality=crit,
            description=f"Fictional {SD.CATEGORY_INDUSTRY[cat].lower()} supplier (demonstration data).", country=rng.choice(["United Kingdom", "United States", "India", "Germany", "Singapore", "Australia", "France", "Japan"]),
            contact_email=f"security@{name.split()[0].lower()}.demo", internet_exposed=rng.random() < 0.45,
            data_sensitivity=rng.choice(["internal", "confidential", "confidential", "restricted"]), data_lifetime_years=rng.choice([2, 3, 5, 5, 7, 7, 10, 12, 15, 25]),
            migration_years_estimate=rng.choice([1, 1.5, 2, 2, 2.5, 3, 4]), migration_target_date=target, assessed=assessed,
            last_assessed_at=last, next_assessment_at=nxt, authorised_scan_targets=[], is_demo=True,
        )
        db.add(s)
        db.flush()
        ent = add_supplier_entity(db, org, s)
        long_by_tier[tier].append(s)
        sups[s.name] = s
        sup_ent[s.name] = ent
        profiles[s.id] = prof
    tier1_all = [x for x in sups.values() if x.tier == 1]
    tier2_all = [x for x in sups.values() if x.tier == 2]
    tier3_all = [x for x in sups.values() if x.tier == 3]
    for tier, lst in long_by_tier.items():
        for s in lst:
            if tier == 1:
                targets = rng.sample(app_names, rng.randint(1, 2))
                for t in targets:
                    edge(sup_ent[s.name], ents[t], rng.choice(["supplies", "integrates_with", "depends_on"]) if s.category != "cloud_provider" else "hosts",
                         round(rng.uniform(0.25, 0.6), 2), rng.random() < 0.7)
            else:
                pool = {2: tier1_all, 3: tier2_all, 4: tier3_all}[tier]
                for t in rng.sample(pool, min(len(pool), rng.randint(1, 2))):
                    edge(sup_ent[s.name], sup_ent[t.name], rng.choice(["supplies", "provides_infrastructure_to", "integrates_with"]), round(rng.uniform(0.3, 0.7), 2), rng.random() < 0.6, t.criticality)
    db.flush()

    # Assets, evidence, questionnaires ----------------------------------------------
    for spec in SD.NAMED_SUPPLIERS:
        s = sups[spec["name"]]
        make_assets(db, org, s, spec["profile"], spec["assets"], rng)
        make_evidence(db, org, s, spec["profile"], rng)
        make_assessment(db, org, s, spec["profile"], rng)
    named = {spec["name"] for spec in SD.NAMED_SUPPLIERS}
    for s in sups.values():
        if s.name in named:
            continue
        prof = profiles[s.id]
        if prof == "unassessed":
            continue
        make_assets(db, org, s, prof, rng.randint(19, 35), rng)
        make_evidence(db, org, s, prof, rng)
        make_assessment(db, org, s, prof, rng)
    db.flush()

    # SecureID: explicit contradiction note on the expired scan vs. self-declaration (also auto-detected)
    # Compatibility lab (simulated demonstration results)
    compat = [
        ("CloudSphere Technologies", "tls_hybrid_kex", "edge.cloudsphere.demo:443", "X25519MLKEM768", "pass", 25, "Hybrid key exchange negotiated on 7 of 9 sampled edge endpoints."),
        ("CloudSphere Technologies", "ml_dsa_cert_chain", "internal-ca.cloudsphere.demo", "ML-DSA-65", "partial", 25, "Pilot chain validates in updated clients; legacy load balancers reject."),
        ("SecureID Systems", "tls_hybrid_kex", "login.secureid.demo:443", "X25519MLKEM768", "fail", 40, "Server offered only classical groups (x25519, secp256r1)."),
        ("SecureID Systems", "downgrade_resistance", "login.secureid.demo:443", "-", "not_run", 40, "Blocked until hybrid support is available."),
        ("NetTrust Certificate Services", "ml_dsa_cert_chain", "pilot-ica.nettrust.demo", "ML-DSA-65", "pass", 60, "Pilot ML-DSA issuing CA chain validated in test PKI."),
        ("NetTrust Certificate Services", "rollback_readiness", "pilot-ica.nettrust.demo", "ML-DSA-65", "pass", 60, "Dual-issuance fallback to ECDSA verified."),
        ("SecureCompute Services", "ml_kem_support", "hsm-fw-9.demo", "ML-KEM-768", "pass", 15, "Firmware exposes ML-KEM-768 encapsulation via PKCS#11 vendor mechanism."),
        ("SecureCompute Services", "ml_dsa_signing", "hsm-fw-9.demo", "ML-DSA-65", "pass", 15, "Signing and verification KATs passed."),
        ("SecureCompute Services", "downgrade_resistance", "hsm-mgmt.demo", "X25519MLKEM768", "pass", 15, "Management plane rejects classical-only negotiation."),
        ("SecureCompute Services", "rollback_readiness", "hsm-fw-9.demo", "-", "pass", 15, "Firmware rollback procedure tested."),
        ("CryptoLib Solutions", "ml_kem_support", "cryptolib v5.0-beta", "ML-KEM-768", "pass", 30, "Library v5 beta passes ML-KEM interoperability vectors."),
        ("CryptoLib Solutions", "tls_hybrid_kex", "cryptolib v5.0-beta", "X25519MLKEM768", "pass", 30, "Hybrid group interop with two reference stacks."),
        ("PaymentCore Services", "tls_hybrid_kex", "acq.paymentcore.demo:443", "X25519MLKEM768", "fail", 70, "Scheme gateway does not yet support hybrid groups."),
        ("DataBridge Infrastructure", "tls_hybrid_kex", "repl.databridge.demo", "X25519MLKEM768", "not_run", 10, "Awaiting maintenance window."),
    ]
    for sname, ttype, target, alg, result, ago, details in compat:
        db.add(CompatibilityTest(organisation_id=org.id, supplier_id=sups[sname].id, test_type=ttype, target=target, algorithm=alg, result=result,
                                 details=details, source="simulated_demo", executed_at=NOW - _days(ago), is_demo=True))

    # Attestations (real ML-DSA-65 signatures over demonstration claims)
    att = create_attestation(
        db, sups["SecureCompute Services"], "HSM firmware PQC readiness",
        {"pqc_ready": True, "kem": "ML-KEM-768", "signature": "ML-DSA-65", "firmware_version": "9.2.1", "inventory_complete": True,
         "internal_build_hosts": "build-01..build-07 (private)", "migration_complete_date": "2026-05-31"},
        disclosed=["pqc_ready", "kem", "signature", "firmware_version", "inventory_complete", "migration_complete_date"], is_demo=True, issued_at=NOW - _days(20),
    )
    db.flush()
    for ev in db.query(Evidence).filter(Evidence.signature_reference == att.id):
        ev.verification_status = "verified"
    create_attestation(
        db, sups["NetTrust Certificate Services"], "ML-DSA pilot issuing CA",
        {"pqc_ready": False, "pilot_ca_algorithm": "ML-DSA-65", "production_target": "2028-06-30", "hsm_vendor": "SecureCompute Services", "root_rotation_plan": "documented"},
        disclosed=["pqc_ready", "pilot_ca_algorithm", "production_target", "root_rotation_plan"], is_demo=True, issued_at=NOW - _days(55),
    )
    db.flush()

    # Users --------------------------------------------------------------------
    pw = hash_password(SD.DEMO_PASSWORD)
    users = [
        ("Ananya Rao", "ciso@apexbank.demo", "ciso", None),
        ("Marcus Webb", "cio@apexbank.demo", "cio", None),
        ("Priya Nair", "tprm@apexbank.demo", "tprm_manager", None),
        ("Daniel Okafor", "architect@apexbank.demo", "security_analyst", None),
        ("Helen Cho", "admin@apexbank.demo", "org_admin", None),
        ("Sam Patel", "supplier@secureid.demo", "supplier_user", sups["SecureID Systems"].id),
        ("Lena Vogel", "supplier@cryptolib.demo", "supplier_user", sups["CryptoLib Solutions"].id),
    ]
    created_users = {}
    for name, email, role, sid in users:
        u = User(name=name, email=email, password_hash=pw, role=role, organisation_id=org.id, supplier_id=sid)
        db.add(u)
        created_users[email] = u
    db.flush()

    # Pending invitation (link shown in UI; email delivery not configured in demo)
    db.add(Invitation(organisation_id=org.id, supplier_id=sups["HealthVault Systems"].id, email="security@healthvault.demo",
                      token_hash=hash_token("demo-invite-healthvault"), expires_at=NOW + _days(14), created_by=created_users["tprm@apexbank.demo"].id))

    # Historical monitoring events (demo timeline)
    hist = [
        ("CloudSphere Technologies", "readiness_changed", "info", "CloudSphere Technologies: hybrid TLS rollout started", 80, "resolved"),
        ("NetTrust Certificate Services", "new_dependency", "low", "New dependency: NetTrust issues certificates for PaymentCore", 70, "resolved"),
        ("CryptoLib Solutions", "readiness_changed", "info", "CryptoLib Solutions: v5 beta with ML-KEM released", 45, "acknowledged"),
        ("SecureID Systems", "tls_config_change", "medium", "SecureID Systems: TLS configuration changed on login endpoint", 38, "acknowledged"),
        ("PaymentCore Services", "new_security_vulnerability", "high", "PaymentCore Services: library advisory affecting RSA key-wrap module (demo)", 33, "assigned"),
        ("DataBridge Infrastructure", "infrastructure_change", "low", "DataBridge Infrastructure: new replication region added", 26, "resolved"),
        ("SecureCompute Services", "readiness_changed", "info", "SecureCompute Services: independent audit completed", 44, "resolved"),
        ("IdentityFlow Technologies", "new_vulnerable_asset", "medium", "IdentityFlow Technologies: ECDSA token signing found in SDK 4.2", 18, "open"),
    ]
    for sname, etype, sev, title, ago, status in hist:
        db.add(MonitoringEvent(organisation_id=org.id, supplier_id=sups[sname].id, event_type=etype, severity=sev, title=title,
                               description="Demonstration event (synthetic history).", detected_at=NOW - _days(ago), status=status,
                               assigned_to=created_users["architect@apexbank.demo"].id if status == "assigned" else None,
                               resolved_at=NOW - _days(ago - 5) if status == "resolved" else None, trigger="demo_seed",
                               dedupe_key=f"demo:{sname}:{etype}:{ago}", is_demo=True))
    db.commit()
    return org


def seed_meridian(db: Session) -> Organisation:
    """Small second workspace used to demonstrate organisation-level isolation and consultant workspaces."""
    rng = random.Random(77)
    org = Organisation(name="Meridian Health Trust", industry="Healthcare", industry_key="healthcare", region="United Kingdom", criticality="critical_infrastructure", is_demo=True)
    db.add(org)
    db.flush()
    db.add(OrgSettings(organisation_id=org.id, risk_weights={}, confidence_config={}, lifetime_scenario={}, monitoring_schedule={}, financial_defaults={}, blast_config={}))
    svc = Entity(organisation_id=org.id, name="Electronic Patient Records", entity_type="business_service", criticality=5, is_demo=True)
    app = Entity(organisation_id=org.id, name="EPR Platform", entity_type="application", criticality=5, is_demo=True)
    db.add_all([svc, app])
    db.flush()
    db.add(Dependency(organisation_id=org.id, source_entity_id=app.id, target_entity_id=svc.id, relationship_type="depends_on", strength=0.95, is_demo=True))
    specs = [
        ("HealthVault Systems", "software_vendor", 5, "classical_med", 30),
        ("Carewell Cloud", "cloud_provider", 5, "in_progress", 25),
        ("Pulsebridge Identity", "identity_provider", 4, "incomplete", 10),
        ("Medisign Labs", "software_vendor", 3, "unassessed", 10),
    ]
    for name, cat, crit, prof, life in specs:
        s = Supplier(organisation_id=org.id, name=name, category=cat, industry="Healthcare IT", tier=1, criticality=crit, data_lifetime_years=life,
                     migration_years_estimate=2, assessed=prof != "unassessed", last_assessed_at=NOW - _days(40) if prof != "unassessed" else None,
                     next_assessment_at=NOW + _days(50), internet_exposed=True, description="Fictional healthcare supplier (demonstration data).", is_demo=True)
        db.add(s)
        db.flush()
        e = add_supplier_entity(db, org, s)
        db.add(Dependency(organisation_id=org.id, source_entity_id=e.id, target_entity_id=app.id, relationship_type="supplies", strength=0.8, is_demo=True))
        if prof != "unassessed":
            make_assets(db, org, s, prof, rng.randint(12, 20), rng)
            make_evidence(db, org, s, prof, rng)
            make_assessment(db, org, s, prof, rng)
    pw = hash_password(SD.DEMO_PASSWORD)
    db.add(User(name="Owen Hughes", email="ciso@meridianhealth.demo", password_hash=pw, role="ciso", organisation_id=org.id))
    db.commit()
    return org


def seed_history(db: Session, org: Organisation, metrics: dict) -> None:
    """Synthetic 12-month trend leading to today's computed values (labelled demo)."""
    rng = random.Random(5)
    today = NOW.date()
    for m in range(12, 0, -1):
        d = today - timedelta(days=30 * m)
        f = m / 12
        dist = metrics["risk_distribution"]
        db.add(
            RiskSnapshot(
                organisation_id=org.id, captured_on=d, avg_risk=round(metrics["avg_risk"] + 9 * f + rng.uniform(-0.8, 0.8), 1),
                critical=dist["critical"] + round(6 * f), high=dist["high"] + round(5 * f), medium=max(0, dist["medium"] - round(4 * f)),
                low=max(0, dist["low"] - round(7 * f)), avg_confidence=round(max(5, metrics["avg_confidence"] - 14 * f + rng.uniform(-1, 1)), 1),
                readiness_pct=round(max(0, metrics["migration_progress_pct"] - 18 * f), 1),
                vulnerable_assets=int(metrics["open_vulnerable_assets"] * (1 + 0.25 * f)), is_demo=True,
            )
        )
    db.commit()


def seed_market(db: Session) -> None:
    for i, m in enumerate(SD.MARKET_ENTRIES):
        db.add(MarketEntry(sort_order=i, **m))
    db.commit()


def run(reset_first: bool = True) -> dict:
    get_engine()
    db = SessionLocal()
    try:
        if reset_first:
            reset(db)
        apex = seed_apex(db)
        meridian = seed_meridian(db)
        seed_market(db)
        pw = hash_password(SD.DEMO_PASSWORD)
        consultant = User(name="Ravi Menon", email="consultant@nexus.demo", password_hash=pw, role="consultant", organisation_id=apex.id)
        admin = User(name="Platform Admin", email="platform@nexus.demo", password_hash=pw, role="platform_admin", organisation_id=apex.id)
        new_user = User(name="Alex Morgan", email="newuser@nexus.demo", password_hash=pw, role="org_admin", organisation_id=None)
        db.add_all([consultant, admin, new_user])
        db.flush()
        db.add(UserOrgAccess(user_id=consultant.id, organisation_id=meridian.id))
        db.commit()
        results = {}
        for org in (apex, meridian):
            state = pipeline.recompute(db, org.id, emit_events=False)
            results[org.name] = state.metrics
        seed_history(db, apex, results["Apex National Bank"])
        for org in (apex, meridian):
            pipeline.run_drift_scan(db, org.id, "seed")
        ciso = db.query(User).filter(User.email == "ciso@apexbank.demo").one()
        plan = generate_plan(db, apex.id, {}, ciso.id, name="Baseline PQC migration plan (demo)")
        plan.status = "approved"
        st = pipeline.get_state(db, apex.id)
        from .engines import finance

        in_scope = sum(1 for x in st.scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
        fin = finance.calculate({}, st.metrics["total_suppliers"], st.metrics["open_vulnerable_assets"], in_scope)
        db.add(FinancialScenario(organisation_id=apex.id, scenario_name="Board baseline (demo assumptions)", assumptions=fin["assumptions"],
                                 cost_breakdown=fin["scenarios"], total_estimated_cost=fin["scenarios"]["planned"]["total"], created_by=ciso.id))
        db.commit()
        return {k: {kk: v[kk] for kk in ("total_suppliers", "assessed_suppliers", "crypto_assets", "open_vulnerable_assets", "high_risk_dependencies", "critical_downstream_services", "avg_confidence", "avg_risk")} for k, v in results.items()}
    finally:
        db.close()


if __name__ == "__main__":
    import json

    print(json.dumps(run(), indent=2, default=str))
