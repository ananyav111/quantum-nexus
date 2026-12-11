from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Invitation, Organisation, Supplier, User, UserOrgAccess
from ..security import (
    COOKIE_NAME,
    ROLES,
    Principal,
    accessible_org_ids,
    audit,
    client_ip,
    create_access_token,
    get_principal,
    hash_password,
    hash_token,
    rate_limiter,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)


class SwitchIn(BaseModel):
    organisation_id: int


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=8, max_length=200)
    name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=200)


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    is_prod = (s.environment or "").strip().lower() == "production"
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="strict",
        secure=bool(s.cookie_secure or is_prod),
        max_age=s.jwt_expiry_minutes * 60,
        path="/",
    )


def _me(db: Session, user: User, org_id: int | None) -> dict:
    orgs = [] if user.role == "supplier_user" else [
        {
            "id": o.id,
            "name": o.name,
            "industry": o.industry,
            "industry_key": o.industry_key,
            "is_demo": o.is_demo,
            "onboarding_completed": o.onboarding_completed,
        }
        for o in db.scalars(select(Organisation).where(Organisation.id.in_(accessible_org_ids(db, user))).order_by(Organisation.id))
    ]
    active = db.get(Organisation, org_id) if org_id else None
    supplier = db.get(Supplier, user.supplier_id) if user.supplier_id else None
    has_demo = db.scalar(select(Organisation.id).where(Organisation.is_demo.is_(True)).limit(1)) is not None
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "role_label": ROLES.get(user.role, user.role),
        "preferred_ai_mode": getattr(user, "preferred_ai_mode", "beginner") or "beginner",
        "preferred_language": getattr(user, "preferred_language", "en") or "en",
        "preferred_voice_enabled": getattr(user, "preferred_voice_enabled", True),
        "organisation": {
            "id": active.id,
            "name": active.name,
            "industry": active.industry,
            "industry_key": active.industry_key,
            "is_demo": active.is_demo,
            "onboarding_completed": active.onboarding_completed,
            "size_band": active.size_band,
            "region": active.region,
            "description": active.description,
        } if active else None,
        "workspaces": orgs,
        "supplier": {"id": supplier.id, "name": supplier.name} if supplier else None,
        "has_demo": has_demo,
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not rate_limiter.check(f"login:{ip}", get_settings().login_rate_limit_per_minute):
        raise HTTPException(429, "Too many login attempts. Try again in a minute.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        audit(db, None, "auth.login_failed", "user", "", {"email": body.email}, request)
        db.commit()
        raise HTTPException(401, "Invalid email or password")
    org_id = user.organisation_id
    token = create_access_token(user, org_id)
    _set_cookie(response, token)
    user.last_login_at = datetime.now(timezone.utc)
    principal = Principal(user=user, organisation_id=org_id, role=user.role)
    audit(db, principal, "auth.login", "user", user.id, {}, request)
    db.commit()
    return {"user": _me(db, user, org_id), "token": token}


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not rate_limiter.check(f"register:{ip}", get_settings().login_rate_limit_per_minute):
        raise HTTPException(429, "Too many registration attempts. Try again in a minute.")
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(409, "An account already exists for this email")
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="org_admin",
        organisation_id=None,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    token = create_access_token(user, None)
    _set_cookie(response, token)
    principal = Principal(user=user, organisation_id=None, role=user.role)
    audit(db, principal, "auth.register", "user", user.id, {"email": email}, request, organisation_id=None)
    db.commit()
    return {"user": _me(db, user, None), "token": token}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return _me(db, principal.user, principal.organisation_id)


@router.post("/switch-workspace")
def switch(body: SwitchIn, request: Request, response: Response, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.role == "supplier_user" or body.organisation_id not in accessible_org_ids(db, principal.user):
        raise HTTPException(403, "No access to that workspace")
    prev_org_id = principal.user.organisation_id
    if prev_org_id and prev_org_id != body.organisation_id:
        if not db.scalar(select(UserOrgAccess).where(UserOrgAccess.user_id == principal.user.id, UserOrgAccess.organisation_id == prev_org_id)):
            db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=prev_org_id))
    principal.user.organisation_id = body.organisation_id
    token = create_access_token(principal.user, body.organisation_id)
    _set_cookie(response, token)
    audit(db, principal, "auth.switch_workspace", "organisation", body.organisation_id, {}, request, organisation_id=body.organisation_id)
    db.commit()
    return {"user": _me(db, principal.user, body.organisation_id), "token": token}


@router.post("/enter-demo")
def enter_demo(request: Request, response: Response, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.role == "supplier_user":
        raise HTTPException(403, "Supplier portal users cannot enter the demonstration workspace")
    demo_org = db.scalar(select(Organisation).where(Organisation.is_demo.is_(True)).order_by(Organisation.id))
    if not demo_org:
        raise HTTPException(404, "No demonstration workspace is seeded in this environment")
    prev_org_id = principal.user.organisation_id
    if prev_org_id and prev_org_id != demo_org.id:
        if not db.scalar(select(UserOrgAccess).where(UserOrgAccess.user_id == principal.user.id, UserOrgAccess.organisation_id == prev_org_id)):
            db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=prev_org_id))
    if not db.scalar(select(UserOrgAccess).where(UserOrgAccess.user_id == principal.user.id, UserOrgAccess.organisation_id == demo_org.id)):
        db.add(UserOrgAccess(user_id=principal.user.id, organisation_id=demo_org.id))
    principal.user.organisation_id = demo_org.id
    token = create_access_token(principal.user, demo_org.id)
    _set_cookie(response, token)
    audit(db, principal, "auth.enter_demo", "organisation", demo_org.id, {"organisation": demo_org.name}, request, organisation_id=demo_org.id)
    db.commit()
    return {"user": _me(db, principal.user, demo_org.id), "token": token}


@router.get("/invite/{token}")
def invite_info(token: str, db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))
    exp = inv.expires_at.replace(tzinfo=timezone.utc) if inv and inv.expires_at.tzinfo is None else (inv.expires_at if inv else None)
    if not inv or inv.accepted_at or exp < datetime.now(timezone.utc):
        raise HTTPException(404, "Invitation not found, expired or already used")
    sup = db.get(Supplier, inv.supplier_id)
    org = db.get(Organisation, inv.organisation_id)
    return {"email": inv.email, "supplier_name": sup.name, "organisation_name": org.name, "expires_at": exp.isoformat()}


@router.post("/accept-invite")
def accept_invite(body: AcceptInviteIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if not rate_limiter.check(f"invite:{client_ip(request)}", 10):
        raise HTTPException(429, "Too many attempts")
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(body.token)))
    now = datetime.now(timezone.utc)
    if not inv or inv.accepted_at or (inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=timezone.utc)) < now:
        raise HTTPException(404, "Invitation not found, expired or already used")
    if db.scalar(select(User).where(User.email == inv.email.lower())):
        raise HTTPException(409, "An account already exists for this email")
    user = User(name=body.name, email=inv.email.lower(), password_hash=hash_password(body.password), role="supplier_user",
                organisation_id=inv.organisation_id, supplier_id=inv.supplier_id)
    db.add(user)
    inv.accepted_at = now
    db.flush()
    principal = Principal(user=user, organisation_id=inv.organisation_id, role="supplier_user")
    audit(db, principal, "invite.accepted", "supplier", inv.supplier_id, {}, request)
    db.commit()
    token = create_access_token(user, inv.organisation_id)
    _set_cookie(response, token)
    return {"user": _me(db, user, inv.organisation_id), "token": token}
