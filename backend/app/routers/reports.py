from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..security import Principal, audit, require
from ..services import reports
from .common import get_supplier

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def report_types(principal: Principal = Depends(require("read"))):
    return [{"key": k, "title": v, "formats": ["pdf", "csv"], "requires_supplier": k == "passport"} for k, v in reports.REPORT_TYPES.items()]


@router.get("/{rtype}.{fmt}")
def report(rtype: str, fmt: str, request: Request, supplier_id: int | None = None, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    if rtype not in reports.REPORT_TYPES or fmt not in ("pdf", "csv"):
        raise HTTPException(404, "Unknown report or format")
    if supplier_id is not None:
        get_supplier(db, principal, supplier_id)
    try:
        rep = reports.build(db, principal.organisation_id, rtype, supplier_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    audit(db, principal, "report.export", "report", rtype, {"format": fmt, "supplier_id": supplier_id}, request)
    db.commit()
    slug = re.sub(r"[^a-z0-9]+", "_", f"{rep['organisation']}_{rtype}".lower()).strip("_")
    if fmt == "csv":
        return Response(reports.to_csv(rep), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{slug}.csv"'})
    return Response(reports.to_pdf(rep), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{slug}.pdf"'})
