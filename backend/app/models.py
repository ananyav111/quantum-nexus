"""SQLAlchemy ORM models for Quantum Nexus.

Every tenant-owned table carries ``organisation_id`` so that all queries can be
scoped to the caller's workspace (organisation-level isolation). ``is_demo``
marks synthetic demonstration records so the UI and reports can label them.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Tenancy & identity
# ---------------------------------------------------------------------------
class Organisation(TimestampMixin, Base):
    __tablename__ = "organisations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    industry: Mapped[str] = mapped_column(String(100), default="Financial Services")
    industry_key: Mapped[str] = mapped_column(String(60), default="banking_finance", server_default="banking_finance", nullable=False)
    industry_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    region: Mapped[str] = mapped_column(String(100), default="Global")
    size_band: Mapped[str] = mapped_column(String(40), default="", server_default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    criticality: Mapped[str] = mapped_column(String(30), default="critical_infrastructure")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    organisation_id: Mapped[int | None] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preferred_ai_mode: Mapped[str] = mapped_column(String(20), default="beginner", server_default="beginner", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en", server_default="en", nullable=False)
    preferred_voice_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class UserOrgAccess(Base):
    """Additional workspaces a user (e.g. a consultant) may access."""

    __tablename__ = "user_org_access"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True)


class OrgSettings(Base):
    __tablename__ = "org_settings"
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True)
    risk_weights: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    confidence_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    lifetime_scenario: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    monitoring_schedule: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    financial_defaults: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    blast_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    last_drift_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------------------
# Supplier ecosystem
# ---------------------------------------------------------------------------
class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("organisation_id", "name", name="uq_supplier_org_name"),
        Index("ix_supplier_org_risk", "organisation_id", "risk_score"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str] = mapped_column(String(100), default="Technology")
    category: Mapped[str] = mapped_column(String(50), default="software_vendor")
    tier: Mapped[int] = mapped_column(Integer, default=1)
    criticality: Mapped[int] = mapped_column(Integer, default=3)  # 1 (low) .. 5 (critical)
    description: Mapped[str] = mapped_column(Text, default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    contact_email: Mapped[str] = mapped_column(String(255), default="")
    internet_exposed: Mapped[bool] = mapped_column(Boolean, default=False)
    data_sensitivity: Mapped[str] = mapped_column(String(30), default="internal")
    data_lifetime_years: Mapped[float] = mapped_column(Float, default=5)
    migration_years_estimate: Mapped[float] = mapped_column(Float, default=2)
    migration_target_date: Mapped[date | None] = mapped_column(Date)
    assessed: Mapped[bool] = mapped_column(Boolean, default=False)
    last_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_assessment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authorised_scan_targets: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Derived values written by the scoring pipeline (services.pipeline.recompute_org)
    status: Mapped[str] = mapped_column(String(40), default="not_yet_assessed", index=True)
    readiness_score: Mapped[float] = mapped_column(Float, default=0)
    risk_score: Mapped[float] = mapped_column(Float, default=0)
    risk_category: Mapped[str] = mapped_column(String(20), default="unknown")
    confidence_score: Mapped[float] = mapped_column(Float, default=0)
    confidence_level: Mapped[str] = mapped_column(String(20), default="unknown")
    blast_radius: Mapped[float] = mapped_column(Float, default=0)
    migration_progress: Mapped[float] = mapped_column(Float, default=0)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    assets: Mapped[list[CryptographicAsset]] = relationship(back_populates="supplier", cascade="all, delete-orphan")
    evidence: Mapped[list[Evidence]] = relationship(back_populates="supplier", cascade="all, delete-orphan")


class Entity(Base):
    """Node in the ecosystem graph. Suppliers are mirrored as entities (supplier_id set)."""

    __tablename__ = "entities"
    __table_args__ = (UniqueConstraint("organisation_id", "name", "entity_type", name="uq_entity_org_name_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), unique=True)
    criticality: Mapped[int] = mapped_column(Integer, default=3)
    description: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Dependency(TimestampMixin, Base):
    """Directed edge: source provides something to target (upstream -> downstream)."""

    __tablename__ = "dependencies"
    __table_args__ = (
        UniqueConstraint("source_entity_id", "target_entity_id", "relationship_type", name="uq_dependency_edge"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    source_entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True)
    target_entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(40), nullable=False)
    criticality: Mapped[int] = mapped_column(Integer, default=3)
    strength: Mapped[float] = mapped_column(Float, default=0.7)
    redundant: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence_reference: Mapped[str] = mapped_column(String(255), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class CryptographicAsset(Base):
    __tablename__ = "crypto_assets"
    __table_args__ = (Index("ix_asset_org_supplier", "organisation_id", "supplier_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(60), nullable=False)
    key_size: Mapped[int | None] = mapped_column(Integer)
    usage: Mapped[str] = mapped_column(String(30), default="key_exchange")
    location: Mapped[str] = mapped_column(String(255), default="")
    exposure: Mapped[str] = mapped_column(String(20), default="internal")
    data_lifetime_years: Mapped[float] = mapped_column(Float, default=5)
    quantum_vulnerable: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    discovery_source: Mapped[str] = mapped_column(String(40), default="manual")
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")
    cert_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    migration_status: Mapped[str] = mapped_column(String(20), default="not_started", index=True)
    target_algorithm: Mapped[str] = mapped_column(String(160), default="")
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    supplier: Mapped[Supplier] = relationship(back_populates="assets")


class Evidence(TimestampMixin, Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[str] = mapped_column(String(30), default="supplier")  # supplier | independent | platform
    file_reference: Mapped[str | None] = mapped_column(String(500))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scope: Mapped[list[str]] = mapped_column(JSON, default=list)
    claims_pqc_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    contradiction: Mapped[bool] = mapped_column(Boolean, default=False)
    contradiction_note: Mapped[str] = mapped_column(Text, default="")
    signature_reference: Mapped[int | None] = mapped_column(ForeignKey("attestations.id", ondelete="SET NULL"))
    confidence_contribution: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    supplier: Mapped[Supplier] = relationship(back_populates="evidence")


class Assessment(TimestampMixin, Base):
    """Supplier questionnaire (self-declaration)."""

    __tablename__ = "assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    completeness: Mapped[float] = mapped_column(Float, default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    risk_score: Mapped[float] = mapped_column(Float)
    risk_category: Mapped[str] = mapped_column(String(20))
    confidence_score: Mapped[float] = mapped_column(Float)
    contributing_factors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    recommended_actions: Mapped[list[str]] = mapped_column(JSON, default=list)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RiskSnapshot(Base):
    __tablename__ = "risk_snapshots"
    __table_args__ = (UniqueConstraint("organisation_id", "captured_on", name="uq_snapshot_org_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    captured_on: Mapped[date] = mapped_column(Date, nullable=False)
    avg_risk: Mapped[float] = mapped_column(Float)
    critical: Mapped[int] = mapped_column(Integer)
    high: Mapped[int] = mapped_column(Integer)
    medium: Mapped[int] = mapped_column(Integer)
    low: Mapped[int] = mapped_column(Integer)
    avg_confidence: Mapped[float] = mapped_column(Float)
    readiness_pct: Mapped[float] = mapped_column(Float)
    vulnerable_assets: Mapped[int] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------------------
# Migration planning
# ---------------------------------------------------------------------------
class MigrationPlan(TimestampMixin, Base):
    __tablename__ = "migration_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    scenario: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    solver: Mapped[str] = mapped_column(String(60))
    solver_status: Mapped[str] = mapped_column(String(120), default="")
    objective_value: Mapped[float | None] = mapped_column(Float)
    total_estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    total_effort: Mapped[float] = mapped_column(Float, default=0)
    residual_risk: Mapped[float] = mapped_column(Float, default=0)
    baseline_comparison: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    timeline: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    waves: Mapped[list[MigrationWave]] = relationship(cascade="all, delete-orphan", order_by="MigrationWave.wave_number")
    tasks: Mapped[list[MigrationTask]] = relationship(cascade="all, delete-orphan", order_by="MigrationTask.period")


class MigrationWave(Base):
    __tablename__ = "migration_waves"
    id: Mapped[int] = mapped_column(primary_key=True)
    migration_plan_id: Mapped[int] = mapped_column(ForeignKey("migration_plans.id", ondelete="CASCADE"), index=True)
    wave_number: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    capacity: Mapped[float] = mapped_column(Float)
    used_effort: Mapped[float] = mapped_column(Float, default=0)
    assets: Mapped[list[int]] = mapped_column(JSON, default=list)
    dependencies: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    risk_reduction: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(20), default="planned")


class MigrationTask(Base):
    __tablename__ = "migration_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    migration_plan_id: Mapped[int] = mapped_column(ForeignKey("migration_plans.id", ondelete="CASCADE"), index=True)
    wave_number: Mapped[int | None] = mapped_column(Integer)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"))
    package_key: Mapped[str] = mapped_column(String(120))
    package_name: Mapped[str] = mapped_column(String(255))
    asset_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    period: Mapped[int | None] = mapped_column(Integer)  # 1-based month; None = not scheduled within horizon
    effort_hours: Mapped[float] = mapped_column(Float)
    cost: Mapped[float] = mapped_column(Float)
    risk_reduction: Mapped[float] = mapped_column(Float)
    depends_on: Mapped[list[str]] = mapped_column(JSON, default=list)
    deadline_period: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="planned")


# ---------------------------------------------------------------------------
# Monitoring, finance, attestations, compatibility
# ---------------------------------------------------------------------------
class MonitoringEvent(Base):
    __tablename__ = "monitoring_events"
    __table_args__ = (Index("ix_event_org_status", "organisation_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str] = mapped_column(Text, default="")
    dedupe_key: Mapped[str | None] = mapped_column(String(200), index=True)
    trigger: Mapped[str] = mapped_column(String(30), default="scheduled")  # scheduled | milestone | event | demo_seed
    reassessment_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class FinancialScenario(TimestampMixin, Base):
    __tablename__ = "financial_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    scenario_name: Mapped[str] = mapped_column(String(200))
    assumptions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cost_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    total_estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SigningKey(TimestampMixin, Base):
    __tablename__ = "signing_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(20))  # platform | supplier
    owner_id: Mapped[int | None] = mapped_column(Integer)
    algorithm: Mapped[str] = mapped_column(String(30), default="ML-DSA-65")
    public_key_b64: Mapped[str] = mapped_column(Text)
    private_key_encrypted: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)


class Attestation(TimestampMixin, Base):
    __tablename__ = "attestations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    scope: Mapped[str] = mapped_column(String(255))
    algorithm: Mapped[str] = mapped_column(String(30), default="ML-DSA-65")
    signing_key_id: Mapped[int] = mapped_column(ForeignKey("signing_keys.id"))
    payload: Mapped[str] = mapped_column(Text)  # canonical JSON that was signed (commitments only)
    signature_b64: Mapped[str] = mapped_column(Text)
    # Salted claims are visible only to the supplier and platform; organisations see disclosed claims only.
    salted_claims: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    disclosed_claim_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trust_level: Mapped[str] = mapped_column(String(30), default="self_declared")  # self_declared | evidence_supported | independently_verified
    claim_category: Mapped[str] = mapped_column(String(60), default="pqc_readiness")
    verification_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class CompatibilityTest(Base):
    __tablename__ = "compatibility_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    test_type: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(255), default="")
    algorithm: Mapped[str] = mapped_column(String(60), default="")
    result: Mapped[str] = mapped_column(String(20))  # pass | fail | partial | not_run
    details: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(30), default="manual_record")  # simulated_demo | manual_record | automated_probe
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Invitation(TimestampMixin, Base):
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int | None] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_email: Mapped[str] = mapped_column(String(255), default="")
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(50), default="")
    entity_id: Mapped[str] = mapped_column(String(50), default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip: Mapped[str] = mapped_column(String(64), default="")
    result: Mapped[str] = mapped_column(String(20), default="success")
    correlation_id: Mapped[str] = mapped_column(String(64), default="")
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    entry_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class MarketEntry(Base):
    """Configurable, source-backed market/coverage comparison (global, platform-admin editable)."""

    __tablename__ = "market_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    solution_category: Mapped[str] = mapped_column(String(120))
    examples: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    capabilities: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    sources: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------------------
# Phase 3: RAG knowledge base, AI conversations, document intelligence, AI reports
# ---------------------------------------------------------------------------
class RagDocument(TimestampMixin, Base):
    __tablename__ = "rag_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int | None] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    doc_key: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    publisher: Mapped[str] = mapped_column(String(160), default="")
    publication_date: Mapped[str] = mapped_column(String(40), default="")
    version: Mapped[str] = mapped_column(String(60), default="1.0")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    domain: Mapped[str] = mapped_column(String(80), default="pqc_standards")
    last_verified_at: Mapped[str] = mapped_column(String(40), default="")
    ingestion_status: Mapped[str] = mapped_column(String(30), default="indexed")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)


class RagChunk(TimestampMixin, Base):
    __tablename__ = "rag_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("rag_documents.id", ondelete="CASCADE"), index=True)
    organisation_id: Mapped[int | None] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(200), default="")
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    vector: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class AiConversation(TimestampMixin, Base):
    __tablename__ = "ai_conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="New conversation")
    mode: Mapped[str] = mapped_column(String(20), default="beginner")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiMessage(TimestampMixin, Base):
    __tablename__ = "ai_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(15), default="text", server_default="text", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", server_default="en", nullable=False)
    mode: Mapped[str] = mapped_column(String(20), default="beginner")
    provider: Mapped[str] = mapped_column(String(40), default="deterministic")
    model: Mapped[str] = mapped_column(String(80), default="rag-grounded-v1")
    grounded_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    feedback: Mapped[str] = mapped_column(String(10), default="")  # up | down | ""


class AiUsageLog(TimestampMixin, Base):
    __tablename__ = "ai_usage_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int | None] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80), default="")
    feature: Mapped[str] = mapped_column(String(40), default="assistant")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ok")
    error: Mapped[str] = mapped_column(String(300), default="")


class DocumentAnalysis(TimestampMixin, Base):
    __tablename__ = "document_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_ext: Mapped[str] = mapped_column(String(20), default="")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    file_sha256: Mapped[str] = mapped_column(String(64), default="")
    storage_ref: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="completed")  # completed | failed | imported
    error_message: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    missing_info: Mapped[list[str]] = mapped_column(JSON, default=list)
    recommendations: Mapped[list[str]] = mapped_column(JSON, default=list)
    confidence_level: Mapped[str] = mapped_column(String(20), default="medium")
    imported_count: Mapped[int] = mapped_column(Integer, default=0)


class GeneratedReport(TimestampMixin, Base):
    __tablename__ = "generated_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    report_type: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), default="executive")
    provider: Mapped[str] = mapped_column(String(40), default="deterministic")
    data_source: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


# ---------------------------------------------------------------------------
# Phase 5: Smart Automation (7-step onboarding, discovery pipelines, evidence tasks)
# ---------------------------------------------------------------------------
class OnboardingState(TimestampMixin, Base):
    __tablename__ = "onboarding_states"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), unique=True, index=True)
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    completed_steps: Mapped[list[int]] = mapped_column(JSON, default=list)
    skipped_steps: Mapped[list[int]] = mapped_column(JSON, default=list)
    step_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class DiscoveredSupplier(TimestampMixin, Base):
    __tablename__ = "discovered_suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str] = mapped_column(String(100), default="Technology")
    category: Mapped[str] = mapped_column(String(50), default="software_vendor")
    country: Mapped[str] = mapped_column(String(80), default="")
    criticality: Mapped[int] = mapped_column(Integer, default=3)
    services_provided: Mapped[list[str]] = mapped_column(JSON, default=list)
    applications_supported: Mapped[list[str]] = mapped_column(JSON, default=list)
    crypto_dependencies: Mapped[list[str]] = mapped_column(JSON, default=list)
    data_source: Mapped[str] = mapped_column(String(120), default="manual")
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("document_analyses.id", ondelete="SET NULL"))
    confidence_score: Mapped[float] = mapped_column(Float, default=55.0)
    confidence_level: Mapped[str] = mapped_column(String(20), default="medium")
    status: Mapped[str] = mapped_column(String(20), default="discovered", index=True)  # discovered | pending_review | verified | rejected
    duplicate_of_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"))
    linked_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")


class CryptoDiscovery(TimestampMixin, Base):
    __tablename__ = "crypto_discoveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    application_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"), index=True)
    service_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(40), default="document")
    source_name: Mapped[str] = mapped_column(String(255), default="")
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("document_analyses.id", ondelete="SET NULL"))
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), default="algorithm")
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    key_size: Mapped[int | None] = mapped_column(Integer)
    usage: Mapped[str] = mapped_column(String(30), default="key_exchange")
    location: Mapped[str] = mapped_column(String(255), default="")
    cert_subject: Mapped[str] = mapped_column(String(300), default="")
    cert_issuer: Mapped[str] = mapped_column(String(300), default="")
    cert_not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cert_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    signature_algorithm: Mapped[str] = mapped_column(String(120), default="")
    public_key_algorithm: Mapped[str] = mapped_column(String(80), default="")
    tls_reference: Mapped[str] = mapped_column(String(120), default="")
    classification: Mapped[str] = mapped_column(String(30), default="unknown")
    quantum_vulnerable: Mapped[bool] = mapped_column(Boolean, default=True)
    explanation: Mapped[str] = mapped_column(Text, default="")
    confidence_level: Mapped[str] = mapped_column(String(20), default="medium")
    evidence_snippet: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending_review", index=True)  # pending_review | approved | rejected
    imported_asset_id: Mapped[int | None] = mapped_column(ForeignKey("crypto_assets.id", ondelete="SET NULL"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")


class EvidenceTask(TimestampMixin, Base):
    __tablename__ = "evidence_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(50), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    application_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"))
    related_risk: Mapped[str] = mapped_column(String(200), default="")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    assigned_owner: Mapped[str] = mapped_column(String(160), default="")
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="not_requested", index=True)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id", ondelete="SET NULL"))
    document_analysis_id: Mapped[int | None] = mapped_column(ForeignKey("document_analyses.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


# ---------------------------------------------------------------------------
# Phase 6: Early Warnings, Predictive Analytics, Saved What-If Scenarios
# ---------------------------------------------------------------------------
class EarlyWarningAlert(TimestampMixin, Base):
    __tablename__ = "early_warning_alerts"
    __table_args__ = (UniqueConstraint("organisation_id", "alert_key", name="uq_early_warning_org_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    alert_key: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(20), default="medium", index=True)  # informational | low | medium | high | critical
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # new | acknowledged | investigating | resolved | dismissed
    confidence_level: Mapped[str] = mapped_column(String(20), default="medium")
    affected_asset_name: Mapped[str] = mapped_column(String(255), default="")
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    application_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"))
    service_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"))
    supporting_evidence: Mapped[str] = mapped_column(Text, default="")
    missing_info: Mapped[str] = mapped_column(Text, default="")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")


class PredictionSnapshot(TimestampMixin, Base):
    __tablename__ = "prediction_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    horizon_months: Mapped[int] = mapped_column(Integer, default=6)
    sufficient_data: Mapped[bool] = mapped_column(Boolean, default=False)
    methodology: Mapped[str] = mapped_column(String(120), default="")
    confidence_level: Mapped[str] = mapped_column(String(20), default="low")
    summary: Mapped[str] = mapped_column(Text, default="")
    forecasts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SimulationScenario(TimestampMixin, Base):
    __tablename__ = "simulation_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    baseline_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    simulated_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    delta_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------------------
# Phase 7: AI Migration Copilot, HiGHS Optimisation Runs, Budget Scenarios
# ---------------------------------------------------------------------------
class MigrationRecommendation(TimestampMixin, Base):
    __tablename__ = "migration_recommendations"
    __table_args__ = (UniqueConstraint("organisation_id", "rec_key", name="uq_mig_rec_org_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    rec_key: Mapped[str] = mapped_column(String(160), nullable=False)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("crypto_assets.id", ondelete="SET NULL"), index=True)
    discovery_id: Mapped[int | None] = mapped_column(ForeignKey("crypto_discoveries.id", ondelete="SET NULL"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    application_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"))
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    current_algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    key_size: Mapped[int | None] = mapped_column(Integer)
    usage: Mapped[str] = mapped_column(String(40), default="key_exchange")
    purpose_class: Mapped[str] = mapped_column(String(40), default="key_establishment")
    recommended_target: Mapped[str] = mapped_column(String(160), nullable=False)
    target_standard: Mapped[str] = mapped_column(String(80), default="")
    approved_production_config: Mapped[str] = mapped_column(String(160), default="")
    priority_tier: Mapped[str] = mapped_column(String(20), default="medium", index=True)  # critical | high | medium | low
    priority_score: Mapped[float] = mapped_column(Float, default=50.0)
    priority_override: Mapped[str | None] = mapped_column(String(20))
    override_justification: Mapped[str] = mapped_column(Text, default="")
    workflow_status: Mapped[str] = mapped_column(String(30), default="not_started", index=True)  # not_started|assessment|planned|in_progress|testing|completed|blocked
    owner: Mapped[str] = mapped_column(String(160), default="")
    deadline_date: Mapped[date | None] = mapped_column(Date)
    estimated_effort_hours: Mapped[float] = mapped_column(Float, default=14.0)
    estimated_cost: Mapped[float] = mapped_column(Float, default=2000.0)
    required_resources: Mapped[list[str]] = mapped_column(JSON, default=list)
    dependencies: Mapped[list[str]] = mapped_column(JSON, default=list)
    compatibility_notes: Mapped[str] = mapped_column(Text, default="")
    validation_requirements: Mapped[str] = mapped_column(Text, default="")
    rollback_considerations: Mapped[str] = mapped_column(Text, default="")
    completion_criteria: Mapped[str] = mapped_column(Text, default="")
    implementation_notes: Mapped[str] = mapped_column(Text, default="")
    priority_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MigrationOptimisationRun(TimestampMixin, Base):
    __tablename__ = "migration_optimisation_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective_mode: Mapped[str] = mapped_column(String(40), default="balanced")
    constraints_input: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    solver_name: Mapped[str] = mapped_column(String(80), default="HiGHS highspy")
    solver_status: Mapped[str] = mapped_column(String(30), default="optimal")  # optimal | feasible | infeasible | unbounded | time_limit | unavailable
    solver_message: Mapped[str] = mapped_column(Text, default="")
    solve_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    objective_value: Mapped[float | None] = mapped_column(Float)
    selected_rec_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    schedule: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MigrationBudgetScenario(TimestampMixin, Base):
    __tablename__ = "migration_budget_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(30), default="custom")  # conservative | standard | accelerated | custom
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    assumptions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    budget_utilisation_pct: Mapped[float] = mapped_column(Float, default=0.0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------------------
# Phase 8: Enterprise Governance, Compliance, Collaboration, SLAs & Webhooks
# ---------------------------------------------------------------------------
class SupplierCollabRequest(TimestampMixin, Base):
    __tablename__ = "supplier_collab_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    request_type: Mapped[str] = mapped_column(String(50), default="pqc_readiness")
    status: Mapped[str] = mapped_column(String(30), default="requested", index=True)  # requested|submitted|under_review|approved|rejected|changes_requested
    due_date: Mapped[date | None] = mapped_column(Date)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    supplier_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id", ondelete="SET NULL"))
    attestation_id: Mapped[int | None] = mapped_column(ForeignKey("attestations.id", ondelete="SET NULL"))
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ExecutiveDecision(TimestampMixin, Base):
    __tablename__ = "executive_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, default="")
    business_justification: Mapped[str] = mapped_column(Text, default="")
    supporting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    proposed_actions: Mapped[list[str]] = mapped_column(JSON, default=list)
    owner: Mapped[str] = mapped_column(String(160), default="")
    deadline_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="pending_approval", index=True)  # draft|pending_approval|approved|rejected|implemented|closed
    decision_notes: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReadinessScoreSnapshot(TimestampMixin, Base):
    __tablename__ = "readiness_score_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    status_label: Mapped[str] = mapped_column(String(40), default="Insufficient Data")
    data_completeness_pct: Mapped[float] = mapped_column(Float, default=0.0)
    confidence_level: Mapped[str] = mapped_column(String(20), default="low")
    weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    dimensions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    captured_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ComplianceControl(TimestampMixin, Base):
    __tablename__ = "compliance_controls"
    __table_args__ = (UniqueConstraint("organisation_id", "framework", "requirement_id", name="uq_compliance_org_req"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    framework: Mapped[str] = mapped_column(String(80), index=True)
    framework_version: Mapped[str] = mapped_column(String(60), default="Final 2024")
    source_url: Mapped[str] = mapped_column(String(300), default="")
    requirement_id: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    applicability: Mapped[str] = mapped_column(String(40), default="applicable")
    status: Mapped[str] = mapped_column(String(30), default="not_assessed", index=True)  # not_assessed|not_applicable|not_implemented|partially_implemented|implemented|evidence_required
    supporting_evidence_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")  # unverified|evidence_supported|internal_verified
    owner: Mapped[str] = mapped_column(String(160), default="")
    last_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_review_date: Mapped[date | None] = mapped_column(Date)
    gap_summary: Mapped[str] = mapped_column(Text, default="")
    remediation_note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SupplierComparisonEntry(TimestampMixin, Base):
    __tablename__ = "supplier_comparison_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    candidate_name: Mapped[str] = mapped_column(String(200), nullable=False)
    linked_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"))
    source_label: Mapped[str] = mapped_column(String(40), default="manual_entry")  # workspace_verified | self_reported | manual_entry
    weights_used: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    factors: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    missing_info: Mapped[list[str]] = mapped_column(JSON, default=list)
    shortlisted: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WebhookConnector(TimestampMixin, Base):
    __tablename__ = "webhook_connectors"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    event_subscriptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    min_severity: Mapped[str] = mapped_column(String(20), default="medium")
    recipient_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_active: Mapped[bool] = mapped_column(Boolean, default=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=5)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WebhookDeliveryLog(TimestampMixin, Base):
    __tablename__ = "webhook_delivery_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    connector_id: Mapped[int] = mapped_column(ForeignKey("webhook_connectors.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="medium")
    payload_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    signature_header: Mapped[str] = mapped_column(String(140), default="")
    attempt_count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="skipped_inactive")  # delivered|failed|skipped_inactive
    http_status: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str] = mapped_column(Text, default="")


class ProcurementClauseDraft(TimestampMixin, Base):
    __tablename__ = "procurement_clause_drafts"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    industry_key: Mapped[str] = mapped_column(String(60), default="banking")
    supplier_type: Mapped[str] = mapped_column(String(80), default="software_vendor")
    clause_category: Mapped[str] = mapped_column(String(80), nullable=False)
    standards: Mapped[list[str]] = mapped_column(JSON, default=list)
    migration_expectations: Mapped[str] = mapped_column(Text, default="")
    purpose: Mapped[str] = mapped_column(Text, default="")
    draft_text: Mapped[str] = mapped_column(Text, default="")
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    negotiation_notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing_info: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft|reviewed|approved
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RemediationSlaTask(TimestampMixin, Base):
    __tablename__ = "remediation_sla_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), default="risk")
    source_id: Mapped[str] = mapped_column(String(80), default="")
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), index=True)
    priority: Mapped[str] = mapped_column(String(20), default="medium", index=True)  # critical|high|medium|low
    owner: Mapped[str] = mapped_column(String(160), default="")
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)  # open|in_progress|pending_verification|closed|escalated
    remediation_notes: Mapped[str] = mapped_column(Text, default="")
    closure_evidence: Mapped[str] = mapped_column(Text, default="")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audit_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
