"""AI Quantum Security Analyst — answers grounded in platform records.

The default engine is deterministic: it classifies the question, retrieves the relevant records from the
scored snapshot and composes an answer that cites those records. If ANTHROPIC_API_KEY is configured, an
LLM may rephrase the retrieved facts, constrained to use only those facts. The analyst never executes
actions itself; it proposes actions that a human must approve in the UI.
"""
from __future__ import annotations

import json
import re

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..engines import scoring
from ..engines.scoring import STATUS_LABELS
from ..engines.whatif import apply
from ..engines.defaults import SCHEDULER_DEFAULTS
from ..models import MigrationPlan
from ..security import Principal, audit, require
from .common import state

router = APIRouter(prefix="/api/analyst", tags=["analyst"])

SUGGESTIONS = [
    "Which suppliers have the highest risk?",
    "Why is SecureID Systems critical?",
    "Which business services depend on SecureID Systems?",
    "Which evidence is missing?",
    "What should we migrate first?",
    "What happens if PaymentCore Services delays migration?",
    "Which assets have the longest confidentiality lifetime?",
    "Which suppliers have the lowest evidence confidence?",
]


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def _match_supplier(q: str, snap) -> int | None:
    ql = q.lower()
    best, best_len = None, 0
    for s in snap.suppliers.values():
        name = s.name.lower()
        candidates = [name, name.split()[0]] if len(name.split()[0]) >= 6 else [name]
        for c in candidates:
            if re.search(r"\b" + re.escape(c) + r"\b", ql) and len(c) > best_len:
                best, best_len = s.id, len(c)
    return best


def _ref(kind: str, id_: int, label: str, link: str) -> dict:
    return {"type": kind, "id": id_, "label": label, "link": link}


def answer(db: Session, principal: Principal, question: str) -> dict:
    st = state(db, principal)
    snap, scores = st.snap, st.scores
    q = question.lower()
    sid = _match_supplier(question, snap)
    refs: list[dict] = []
    facts: list[str] = []
    proposed: list[dict] = []
    intent = "help"
    ranked = sorted(scores.values(), key=lambda s: -s.risk_score)

    if re.search(r"(delay|miss|late|slip)", q) and sid:
        intent = "what_if_delay"
        s = snap.suppliers[sid]
        sim, _, _, notes = apply(snap, [{"type": "supplier_misses_deadline", "supplier_id": sid, "delay_months": 6}], dict(SCHEDULER_DEFAULTS), dict(snap.financial_defaults))
        sim_scores = scoring.score_all(sim)
        b, a = scores[sid], sim_scores[sid]
        facts.append(f"Simulation (not persisted): if {s.name} misses its milestone by 6 months, its risk moves from {b.risk_score} ({b.risk_category}) to {a.risk_score} ({a.risk_category}).")
        changed_ = [(x, sim_scores[x]) for x in scores if abs(sim_scores[x].risk_score - scores[x].risk_score) >= 0.5 and x != sid]
        if changed_:
            facts.append(f"{len(changed_)} other supplier score(s) change as a result.")
        if b.blast:
            facts.append(f"It reaches {len(b.blast.affected_services)} business services, which would stay exposed longer: " + ", ".join(snap.nodes[n].name for n in b.blast.affected_services[:6]) + ".")
        facts.append("Run the What-If Simulator for migration-timeline and financial impact.")
        refs.append(_ref("supplier", sid, s.name, f"/suppliers/{sid}"))
        refs.append(_ref("page", 0, "What-If Simulator", f"/simulator?type=supplier_misses_deadline&supplier_id={sid}"))
    elif re.search(r"(why|explain|reason)", q) and sid:
        intent = "explain_risk"
        s, sc = snap.suppliers[sid], scores[sid]
        rank = ranked.index(sc) + 1
        facts.append(f"{s.name} is ranked #{rank} of {len(ranked)} with risk {sc.risk_score}/100 ({sc.risk_category}); status: {STATUS_LABELS[sc.status]}.")
        for f in sc.factors[:4]:
            facts.append(f"{f['label']}: value {f['value']:.2f} x weight {f['weight']} = {f['contribution']:.1f} points ({f['note']}).")
        facts.append(f"Evidence confidence {sc.confidence.score} ({sc.confidence.level}).")
        for c in sc.confidence.contradictions[:2]:
            facts.append(f"Contradiction: {c}")
        refs.append(_ref("supplier", sid, s.name, f"/suppliers/{sid}"))
        refs.append(_ref("risk", sid, f"Risk explanation — {s.name}", f"/risk?supplier={sid}"))
    elif re.search(r"(depend|service|downstream|blast|impact)", q) and sid:
        intent = "dependencies"
        s, sc = snap.suppliers[sid], scores[sid]
        if sc.blast:
            svcs = [snap.nodes[n] for n in sc.blast.affected_services]
            apps = [snap.nodes[n] for n in sc.blast.affected_applications]
            facts.append(f"{s.name} reaches {len(svcs)} business services and {len(apps)} applications downstream (blast radius {sc.blast.score}/100).")
            if svcs:
                facts.append("Business services: " + ", ".join(f"{n.name} (criticality {n.criticality})" for n in svcs) + ".")
            if sc.blast.spof_for:
                facts.append(f"No redundant path for: " + ", ".join(snap.nodes[n].name for n in sc.blast.spof_for[:8]) + ".")
        else:
            facts.append(f"{s.name} has no mapped downstream dependencies.")
        refs.append(_ref("supplier", sid, s.name, f"/suppliers/{sid}"))
        if s.entity_id:
            refs.append(_ref("network", s.entity_id, f"Network view — {s.name}", f"/network?focus={s.entity_id}"))
    elif re.search(r"(missing|gap|incomplete).*(evidence)|(evidence).*(missing|gap)", q):
        intent = "missing_evidence"
        targets = [sid] if sid else [x.supplier_id for x in ranked if x.confidence.missing_scope or not snap.suppliers[x.supplier_id].evidence]
        crit_first = sorted(targets, key=lambda i: (-snap.suppliers[i].criticality, -scores[i].risk_score))[:8]
        for i in crit_first:
            s, c = snap.suppliers[i], scores[i].confidence
            miss = ", ".join(m.replace("_", " ") for m in c.missing_scope) if s.evidence else "all evidence (not yet assessed)"
            facts.append(f"{s.name} (criticality {s.criticality}, confidence {c.score} {c.level}): missing {miss}" + (f"; {c.expired_count} expired item(s)" if c.expired_count else "") + ".")
            refs.append(_ref("supplier", i, s.name, f"/suppliers/{i}"))
            if not s.evidence:
                proposed.append({"label": f"Invite {s.name} to the readiness questionnaire", "endpoint": f"/api/suppliers/{i}/invite", "method": "POST", "requires_approval": True, "supplier_id": i})
        facts.insert(0, f"{sum(1 for x in scores.values() if x.confidence.level in ('low', 'unknown'))} suppliers have low or unknown confidence; most critical gaps:")
        refs.append(_ref("page", 0, "Confidence", "/confidence"))
    elif re.search(r"(migrate first|first|prioriti|priority|order)", q):
        intent = "migrate_first"
        plan = db.scalar(select(MigrationPlan).where(MigrationPlan.organisation_id == principal.organisation_id).order_by(MigrationPlan.created_at.desc()))
        if plan:
            early = sorted([p for p in plan.timeline if p.get("month")], key=lambda p: (p["month"], -p["risk"]))[:6]
            facts.append(f"From plan '{plan.name}' ({plan.solver}): first packages scheduled are:")
            for p in early:
                facts.append(f"Month {p['month']}: {p['name']} — risk reduction {p['risk']:.1f}, effort {p['effort']:.0f} h" + (f", depends on {', '.join(p['depends_on'])}" if p["depends_on"] else "") + ".")
                refs.append(_ref("supplier", p["supplier_id"], p["supplier_name"], f"/suppliers/{p['supplier_id']}"))
            refs.append(_ref("plan", plan.id, plan.name, "/upgrade-priorities"))
        else:
            facts.append("No migration plan exists yet. Highest-risk suppliers with open vulnerable assets:")
            for sc in [x for x in ranked if x.open_vulnerable][:5]:
                facts.append(f"{snap.suppliers[sc.supplier_id].name}: risk {sc.risk_score}, {sc.open_vulnerable} open assets, lifetime urgency {sc.lifetime.urgency}.")
            proposed.append({"label": "Generate a dependency-aware migration plan", "endpoint": "/api/migration/plans", "method": "POST", "requires_approval": True})
    elif re.search(r"(lifetime|longest|confidential|hndl|harvest)", q):
        intent = "lifetime"
        assets = sorted([a for s in snap.suppliers.values() for a in s.assets if a.open_vulnerability], key=lambda a: -a.data_lifetime_years)[:8]
        facts.append("Open quantum-vulnerable assets with the longest required confidentiality/validity lifetime:")
        for a in assets:
            s = snap.suppliers[a.supplier_id]
            facts.append(f"{a.name} ({s.name}): {a.algorithm}, {a.usage.replace('_', ' ')}, lifetime {a.data_lifetime_years} years.")
            refs.append(_ref("asset", a.id, a.name, f"/suppliers/{s.id}"))
        refs.append(_ref("page", 0, "Record Lifetime", "/record-lifetime"))
    elif re.search(r"(confidence|trust|reliab)", q):
        intent = "confidence"
        low = sorted([x for x in scores.values() if snap.suppliers[x.supplier_id].assessed], key=lambda x: x.confidence.score)[:6]
        facts.append("Assessed suppliers with the lowest evidence confidence:")
        for sc in low:
            s = snap.suppliers[sc.supplier_id]
            facts.append(f"{s.name}: {sc.confidence.score} ({sc.confidence.level}); {sc.confidence.explanation[-1] if sc.confidence.explanation else ''}")
            refs.append(_ref("supplier", s.id, s.name, f"/suppliers/{s.id}"))
    elif re.search(r"(unassessed|not assessed|coverage)", q):
        intent = "coverage"
        m = st.metrics
        facts.append(f"{m['assessed_suppliers']} of {m['total_suppliers']} suppliers assessed ({m['assessment_coverage_pct']}%); {m['unassessed_suppliers']} not yet assessed.")
        for s in sorted([s for s in snap.suppliers.values() if not s.assessed], key=lambda s: -s.criticality)[:6]:
            facts.append(f"{s.name} (Tier {s.tier}, criticality {s.criticality}) — not yet assessed.")
            refs.append(_ref("supplier", s.id, s.name, f"/suppliers/{s.id}"))
    elif re.search(r"(highest|riskiest|top|most risk|worst|critical)", q) or (sid is None and "risk" in q):
        intent = "top_risk"
        facts.append("Highest-risk suppliers (configurable weighted model):")
        for i, sc in enumerate(ranked[:5], 1):
            s = snap.suppliers[sc.supplier_id]
            facts.append(f"{i}. {s.name} — {sc.risk_score} ({sc.risk_category}), confidence {sc.confidence.level}, top driver: {sc.factors[0]['label'].lower()}.")
            refs.append(_ref("supplier", s.id, s.name, f"/suppliers/{s.id}"))
    elif sid:
        intent = "supplier_summary"
        s, sc = snap.suppliers[sid], scores[sid]
        facts.append(f"{s.name}: Tier {s.tier}, criticality {s.criticality}/5, status {STATUS_LABELS[sc.status]}, risk {sc.risk_score} ({sc.risk_category}), confidence {sc.confidence.score} ({sc.confidence.level}).")
        facts += [f"Recommended: {a}" for a in sc.recommended_actions[:3]]
        refs.append(_ref("supplier", sid, s.name, f"/suppliers/{sid}"))
    else:
        facts.append("I answer from Quantum Nexus records only. Try one of the suggested questions, or name a supplier.")

    text = "\n".join(facts)
    engine = "deterministic-retrieval"
    s = get_settings()
    if s.anthropic_api_key and intent != "help":
        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": s.anthropic_model,
                    "max_tokens": 500,
                    "system": "You are a quantum-security analyst. Answer ONLY using the FACTS provided. Do not add numbers, scan results or compliance claims that are not in the facts. Be concise.",
                    "messages": [{"role": "user", "content": f"QUESTION: {question}\nFACTS:\n{text}"}],
                },
                timeout=20,
            )
            if resp.status_code == 200:
                text = "".join(b.get("text", "") for b in resp.json().get("content", []))
                engine = f"llm-phrased ({s.anthropic_model}) over retrieved facts"
        except httpx.HTTPError:
            pass
    return {"question": question, "intent": intent, "answer": text, "facts": facts, "references": refs, "proposed_actions": proposed, "engine": engine,
            "notice": "Answers are generated from platform records. Proposed actions require human approval."}


@router.get("/suggestions")
def suggestions(principal: Principal = Depends(require("read"))):
    return SUGGESTIONS


@router.post("/ask")
def ask(body: AskIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    res = answer(db, principal, body.question)
    audit(db, principal, "analyst.ask", "analyst", "", {"question": body.question, "intent": res["intent"]}, request)
    db.commit()
    return res


__all__ = ["router", "json"]
