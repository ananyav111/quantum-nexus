"""Default, configurable model parameters.

None of these values are official standards (NIST or otherwise). They are documented,
editable demonstration defaults intended to make every score reproducible and explainable.
"""
from __future__ import annotations

import copy

RISK_WEIGHTS = {
    "crypto_exposure": 0.22,
    "business_criticality": 0.16,
    "downstream_impact": 0.16,
    "lifetime_urgency": 0.14,
    "internet_exposure": 0.08,
    "evidence_uncertainty": 0.14,
    "migration_complexity": 0.05,
    "deadline_proximity": 0.05,
}

RISK_THRESHOLDS = {"critical": 75, "high": 65, "medium": 40}

CONFIDENCE_CONFIG = {
    # Base strength of an evidence item by type (0..1)
    "type_weights": {
        "independent_audit": 0.95,
        "technical_scan": 0.85,
        "compatibility_test": 0.8,
        "certificate_inspection": 0.75,
        "cryptographic_inventory": 0.7,
        "signed_migration_report": 0.55,
        "self_declaration": 0.25,
    },
    # Multiplier by verification status
    "verification_multipliers": {"verified": 1.0, "pending": 0.6, "unverified": 0.45, "rejected": 0.0},
    # Evidence younger than fresh_days counts fully; decays linearly to 0 at stale_days.
    "fresh_days": 90,
    "stale_days": 400,
    # Dimensions that complete evidence should cover
    "required_scope": ["inventory", "technical", "migration_plan", "attestation"],
    # Component weights for the final confidence score
    "component_weights": {"strength": 0.45, "freshness": 0.2, "coverage": 0.25, "completeness": 0.1},
    "contradiction_penalty": 15,
    "max_contradiction_penalty": 45,
    "levels": {"high": 80, "medium": 55},
    "coverage_min_strength": 0.2,
}

LIFETIME_SCENARIO = {
    # Z: years until a cryptographically relevant quantum computer (CRQC). A planning scenario,
    # not a prediction. Users can choose or edit scenarios.
    "active": "moderate",
    "scenarios": {
        "conservative": {"label": "Conservative (early CRQC)", "z_years": 7},
        "moderate": {"label": "Moderate", "z_years": 10},
        "optimistic": {"label": "Optimistic (late CRQC)", "z_years": 15},
    },
    "urgency_bands": {"critical": 3, "high": 0, "medium": -3},
}

MONITORING_SCHEDULE = {
    "technical_checks": "daily",
    "evidence_review": "monthly",
    "readiness_reassessment": "quarterly",
    "event_triggered": True,
    "evidence_expiry_warning_days": 30,
    "certificate_expiry_warning_days": 45,
    "note": "Proposed demonstration defaults, not mandatory industry standards.",
}

FINANCIAL_DEFAULTS = {
    "currency": "USD",
    "engineering_hours_per_asset": 14,
    "engineering_hourly_cost": 140,
    "technology_upgrade_cost_per_supplier": 18000,
    "testing_cost_per_asset": 450,
    "deployment_cost_per_asset": 220,
    "assessment_hours_per_supplier": 24,
    "assessment_hourly_cost": 160,
    "supplier_coordination_cost_per_supplier": 6500,
    "downtime_hours_planned": 36,
    "downtime_cost_per_hour": 42000,
    "incident_scenario_cost": 9500000,
    "scenarios": {
        "planned": {
            "label": "Planned, risk-prioritised migration",
            "engineering_multiplier": 1.0,
            "technology_multiplier": 1.0,
            "coordination_multiplier": 1.0,
            "downtime_multiplier": 1.0,
            "incident_probability": 0.02,
            "deadline_penalty": 0,
        },
        "reactive": {
            "label": "Reactive migration (compressed timeline)",
            "engineering_multiplier": 1.6,
            "technology_multiplier": 1.25,
            "coordination_multiplier": 1.5,
            "downtime_multiplier": 3.0,
            "incident_probability": 0.08,
            "deadline_penalty": 0,
        },
        "delayed": {
            "label": "Delayed migration (deferred past deadlines)",
            "engineering_multiplier": 1.9,
            "technology_multiplier": 1.4,
            "coordination_multiplier": 1.8,
            "downtime_multiplier": 4.0,
            "incident_probability": 0.15,
            "deadline_penalty": 2500000,
        },
    },
}

BLAST_CONFIG = {
    "count_entity_types": ["application", "business_service", "infrastructure"],
    "min_path_strength": 0.05,
    "max_depth": 8,
}

SCHEDULER_DEFAULTS = {
    "horizon_months": 18,
    "monthly_capacity_hours": 2400,
    "maintenance_freeze_months": [12],  # e.g. December change freeze (month index in horizon)
    "freeze_capacity_factor": 0.35,
    "alpha_residual_risk": 1.0,
    "beta_cost": 0.00002,
    "gamma_disruption": 0.4,
    "delta_deadline": 6.0,
    "hours_per_asset": 14,
    "hourly_cost": 140,
    "testing_rollback_overhead": 0.25,
    "wave_length_months": 3,
    "time_limit_s": 20,
}


def merged(defaults: dict, override: dict | None) -> dict:
    out = copy.deepcopy(defaults)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merged(out[k], v)
        else:
            out[k] = v
    return out
