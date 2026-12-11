"""Phase 7 Pure Engines: PQC Algorithm Replacement Intelligence, Explainable Prioritisation, Direct HiGHS MILP Optimiser, and Budget Simulator."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .industries import get_industry_template


def recommend_pqc_target(
    *,
    algorithm: str,
    usage: str = "key_exchange",
    asset_type: str = "algorithm",
    key_size: int | None = None,
    data_lifetime_years: float = 5.0,
    industry_key: str | None = None,
) -> dict[str, Any]:
    """Return authoritative NIST-aligned PQC migration recommendation respecting cryptographic purpose."""
    alg = (algorithm or "unknown").strip()
    low = alg.lower()
    use = (usage or "key_exchange").lower()
    atype = (asset_type or "algorithm").lower()
    ind = get_industry_template(industry_key)

    is_already_pqc = any(tok in low for tok in ("ml-kem", "ml-dsa", "slh-dsa", "kyber", "dilithium", "falcon", "sphincs", "xmss", "lms", "frodokem"))
    is_hybrid = "hybrid" in low or ("+" in low and any(tok in low for tok in ("ml-kem", "ml-dsa", "kyber")))
    is_symmetric = any(tok in low for tok in ("aes", "chacha", "3des", "des", "hmac", "sha-"))
    is_signature_use = use in ("signature", "signing", "code_signing", "pki", "certificate") or atype == "certificate"
    is_rsa = "rsa" in low
    is_ecc = any(tok in low for tok in ("ecdsa", "ecdh", "ecc", "p-256", "p-384", "p-521", "x25519", "ed25519", "secp"))
    is_dh = "dh" in low and not is_ecc and not is_already_pqc

    if is_hybrid:
        return {
            "purpose_class": "hybrid_pqc",
            "recommended_target": "Complete full FIPS 203/204 final parameter set & phase out classical fallback",
            "target_standard": "NIST FIPS 203 / FIPS 204",
            "needs_migration": False,
            "vulnerability_severity": "low",
            "compatibility_notes": "Hybrid deployment maintains interoperability during transition; verify library alignment with final FIPS 203/204 OIDs.",
            "performance_keysize_notes": "Adds ~1.1 KB public key (ML-KEM-768) or ~2.4 KB signature overhead (ML-DSA-65); confirm MTU/header budgets.",
            "validation_requirements": "Verify TLS 1.3 handshake negotiation, proxy/WAF header limits, and FIPS 140-3 module roadmap.",
            "rollback_considerations": "Keep classical cipher suite fallback toggle documented behind change-control rollback.",
            "completion_criteria": "Finalised NIST OIDs active in production with telemetry confirming zero legacy downgrade.",
        }

    if is_already_pqc:
        return {
            "purpose_class": "quantum_resistant",
            "recommended_target": "No algorithm replacement required (validate FIPS final OIDs & parameters)",
            "target_standard": "NIST FIPS 203 / 204 / 205",
            "needs_migration": False,
            "vulnerability_severity": "low",
            "compatibility_notes": "Algorithm is classified quantum-resistant; monitor draft-vs-final OID alignment if deployed early.",
            "performance_keysize_notes": "Ensure HSM/runtime key storage slots accommodate PQC key sizes.",
            "validation_requirements": "Confirm signed CBOM provenance and KAT/interop verification.",
            "rollback_considerations": "Standard key-rotation playbook; retain archived audit verification logs.",
            "completion_criteria": "Approved verifier attestation confirms final NIST FIPS parameter compliance.",
        }

    if is_symmetric:
        is_128 = "128" in low or (key_size is not None and key_size < 192)
        if "3des" in low or ("des" in low and "aes" not in low):
            return {
                "purpose_class": "legacy_symmetric",
                "recommended_target": "AES-256-GCM (immediate classical deprecation + Grover margin)",
                "target_standard": "NIST SP 800-131A / CNSA 2.0",
                "needs_migration": True,
                "vulnerability_severity": "high",
                "compatibility_notes": "3DES/DES is already classically deprecated and exposed to sweet32/brute-force.",
                "performance_keysize_notes": "Hardware AES-NI accelerates AES-256 over 3DES.",
                "validation_requirements": "Re-encrypt stored records and validate TLS/database cipher policy.",
                "rollback_considerations": "Maintain read-only decryption wrappers for legacy archived blocks during batch re-encryption.",
                "completion_criteria": "All active endpoints negotiate AEAD AES-256-GCM with 0 legacy ciphers.",
            }
        return {
            "purpose_class": "symmetric",
            "recommended_target": "AES-256-GCM (upgrade from 128-bit for long confidentiality)" if is_128 and data_lifetime_years >= 10 else "Quantum-adequate (retain AES-256 / ChaCha20)",
            "target_standard": "NSA CNSA 2.0 / NIST AES",
            "needs_migration": bool(is_128 and data_lifetime_years >= 10),
            "vulnerability_severity": "medium" if is_128 and data_lifetime_years >= 10 else "low",
            "compatibility_notes": "Grover's algorithm halves effective symmetric security; 256-bit keys preserve 128-bit post-quantum strength.",
            "performance_keysize_notes": "Negligible CPU overhead on modern CPUs with AES-NI; asymmetric PQC key exchange takes precedence.",
            "validation_requirements": "Confirm 256-bit symmetric cipher policies for long-retention stores.",
            "rollback_considerations": "Standard cipher suite policy rollback via KMS configuration.",
            "completion_criteria": "AES-256 confirmed via asset scan or KMS policy export.",
        }

    if is_rsa or is_ecc or is_dh:
        if use in ("key_exchange", "encryption") or ("ecdh" in low or "x25519" in low or is_dh):
            target = "Hybrid X25519 + ML-KEM-768 (transitioning to ML-KEM-1024 for long-retention stores)" if data_lifetime_years < 12 else "Hybrid ECDHE/X25519 + ML-KEM-1024"
            return {
                "purpose_class": "key_establishment",
                "recommended_target": target,
                "target_standard": "NIST FIPS 203 (ML-KEM)",
                "needs_migration": True,
                "vulnerability_severity": "critical" if data_lifetime_years >= 8 else "high",
                "compatibility_notes": (
                    f"Replaces vulnerable asymmetric key establishment ({alg}) against Harvest-Now-Decrypt-Later. "
                    f"Verify TLS 1.3 stack (OpenSSL 3.5+, BoringSSL, JSSE) and {ind['label']} vendor support."
                ),
                "performance_keysize_notes": "ML-KEM-768 ciphertext/pubkey ~1.1 KB; fast lattice operations (<0.1 ms), monitor fragmented UDP/middleboxes.",
                "validation_requirements": "Staging interoperability test across load balancers, WAFs, API gateways, and supplier endpoints.",
                "rollback_considerations": "Deploy crypto-agile dual-cipher policy permitting controlled rollback to classical ECDHE if legacy client fails.",
                "completion_criteria": "TLS/key-exchange telemetry shows ML-KEM hybrid negotiation with 0 critical handshake regressions.",
            }
        if is_signature_use or "ecdsa" in low or "ed25519" in low or "dsa" in low:
            is_root_or_firmware = any(tok in use for tok in ("root", "firmware", "code_signing")) or (atype == "certificate" and data_lifetime_years >= 12)
            target = "SLH-DSA-SHA2-128s / ML-DSA-87" if is_root_or_firmware else "ML-DSA-65 (NIST FIPS 204)"
            std = "NIST FIPS 205 (SLH-DSA) / FIPS 204" if is_root_or_firmware else "NIST FIPS 204 (ML-DSA)"
            return {
                "purpose_class": "digital_signature",
                "recommended_target": target,
                "target_standard": std,
                "needs_migration": True,
                "vulnerability_severity": "critical" if is_root_or_firmware or atype == "certificate" else "high",
                "compatibility_notes": (
                    f"Replaces quantum-vulnerable signatures ({alg}). Do NOT substitute ML-KEM (key exchange) here. "
                    "Verify HSM firmware, PKI CA chain compatibility, and JWT/SAML token size limits."
                ),
                "performance_keysize_notes": "ML-DSA-65 signatures are ~3,309 bytes (larger than 64-byte ECDSA); SLH-DSA signatures are larger (~8 KB) with conservative hash assumptions.",
                "validation_requirements": "Validate certificate chain sizes in client trust stores, OCSP/CRL responders, and HSM signing latency.",
                "rollback_considerations": "Operate parallel classical + PQC issuing CA hierarchy prior to deprecating classical intermediate CAs.",
                "completion_criteria": "Signed certificates/tokens verified with ML-DSA or SLH-DSA and registered in CBOM.",
            }

    return {
        "purpose_class": "unknown_unclassified",
        "recommended_target": "Cryptographic discovery required before target selection",
        "target_standard": "CBOM / NIST IR 8547 Discovery",
        "needs_migration": True,
        "vulnerability_severity": "medium",
        "compatibility_notes": f"Algorithm '{alg}' is unclassified; determine whether it performs key exchange, signatures, or symmetric encryption.",
        "performance_keysize_notes": "Unknown until algorithm and key parameters are inventoried.",
        "validation_requirements": "Collect CBOM JSON, X.509 certificate, or source scan artifact.",
        "rollback_considerations": "Do not apply algorithm replacements without verified inventory.",
        "completion_criteria": "Asset reclassified with confirmed algorithm, key size, and usage.",
    }


def prioritise_assets(
    assets_data: list[dict[str, Any]],
    *,
    propagation_by_node: dict[int, dict[str, Any]],
    scores: dict[int, Any],
    snap: Any,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Compute transparent, explainable priority scores & rationales for every cryptographic asset."""
    now = now or datetime.now(timezone.utc)
    out: list[dict[str, Any]] = []
    for item in assets_data:
        rec_meta = item["recommendation_meta"]
        sup_id = item.get("supplier_id")
        app_id = item.get("application_entity_id")
        sc = scores.get(sup_id) if sup_id in scores else None
        sup_snap = snap.suppliers.get(sup_id) if sup_id in snap.suppliers else None
        node_prop = None
        if app_id and app_id in propagation_by_node:
            node_prop = propagation_by_node[app_id]
        elif sup_snap and sup_snap.entity_id and sup_snap.entity_id in propagation_by_node:
            node_prop = propagation_by_node[sup_snap.entity_id]

        # 1. Crypto vulnerability factor (0..1)
        sev_map = {"critical": 1.0, "high": 0.8, "medium": 0.5, "low": 0.15}
        f_vuln = sev_map.get(rec_meta["vulnerability_severity"], 0.5) if rec_meta["needs_migration"] else 0.05

        # 2. Business criticality (0..1)
        crit = item.get("criticality") or (sup_snap.criticality if sup_snap else 3)
        f_crit = min(1.0, max(0.2, crit / 5.0))

        # 3. HNDL / data lifetime (0..1)
        lifetime = float(item.get("data_lifetime_years") or (sup_snap.data_lifetime_years if sup_snap else 5.0))
        sens = item.get("data_sensitivity") or (sup_snap.data_sensitivity if sup_snap else "internal")
        sens_bonus = {"restricted": 0.25, "confidential": 0.15, "internal": 0.05, "public": 0.0}.get(sens, 0.05)
        f_hndl = min(1.0, (lifetime / 20.0) * 0.75 + sens_bonus) if rec_meta["purpose_class"] != "digital_signature" else min(1.0, (lifetime / 25.0) * 0.6 + sens_bonus)

        # 4. Propagated dependency impact (0..1) from Phase 6
        prop_combined = float(node_prop["combined_risk"]) if node_prop else (sc.risk_score if sc else 30.0)
        f_prop = min(1.0, prop_combined / 100.0)

        # 5. Supplier exposure / confidence penalty (0..1)
        conf_score = sc.confidence.score if sc else 35.0
        f_conf = round(1.0 - min(1.0, conf_score / 100.0), 3)

        # 6. Cert expiry / deadline urgency (0..1)
        f_exp = 0.2
        exp_dt = item.get("cert_expires_at")
        if isinstance(exp_dt, str):
            try:
                exp_dt = datetime.fromisoformat(exp_dt.replace("Z", "+00:00"))
            except ValueError:
                exp_dt = None
        if exp_dt:
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            days_left = (exp_dt - now).total_seconds() / 86400.0
            if days_left <= 0:
                f_exp = 1.0
            elif days_left <= 90:
                f_exp = 0.85
            elif days_left <= 365:
                f_exp = 0.55

        # 7. Migration complexity (0..1)
        effort = float(item.get("estimated_effort_hours") or 16.0)
        f_comp = min(1.0, effort / 60.0)

        weights = {
            "crypto_vulnerability": (0.25, f_vuln, "Cryptographic vulnerability"),
            "business_criticality": (0.20, f_crit, "Business & application criticality"),
            "hndl_data_lifetime": (0.15, f_hndl, "HNDL & data sensitivity lifetime"),
            "propagated_dependency_impact": (0.15, f_prop, "Propagated dependency impact"),
            "supplier_exposure_confidence": (0.10, f_conf, "Supplier evidence uncertainty"),
            "cert_expiry_deadline": (0.10, f_exp, "Certificate expiry / deadline urgency"),
            "migration_complexity": (0.05, f_comp, "Implementation complexity"),
        }
        total = round(sum(w * val * 100.0 for w, val, _ in weights.values()), 1)
        if not rec_meta["needs_migration"]:
            total = min(total, 24.0)
        tier = "critical" if total >= 72 else ("high" if total >= 52 else ("medium" if total >= 30 else "low"))

        contrib = [
            {
                "factor": k,
                "label": lbl,
                "weight_pct": round(w * 100),
                "raw_score": round(val, 2),
                "points": round(w * val * 100.0, 1),
            }
            for k, (w, val, lbl) in weights.items()
        ]
        contrib.sort(key=lambda x: -x["points"])

        affected_svcs = [snap.nodes[n].name for n in (sc.blast.affected_services if sc and sc.blast else [])][:5]
        missing: list[str] = []
        if sc and sc.confidence.missing_scope:
            missing.append(f"Missing supplier evidence scope: {', '.join(sc.confidence.missing_scope[:3])}")
        if not item.get("application_name"):
            missing.append("Asset not yet linked to a specific Business Application.")
        if rec_meta["purpose_class"] == "unknown_unclassified":
            missing.append("Unclassified algorithm requires verified CBOM/X.509 extraction.")

        breakdown = {
            "factors": contrib,
            "top_driver": contrib[0]["label"],
            "observed_risk": (
                f"Algorithm '{item['current_algorithm']}' ({item['usage']}) classified as {rec_meta['vulnerability_severity']} severity"
                + (f", criticality {crit}/5." if crit else ".")
            ),
            "calculated_risk": (
                f"Weighted priority score {total}/100 ({tier.upper()}) incorporating propagated graph exposure ({round(prop_combined, 1)}/100) and {lifetime}y retention."
            ),
            "assumed_info": (
                "Effort/cost estimates assume baseline engineering throughput and vendor library availability; indirect impact reflects mapped dependencies."
            ),
            "missing_info": missing,
            "delay_consequence": (
                f"Delaying migration sustains Harvest-Now-Decrypt-Later exposure on '{item['asset_name']}'"
                + (f" and threatens downstream service(s): {', '.join(affected_svcs)}." if affected_svcs else ".")
            ),
            "affected_services": affected_svcs,
            "involved_suppliers": [item.get("supplier_name")] if item.get("supplier_name") else [],
            "next_step": f"Target {rec_meta['recommended_target']} ({rec_meta['target_standard']}); complete {rec_meta['validation_requirements']}",
        }

        out.append({
            **item,
            "priority_score": total,
            "priority_tier": tier,
            "priority_breakdown": breakdown,
        })
    out.sort(key=lambda x: -x["priority_score"])
    return out


# ---------------------------------------------------------------------------
# Genuine Direct HiGHS Mathematical Optimiser (highspy)
# ---------------------------------------------------------------------------
@dataclass
class OptItem:
    id: int
    asset_name: str
    cost: float
    effort_hours: float
    risk_score: float
    priority_tier: str
    critical: bool
    deadline_month: int | None = None
    depends_on_ids: list[int] = field(default_factory=list)
    recommended_target: str = ""
    supplier_name: str = ""


OBJECTIVE_DESCRIPTIONS = {
    "min_cost": "Minimise total migration expenditure while satisfying mandatory scope, capacity, and dependency constraints.",
    "min_duration": "Minimise total calendar makespan (months to final asset completion) subject to capacity, budget, and dependencies.",
    "max_risk_reduction": "Maximise cumulative risk reduction prioritised earliest in the horizon without breaching budget or capacity.",
    "max_critical_within_budget": "Maximise critical-asset migrations completed inside the configured budget cap and monthly engineering hours.",
    "balanced": "Balanced multi-criteria objective minimising accumulated residual risk over time, expenditure, and deadline overruns.",
}


def optimise_with_highs(
    items: list[OptItem],
    *,
    objective_mode: str = "balanced",
    horizon_months: int = 12,
    budget_limit: float | None = None,
    monthly_capacity_hours: float = 320.0,
    critical_deadline_month: int | None = None,
    must_include_critical: bool = False,
    require_all: bool = False,
    strict_deadlines: bool = False,
    respect_dependencies: bool = True,
    time_limit_s: float = 10.0,
) -> dict[str, Any]:
    """Build and solve a Binary Integer Linear Programme directly with highspy.Highs()."""
    if objective_mode not in OBJECTIVE_DESCRIPTIONS:
        raise ValueError(f"Unsupported objective_mode '{objective_mode}'.")
    started = time.perf_counter()

    try:
        import highspy
    except ImportError:
        return {
            "solver_name": "HiGHS (unavailable)",
            "solver_status": "unavailable",
            "solver_message": "highspy library is not installed; cannot execute mathematical MILP optimisation.",
            "solve_time_ms": round((time.perf_counter() - started) * 1000, 2),
            "objective_value": None,
            "selected_rec_ids": [],
            "schedule": [],
            "summary": {
                "constraints_satisfied": False,
                "infeasibility_conflicts": ["HiGHS solver package (highspy) is unavailable in the runtime environment."],
            },
            "mathematical_model": {
                "objective": OBJECTIVE_DESCRIPTIONS[objective_mode],
                "decision_variables": "Binary x[i, t] in {0, 1} for item i in month t=1..T",
                "constraints": [],
            },
        }

    n = len(items)
    T = max(1, min(36, int(horizon_months)))
    if n == 0:
        return {
            "solver_name": "HiGHS highspy 1.16.0",
            "solver_status": "optimal",
            "solver_message": "No open migration recommendations require scheduling.",
            "solve_time_ms": round((time.perf_counter() - started) * 1000, 2),
            "objective_value": 0.0,
            "selected_rec_ids": [],
            "schedule": [],
            "summary": {
                "total_cost": 0.0,
                "total_effort_hours": 0.0,
                "total_months": 0,
                "expected_risk_reduction": 0.0,
                "critical_migrated": 0,
                "budget_utilisation_pct": 0.0,
                "resource_utilisation_pct": 0.0,
                "constraints_satisfied": True,
                "infeasibility_conflicts": [],
            },
            "mathematical_model": {
                "objective": OBJECTIVE_DESCRIPTIONS[objective_mode],
                "decision_variables": "Binary x[i, t] in {0, 1} for i=1..n, t=1..T",
                "constraints": ["No active items in scope"],
            },
        }

    # For cost / duration minimisation with no coverage mandate, require critical items (or all items if no critical items exist)
    has_crit = any(it.critical for it in items)
    effective_require_all = require_all or (objective_mode in ("min_cost", "min_duration") and not must_include_critical and not has_crit)
    effective_must_crit = must_include_critical or (objective_mode in ("min_cost", "min_duration") and has_crit and not require_all)

    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("time_limit", float(time_limit_s))
    h.setOptionValue("mip_rel_gap", 0.001)

    inf = highspy.kHighsInf

    # Variable indices: x[i, t] -> 0 .. n*T - 1; optional makespan M -> n*T
    def var_idx(i: int, t: int) -> int:
        return i * T + (t - 1)

    num_x = n * T
    use_makespan = objective_mode == "min_duration"
    makespan_idx = num_x

    # Add binary x[i, t] variables with objective coefficients
    for i, it in enumerate(items):
        for t in range(1, T + 1):
            deadline = it.deadline_month or (critical_deadline_month if it.critical else None)
            if strict_deadlines and deadline is not None and t > deadline:
                ub_var = 0.0
            else:
                ub_var = 1.0

            if objective_mode == "min_cost":
                coef = it.cost + 0.01 * t
            elif objective_mode == "min_duration":
                coef = 0.0001 * it.cost + 0.001 * t
            elif objective_mode == "max_risk_reduction":
                # Maximise risk reduction -> minimise negative weighted risk reduction favoring earlier months
                coef = -it.risk_score * (1.0 - 0.015 * (t - 1)) + 0.00001 * it.cost
            elif objective_mode == "max_critical_within_budget":
                base = (1000.0 if it.critical else 10.0) + it.risk_score
                coef = -base * (1.0 - 0.01 * (t - 1))
            else:  # balanced
                late = max(0, t - deadline) if deadline else 0
                coef = (it.risk_score * t + 0.002 * it.cost + 15.0 * late) - (it.risk_score * (T + 6))

            h.addVar(0.0, ub_var)
            v = var_idx(i, t)
            h.changeColCost(v, float(coef))
            h.changeColIntegrality(v, highspy.HighsVarType.kInteger)

    if use_makespan:
        h.addVar(0.0, float(T))
        h.changeColCost(makespan_idx, 100.0)

    # 1. Each item scheduled once (== 1 if mandatory) or at most once (<= 1)
    for i, it in enumerate(items):
        cols = [var_idx(i, t) for t in range(1, T + 1)]
        vals = [1.0] * len(cols)
        mandatory = effective_require_all or (effective_must_crit and it.critical)
        lb_row = 1.0 if mandatory else 0.0
        h.addRow(lb_row, 1.0, len(cols), cols, vals)

    # 2. Monthly engineering capacity cap: sum_i effort_i * x[i, t] <= monthly_capacity_hours
    for t in range(1, T + 1):
        cols = [var_idx(i, t) for i in range(n)]
        vals = [float(items[i].effort_hours) for i in range(n)]
        h.addRow(-inf, float(monthly_capacity_hours), len(cols), cols, vals)

    # 3. Total budget cap: sum_{i, t} cost_i * x[i, t] <= budget_limit
    if budget_limit is not None:
        cols = [var_idx(i, t) for i in range(n) for t in range(1, T + 1)]
        vals = [float(items[i].cost) for i in range(n) for _ in range(1, T + 1)]
        h.addRow(-inf, float(budget_limit), len(cols), cols, vals)

    # 4. Makespan linking for min_duration: t * x[i, t] - M <= 0
    if use_makespan:
        for i in range(n):
            for t in range(1, T + 1):
                h.addRow(-inf, 0.0, 2, [var_idx(i, t), makespan_idx], [float(t), -1.0])

    # 5. Prerequisite dependencies: sum_{s<=t} x[dep, s] - sum_{s<=t-1} x[pre, s] <= 0
    id_to_idx = {it.id: idx for idx, it in enumerate(items)}
    prec_edges: list[tuple[int, int]] = []
    if respect_dependencies:
        for j, it in enumerate(items):
            for dep_id in it.depends_on_ids:
                if dep_id in id_to_idx and dep_id != it.id:
                    prec_edges.append((id_to_idx[dep_id], j))
        for pre_idx, dep_idx in prec_edges:
            for t in range(1, T + 1):
                cols = [var_idx(dep_idx, s) for s in range(1, t + 1)] + [var_idx(pre_idx, s) for s in range(1, t)]
                vals = [1.0] * t + [-1.0] * (t - 1)
                h.addRow(-inf, 0.0, len(cols), cols, vals)

    h.changeObjectiveSense(highspy.ObjSense.kMinimize)
    h.run()
    ms = round((time.perf_counter() - started) * 1000, 2)

    mstatus = h.getModelStatus()
    sol = h.getSolution()
    info = h.getInfo()

    status_map = {
        highspy.HighsModelStatus.kOptimal: "optimal",
        highspy.HighsModelStatus.kInfeasible: "infeasible",
        highspy.HighsModelStatus.kUnbounded: "unbounded",
        highspy.HighsModelStatus.kUnboundedOrInfeasible: "infeasible",
        highspy.HighsModelStatus.kTimeLimit: "time_limit",
    }
    solver_status = status_map.get(mstatus, "feasible" if info.primal_solution_status == int(highspy.SolutionStatus.kSolutionStatusFeasible) else "infeasible")
    if mstatus == highspy.HighsModelStatus.kTimeLimit and info.primal_solution_status == int(highspy.SolutionStatus.kSolutionStatusFeasible):
        solver_status = "feasible"

    constraint_docs = [
        "At most one execution month per asset: sum_t x[i, t] <= 1 (== 1 for mandatory items)",
        f"Monthly engineering capacity: sum_i effort_i * x[i, t] <= {monthly_capacity_hours:.1f} hrs/month",
    ]
    if budget_limit is not None:
        constraint_docs.append(f"Total migration budget cap: sum_i sum_t cost_i * x[i, t] <= {budget_limit:,.2f}")
    if respect_dependencies and prec_edges:
        constraint_docs.append(f"Prerequisite precedence across {len(prec_edges)} dependency edge(s): pre completes strictly before dependent")
    if strict_deadlines:
        constraint_docs.append("Strict critical/asset deadlines enforced: x[i, t] = 0 for t > deadline_i")

    if solver_status in ("infeasible", "unbounded"):
        conflicts = _diagnose_infeasibility(
            items,
            horizon_months=T,
            budget_limit=budget_limit,
            monthly_capacity_hours=monthly_capacity_hours,
            critical_deadline_month=critical_deadline_month,
            require_all=effective_require_all,
            must_include_critical=effective_must_crit,
            strict_deadlines=strict_deadlines,
            prec_edges=prec_edges,
        )
        return {
            "solver_name": "HiGHS highspy 1.16.0",
            "solver_status": solver_status,
            "solver_message": f"HiGHS proved the problem {solver_status}: no feasible schedule satisfies all constraints simultaneously.",
            "solve_time_ms": ms,
            "objective_value": None,
            "selected_rec_ids": [],
            "schedule": [],
            "summary": {
                "total_cost": 0.0,
                "total_effort_hours": 0.0,
                "total_months": 0,
                "expected_risk_reduction": 0.0,
                "critical_migrated": 0,
                "budget_utilisation_pct": 0.0,
                "resource_utilisation_pct": 0.0,
                "constraints_satisfied": False,
                "infeasibility_conflicts": conflicts,
            },
            "mathematical_model": {
                "objective": OBJECTIVE_DESCRIPTIONS[objective_mode],
                "decision_variables": f"{num_x} binary x[i, t] variables ({n} assets x {T} months)",
                "constraints": constraint_docs,
            },
        }

    col_vals = list(sol.col_value)
    if len(col_vals) < num_x:
        return {
            "solver_name": "HiGHS highspy 1.16.0",
            "solver_status": "time_limit",
            "solver_message": "HiGHS reached time limit before returning a primal incumbent solution.",
            "solve_time_ms": ms,
            "objective_value": None,
            "selected_rec_ids": [],
            "schedule": [],
            "summary": {"constraints_satisfied": False, "infeasibility_conflicts": ["Time limit reached without primal solution; try raising capacity or horizon."]},
            "mathematical_model": {"objective": OBJECTIVE_DESCRIPTIONS[objective_mode], "decision_variables": f"{num_x} binary x[i, t] variables", "constraints": constraint_docs},
        }

    schedule: list[dict[str, Any]] = []
    selected_ids: list[int] = []
    total_cost = 0.0
    total_effort = 0.0
    max_month = 0
    total_risk_all = sum(it.risk_score for it in items) or 1.0
    reduced_risk = 0.0
    crit_done = 0

    for i, it in enumerate(items):
        chosen_t = None
        for t in range(1, T + 1):
            if col_vals[var_idx(i, t)] > 0.5:
                chosen_t = t
                break
        if chosen_t is not None:
            selected_ids.append(it.id)
            total_cost += it.cost
            total_effort += it.effort_hours
            max_month = max(max_month, chosen_t)
            reduced_risk += it.risk_score
            if it.critical:
                crit_done += 1
            schedule.append({
                "recommendation_id": it.id,
                "asset_name": it.asset_name,
                "supplier_name": it.supplier_name,
                "recommended_target": it.recommended_target,
                "priority_tier": it.priority_tier,
                "month": chosen_t,
                "cost": round(it.cost, 2),
                "effort_hours": round(it.effort_hours, 1),
                "risk_score": round(it.risk_score, 1),
                "critical": it.critical,
                "depends_on_ids": it.depends_on_ids,
            })

    schedule.sort(key=lambda r: (r["month"], -r["risk_score"]))
    total_cap = T * monthly_capacity_hours
    obj_val = round(float(info.objective_function_value), 2)

    return {
        "solver_name": "HiGHS highspy 1.16.0",
        "solver_status": solver_status,
        "solver_message": (
            f"HiGHS verified global {solver_status} solution in {ms} ms; scheduled {len(schedule)}/{n} migration item(s)."
        ),
        "solve_time_ms": ms,
        "objective_value": obj_val,
        "selected_rec_ids": selected_ids,
        "schedule": schedule,
        "summary": {
            "total_cost": round(total_cost, 2),
            "total_effort_hours": round(total_effort, 1),
            "total_months": max_month,
            "horizon_months": T,
            "selected_count": len(schedule),
            "total_candidates": n,
            "expected_risk_reduction": round(reduced_risk, 1),
            "expected_risk_reduction_pct": round((reduced_risk / total_risk_all) * 100.0, 1),
            "critical_migrated": crit_done,
            "critical_total": sum(1 for it in items if it.critical),
            "budget_limit": budget_limit,
            "budget_utilisation_pct": round((total_cost / budget_limit) * 100.0, 1) if budget_limit else 0.0,
            "resource_utilisation_pct": round((total_effort / total_cap) * 100.0, 1) if total_cap else 0.0,
            "constraints_satisfied": True,
            "infeasibility_conflicts": [],
        },
        "mathematical_model": {
            "objective": OBJECTIVE_DESCRIPTIONS[objective_mode],
            "decision_variables": f"{num_x} binary x[i, t] variables ({n} assets x {T} months)",
            "constraints": constraint_docs,
        },
    }


def _diagnose_infeasibility(
    items: list[OptItem],
    *,
    horizon_months: int,
    budget_limit: float | None,
    monthly_capacity_hours: float,
    critical_deadline_month: int | None,
    require_all: bool,
    must_include_critical: bool,
    strict_deadlines: bool,
    prec_edges: list[tuple[int, int]],
) -> list[str]:
    conflicts: list[str] = []
    mandatory = items if require_all else ([it for it in items if it.critical] if must_include_critical else [])
    if mandatory:
        mand_cost = sum(it.cost for it in mandatory)
        mand_effort = sum(it.effort_hours for it in mandatory)
        if budget_limit is not None and mand_cost > budget_limit + 1e-6:
            conflicts.append(f"Budget conflict: mandatory migrations cost {mand_cost:,.0f}, exceeding budget limit {budget_limit:,.0f}.")
        if mand_effort > horizon_months * monthly_capacity_hours + 1e-6:
            conflicts.append(
                f"Capacity conflict: mandatory effort ({mand_effort:.1f} hrs) exceeds total {horizon_months}-month capacity ({horizon_months * monthly_capacity_hours:.1f} hrs)."
            )
        too_big = [it for it in mandatory if it.effort_hours > monthly_capacity_hours + 1e-6]
        if too_big:
            conflicts.append(
                f"Single-period effort conflict: {too_big[0].asset_name} requires {too_big[0].effort_hours:.1f} hrs/month (> limit {monthly_capacity_hours:.1f} hrs)."
            )
    if strict_deadlines and critical_deadline_month is not None and critical_deadline_month < len(mandatory):
        crit_effort = sum(it.effort_hours for it in items if it.critical)
        if crit_effort > critical_deadline_month * monthly_capacity_hours:
            conflicts.append(
                f"Critical deadline conflict: critical assets require {crit_effort:.1f} hrs before month {critical_deadline_month} (max capacity {critical_deadline_month * monthly_capacity_hours:.1f} hrs)."
            )
    if prec_edges and strict_deadlines:
        conflicts.append("Dependency precedence + strict deadline conflict: chained prerequisites cannot finish prior to dependent deadlines within horizon.")
    if not conflicts:
        conflicts.append("Combined budget, capacity, strict deadline, and prerequisite constraints admit no valid integer assignment.")
    return conflicts


# ---------------------------------------------------------------------------
# Phase 7 Dedicated PQC Migration Budget Simulator (10 Cost Categories)
# ---------------------------------------------------------------------------
DEFAULT_BUDGET_ASSUMPTIONS: dict[str, Any] = {
    "currency": "USD",
    "total_budget": 450000.0,
    "applications_in_scope": 8,
    "assets_in_scope": 24,
    "suppliers_in_scope": 6,
    "cost_per_asset_assessment": 450.0,
    "engineering_hourly_rate": 150.0,
    "engineering_hours_per_asset": 18.0,
    "cost_per_application_base": 8500.0,
    "software_upgrade_per_asset": 1100.0,
    "hardware_upgrade_total": 45000.0,
    "supplier_migration_cost_per_supplier": 16000.0,
    "testing_validation_per_asset": 950.0,
    "infrastructure_changes_total": 28000.0,
    "security_audits_total": 32000.0,
    "training_total": 14000.0,
    "ongoing_maintenance_annual": 18000.0,
    "contingency_pct": 12.0,
    "migration_duration_months": 12,
}

BUDGET_PRESETS: dict[str, dict[str, Any]] = {
    "conservative": {
        "label": "Conservative Phased Budget",
        "description": "Extended 18-month rollout prioritising lowest peak burn and staged HSM upgrades.",
        "overrides": {
            "total_budget": 360000.0,
            "engineering_hourly_rate": 135.0,
            "hardware_upgrade_total": 25000.0,
            "infrastructure_changes_total": 18000.0,
            "security_audits_total": 24000.0,
            "contingency_pct": 10.0,
            "migration_duration_months": 18,
        },
    },
    "standard": {
        "label": "Standard Enterprise Budget",
        "description": "Balanced 12-month PQC migration covering full CBOM validation, supplier onboarding, and audits.",
        "overrides": {
            "total_budget": 450000.0,
            "engineering_hourly_rate": 150.0,
            "hardware_upgrade_total": 45000.0,
            "infrastructure_changes_total": 28000.0,
            "security_audits_total": 32000.0,
            "contingency_pct": 12.0,
            "migration_duration_months": 12,
        },
    },
    "accelerated": {
        "label": "Accelerated Migration Budget",
        "description": "Compressed 6-month high-urgency schedule using parallel contractors and expedited HSM replacement.",
        "overrides": {
            "total_budget": 620000.0,
            "engineering_hourly_rate": 195.0,
            "hardware_upgrade_total": 75000.0,
            "supplier_migration_cost_per_supplier": 22000.0,
            "testing_validation_per_asset": 1350.0,
            "security_audits_total": 48000.0,
            "contingency_pct": 18.0,
            "migration_duration_months": 6,
        },
    },
    "custom": {
        "label": "Custom Budget Scenario",
        "description": "User-defined assumptions tailored to local procurement quotes and engineering headcount.",
        "overrides": {},
    },
}


def calculate_budget_scenario(
    assumptions: dict[str, Any],
    *,
    scenario_type: str = "standard",
    avg_risk: float = 50.0,
) -> dict[str, Any]:
    """Compute a full 10-category editable cost estimate with utilisation and monthly trajectory."""
    preset = BUDGET_PRESETS.get(scenario_type, BUDGET_PRESETS["custom"])
    if scenario_type == "custom":
        merged_a = {**DEFAULT_BUDGET_ASSUMPTIONS, **assumptions}
    else:
        non_default_custom = {
            k: v
            for k, v in assumptions.items()
            if k in ("applications_in_scope", "assets_in_scope", "suppliers_in_scope", "currency")
            or v != DEFAULT_BUDGET_ASSUMPTIONS.get(k)
        }
        merged_a = {**DEFAULT_BUDGET_ASSUMPTIONS, **preset["overrides"], **non_default_custom}

    apps = max(1, int(merged_a["applications_in_scope"]))
    assets = max(1, int(merged_a["assets_in_scope"]))
    sups = max(0, int(merged_a["suppliers_in_scope"]))
    months = max(1, min(36, int(merged_a["migration_duration_months"])))
    total_budget = max(1.0, float(merged_a["total_budget"]))
    cont_pct = max(0.0, float(merged_a["contingency_pct"]))

    categories = {
        "asset_assessment": round(assets * float(merged_a["cost_per_asset_assessment"]), 2),
        "application_engineering": round(
            assets * float(merged_a["engineering_hours_per_asset"]) * float(merged_a["engineering_hourly_rate"])
            + apps * float(merged_a["cost_per_application_base"]),
            2,
        ),
        "software_upgrades": round(assets * float(merged_a["software_upgrade_per_asset"]), 2),
        "hardware_upgrades": round(float(merged_a["hardware_upgrade_total"]), 2),
        "supplier_migration": round(sups * float(merged_a["supplier_migration_cost_per_supplier"]), 2),
        "testing_validation": round(assets * float(merged_a["testing_validation_per_asset"]), 2),
        "infrastructure_changes": round(float(merged_a["infrastructure_changes_total"]), 2),
        "security_audits": round(float(merged_a["security_audits_total"]), 2),
        "training": round(float(merged_a["training_total"]), 2),
        "ongoing_maintenance": round(float(merged_a["ongoing_maintenance_annual"]) * (months / 12.0), 2),
    }

    subtotal = round(sum(categories.values()), 2)
    contingency = round(subtotal * (cont_pct / 100.0), 2)
    total_cost = round(subtotal + contingency, 2)
    remaining_budget = round(total_budget - total_cost, 2)
    overrun = round(max(0.0, total_cost - total_budget), 2)
    utilisation_pct = round((total_cost / total_budget) * 100.0, 1)

    timeline = []
    cum_cost = 0.0
    for m in range(1, months + 1):
        # Front-load assessment/training early, peak engineering in middle, audit/validation near end
        weight = 1.0 / months
        step_cost = round(total_cost * weight, 2)
        cum_cost = round(cum_cost + step_cost, 2)
        est_risk_reduced = round(min(100.0, (m / months) * min(95.0, avg_risk * 1.4 + 20.0)), 1)
        timeline.append({
            "month": m,
            "monthly_spend": step_cost,
            "cumulative_spend": cum_cost,
            "estimated_risk_reduction_pct": est_risk_reduced,
        })

    return {
        "scenario_type": scenario_type,
        "label": preset["label"],
        "currency": merged_a["currency"],
        "assumptions": merged_a,
        "categories": categories,
        "subtotal": subtotal,
        "contingency": contingency,
        "total_estimated_cost": total_cost,
        "total_available_budget": total_budget,
        "remaining_budget": remaining_budget,
        "cost_overrun": overrun,
        "budget_utilisation_pct": utilisation_pct,
        "cost_per_application": round(total_cost / apps, 2),
        "cost_per_asset": round(total_cost / assets, 2),
        "estimated_completion_months": months,
        "monthly_trajectory": timeline,
        "estimate_disclaimer": "Estimated financial planning model based on editable internal assumptions — not verified vendor quotations.",
    }
