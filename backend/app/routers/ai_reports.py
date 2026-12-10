"""Enterprise AI Report Generator API (/api/ai/reports/*)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import GeneratedReport
from ..security import Principal, audit, require
from ..serializers import iso
from ..services.ai_orchestrator import VALID_MODES
from ..services.ai_reports import (
    AI_REPORT_TYPES,
    generate_ai_report,
    render_ai_report_csv,
    render_ai_report_pdf,
)
from .common import state

router = APIRouter(prefix="/api/ai/reports", tags=["ai-reports"])


class GenerateReportIn(BaseModel):
    report_type: str = Field(min_length=3, max_length=60)
    mode: str | None = Field(default=None, max_length=20)
    provider: str | None = Field(default=None, max_length=30)


def _row(r: GeneratedReport, include_content: bool = True) -> dict:
    out = {
        "id": r.id,
        "report_type": r.report_type,
        "title": r.title,
        "mode": r.mode,
        "provider": r.provider,
        "data_source": r.data_source,
        "created_at": iso(r.created_at),
    }
    if include_content:
        out["content"] = r.content
    return out


@router.get("/types")
def report_types(principal: Principal = Depends(require("read"))):
    return [
        {"key": k, "title": v["title"], "description": v["description"]}
        for k, v in AI_REPORT_TYPES.items()
    ]


@router.get("")
def list_reports(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(GeneratedReport)
        .where(GeneratedReport.organisation_id == principal.organisation_id)
        .order_by(desc(GeneratedReport.created_at), desc(GeneratedReport.id))
        .limit(40)
    )
    return [_row(r, include_content=False) for r in rows]


@router.post("/generate")
def create_report(
    body: GenerateReportIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    if body.report_type not in AI_REPORT_TYPES:
        raise HTTPException(422, f"Unknown report_type '{body.report_type}'. Must be one of: {', '.join(AI_REPORT_TYPES)}.")
    mode = body.mode if body.mode in VALID_MODES else "executive"
    st = state(db, principal)
    payload = generate_ai_report(
        db,
        principal,
        st,
        body.report_type,
        mode=mode,
        requested_provider=body.provider,
    )
    rec = GeneratedReport(
        organisation_id=principal.organisation_id,
        created_by=principal.user.id,
        report_type=body.report_type,
        title=payload["title"],
        mode=payload["mode"],
        provider=payload["provider"],
        data_source=payload["data_source"],
        content=payload,
    )
    db.add(rec)
    db.flush()
    audit(
        db,
        principal,
        "ai_report.generate",
        "generated_report",
        rec.id,
        {"report_type": body.report_type, "mode": mode, "provider": payload["provider"]},
        request,
    )
    db.commit()
    return _row(rec, include_content=True)


def _get_report(db: Session, principal: Principal, report_id: int) -> GeneratedReport:
    rec = db.get(GeneratedReport, report_id)
    if not rec or rec.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Generated report not found in active workspace.")
    return rec


@router.get("/{report_id}")
def get_report(report_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return _row(_get_report(db, principal, report_id), include_content=True)


@router.get("/{report_id}/pdf")
def download_pdf(report_id: int, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rec = _get_report(db, principal, report_id)
    pdf = render_ai_report_pdf(rec.content)
    audit(db, principal, "ai_report.export", "generated_report", rec.id, {"format": "pdf"}, request)
    db.commit()
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="qn-{rec.report_type}-{rec.id}.pdf"'},
    )


@router.get("/{report_id}/csv")
def download_csv(report_id: int, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rec = _get_report(db, principal, report_id)
    csv_bytes = render_ai_report_csv(rec.content)
    audit(db, principal, "ai_report.export", "generated_report", rec.id, {"format": "csv"}, request)
    db.commit()
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="qn-{rec.report_type}-{rec.id}.csv"'},
    )
