"""Quantum Financial Exposure Calculator.

All inputs are editable assumptions. Defaults are illustrative demonstration values — not
industry averages, benchmarks or real customer losses.

Per scenario s (planned | reactive | delayed):
  Engineering   = assets x eng_hours_per_asset x eng_hourly_cost x eng_mult_s      (excludes testing)
  Technology    = suppliers_in_scope x tech_cost_per_supplier x tech_mult_s
  Testing       = assets x testing_cost_per_asset x eng_mult_s
  Deployment    = assets x deployment_cost_per_asset
  Migration     = Engineering + Technology + Testing + Deployment
  Assessment    = supplier_count x assessment_hours x assessment_hourly_cost          (one-off, all scenarios)
  Coordination  = suppliers_in_scope x coordination_cost x coord_mult_s               (ongoing supplier management,
                                                                                       distinct from assessment)
  Downtime      = downtime_hours x downtime_mult_s x downtime_cost_per_hour
  Incident      = incident_scenario_cost x incident_probability_s                     (probability-weighted
                                                                                       scenario, not a forecast)
  Deadline      = scenario deadline penalty assumption
  Exposure_s    = Migration + Assessment + Coordination + Downtime + Incident + Deadline
Each line item is counted once; no component is included in another.
"""
from __future__ import annotations

from .defaults import FINANCIAL_DEFAULTS, merged


def calculate(assumptions: dict | None, supplier_count: int, asset_count: int, suppliers_in_scope: int) -> dict:
    a = merged(FINANCIAL_DEFAULTS, assumptions or {})
    sc_count = int(a.get("supplier_count") or supplier_count)
    assets = int(a.get("asset_count") or asset_count)
    in_scope = int(a.get("suppliers_in_scope") or suppliers_in_scope)
    a["supplier_count"], a["asset_count"], a["suppliers_in_scope"] = sc_count, assets, in_scope

    results = {}
    for key, s in a["scenarios"].items():
        eng = assets * a["engineering_hours_per_asset"] * a["engineering_hourly_cost"] * s["engineering_multiplier"]
        tech = in_scope * a["technology_upgrade_cost_per_supplier"] * s["technology_multiplier"]
        testing = assets * a["testing_cost_per_asset"] * s["engineering_multiplier"]
        deployment = assets * a["deployment_cost_per_asset"]
        migration = eng + tech + testing + deployment
        assessment = sc_count * a["assessment_hours_per_supplier"] * a["assessment_hourly_cost"]
        coordination = in_scope * a["supplier_coordination_cost_per_supplier"] * s["coordination_multiplier"]
        downtime = a["downtime_hours_planned"] * s["downtime_multiplier"] * a["downtime_cost_per_hour"]
        incident = a["incident_scenario_cost"] * s["incident_probability"]
        deadline = s.get("deadline_penalty", 0)
        total = migration + assessment + coordination + downtime + incident + deadline
        breakdown = {
            "engineering": round(eng),
            "technology": round(tech),
            "testing": round(testing),
            "deployment": round(deployment),
            "assessment": round(assessment),
            "supplier_coordination": round(coordination),
            "downtime": round(downtime),
            "incident_recovery_expected": round(incident),
            "deadline_related": round(deadline),
        }
        results[key] = {
            "label": s["label"],
            "migration_cost": round(migration),
            "total": round(total),
            "breakdown": breakdown,
            "cost_per_supplier": round(total / sc_count) if sc_count else 0,
            "cost_per_asset": round(total / assets) if assets else 0,
        }

    planned = results.get("planned", {}).get("total", 0)
    comparisons = {}
    for key, r in results.items():
        if key == "planned":
            continue
        comparisons[key] = {
            "difference_vs_planned": r["total"] - planned,
            "statement": (
                f"Under these assumptions, the planned approach is estimated at "
                f"{a['currency']} {abs(r['total'] - planned):,.0f} {'less' if r['total'] >= planned else 'more'} than the {key} scenario."
            ),
        }
    return {
        "assumptions": a,
        "scenarios": results,
        "comparisons": comparisons,
        "notes": [
            "All values are scenario estimates driven by the editable assumptions shown; they are not forecasts or guarantees.",
            "Incident/recovery is a probability-weighted scenario value, not an observed loss.",
            "Assessment (one-off supplier assessment effort) and supplier coordination (ongoing migration management) are separate line items.",
            "Engineering hours exclude testing; testing is costed separately per asset.",
        ],
    }
