"""Record Lifetime & Harvest-Now-Decrypt-Later (HNDL) urgency using Mosca's inequality.

    X + Y > Z  =>  elevated urgency
    X = estimated migration time (years)
    Y = required confidentiality lifetime of the data (years)
    Z = scenario estimate of years until a cryptographically relevant quantum computer

Z is an uncertain planning assumption chosen from configurable scenarios — not a countdown.
HNDL applies to confidentiality (key establishment / encryption). For signatures the concern is
future forgery of long-lived signatures, so Y is interpreted as the validity period that the
signature must remain trustworthy; such assets are flagged separately (hndl_relevant = False).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import AssetSnap, SupplierSnap

HNDL_USAGES = {"key_exchange", "encryption"}


@dataclass
class AssetLifetime:
    asset_id: int
    asset_name: str
    algorithm: str
    usage: str
    x: float
    y: float
    z: float
    margin: float
    urgency: str
    hndl_relevant: bool
    reason: str


@dataclass
class SupplierLifetime:
    supplier_id: int
    x: float
    y: float
    z: float
    margin: float
    urgency: str
    urgency_factor: float  # 0..1 used by the risk model
    hndl_assets: int
    assets: list[AssetLifetime] = field(default_factory=list)
    reason: str = ""


def urgency_band(margin: float, bands: dict) -> str:
    if margin > bands["critical"]:
        return "critical"
    if margin > bands["high"]:
        return "high"
    if margin > bands["medium"]:
        return "medium"
    return "low"


def active_z(scenario_cfg: dict, override_z: float | None = None) -> float:
    if override_z is not None:
        return float(override_z)
    sc = scenario_cfg["scenarios"].get(scenario_cfg.get("active", "moderate"))
    return float(sc["z_years"] if sc else 10)


def _reason(x: float, y: float, z: float, margin: float, hndl: bool) -> str:
    rel = ">" if margin > 0 else "<="
    base = f"X ({x:g}y migration) + Y ({y:g}y {'confidentiality' if hndl else 'validity'}) = {x + y:g}y {rel} Z ({z:g}y scenario)."
    if margin > 0:
        tail = " Data captured today could still need protection after a CRQC may exist" if hndl else " Signatures may need to remain trustworthy after a CRQC may exist"
        return base + tail + " — prioritise migration."
    return base + f" {abs(margin):g}y of headroom under this scenario; keep monitoring."


def assess_asset(a: AssetSnap, x: float, z: float, bands: dict) -> AssetLifetime:
    y = float(a.data_lifetime_years)
    margin = round(x + y - z, 2)
    hndl = a.usage in HNDL_USAGES
    urgency = urgency_band(margin, bands) if a.open_vulnerability else "low"
    reason = _reason(x, y, z, margin, hndl) if a.open_vulnerability else "Asset uses non-vulnerable or migrated cryptography."
    return AssetLifetime(a.id, a.name, a.algorithm, a.usage, x, y, z, margin, urgency, hndl, reason)


def assess_supplier(s: SupplierSnap, z: float, bands: dict) -> SupplierLifetime:
    x = float(s.migration_years_estimate)
    assets = [assess_asset(a, x, z, bands) for a in s.assets]
    open_ids = {a.id for a in s.assets if a.open_vulnerability}
    if not s.assets:
        # Unknown inventory: use supplier-declared data lifetime; never treated as safe.
        y = float(s.data_lifetime_years)
        margin = round(x + y - z, 2)
        urgency = urgency_band(margin, bands)
        reason = "No cryptographic inventory available; urgency estimated from declared data lifetime. " + _reason(x, y, z, margin, True)
    else:
        open_assets = [al for al in assets if al.asset_id in open_ids]
        if open_assets:
            worst = max(open_assets, key=lambda al: al.margin)
            y, margin, urgency, reason = worst.y, worst.margin, worst.urgency, worst.reason
        else:
            y = max((al.y for al in assets), default=float(s.data_lifetime_years))
            margin = round(x + y - z, 2)
            urgency, reason = "low", "No open quantum-vulnerable assets in the known inventory."
    # Smooth 0..1 factor: margin <= -6 -> 0, margin >= +6 -> 1
    factor = 0.0 if s.assets and not open_ids else max(0.0, min(1.0, (margin + 6) / 12))
    return SupplierLifetime(
        supplier_id=s.id,
        x=x,
        y=y,
        z=z,
        margin=margin,
        urgency=urgency,
        urgency_factor=round(factor, 3),
        hndl_assets=sum(1 for al in assets if al.hndl_relevant and al.urgency in ("critical", "high")),
        assets=assets,
        reason=reason,
    )
