"""Create and verify supplier attestations (persisted)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..engines import attestation as att_engine
from ..models import Attestation, Evidence, SigningKey, Supplier
from .keys import get_fernet, get_or_create_key


def create_attestation(db: Session, supplier: Supplier, scope: str, claims: dict, disclosed: list[str], valid_days: int = 365, is_demo: bool = False, link_evidence: bool = True, issued_at: datetime | None = None) -> Attestation:
    key = get_or_create_key(db, "supplier", supplier.id)
    issued = issued_at or datetime.now(timezone.utc)
    expires = issued + timedelta(days=valid_days)
    meta = {
        "issuer": f"supplier:{supplier.id}",
        "supplier_name": supplier.name,
        "audience_organisation_id": supplier.organisation_id,
        "scope": scope,
        "issued_at": issued.isoformat(),
        "expires_at": expires.isoformat(),
        "key_fingerprint": key.fingerprint,
    }
    payload, salted = att_engine.build_payload(meta, claims)
    sig = att_engine.sign(payload, key.private_key_encrypted, get_fernet())
    att = Attestation(
        organisation_id=supplier.organisation_id,
        supplier_id=supplier.id,
        scope=scope,
        algorithm=att_engine.ALGORITHM,
        signing_key_id=key.id,
        payload=json.dumps(payload, sort_keys=True, separators=(",", ":")),
        signature_b64=sig,
        salted_claims=salted,
        disclosed_claim_keys=[d for d in disclosed if d in claims],
        issued_at=issued,
        expires_at=expires,
        is_demo=is_demo,
    )
    db.add(att)
    db.flush()
    if link_evidence:
        db.add(
            Evidence(
                organisation_id=supplier.organisation_id,
                supplier_id=supplier.id,
                evidence_type="signed_migration_report",
                title=f"ML-DSA signed attestation: {scope}",
                source="supplier",
                verification_status="pending",
                issued_at=issued,
                expires_at=expires,
                scope=["migration_plan", "attestation"],
                claims_pqc_ready=bool(claims.get("pqc_ready")),
                signature_reference=att.id,
                notes="Signature proves origin and integrity of the attestation, not the truth of its claims.",
                is_demo=is_demo,
            )
        )
    return att


def disclosed_view(att: Attestation, include_private: bool) -> dict:
    keys = list(att.salted_claims.keys()) if include_private else att.disclosed_claim_keys
    return {k: att.salted_claims[k] for k in keys if k in att.salted_claims}


def verify_attestation(db: Session, att: Attestation, include_private: bool = False) -> dict:
    key = db.get(SigningKey, att.signing_key_id)
    disclosed = disclosed_view(att, include_private)
    res = att_engine.verify(att.payload, att.signature_b64, key.public_key_b64, disclosed, now=datetime.now(timezone.utc), revoked=att.revoked)
    res["key_fingerprint"] = key.fingerprint
    res["undisclosed_claims"] = 0 if include_private else len(att.salted_claims) - len(att.disclosed_claim_keys)
    return res
