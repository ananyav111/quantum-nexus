"""Partner Readiness: supplier CRUD, CSV import, passports, invitations, inventory, dependencies, authorised scans."""
from __future__ import annotations

import csv
import io
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines import discovery
from ..engines.crypto import is_quantum_vulnerable, recommended_target
from ..engines.industries import get_industry_template, is_allowed_category, valid_categories_for_org
from ..models import (
    Assessment,
    Attestation,
    CompatibilityTest,
    CryptographicAsset,
    Dependency,
    Entity,
    Evidence,
    Invitation,
    MonitoringEvent,
    Organisation,
    RiskAssessment,
    Supplier,
)
from ..security import Principal, audit, hash_token, require
from ..serializers import asset_row, event_row, evidence_row, iso, score_detail, supplier_row
from ..services.attest import disclosed_view
from .common import changed, get_supplier, state

router = APIRouter(prefix="/api", tags=["partner-readiness"])

CATEGORIES = ["cloud_provider", "identity_provider", "certificate_authority", "payment_gateway", "data_centre", "software_vendor",
              "infrastructure", "managed_service", "telecom", "analytics", "messaging", "consulting"]
RELATIONSHIPS = ["supplies", "hosts", "depends_on", "integrates_with", "authenticates_through", "issues_certificates_for", "provides_infrastructure_to"]
ENTITY_TYPE_FOR = {"cloud_provider": "cloud_provider", "identity_provider": "identity_provider", "certificate_authority": "certificate_authority",
                   "payment_gateway": "payment_gateway", "data_centre": "data_centre", "software_vendor": "software_vendor"}


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    industry: str = Field(default="Technology", max_length=100)
    category: str = "software_vendor"
    tier: int = Field(default=1, ge=1, le=6)
    criticality: int = Field(default=3, ge=1, le=5)
    description: str = Field(default="", max_length=2000)
    country: str = Field(default="", max_length=80)
    contact_email: EmailStr | None = None
    internet_exposed: bool = False
    data_sensitivity: Literal["public", "internal", "confidential", "restricted"] = "internal"
    data_lifetime_years: float = Field(default=5, ge=0, le=100)
    migration_years_estimate: float = Field(default=2, ge=0, le=20)
    migration_target_date: date | None = None
    provides_to: list[int] = Field(default_factory=list, description="Entity ids this supplier provides to")
    relationship_type: str = "supplies"

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if not v or len(v) > 50 or not all(ch.isalnum() or ch == "_" for ch in v):
            raise ValueError("category must be a valid slug (letters, digits, underscores)")
        return v.lower()

    @field_validator("relationship_type")
    @classmethod
    def _rel(cls, v):
        if v not in RELATIONSHIPS:
            raise ValueError(f"relationship_type must be one of {RELATIONSHIPS}")
        return v


class SupplierPatch(BaseModel):
    industry: str | None = None
    category: str | None = None
    tier: int | None = Field(default=None, ge=1, le=6)
    criticality: int | None = Field(default=None, ge=1, le=5)
    description: str | None = None
    country: str | None = None
    contact_email: EmailStr | None = None
    internet_exposed: bool | None = None
    data_sensitivity: Literal["public", "internal", "confidential", "restricted"] | None = None
    data_lifetime_years: float | None = Field(default=None, ge=0, le=100)
    migration_years_estimate: float | None = Field(default=None, ge=0, le=20)
    migration_target_date: date | None = None
    authorised_scan_targets: list[str] | None = None


def _create_supplier(db: Session, org_id: int, body: SupplierIn) -> Supplier:
    org = db.get(Organisation, org_id)
    if not is_allowed_category(body.category, org.industry_key if org else None, org.industry_config if org else None):
        raise HTTPException(422, f"Unsupported category '{body.category}' for active industry")
    if db.scalar(select(Supplier).where(Supplier.organisation_id == org_id, func.lower(Supplier.name) == body.name.lower())):
        raise HTTPException(409, f"Supplier '{body.name}' already exists")
    s = Supplier(
        organisation_id=org_id, name=body.name.strip(), industry=body.industry, category=body.category, tier=body.tier, criticality=body.criticality,
        description=body.description, country=body.country, contact_email=str(body.contact_email or ""), internet_exposed=body.internet_exposed,
        data_sensitivity=body.data_sensitivity, data_lifetime_years=body.data_lifetime_years, migration_years_estimate=body.migration_years_estimate,
        migration_target_date=body.migration_target_date, assessed=False, next_assessment_at=datetime.now(timezone.utc) + timedelta(days=30),
        authorised_scan_targets=[],
    )
    db.add(s)
    db.flush()
    ent = Entity(organisation_id=org_id, name=s.name, entity_type=ENTITY_TYPE_FOR.get(s.category, "supplier"), supplier_id=s.id, criticality=s.criticality, description=s.description)
    db.add(ent)
    db.flush()
    for tid in body.provides_to:
        tgt = db.get(Entity, tid)
        if tgt and tgt.organisation_id == org_id and tgt.id != ent.id:
            db.add(Dependency(organisation_id=org_id, source_entity_id=ent.id, target_entity_id=tgt.id, relationship_type=body.relationship_type, strength=0.7, criticality=tgt.criticality))
    return s


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
@router.get("/suppliers")
def list_suppliers(
    search: str | None = None,
    tier: int | None = None,
    status: str | None = None,
    risk: str | None = None,
    confidence: str | None = None,
    criticality: int | None = None,
    category: str | None = None,
    sort: str = "risk_score",
    order: Literal["asc", "desc"] = "desc",
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    st = state(db, principal)
    q = select(Supplier).where(Supplier.organisation_id == principal.organisation_id)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Supplier.name).like(like), func.lower(Supplier.industry).like(like)))
    if tier:
        q = q.where(Supplier.tier == tier)
    if criticality:
        q = q.where(Supplier.criticality == criticality)
    if category:
        q = q.where(Supplier.category == category)
    rows = [supplier_row(s, st.scores.get(s.id)) for s in db.scalars(q)]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if risk:
        rows = [r for r in rows if r["risk_category"] == risk]
    if confidence:
        rows = [r for r in rows if r["confidence_level"] == confidence]
    valid_sorts = {"risk_score", "confidence_score", "name", "tier", "criticality", "readiness_score", "migration_progress", "last_assessed_at", "blast_radius"}
    key = sort if sort in valid_sorts else "risk_score"
    rows.sort(key=lambda r: (r[key] is None, r[key] or 0) if key != "name" else r["name"].lower(), reverse=order == "desc")
    org = db.get(Organisation, principal.organisation_id)
    cat_meta = valid_categories_for_org(org.industry_key if org else None, org.industry_config if org else None)
    return {"items": rows, "total": len(rows), "metrics": st.metrics, "categories": [c["key"] for c in cat_meta], "category_meta": cat_meta}


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    s = _create_supplier(db, principal.organisation_id, body)
    audit(db, principal, "supplier.create", "supplier", s.id, {"name": s.name}, request)
    db.commit()
    changed(db, principal.organisation_id)
    st = state(db, principal)
    return supplier_row(s, st.scores.get(s.id))


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, body: SupplierPatch, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    data = body.model_dump(exclude_unset=True)
    if "category" in data:
        org = db.get(Organisation, principal.organisation_id)
        if not is_allowed_category(data["category"], org.industry_key if org else None, org.industry_config if org else None):
            raise HTTPException(422, "Invalid category")
    if "authorised_scan_targets" in data:
        data["authorised_scan_targets"] = [t.strip().lower() for t in data["authorised_scan_targets"] if t.strip()][:50]
    for k, v in data.items():
        setattr(s, k, str(v) if k == "contact_email" and v is not None else v)
    ent = db.scalar(select(Entity).where(Entity.supplier_id == s.id))
    if ent and "criticality" in data:
        ent.criticality = s.criticality
    audit(db, principal, "supplier.update", "supplier", s.id, {k: iso(v) for k, v in data.items()}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return supplier_row(s, state(db, principal).scores.get(s.id))


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(supplier_id: int, request: Request, principal: Principal = Depends(require("supplier.delete")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    audit(db, principal, "supplier.delete", "supplier", s.id, {"name": s.name}, request)
    ent = db.scalar(select(Entity).where(Entity.supplier_id == s.id))
    if ent:
        db.query(Dependency).filter(or_(Dependency.source_entity_id == ent.id, Dependency.target_entity_id == ent.id)).delete()
        db.delete(ent)
    db.delete(s)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True}


CSV_COLUMNS = ["name", "industry", "category", "tier", "criticality", "country", "contact_email", "internet_exposed", "data_sensitivity",
               "data_lifetime_years", "migration_years_estimate", "migration_target_date", "provides_to"]


@router.get("/suppliers/import/template", response_class=PlainTextResponse)
def import_template(principal: Principal = Depends(require("read"))):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(CSV_COLUMNS)
    w.writerow(["Example Analytics Ltd", "Data & Analytics", "analytics", 1, 3, "United Kingdom", "security@example.demo", "true", "confidential", 7, 2, "2028-03-31", "Enterprise Data Lake"])
    w.writerow(["Example Sub-Processor", "Managed IT Services", "managed_service", 2, 2, "India", "", "false", "internal", 3, 1.5, "", "Example Analytics Ltd"])
    return PlainTextResponse(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=supplier_import_template.csv"})


@router.post("/suppliers/import")
async def import_csv(request: Request, file: UploadFile = File(...), principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(413, "CSV too large (max 2 MB)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "CSV must be UTF-8 encoded") from None
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "name" not in [f.strip().lower() for f in reader.fieldnames]:
        raise HTTPException(422, "CSV must include a 'name' column. Download the template for the full format.")
    created, skipped, errors = [], [], []
    pending_links: list[tuple[Supplier, list[str]]] = []
    entities = {e.name.lower(): e for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    missing_info: dict[str, list[str]] = {}
    for i, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        name = row.get("name", "")
        if not name:
            errors.append({"row": i, "error": "Missing name"})
            continue
        try:
            body = SupplierIn(
                name=name,
                industry=row.get("industry") or "Technology",
                category=row.get("category") or "software_vendor",
                tier=int(row.get("tier") or 1),
                criticality=int(row.get("criticality") or 3),
                country=row.get("country", ""),
                contact_email=row.get("contact_email") or None,
                internet_exposed=(row.get("internet_exposed", "").lower() in ("true", "yes", "1", "y")),
                data_sensitivity=row.get("data_sensitivity") or "internal",
                data_lifetime_years=float(row.get("data_lifetime_years") or 5),
                migration_years_estimate=float(row.get("migration_years_estimate") or 2),
                migration_target_date=date.fromisoformat(row["migration_target_date"]) if row.get("migration_target_date") else None,
            )
        except Exception as exc:  # noqa: BLE001 - report row-level validation errors
            errors.append({"row": i, "error": str(exc).split("\n")[0][:200]})
            continue
        if db.scalar(select(Supplier).where(Supplier.organisation_id == principal.organisation_id, func.lower(Supplier.name) == name.lower())):
            skipped.append({"row": i, "name": name, "reason": "already exists"})
            continue
        s = _create_supplier(db, principal.organisation_id, body)
        created.append(s)
        missing = [c for c in ("contact_email", "data_lifetime_years", "migration_target_date", "criticality") if not row.get(c)]
        if missing:
            missing_info[s.name] = missing
        links = [x.strip() for x in (row.get("provides_to") or "").split(";") if x.strip()]
        if not links and row.get("provides_to"):
            links = [row["provides_to"]]
        pending_links.append((s, links))
    db.flush()
    entities = {e.name.lower(): e for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id))}
    unresolved = []
    for s, links in pending_links:
        src = entities.get(s.name.lower())
        for ln in links:
            tgt = entities.get(ln.lower())
            if tgt and src and tgt.id != src.id:
                db.add(Dependency(organisation_id=principal.organisation_id, source_entity_id=src.id, target_entity_id=tgt.id, relationship_type="supplies", strength=0.6, criticality=tgt.criticality))
            else:
                unresolved.append({"supplier": s.name, "provides_to": ln})
    audit(db, principal, "supplier.import_csv", "supplier", "", {"created": len(created), "skipped": len(skipped), "errors": len(errors)}, request)
    db.commit()
    changed(db, principal.organisation_id)
    st = state(db, principal)
    imported_rows = [supplier_row(s, st.scores.get(s.id)) for s in created]
    dist: dict[str, int] = {}
    for r in imported_rows:
        dist[r["risk_category"]] = dist.get(r["risk_category"], 0) + 1
    return {
        "created": len(created),
        "skipped": skipped,
        "errors": errors,
        "unresolved_links": unresolved,
        "imported": imported_rows,
        "initial_risk_distribution": dist,
        "missing_information": missing_info,
        "assessment_coverage_pct": st.metrics["assessment_coverage_pct"],
        "recommended_next_action": (
            f"Invite the {len(created)} new supplier(s) to complete the PQC readiness questionnaire, starting with the highest-criticality ones."
            if created else "No new suppliers imported."
        ),
        "note": "Initial risk for new suppliers uses unknown-inventory priors: missing evidence is never treated as safe.",
    }


@router.get("/suppliers/{supplier_id}/passport")
def passport(supplier_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    st = state(db, principal)
    sc = st.scores[s.id]
    now = st.snap.now
    ent = db.scalar(select(Entity).where(Entity.supplier_id == s.id))
    deps_up, deps_down = [], []
    if ent:
        for d in db.scalars(select(Dependency).where(Dependency.target_entity_id == ent.id)):
            src = st.snap.nodes.get(d.source_entity_id)
            if src:
                deps_up.append({"id": d.id, "entity_id": src.id, "name": src.name, "entity_type": src.entity_type, "supplier_id": src.supplier_id, "relationship_type": d.relationship_type, "strength": d.strength, "redundant": d.redundant})
        for d in db.scalars(select(Dependency).where(Dependency.source_entity_id == ent.id)):
            tgt = st.snap.nodes.get(d.target_entity_id)
            if tgt:
                deps_down.append({"id": d.id, "entity_id": tgt.id, "name": tgt.name, "entity_type": tgt.entity_type, "supplier_id": tgt.supplier_id, "relationship_type": d.relationship_type, "strength": d.strength, "redundant": d.redundant})
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.supplier_id == s.id).order_by(CryptographicAsset.quantum_vulnerable.desc(), CryptographicAsset.asset_type)))
    alg_breakdown: dict[str, int] = {}
    for a in assets:
        alg_breakdown[a.algorithm] = alg_breakdown.get(a.algorithm, 0) + 1
    evidence = [evidence_row(e, s.name, now) for e in db.scalars(select(Evidence).where(Evidence.supplier_id == s.id).order_by(Evidence.issued_at.desc()))]
    history = [
        {"assessed_at": iso(r.assessed_at), "risk_score": r.risk_score, "confidence_score": r.confidence_score, "risk_category": r.risk_category}
        for r in db.scalars(select(RiskAssessment).where(RiskAssessment.supplier_id == s.id).order_by(RiskAssessment.assessed_at))
    ]
    events = [event_row(e, s.name) for e in db.scalars(select(MonitoringEvent).where(MonitoringEvent.supplier_id == s.id).order_by(MonitoringEvent.detected_at.desc()).limit(25))]
    compat = [
        {"id": c.id, "test_type": c.test_type, "target": c.target, "algorithm": c.algorithm, "result": c.result, "details": c.details, "source": c.source, "executed_at": iso(c.executed_at), "is_demo": c.is_demo}
        for c in db.scalars(select(CompatibilityTest).where(CompatibilityTest.supplier_id == s.id).order_by(CompatibilityTest.executed_at.desc()))
    ]
    atts = [
        {"id": a.id, "scope": a.scope, "algorithm": a.algorithm, "issued_at": iso(a.issued_at), "expires_at": iso(a.expires_at), "revoked": a.revoked,
         "disclosed_claims": {k: v["value"] for k, v in disclosed_view(a, False).items()}, "undisclosed_count": len(a.salted_claims) - len(a.disclosed_claim_keys)}
        for a in db.scalars(select(Attestation).where(Attestation.supplier_id == s.id))
    ]
    questionnaire = db.scalar(select(Assessment).where(Assessment.supplier_id == s.id).order_by(Assessment.created_at.desc()))
    timeline = []
    if s.created_at:
        timeline.append({"date": iso(s.created_at), "label": "Supplier onboarded", "kind": "milestone"})
    if questionnaire and questionnaire.submitted_at:
        timeline.append({"date": iso(questionnaire.submitted_at), "label": "Readiness questionnaire submitted", "kind": "assessment"})
    for e in evidence:
        timeline.append({"date": e["issued_at"], "label": f"Evidence: {e['title']} ({e['verification_status']})", "kind": "evidence"})
    for c in compat:
        timeline.append({"date": c["executed_at"], "label": f"Compatibility test {c['test_type'].replace('_', ' ')}: {c['result']}", "kind": "test"})
    if s.last_assessed_at:
        timeline.append({"date": iso(s.last_assessed_at), "label": "Last assessment", "kind": "assessment"})
    if s.next_assessment_at:
        timeline.append({"date": iso(s.next_assessment_at), "label": "Next reassessment due", "kind": "future"})
    if s.migration_target_date:
        timeline.append({"date": iso(s.migration_target_date), "label": "Committed PQC migration milestone", "kind": "future"})
    timeline.sort(key=lambda t: t["date"] or "")
    services = []
    if sc.blast:
        services = [{"id": n, "name": st.snap.nodes[n].name, "criticality": st.snap.nodes[n].criticality} for n in sc.blast.affected_services]
    org = db.get(Organisation, principal.organisation_id)
    ind = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)
    return {
        "supplier": supplier_row(s, sc),
        "entity_id": ent.id if ent else None,
        "authorised_scan_targets": s.authorised_scan_targets,
        "score": score_detail(sc, st.snap.nodes),
        "business_services": services,
        "industry_context": {
            "industry_key": ind["key"],
            "industry_label": ind["label"],
            "criticality_meaning": ind["criticality_scale"].get(str(s.criticality), ""),
            "impact_explanation": ind["impact_explanation"],
            "hndl_focus": ind["hndl_focus"],
        },
        "dependencies": {"upstream": deps_up, "downstream": deps_down},
        "assets": [asset_row(a, s.name) for a in assets],
        "algorithm_breakdown": alg_breakdown,
        "evidence": evidence,
        "risk_history": history,
        "events": events,
        "compatibility_tests": compat,
        "attestations": atts,
        "questionnaire": {"answers": questionnaire.answers, "completeness": questionnaire.completeness, "status": questionnaire.status, "submitted_at": iso(questionnaire.submitted_at)} if questionnaire else None,
        "timeline": timeline,
        "data_notice": "Demonstration data — fictional supplier; simulated results are labelled." if s.is_demo else "",
    }


class InviteIn(BaseModel):
    email: EmailStr


@router.post("/suppliers/{supplier_id}/invite")
def invite_supplier(supplier_id: int, body: InviteIn, request: Request, principal: Principal = Depends(require("supplier.invite")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    token = secrets.token_urlsafe(32)
    inv = Invitation(organisation_id=principal.organisation_id, supplier_id=s.id, email=str(body.email).lower(), token_hash=hash_token(token),
                     expires_at=datetime.now(timezone.utc) + timedelta(days=14), created_by=principal.user.id)
    db.add(inv)
    if not s.contact_email:
        s.contact_email = str(body.email)
    audit(db, principal, "supplier.invite", "supplier", s.id, {"email": str(body.email)}, request)
    db.commit()
    return {
        "invitation_id": inv.id,
        "accept_path": f"/portal/accept?token={token}",
        "expires_at": inv.expires_at.isoformat(),
        "delivery": "Email delivery is not configured in this deployment — share the acceptance link securely with the supplier contact.",
    }


@router.get("/suppliers/{supplier_id}/invitations")
def list_invitations(supplier_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, supplier_id)
    return [
        {"id": i.id, "email": i.email, "expires_at": iso(i.expires_at), "accepted_at": iso(i.accepted_at), "created_at": iso(i.created_at)}
        for i in db.scalars(select(Invitation).where(Invitation.supplier_id == s.id).order_by(Invitation.created_at.desc()))
    ]


class ScanIn(BaseModel):
    target: str = Field(min_length=3, max_length=253)
    port: int = Field(default=443, ge=1, le=65535)


@router.post("/suppliers/{supplier_id}/scan")
def authorised_scan(supplier_id: int, body: ScanIn, request: Request, principal: Principal = Depends(require("scan.run")), db: Session = Depends(get_db)):
    """Probe a TLS endpoint ONLY if it is on the supplier's authorised scan list."""
    s = get_supplier(db, principal, supplier_id)
    target = body.target.strip().lower()
    if target not in (s.authorised_scan_targets or []):
        audit(db, principal, "scan.denied", "supplier", s.id, {"target": target}, request)
        db.commit()
        raise HTTPException(403, "Target is not on this supplier's authorised scan list. Record written authorisation and add it to the list first.")
    audit(db, principal, "scan.run", "supplier", s.id, {"target": target, "port": body.port}, request)
    try:
        res = discovery.probe_tls(target, body.port)
    except Exception as exc:  # noqa: BLE001 - network failures are reported, not raised
        db.commit()
        return {"executed": False, "error": f"Probe failed: {type(exc).__name__}: {str(exc)[:200]}", "note": "No result recorded."}
    cert = res.get("certificate") or {}
    if cert:
        db.add(CryptographicAsset(organisation_id=s.organisation_id, supplier_id=s.id, asset_name=f"TLS {target}:{body.port}", asset_type="tls_endpoint",
                                  algorithm=cert["algorithm"], key_size=cert.get("key_size"), usage="authentication", location=f"{target}:{body.port}",
                                  exposure="internet", data_lifetime_years=s.data_lifetime_years, quantum_vulnerable=cert["quantum_vulnerable"],
                                  discovery_source="tls_probe", verification_status="verified", cert_expires_at=cert.get("cert_expires_at"),
                                  target_algorithm=recommended_target(cert["algorithm"], "authentication")))
    db.add(Evidence(organisation_id=s.organisation_id, supplier_id=s.id, evidence_type="technical_scan", title=f"Authorised TLS probe {target}:{body.port}",
                    source="platform", verification_status="verified", issued_at=datetime.now(timezone.utc), expires_at=datetime.now(timezone.utc) + timedelta(days=90),
                    scope=["technical"], notes=f"TLS {res.get('tls_version')} cipher {res.get('cipher')}. Real probe executed by Quantum Nexus."))
    db.commit()
    changed(db, principal.organisation_id)
    return {"executed": True, "result": {**res, "certificate": {k: iso(v) for k, v in cert.items()}}}


# ---------------------------------------------------------------------------
# Cryptographic inventory
# ---------------------------------------------------------------------------
@router.get("/assets")
def list_assets(
    supplier_id: int | None = None,
    vulnerable: bool | None = None,
    algorithm: str | None = None,
    migration_status: str | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    q = select(CryptographicAsset, Supplier.name).join(Supplier, Supplier.id == CryptographicAsset.supplier_id).where(CryptographicAsset.organisation_id == principal.organisation_id)
    if supplier_id:
        q = q.where(CryptographicAsset.supplier_id == supplier_id)
    if vulnerable is not None:
        q = q.where(CryptographicAsset.quantum_vulnerable == vulnerable)
    if algorithm:
        q = q.where(CryptographicAsset.algorithm == algorithm)
    if migration_status:
        q = q.where(CryptographicAsset.migration_status == migration_status)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(CryptographicAsset.asset_name).like(like), func.lower(Supplier.name).like(like), func.lower(CryptographicAsset.location).like(like)))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(CryptographicAsset.id).offset((page - 1) * page_size).limit(page_size)).all()
    by_alg = dict(db.execute(select(CryptographicAsset.algorithm, func.count()).where(CryptographicAsset.organisation_id == principal.organisation_id).group_by(CryptographicAsset.algorithm)).all())
    by_status = dict(db.execute(select(CryptographicAsset.migration_status, func.count()).where(CryptographicAsset.organisation_id == principal.organisation_id).group_by(CryptographicAsset.migration_status)).all())
    by_source = dict(db.execute(select(CryptographicAsset.discovery_source, func.count()).where(CryptographicAsset.organisation_id == principal.organisation_id).group_by(CryptographicAsset.discovery_source)).all())
    return {"items": [asset_row(a, n) for a, n in rows], "total": total, "page": page, "page_size": page_size,
            "by_algorithm": by_alg, "by_migration_status": by_status, "by_discovery_source": by_source}


class AssetPatch(BaseModel):
    migration_status: Literal["not_started", "planned", "in_progress", "migrated", "verified", "not_applicable"] | None = None
    verification_status: Literal["unverified", "pending", "verified"] | None = None
    data_lifetime_years: float | None = Field(default=None, ge=0, le=100)


@router.patch("/assets/{asset_id}")
def update_asset(asset_id: int, body: AssetPatch, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    a = db.get(CryptographicAsset, asset_id)
    if not a or a.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Asset not found")
    data = body.model_dump(exclude_unset=True)
    if data.get("migration_status") == "verified" and not principal.can("evidence.verify"):
        raise HTTPException(403, "Only verifiers can mark a migration as verified")
    for k, v in data.items():
        setattr(a, k, v)
    audit(db, principal, "asset.update", "asset", a.id, data, request)
    db.commit()
    changed(db, principal.organisation_id)
    return asset_row(a)


class AssetIn(BaseModel):
    supplier_id: int
    asset_name: str = Field(min_length=2, max_length=255)
    asset_type: str = Field(default="tls_endpoint", max_length=40)
    algorithm: str = Field(min_length=2, max_length=60)
    key_size: int | None = Field(default=None, ge=0, le=65536)
    usage: Literal["key_exchange", "encryption", "signature", "authentication"] = "key_exchange"
    location: str = Field(default="", max_length=255)
    exposure: Literal["internet", "internal"] = "internal"
    data_lifetime_years: float = Field(default=5, ge=0, le=100)


@router.post("/assets", status_code=201)
def create_asset(body: AssetIn, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    s = get_supplier(db, principal, body.supplier_id)
    a = CryptographicAsset(organisation_id=s.organisation_id, supplier_id=s.id, asset_name=body.asset_name, asset_type=body.asset_type, algorithm=body.algorithm,
                           key_size=body.key_size, usage=body.usage, location=body.location, exposure=body.exposure, data_lifetime_years=body.data_lifetime_years,
                           quantum_vulnerable=is_quantum_vulnerable(body.algorithm, body.key_size), discovery_source="manual", verification_status="unverified",
                           migration_status="not_started" if is_quantum_vulnerable(body.algorithm) else "not_applicable", target_algorithm=recommended_target(body.algorithm, body.usage))
    db.add(a)
    s.assessed = True
    audit(db, principal, "asset.create", "supplier", s.id, {"asset": body.asset_name}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return asset_row(a, s.name)


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------
class DependencyIn(BaseModel):
    source_entity_id: int
    target_entity_id: int
    relationship_type: str
    strength: float = Field(default=0.7, gt=0, le=1)
    redundant: bool = False

    @field_validator("relationship_type")
    @classmethod
    def _rel(cls, v):
        if v not in RELATIONSHIPS:
            raise ValueError(f"relationship_type must be one of {RELATIONSHIPS}")
        return v


@router.post("/dependencies", status_code=201)
def create_dependency(body: DependencyIn, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    src, tgt = db.get(Entity, body.source_entity_id), db.get(Entity, body.target_entity_id)
    if not src or not tgt or src.organisation_id != principal.organisation_id or tgt.organisation_id != principal.organisation_id or src.id == tgt.id:
        raise HTTPException(422, "Invalid source/target entity")
    if db.scalar(select(Dependency).where(Dependency.source_entity_id == src.id, Dependency.target_entity_id == tgt.id, Dependency.relationship_type == body.relationship_type)):
        raise HTTPException(409, "Dependency already exists")
    d = Dependency(organisation_id=principal.organisation_id, source_entity_id=src.id, target_entity_id=tgt.id, relationship_type=body.relationship_type,
                   strength=body.strength, redundant=body.redundant, criticality=tgt.criticality)
    db.add(d)
    db.add(MonitoringEvent(organisation_id=principal.organisation_id, supplier_id=src.supplier_id or tgt.supplier_id, event_type="new_dependency", severity="low",
                           title=f"New dependency: {src.name} → {tgt.name}", description=f"Relationship '{body.relationship_type.replace('_', ' ')}' recorded.", trigger="event"))
    audit(db, principal, "dependency.create", "dependency", "", body.model_dump(), request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"id": d.id}


@router.delete("/dependencies/{dep_id}")
def delete_dependency(dep_id: int, request: Request, principal: Principal = Depends(require("supplier.write")), db: Session = Depends(get_db)):
    d = db.get(Dependency, dep_id)
    if not d or d.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Dependency not found")
    db.delete(d)
    audit(db, principal, "dependency.delete", "dependency", dep_id, {}, request)
    db.commit()
    changed(db, principal.organisation_id)
    return {"ok": True}


@router.get("/entities")
def list_entities(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    return [
        {"id": e.id, "name": e.name, "entity_type": e.entity_type, "supplier_id": e.supplier_id, "criticality": e.criticality}
        for e in db.scalars(select(Entity).where(Entity.organisation_id == principal.organisation_id).order_by(Entity.entity_type, Entity.name))
    ]
