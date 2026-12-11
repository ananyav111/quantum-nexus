"""Phase 6 Predictive Intelligence API (/api/predictive/*): Early Warnings, Risk Propagation, Forecasting, Saved Simulations, Digital Twin."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import predictive as predictive_engine
from ..engines import whatif as whatif_engine
from ..engines.defaults import SCHEDULER_DEFAULTS
from ..models import EarlyWarningAlert, PredictionSnapshot, SimulationScenario, Supplier
from ..security import Principal, audit, require
from ..serializers import iso
from ..services.predictive_service import (
    ALERT_CATEGORY_LABELS,
    ALERT_STATUSES,
    alert_row,
    build_digital_twin,
    evaluate_early_warnings,
    generate_and_save_forecast,
)
from ..services.snapshot import effective_config, get_org_settings
from .common import state

router = APIRouter(prefix="/api/predictive", tags=["predictive"])


class AlertPatchIn(BaseModel):
    status: str = Field(min_length=2, max_length=20)
    reviewer_notes: str = Field(default="", max_length=2000)


class SimulationRunIn(BaseModel):
    changes: list[dict[str, Any]] = Field(min_length=1, max_length=12)
    name: str | None = Field(default=None, max_length=200)


class SimulationSaveIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    changes: list[dict[str, Any]] = Field(min_length=1, max_length=12)


class SimulationPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class ForecastRunIn(BaseModel):
    horizon_months: int = Field(default=6, ge=3, le=36)


def _scenario_row(scn: SimulationScenario) -> dict[str, Any]:
    return {
        "id": scn.id,
        "name": scn.name,
        "description": scn.description,
        "changes": scn.changes,
        "baseline_summary": scn.baseline_summary,
        "simulated_summary": scn.simulated_summary,
        "delta_summary": scn.delta_summary,
        "notes": scn.notes,
        "created_at": iso(scn.created_at),
        "updated_at": iso(scn.updated_at),
    }


def _validate_sim_changes(db: Session, org_id: int, changes: list[dict[str, Any]]) -> None:
    valid_suppliers = set(db.scalars(select(Supplier.id).where(Supplier.organisation_id == org_id)))
    for ch in changes:
        if ch.get("supplier_id") is not None and int(ch["supplier_id"]) not in valid_suppliers:
            raise HTTPException(404, "Supplier in scenario does not exist in your workspace.")


@router.get("/alerts")
def list_alerts(
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(EarlyWarningAlert)
            .where(EarlyWarningAlert.organisation_id == principal.organisation_id)
            .order_by(desc(EarlyWarningAlert.detected_at), desc(EarlyWarningAlert.id))
        )
    )
    if not rows:
        st = state(db, principal)
        items = evaluate_early_warnings(db, principal, st)
        db.commit()
    else:
        sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
        items = [alert_row(r, sups.get(r.supplier_id, "")) for r in rows]

    if status:
        items = [x for x in items if x["status"] == status]
    if severity:
        items = [x for x in items if x["severity"] == severity]
    if category:
        items = [x for x in items if x["category"] == category]

    summary = {
        "total": len(items),
        "critical": sum(1 for x in items if x["severity"] == "critical" and x["status"] not in ("resolved", "dismissed")),
        "high": sum(1 for x in items if x["severity"] == "high" and x["status"] not in ("resolved", "dismissed")),
        "new": sum(1 for x in items if x["status"] == "new"),
        "categories": ALERT_CATEGORY_LABELS,
        "statuses": list(ALERT_STATUSES),
    }
    return {"alerts": items, "summary": summary}


@router.post("/alerts/evaluate")
def run_alert_evaluation(
    request: Request,
    principal: Principal = Depends(require("monitoring.manage")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    items = evaluate_early_warnings(db, principal, st)
    audit(db, principal, "predictive.alerts.evaluate", "organisation", principal.organisation_id, {"alert_count": len(items)}, request)
    db.commit()
    return {"alerts": items, "evaluated": len(items)}


@router.patch("/alerts/{alert_id}")
def update_alert_status(
    alert_id: int,
    body: AlertPatchIn,
    request: Request,
    principal: Principal = Depends(require("monitoring.manage")),
    db: Session = Depends(get_db),
):
    if body.status not in ALERT_STATUSES:
        raise HTTPException(422, f"Invalid alert status '{body.status}'. Must be one of: {', '.join(ALERT_STATUSES)}.")
    alert = db.get(EarlyWarningAlert, alert_id)
    if not alert or alert.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Early warning alert not found in this workspace.")
    alert.status = body.status
    if body.reviewer_notes:
        alert.reviewer_notes = body.reviewer_notes.strip()
    alert.updated_by = principal.user.id
    audit(db, principal, "predictive.alerts.update", "early_warning_alert", alert.id, {"status": alert.status}, request)
    db.commit()
    sup = db.get(Supplier, alert.supplier_id) if alert.supplier_id else None
    return alert_row(alert, sup.name if sup else "")


@router.get("/propagation")
def risk_propagation(
    severity: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    focus_node_id: int | None = Query(default=None),
    max_depth: int = Query(default=6, ge=1, le=10),
    attenuation: float = Query(default=0.72, ge=0.2, le=0.95),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    if focus_node_id is not None and focus_node_id not in st.snap.nodes:
        raise HTTPException(404, "Focus node not found in this workspace.")
    res = predictive_engine.propagate_risk(
        st.snap,
        st.scores,
        max_depth=max_depth,
        attenuation=attenuation,
        severity_filter=severity,
        focus_node_id=focus_node_id,
    )
    if entity_type:
        res["nodes"] = [n for n in res["nodes"] if n["entity_type"] == entity_type]
    return res


@router.get("/forecast")
def get_forecast(
    horizon_months: int = Query(default=6, ge=3, le=36),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    return generate_and_save_forecast(db, principal, st, horizon_months=horizon_months, persist=False)


@router.post("/forecast")
def create_forecast_snapshot(
    body: ForecastRunIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    res = generate_and_save_forecast(db, principal, st, horizon_months=body.horizon_months, persist=True)
    audit(
        db,
        principal,
        "predictive.forecast.run",
        "prediction_snapshot",
        res.get("prediction_id"),
        {"horizon_months": body.horizon_months, "sufficient_data": res["sufficient_data"]},
        request,
    )
    db.commit()
    return res


@router.get("/forecast/history")
def list_forecast_history(
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PredictionSnapshot)
        .where(PredictionSnapshot.organisation_id == principal.organisation_id)
        .order_by(desc(PredictionSnapshot.created_at), desc(PredictionSnapshot.id))
        .limit(20)
    )
    return [
        {
            "id": r.id,
            "horizon_months": r.horizon_months,
            "sufficient_data": r.sufficient_data,
            "methodology": r.methodology,
            "confidence_level": r.confidence_level,
            "summary": r.summary,
            "forecasts": r.forecasts,
            "created_at": iso(r.created_at),
        }
        for r in rows
    ]


@router.get("/simulations")
def list_saved_simulations(
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(SimulationScenario)
        .where(SimulationScenario.organisation_id == principal.organisation_id)
        .order_by(desc(SimulationScenario.updated_at), desc(SimulationScenario.id))
        .limit(50)
    )
    return [_scenario_row(r) for r in rows]


@router.post("/simulations/run")
def run_non_persistent_simulation(
    body: SimulationRunIn,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    _validate_sim_changes(db, principal.organisation_id, body.changes)
    cfg = effective_config(get_org_settings(db, principal.organisation_id))
    try:
        res = whatif_engine.run(st.snap, st.scores, body.changes, SCHEDULER_DEFAULTS, cfg["financial_defaults"])
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    res["is_simulated"] = True
    res["scenario_catalog"] = whatif_engine.SCENARIOS
    return res


@router.post("/simulations", status_code=201)
def save_simulation_scenario(
    body: SimulationSaveIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    _validate_sim_changes(db, principal.organisation_id, body.changes)
    cfg = effective_config(get_org_settings(db, principal.organisation_id))
    try:
        res = whatif_engine.run(st.snap, st.scores, body.changes, SCHEDULER_DEFAULTS, cfg["financial_defaults"])
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc

    base_avg = res["baseline"]["avg_risk"]
    sim_avg = res["simulated"]["avg_risk"]
    delta_summary = {
        "avg_risk_delta": round(sim_avg - base_avg, 2),
        "open_vulnerable_delta": res["simulated"]["open_vulnerable_assets"] - res["baseline"]["open_vulnerable_assets"],
        "residual_risk_delta": round(
            res["simulated"]["migration"]["residual_risk_pct"] - res["baseline"]["migration"]["residual_risk_pct"],
            2,
        ),
        "affected_supplier_count": len(res["supplier_deltas"]),
        "disrupted_service_count": len(res["disrupted_services"]),
    }
    scn = SimulationScenario(
        organisation_id=principal.organisation_id,
        name=body.name.strip(),
        description=body.description.strip(),
        changes=body.changes,
        baseline_summary=res["baseline"],
        simulated_summary=res["simulated"],
        delta_summary=delta_summary,
        notes=res["notes"],
        created_by=principal.user.id,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(scn)
    db.flush()
    audit(db, principal, "predictive.simulation.save", "simulation_scenario", scn.id, {"name": scn.name}, request)
    db.commit()
    return _scenario_row(scn)


@router.patch("/simulations/{sim_id}")
def update_saved_simulation(
    sim_id: int,
    body: SimulationPatchIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    scn = db.get(SimulationScenario, sim_id)
    if not scn or scn.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Saved simulation scenario not found in this workspace.")
    if body.name is not None:
        scn.name = body.name.strip()
    if body.description is not None:
        scn.description = body.description.strip()
    scn.updated_at = datetime.now(timezone.utc)
    audit(db, principal, "predictive.simulation.rename", "simulation_scenario", scn.id, {"name": scn.name}, request)
    db.commit()
    return _scenario_row(scn)


@router.delete("/simulations/{sim_id}")
def delete_saved_simulation(
    sim_id: int,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    scn = db.get(SimulationScenario, sim_id)
    if not scn or scn.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Saved simulation scenario not found in this workspace.")
    db.delete(scn)
    audit(db, principal, "predictive.simulation.delete", "simulation_scenario", sim_id, {}, request)
    db.commit()
    return {"deleted": sim_id}


@router.get("/digital-twin")
def digital_twin(
    scenario_id: int | None = Query(default=None),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    return build_digital_twin(db, principal, st, scenario_id=scenario_id)
