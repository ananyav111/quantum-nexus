# QUANTUM NEXUS

**Discover the exposure. Understand the impact. Prioritise the migration. Prove the readiness.**

Quantum Nexus is an ecosystem-wide quantum-readiness and supplier risk intelligence platform (Unisys CODE RED 2026 · Problem Statement 03 prototype). It extends cryptographic discovery beyond one organisation into its supplier ecosystem: it maps multi-tier dependencies, scores supplier post-quantum readiness and the *confidence* of the evidence behind it, evaluates Harvest-Now-Decrypt-Later urgency with Mosca's inequality, quantifies blast radius and financial exposure, and produces a dependency-aware, MILP-optimised migration roadmap.

> **Demonstration data.** The seeded organisation (Apex National Bank), its suppliers, people, assets, scans and tests are fictional. Simulated results are labelled as such everywhere. Quantum Nexus is not endorsed by Unisys.

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, TypeScript), Tailwind CSS v4, shadcn/ui-pattern components on Radix UI primitives, React Flow (`@xyflow/react`), Recharts, Framer Motion, Lucide |
| Backend | Python 3.11+ · FastAPI · SQLAlchemy 2 · Alembic · Pydantic v2 |
| Database | PostgreSQL 16 |
| Optimisation | HiGHS MILP via `scipy.optimize.milp` (+ FCFS greedy baseline) |
| PQC signatures | ML-DSA-65 (FIPS 204) via `dilithium-py` for supplier attestations |
| Reports | ReportLab (PDF) and CSV |
| Tests | pytest (39 tests: engines, API, RBAC, isolation) · Playwright end-to-end journey (21 steps) |

## Quick start (exact commands)

Prerequisites: Python ≥ 3.11 (tested on 3.13), Node.js ≥ 20 (tested on 22), PostgreSQL ≥ 14 (tested on 16).

```bash
# 1. Database (as a PostgreSQL superuser) — or: docker compose up -d db
psql -U postgres -f scripts/create_db.sql

# 2. Configuration
cp .env.example .env            # edit JWT_SECRET / KEY_ENCRYPTION_KEY for anything beyond local use

# 3. Backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
alembic upgrade head            # create schema
python -m app.seed              # load the fictional Apex National Bank ecosystem (resets data)
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev                     # development — http://localhost:3000
# or production:  npm run build && npm start
```

Shortcut scripts: `scripts/setup.sh` (venv, deps, migrations, seed, npm ci) and `scripts/start.sh [--prod]` (API + web).

API docs (Swagger): http://127.0.0.1:8000/docs

## Demo credentials

All demo accounts use the password **`QuantumNexus#2026`**.

| Email | Role | Notes |
|---|---|---|
| `ciso@apexbank.demo` | CISO | Primary persona — start here |
| `cio@apexbank.demo` | CIO | Can approve plans; cannot change model settings |
| `tprm@apexbank.demo` | Third-Party Risk Manager | Supplier inventory, invitations |
| `architect@apexbank.demo` | Security Analyst / Architect | Can run authorised scans, verify evidence |
| `admin@apexbank.demo` | Organisation Administrator | Users & settings |
| `consultant@nexus.demo` | Consultant | Access to two workspaces; can create customer workspaces |
| `platform@nexus.demo` | Platform Administrator | All workspaces; edits market comparison |
| `supplier@secureid.demo` | Supplier user (SecureID Systems) | Supplier portal only |
| `supplier@cryptolib.demo` | Supplier user (CryptoLib Solutions) | Supplier portal only |
| `ciso@meridianhealth.demo` | CISO, second workspace | Demonstrates organisation isolation |

A pending supplier invitation token `demo-invite-healthvault` is seeded: open `http://localhost:3000/portal/accept?token=demo-invite-healthvault`.

## Tests

```bash
# Backend (uses the quantum_nexus_test database; runs Alembic migrations + seed)
cd backend && python -m pytest -q          # 39 passed

# Frontend static checks
cd frontend && npx tsc --noEmit && npx eslint src && npm run build

# End-to-end CISO + supplier journeys (servers running, demo seed loaded, Playwright installed)
node e2e/journey.mjs http://localhost:3000 e2e/screenshots   # 21/21 steps
```

## Repository layout

```
backend/
  app/
    engines/        pure, testable models: confidence, scoring (risk/status), lifetime (Mosca), graph (blast radius),
                    finance, scheduler (MILP + FCFS), drift, whatif, attestation (ML-DSA), discovery (CBOM/cert/code/TLS)
    routers/        REST API (auth, suppliers, evidence, analytics, planning, admin, reports, portal, analyst)
    services/       snapshot loading, scoring pipeline & cache, migration plans, reports, keys, evidence storage
    models.py       SQLAlchemy models   security.py  auth/RBAC/rate limit/audit   seed.py  demo ecosystem
  alembic/          migrations
  tests/            pytest suite
frontend/src/
  app/(app)/        Overview, Partner Readiness (+ Passport), Confidence, Record Lifetime, Network View, Risk Ranking,
                    Upgrade Priorities, Financial Exposure, Drift Monitoring, What-If Simulator, Evidence & Reports,
                    Settings, Product Brief
  app/portal/       supplier portal + invitation acceptance
  components/       app shell, analyst panel, shadcn-pattern UI primitives, shared widgets
e2e/                Playwright journey script
samples/            CSV import file, CycloneDX CBOM, X.509 certificate and source file for live demos
```

## Documentation

* [ARCHITECTURE.md](ARCHITECTURE.md) — system design, data model, scoring models
* [DEMO_GUIDE.md](DEMO_GUIDE.md) — step-by-step CISO journey for judges
* [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — endpoints, permissions, examples
* [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) — completed / partial / external-dependency features, test results
* [ASSUMPTIONS_AND_LIMITATIONS.md](ASSUMPTIONS_AND_LIMITATIONS.md) — modelling assumptions and honest limitations
