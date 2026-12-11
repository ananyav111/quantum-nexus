"""Phase 7 Services: AI Migration Copilot, HiGHS Optimisation Persistence, Priority Overrides, & Budget Simulation."""
from __future__ import annotations

from datetime import date, datetime, timezone
import threading
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..engines import copilot as copilot_engine
from ..engines import predictive as predictive_engine
from ..models import (
    CryptographicAsset,
    CryptoDiscovery,
    Dependency,
    Entity,
    MigrationBudgetScenario,
    MigrationOptimisationRun,
    MigrationRecommendation,
    Organisation,
    Supplier,
)
from ..security import Principal, audit
from ..serializers import iso
from ..services.pipeline import OrgState

WORKFLOW_STATUSES = ("not_started", "assessment", "planned", "in_progress", "testing", "completed", "blocked")
PRIORITY_TIERS = ("critical", "high", "medium", "low")

_LOCKS_GUARD = threading.Lock()
_ORG_LOCKS: dict[int, threading.RLock] = {}


def _org_lock(org_id: int) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _ORG_LOCKS.get(org_id)
        if lock is None:
            lock = threading.RLock()
            _ORG_LOCKS[org_id] = lock
        return lock


def rec_row(r: MigrationRecommendation, supplier_name: str = "", app_name: str = "") -> dict[str, Any]:
    effective_priority = r.priority_override or r.priority_tier
    return {
        "id": r.id,
        "rec_key": r.rec_key,
        "asset_id": r.asset_id,
        "discovery_id": r.discovery_id,
        "supplier_id": r.supplier_id,
        "supplier_name": supplier_name,
        "application_entity_id": r.application_entity_id,
        "application_name": app_name,
        "asset_name": r.asset_name,
        "current_algorithm": r.current_algorithm,
        "key_size": r.key_size,
        "usage": r.usage,
        "purpose_class": r.purpose_class,
        "recommended_target": r.recommended_target,
        "target_standard": r.target_standard,
        "approved_production_config": r.approved_production_config,
        "priority_tier": r.priority_tier,
        "priority_score": r.priority_score,
        "priority_override": r.priority_override,
        "effective_priority": effective_priority,
        "override_justification": r.override_justification,
        "workflow_status": r.workflow_status,
        "owner": r.owner,
        "deadline_date": iso(r.deadline_date),
        "estimated_effort_hours": r.estimated_effort_hours,
        "estimated_cost": r.estimated_cost,
        "required_resources": r.required_resources,
        "dependencies": r.dependencies,
        "compatibility_notes": r.compatibility_notes,
        "validation_requirements": r.validation_requirements,
        "rollback_considerations": r.rollback_considerations,
        "completion_criteria": r.completion_criteria,
        "implementation_notes": r.implementation_notes,
        "priority_breakdown": r.priority_breakdown,
        "approved_by": r.approved_by,
        "approved_at": iso(r.approved_at),
        "updated_at": iso(r.updated_at),
    }


def opt_run_row(r: MigrationOptimisationRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "objective_mode": r.objective_mode,
        "constraints_input": r.constraints_input,
        "solver_name": r.solver_name,
        "solver_status": r.solver_status,
        "solver_message": r.solver_message,
        "solve_time_ms": r.solve_time_ms,
        "objective_value": r.objective_value,
        "selected_rec_ids": r.selected_rec_ids,
        "schedule": r.schedule,
        "summary": r.summary,
        "created_at": iso(r.created_at),
    }


def budget_row(b: MigrationBudgetScenario) -> dict[str, Any]:
    return {
        "id": b.id,
        "name": b.name,
        "scenario_type": b.scenario_type,
        "currency": b.currency,
        "assumptions": b.assumptions,
        "breakdown": b.breakdown,
        "total_cost": b.total_cost,
        "budget_utilisation_pct": b.budget_utilisation_pct,
        "created_at": iso(b.created_at),
        "updated_at": iso(b.updated_at),
    }


def sync_recommendations(db: Session, principal: Principal, st: OrgState, *, force: bool = True) -> list[dict[str, Any]]:
    """Build or refresh explainable MigrationRecommendations from live assets, discoveries, and risk propagation."""
    org_id = principal.organisation_id
    with _org_lock(org_id):
        return _sync_recommendations_locked(db, principal, st, force=force)


def _sync_recommendations_locked(db: Session, principal: Principal, st: OrgState, *, force: bool = True) -> list[dict[str, Any]]:
    org_id = principal.organisation_id
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    entities = {e.id: e for e in db.scalars(select(Entity).where(Entity.organisation_id == org_id))}
    apps_by_id = {e.id: e for e in entities.values() if e.entity_type == "application"}

    existing_rows = list(
        db.scalars(
            select(MigrationRecommendation)
            .where(MigrationRecommendation.organisation_id == org_id)
            .order_by(desc(MigrationRecommendation.priority_score), MigrationRecommendation.id)
        )
    )
    if existing_rows and not force:
        return [
            rec_row(
                r,
                sups[r.supplier_id].name if r.supplier_id in sups else "",
                apps_by_id[r.application_entity_id].name if r.application_entity_id in apps_by_id else "",
            )
            for r in existing_rows
        ]

    org = db.get(Organisation, org_id)
    ind_key = org.industry_key if org else None
    deps = list(db.scalars(select(Dependency).where(Dependency.organisation_id == org_id)))

    # Map supplier -> application links and upstream PKI/infra prerequisites
    sup_to_apps: dict[int, int] = {}
    upstream_sups: dict[int, list[int]] = {}
    for d in deps:
        src = entities.get(d.source_entity_id)
        tgt = entities.get(d.target_entity_id)
        if src and tgt and src.supplier_id and tgt.entity_type == "application":
            sup_to_apps.setdefault(src.supplier_id, tgt.id)
        if src and tgt and src.supplier_id and tgt.supplier_id and src.supplier_id != tgt.supplier_id:
            upstream_sups.setdefault(tgt.supplier_id, []).append(src.supplier_id)

    prop = predictive_engine.propagate_risk(st.snap, st.scores)
    prop_by_node = {n["node_id"]: n for n in prop["nodes"]}

    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == org_id)))
    discoveries = {
        d.imported_asset_id: d
        for d in db.scalars(select(CryptoDiscovery).where(CryptoDiscovery.organisation_id == org_id, CryptoDiscovery.imported_asset_id.is_not(None)))
    }

    hourly = float(st.snap.financial_defaults.get("engineering_hourly_cost", 150.0))
    hrs_per = float(st.snap.financial_defaults.get("engineering_hours_per_asset", 16.0))
    test_per = float(st.snap.financial_defaults.get("testing_cost_per_asset", 850.0))
    dep_per = float(st.snap.financial_defaults.get("deployment_cost_per_asset", 450.0))

    raw_items: list[dict[str, Any]] = []
    # Track first rec_key per supplier to express dependency precedence cleanly
    primary_key_by_sup: dict[int, str] = {}
    for a in assets:
        rec_key = f"asset:{a.id}"
        sup = sups.get(a.supplier_id)
        disc = discoveries.get(a.id)
        app_id = disc.application_entity_id if disc and disc.application_entity_id else sup_to_apps.get(a.supplier_id)
        app_ent = apps_by_id.get(app_id) if app_id else None

        meta = copilot_engine.recommend_pqc_target(
            algorithm=a.algorithm,
            usage=a.usage,
            asset_type=a.asset_type,
            key_size=a.key_size,
            data_lifetime_years=a.data_lifetime_years,
            industry_key=ind_key,
        )
        complexity = 1.4 if (sup and sup.category in ("certificate_authority", "identity_provider", "payment_gateway")) else (1.2 if a.exposure == "public" else 1.0)
        effort = round(hrs_per * complexity, 1)
        cost = round(effort * hourly + test_per + dep_per, 2)

        raw_items.append({
            "rec_key": rec_key,
            "asset_id": a.id,
            "discovery_id": disc.id if disc else None,
            "supplier_id": a.supplier_id,
            "supplier_name": sup.name if sup else "",
            "application_entity_id": app_id,
            "application_name": app_ent.name if app_ent else "",
            "asset_name": a.asset_name,
            "current_algorithm": a.algorithm,
            "key_size": a.key_size,
            "usage": a.usage,
            "criticality": app_ent.criticality if app_ent else (sup.criticality if sup else 3),
            "data_sensitivity": sup.data_sensitivity if sup else "internal",
            "data_lifetime_years": a.data_lifetime_years,
            "cert_expires_at": a.cert_expires_at,
            "migration_status": a.migration_status,
            "estimated_effort_hours": effort,
            "estimated_cost": cost,
            "recommendation_meta": meta,
        })
        if meta["needs_migration"] and a.supplier_id not in primary_key_by_sup:
            primary_key_by_sup[a.supplier_id] = rec_key

    prioritised = copilot_engine.prioritise_assets(
        raw_items,
        propagation_by_node=prop_by_node,
        scores=st.scores,
        snap=st.snap,
    )

    existing = {
        r.rec_key: r
        for r in db.scalars(select(MigrationRecommendation).where(MigrationRecommendation.organisation_id == org_id))
    }

    for item in prioritised:
        rk = item["rec_key"]
        meta = item["recommendation_meta"]
        pre_keys: list[str] = []
        sup_id = item.get("supplier_id")
        if sup_id and sup_id in upstream_sups:
            for u_sid in upstream_sups[sup_id][:2]:
                if u_sid in primary_key_by_sup and primary_key_by_sup[u_sid] != rk:
                    pre_keys.append(primary_key_by_sup[u_sid])

        mapped_status = {
            "not_started": "not_started",
            "planned": "planned",
            "in_progress": "in_progress",
            "migrated": "completed",
            "verified": "completed",
        }.get(item["migration_status"], "not_started")

        resources = ["Applied Cryptography / Security Engineering", "Platform & App Owners"]
        if item.get("supplier_name"):
            resources.append(f"Vendor coordination ({item['supplier_name']})")

        if rk in existing:
            row = existing[rk]
            row.recommended_target = meta["recommended_target"]
            row.target_standard = meta["target_standard"]
            row.purpose_class = meta["purpose_class"]
            row.priority_score = item["priority_score"]
            row.priority_tier = item["priority_tier"]
            row.priority_breakdown = item["priority_breakdown"]
            row.estimated_effort_hours = item["estimated_effort_hours"]
            row.estimated_cost = item["estimated_cost"]
            row.dependencies = pre_keys
            row.compatibility_notes = meta["compatibility_notes"]
            row.validation_requirements = meta["validation_requirements"]
            row.rollback_considerations = meta["rollback_considerations"]
            row.completion_criteria = meta["completion_criteria"]
            if row.workflow_status == "not_started" and mapped_status != "not_started":
                row.workflow_status = mapped_status
        else:
            db.add(
                MigrationRecommendation(
                    organisation_id=org_id,
                    rec_key=rk,
                    asset_id=item["asset_id"],
                    discovery_id=item["discovery_id"],
                    supplier_id=item["supplier_id"],
                    application_entity_id=item["application_entity_id"],
                    asset_name=item["asset_name"],
                    current_algorithm=item["current_algorithm"],
                    key_size=item["key_size"],
                    usage=item["usage"],
                    purpose_class=meta["purpose_class"],
                    recommended_target=meta["recommended_target"],
                    target_standard=meta["target_standard"],
                    priority_tier=item["priority_tier"],
                    priority_score=item["priority_score"],
                    workflow_status=mapped_status,
                    deadline_date=(sups[sup_id].migration_target_date if sup_id in sups else None),
                    estimated_effort_hours=item["estimated_effort_hours"],
                    estimated_cost=item["estimated_cost"],
                    required_resources=resources,
                    dependencies=pre_keys,
                    compatibility_notes=meta["compatibility_notes"],
                    validation_requirements=meta["validation_requirements"],
                    rollback_considerations=meta["rollback_considerations"],
                    completion_criteria=meta["completion_criteria"],
                    priority_breakdown=item["priority_breakdown"],
                )
            )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()

    rows = list(
        db.scalars(
            select(MigrationRecommendation)
            .where(MigrationRecommendation.organisation_id == org_id)
            .order_by(desc(MigrationRecommendation.priority_score), MigrationRecommendation.id)
        )
    )
    return [
        rec_row(
            r,
            sups[r.supplier_id].name if r.supplier_id in sups else "",
            apps_by_id[r.application_entity_id].name if r.application_entity_id in apps_by_id else "",
        )
        for r in rows
    ]


def update_recommendation(
    db: Session,
    principal: Principal,
    rec_id: int,
    patch: dict[str, Any],
    request: Request | None = None,
) -> dict[str, Any]:
    r = db.get(MigrationRecommendation, rec_id)
    if not r or r.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Migration recommendation not found in this workspace.")

    changes: dict[str, Any] = {}
    if patch.get("workflow_status") is not None:
        ws = patch["workflow_status"]
        if ws not in WORKFLOW_STATUSES:
            raise HTTPException(422, f"Invalid workflow_status '{ws}'.")
        r.workflow_status = ws
        changes["workflow_status"] = ws

    if patch.get("owner") is not None:
        r.owner = patch["owner"].strip()
        changes["owner"] = r.owner

    if patch.get("deadline_date") is not None:
        if patch["deadline_date"] == "":
            r.deadline_date = None
        else:
            try:
                r.deadline_date = date.fromisoformat(patch["deadline_date"])
            except ValueError as exc:
                raise HTTPException(422, "Invalid deadline_date (expected YYYY-MM-DD).") from exc
        changes["deadline_date"] = str(r.deadline_date)

    if patch.get("implementation_notes") is not None:
        r.implementation_notes = patch["implementation_notes"].strip()
        changes["implementation_notes"] = True

    if patch.get("priority_override") is not None:
        po = patch["priority_override"]
        if po == "":
            r.priority_override = None
            r.override_justification = ""
            changes["priority_override"] = None
        else:
            if po not in PRIORITY_TIERS:
                raise HTTPException(422, f"Invalid priority_override '{po}'.")
            just = (patch.get("override_justification") or "").strip()
            if len(just) < 5:
                raise HTTPException(422, "Manual priority override requires a justification (min 5 characters).")
            r.priority_override = po
            r.override_justification = just
            changes["priority_override"] = po
            changes["override_justification"] = just

    if patch.get("approve") is True:
        if not principal.can("plan.approve"):
            raise HTTPException(403, "Requires plan.approve role (CISO, CIO, or Admin) to approve migration recommendations.")
        r.approved_by = principal.user.id
        r.approved_at = datetime.now(timezone.utc)
        r.approved_production_config = f"Approved target plan: {r.recommended_target} (human governance sign-off; live config unaffected)"
        if r.workflow_status in ("not_started", "assessment"):
            r.workflow_status = "planned"
        changes["approved"] = True

    r.updated_at = datetime.now(timezone.utc)
    audit(db, principal, "copilot.recommendation.update", "migration_recommendation", r.id, changes, request)
    db.commit()
    sup = db.get(Supplier, r.supplier_id) if r.supplier_id else None
    app_ent = db.get(Entity, r.application_entity_id) if r.application_entity_id else None
    return rec_row(r, sup.name if sup else "", app_ent.name if app_ent else "")


def run_highs_optimisation(
    db: Session,
    principal: Principal,
    st: OrgState,
    params: dict[str, Any],
    request: Request | None = None,
) -> dict[str, Any]:
    org_id = principal.organisation_id
    recs = list(
        db.scalars(
            select(MigrationRecommendation)
            .where(MigrationRecommendation.organisation_id == org_id)
            .order_by(desc(MigrationRecommendation.priority_score), MigrationRecommendation.id)
        )
    )
    if not recs:
        sync_recommendations(db, principal, st)
        recs = list(
            db.scalars(
                select(MigrationRecommendation)
                .where(MigrationRecommendation.organisation_id == org_id)
                .order_by(desc(MigrationRecommendation.priority_score), MigrationRecommendation.id)
            )
        )

    sups = {s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    # Filter to actionable migrations (skip completed and quantum-adequate non-migration records)
    candidates = [
        r
        for r in recs
        if r.workflow_status != "completed"
        and r.purpose_class not in ("quantum_resistant", "hybrid_pqc")
        and "No algorithm replacement required" not in r.recommended_target
        and "Quantum-adequate" not in r.recommended_target
    ]
    # Limit variable count safely (max 150 candidate assets -> at most ~5400 binary vars in 10s solver limit)
    max_candidates = int(params.get("max_candidates", 120))
    candidates = candidates[:max(1, min(150, max_candidates))]

    key_to_id = {r.rec_key: r.id for r in candidates}
    today = datetime.now(timezone.utc).date()

    opt_items: list[copilot_engine.OptItem] = []
    for r in candidates:
        eff_tier = r.priority_override or r.priority_tier
        deadline_m = None
        if r.deadline_date:
            delta_days = (r.deadline_date - today).days
            deadline_m = max(1, (delta_days + 29) // 30)
        opt_items.append(
            copilot_engine.OptItem(
                id=r.id,
                asset_name=r.asset_name,
                cost=r.estimated_cost,
                effort_hours=r.estimated_effort_hours,
                risk_score=r.priority_score,
                priority_tier=eff_tier,
                critical=(eff_tier == "critical"),
                deadline_month=deadline_m,
                depends_on_ids=[key_to_id[k] for k in r.dependencies if k in key_to_id],
                recommended_target=r.recommended_target,
                supplier_name=sups.get(r.supplier_id, ""),
            )
        )

    res = copilot_engine.optimise_with_highs(
        opt_items,
        objective_mode=params.get("objective_mode", "balanced"),
        horizon_months=int(params.get("horizon_months", 12)),
        budget_limit=params.get("budget_limit"),
        monthly_capacity_hours=float(params.get("monthly_capacity_hours", 320.0)),
        critical_deadline_month=params.get("critical_deadline_month"),
        must_include_critical=bool(params.get("must_include_critical", False)),
        require_all=bool(params.get("require_all", False)),
        strict_deadlines=bool(params.get("strict_deadlines", False)),
        respect_dependencies=bool(params.get("respect_dependencies", True)),
        time_limit_s=min(15.0, float(params.get("time_limit_s", 10.0))),
    )

    run = MigrationOptimisationRun(
        organisation_id=org_id,
        name=params.get("name") or f"HiGHS Run ({params.get('objective_mode', 'balanced')})",
        objective_mode=params.get("objective_mode", "balanced"),
        constraints_input={k: v for k, v in params.items() if k != "name"},
        solver_name=res["solver_name"],
        solver_status=res["solver_status"],
        solver_message=res["solver_message"],
        solve_time_ms=res["solve_time_ms"],
        objective_value=res["objective_value"],
        selected_rec_ids=res["selected_rec_ids"],
        schedule=res["schedule"],
        summary=res["summary"] | {"mathematical_model": res["mathematical_model"]},
        created_by=principal.user.id,
    )
    db.add(run)
    db.flush()
    audit(
        db,
        principal,
        "copilot.highs.optimise",
        "migration_optimisation_run",
        run.id,
        {"objective": run.objective_mode, "status": run.solver_status, "selected": len(res["selected_rec_ids"])},
        request,
    )
    db.commit()
    return opt_run_row(run) | {"mathematical_model": res["mathematical_model"]}


def build_command_centre(db: Session, principal: Principal, st: OrgState) -> dict[str, Any]:
    org_id = principal.organisation_id
    recs = sync_recommendations(db, principal, st, force=False)

    need_mig = [
        r
        for r in recs
        if r["purpose_class"] not in ("quantum_resistant", "hybrid_pqc")
        and "No algorithm replacement required" not in r["recommended_target"]
        and "Quantum-adequate" not in r["recommended_target"]
    ]
    completed = [r for r in recs if r["workflow_status"] == "completed"]
    stage_counts = {s: sum(1 for r in recs if r["workflow_status"] == s) for s in WORKFLOW_STATUSES}
    today_iso = datetime.now(timezone.utc).date().isoformat()
    overdue = [r for r in recs if r["deadline_date"] and r["deadline_date"] < today_iso and r["workflow_status"] != "completed"]
    blocked = [r for r in recs if r["workflow_status"] == "blocked"]

    latest_opt = db.scalar(
        select(MigrationOptimisationRun)
        .where(MigrationOptimisationRun.organisation_id == org_id)
        .order_by(desc(MigrationOptimisationRun.created_at), desc(MigrationOptimisationRun.id))
    )
    latest_budget = db.scalar(
        select(MigrationBudgetScenario)
        .where(MigrationBudgetScenario.organisation_id == org_id)
        .order_by(desc(MigrationBudgetScenario.updated_at), desc(MigrationBudgetScenario.id))
    )

    est_total_cost = round(sum(r["estimated_cost"] for r in need_mig if r["workflow_status"] != "completed"), 2)
    available_budget = latest_budget.assumptions.get("total_budget") if latest_budget else st.snap.financial_defaults.get("total_budget", 450000.0)
    total_assets = len(recs)
    completion_pct = round((len(completed) / len(need_mig)) * 100.0, 1) if need_mig else (100.0 if total_assets else 0.0)

    return {
        "organisation": st.snap.organisation_name,
        "is_demo": st.snap.is_demo,
        "summary": {
            "total_crypto_assets": total_assets,
            "assets_requiring_migration": len(need_mig),
            "assets_already_migrated": len(completed),
            "completion_pct": completion_pct,
            "estimated_total_cost": est_total_cost,
            "available_budget": available_budget,
            "critical_blockers": len(blocked) + sum(1 for r in need_mig if r["effective_priority"] == "critical" and r["workflow_status"] == "not_started"),
            "overdue_count": len(overdue),
        },
        "stage_counts": stage_counts,
        "top_priorities": recs[:10],
        "blocked_items": blocked[:8],
        "overdue_items": overdue[:8],
        "latest_optimisation": opt_run_row(latest_opt) if latest_opt else None,
        "latest_budget": budget_row(latest_budget) if latest_budget else None,
    }
