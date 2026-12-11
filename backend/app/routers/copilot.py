"""Phase 7 AI Migration Copilot, HiGHS Optimiser & Budget Simulator API (/api/copilot/*)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import copilot as copilot_engine
from ..models import MigrationBudgetScenario, MigrationOptimisationRun, MigrationRecommendation
from ..security import Principal, audit, require
from ..services.copilot_service import (
    PRIORITY_TIERS,
    WORKFLOW_STATUSES,
    budget_row,
    build_command_centre,
    opt_run_row,
    run_highs_optimisation,
    sync_recommendations,
    update_recommendation,
)
from .common import state

router = APIRouter(prefix="/api/copilot", tags=["copilot"])


class RecPatchIn(BaseModel):
    workflow_status: str | None = None
    owner: str | None = Field(default=None, max_length=160)
    deadline_date: str | None = Field(default=None, max_length=20)
    implementation_notes: str | None = Field(default=None, max_length=4000)
    priority_override: str | None = None
    override_justification: str | None = Field(default=None, max_length=1000)
    approve: bool | None = None


class OptimiseIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    objective_mode: str = Field(default="balanced")
    horizon_months: int = Field(default=12, ge=1, le=36)
    budget_limit: float | None = Field(default=None, ge=0)
    monthly_capacity_hours: float = Field(default=320.0, ge=1, le=100000)
    critical_deadline_month: int | None = Field(default=None, ge=1, le=36)
    must_include_critical: bool = False
    require_all: bool = False
    strict_deadlines: bool = False
    respect_dependencies: bool = True
    time_limit_s: float = Field(default=10.0, ge=1.0, le=15.0)
    max_candidates: int = Field(default=120, ge=1, le=150)


class BudgetSimulateIn(BaseModel):
    scenario_type: str = Field(default="standard")
    assumptions: dict[str, Any] = Field(default_factory=dict)


class BudgetSaveIn(BudgetSimulateIn):
    name: str = Field(min_length=2, max_length=200)


class BudgetCompareIn(BaseModel):
    scenario_ids: list[int] = Field(min_length=2, max_length=6)


@router.get("/dashboard")
def command_centre_dashboard(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    return build_command_centre(db, principal, st)


@router.get("/recommendations")
def list_recommendations(
    priority: str | None = Query(default=None),
    workflow_status: str | None = Query(default=None),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    items = sync_recommendations(db, principal, st, force=False)
    if priority:
        items = [x for x in items if x["effective_priority"] == priority]
    if workflow_status:
        items = [x for x in items if x["workflow_status"] == workflow_status]
    return {
        "items": items,
        "workflow_statuses": list(WORKFLOW_STATUSES),
        "priority_tiers": list(PRIORITY_TIERS),
    }


@router.post("/recommendations/generate")
def regenerate_recommendations(
    request: Request,
    principal: Principal = Depends(require("plan.generate")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    items = sync_recommendations(db, principal, st)
    audit(db, principal, "copilot.recommendations.generate", "organisation", principal.organisation_id, {"count": len(items)}, request)
    db.commit()
    return {"items": items, "count": len(items)}


@router.patch("/recommendations/{rec_id}")
def patch_recommendation(
    rec_id: int,
    body: RecPatchIn,
    request: Request,
    principal: Principal = Depends(require("plan.generate")),
    db: Session = Depends(get_db),
):
    return update_recommendation(db, principal, rec_id, body.model_dump(exclude_none=False), request)


@router.post("/optimise")
def run_optimisation(
    body: OptimiseIn,
    request: Request,
    principal: Principal = Depends(require("plan.generate")),
    db: Session = Depends(get_db),
):
    if body.objective_mode not in copilot_engine.OBJECTIVE_DESCRIPTIONS:
        raise HTTPException(422, f"Unsupported objective_mode '{body.objective_mode}'.")
    st = state(db, principal)
    return run_highs_optimisation(db, principal, st, body.model_dump(), request)


@router.get("/optimise/runs")
def list_optimisation_runs(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(MigrationOptimisationRun)
        .where(MigrationOptimisationRun.organisation_id == principal.organisation_id)
        .order_by(desc(MigrationOptimisationRun.created_at), desc(MigrationOptimisationRun.id))
        .limit(20)
    )
    return [opt_run_row(r) for r in rows]


@router.get("/budget/presets")
def get_budget_presets(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = state(db, principal)
    recs = sync_recommendations(db, principal, st)
    db.commit()
    need_assets = sum(1 for r in recs if r["workflow_status"] != "completed" and "No algorithm replacement required" not in r["recommended_target"])
    defaults = {
        **copilot_engine.DEFAULT_BUDGET_ASSUMPTIONS,
        "applications_in_scope": max(1, st.metrics.get("applications", 1)),
        "assets_in_scope": max(1, need_assets or st.metrics.get("open_vulnerable_assets", 1)),
        "suppliers_in_scope": max(0, st.metrics.get("total_suppliers", 0)),
    }
    return {
        "presets": copilot_engine.BUDGET_PRESETS,
        "default_assumptions": defaults,
        "cost_categories": [
            {"key": "asset_assessment", "label": "Cryptographic Asset Assessment"},
            {"key": "application_engineering", "label": "Application Engineering & Remediation"},
            {"key": "software_upgrades", "label": "Software & Library Upgrades"},
            {"key": "hardware_upgrades", "label": "Hardware / HSM Upgrades"},
            {"key": "supplier_migration", "label": "Supplier Migration & Coordination"},
            {"key": "testing_validation", "label": "Compatibility Testing & Validation"},
            {"key": "infrastructure_changes", "label": "Infrastructure & Network Changes"},
            {"key": "security_audits", "label": "Security Audits & Verification"},
            {"key": "training", "label": "Engineering & Governance Training"},
            {"key": "ongoing_maintenance", "label": "Ongoing Crypto-Agility Maintenance"},
        ],
    }


@router.post("/budget/simulate")
def simulate_budget(
    body: BudgetSimulateIn,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    return copilot_engine.calculate_budget_scenario(
        body.assumptions,
        scenario_type=body.scenario_type,
        avg_risk=st.metrics.get("avg_risk", 50.0),
    )


@router.get("/budget/scenarios")
def list_budget_scenarios(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(MigrationBudgetScenario)
        .where(MigrationBudgetScenario.organisation_id == principal.organisation_id)
        .order_by(desc(MigrationBudgetScenario.updated_at), desc(MigrationBudgetScenario.id))
        .limit(30)
    )
    return [budget_row(b) for b in rows]


@router.post("/budget/scenarios", status_code=201)
def save_budget_scenario(
    body: BudgetSaveIn,
    request: Request,
    principal: Principal = Depends(require("finance.write")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    res = copilot_engine.calculate_budget_scenario(
        body.assumptions,
        scenario_type=body.scenario_type,
        avg_risk=st.metrics.get("avg_risk", 50.0),
    )
    scn = MigrationBudgetScenario(
        organisation_id=principal.organisation_id,
        name=body.name.strip(),
        scenario_type=res["scenario_type"],
        currency=res["currency"],
        assumptions=res["assumptions"],
        breakdown=res,
        total_cost=res["total_estimated_cost"],
        budget_utilisation_pct=res["budget_utilisation_pct"],
        created_by=principal.user.id,
    )
    db.add(scn)
    db.flush()
    audit(db, principal, "copilot.budget.save", "migration_budget_scenario", scn.id, {"name": scn.name, "total_cost": scn.total_cost}, request)
    db.commit()
    return budget_row(scn)


@router.delete("/budget/scenarios/{sim_id}")
def delete_budget_scenario(
    sim_id: int,
    request: Request,
    principal: Principal = Depends(require("finance.write")),
    db: Session = Depends(get_db),
):
    scn = db.get(MigrationBudgetScenario, sim_id)
    if not scn or scn.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Migration budget scenario not found in this workspace.")
    db.delete(scn)
    audit(db, principal, "copilot.budget.delete", "migration_budget_scenario", sim_id, {}, request)
    db.commit()
    return {"deleted": sim_id}


@router.post("/budget/compare")
def compare_budget_scenarios(
    body: BudgetCompareIn,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(MigrationBudgetScenario).where(
                MigrationBudgetScenario.organisation_id == principal.organisation_id,
                MigrationBudgetScenario.id.in_(body.scenario_ids),
            )
        )
    )
    if len(rows) < 2:
        raise HTTPException(404, "At least two saved scenarios from this workspace are required for comparison.")
    rows.sort(key=lambda r: r.total_cost)
    lowest = rows[0]
    comparisons = [
        {
            "id": r.id,
            "name": r.name,
            "scenario_type": r.scenario_type,
            "total_cost": r.total_cost,
            "budget_utilisation_pct": r.budget_utilisation_pct,
            "savings_vs_most_expensive": round(rows[-1].total_cost - r.total_cost, 2),
            "cost_above_lowest": round(r.total_cost - lowest.total_cost, 2),
            "categories": r.breakdown.get("categories", {}),
            "estimated_completion_months": r.breakdown.get("estimated_completion_months"),
        }
        for r in rows
    ]
    return {"scenarios": comparisons, "lowest_cost_name": lowest.name, "max_potential_savings": round(rows[-1].total_cost - lowest.total_cost, 2)}
