"""Multi-industry profile configuration and assessment template endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines.industries import (
    INDUSTRIES,
    ONBOARDING_KEYS,
    get_industry_template,
    resolve_industry_key,
    slugify_category,
    valid_categories_for_org,
)
from ..models import Organisation
from ..security import Principal, audit, get_principal, require
from ..services import pipeline

router = APIRouter(prefix="/api", tags=["industries"])


class CustomCategoryIn(BaseModel):
    key: str = Field(min_length=2, max_length=50)
    label: str = Field(min_length=2, max_length=80)
    default_criticality: int = Field(default=3, ge=1, le=5)
    typical_lifetime_years: float = Field(default=7, ge=1, le=100)
    impact_note: str = Field(default="", max_length=300)


class IndustryUpdateIn(BaseModel):
    industry_key: str = Field(min_length=2, max_length=60)
    custom_label: str | None = Field(default=None, max_length=120)
    impact_explanation: str | None = Field(default=None, max_length=1500)
    hndl_focus: str | None = Field(default=None, max_length=500)
    criticality_scale: dict[str, str] | None = None
    evidence_priorities: list[str] | None = None
    custom_categories: list[CustomCategoryIn] | None = None


def active_industry_payload(org: Organisation) -> dict[str, Any]:
    tpl = get_industry_template(org.industry_key or org.industry, org.industry_config)
    return {
        "industry_key": tpl["key"],
        "label": tpl["label"],
        "organisation_industry_name": org.industry,
        "summary": tpl["summary"],
        "impact_explanation": tpl["impact_explanation"],
        "hndl_focus": tpl["hndl_focus"],
        "criticality_scale": tpl["criticality_scale"],
        "evidence_priorities": tpl["evidence_priorities"],
        "supplier_categories": tpl["supplier_categories"],
        "all_categories": valid_categories_for_org(org.industry_key or org.industry, org.industry_config),
        "assessment_questions": tpl["assessment_questions"],
        "config": org.industry_config or {},
        "engine_note": "Industry templates adapt categories, criticality definitions, evidence priorities, and impact explanations without altering core cryptographic risk formulas.",
    }


@router.get("/industries/templates")
def list_templates(principal: Principal = Depends(get_principal)):
    if principal.role == "supplier_user":
        raise HTTPException(403, "Supplier portal users cannot view workspace setup templates")
    return {
        "onboarding_templates": [INDUSTRIES[k] for k in ONBOARDING_KEYS if k in INDUSTRIES],
        "templates": list(INDUSTRIES.values()),
    }


@router.get("/industries")
def list_industries(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    org = db.get(Organisation, principal.organisation_id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    return {
        "active": active_industry_payload(org),
        "onboarding_templates": [INDUSTRIES[k] for k in ONBOARDING_KEYS if k in INDUSTRIES],
        "templates": list(INDUSTRIES.values()),
        "can_edit": principal.can("settings.write"),
    }


@router.get("/industries/{key}/template")
def preview_template(key: str, principal: Principal = Depends(require("read"))):
    resolved = resolve_industry_key(key)
    if key != "custom" and key not in INDUSTRIES and resolved == "custom":
        raise HTTPException(404, "Industry template not found")
    return get_industry_template(resolved)


@router.put("/industry")
def update_industry(
    body: IndustryUpdateIn,
    request: Request,
    principal: Principal = Depends(require("settings.write")),
    db: Session = Depends(get_db),
):
    org = db.get(Organisation, principal.organisation_id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    key = body.industry_key if body.industry_key in INDUSTRIES else resolve_industry_key(body.industry_key)
    if body.industry_key not in INDUSTRIES and key == "custom" and body.industry_key != "custom":
        raise HTTPException(422, f"Unknown industry_key '{body.industry_key}'")

    cfg = dict(org.industry_config or {})
    if body.custom_label is not None:
        cfg["custom_label"] = body.custom_label.strip()
    elif key != "custom":
        cfg.pop("custom_label", None)
    if body.impact_explanation is not None:
        cfg["impact_explanation"] = body.impact_explanation.strip()
    elif key != "custom":
        cfg.pop("impact_explanation", None)
    if body.hndl_focus is not None:
        cfg["hndl_focus"] = body.hndl_focus.strip()
    elif key != "custom":
        cfg.pop("hndl_focus", None)
    if body.criticality_scale is not None:
        cfg["criticality_scale"] = {str(k): str(v)[:300] for k, v in body.criticality_scale.items() if str(k) in {"1", "2", "3", "4", "5"}}
    if body.evidence_priorities is not None:
        cfg["evidence_priorities"] = [x.strip()[:300] for x in body.evidence_priorities if x.strip()][:10]
    if body.custom_categories is not None:
        cleaned = []
        for c in body.custom_categories[:20]:
            ck = slugify_category(c.key)
            if ck:
                cleaned.append({
                    "key": ck,
                    "label": c.label.strip(),
                    "default_criticality": c.default_criticality,
                    "typical_lifetime_years": c.typical_lifetime_years,
                    "impact_note": c.impact_note.strip(),
                })
        cfg["custom_categories"] = cleaned

    tpl = get_industry_template(key, cfg)
    org.industry_key = key
    org.industry = tpl["label"]
    org.industry_config = cfg
    audit(db, principal, "organisation.industry_update", "organisation", org.id, {"industry_key": key, "industry": org.industry}, request)
    db.commit()
    pipeline.invalidate(org.id)
    return active_industry_payload(org)
