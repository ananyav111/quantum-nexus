"""Algorithm classification for quantum-vulnerability analysis.

Classification rules (planning heuristics, not a compliance determination):
* Public-key schemes based on integer factorisation or discrete logarithms (RSA, DSA, DH,
  elliptic-curve variants including EdDSA/X25519) are treated as vulnerable to a future
  cryptographically relevant quantum computer (Shor's algorithm).
* NIST-standardised PQC: ML-KEM (FIPS 203, key encapsulation), ML-DSA (FIPS 204, signatures),
  SLH-DSA (FIPS 205, stateless hash-based signatures).
* Hybrid key exchange (e.g. X25519MLKEM768) combines classical and ML-KEM; treated as not
  quantum-vulnerable for confidentiality provided the ML-KEM component is negotiated.
* Symmetric algorithms and hashes are weakened (not broken) by Grover's algorithm; 128-bit
  keys are flagged for review, 256-bit considered adequate.
"""
from __future__ import annotations

import re

PQC_STANDARDS = {
    "ML-KEM": {"fips": "FIPS 203", "purpose": "Key-encapsulation mechanism (KEM)"},
    "ML-DSA": {"fips": "FIPS 204", "purpose": "Digital signature algorithm"},
    "SLH-DSA": {"fips": "FIPS 205", "purpose": "Stateless hash-based digital signature algorithm"},
}

_VULNERABLE = re.compile(
    r"^(RSA|DSA|DH|DHE|FFDH|ECDH|ECDHE|ECDSA|ECC|EC|ED25519|ED448|EDDSA|X25519|X448|ELGAMAL|SECP\d+R1|P-?\d{3})",
    re.I,
)
_HYBRID = re.compile(r"(X25519MLKEM|SECP256R1MLKEM|SECP384R1MLKEM|MLKEM.*X25519|HYBRID)", re.I)
_PQC = re.compile(r"^(ML-?KEM|ML-?DSA|SLH-?DSA|KYBER|DILITHIUM|SPHINCS)", re.I)
_SYMMETRIC = re.compile(r"^(AES|CHACHA20|SHA|SHA3|HMAC|3DES|TDES|CAMELLIA)", re.I)


def classify(algorithm: str, key_size: int | None = None) -> str:
    a = (algorithm or "").strip()
    if not a:
        return "unknown"
    if _HYBRID.search(a):
        return "hybrid"
    if _PQC.search(a):
        return "pqc"
    if _VULNERABLE.search(a):
        return "quantum_vulnerable"
    if _SYMMETRIC.search(a):
        if re.match(r"^(3DES|TDES)", a, re.I):
            return "symmetric_review"
        m = re.search(r"(\d{3})", a)
        bits = int(m.group(1)) if m else (key_size or 0)
        if a.upper().startswith(("SHA", "HMAC")):
            return "symmetric_ok"
        return "symmetric_review" if bits and bits < 256 else "symmetric_ok"
    return "unknown"


def is_quantum_vulnerable(algorithm: str, key_size: int | None = None) -> bool:
    return classify(algorithm, key_size) == "quantum_vulnerable"


def recommended_target(algorithm: str, usage: str) -> str:
    """Suggested PQC target for a vulnerable algorithm based on its usage."""
    if not is_quantum_vulnerable(algorithm):
        return ""
    if usage in {"key_exchange", "encryption"}:
        return "ML-KEM-768 (hybrid X25519MLKEM768 during transition)"
    if usage in {"signature", "authentication"}:
        return "ML-DSA-65 (SLH-DSA where conservative hash-based assurance is required)"
    return "Assess: ML-KEM for key establishment / ML-DSA for signatures"
