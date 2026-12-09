# Fictional sample source file for the heuristic code scanner
from cryptography.hazmat.primitives.asymmetric import rsa, ec
signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
session_key = ec.generate_private_key(ec.SECP256R1())  # ECDSA P-256
TLS_GROUPS = "X25519MLKEM768:X25519"  # hybrid ML-KEM preferred
