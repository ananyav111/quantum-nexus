"""Key management for ML-DSA signing keys (private keys encrypted at rest with Fernet)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..engines import attestation
from ..models import SigningKey


@lru_cache
def get_fernet() -> Fernet:
    s = get_settings()
    if s.key_encryption_key:
        return Fernet(s.key_encryption_key.encode())
    if s.environment == "production":
        raise RuntimeError("KEY_ENCRYPTION_KEY must be set in production")
    path = Path(s.storage_dir) / ".dev_key_encryption_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(Fernet.generate_key())
        os.chmod(path, 0o600)
    return Fernet(path.read_bytes())


def get_or_create_key(db: Session, owner_type: str, owner_id: int | None) -> SigningKey:
    q = select(SigningKey).where(SigningKey.owner_type == owner_type)
    q = q.where(SigningKey.owner_id == owner_id) if owner_id is not None else q.where(SigningKey.owner_id.is_(None))
    key = db.scalar(q)
    if key:
        return key
    pub, enc, fp = attestation.generate_keypair(get_fernet())
    key = SigningKey(owner_type=owner_type, owner_id=owner_id, algorithm=attestation.ALGORITHM, public_key_b64=pub, private_key_encrypted=enc, fingerprint=fp)
    db.add(key)
    db.flush()
    return key
