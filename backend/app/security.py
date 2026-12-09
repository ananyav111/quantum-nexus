"""Authentication, role-based access control, workspace scoping, rate limiting and audit logging."""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import AuditLog, Organisation, User, UserOrgAccess

COOKIE_NAME = "qn_session"

# ---------------------------------------------------------------------------
# Roles & permissions
# ---------------------------------------------------------------------------
ROLES = {
    "platform_admin": "Platform Administrator",
    "org_admin": "Organisation Administrator",
    "ciso": "Chief Information Security Officer",
    "cio": "Chief Information Officer",
    "security_analyst": "Security Analyst / Architect",
    "tprm_manager": "Third-Party Risk Manager",
    "consultant": "Consultant",
    "supplier_user": "Supplier User",
}

ALL_INTERNAL = {"platform_admin", "org_admin", "ciso", "cio", "security_analyst", "tprm_manager", "consultant"}

PERMISSIONS: dict[str, set[str]] = {
    "read": ALL_INTERNAL,
    "supplier.write": {"platform_admin", "org_admin", "ciso", "tprm_manager", "consultant", "security_analyst"},
    "supplier.delete": {"platform_admin", "org_admin", "tprm_manager"},
    "supplier.invite": {"platform_admin", "org_admin", "ciso", "tprm_manager", "consultant"},
    "evidence.write": {"platform_admin", "org_admin", "ciso", "tprm_manager", "consultant", "security_analyst"},
    "evidence.verify": {"platform_admin", "org_admin", "ciso", "security_analyst", "consultant"},
    "scan.run": {"platform_admin", "org_admin", "security_analyst", "consultant"},
    "plan.generate": {"platform_admin", "org_admin", "ciso", "cio", "security_analyst", "consultant"},
    "plan.approve": {"platform_admin", "org_admin", "ciso", "cio"},
    "settings.write": {"platform_admin", "org_admin", "ciso"},
    "monitoring.manage": {"platform_admin", "org_admin", "ciso", "security_analyst", "tprm_manager", "consultant"},
    "finance.write": {"platform_admin", "org_admin", "ciso", "cio", "consultant"},
    "workspace.create": {"platform_admin", "consultant"},
    "users.manage": {"platform_admin", "org_admin"},
    "market.write": {"platform_admin"},
    "audit.read": {"platform_admin", "org_admin", "ciso"},
    "portal": {"supplier_user"},
}


def has_permission(role: str, permission: str) -> bool:
    return role in PERMISSIONS.get(permission, set())


# ---------------------------------------------------------------------------
# Passwords & tokens
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User, organisation_id: int | None) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "org": organisation_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=s.jwt_expiry_minutes)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Request context
# ---------------------------------------------------------------------------
@dataclass
class Principal:
    user: User
    organisation_id: int | None  # active workspace
    role: str

    @property
    def supplier_id(self) -> int | None:
        return self.user.supplier_id

    def can(self, permission: str) -> bool:
        return has_permission(self.role, permission)


def accessible_org_ids(db: Session, user: User) -> list[int]:
    if user.role == "platform_admin":
        return list(db.scalars(select(Organisation.id)))
    ids = {user.organisation_id} if user.organisation_id else set()
    ids |= set(db.scalars(select(UserOrgAccess.organisation_id).where(UserOrgAccess.user_id == user.id)))
    return sorted(i for i in ids if i is not None)


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def get_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session") from None
    user = db.get(User, int(payload.get("sub", 0)))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive or not found")
    org_id = payload.get("org")
    if org_id is not None and user.role != "supplier_user" and org_id not in accessible_org_ids(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Workspace access revoked")
    if user.role == "supplier_user":
        org_id = user.organisation_id
    return Principal(user=user, organisation_id=org_id, role=user.role)


def require(permission: str):
    def dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{principal.role}' lacks permission '{permission}'")
        if permission != "portal" and permission not in {"workspace.create", "market.write"} and principal.organisation_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select a workspace first")
        return principal

    return dep


def require_supplier_user(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.role != "supplier_user" or principal.supplier_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Supplier portal access only")
    return principal


# ---------------------------------------------------------------------------
# Rate limiting (in-process sliding window; replace with Redis for multi-instance deployments)
# ---------------------------------------------------------------------------
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
def audit(
    db: Session,
    principal: Principal | None,
    action: str,
    entity_type: str = "",
    entity_id: object = "",
    details: dict | None = None,
    request: Request | None = None,
    organisation_id: int | None = None,
) -> None:
    db.add(
        AuditLog(
            organisation_id=organisation_id if organisation_id is not None else (principal.organisation_id if principal else None),
            user_id=principal.user.id if principal else None,
            user_email=principal.user.email if principal else "",
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            details=details or {},
            ip=client_ip(request) if request else "",
        )
    )
