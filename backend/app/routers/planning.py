"""Financial Exposure, Upgrade Priorities (migration planning), Drift Monitoring and What-If Simulator."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import finance, whatif
from ..engines.defaults import SCHEDULER_DEFAULTS, merged
from ..models import CryptographicAsset, FinancialScenario, MigrationPlan, MigrationTask, MonitoringEvent, Supplier, User
from ..security import Principal, audit, require
from ..serializers import event_row, iso
from ..services import pipeline
from ..services.migration import generate_plan
from .common import changed, state

router = APIRouter(prefix="/api", tags=["planning"])


# ---------------------------------------------------------------------------
# Financial exposure
# ---------------------------------------------------------------------------
def _fin_inputs(st):
    in_scope = sum(1 for x in st.scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
    return st.metrics["total_suppliers"], st.metrics["open_vulnerable_assets"], in_scope


class FinanceIn(BaseModel):
    assumptions: dict[str, Any] = Field(default_factory=dict)


def _validate_assumptions(a: dict) -> dict:
    clean: dict[str, Any] = {}
    for k, v in a.items():
        if k == "scenarios" and isinstance(v, dict):
            clean[k] = {}
            for sk, sv in v.items():
                if sk not in ("planned", "reactive", "delayed") or not isinstance(sv, dict):
                    raise HTTPException(422, f"Unknown scenario '{sk}'")
                clean[k][sk] = {}
                for fk, fv in sv.items():
                    if fk == "label":
                        clean[k][sk][fk] = str(fv)[:120]
                        continue
                    try:
                        fv = float(fv)
                    except (TypeError, ValueError):
                        raise HTTPException(422, f"{sk}.{fk} must be numeric") from None
                    if fv < 0 or (fk == "incident_probability" and fv > 1):
                        raise HTTPException(422, f"{sk}.{fk} out of range")
                    clean[k][sk][fk] = fv
        elif k == "currency":
            clean[k] = str(v)[:6]
        else:
            try:
                fv = float(v)
            except (TypeError, ValueError):
                raise HTTPException(422, f"{k} must be numeric") from None
            if fv < 0:
                raise HTTPException(422, f"{k} must be non-negative")
            clean[k] = fv
    return clean


@router.get("/finance/defaults")
def finance_defaults(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    sc, assets, in_scope = _fin_inputs(st)
    return finance.calculate(st.snap.financial_defaults, sc, assets, in_scope) | {"derived_from_data": {"supplier_count": sc, "asset_count": assets, "suppliers_in_scope": in_scope}}


@router.post("/finance/calculate")
def finance_calculate(body: FinanceIn, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    sc, assets, in_scope = _fin_inputs(st)
    a = merged(st.snap.financial_defaults, _validate_assumptions(body.assumptions))
    return finance.calculate(a, sc, assets, in_scope)


class SaveScenarioIn(FinanceIn):
    scenario_name: str = Field(min_length=3, max_length=200)


@router.get("/finance/scenarios")
def list_fin_scenarios(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return [
        {"id": f.id, "scenario_name": f.scenario_name, "total_estimated_cost": f.total_estimated_cost, "created_at": iso(f.created_at), "assumptions": f.assumptions, "cost_breakdown": f.cost_breakdown}
        for f in db.scalars(select(FinancialScenario).where(FinancialScenario.organisation_id == principal.organisation_id).order_by(FinancialScenario.created_at.desc()))
    ]


@router.post("/finance/scenarios", status_code=201)
def save_fin_scenario(body: SaveScenarioIn, request: Request, principal: Principal = Depends(require("finance.write")), db: Session = Depends(get_db)):
    st = state(db, principal)
    sc, assets, in_scope = _fin_inputs(st)
    res = finance.calculate(merged(st.snap.financial_defaults, _validate_assumptions(body.assumptions)), sc, assets, in_scope)
    f = FinancialScenario(organisation_id=principal.organisation_id, scenario_name=body.scenario_name, assumptions=res["assumptions"], cost_breakdown=res["scenarios"],
                          total_estimated_cost=res["scenarios"]["planned"]["total"], created_by=principal.user.id)
    db.add(f)
    audit(db, principal, "finance.save_scenario", "financial_scenario", "", {"name": body.scenario_name}, request)
    db.commit()
    return {"id": f.id}


# ---------------------------------------------------------------------------
# Migration planning
# ---------------------------------------------------------------------------
def _plan_out(db: Session, plan: MigrationPlan) -> dict:
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == plan.organisation_id))}
    return {
        "id": plan.id, "name": plan.name, "status": plan.status, "solver": plan.solver, "solver_status": plan.solver_status, "objective_value": plan.objective_value,
        "total_estimated_cost": plan.total_estimated_cost, "total_effort": plan.total_effort, "residual_risk": plan.residual_risk, "scenario": plan.scenario,
        "comparison": plan.baseline_comparison, "created_at": iso(plan.created_at),
        "waves": [{"id": w.id, "wave_number": w.wave_number, "start_date": iso(w.start_date), "end_date": iso(w.end_date), "capacity": w.capacity, "used_effort": w.used_effort,
                   "asset_count": len(w.assets), "dependencies": w.dependencies, "estimated_cost": w.estimated_cost, "risk_reduction": w.risk_reduction, "status": w.status} for w in plan.waves],
        "tasks": [{"id": t.id, "package_key": t.package_key, "package_name": t.package_name, "supplier_id": t.supplier_id, "supplier_name": sups.get(t.supplier_id, ""),
                   "wave_number": t.wave_number, "period": t.period, "fcfs_period": next((p.get("fcfs_month") for p in plan.timeline if p["key"] == t.package_key), None),
                   "effort_hours": t.effort_hours, "cost": t.cost, "risk_reduction": t.risk_reduction, "depends_on": t.depends_on, "deadline_period": t.deadline_period,
                   "asset_count": len(t.asset_ids), "status": t.status} for t in plan.tasks],
        "qpiai_opt": "Not integrated: no verified QpiAI Opt interface was available. The scheduler uses the open-source HiGHS MILP solver; an adapter can be added once the vendor interface is verified.",
        "disclaimer": "Classical MILP optimisation. No quantum advantage is claimed.",
    }


@router.get("/migration/plans")
def list_plans(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return [
        {"id": p.id, "name": p.name, "status": p.status, "total_estimated_cost": p.total_estimated_cost, "total_effort": p.total_effort, "residual_risk": p.residual_risk, "created_at": iso(p.created_at)}
        for p in db.scalars(select(MigrationPlan).where(MigrationPlan.organisation_id == principal.organisation_id).order_by(MigrationPlan.created_at.desc()))
    ]


@router.get("/migration/plans/latest")
def latest_plan(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    p = db.scalar(select(MigrationPlan).where(MigrationPlan.organisation_id == principal.organisation_id).order_by(MigrationPlan.created_at.desc()))
    if not p:
        return {"plan": None, "defaults": SCHEDULER_DEFAULTS}
    return {"plan": _plan_out(db, p), "defaults": SCHEDULER_DEFAULTS}


@router.get("/migration/plans/{plan_id}")
def get_plan(plan_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    p = db.get(MigrationPlan, plan_id)
    if not p or p.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Plan not found")
    return _plan_out(db, p)


class PlanIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    horizon_months: int = Field(default=18, ge=3, le=36)
    monthly_capacity_hours: float = Field(default=2400, ge=100, le=100000)
    maintenance_freeze_months: list[int] = Field(default_factory=lambda: [12])
    freeze_capacity_factor: float = Field(default=0.35, ge=0, le=1)
    alpha_residual_risk: float = Field(default=1.0, ge=0, le=100)
    beta_cost: float = Field(default=0.00002, ge=0, le=1)
    gamma_disruption: float = Field(default=0.4, ge=0, le=100)
    delta_deadline: float = Field(default=6.0, ge=0, le=100)
    hours_per_asset: float = Field(default=14, ge=1, le=500)
    hourly_cost: float = Field(default=140, ge=1, le=5000)
    wave_length_months: int = Field(default=3, ge=1, le=6)


@router.post("/migration/plans", status_code=201)
def create_plan(body: PlanIn, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    scenario = body.model_dump(exclude={"name"})
    scenario["maintenance_freeze_months"] = [m for m in scenario["maintenance_freeze_months"] if 1 <= m <= body.horizon_months]
    plan = generate_plan(db, principal.organisation_id, scenario, principal.user.id, body.name)
    audit(db, principal, "migration.plan_generated", "migration_plan", plan.id, scenario, request)
    db.commit()
    return _plan_out(db, plan)


@router.post("/migration/plans/{plan_id}/approve")
def approve_plan(plan_id: int, request: Request, principal: Principal = Depends(require("plan.approve")), db: Session = Depends(get_db)):
    p = db.get(MigrationPlan, plan_id)
    if not p or p.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Plan not found")
    p.status = "approved"
    for t in p.tasks:
        if t.status == "planned":
            ids = t.asset_ids
            for a in db.scalars(select(CryptographicAsset).where(CryptographicAsset.id.in_(ids), CryptographicAsset.migration_status == "not_started")):
                a.migration_status = "planned"
    audit(db, principal, "migration.plan_approved", "migration_plan", p.id, {}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True, "status": p.status}


class TaskPatch(BaseModel):
    status: Literal["planned", "in_progress", "completed", "verified"]


@router.patch("/migration/tasks/{task_id}")
def update_task(task_id: int, body: TaskPatch, request: Request, principal: Principal = Depends(require("plan.generate")), db: Session = Depends(get_db)):
    t = db.get(MigrationTask, task_id)
    plan = db.get(MigrationPlan, t.migration_plan_id) if t else None
    if not t or not plan or plan.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Task not found")
    if body.status == "verified" and not principal.can("evidence.verify"):
        raise HTTPException(403, "Only verifiers can verify a migration")
    t.status = body.status
    asset_status = {"planned": "planned", "in_progress": "in_progress", "completed": "migrated", "verified": "verified"}[body.status]
    for a in db.scalars(select(CryptographicAsset).where(CryptographicAsset.id.in_(t.asset_ids))):
        a.migration_status = asset_status
        if body.status == "verified":
            a.verification_status = "verified"
    audit(db, principal, "migration.task_update", "migration_task", t.id, {"status": body.status}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True, "note": "Completed migrations remain 'migrated' until verified by technical evidence." if body.status == "completed" else ""}


# ---------------------------------------------------------------------------
# Drift monitoring
# ---------------------------------------------------------------------------
@router.get("/monitoring/events")
def events(status: str | None = None, severity: str | None = None, supplier_id: int | None = None, event_type: str | None = None,
           principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    q = select(MonitoringEvent).where(MonitoringEvent.organisation_id == principal.organisation_id)
    if status:
        q = q.where(MonitoringEvent.status == status)
    if severity:
        q = q.where(MonitoringEvent.severity == severity)
    if supplier_id:
        q = q.where(MonitoringEvent.supplier_id == supplier_id)
    if event_type:
        q = q.where(MonitoringEvent.event_type == event_type)
    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    users = {u.id: u.name for u in db.scalars(select(User).where(User.organisation_id == principal.organisation_id))}
    rows = [event_row(e, sups.get(e.supplier_id, ""), users.get(e.assigned_to, "")) for e in db.scalars(q.order_by(MonitoringEvent.detected_at.desc()).limit(500))]
    allq = list(db.scalars(select(MonitoringEvent).where(MonitoringEvent.organisation_id == principal.organisation_id)))
    by_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_sev: dict[str, int] = {}
    by_day: dict[str, int] = {}
    for e in allq:
        by_type[e.event_type] = by_type.get(e.event_type, 0) + 1
        by_status[e.status] = by_status.get(e.status, 0) + 1
        by_sev[e.severity] = by_sev.get(e.severity, 0) + 1
        d = e.detected_at.date().isoformat()
        by_day[d] = by_day.get(d, 0) + 1
    st_row = pipeline.get_org_settings(db, principal.organisation_id)
    st = state(db, principal)
    return {
        "items": rows, "by_type": by_type, "by_status": by_status, "by_severity": by_sev,
        "by_day": [{"date": k, "count": v} for k, v in sorted(by_day.items())][-90:],
        "schedule": st.snap.monitoring_schedule, "last_scan_at": iso(st_row.last_drift_scan_at),
        "assignees": [{"id": k, "name": v} for k, v in users.items()],
    }


class EventAction(BaseModel):
    action: Literal["acknowledge", "assign", "resolve", "reopen"]
    assignee_id: int | None = None
    note: str = Field(default="", max_length=1000)


@router.post("/monitoring/events/{event_id}")
def event_action(event_id: int, body: EventAction, request: Request, principal: Principal = Depends(require("monitoring.manage")), db: Session = Depends(get_db)):
    e = db.get(MonitoringEvent, event_id)
    if not e or e.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Event not found")
    if body.action == "acknowledge":
        e.status = "acknowledged"
    elif body.action == "assign":
        u = db.get(User, body.assignee_id) if body.assignee_id else None
        if not u or u.organisation_id != principal.organisation_id:
            raise HTTPException(422, "Assignee must be a user in this workspace")
        e.status, e.assigned_to = "assigned", u.id
    elif body.action == "resolve":
        e.status, e.resolved_at, e.resolution_note = "resolved", datetime.now(timezone.utc), body.note
    else:
        e.status, e.resolved_at = "open", None
    audit(db, principal, f"monitoring.{body.action}", "event", e.id, {"note": body.note, "assignee": body.assignee_id}, request)
    db.commit()
    return {"ok": True, "status": e.status}


@router.post("/monitoring/scan")
def scan_now(request: Request, principal: Principal = Depends(require("monitoring.manage")), db: Session = Depends(get_db)):
    res = pipeline.run_drift_scan(db, principal.organisation_id, "manual")
    audit(db, principal, "monitoring.scan", "organisation", principal.organisation_id, res, request)
    db.commit()
    return res


# ---------------------------------------------------------------------------
# What-If simulator
# ---------------------------------------------------------------------------
class WhatIfIn(BaseModel):
    changes: list[dict[str, Any]] = Field(min_length=1, max_length=6)


@router.get("/whatif/scenarios")
def whatif_scenarios(principal: Principal = Depends(require("read"))):
    return whatif.SCENARIOS


@router.post("/whatif/run")
def whatif_run(body: WhatIfIn, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    for c in body.changes:
        if c.get("type") not in whatif.SCENARIOS:
            raise HTTPException(422, f"Unknown scenario type {c.get('type')}")
        if c.get("supplier_id") is not None and c["supplier_id"] not in st.snap.suppliers:
            raise HTTPException(404, "Supplier not in this workspace")
    try:
        return whatif.run(st.snap, st.scores, body.changes, dict(SCHEDULER_DEFAULTS), dict(st.snap.financial_defaults))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
