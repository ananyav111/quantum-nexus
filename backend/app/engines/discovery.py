"""Cryptographic discovery on artefacts the user is authorised to submit.

Real (non-simulated) discovery paths:
  * CycloneDX CBOM JSON (components with cryptoProperties) -> assets
  * X.509 certificates (PEM/DER) parsed with ``cryptography`` -> algorithm, key size, expiry
  * Source/config text scanned with pattern rules for classical public-key usage
  * TLS endpoint probe (only for hosts listed in the supplier's authorised_scan_targets)

Pattern-based source scanning is heuristic: it finds likely usages and can produce false positives or
miss indirect usage. Results are recorded with discovery_source = 'code_scan' and verification 'unverified'.
"""
from __future__ import annotations

import json
import re
import socket
import ssl
from datetime import timezone

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed448, ed25519, rsa

from .crypto import is_quantum_vulnerable

CODE_RULES = [
    (re.compile(r"RSA[_/-]?(?:PKCS1|OAEP|PSS)?|rsa\.generate_private_key|KeyPairGenerator\.getInstance\(\s*\"RSA\"|RSA_generate_key|-newkey\s+rsa:(\d+)", re.I), "RSA", "signature"),
    (re.compile(r"ECDSA|ec\.generate_private_key|SHA256withECDSA|secp256r1|prime256v1|P-256", re.I), "ECDSA", "signature"),
    (re.compile(r"ECDHE?(?!.*MLKEM)|X25519(?!MLKEM)|KeyAgreement\.getInstance\(\s*\"ECDH\"", re.I), "ECDH", "key_exchange"),
    (re.compile(r"\bDHE?[-_]RSA|DiffieHellman|dh_params|ffdhe\d+", re.I), "DH", "key_exchange"),
    (re.compile(r"\bDSA\b|SHA256withDSA", re.I), "DSA", "signature"),
    (re.compile(r"X25519MLKEM768|ML-?KEM-?(512|768|1024)|Kyber", re.I), "ML-KEM-768", "key_exchange"),
    (re.compile(r"ML-?DSA-?(44|65|87)|Dilithium", re.I), "ML-DSA-65", "signature"),
    (re.compile(r"SLH-?DSA|SPHINCS\+?", re.I), "SLH-DSA", "signature"),
]

ALLOWED_TEXT_EXT = {".py", ".js", ".ts", ".java", ".go", ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".yaml", ".yml", ".json", ".conf", ".cfg", ".ini", ".toml", ".xml", ".txt", ".properties", ".tf", ".env.example"}


def scan_text(filename: str, text: str) -> list[dict]:
    findings: dict[tuple[str, int], dict] = {}
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rx, alg, usage in CODE_RULES:
            m = rx.search(line)
            if not m:
                continue
            key_size = None
            km = re.search(r"(?:rsa:|key_size\s*=\s*|keysize\s*[:=]\s*)(\d{3,4})", line, re.I)
            if km:
                key_size = int(km.group(1))
            k = (alg, lineno)
            findings[k] = {
                "asset_name": f"{filename}:{lineno} ({alg})",
                "asset_type": "source_code",
                "algorithm": alg,
                "key_size": key_size,
                "usage": usage,
                "location": f"{filename}:{lineno}",
                "snippet": line.strip()[:160],
                "quantum_vulnerable": is_quantum_vulnerable(alg),
            }
            break  # one rule per line (rules ordered by specificity)
    return list(findings.values())


def parse_certificate(data: bytes, filename: str) -> list[dict]:
    certs = []
    if b"-----BEGIN CERTIFICATE-----" in data:
        for block in re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", data, re.S):
            certs.append(x509.load_pem_x509_certificate(block))
    else:
        certs.append(x509.load_der_x509_certificate(data))
    out = []
    for c in certs:
        pk = c.public_key()
        if isinstance(pk, rsa.RSAPublicKey):
            alg, size = "RSA", pk.key_size
        elif isinstance(pk, ec.EllipticCurvePublicKey):
            alg, size = "ECDSA", pk.curve.key_size
        elif isinstance(pk, ed25519.Ed25519PublicKey):
            alg, size = "Ed25519", 256
        elif isinstance(pk, ed448.Ed448PublicKey):
            alg, size = "Ed448", 448
        elif isinstance(pk, dsa.DSAPublicKey):
            alg, size = "DSA", pk.key_size
        else:
            alg, size = type(pk).__name__, None
        try:
            cn = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
        except IndexError:
            cn = filename
        out.append(
            {
                "asset_name": f"Certificate {cn}",
                "asset_type": "certificate",
                "algorithm": alg,
                "key_size": size,
                "usage": "authentication",
                "location": filename,
                "cert_expires_at": c.not_valid_after_utc.astimezone(timezone.utc),
                "signature_algorithm": c.signature_algorithm_oid._name,
                "quantum_vulnerable": is_quantum_vulnerable(alg),
            }
        )
    return out


def parse_cbom(data: bytes) -> list[dict]:
    """Parse a CycloneDX 1.6 CBOM (components of type 'cryptographic-asset')."""
    doc = json.loads(data.decode("utf-8"))
    out = []
    for comp in doc.get("components", []):
        cp = comp.get("cryptoProperties") or {}
        if comp.get("type") != "cryptographic-asset" and not cp:
            continue
        ap = cp.get("algorithmProperties") or {}
        alg = comp.get("name") or ap.get("parameterSetIdentifier") or "unknown"
        primitive = (ap.get("primitive") or "").lower()
        usage = "key_exchange" if primitive in ("kem", "key-agree", "keyagree") else "encryption" if primitive in ("pke", "ae", "block-cipher") else "signature" if primitive == "signature" else "authentication"
        size = None
        m = re.search(r"(\d{3,4})", str(ap.get("parameterSetIdentifier") or alg))
        if m:
            size = int(m.group(1))
        out.append(
            {
                "asset_name": comp.get("bom-ref") or alg,
                "asset_type": (cp.get("assetType") or "algorithm").replace("-", "_"),
                "algorithm": alg,
                "key_size": size,
                "usage": usage,
                "location": ", ".join(o.get("location", "") for o in (comp.get("evidence", {}) or {}).get("occurrences", []))[:250],
                "quantum_vulnerable": is_quantum_vulnerable(alg),
            }
        )
    return out


def probe_tls(host: str, port: int = 443, timeout: float = 5.0) -> dict:
    """Connect to an AUTHORISED endpoint and record negotiated protocol, cipher and certificate key type."""
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            der = tls.getpeercert(binary_form=True)
            cipher = tls.cipher()
            version = tls.version()
    certs = parse_certificate(der, f"{host}:{port}")
    return {"host": host, "port": port, "tls_version": version, "cipher": cipher[0] if cipher else None, "certificate": certs[0] if certs else None}
