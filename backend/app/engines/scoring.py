"""Ecosystem Risk Intelligence Engine and readiness status derivation.

Risk Score (0-100) = 100 x sum(w_i x f_i) / sum(w_i)  — a configurable, explainable weighted model.
It is NOT an official NIST (or any other standards body) formula.

Factors f_i (each 0..1):
  crypto_exposure       share of known assets that are open quantum-vulnerable (internet-facing weighted
                        1.5x); unknown inventory = 0.7
  business_criticality  supplier criticality / 5
  downstream_impact     structural blast-radius factor (criticality-weighted reach of downstream services)
  lifetime_urgency      Mosca margin mapped to 0..1
  internet_exposure     share of open vulnerable assets that are internet-facing
  evidence_uncertainty  1 - confidence/100
  migration_complexity  1 - exp(-open_assets/30), +0.15 for identity/PKI/payment categories
  deadline_proximity    closeness of (or overrun of) the committed migration milestone
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import confidence as conf_engine
from . import graph as graph_engine
from . import lifetime as life_engine
from .model import Snapshot, SupplierSnap

FACTOR_LABELS = {
    "crypto_exposure": "Cryptographic exposure",
    "business_criticality": "Business criticality",
    "downstream_impact": "Downstream dependency impact",
    "lifetime_urgency": "Record-lifetime urgency (Mosca)",
    "internet_exposure": "Internet exposure",
    "evidence_uncertainty": "Evidence uncertainty",
    "migration_complexity": "Migration complexity",
    "deadline_proximity": "Deadline proximity",
}

STATUS_LABELS = {
    "verified_ready": "Verified Ready",
    "migration_in_progress": "Migration in Progress",
    "classical_crypto_detected": "Classical Cryptography Detected",
    "evidence_incomplete": "Evidence Incomplete",
    "high_risk_dependency": "High-Risk Dependency",
    "reassessment_required": "Reassessment Required",
    "not_yet_assessed": "Not Yet Assessed",
}

COMPLEX_CATEGORIES = {"identity_provider", "certificate_authority", "payment_gateway"}


@dataclass
class SupplierScore:
    supplier_id: int
    risk_score: float
    risk_category: str
    factors: list[dict]
    confidence: conf_engine.ConfidenceResult
    lifetime: life_engine.SupplierLifetime
    blast: graph_engine.BlastResult | None
    status: str
    readiness_score: float
    migration_progress: float
    open_vulnerable: int
    vulnerable_total: int
    asset_total: int
    recommended_actions: list[str] = field(default_factory=list)
    explanation: str = ""


def crypto_exposure(s: SupplierSnap) -> float:
    if not s.assets:
        return 0.7
    total = sum(1.5 if a.exposure == "internet" else 1.0 for a in s.assets)
    open_w = sum(1.5 if a.exposure == "internet" else 1.0 for a in s.assets if a.open_vulnerability)
    return open_w / total if total else 0.0


def _internet_exposure(s: SupplierSnap) -> float:
    open_assets = [a for a in s.assets if a.open_vulnerability]
    if not s.assets:
        return 0.7 if s.internet_exposed else 0.35
    if not open_assets:
        return 0.0
    return sum(1 for a in open_assets if a.exposure == "internet") / len(open_assets)


def _complexity(s: SupplierSnap) -> float:
    n = sum(1 for a in s.assets if a.open_vulnerability) if s.assets else 15
    base = 1 - math.exp(-n / 30)
    if s.category in COMPLEX_CATEGORIES:
        base += 0.15
    return min(1.0, base)


def _deadline(s: SupplierSnap, snap: Snapshot) -> tuple[float, str]:
    open_n = sum(1 for a in s.assets if a.open_vulnerability) if s.assets else 1
    if open_n == 0:
        return 0.0, "No open vulnerable assets"
    if not s.migration_target_date:
        return 0.6, "No committed PQC migration milestone"
    months = (s.migration_target_date - snap.now.date()).days / 30.4
    if months < 0:
        return 1.0, f"Migration milestone missed by {abs(months):.0f} month(s)"
    return max(0.0, min(1.0, 1 - months / 36)), f"{months:.0f} month(s) to committed milestone"


def categorise(score: float, thresholds: dict) -> str:
    if score >= thresholds["critical"]:
        return "critical"
    if score >= thresholds["high"]:
        return "high"
    if score >= thresholds["medium"]:
        return "medium"
    return "low"


def _readiness(s: SupplierSnap) -> tuple[float, float, int, int]:
    if not s.assets:
        return 0.0, 0.0, 0, 0
    vulnerable = [a for a in s.assets if a.quantum_vulnerable]
    open_v = [a for a in vulnerable if a.open_vulnerability]
    ready = len(s.assets) - len(open_v)
    readiness = 100 * ready / len(s.assets)
    if vulnerable:
        done = sum(1 for a in vulnerable if a.migration_status in ("migrated", "verified"))
        prog = sum(1 for a in vulnerable if a.migration_status == "in_progress")
        progress = 100 * (done + 0.5 * prog) / len(vulnerable)
    else:
        progress = 100.0
    return round(readiness, 1), round(progress, 1), len(open_v), len(vulnerable)


def derive_status(s: SupplierSnap, snap: Snapshot, risk_cat: str, conf: conf_engine.ConfidenceResult, blast, open_v: int, progress: float) -> str:
    if not s.assessed and not s.evidence and not s.assets:
        return "not_yet_assessed"
    independent = any(
        c.status == "valid" and c.verification_status == "verified" and c.evidence_type in ("independent_audit", "technical_scan", "compatibility_test")
        for c in conf.contributions
    )
    if s.assets and open_v == 0 and conf.level == "high" and independent and not conf.contradictions:
        return "verified_ready"
    if risk_cat == "critical" and blast is not None and blast.structural_factor >= 0.5:
        return "high_risk_dependency"
    overdue = s.next_assessment_at is not None and s.next_assessment_at < snap.now
    all_expired = bool(s.evidence) and conf.expired_count == len(s.evidence)
    if overdue or all_expired:
        return "reassessment_required"
    if conf.level in ("low", "unknown"):
        return "evidence_incomplete"
    if 0 < progress < 100:
        return "migration_in_progress"
    if open_v > 0:
        return "classical_crypto_detected"
    return "evidence_incomplete"


def recommended_actions(s: SupplierSnap, conf, life, blast, deadline_note: str, open_v: int, status: str) -> list[str]:
    acts: list[str] = []
    if status == "not_yet_assessed":
        acts.append("Invite supplier to complete the PQC readiness questionnaire and share a CBOM")
    if conf.level in ("unknown", "low"):
        acts.append("Request independent evidence (authorised technical scan or third-party audit) to raise confidence")
    if conf.expired_count:
        acts.append(f"Request refreshed evidence — {conf.expired_count} item(s) expired")
    for c in conf.contradictions[:2]:
        acts.append(f"Resolve contradiction: {c}")
    if conf.missing_scope:
        acts.append("Close evidence gaps: " + ", ".join(m.replace("_", " ") for m in conf.missing_scope))
    if life.urgency in ("critical", "high") and open_v:
        acts.append("Prioritise migration of HNDL-sensitive key establishment to ML-KEM (hybrid during transition)")
    if any(a.open_vulnerability and a.usage in ("signature", "authentication") for a in s.assets):
        acts.append("Plan signature/PKI migration to ML-DSA (FIPS 204); consider SLH-DSA (FIPS 205) for long-lived roots")
    if "No committed" in deadline_note:
        acts.append("Obtain a committed, dated PQC migration milestone from the supplier")
    elif "missed" in deadline_note:
        acts.append(f"Escalate: {deadline_note}")
    if blast is not None and blast.spof_for:
        acts.append(f"Evaluate redundancy — single point of failure for {len(blast.spof_for)} critical service(s)/application(s)")
    if any(c.result == "fail" for c in s.compat):
        acts.append("Re-run failed PQC compatibility tests after supplier remediation")
    if status == "verified_ready":
        acts.append("Maintain readiness: keep evidence fresh and reassess on schedule")
    # de-duplicate, keep order
    seen, out = set(), []
    for a in acts:
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out[:7]


def score_all(snap: Snapshot, z_override: float | None = None) -> dict[int, SupplierScore]:
    g = graph_engine.build_graph(snap, exclude_unavailable=True)
    z = life_engine.active_z(snap.lifetime_scenario, z_override)
    bands = snap.lifetime_scenario["urgency_bands"]
    weights = snap.risk_weights
    wsum = sum(weights.values()) or 1.0
    results: dict[int, SupplierScore] = {}
    for s in snap.suppliers.values():
        conf = conf_engine.compute_confidence(s, snap.now, snap.confidence_config)
        life = life_engine.assess_supplier(s, z, bands)
        exposure = crypto_exposure(s)
        blast = None
        if s.entity_id and s.entity_id in g.nodes:
            blast = graph_engine.blast_radius(g, s.entity_id, exposure, snap.blast_config)
        deadline_f, deadline_note = _deadline(s, snap)
        f = {
            "crypto_exposure": exposure,
            "business_criticality": s.criticality / 5,
            "downstream_impact": blast.structural_factor if blast else 0.0,
            "lifetime_urgency": life.urgency_factor,
            "internet_exposure": _internet_exposure(s),
            "evidence_uncertainty": 1 - conf.score / 100,
            "migration_complexity": _complexity(s),
            "deadline_proximity": deadline_f,
        }
        notes = {
            "crypto_exposure": "Inventory unknown — treated as substantially exposed" if not s.assets else f"{sum(1 for a in s.assets if a.open_vulnerability)}/{len(s.assets)} assets open quantum-vulnerable",
            "business_criticality": f"Criticality {s.criticality}/5",
            "downstream_impact": f"Reaches {len(blast.affected_services)} business service(s), {len(blast.affected_applications)} application(s)" if blast else "Not mapped in ecosystem graph",
            "lifetime_urgency": f"Mosca margin {life.margin:+g}y ({life.urgency})",
            "internet_exposure": "Internet-facing vulnerable endpoints" if f["internet_exposure"] > 0.5 else "Mostly internal",
            "evidence_uncertainty": f"Confidence {conf.score:.0f} ({conf.level})",
            "migration_complexity": f"{s.category.replace('_', ' ')}",
            "deadline_proximity": deadline_note,
        }
        factors = []
        total = 0.0
        for k, w in weights.items():
            v = max(0.0, min(1.0, f.get(k, 0.0)))
            contrib = 100 * w * v / wsum
            total += contrib
            factors.append({"key": k, "label": FACTOR_LABELS.get(k, k), "value": round(v, 3), "weight": w, "contribution": round(contrib, 2), "note": notes.get(k, "")})
        factors.sort(key=lambda x: -x["contribution"])
        risk = round(total, 1)
        cat = categorise(risk, snap.risk_thresholds)
        readiness, progress, open_v, vuln_total = _readiness(s)
        status = derive_status(s, snap, cat, conf, blast, open_v, progress)
        top = ", ".join(f"{x['label'].lower()} ({x['contribution']:.1f} pts)" for x in factors[:3])
        expl = f"Risk {risk:.1f}/100 ({cat}). Largest drivers: {top}."
        results[s.id] = SupplierScore(
            supplier_id=s.id,
            risk_score=risk,
            risk_category=cat,
            factors=factors,
            confidence=conf,
            lifetime=life,
            blast=blast,
            status=status,
            readiness_score=readiness,
            migration_progress=progress,
            open_vulnerable=open_v,
            vulnerable_total=vuln_total,
            asset_total=len(s.assets),
            recommended_actions=recommended_actions(s, conf, life, blast, deadline_note, open_v, status),
            explanation=expl,
        )
    return results


def org_metrics(snap: Snapshot, scores: dict[int, SupplierScore]) -> dict:
    sups = list(snap.suppliers.values())
    total = len(sups)
    assessed = sum(1 for s in sups if s.assessed)
    assets = sum(len(s.assets) for s in sups)
    vulnerable = sum(sc.open_vulnerable for sc in scores.values())
    rsa_ecc = sum(1 for s in sups for a in s.assets if a.quantum_vulnerable)
    vuln_total = sum(sc.vulnerable_total for sc in scores.values())
    migrated = sum(1 for s in sups for a in s.assets if a.quantum_vulnerable and a.migration_status in ("migrated", "verified"))
    in_prog = sum(1 for s in sups for a in s.assets if a.quantum_vulnerable and a.migration_status == "in_progress")
    cats = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for sc in scores.values():
        cats[sc.risk_category] = cats.get(sc.risk_category, 0) + 1
    statuses: dict[str, int] = {k: 0 for k in STATUS_LABELS}
    for sc in scores.values():
        statuses[sc.status] += 1
    conf_levels = {"high": 0, "medium": 0, "low": 0, "unknown": 0}
    for sc in scores.values():
        conf_levels[sc.confidence.level] += 1
    tiers: dict[int, int] = {}
    for s in sups:
        tiers[s.tier] = tiers.get(s.tier, 0) + 1
    high_risk_suppliers = [sc for sc in scores.values() if sc.risk_category in ("critical", "high")]
    affected_critical: set[int] = set()
    for sc in scores.values():
        if sc.blast and sc.open_vulnerable + (0 if snap.suppliers[sc.supplier_id].assets else 1) > 0:
            for nid in sc.blast.affected_services + sc.blast.affected_applications:
                if snap.nodes[nid].criticality >= 4:
                    affected_critical.add(nid)
    g = graph_engine.build_graph(snap)
    shared = graph_engine.shared_dependencies(g)
    avg_conf = round(sum(sc.confidence.score for sc in scores.values()) / total, 1) if total else 0
    avg_risk = round(sum(sc.risk_score for sc in scores.values()) / total, 1) if total else 0
    hndl_assets = sum(sc.lifetime.hndl_assets for sc in scores.values())
    return {
        "total_suppliers": total,
        "assessed_suppliers": assessed,
        "unassessed_suppliers": total - assessed,
        "assessment_coverage_pct": round(100 * assessed / total, 1) if total else 0,
        "crypto_assets": assets,
        "rsa_ecc_assets": rsa_ecc,
        "open_vulnerable_assets": vulnerable,
        "assets_requiring_assessment": vulnerable,
        "suppliers_without_inventory": sum(1 for s in sups if not s.assets),
        "migrated_assets": migrated,
        "in_progress_assets": in_prog,
        "migration_progress_pct": round(100 * (migrated + 0.5 * in_prog) / vuln_total, 1) if vuln_total else 0,
        "supplier_readiness_pct": round(100 * statuses["verified_ready"] / total, 1) if total else 0,
        "avg_confidence": avg_conf,
        "avg_risk": avg_risk,
        "residual_risk_index": avg_risk,
        "risk_distribution": cats,
        "status_distribution": statuses,
        "confidence_distribution": conf_levels,
        "tier_distribution": {f"Tier {k}": v for k, v in sorted(tiers.items())},
        "supplier_tiers": len(tiers),
        "high_risk_dependencies": len(high_risk_suppliers),
        "critical_downstream_services": len(affected_critical),
        "shared_dependencies": len(shared),
        "suppliers_incomplete_evidence": conf_levels["low"] + conf_levels["unknown"],
        "suppliers_unknown_readiness": sum(
            1 for sc in scores.values() if sc.status == "not_yet_assessed" or sc.confidence.level == "unknown"
        ),
        "hndl_sensitive_assets": hndl_assets,
        "graph_nodes": len(snap.nodes),
        "graph_edges": len(snap.edges),
        "business_services": sum(1 for n in snap.nodes.values() if n.entity_type == "business_service"),
        "applications": sum(1 for n in snap.nodes.values() if n.entity_type == "application"),
    }
