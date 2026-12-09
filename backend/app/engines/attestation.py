"""Privacy-preserving supplier attestations signed with ML-DSA-65 (FIPS 204).

Signature library: ``dilithium-py`` (pure-Python ML-DSA implementation). It is suitable for this
demonstration but is not constant-time or independently validated; production deployments should use a
validated implementation (e.g. a FIPS 140-3 module / liboqs) and keep supplier private keys in an HSM or
with the supplier.

Selective disclosure: each claim is committed to with a salted SHA-256 digest. Only digests are signed,
so a supplier can disclose a subset of claims (with their salts) to a customer, who can verify that each
disclosed claim was part of the signed attestation without learning undisclosed claims.

IMPORTANT: a valid signature proves the record's origin and integrity. It does not prove that the claims
inside it are factually true.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
from datetime import datetime

from cryptography.fernet import Fernet
from dilithium_py.ml_dsa import ML_DSA_65

ALGORITHM = "ML-DSA-65"


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def claim_digest(key: str, value, salt: str) -> str:
    return hashlib.sha256(f"{salt}|{key}|".encode() + canonical(value)).hexdigest()


def generate_keypair(fernet: Fernet) -> tuple[str, str, str]:
    pk, sk = ML_DSA_65.keygen()
    return (
        base64.b64encode(pk).decode(),
        fernet.encrypt(sk).decode(),
        hashlib.sha256(pk).hexdigest(),
    )


def build_payload(meta: dict, claims: dict) -> tuple[dict, dict]:
    salted = {k: {"value": v, "salt": secrets.token_hex(16)} for k, v in claims.items()}
    payload = dict(meta)
    payload["algorithm"] = ALGORITHM
    payload["claim_digests"] = {k: claim_digest(k, sv["value"], sv["salt"]) for k, sv in salted.items()}
    return payload, salted


def sign(payload: dict, private_key_encrypted: str, fernet: Fernet) -> str:
    sk = fernet.decrypt(private_key_encrypted.encode())
    return base64.b64encode(ML_DSA_65.sign(sk, canonical(payload))).decode()


def verify(payload_json: str, signature_b64: str, public_key_b64: str, disclosed: dict | None = None, now: datetime | None = None, revoked: bool = False) -> dict:
    payload = json.loads(payload_json)
    try:
        sig_ok = ML_DSA_65.verify(base64.b64decode(public_key_b64), canonical(payload), base64.b64decode(signature_b64))
    except Exception:  # noqa: BLE001 - malformed input means verification failure
        sig_ok = False
    claim_results = {}
    for k, sv in (disclosed or {}).items():
        expected = payload.get("claim_digests", {}).get(k)
        claim_results[k] = bool(expected) and claim_digest(k, sv["value"], sv["salt"]) == expected
    expired = False
    if payload.get("expires_at") and now is not None:
        expired = datetime.fromisoformat(payload["expires_at"]) <= now
    return {
        "signature_valid": bool(sig_ok),
        "claims_verified": claim_results,
        "expired": expired,
        "revoked": revoked,
        "valid": bool(sig_ok) and not expired and not revoked and all(claim_results.values()),
        "algorithm": payload.get("algorithm"),
        "note": "Signature verifies origin and integrity of the record, not the truth of its claims.",
    }
