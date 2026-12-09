"""Scoring pipeline: compute all engines for an organisation, cache the result, persist derived values.

Every page reads from the same computed result (``get_state``) so a supplier's risk score is
identical on the Overview, Partner Readiness, Passport and Risk Ranking pages.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines import drift as drift_engine
from ..engines import scoring
from ..engines.model import Snapshot
from ..models import Evidence, MonitoringEvent, RiskAssessment, RiskSnapshot, Supplier
from .snapshot import get_org_settings, load_snapshot

CACHE_TTL_S = 600


@dataclass
class OrgState:
    snap: Snapshot
    scores: dict[int, scoring.SupplierScore]
    metrics: dict
    computed_at: float
    version: int


_cache: dict[int, OrgState] = {}
_versions: dict[int, int] = {}
_lock = threading.RLock()


def invalidate(org_id: int) -> None:
    with _lock:
        _versions[org_id] = _versions.get(org_id, 0) + 1
        _cache.pop(org_id, None)


def get_state(db: Session, org_id: int, persist: bool = True) -> OrgState:
    with _lock:
        st = _cache.get(org_id)
        ver = _versions.get(org_id, 0)
        if st and st.version == ver and time.time() - st.computed_at < CACHE_TTL_S:
            return st
    state = recompute(db, org_id, persist=persist)
    return state


def recompute(db: Session, org_id: int, persist: bool = True, emit_events: bool = True) -> OrgState:
    snap = load_snapshot(db, org_id)
    scores = scoring.score_all(snap)
    metrics = scoring.org_metrics(snap, scores)
    if persist:
        _persist(db, snap, scores, metrics, emit_events=emit_events)
    state = OrgState(snap=snap, scores=scores, metrics=metrics, computed_at=time.time(), version=_versions.get(org_id, 0))
    with _lock:
        _cache[org_id] = state
    return state


def _persist(db: Session, snap: Snapshot, scores: dict, metrics: dict, emit_events: bool = True) -> None:
    now = snap.now
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == snap.organisation_id))}
    latest_ra = {}
    for ra in db.scalars(
        select(RiskAssessment).where(RiskAssessment.organisation_id == snap.organisation_id).order_by(RiskAssessment.assessed_at.desc())
    ):
        latest_ra.setdefault(ra.supplier_id, ra)
    contributions = {}
    for sid, sc in scores.items():
        s = sups.get(sid)
        if not s:
            continue
        old_status = s.status
        s.status = sc.status
        s.risk_score = sc.risk_score
        s.risk_category = sc.risk_category
        s.confidence_score = sc.confidence.score
        s.confidence_level = sc.confidence.level
        s.readiness_score = sc.readiness_score
        s.migration_progress = sc.migration_progress
        s.blast_radius = sc.blast.score if sc.blast else 0
        if emit_events and old_status != sc.status:
            db.add(
                MonitoringEvent(
                    organisation_id=snap.organisation_id,
                    supplier_id=sid,
                    event_type="readiness_changed",
                    severity="info" if sc.status in ("verified_ready", "migration_in_progress") else "medium",
                    title=f"{s.name}: readiness changed",
                    description=f"Status changed from {scoring.STATUS_LABELS.get(old_status, old_status)} to {scoring.STATUS_LABELS.get(sc.status, sc.status)}.",
                    trigger="event",
                    dedupe_key=f"status:{sid}:{old_status}->{sc.status}:{now.date()}",
                    is_demo=s.is_demo,
                )
            )
        prev = latest_ra.get(sid)
        if prev is None or abs(prev.risk_score - sc.risk_score) >= 0.05 or abs(prev.confidence_score - sc.confidence.score) >= 0.05:
            db.add(
                RiskAssessment(
                    organisation_id=snap.organisation_id,
                    supplier_id=sid,
                    risk_score=sc.risk_score,
                    risk_category=sc.risk_category,
                    confidence_score=sc.confidence.score,
                    contributing_factors=sc.factors,
                    recommended_actions=sc.recommended_actions,
                    assessed_at=now,
                )
            )
        for c in sc.confidence.contributions:
            contributions[c.evidence_id] = c.strength
    if contributions:
        for ev in db.scalars(select(Evidence).where(Evidence.id.in_(list(contributions)))):
            ev.confidence_contribution = contributions[ev.id]
    today = now.date()
    snap_row = db.scalar(select(RiskSnapshot).where(RiskSnapshot.organisation_id == snap.organisation_id, RiskSnapshot.captured_on == today))
    dist = metrics["risk_distribution"]
    values = dict(
        avg_risk=metrics["avg_risk"],
        critical=dist["critical"],
        high=dist["high"],
        medium=dist["medium"],
        low=dist["low"],
        avg_confidence=metrics["avg_confidence"],
        readiness_pct=metrics["migration_progress_pct"],
        vulnerable_assets=metrics["open_vulnerable_assets"],
    )
    if snap_row is None:
        db.add(RiskSnapshot(organisation_id=snap.organisation_id, captured_on=today, is_demo=False, **values))
    else:
        for k, v in values.items():
            setattr(snap_row, k, v)
    db.commit()


def run_drift_scan(db: Session, org_id: int, trigger_label: str = "scheduled") -> dict:
    """Evaluate the current ecosystem for drift and persist new (deduplicated) monitoring events."""
    st_row = get_org_settings(db, org_id)
    last = st_row.last_drift_scan_at
    if last and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    state = recompute(db, org_id)
    candidates = drift_engine.detect(state.snap, last)
    existing = set(
        db.scalars(
            select(MonitoringEvent.dedupe_key).where(MonitoringEvent.organisation_id == org_id, MonitoringEvent.dedupe_key.is_not(None))
        )
    )
    created = 0
    flagged: set[int] = set()
    for c in candidates:
        if c["dedupe_key"] in existing:
            continue
        existing.add(c["dedupe_key"])
        db.add(MonitoringEvent(organisation_id=org_id, **c))
        created += 1
        if c["reassessment_required"]:
            flagged.add(c["supplier_id"])
    # Event-triggered reassessment: bring the next assessment forward for flagged suppliers.
    now = datetime.now(timezone.utc)
    if flagged:
        for s in db.scalars(select(Supplier).where(Supplier.id.in_(flagged))):
            nxt = s.next_assessment_at.replace(tzinfo=timezone.utc) if s.next_assessment_at and s.next_assessment_at.tzinfo is None else s.next_assessment_at
            if nxt is None or nxt > now + timedelta(days=14):
                s.next_assessment_at = now + timedelta(days=14)
    st_row.last_drift_scan_at = now
    db.commit()
    invalidate(org_id)
    return {"candidates": len(candidates), "created": created, "reassessments_scheduled": len(flagged), "trigger": trigger_label, "scanned_at": now.isoformat()}
