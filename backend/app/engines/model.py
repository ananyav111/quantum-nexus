"""In-memory snapshot of an organisation's ecosystem.

Engines are pure functions over this snapshot so the same code powers persisted scoring,
the What-If simulator (which mutates a copy) and the unit tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class AssetSnap:
    id: int
    supplier_id: int
    name: str
    asset_type: str
    algorithm: str
    key_size: int | None
    usage: str
    exposure: str
    data_lifetime_years: float
    quantum_vulnerable: bool
    migration_status: str
    cert_expires_at: datetime | None = None
    discovery_source: str = "manual"
    verification_status: str = "unverified"
    location: str = ""
    discovered_at: datetime | None = None

    @property
    def open_vulnerability(self) -> bool:
        return self.quantum_vulnerable and self.migration_status not in ("migrated", "verified")


@dataclass
class EvidenceSnap:
    id: int
    supplier_id: int
    evidence_type: str
    title: str
    source: str
    verification_status: str
    issued_at: datetime
    expires_at: datetime | None
    scope: list[str]
    claims_pqc_ready: bool = False
    contradiction: bool = False
    contradiction_note: str = ""
    signed: bool = False


@dataclass
class CompatSnap:
    id: int
    supplier_id: int
    test_type: str
    result: str
    executed_at: datetime
    source: str


@dataclass
class SupplierSnap:
    id: int
    name: str
    tier: int
    criticality: int
    category: str
    industry: str
    internet_exposed: bool
    data_sensitivity: str
    data_lifetime_years: float
    migration_years_estimate: float
    migration_target_date: date | None
    assessed: bool
    last_assessed_at: datetime | None
    next_assessment_at: datetime | None
    entity_id: int | None
    questionnaire_completeness: float = 0.0
    assets: list[AssetSnap] = field(default_factory=list)
    evidence: list[EvidenceSnap] = field(default_factory=list)
    compat: list[CompatSnap] = field(default_factory=list)
    available: bool = True  # What-If: supplier unavailable


@dataclass
class NodeSnap:
    id: int
    name: str
    entity_type: str
    criticality: int
    supplier_id: int | None


@dataclass
class EdgeSnap:
    id: int
    source: int
    target: int
    relationship_type: str
    strength: float
    redundant: bool
    criticality: int


@dataclass
class Snapshot:
    organisation_id: int
    organisation_name: str
    now: datetime
    suppliers: dict[int, SupplierSnap]
    nodes: dict[int, NodeSnap]
    edges: list[EdgeSnap]
    risk_weights: dict
    risk_thresholds: dict
    confidence_config: dict
    lifetime_scenario: dict
    blast_config: dict
    financial_defaults: dict
    monitoring_schedule: dict
    is_demo: bool = False
