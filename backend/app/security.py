"""Authentication, role-based access control, workspace scoping, rate limiting and audit logging."""
from __future__ import annotations

import hashlib
import json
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
# Tamper-evident hash-chained Audit Trail (application-level append-only)
# ---------------------------------------------------------------------------
_AUDIT_LOCK = threading.RLock()


def compute_audit_entry_hash(
    *,
    prev_hash: str,
    organisation_id: int | None,
    user_id: int | None,
    user_email: str,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict,
    result: str,
    correlation_id: str,
    created_at_iso: str,
) -> str:
    canonical = json.dumps(
        {
            "prev_hash": prev_hash,
            "organisation_id": organisation_id,
            "user_id": user_id,
            "user_email": user_email,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": details,
            "result": result,
            "correlation_id": correlation_id,
            "created_at": created_at_iso,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_audit_chain(db: Session, organisation_id: int) -> dict:
    """Verify sequential SHA-256 hash-chain integrity across an organisation's audit log."""
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.organisation_id == organisation_id)
            .order_by(AuditLog.id.asc())
        )
    )
    chained_rows = [r for r in rows if r.entry_hash]
    if not chained_rows:
        return {
            "total_records": len(rows),
            "chained_records": 0,
            "chain_valid": True,
            "broken_at_id": None,
            "note": "No hash-chained records created yet.",
        }
    expected_prev = "0" * 64
    for r in chained_rows:
        if r.prev_hash != expected_prev:
            return {
                "total_records": len(rows),
                "chained_records": len(chained_rows),
                "chain_valid": False,
                "broken_at_id": r.id,
                "note": f"Tamper indicator: prev_hash mismatch at audit entry #{r.id}.",
            }
        recomputed = compute_audit_entry_hash(
            prev_hash=r.prev_hash,
            organisation_id=r.organisation_id,
            user_id=r.user_id,
            user_email=r.user_email,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details or {},
            result=r.result or "success",
            correlation_id=r.correlation_id or "",
            created_at_iso=r.created_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        if recomputed != r.entry_hash:
            return {
                "total_records": len(rows),
                "chained_records": len(chained_rows),
                "chain_valid": False,
                "broken_at_id": r.id,
                "note": f"Tamper indicator: entry_hash digest mismatch at audit entry #{r.id}.",
            }
        expected_prev = r.entry_hash
    return {
        "total_records": len(rows),
        "chained_records": len(chained_rows),
        "chain_valid": True,
        "broken_at_id": None,
        "latest_hash": expected_prev,
        "note": "Application-level append-only SHA-256 hash chain verified intact.",
    }


def audit(
    db: Session,
    principal: Principal | None,
    action: str,
    entity_type: str = "",
    entity_id: object = "",
    details: dict | None = None,
    request: Request | None = None,
    organisation_id: int | None = None,
    result: str = "success",
    correlation_id: str | None = None,
) -> None:
    org_id = organisation_id if organisation_id is not None else (principal.organisation_id if principal else None)
    uid = principal.user.id if principal else None
    uemail = principal.user.email if principal else ""
    eid = str(entity_id)
    det = details or {}
    corr = correlation_id or (request.headers.get("X-Correlation-ID", "") if request else "") or secrets.token_hex(8)
    ts = datetime.now(timezone.utc).replace(microsecond=0)
    with _AUDIT_LOCK:
        prev = "0" * 64
        if org_id is not None:
            pending_hashes = [
                obj.entry_hash
                for obj in db.new
                if isinstance(obj, AuditLog) and obj.organisation_id == org_id and obj.entry_hash
            ]
            if pending_hashes:
                prev = pending_hashes[-1]
            else:
                latest_hash = db.scalar(
                    select(AuditLog.entry_hash)
                    .where(AuditLog.organisation_id == org_id, AuditLog.entry_hash != "")
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
                if latest_hash:
                    prev = latest_hash
        ehash = compute_audit_entry_hash(
            prev_hash=prev,
            organisation_id=org_id,
            user_id=uid,
            user_email=uemail,
            action=action,
            entity_type=entity_type,
            entity_id=eid,
            details=det,
            result=result,
            correlation_id=corr,
            created_at_iso=ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        db.add(
            AuditLog(
                organisation_id=org_id,
                user_id=uid,
                user_email=uemail,
                action=action,
                entity_type=entity_type,
                entity_id=eid,
                details=det,
                ip=client_ip(request) if request else "",
                result=result,
                correlation_id=corr,
                prev_hash=prev,
                entry_hash=ehash,
                created_at=ts,
            )
        )
