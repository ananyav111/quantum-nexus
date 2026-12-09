# Quantum Nexus — Assumptions & Limitations

## Data
* **All seeded data is synthetic.** Apex National Bank, Meridian Health Trust, all suppliers (including the ten named in the brief and ~110 generated names), people, assets, evidence, scans, compatibility tests and history are fictional. Any resemblance of a generated name to a real company is coincidental. Records carry `is_demo = true` and the UI shows a demonstration banner.
* Discovery sources ending in `_demo` (`cbom_import_demo`, `simulated_scan_demo`, `supplier_declared_demo`) and compatibility tests with source `simulated_demo` are **not real scans or tests**.
* Earlier points of the 12-month trend are synthetic; the latest point is computed live and daily snapshots accrue thereafter.
* Attestations in the demo carry **real ML-DSA-65 signatures over fictional claims**.
* Seed figures (≈120 suppliers, 85 assessed, ≈2,400 assets, ≈20 high-risk dependencies, 28 critical services affected) are illustrative and computed by the engines from the synthetic data.

## Models (Quantum Nexus definitions — not standards)
* **Risk score**: configurable weighted sum of eight factors (see ARCHITECTURE.md). It is *not* a NIST or regulatory formula; default weights and thresholds are demonstration choices.
* **Confidence score**: evidence-quality model (source type, verification, freshness, coverage, completeness, contradictions). High confidence means well-evidenced, not “secure”.
* **Unknown ≠ safe**: suppliers without inventory are assigned an exposure prior of 0.7 and Unknown confidence.
* **Mosca's inequality** is a planning heuristic. Z (years to a cryptographically relevant quantum computer) is a scenario assumption (default scenarios 7/10/15 years), not a prediction. X is the supplier-level migration estimate; Y is the asset/data protection lifetime (supplier-declared or seeded).
* **Blast radius**: proposed model `100·(1 − e^(−Σ criticality/5 × path strength × exposure / k))` with k = 5; dependency strengths and criticalities are inputs that would come from an architecture register in practice.
* **Single point of failure** relies on the `redundant` flag of edges; real redundancy may differ.
* **Readiness statuses** are rule-derived. *Verified Ready* requires independent/technical verified evidence with high confidence and no open vulnerable assets — it does not guarantee a supplier is quantum-safe.
* **Financial model**: all defaults (hours, rates, multipliers, incident probabilities, deadline penalties) are illustrative assumptions — not industry averages, benchmarks or real losses. Savings are stated only as differences under the displayed assumptions.
* **Migration planner**: classical MILP (HiGHS) with a 20-second time limit (8 s inside the simulator); results are optimal within 0.5 % gap or the best feasible solution found. Work-package effort = assets × hours × (1 + testing/rollback overhead) × complexity. No quantum advantage is claimed; QpiAI Opt and QAOA are not used.

## Cryptography
* Algorithm classification follows the standard Shor-vulnerability view (RSA, DH, ECC/EdDSA/X25519 vulnerable; AES-128 flagged for review; AES-256 adequate). Hybrid groups such as X25519MLKEM768 are treated as non-vulnerable for confidentiality.
* ML-KEM (FIPS 203) is recommended for key establishment, ML-DSA (FIPS 204) for signatures, SLH-DSA (FIPS 205) for conservative long-lived signing. Supporting an algorithm does not imply compliance.
* ML-DSA implementation: `dilithium-py` (pure Python). Suitable for the demonstration; it is not constant-time or FIPS 140-3 validated. In production use a validated module (e.g. liboqs/FIPS module) and supplier-held keys (HSM). In the demo, supplier signing keys are generated server-side and stored Fernet-encrypted.
* **A valid signature proves origin and integrity, not that the claims are true.** Selective disclosure hides claim *values* (salted SHA-256 commitments); claim *names* remain visible in the signed payload.

## Discovery
* CBOM ingestion supports CycloneDX 1.6 `cryptographic-asset` components (algorithm-level). Certificate parsing supports PEM/DER X.509.
* Source/config scanning is regex-based and heuristic (false positives/negatives possible); results are recorded as unverified.
* TLS probing is real but restricted to authorised targets and was not run against live hosts while building.
* No container, binary or network-traffic discovery.

## Platform
* Single-process caching and rate limiting (use Redis or similar for multiple instances).
* Background drift scheduler runs in the API process (`DRIFT_SCAN_INTERVAL_MINUTES`); use a dedicated worker in production.
* Email delivery of invitations is not configured.
* Market comparison content was not verified against live vendor sites in this build (web access was unavailable); it is editable and deliberately avoids claiming that competitors lack capabilities.
* Positioning relative to Unisys is a proposal only; Unisys has not endorsed, adopted or integrated this prototype.
