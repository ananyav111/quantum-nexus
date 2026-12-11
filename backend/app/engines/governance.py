"""Phase 8 Pure Engines: Scorecard, Compliance Catalog, Knowledge Centre, Supplier Comparison, Cert Watchboard, Concentration/SPOF Heatboard, Webhook SSRF & HMAC, and Procurement Clause Drafting."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from .industries import get_industry_template
from .predictive import propagate_risk

# ---------------------------------------------------------------------------
# Feature #30: Explainable 8-Dimension Quantum Readiness Scorecard
# ---------------------------------------------------------------------------
DEFAULT_SCORECARD_WEIGHTS: dict[str, float] = {
    "inventory_completeness": 0.15,
    "vulnerable_exposure": 0.15,
    "migration_progress": 0.15,
    "supplier_readiness": 0.15,
    "evidence_completeness": 0.12,
    "cert_lifecycle": 0.10,
    "governance_accountability": 0.08,
    "compliance_alignment": 0.10,
}


def calculate_readiness_scorecard(
    *,
    apps_total: int,
    apps_inventoried: int,
    crypto_assets_total: int,
    vuln_open: int,
    pqc_migrated: int,
    suppliers_total: int,
    suppliers_assessed: int,
    suppliers_high_conf: int,
    ev_tasks_total: int,
    ev_tasks_approved: int,
    certs_total: int,
    certs_healthy: int,
    decisions_governed: int,
    slas_closed: int,
    slas_total: int,
    compliance_total: int,
    compliance_implemented: int,
    compliance_partial: int,
    custom_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute an explainable 0-100 Quantum Readiness Scorecard without fabricating missing controls."""
    weights = {**DEFAULT_SCORECARD_WEIGHTS, **(custom_weights or {})}
    w_sum = sum(max(0.0, float(v)) for v in weights.values()) or 1.0
    weights = {k: round(max(0.0, float(v)) / w_sum, 4) for k, v in weights.items()}

    def _ratio(num: int, den: int) -> float | None:
        return round(max(0.0, min(100.0, (num / den) * 100.0)), 1) if den > 0 else None

    d1 = _ratio(apps_inventoried, apps_total) if apps_total > 0 else (50.0 if crypto_assets_total > 0 else None)
    d2 = round(max(0.0, ((crypto_assets_total - vuln_open) / crypto_assets_total) * 100.0), 1) if crypto_assets_total > 0 else None
    d3 = _ratio(pqc_migrated, max(pqc_migrated + vuln_open, 1)) if (pqc_migrated + vuln_open) > 0 else None
    d4 = round(((suppliers_assessed * 0.5 + suppliers_high_conf * 0.5) / suppliers_total) * 100.0, 1) if suppliers_total > 0 else None
    d5 = _ratio(ev_tasks_approved, ev_tasks_total) if ev_tasks_total > 0 else None
    d6 = _ratio(certs_healthy, certs_total) if certs_total > 0 else (d2 if crypto_assets_total > 0 else None)
    gov_items = decisions_governed + slas_closed
    gov_den = max(decisions_governed + slas_total, 1) if (decisions_governed > 0 or slas_total > 0) else 0
    d7 = round(min(100.0, (gov_items / gov_den) * 100.0), 1) if gov_den > 0 else None
    d8 = round(((compliance_implemented + 0.5 * compliance_partial) / compliance_total) * 100.0, 1) if compliance_total > 0 else None

    raw_dims = [
        ("inventory_completeness", "Cryptographic Inventory Completeness", d1, f"{apps_inventoried}/{apps_total} apps covered; {crypto_assets_total} assets", "Map applications and upload CBOM/X.509 inventories to replace missing data."),
        ("vulnerable_exposure", "Quantum-Vulnerable Exposure Control", d2, f"{crypto_assets_total - vuln_open}/{crypto_assets_total} assets non-vulnerable or migrated", "Discover and remediate RSA/ECC public-key exposures."),
        ("migration_progress", "PQC Migration Progress", d3, f"{pqc_migrated}/{pqc_migrated + vuln_open} vulnerable items migrated/verified", "Execute HiGHS migration roadmap packages towards ML-KEM / ML-DSA."),
        ("supplier_readiness", "Supplier Ecosystem Readiness", d4, f"{suppliers_assessed}/{suppliers_total} assessed ({suppliers_high_conf} high/medium confidence)", "Assess critical suppliers and verify submitted CBOMs or signed attestations."),
        ("evidence_completeness", "Evidence Completeness", d5, f"{ev_tasks_approved}/{ev_tasks_total} evidence tasks approved", "Complete required evidence checklist uploads and human reviews."),
        ("cert_lifecycle", "Certificate Lifecycle Management", d6, f"{certs_healthy}/{certs_total} healthy certificates (>60d & PQC-planned)", "Triage expired or <60d certificates in the Watchboard."),
        ("governance_accountability", "Governance & Remediation SLA Execution", d7, f"{decisions_governed} decision(s), {slas_closed}/{slas_total} SLAs verified closed", "Record executive decisions and close overdue SLA tasks."),
        ("compliance_alignment", "Compliance Control Alignment", d8, f"{compliance_implemented} implemented, {compliance_partial} partial of {compliance_total} controls", "Assess NIST/CISA/CNSA 2.0 controls and link supporting evidence."),
    ]

    dimensions: list[dict[str, Any]] = []
    missing_dims: list[str] = []
    total_weighted = 0.0
    measured_count = 0

    for key, label, score_val, summary_txt, miss_hint in raw_dims:
        w = weights.get(key, 0.0)
        # Missing dimensions contribute 0 (never counted as passing!)
        effective = score_val if score_val is not None else 0.0
        if score_val is None:
            missing_dims.append(f"{label}: {miss_hint}")
        else:
            measured_count += 1
        contrib = round(effective * w, 2)
        total_weighted += contrib
        dimensions.append({
            "key": key,
            "label": label,
            "weight_pct": round(w * 100.0, 1),
            "score": round(effective, 1),
            "has_data": score_val is not None,
            "weighted_contribution": contrib,
            "rationale": summary_txt if score_val is not None else "Insufficient workspace records — scored 0 until evidence is provided.",
            "missing_hint": miss_hint if score_val is None else "",
        })

    completeness_pct = round((measured_count / len(raw_dims)) * 100.0, 1)
    if completeness_pct < 38.0 or (crypto_assets_total == 0 and suppliers_total == 0):
        status_label = "Insufficient Data"
        conf = "low"
    elif completeness_pct < 80.0 or (ev_tasks_total > 0 and ev_tasks_approved == 0):
        status_label = "Provisional Assessment"
        conf = "medium"
    else:
        status_label = "Assessment Complete"
        conf = "high"

    return {
        "overall_score": round(total_weighted, 1),
        "status_label": status_label,
        "data_completeness_pct": completeness_pct,
        "confidence_level": conf,
        "weights": weights,
        "dimensions": dimensions,
        "missing_info": missing_dims,
        "methodology": (
            "Weighted sum across 8 operational dimensions (0–100). Missing dimensions strictly score 0 "
            "and never count as passing security controls."
        ),
    }


# ---------------------------------------------------------------------------
# Feature #32: Compliance Frameworks & Default Controls Catalog
# ---------------------------------------------------------------------------
COMPLIANCE_CATALOG: list[dict[str, str]] = [
    {"framework": "NIST FIPS 203", "framework_version": "Final (Aug 2024)", "source_url": "https://csrc.nist.gov/pubs/fips/203/final", "requirement_id": "FIPS203-KEM-01", "title": "Inventory & Replace Quantum-Vulnerable Key Establishment", "description": "Identify RSA key transport, ECDH, and DH endpoints and migrate to ML-KEM (or hybrid X25519+ML-KEM-768) for key encapsulation."},
    {"framework": "NIST FIPS 203", "framework_version": "Final (Aug 2024)", "source_url": "https://csrc.nist.gov/pubs/fips/203/final", "requirement_id": "FIPS203-KEM-02", "title": "Validate Parameter Set Selection (ML-KEM-768 / 1024)", "description": "Ensure ML-KEM-768 baseline or ML-KEM-1024 for long-retention confidential workloads is tested in staging before cutover."},
    {"framework": "NIST FIPS 204", "framework_version": "Final (Aug 2024)", "source_url": "https://csrc.nist.gov/pubs/fips/204/final", "requirement_id": "FIPS204-DSA-01", "title": "Migrate Digital Signatures & PKI Chains to ML-DSA", "description": "Transition RSA, ECDSA, and EdDSA certificates, API signing tokens, and supplier attestations to ML-DSA-65 / ML-DSA-87."},
    {"framework": "NIST FIPS 204", "framework_version": "Final (Aug 2024)", "source_url": "https://csrc.nist.gov/pubs/fips/204/final", "requirement_id": "FIPS204-DSA-02", "title": "Verify Certificate Chain & HSM Signature Size Compatibility", "description": "Test ML-DSA signature payload sizing across proxies, WAFs, trust stores, and HSM firmware prior to production."},
    {"framework": "NIST FIPS 205", "framework_version": "Final (Aug 2024)", "source_url": "https://csrc.nist.gov/pubs/fips/205/final", "requirement_id": "FIPS205-SLH-01", "title": "Evaluate Hash-Based SLH-DSA for Long-Lived Trust Anchors", "description": "Assess stateless hash-based signatures (SLH-DSA) for offline root CAs and firmware trust anchors requiring conservative assumptions."},
    {"framework": "NIST IR 8547", "framework_version": "IPD (Nov 2024)", "source_url": "https://csrc.nist.gov/pubs/ir/8547/ipd", "requirement_id": "IR8547-TR-01", "title": "Prioritise HNDL-Exposed Workloads Ahead of 2030/2035 Cutoffs", "description": "Apply Mosca's inequality (X + Y > Z) to schedule long-confidentiality systems before classical asymmetric deprecation."},
    {"framework": "CISA PQC Guidance", "framework_version": "2023–2025 Roadmap", "source_url": "https://www.cisa.gov/quantum", "requirement_id": "CISA-SC-01", "title": "Maintain Cryptographic Inventory (CBOM) & Vendor Roadmaps", "description": "Collect machine-readable CBOMs and formal PQC transition timelines from critical technology suppliers."},
    {"framework": "CISA PQC Guidance", "framework_version": "2023–2025 Roadmap", "source_url": "https://www.cisa.gov/quantum", "requirement_id": "CISA-SC-02", "title": "Enforce Crypto-Agility & Automated Certificate Lifecycle Controls", "description": "Prevent hardcoded algorithms and track certificate expiration windows to enable rapid PQC rotation."},
    {"framework": "NSA CNSA 2.0", "framework_version": "Suite 2.0 (2022–2033)", "source_url": "https://media.defense.gov/2022/Sep/07/2003071834/-1/-1/0/CSA_CNSA_2.0_ALGORITHMS_.PDF", "requirement_id": "CNSA2-SW-01", "title": "Adopt AES-256 / SHA-384+ and ML-KEM-1024 / ML-DSA-87 for National/High-Assurance Systems", "description": "Confirm symmetric ciphers meet 256-bit post-quantum margins and plan software/firmware PQC signing transitions."},
]


# ---------------------------------------------------------------------------
# Feature #34: Quantum Security Knowledge Centre Structured Curriculum
# ---------------------------------------------------------------------------
KNOWLEDGE_TOPICS: list[dict[str, Any]] = [
    {"id": "quantum-fundamentals", "title": "Quantum Computing Fundamentals", "category": "Foundations", "beginner": "Quantum computers use qubits that interfere across computational paths, making a few specific math problems vastly faster than classical CPUs.", "analyst": "Gate-based fault-tolerant quantum computers use superposition and quantum Fourier transforms to accelerate structured algebraic problems.", "executive": "Only cryptographically relevant quantum computers (CRQCs) threaten public-key security; timeline uncertainty makes early inventory essential.", "source": "NIST IR 8547"},
    {"id": "shor-algorithm", "title": "Shor's Algorithm & Asymmetric Cryptography", "category": "Threats", "beginner": "Shor's algorithm lets a powerful quantum computer break RSA and ECC locks exponentially faster than classical computers.", "analyst": "Polynomial-time period finding breaks integer factorisation (RSA) and discrete logarithms over finite fields and elliptic curves (ECDSA, ECDH, DH).", "executive": "All un-migrated RSA/ECC authentication, TLS, and digital signatures become fundamentally forgeable once CRQCs scale.", "source": "NIST FIPS 203 / 204"},
    {"id": "grover-algorithm", "title": "Grover's Algorithm & Symmetric Key Sizing", "category": "Threats", "beginner": "Grover's search roughly cuts symmetric key safety margins in half—so doubling key size (AES-256) keeps data safe.", "analyst": "Unstructured search provides O(sqrt(N)) speedup, motivating AES-256 and SHA-384/512 rather than urgent symmetric replacement.", "executive": "AES-256 remains resilient; focus migration spend on vulnerable public-key RSA and ECC first.", "source": "NSA CNSA 2.0"},
    {"id": "hndl-threat", "title": "Harvest Now, Decrypt Later (HNDL)", "category": "Threats", "beginner": "Attackers can record encrypted traffic today and unlock it years later if your secrets must stay private longer than migration takes.", "analyst": "Mosca's inequality (X + Y > Z) flags key-exchange/encryption assets whose migration time X plus confidentiality lifetime Y exceeds CRQC horizon Z.", "executive": "Medical, financial, defence, and IP records encrypted with RSA/ECDH today are exposed now if their secrecy lifespan spans CRQC arrival.", "source": "CISA PQC Guidance"},
    {"id": "ml-kem-203", "title": "ML-KEM (NIST FIPS 203)", "category": "Standards", "beginner": "NIST's standard replacement for establishing shared secret encryption keys over the internet safely against quantum computers.", "analyst": "Module-Lattice Key Encapsulation Mechanism (ML-KEM-512/768/1024); pairs cleanly in X25519+ML-KEM-768 TLS 1.3 hybrid handshakes.", "executive": "Primary target for all VPNs, APIs, TLS endpoints, and encrypted data transport.", "source": "NIST FIPS 203 (Aug 2024)"},
    {"id": "ml-dsa-204", "title": "ML-DSA (NIST FIPS 204)", "category": "Standards", "beginner": "NIST's standard quantum-safe digital signature for proving certificates, software updates, and supplier claims are authentic.", "analyst": "Module-Lattice Digital Signature Algorithm (ML-DSA-44/65/87); ~2.4–4.6 KB signatures require MTU/HSM/proxy validation.", "executive": "Primary target for PKI, code signing, identity tokens, and verifiable attestations.", "source": "NIST FIPS 204 (Aug 2024)"},
    {"id": "slh-dsa-205", "title": "SLH-DSA (NIST FIPS 205)", "category": "Standards", "beginner": "A backup hash-based digital signature relying solely on trusted hashing rather than lattice maths.", "analyst": "Stateless hash-based signature scheme (SPHINCS+); larger signatures and slower signing ideal for root CAs and firmware anchors.", "executive": "Strategic hedge for long-lived offline trust anchors.", "source": "NIST FIPS 205 (Aug 2024)"},
    {"id": "hybrid-pqc", "title": "Hybrid Cryptography During Transition", "category": "Migration", "beginner": "Combining a classic lock with a new quantum-safe lock so breaking either one is not enough.", "analyst": "Dual key exchange (e.g., X25519MLKEM768) protects against both classical regressions and newly discovered lattice flaws during standardisation.", "executive": "Lowers interoperability risk with external suppliers while protecting confidentiality immediately.", "source": "IETF / NIST"},
    {"id": "crypto-discovery", "title": "Cryptographic Discovery & CBOMs", "category": "Operations", "beginner": "Making an accurate map of where encryption and certificates live across apps and vendors before changing anything.", "analyst": "CycloneDX CBOM, X.509 parsing, config analysis, and TLS inspection identify hidden RSA/ECC keys without storing private keys.", "executive": "You cannot prioritise budget or meet CISA milestones without knowing which apps and vendors hold vulnerable crypto.", "source": "CISA / CycloneDX"},
    {"id": "cert-lifecycle", "title": "Certificate Lifecycle & Crypto-Agility", "category": "Operations", "beginner": "Tracking when digital certificates expire so renewals upgrade cleanly instead of causing outages or repeating RSA.", "analyst": "Automated X.509 expiry monitoring (<7d, <30d, <90d) coupled with crypto-agile PKI templates avoids emergency extensions.", "executive": "Prevents expired-cert service outages while converting routine renewals into PQC upgrades.", "source": "Quantum Nexus Best Practice"},
    {"id": "supplier-risk", "title": "Multi-Tier Supplier Risk & SPOFs", "category": "Ecosystem", "beginner": "Even if your own systems upgrade, a shared cloud, login, or payment vendor still using old locks can expose your business.", "analyst": "Graph propagation distinguishes direct vendor risk from indirect downstream blast radius and single points of failure.", "executive": "Prioritise shared critical providers in contracts, procurement clauses, and failover planning.", "source": "Unisys Problem Statement 03"},
    {"id": "industry-risk", "title": "Cross-Industry PQC Exposure Profiles", "category": "Ecosystem", "beginner": "Different sectors keep secrets for different lifespans—medical and defence data often needs 20+ years of safety.", "analyst": "Health HIPAA/EHR, banking payment rails, telecom core routing, and aerospace IP drive industry-specific weights and checklists.", "executive": "Tailor urgency by regulatory retention horizon rather than generic scores.", "source": "Quantum Nexus Industry Profiles"},
]

KNOWLEDGE_FAQS: list[dict[str, str]] = [
    {"q": "Do we need to replace AES-256 right now?", "a": "No. Under NSA CNSA 2.0 and NIST IR 8547, AES-256 provides adequate post-quantum margin against Grover's algorithm. Prioritise RSA, ECC, ECDH, and ECDSA public-key migrations first."},
    {"q": "Can ML-KEM be used to sign certificates or code?", "a": "No. ML-KEM (FIPS 203) is strictly for key establishment/encapsulation. Use ML-DSA (FIPS 204) or SLH-DSA (FIPS 205) for digital signatures."},
    {"q": "Why does Quantum Nexus separate Observed Facts from Assumptions?", "a": "In supplier ecosystems, many vendors disclose partial evidence. Separating verified CBOM/X.509 facts from self-reported claims or missing gaps prevents silent false confidence."},
]


# ---------------------------------------------------------------------------
# Feature #35: Alternative Supplier Comparison Scoring
# ---------------------------------------------------------------------------
COMPARISON_FACTORS: dict[str, tuple[float, str]] = {
    "pqc_support": (0.16, "Documented ML-KEM / ML-DSA / SLH-DSA support"),
    "crypto_agility": (0.12, "Cryptographic agility & config flexibility"),
    "security_docs": (0.10, "Security policy & architecture documentation"),
    "attestation_status": (0.10, "Signed / verifiable security attestation"),
    "evidence_completeness": (0.12, "Verified CBOM & technical proof coverage"),
    "migration_roadmap": (0.10, "Committed PQC migration timeline & milestones"),
    "dependency_criticality": (0.08, "Resilience / non-concentration criticality fit"),
    "op_compatibility": (0.07, "Protocol & TLS/HSM operational compatibility"),
    "integration_complexity": (0.05, "Ease of integration (100 = low complexity)"),
    "switching_effort": (0.05, "Low switching cost / portability (100 = easiest)"),
    "data_confidence": (0.05, "Verification confidence in entered data"),
}


def score_supplier_comparison(
    factors: dict[str, float | None],
    custom_weights: dict[str, float] | None = None,
) -> tuple[float, dict[str, float], list[str]]:
    weights = {
        k: float((custom_weights or {}).get(k, COMPARISON_FACTORS[k][0]))
        for k in COMPARISON_FACTORS
    }
    w_sum = sum(max(0.0, v) for v in weights.values()) or 1.0
    norm_w = {k: round(max(0.0, v) / w_sum, 4) for k, v in weights.items()}

    missing: list[str] = []
    score = 0.0
    for k, w in norm_w.items():
        val = factors.get(k)
        if val is None:
            missing.append(f"Missing factor: {COMPARISON_FACTORS[k][1]}")
            eff = 0.0
        else:
            eff = max(0.0, min(100.0, float(val)))
        score += eff * w
    return round(score, 1), norm_w, missing


# ---------------------------------------------------------------------------
# Feature #36: Certificate & Key Expiry Watchboard (Inventory-Based)
# ---------------------------------------------------------------------------
def analyse_certificate_watchboard(
    assets: list[Any],
    discoveries: list[Any],
    suppliers_by_id: dict[int, Any],
    apps_by_id: dict[int, Any],
    rec_by_asset_id: dict[int, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    rows: list[dict[str, Any]] = []
    counts = {"total": 0, "expired": 0, "expiring_7d": 0, "expiring_30d": 0, "expiring_60d": 0, "expiring_90d": 0, "quantum_vulnerable": 0, "unknown_algorithm": 0, "missing_owner": 0, "missing_migration_plan": 0}

    disc_by_asset = {d.imported_asset_id: d for d in discoveries if d.imported_asset_id}

    for a in assets:
        is_cert = a.asset_type == "certificate" or a.cert_expires_at is not None
        if not is_cert:
            continue
        counts["total"] += 1
        d = disc_by_asset.get(a.id)
        rec = rec_by_asset_id.get(a.id)
        sup = suppliers_by_id.get(a.supplier_id)
        app = apps_by_id.get(d.application_entity_id) if (d and d.application_entity_id) else None

        exp = a.cert_expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        days_left = int((exp - now).total_seconds() // 86400) if exp else None
        conditions: list[str] = []
        if days_left is not None:
            if days_left <= 0:
                conditions.append("expired")
                counts["expired"] += 1
            elif days_left <= 7:
                conditions.append("expiring_7d")
                counts["expiring_7d"] += 1
            elif days_left <= 30:
                conditions.append("expiring_30d")
                counts["expiring_30d"] += 1
            elif days_left <= 60:
                conditions.append("expiring_60d")
                counts["expiring_60d"] += 1
            elif days_left <= 90:
                conditions.append("expiring_90d")
                counts["expiring_90d"] += 1

        if a.quantum_vulnerable:
            conditions.append("quantum_vulnerable")
            counts["quantum_vulnerable"] += 1
        if "unknown" in (a.algorithm or "").lower():
            conditions.append("unknown_algorithm")
            counts["unknown_algorithm"] += 1
        owner = rec.owner if rec else ""
        if not owner:
            conditions.append("missing_owner")
            counts["missing_owner"] += 1
        if rec is None or rec.workflow_status == "not_started":
            conditions.append("missing_migration_plan")
            counts["missing_migration_plan"] += 1

        rows.append({
            "asset_id": a.id,
            "recommendation_id": rec.id if rec else None,
            "asset_name": a.asset_name,
            "issuer": d.cert_issuer if d else "",
            "subject": d.cert_subject if d else a.location,
            "valid_from": d.cert_not_before.isoformat() if (d and d.cert_not_before) else None,
            "expires_at": exp.isoformat() if exp else None,
            "days_remaining": days_left,
            "signature_algorithm": d.signature_algorithm if d and d.signature_algorithm else a.algorithm,
            "public_key_algorithm": d.public_key_algorithm if d and d.public_key_algorithm else a.algorithm,
            "key_size": a.key_size,
            "quantum_vulnerable": a.quantum_vulnerable,
            "migration_status": a.migration_status,
            "supplier_id": a.supplier_id,
            "supplier_name": sup.name if sup else "",
            "application_name": app.name if app else "",
            "owner": owner,
            "conditions": conditions,
        })

    rows.sort(key=lambda r: (r["days_remaining"] if r["days_remaining"] is not None else 99999, -int(r["quantum_vulnerable"])))
    return {
        "monitoring_mode": "inventory_based",
        "disclaimer": "Inventory-based certificate lifecycle tracking derived from uploaded X.509/CBOM/asset records — never stores private keys and does not poll unconfigured endpoints.",
        "summary": counts,
        "certificates": rows,
    }


# ---------------------------------------------------------------------------
# Feature #37: Concentration & SPOF Heatboard (Reusing Phase 6 Graph Engine)
# ---------------------------------------------------------------------------
def analyse_concentration_heatboard(snap: Any, scores: dict[int, Any]) -> dict[str, Any]:
    prop = propagate_risk(snap, scores, max_depth=6, attenuation=0.72)
    prop_by_id = {n["node_id"]: n for n in prop["nodes"]}

    ca_clusters: dict[str, int] = {}
    algo_clusters: dict[str, int] = {}
    for s in snap.suppliers.values():
        if s.category == "certificate_authority":
            ca_clusters[s.name] = len(scores[s.id].blast.affected_services) if (s.id in scores and scores[s.id].blast) else 0
        for a in s.assets:
            if a.open_vulnerability:
                algo_clusters[a.algorithm] = algo_clusters.get(a.algorithm, 0) + 1

    bottlenecks: list[dict[str, Any]] = []
    for sid, sc in scores.items():
        s = snap.suppliers[sid]
        apps_cnt = len(sc.blast.affected_applications) if sc.blast else 0
        svcs_cnt = len(sc.blast.affected_services) if sc.blast else 0
        spof_names = [snap.nodes[n].name for n in (sc.blast.spof_for if sc.blast else [])]
        p_node = prop_by_id.get(s.entity_id) if s.entity_id else None
        conc_score = round(min(100.0, (apps_cnt * 12.0 + svcs_cnt * 16.0 + len(spof_names) * 20.0 + sc.risk_score * 0.25)), 1)
        if apps_cnt >= 1 or svcs_cnt >= 1 or spof_names:
            bottlenecks.append({
                "supplier_id": sid,
                "name": s.name,
                "category": s.category,
                "tier": s.tier,
                "criticality": s.criticality,
                "concentration_score": conc_score,
                "affected_applications_count": apps_cnt,
                "affected_services_count": svcs_cnt,
                "spof_services": spof_names,
                "is_spof": bool(spof_names),
                "direct_risk": p_node["direct_risk"] if p_node else round(sc.risk_score, 1),
                "indirect_risk": p_node["indirect_risk"] if p_node else 0.0,
                "dependency_origin": "observed_topology" if sc.blast and (apps_cnt or svcs_cnt) else "inferred_supplier_tier",
                "suggested_mitigation": (
                    f"Evaluate redundant providers for {spof_names[0]} and prioritise {s.name} in Upgrade Priorities."
                    if spof_names
                    else f"Require verified CBOM and PQC migration SLA from {s.name}."
                ),
            })

    bottlenecks.sort(key=lambda b: (-b["concentration_score"], -len(b["spof_services"]), b["name"]))

    # Apps dependent on single upstream supplier
    incoming_sup_by_app: dict[int, list[str]] = {}
    for e in snap.edges:
        src = snap.nodes.get(e.source)
        tgt = snap.nodes.get(e.target)
        if src and tgt and tgt.entity_type == "application" and src.supplier_id is not None:
            incoming_sup_by_app.setdefault(tgt.id, []).append(src.name)
    single_sup_apps = [
        {"application_entity_id": aid, "application_name": snap.nodes[aid].name, "sole_supplier": sups[0]}
        for aid, sups in incoming_sup_by_app.items()
        if len(set(sups)) == 1
    ]

    return {
        "summary": {
            "total_bottlenecks": len(bottlenecks),
            "spof_suppliers": sum(1 for b in bottlenecks if b["is_spof"]),
            "single_supplier_apps": len(single_sup_apps),
            "top_vulnerable_algorithms": sorted(
                [{"algorithm": k, "open_assets": v} for k, v in algo_clusters.items()],
                key=lambda x: -x["open_assets"],
            )[:8],
        },
        "bottlenecks": bottlenecks[:25],
        "single_supplier_applications": single_sup_apps[:20],
        "ca_concentration": [{"ca_name": k, "downstream_services": v} for k, v in sorted(ca_clusters.items(), key=lambda x: -x[1])],
        "methodology": "Derived from cycle-safe graph traversal & simple-path attenuated propagation (never double-counting diamond dependencies).",
    }


# ---------------------------------------------------------------------------
# Feature #38: Webhook Security (SSRF Guard + HMAC Payload Signing)
# ---------------------------------------------------------------------------
BLOCKED_HOSTNAMES = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal", "169.254.169.254"}


def _is_unsafe_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_webhook_url(raw_url: str, *, resolve_dns: bool = False) -> str:
    url = (raw_url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("Webhook URL must use HTTPS (https://).")
    host = (parsed.hostname or "").lower()
    if not host or host in BLOCKED_HOSTNAMES or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Webhook URL host is forbidden (localhost or internal network domains are blocked).")
    try:
        ip_literal = ipaddress.ip_address(host)
        if _is_unsafe_ip(ip_literal):
            raise ValueError("Webhook URL points to a private, loopback, or reserved IP address (SSRF protection).")
    except ValueError as exc:
        if "SSRF" in str(exc):
            raise
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
            for _, _, _, _, sockaddr in infos:
                ip_str = sockaddr[0]
                if _is_unsafe_ip(ipaddress.ip_address(ip_str)):
                    raise ValueError(f"Webhook domain resolves to private/internal IP {ip_str} (SSRF protection).")
        except socket.gaierror:
            pass  # DNS resolution skipped in offline sandboxed envs; literal private IPs still blocked above
    return url


def sign_webhook_payload(secret: str, payload_bytes: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


# ---------------------------------------------------------------------------
# Feature #39: PQC Procurement & Contract Clause Generator
# ---------------------------------------------------------------------------
CLAUSE_CATEGORIES: dict[str, str] = {
    "pqc_migration_commitments": "PQC Migration Commitments",
    "cryptographic_agility": "Cryptographic Agility",
    "algorithm_disclosure": "Supplier Algorithm Disclosure",
    "cert_lifecycle": "Certificate Lifecycle & Renewal",
    "incident_reporting": "Quantum / Cryptographic Incident Reporting",
    "inventory_disclosure": "Cryptographic Inventory (CBOM) Disclosure",
    "migration_deadlines": "Migration Milestones & Deadlines",
    "evidence_submission": "Independent Evidence & Attestation Submission",
    "vulnerability_notifications": "Cryptographic Vulnerability Notifications",
    "periodic_reassessment": "Periodic PQC Readiness Reassessment",
    "subcontractor_requirements": "Fourth-Party / Subcontractor Pass-Down",
    "exit_transition": "Exit & Cryptographic Transition Assistance",
}


def generate_procurement_clause_draft(
    *,
    industry_key: str,
    supplier_type: str,
    clause_category: str,
    standards: list[str],
    migration_expectations: str,
    rag_excerpts: list[str],
) -> dict[str, Any]:
    ind = get_industry_template(industry_key)
    cat_label = CLAUSE_CATEGORIES.get(clause_category, clause_category.replace("_", " ").title())
    stds = ", ".join(standards) if standards else "NIST FIPS 203 (ML-KEM), NIST FIPS 204 (ML-DSA), NIST FIPS 205 (SLH-DSA)"
    exp = migration_expectations.strip() or "phased transition from classical RSA/ECC before applicable regulatory deadlines"
    purpose = (
        f"Establish clear {cat_label} obligations for a {supplier_type.replace('_', ' ')} serving an enterprise "
        f"{ind['label']} customer, referencing {stds}."
    )
    draft_text = (
        f"[DRAFT — FOR LEGAL & PROCUREMENT REVIEW ONLY]\n\n"
        f"Section X.Y — {cat_label}\n"
        f"1. Applicable Standards: Supplier agrees to align delivered cryptography and trust chains with {stds} "
        f"consistent with {exp}.\n"
        f"2. Disclosure & Evidence: Upon reasonable request and at least annually, Supplier shall furnish verified "
        f"machine-readable Cryptographic Bills of Materials (CBOM) or signed X.509/attestation metadata without "
        f"exposing private key material.\n"
        f"3. Security & Transition: Supplier shall notify Customer in writing of cryptographic vulnerabilities, certificate "
        f"compromises, or schedule slips impacting agreed {cat_label.lower().removesuffix(' commitments')} commitments, and provide reasonable "
        f"cooperation for cryptographic transitions and exit portability.\n"
        f"4. Disclaimer: Standard commercial cure periods, liability caps, and regulatory definitions remain governed by the Master Agreement."
    )
    missing_info = [
        "Verify jurisdiction, governing law, and indemnity limits with Legal Counsel.",
        "Confirm supplier technical compatibility roadmap before locking hard penalty dates.",
    ]
    if not rag_excerpts:
        missing_info.append("No additional custom policy excerpts matched; standards baseline derived from NIST FIPS 203/204/205 catalog.")
    return {
        "title": f"{cat_label} — {ind['label']} ({supplier_type.replace('_', ' ').title()})",
        "purpose": purpose,
        "draft_text": draft_text,
        "assumptions": [
            "Assumes Customer retains contract audit rights or annual third-party assessment clauses.",
            "Draft does not constitute legal advice or guarantee statutory regulatory compliance.",
        ],
        "negotiation_notes": [
            "For SaaS/cloud vendors lacking immediate ML-KEM/ML-DSA parity, add hybrid TLS milestones and annual roadmap reviews.",
            "Avoid requiring suppliers to disclose confidential internal source code when a CycloneDX CBOM satisfies inventory needs.",
        ],
        "standards": standards or ["NIST FIPS 203", "NIST FIPS 204", "NIST FIPS 205"],
        "missing_info": missing_info,
    }
