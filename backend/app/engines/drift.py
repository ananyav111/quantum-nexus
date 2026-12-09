"""Quantum Readiness Drift Detector — derives monitoring events from the current ecosystem state.

Each candidate event carries a dedupe key so repeated scans do not create duplicates. Events are
classified by trigger: 'scheduled' (periodic checks), 'milestone' (migration dates / reassessment
cycles) or 'event' (a data change such as new evidence or a newly discovered asset).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .confidence import detect_contradictions
from .model import Snapshot


def detect(snap: Snapshot, last_scan_at: datetime | None) -> list[dict]:
    cfg = snap.monitoring_schedule
    now = snap.now
    ev_warn = timedelta(days=cfg.get("evidence_expiry_warning_days", 30))
    cert_warn = timedelta(days=cfg.get("certificate_expiry_warning_days", 45))
    out: list[dict] = []

    def add(s, etype, sev, title, desc, key, trigger, reassess=False):
        out.append(
            {
                "supplier_id": s.id,
                "event_type": etype,
                "severity": sev,
                "title": title,
                "description": desc,
                "dedupe_key": key,
                "trigger": trigger,
                "reassessment_required": reassess,
            }
        )

    for s in snap.suppliers.values():
        for ev in s.evidence:
            if ev.expires_at and ev.expires_at <= now:
                add(s, "evidence_expired", "medium" if ev.evidence_type == "self_declaration" else "high",
                    f"{s.name}: evidence expired", f"'{ev.title}' ({ev.evidence_type.replace('_', ' ')}) expired on {ev.expires_at.date()}. It no longer contributes to confidence.",
                    f"evidence_expired:{ev.id}", "scheduled", True)
            elif ev.expires_at and ev.expires_at <= now + ev_warn:
                add(s, "evidence_expiring", "low", f"{s.name}: evidence expiring soon",
                    f"'{ev.title}' expires on {ev.expires_at.date()}. Request refreshed evidence.", f"evidence_expiring:{ev.id}", "scheduled")
        for a in s.assets:
            if a.cert_expires_at and a.cert_expires_at <= now + cert_warn:
                expired = a.cert_expires_at <= now
                add(s, "certificate_expiry", "high" if expired else "medium",
                    f"{s.name}: certificate {'expired' if expired else 'approaching expiry'}",
                    f"{a.name} ({a.algorithm}{'-' + str(a.key_size) if a.key_size else ''}) {'expired' if expired else 'expires'} on {a.cert_expires_at.date()}. "
                    + ("Renewal is an opportunity to move to PQC/hybrid certificates where supported." if a.quantum_vulnerable else ""),
                    f"cert_expiry:{a.id}", "scheduled")
            if last_scan_at and a.open_vulnerability and getattr(a, "discovered_at", None) and a.discovered_at > last_scan_at:
                add(s, "new_vulnerable_asset", "medium", f"{s.name}: new quantum-vulnerable asset",
                    f"{a.name} uses {a.algorithm} (source: {a.discovery_source}).", f"new_vuln:{a.id}", "event", True)
        open_v = sum(1 for a in s.assets if a.open_vulnerability)
        if s.migration_target_date and s.migration_target_date < now.date() and open_v:
            add(s, "milestone_missed", "high", f"{s.name}: migration milestone missed",
                f"Committed PQC milestone {s.migration_target_date} has passed with {open_v} vulnerable asset(s) still open.",
                f"milestone_missed:{s.id}:{s.migration_target_date}", "milestone", True)
        if s.next_assessment_at and s.next_assessment_at < now:
            add(s, "reassessment_due", "medium", f"{s.name}: reassessment overdue",
                f"Scheduled reassessment was due on {s.next_assessment_at.date()}.", f"reassessment_due:{s.id}:{s.next_assessment_at.date()}", "milestone", True)
        for c in detect_contradictions(s):
            add(s, "contradictory_evidence", "high", f"{s.name}: contradictory evidence", c, f"contradiction:{s.id}:{hash(c) & 0xFFFFFF}", "event", True)
        for c in s.compat:
            if c.result == "fail" and c.executed_at >= now - timedelta(days=120):
                add(s, "compatibility_failed", "high", f"{s.name}: PQC compatibility test failed",
                    f"{c.test_type.replace('_', ' ')} failed on {c.executed_at.date()} (source: {c.source}).", f"compat_fail:{c.id}", "event", True)
    return out
