# Quantum Nexus — Architecture

## 1. System overview

```
 Browser (Next.js 16 client app)                        FastAPI (Python)                      PostgreSQL 16
 ───────────────────────────────                        ────────────────                      ─────────────
 App shell · 12 modules · Passport ──/api/* (same-origin rewrite)──▶ Routers (REST, RBAC, audit)
 Supplier portal · AI analyst panel      httpOnly cookie        │  ├─ services/pipeline  ◀── snapshot loader ◀── tenant tables
 React Flow graph · Recharts                                    │  │    (scores cached per workspace,
                                                                │  │     persisted back to suppliers,
                                                                │  │     risk_assessments, risk_snapshots)
                                                                │  ├─ engines/* (pure functions over a Snapshot)
                                                                │  ├─ services/reports (ReportLab/CSV)
                                                                │  └─ background drift scheduler (asyncio)
                                                                └─ storage/evidence/<org>/<supplier>/<uuid>.<ext>
```

* **One primary backend** (FastAPI). The Next.js app is a client-rendered dashboard; `next.config.ts` rewrites `/api/:path*` to the backend so the session cookie stays same-origin (`SameSite=Strict`, `httpOnly`).
* **Engines are pure.** `engines/*` operate on an in-memory `Snapshot` (suppliers, assets, evidence, compatibility tests, graph nodes/edges, configuration). The same code powers persisted scoring, the What-If simulator (on a deep copy), the AI analyst and the unit tests.
* **Single source of truth for scores.** `services/pipeline.get_state()` computes all engines once per workspace data version, caches the result (invalidated on every mutation, TTL 10 min for time-decay of evidence freshness), and persists derived values. Every page reads the same result, so a supplier's risk is identical on Overview, Partner Readiness, Passport and Risk Ranking (asserted in `tests/test_api.py::test_scores_consistent_across_pages`).

## 2. Data model (PostgreSQL, Alembic migration `0001`)

| Table | Purpose |
|---|---|
| `organisations` | Workspaces (tenants). `is_demo` flags synthetic data |
| `users`, `user_org_access` | Users with roles; consultants may access several workspaces; supplier users carry `supplier_id` |
| `org_settings` | Per-workspace overrides of risk weights/thresholds, confidence model, CRQC scenarios, monitoring schedule, financial defaults |
| `suppliers` | Supplier profile + derived values (status, risk, confidence, readiness, blast radius, migration progress) |
| `entities`, `dependencies` | Ecosystem graph: organisation, business services, applications, infrastructure and supplier nodes; typed, weighted, optionally redundant edges (provider → consumer) |
| `crypto_assets` | CBOM: algorithm, key size, usage, exposure, data lifetime, discovery source, verification, certificate expiry, migration status, PQC target |
| `evidence` | Evidence metadata, file reference + SHA-256, verification status, validity, scope, PQC-ready claim, contradiction flag, confidence contribution |
| `assessments` | Supplier questionnaire answers & completeness (self-declaration) |
| `attestations`, `signing_keys` | ML-DSA-65 signed, selectively disclosable attestations; private keys Fernet-encrypted at rest |
| `compatibility_tests` | Crypto-agility lab results (source: simulated demo / manual record / automated probe) |
| `risk_assessments`, `risk_snapshots` | Score history per supplier; daily organisation snapshots for trends |
| `migration_plans`, `migration_waves`, `migration_tasks` | Optimised plans with FCFS comparison, waves and work packages |
| `monitoring_events` | Drift events with trigger type, dedupe key, assignment and resolution |
| `financial_scenarios` | Saved financial assumption sets and results |
| `invitations` | Hashed, expiring, single-use supplier invitation tokens |
| `audit_logs` | Security-relevant actions |
| `market_entries` | Configurable, source-backed market comparison |

All tenant tables carry `organisation_id` with indexes; uniqueness constraints prevent duplicate suppliers/edges.

## 3. Analytical models (all configurable, none presented as official standards)

### Evidence Confidence (engines/confidence.py)
`score = 100·(0.45·strength + 0.20·freshness + 0.25·coverage + 0.10·completeness) − contradiction penalty`
* strength = noisy-OR of `type_weight × verification_multiplier × freshness` over valid items
* freshness: 1.0 up to 90 days, linear to 0 at 400 days; expired/rejected items contribute 0
* coverage: share of {inventory, technical, migration_plan, attestation} covered by items with strength ≥ 0.2 (a weak self-declaration alone is not coverage)
* contradictions: explicit flags + auto-detected (supplier claims PQC-ready while open vulnerable assets exist or compatibility tests failed); −15 each (max −45)
* no valid evidence ⇒ level **Unknown** (score capped at 10). Missing evidence is never treated as safe.

### Record lifetime (engines/lifetime.py)
Mosca: `X + Y > Z` ⇒ elevated urgency. X = supplier migration estimate, Y = asset confidentiality/validity lifetime, Z = selected CRQC scenario (7/10/15 years by default, editable). Margin bands: critical > 3y, high > 0, medium > −3. HNDL applies to key establishment/encryption; signatures are flagged separately (long-lived validity).

### Blast radius (engines/graph.py)
Max-product path strength via Dijkstra on −log(strength). `raw = Σ (criticality/5 × path_strength × exposure)` over reachable applications/business services/infrastructure; `score = 100·(1 − e^(−raw/k))`, k = 5. Single points of failure = critical services reachable only through non-redundant edges. Shared dependencies = suppliers feeding ≥2 suppliers or ≥3 consumers.

### Risk (engines/scoring.py)
`Risk = 100 · Σ wᵢ·fᵢ / Σ wᵢ` with factors: cryptographic exposure (unknown inventory = 0.7), business criticality, downstream impact (structural blast factor), lifetime urgency, internet exposure, evidence uncertainty (1 − confidence), migration complexity, deadline proximity. Default weights 0.22/0.16/0.16/0.14/0.08/0.14/0.05/0.05; categories critical ≥ 75, high ≥ 65, medium ≥ 40. Every score ships with its factor contributions, an explanation sentence and recommended actions.

### Readiness status
Ordered rules: Not Yet Assessed → Verified Ready (no open vulnerable assets, high confidence, verified independent/technical evidence, no contradictions) → High-Risk Dependency (critical risk and structural reach ≥ 0.5) → Reassessment Required (overdue or all evidence expired) → Evidence Incomplete (low/unknown confidence) → Migration in Progress → Classical Cryptography Detected.

### Migration planner (engines/scheduler.py)
Work packages = supplier × {key establishment → ML-KEM hybrid, signatures/PKI → ML-DSA}, split to fit capacity. Precedence from the graph (a library supplier, CA or infrastructure provider migrates before its dependants). MILP (HiGHS) minimises accumulated residual risk (α·r·t) + cost (β) + disruption (γ, doubled in change-freeze months) + deadline overrun (δ), with capacity, at-most-once and precedence constraints; unscheduled packages carry a horizon penalty. Compared against an FCFS greedy schedule on risk-exposure, deadline misses, cost, disruption and residual risk. Classical optimisation only — no quantum advantage claimed.

### Financial exposure (engines/finance.py)
Migration (engineering + technology + testing + deployment) + assessment + supplier coordination + downtime + probability-weighted incident scenario + deadline-related cost, for planned / reactive / delayed scenarios with editable multipliers. Each component is counted once.

### Drift detector (engines/drift.py + services/pipeline.run_drift_scan)
Detects expired/expiring evidence, expiring certificates, missed milestones, overdue reassessments, contradictions, failed compatibility tests, new vulnerable assets since last scan; plus readiness changes, new dependencies and evidence submissions as event-triggered records. Deduplicated by key; flagged suppliers get their reassessment brought forward (event-triggered reassessment). A background asyncio task runs scans on `DRIFT_SCAN_INTERVAL_MINUTES`.

## 4. Security design
* bcrypt passwords; HS256 JWT (8 h) in httpOnly SameSite=Strict cookie; Bearer supported.
* RBAC (`security.PERMISSIONS`) enforced by dependencies on every route; workspace scoping on every query; supplier users confined to `/api/portal/*` with their own supplier id.
* Evidence uploads: extension allow-list, size limit, random filenames outside web root, SHA-256, path-traversal guard, permission-checked & audited downloads.
* Real TLS probing only for hosts on a per-supplier authorised list; refusals audited.
* In-process rate limiting (login, invitation acceptance, global API); security headers on API and web responses; generic 500 responses.
* ML-DSA private keys encrypted with Fernet (`KEY_ENCRYPTION_KEY`).

## 5. Frontend design
Dark command-centre theme (palette per brief), collapsible sidebar with the six challenge areas numbered 01–06, workspace switcher, AI analyst drawer. Components follow shadcn/ui patterns built on Radix primitives (the shadcn registry was unreachable from the build environment, so the components were written locally rather than generated by the CLI). Charts use Recharts with a categorical palette validated for colour-vision deficiency on the dark surface; status colours (red/amber/green/blue/grey) are always paired with text labels.
