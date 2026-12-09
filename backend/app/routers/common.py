from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Supplier
from ..security import Principal
from ..services import pipeline


def get_supplier(db: Session, principal: Principal, supplier_id: int) -> Supplier:
    s = db.get(Supplier, supplier_id)
    if not s or s.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Supplier not found in this workspace")
    if principal.role == "supplier_user" and principal.supplier_id != s.id:
        raise HTTPException(404, "Supplier not found")
    return s


def state(db: Session, principal: Principal) -> pipeline.OrgState:
    return pipeline.get_state(db, principal.organisation_id)


def changed(db: Session, org_id: int) -> None:
    """Invalidate cached scores and recompute so every page reflects the change immediately."""
    pipeline.invalidate(org_id)
    pipeline.recompute(db, org_id)
