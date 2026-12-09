"""Evidence Confidence Engine.

Confidence answers "how much should we trust what we know about this supplier?" — it is
deliberately separate from risk. A supplier can be low-risk on paper but low-confidence.
Missing evidence never increases confidence and never implies safety.

Score (0-100) = 100 x (w_s*strength + w_f*freshness + w_c*coverage + w_q*completeness)
               - contradiction penalty

* strength    = 1 - prod(1 - s_i) over valid evidence items (noisy-OR), where
                s_i = type_weight x verification_multiplier x freshness_i
* freshness   = mean freshness of valid items (1.0 when younger than fresh_days, linear decay to 0
                at stale_days, 0 when expired)
* coverage    = share of required scope dimensions covered by valid evidence whose strength is at
                least coverage_min_strength (weak self-declarations alone do not count as coverage)
* completeness= supplier questionnaire completeness (0..1)
* contradictions = explicit contradictory items + auto-detected contradictions between
                self-declared PQC readiness and discovered open quantum-vulnerable assets.

Note: a valid ML-DSA signature on an attestation proves who issued a record and that it was
not altered. It does not prove that the claims inside it are true, so signing adds no
confidence by itself beyond the evidence type's own weight.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .model import EvidenceSnap, SupplierSnap


@dataclass
class EvidenceContribution:
    evidence_id: int
    title: str
    evidence_type: str
    source: str
    verification_status: str
    freshness: float
    strength: float
    status: str  # valid | expired | rejected
    scope: list[str]
    note: str = ""


@dataclass
class ConfidenceResult:
    score: float
    level: str
    strength: float
    freshness: float
    coverage: float
    completeness: float
    contradiction_count: int
    penalty: float
    contributions: list[EvidenceContribution] = field(default_factory=list)
    missing_scope: list[str] = field(default_factory=list)
    expired_count: int = 0
    contradictions: list[str] = field(default_factory=list)
    explanation: list[str] = field(default_factory=list)


def _freshness(ev: EvidenceSnap, now: datetime, cfg: dict) -> float:
    if ev.expires_at and ev.expires_at <= now:
        return 0.0
    age_days = max(0.0, (now - ev.issued_at).total_seconds() / 86400)
    fresh, stale = cfg["fresh_days"], cfg["stale_days"]
    if age_days <= fresh:
        return 1.0
    if age_days >= stale:
        return 0.0
    return round(1 - (age_days - fresh) / (stale - fresh), 4)


def detect_contradictions(s: SupplierSnap) -> list[str]:
    notes: list[str] = []
    open_vuln = [a for a in s.assets if a.open_vulnerability]
    for ev in s.evidence:
        if ev.contradiction:
            notes.append(f"Evidence #{ev.id} '{ev.title}' flagged as contradictory" + (f": {ev.contradiction_note}" if ev.contradiction_note else ""))
        elif ev.claims_pqc_ready and open_vuln and ev.source == "supplier":
            notes.append(
                f"Evidence #{ev.id} '{ev.title}' declares PQC readiness, but {len(open_vuln)} quantum-vulnerable "
                f"asset(s) remain unmigrated in the inventory"
            )
    failed = [c for c in s.compat if c.result == "fail"]
    for ev in s.evidence:
        if ev.claims_pqc_ready and failed and not ev.contradiction:
            notes.append(f"Evidence #{ev.id} claims readiness but {len(failed)} compatibility test(s) failed")
            break
    return notes


def compute_confidence(s: SupplierSnap, now: datetime, cfg: dict) -> ConfidenceResult:
    tw, vm = cfg["type_weights"], cfg["verification_multipliers"]
    contributions: list[EvidenceContribution] = []
    valid_fresh: list[float] = []
    prod = 1.0
    covered: set[str] = set()
    expired = 0
    for ev in s.evidence:
        fr = _freshness(ev, now, cfg)
        is_expired = bool(ev.expires_at and ev.expires_at <= now)
        if ev.verification_status == "rejected":
            status, strength = "rejected", 0.0
        elif is_expired:
            status, strength = "expired", 0.0
            expired += 1
        else:
            status = "valid"
            strength = tw.get(ev.evidence_type, 0.2) * vm.get(ev.verification_status, 0.45) * fr
            prod *= 1 - strength
            valid_fresh.append(fr)
            if strength >= cfg.get("coverage_min_strength", 0.2):
                covered.update(ev.scope)
        contributions.append(
            EvidenceContribution(
                evidence_id=ev.id,
                title=ev.title,
                evidence_type=ev.evidence_type,
                source=ev.source,
                verification_status=ev.verification_status,
                freshness=round(fr, 3),
                strength=round(strength, 3),
                status=status,
                scope=list(ev.scope),
                note="Self-declared; not independent verification" if ev.evidence_type == "self_declaration" else "",
            )
        )

    strength = 1 - prod if valid_fresh else 0.0
    freshness = sum(valid_fresh) / len(valid_fresh) if valid_fresh else 0.0
    required = cfg["required_scope"]
    coverage = len(covered & set(required)) / len(required) if required else 0.0
    missing = [r for r in required if r not in covered]
    completeness = max(0.0, min(1.0, s.questionnaire_completeness))
    contradictions = detect_contradictions(s)
    penalty = min(cfg["max_contradiction_penalty"], cfg["contradiction_penalty"] * len(contradictions))

    cw = cfg["component_weights"]
    raw = 100 * (cw["strength"] * strength + cw["freshness"] * freshness + cw["coverage"] * coverage + cw["completeness"] * completeness)
    score = round(max(0.0, raw - penalty), 1)

    if not valid_fresh:
        level = "unknown"
        score = round(min(score, 10.0), 1)
    elif score >= cfg["levels"]["high"]:
        level = "high"
    elif score >= cfg["levels"]["medium"]:
        level = "medium"
    else:
        level = "low"

    expl = [
        f"Evidence strength {strength:.2f} (noisy-OR of {len(valid_fresh)} valid item(s)) x weight {cw['strength']}",
        f"Average freshness {freshness:.2f} x weight {cw['freshness']}",
        f"Scope coverage {coverage:.2f} ({len(covered & set(required))}/{len(required)} dimensions) x weight {cw['coverage']}",
        f"Questionnaire completeness {completeness:.2f} x weight {cw['completeness']}",
    ]
    if penalty:
        expl.append(f"Contradiction penalty -{penalty:.0f} ({len(contradictions)} contradiction(s))")
    if expired:
        expl.append(f"{expired} expired evidence item(s) contribute nothing")
    if not valid_fresh:
        expl.append("No valid evidence: confidence is Unknown. Missing evidence is not treated as safe.")

    return ConfidenceResult(
        score=score,
        level=level,
        strength=round(strength, 3),
        freshness=round(freshness, 3),
        coverage=round(coverage, 3),
        completeness=round(completeness, 3),
        contradiction_count=len(contradictions),
        penalty=penalty,
        contributions=contributions,
        missing_scope=missing,
        expired_count=expired,
        contradictions=contradictions,
        explanation=expl,
    )
