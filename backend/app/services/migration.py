"""Persisted migration-plan generation (wraps engines.scheduler)."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..engines import scheduler
from ..models import MigrationPlan, MigrationTask, MigrationWave
from .pipeline import get_state


def _month_start(base: date, offset_months: int) -> date:
    y, m = base.year, base.month + offset_months
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return date(y, m, 1)


def generate_plan(db: Session, org_id: int, scenario: dict | None, user_id: int | None, name: str | None = None) -> MigrationPlan:
    state = get_state(db, org_id)
    result = scheduler.plan(state.snap, state.scores, scenario or {})
    start = _month_start(state.snap.now.date(), 1)
    params = result["params"]
    plan = MigrationPlan(
        organisation_id=org_id,
        name=name or f"PQC migration plan — {state.snap.now.date().isoformat()}",
        scenario=params,
        solver=result["solver"],
        solver_status=f"{result['solver_status']} in {result['solve_seconds']}s",
        objective_value=result["objective"],
        total_estimated_cost=result["total_cost"],
        total_effort=result["total_effort"],
        residual_risk=result["milp"]["residual_risk_pct"],
        baseline_comparison={"milp": result["milp"], "fcfs": result["fcfs"], "monthly": result["monthly"], "start_month": start.isoformat()},
        timeline=result["packages"],
        created_by=user_id,
    )
    db.add(plan)
    db.flush()
    wl = params["wave_length_months"]
    pk_by_key = {p["key"]: p for p in result["packages"]}
    for w in result["waves"]:
        ws = _month_start(start, (w["wave_number"] - 1) * wl)
        we = _month_start(start, w["wave_number"] * wl) - timedelta(days=1)
        assets = [a for k in w["packages"] for a in pk_by_key[k]["asset_ids"]]
        deps = [{"package": k, "depends_on": pk_by_key[k]["depends_on"]} for k in w["packages"] if pk_by_key[k]["depends_on"]]
        db.add(
            MigrationWave(
                migration_plan_id=plan.id,
                wave_number=w["wave_number"],
                start_date=ws,
                end_date=we,
                capacity=w["capacity"],
                used_effort=w["used_effort"],
                assets=assets,
                dependencies=deps,
                estimated_cost=w["estimated_cost"],
                risk_reduction=w["risk_reduction"],
            )
        )
    for p in result["packages"]:
        db.add(
            MigrationTask(
                migration_plan_id=plan.id,
                wave_number=((p["month"] - 1) // wl + 1) if p["month"] else None,
                supplier_id=p["supplier_id"],
                package_key=p["key"],
                package_name=p["name"],
                asset_ids=p["asset_ids"],
                period=p["month"],
                effort_hours=p["effort"],
                cost=p["cost"],
                risk_reduction=p["risk"],
                depends_on=p["depends_on"],
                deadline_period=p["deadline"],
                status="planned" if p["month"] else "unscheduled",
            )
        )
    db.commit()
    db.refresh(plan)
    return plan
