"""Quantum Nexus API — FastAPI application entry point."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from .config import get_settings, validate_production_security
from .database import SessionLocal, get_engine
from .models import Organisation
from .routers import admin, ai_reports, analyst, analytics, auth, automation, copilot, doc_intel, evidence, governance, industries, planning, portal, predictive, reports, suppliers, voice
from .security import client_ip, rate_limiter
from .services import pipeline

log = logging.getLogger("quantum_nexus")


async def drift_loop(interval_min: int) -> None:
    """Scheduled technical/evidence drift checks for every workspace."""
    while True:
        await asyncio.sleep(interval_min * 60)
        try:
            db = SessionLocal()
            try:
                for org_id in db.scalars(select(Organisation.id)):
                    pipeline.run_drift_scan(db, org_id, "scheduled")
            finally:
                db.close()
        except Exception:  # noqa: BLE001 - keep the scheduler alive
            log.exception("Scheduled drift scan failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    validate_production_security(s)
    Path(s.storage_dir).mkdir(parents=True, exist_ok=True)
    get_engine()
    task = None
    if s.drift_scan_interval_minutes > 0:
        task = asyncio.create_task(drift_loop(s.drift_scan_interval_minutes))
    yield
    if task:
        task.cancel()


settings = get_settings()
app = FastAPI(
    title="Quantum Nexus API",
    version="1.0.0",
    description="Ecosystem-wide quantum readiness and supplier risk intelligence. All demo data is synthetic and labelled.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/") and not rate_limiter.check(f"api:{client_ip(request)}", settings.api_rate_limit_per_minute):
        return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg", "")} for e in exc.errors()]
    return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error. The incident has been logged."}, status_code=500)


for r in (auth.router, industries.router, suppliers.router, evidence.router, analytics.router, planning.router, admin.router, reports.router, portal.router, analyst.router, analyst.ai_router, doc_intel.router, ai_reports.router, voice.router, automation.router, predictive.router, copilot.router, governance.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    finally:
        db.close()
