"""Workspaces, settings (model configuration), users, audit log and market comparison."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import defaults as D
from ..engines.industries import INDUSTRIES, STARTER_BLUEPRINTS, get_industry_template, resolve_industry_key
from ..models import AuditLog, Dependency, Entity, MarketEntry, Organisation, OrgSettings, User, UserOrgAccess
from ..security import ROLES, Principal, audit, create_access_token, get_principal, hash_password, require
from ..serializers import iso
from ..services import pipeline
from ..services.snapshot import effective_config, get_org_settings
from .auth import _me, _set_cookie
from .industries import active_industry_payload

router = APIRouter(prefix="/api", tags=["admin"])


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    industry: str = Field(default="Financial Services", max_length=100)
    industry_key: str | None = Field(default=None, max_length=60)
    region: str = Field(default="Global", max_length=100)


class WorkspaceInitIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    industry_key: str = Field(min_length=2, max_length=60)
    custom_label: str | None = Field(default=None, max_length=120)
    size_band: str = Field(default="", max_length=40)
    region: str = Field(default="Global", max_length=100)
    description: str = Field(default="", max_length=2000)


@router.get("/workspaces")
def workspaces(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    from ..security import accessible_org_ids

    ids = accessible_org_ids(db, principal.user)
    out = []
    for o in db.scalars(select(Organisation).where(Organisation.id.in_(ids)).order_by(Organisation.id)):
        st = pipeline.get_state(db, o.id)
        out.append({"id": o.id, "name": o.name, "industry": o.industry, "industry_key": o.industry_key, "region": o.region, "is_demo": o.is_demo,
                    "suppliers": st.metrics["total_suppliers"], "assessed": st.metrics["assessed_suppliers"], "avg_risk": st.metrics["avg_risk"],
                    "created_at": iso(o.created_at), "active": o.id == principal.organisation_id})
    return out


@router.post("/workspaces", status_code=201)
def create_workspace(body: WorkspaceIn, request: Request, principal: Principal = Depends(require("workspace.create")), db: Session = Depends(get_db)):
    if db.scalar(select(Organisation).where(func.lower(Organisation.name) == body.name.lower())):
        raise HTTPException(409, "A workspace with this name already exists")
    key = resolve_industry_key(body.industry_key or body.industry)
    cfg = {"custom_label": body.industry.strip()} if key == "custom" and body.industry.strip() and body.industry.strip().lower() != "custom" else {}
    tpl = get_industry_template(key, cfg)
    org = Organisation(name=body.name, industry=tpl["label"] if body.industry_key else body.industry, industry_key=key, industry_config=cfg, region=body.region)
    db.add(org)
    db.flush()
    db.add(OrgSettings(organisation_id=org.id, risk_weights={}, confidence_config={}, lifetime_scenario={}, monitoring_schedule={}, financial_defaults={}, blast_config={}))
    db.add(Entity(organisation_id=org.id, name=body.name, entity_type="organisation", criticality=5))
    if principal.role != "platform_admin":
        db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=org.id))
    audit(db, principal, "workspace.create", "organisation", org.id, body.model_dump(), request, organisation_id=org.id)
    db.commit()
    return {"id": org.id, "name": org.name}


@router.post("/workspaces/initialize", status_code=201)
def initialize_workspace(body: WorkspaceInitIn, request: Request, response: Response, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.role == "supplier_user":
        raise HTTPException(403, "Supplier portal users cannot create organisation workspaces")
    # Any authenticated internal user without a workspace may initialize their first workspace;
    # users with an existing workspace require workspace.create or settings.write.
    if principal.organisation_id is not None and not (principal.can("workspace.create") or principal.can("settings.write")):
        raise HTTPException(403, "Insufficient permissions to create an additional workspace")
    clean_name = body.name.strip()
    if len(clean_name) < 2:
        raise HTTPException(422, "Organisation name must be at least 2 characters")
    if db.scalar(select(Organisation).where(func.lower(Organisation.name) == clean_name.lower())):
        raise HTTPException(409, f"An organisation named '{clean_name}' already exists")

    key = body.industry_key if body.industry_key in INDUSTRIES else resolve_industry_key(body.industry_key)
    if body.industry_key not in INDUSTRIES and key == "custom" and body.industry_key != "custom":
        raise HTTPException(422, f"Unknown industry_key '{body.industry_key}'")
    cfg = {}
    if key == "custom" and body.custom_label and body.custom_label.strip():
        cfg["custom_label"] = body.custom_label.strip()
    tpl = get_industry_template(key, cfg)

    org = Organisation(
        name=clean_name,
        industry=tpl["label"],
        industry_key=key,
        industry_config=cfg,
        region=body.region.strip() or "Global",
        size_band=body.size_band.strip(),
        description=body.description.strip(),
        onboarding_completed=True,
        is_demo=False,
    )
    db.add(org)
    db.flush()
    db.add(OrgSettings(organisation_id=org.id, risk_weights={}, confidence_config={}, lifetime_scenario={}, monitoring_schedule={}, financial_defaults={}, blast_config={}))

    org_node = Entity(organisation_id=org.id, name=org.name, entity_type="organisation", criticality=5)
    db.add(org_node)
    db.flush()

    blueprint = STARTER_BLUEPRINTS.get(key, STARTER_BLUEPRINTS["custom"])
    svc_nodes: dict[str, Entity] = {}
    for svc_name, crit in blueprint.get("services", []):
        node = Entity(organisation_id=org.id, name=svc_name, entity_type="business_service", criticality=crit)
        db.add(node)
        db.flush()
        svc_nodes[svc_name] = node
        db.add(Dependency(organisation_id=org.id, source_entity_id=node.id, target_entity_id=org_node.id, relationship_type="depends_on", strength=1.0, criticality=5))

    for app_name, crit, targets in blueprint.get("apps", []):
        app_node = Entity(organisation_id=org.id, name=app_name, entity_type="application", criticality=crit)
        db.add(app_node)
        db.flush()
        for tname in targets:
            tgt = svc_nodes.get(tname)
            if tgt:
                db.add(Dependency(organisation_id=org.id, source_entity_id=app_node.id, target_entity_id=tgt.id, relationship_type="depends_on", strength=0.85, criticality=tgt.criticality))

    prev_org_id = principal.user.organisation_id
    if prev_org_id and prev_org_id != org.id:
        if not db.scalar(select(UserOrgAccess).where(UserOrgAccess.user_id == principal.user.id, UserOrgAccess.organisation_id == prev_org_id)):
            db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=prev_org_id))
    if not db.scalar(select(UserOrgAccess).where(UserOrgAccess.user_id == principal.user.id, UserOrgAccess.organisation_id == org.id)):
        db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=org.id))
    principal.user.organisation_id = org.id

    token = create_access_token(principal.user, org.id)
    _set_cookie(response, token)
    audit(db, principal, "workspace.initialize", "organisation", org.id, {"industry_key": key, "name": org.name, "size_band": org.size_band}, request, organisation_id=org.id)
    db.commit()
    pipeline.recompute(db, org.id, emit_events=False)
    return {"user": _me(db, principal.user, org.id), "token": token, "industry_profile": active_industry_payload(org)}


class ServiceIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    entity_type: str = Field(pattern="^(business_service|application|infrastructure)$")
    criticality: int = Field(default=3, ge=1, le=5)
    supports: list[int] = Field(default_factory=list)


@router.post("/entities", status_code=201)
def create_entity(body: ServiceIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    from ..models import Dependency

    if db.scalar(select(Entity).where(Entity.organisation_id == principal.organisation_id, Entity.name == body.name, Entity.entity_type == body.entity_type)):
        raise HTTPException(409, "Entity already exists")
    e = Entity(organisation_id=principal.organisation_id, name=body.name, entity_type=body.entity_type, criticality=body.criticality)
    db.add(e)
    db.flush()
    for tid in body.supports:
        t = db.get(Entity, tid)
        if t and t.organisation_id == principal.organisation_id:
            db.add(Dependency(organisation_id=principal.organisation_id, source_entity_id=e.id, target_entity_id=t.id, relationship_type="depends_on", strength=0.85, criticality=t.criticality))
    audit(db, principal, "entity.create", "entity", e.id, body.model_dump(), request)
    db.commit()
    pipeline.invalidate(principal.organisation_id)
    return {"id": e.id}


@router.get("/settings")
def get_settings_(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    st = get_org_settings(db, principal.organisation_id)
    db.commit()
    eff = effective_config(st)
    return {
        "effective": eff,
        "defaults": {"risk_weights": D.RISK_WEIGHTS, "risk_thresholds": D.RISK_THRESHOLDS, "confidence_config": D.CONFIDENCE_CONFIG, "lifetime_scenario": D.LIFETIME_SCENARIO,
                     "monitoring_schedule": D.MONITORING_SCHEDULE, "financial_defaults": D.FINANCIAL_DEFAULTS},
        "can_edit": principal.can("settings.write"),
        "notice": "All model parameters are configurable demonstration defaults, not official standards.",
    }


class SettingsIn(BaseModel):
    risk_weights: dict[str, float] | None = None
    risk_thresholds: dict[str, float] | None = None
    confidence_config: dict[str, Any] | None = None
    lifetime_scenario: dict[str, Any] | None = None
    monitoring_schedule: dict[str, Any] | None = None
    financial_defaults: dict[str, Any] | None = None


@router.put("/settings")
def put_settings(body: SettingsIn, request: Request, principal: Principal = Depends(require("settings.write")), db: Session = Depends(get_db)):
    st = get_org_settings(db, principal.organisation_id)
    if body.risk_weights is not None or body.risk_thresholds is not None:
        rw = dict(st.risk_weights or {})
        if body.risk_weights is not None:
            unknown = set(body.risk_weights) - set(D.RISK_WEIGHTS)
            if unknown or any(v < 0 or v > 10 for v in body.risk_weights.values()):
                raise HTTPException(422, f"Invalid weights (unknown: {sorted(unknown)})")
            if sum(body.risk_weights.values()) <= 0:
                raise HTTPException(422, "At least one weight must be positive")
            rw["weights"] = body.risk_weights
        if body.risk_thresholds is not None:
            t = body.risk_thresholds
            if not (0 < t.get("medium", 0) < t.get("high", 0) < t.get("critical", 0) <= 100):
                raise HTTPException(422, "Thresholds must satisfy 0 < medium < high < critical <= 100")
            rw["thresholds"] = t
        st.risk_weights = rw
    if body.lifetime_scenario is not None:
        ls = body.lifetime_scenario
        active = ls.get("active")
        scen = D.merged(D.LIFETIME_SCENARIO["scenarios"], ls.get("scenarios"))
        if active and active not in scen:
            raise HTTPException(422, "Active scenario must exist")
        for k, v in scen.items():
            if not (1 <= float(v.get("z_years", 0)) <= 50):
                raise HTTPException(422, f"Scenario {k}: z_years must be between 1 and 50")
        st.lifetime_scenario = ls
    if body.confidence_config is not None:
        st.confidence_config = body.confidence_config
    if body.monitoring_schedule is not None:
        st.monitoring_schedule = body.monitoring_schedule
    if body.financial_defaults is not None:
        st.financial_defaults = body.financial_defaults
    audit(db, principal, "settings.update", "organisation", principal.organisation_id, body.model_dump(exclude_none=True), request)
    db.commit()
    pipeline.invalidate(principal.organisation_id)
    pipeline.recompute(db, principal.organisation_id)
    return get_settings_(principal, db)


@router.post("/settings/reset")
def reset_settings(request: Request, principal: Principal = Depends(require("settings.write")), db: Session = Depends(get_db)):
    st = get_org_settings(db, principal.organisation_id)
    st.risk_weights, st.confidence_config, st.lifetime_scenario, st.monitoring_schedule, st.financial_defaults = {}, {}, {}, {}, {}
    audit(db, principal, "settings.reset", "organisation", principal.organisation_id, {}, request)
    db.commit()
    pipeline.invalidate(principal.organisation_id)
    pipeline.recompute(db, principal.organisation_id)
    return {"ok": True}


@router.get("/users")
def users(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return {
        "roles": ROLES,
        "items": [
            {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "role_label": ROLES.get(u.role, u.role), "supplier_id": u.supplier_id,
             "is_active": u.is_active, "last_login_at": iso(u.last_login_at)}
            for u in db.scalars(select(User).where(User.organisation_id == principal.organisation_id).order_by(User.role, User.name))
        ],
        "can_manage": principal.can("users.manage"),
    }


class UserIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    role: str
    password: str = Field(min_length=10, max_length=200)


@router.post("/users", status_code=201)
def create_user(body: UserIn, request: Request, principal: Principal = Depends(require("users.manage")), db: Session = Depends(get_db)):
    if body.role not in ROLES or body.role in ("platform_admin", "supplier_user"):
        raise HTTPException(422, "Invalid role (supplier users are created through invitations)")
    if db.scalar(select(User).where(User.email == str(body.email).lower())):
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name, email=str(body.email).lower(), role=body.role, password_hash=hash_password(body.password), organisation_id=principal.organisation_id)
    db.add(u)
    audit(db, principal, "user.create", "user", "", {"email": u.email, "role": u.role}, request)
    db.commit()
    return {"id": u.id}


@router.get("/audit")
def audit_log(limit: int = 200, principal: Principal = Depends(require("audit.read")), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).where(AuditLog.organisation_id == principal.organisation_id).order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)))
    return [{"id": r.id, "action": r.action, "user_email": r.user_email, "entity_type": r.entity_type, "entity_id": r.entity_id, "details": r.details, "ip": r.ip, "created_at": iso(r.created_at)} for r in rows]


CAPABILITY_LABELS = {
    "supplier_inventory": "Supplier inventory",
    "questionnaires": "Assessment questionnaires",
    "evidence_collection": "Evidence collection",
    "quantum_specific_readiness": "Quantum-specific readiness",
    "evidence_confidence_scoring": "Evidence confidence scoring",
    "multi_tier_mapping": "Multi-tier dependency mapping",
    "blast_radius": "Quantum blast-radius analysis",
    "record_lifetime_urgency": "Record-lifetime (Mosca) urgency",
    "financial_exposure": "Financial exposure modelling",
    "dependency_aware_migration": "Dependency-aware migration optimisation",
}


@router.get("/market")
def market(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return {
        "capabilities": CAPABILITY_LABELS,
        "legend": {"documented": "Documented capability (per vendor/standard materials)", "varies": "Varies by product/configuration",
                   "not_evaluated": "Not evaluated by this team — absence is NOT implied", "not_applicable": "Not applicable (guidance, not software)"},
        "entries": [{"id": m.id, "solution_category": m.solution_category, "examples": m.examples, "description": m.description, "capabilities": m.capabilities,
                     "sources": m.sources, "notes": m.notes} for m in db.scalars(select(MarketEntry).order_by(MarketEntry.sort_order))],
        "disclaimer": "Comparison is configurable and must be verified against current vendor documentation before external use. It does not claim competitors lack any capability.",
        "can_edit": principal.can("market.write"),
    }


class MarketPatch(BaseModel):
    capabilities: dict[str, str] | None = None
    notes: str | None = Field(default=None, max_length=2000)
    sources: list[dict[str, str]] | None = None


@router.put("/market/{entry_id}")
def update_market(entry_id: int, body: MarketPatch, request: Request, principal: Principal = Depends(require("market.write")), db: Session = Depends(get_db)):
    m = db.get(MarketEntry, entry_id)
    if not m:
        raise HTTPException(404, "Entry not found")
    if body.capabilities is not None:
        if any(v not in ("documented", "varies", "not_evaluated", "not_applicable") for v in body.capabilities.values()):
            raise HTTPException(422, "Invalid capability status")
        m.capabilities = {**m.capabilities, **body.capabilities}
    if body.notes is not None:
        m.notes = body.notes
    if body.sources is not None:
        m.sources = body.sources
    audit(db, principal, "market.update", "market_entry", m.id, body.model_dump(exclude_none=True), request)
    db.commit()
    return {"ok": True}
