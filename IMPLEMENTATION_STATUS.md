# Quantum Nexus — Implementation Status

Built from an empty directory (no prior QuantumLedger/Q-Shield Atlas code was used). Status as of 29 Nov 2026.

## Test results

| Suite | Command | Result |
|---|---|---|
| Backend unit + integration (engines, API workflows, RBAC, organisation & supplier isolation, migrations) | `cd backend && python -m pytest -q` | **39 passed** |
| TypeScript | `cd frontend && npx tsc --noEmit` | no errors |
| ESLint (Next.js + React Compiler rules) | `cd frontend && npx eslint src` | no errors/warnings |
| Production build | `cd frontend && npm run build` | success (18 routes) |
| End-to-end CISO + supplier journey (Playwright, production build) | `node e2e/journey.mjs` | **21/21 steps**, 0 unexpected console errors |
| Clean-venv dependency install | `pip install -r backend/requirements.txt` | success |

## Completed features

**Core journey** — Workspace → Supplier import → Partner Readiness → Quantum Passport → Confidence → Network View → Risk Ranking → Financial Exposure → Upgrade Priorities → Evidence & Report → Monitoring: implemented end to end without dead ends.

| Area | Delivered |
|---|---|
| Overview | 30-second answers, 6 KPIs, readiness/risk/confidence/tier distributions, risk & confidence trend, migration progress & planned risk-reduction curve, top-5, critical alerts, recent drift events, recommended actions, executive PDF |
| Partner Readiness (01) | Search, 7 filters, sorting, add supplier (with dependency mapping), CSV import with immediate coverage/missing info/initial risk/next action, CSV template, 7 readiness statuses derived from evidence |
| Supplier Quantum Passport | Identity, tier, criticality, 6 headline metrics, factor waterfall, recommended actions, Mosca panel, connected services, SPOF, upstream/downstream, crypto inventory with per-asset migration status, evidence with contribution/verify/reject, readiness timeline, score history, events, compatibility tests, attestation verification, invite, edit, delete, passport PDF |
| Confidence (02) | Configurable engine; coverage, distribution, risk-vs-confidence quadrant, source breakdown, missing/expired/contradictory evidence, per-supplier explanation; auto-detected contradictions |
| Record Lifetime (03) | Mosca X+Y>Z per supplier and asset, scenario selector + custom Z slider, urgency bands, HNDL vs signature distinction, chart vs Z line |
| Network View (04) | React Flow digital twin, tier columns, search, tier/risk/readiness filters, key-ecosystem vs all, internal-services toggle, blast-radius highlighting (downstream/upstream), animated critical paths, SPOF and shared badges, legend, zoom, minimap, reset, details drawer, deep links |
| Risk Ranking (05) | 8-factor configurable weighted model, ranked table, filters, histogram, trend, critical dependency list, explanation panel, next actions, CSV/PDF |
| Upgrade Priorities (06) | HiGHS MILP planner with dependencies, capacity, change-freeze windows, deadlines, disruption; FCFS comparison; waves; Gantt timeline; work packages with status workflow; approval; roadmap PDF/CSV |
| Financial Exposure | All inputs editable incl. scenario multipliers, live recalculation, planned/reactive/delayed comparison, breakdown, per-supplier/asset costs, savings statements qualified by assumptions, saved scenarios, PDF/CSV |
| Drift Monitoring | 9 drift detectors + event-triggered records, dedupe, scheduled background scans, manual scan, event-triggered reassessment scheduling, acknowledge/assign/resolve/reopen, frequency chart |
| What-If Simulator | 9 scenario types, presets, combinations, baseline vs simulated risk/blast/services/migration/financial, non-persistent |
| Evidence & Reports | Evidence repository with verification workflow and expiry tracking; uploads with real discovery (CycloneDX CBOM, X.509 PEM/DER, heuristic source scan); CBOM inventory with pagination/filters; 8 report types in PDF and CSV; attestations; compatibility lab; audit timeline |
| Privacy-preserving attestation | ML-DSA-65 signatures (FIPS 204), salted-hash selective disclosure, expiry, revocation, verification with tamper detection |
| AI Quantum Security Analyst | Intent-based retrieval over live records (8 intents), cited references, human-approved proposed actions; optional LLM phrasing restricted to retrieved facts |
| Supplier portal | Invitation acceptance (hashed single-use 14-day tokens), own passport, requested remediation & responses, guided questionnaire (recorded as self-declaration), evidence upload, sign/revoke attestations, own inventory |
| Workspaces & personas | Consultant multi-workspace access, workspace creation & switching, second demo organisation for isolation |
| Security | Auth, RBAC (8 roles), org & supplier isolation, audit log, rate limiting, upload hardening, authorised-scan allow-list, encrypted signing keys, security headers |
| Settings | Risk weights & thresholds, CRQC scenarios, confidence type weights, monitoring schedule — all recalculate the workspace; users; workspaces; market comparison (platform-admin editable); security summary |
| Product Brief | Problem validation (A–E) with live data, before/after, journey, personas, differentiators, Unisys value (no endorsement claimed), technical honesty |

## Partially completed

| Item | Status |
|---|---|
| TLS endpoint discovery | Real probe implemented (`engines/discovery.probe_tls`) and gated by an authorised-target list; not exercised against live hosts in this environment (no authorised targets) |
| Container / infrastructure-as-code discovery | Not implemented; source/config text scanning covers some configuration files heuristically |
| Market comparison | Content written conservatively without live web verification (web search was unavailable in the build environment); capability cells use “not evaluated” rather than asserting absence. **Verify against current vendor documentation before external use.** |
| Responsive design | Layout adapts to tablet/desktop with a mobile drawer; the Network View and wide tables are best on ≥1280-px screens |
| Notifications | In-app events and toasts; email/Slack delivery not implemented (invitation links are displayed for secure sharing) |
| shadcn/ui | Components follow shadcn/ui patterns on Radix primitives but were written locally — the shadcn registry was unreachable from the build environment |

## Integrations requiring credentials or external setup

| Integration | Requirement |
|---|---|
| QpiAI Opt | Not integrated: no verified public interface was available. The planner uses HiGHS; an adapter can be added once the vendor API is verified (`QPIAI_OPT_*` variables reserved). |
| IBM / QAOA | Not used. No quantum optimisation claims are made. |
| LLM phrasing for the AI analyst | Optional `ANTHROPIC_API_KEY`; the analyst is fully functional without it. |
| Email delivery for invitations | SMTP not configured; links are shown to the inviter. |
| Production key management | Provide `KEY_ENCRYPTION_KEY`; ideally move supplier signing keys to supplier-held keys/HSM. |
| Multi-instance deployment | Replace in-process rate limiter/score cache with shared stores (e.g. Redis). |
