# Quantum Nexus — API Documentation

Base URL: `http://127.0.0.1:8000` (the web app proxies same-origin `/api/*` to it). Interactive OpenAPI docs are served by FastAPI at **`/docs`** (Swagger UI) and **`/openapi.json`**.

## Authentication

* `POST /api/auth/login` with `{"email", "password"}` sets an **httpOnly, SameSite=Strict** session cookie (`qn_session`) and also returns a JWT in the body for API clients.
* API clients may send `Authorization: Bearer <token>` instead of the cookie.
* The token carries the active workspace (`org`). `POST /api/auth/switch-workspace` re-issues it for another workspace the user is granted.
* Supplier users are bound to one supplier record and can only call `/api/portal/*` (plus `/api/auth/*`).

Errors use `{"detail": "..."}`; validation errors return `422` with `{"detail": "Validation failed", "errors": [{"field", "message"}]}`. Rate limits return `429`.

## Roles

| Role key | Label |
|---|---|
| `platform_admin` | Platform Administrator |
| `org_admin` | Organisation Administrator |
| `ciso` | Chief Information Security Officer |
| `cio` | Chief Information Officer |
| `security_analyst` | Security Analyst / Architect |
| `tprm_manager` | Third-Party Risk Manager |
| `consultant` | Consultant |
| `supplier_user` | Supplier User |

## Permission matrix

| Permission | Roles |
|---|---|
| `read` | cio, ciso, consultant, org_admin, platform_admin, security_analyst, tprm_manager |
| `supplier.write` | ciso, consultant, org_admin, platform_admin, security_analyst, tprm_manager |
| `supplier.delete` | org_admin, platform_admin, tprm_manager |
| `supplier.invite` | ciso, consultant, org_admin, platform_admin, tprm_manager |
| `evidence.write` | ciso, consultant, org_admin, platform_admin, security_analyst, tprm_manager |
| `evidence.verify` | ciso, consultant, org_admin, platform_admin, security_analyst |
| `scan.run` | consultant, org_admin, platform_admin, security_analyst |
| `plan.generate` | cio, ciso, consultant, org_admin, platform_admin, security_analyst |
| `plan.approve` | cio, ciso, org_admin, platform_admin |
| `settings.write` | ciso, org_admin, platform_admin |
| `monitoring.manage` | ciso, consultant, org_admin, platform_admin, security_analyst, tprm_manager |
| `finance.write` | cio, ciso, consultant, org_admin, platform_admin |
| `workspace.create` | consultant, platform_admin |
| `users.manage` | org_admin, platform_admin |
| `market.write` | platform_admin |
| `audit.read` | ciso, org_admin, platform_admin |
| `portal` | supplier_user |

Every tenant-scoped endpoint filters by the caller's active workspace; records from other organisations return `404`.

## Endpoints

### auth

| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | `/api/auth/login` | public |  |
| POST | `/api/auth/logout` | public |  |
| GET | `/api/auth/me` | authenticated |  |
| POST | `/api/auth/switch-workspace` | authenticated |  |
| GET | `/api/auth/invite/{token}` | public |  |
| POST | `/api/auth/accept-invite` | public |  |

### partner-readiness

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/suppliers` | `read` |  |
| POST | `/api/suppliers` | `supplier.write` |  |
| PATCH | `/api/suppliers/{supplier_id}` | `supplier.write` |  |
| DELETE | `/api/suppliers/{supplier_id}` | `supplier.delete` |  |
| GET | `/api/suppliers/import/template` | `read` |  |
| POST | `/api/suppliers/import` | `supplier.write` |  |
| GET | `/api/suppliers/{supplier_id}/passport` | `read` |  |
| POST | `/api/suppliers/{supplier_id}/invite` | `supplier.invite` |  |
| GET | `/api/suppliers/{supplier_id}/invitations` | `read` |  |
| POST | `/api/suppliers/{supplier_id}/scan` | `scan.run` | Probe a TLS endpoint ONLY if it is on the supplier's authorised scan list. |
| GET | `/api/assets` | `read` |  |
| PATCH | `/api/assets/{asset_id}` | `evidence.write` |  |
| POST | `/api/assets` | `evidence.write` |  |
| POST | `/api/dependencies` | `supplier.write` |  |
| DELETE | `/api/dependencies/{dep_id}` | `supplier.write` |  |
| GET | `/api/entities` | `read` |  |

### evidence

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/evidence` | `read` |  |
| POST | `/api/evidence` | `evidence.write` |  |
| POST | `/api/evidence/{evidence_id}/verify` | `evidence.verify` |  |
| POST | `/api/evidence/{evidence_id}/contradiction` | `evidence.verify` |  |
| GET | `/api/evidence/{evidence_id}/download` | `read` |  |
| DELETE | `/api/evidence/{evidence_id}` | `evidence.verify` |  |
| GET | `/api/evidence/audit-timeline` | `read` |  |
| GET | `/api/attestations` | `read` |  |
| POST | `/api/attestations/{att_id}/verify` | `read` |  |
| GET | `/api/compat` | `read` |  |
| POST | `/api/compat` | `evidence.write` |  |

### analytics

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/overview` | `read` |  |
| GET | `/api/ecosystem-scale` | `read` |  |
| GET | `/api/confidence` | `read` |  |
| GET | `/api/confidence/{supplier_id}` | `read` |  |
| GET | `/api/lifetime` | `read` |  |
| GET | `/api/network` | `read` |  |
| GET | `/api/network/blast/{entity_id}` | `read` |  |
| GET | `/api/risk` | `read` |  |
| GET | `/api/risk/{supplier_id}` | `read` |  |

### planning

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/finance/defaults` | `read` |  |
| POST | `/api/finance/calculate` | `read` |  |
| GET | `/api/finance/scenarios` | `read` |  |
| POST | `/api/finance/scenarios` | `finance.write` |  |
| GET | `/api/migration/plans` | `read` |  |
| GET | `/api/migration/plans/latest` | `read` |  |
| GET | `/api/migration/plans/{plan_id}` | `read` |  |
| POST | `/api/migration/plans` | `plan.generate` |  |
| POST | `/api/migration/plans/{plan_id}/approve` | `plan.approve` |  |
| PATCH | `/api/migration/tasks/{task_id}` | `plan.generate` |  |
| GET | `/api/monitoring/events` | `read` |  |
| POST | `/api/monitoring/events/{event_id}` | `monitoring.manage` |  |
| POST | `/api/monitoring/scan` | `monitoring.manage` |  |
| GET | `/api/whatif/scenarios` | `read` |  |
| POST | `/api/whatif/run` | `read` |  |

### admin

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/workspaces` | `read` |  |
| POST | `/api/workspaces` | `workspace.create` |  |
| POST | `/api/entities` | `supplier.write` |  |
| GET | `/api/settings` | `read` |  |
| PUT | `/api/settings` | `settings.write` |  |
| POST | `/api/settings/reset` | `settings.write` |  |
| GET | `/api/users` | `read` |  |
| POST | `/api/users` | `users.manage` |  |
| GET | `/api/audit` | `audit.read` |  |
| GET | `/api/market` | `read` |  |
| PUT | `/api/market/{entry_id}` | `market.write` |  |

### reports

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/reports` | `read` |  |
| GET | `/api/reports/{rtype}.{fmt}` | `read` |  |

### supplier-portal

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/portal/me` | supplier user (own record only) |  |
| POST | `/api/portal/questionnaire` | supplier user (own record only) |  |
| POST | `/api/portal/evidence` | supplier user (own record only) |  |
| POST | `/api/portal/attestations` | supplier user (own record only) |  |
| POST | `/api/portal/attestations/{att_id}/revoke` | supplier user (own record only) |  |
| POST | `/api/portal/remediation/{event_id}` | supplier user (own record only) |  |

### analyst

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/api/analyst/suggestions` | `read` |  |
| POST | `/api/analyst/ask` | `read` |  |


## Key request examples

```bash
# Login (cookie jar) and fetch the overview
curl -c jar -H 'content-type: application/json' -d '{"email":"ciso@apexbank.demo","password":"QuantumNexus#2026"}' http://127.0.0.1:8000/api/auth/login
curl -b jar http://127.0.0.1:8000/api/overview

# CSV supplier import
curl -b jar -F file=@samples/suppliers_import.csv http://127.0.0.1:8000/api/suppliers/import

# Upload a CycloneDX CBOM as evidence (real discovery runs on upload)
curl -b jar -F supplier_id=7 -F evidence_type=cryptographic_inventory -F title="Vendor CBOM" \
     -F file=@samples/sample_cbom.cdx.json http://127.0.0.1:8000/api/evidence

# Record-lifetime with a custom CRQC scenario (Z = 6 years)
curl -b jar 'http://127.0.0.1:8000/api/lifetime?z=6'

# Generate a migration plan with reduced capacity
curl -b jar -H 'content-type: application/json' -d '{"horizon_months":12,"monthly_capacity_hours":1500}' http://127.0.0.1:8000/api/migration/plans

# What-if: CryptoLib (shared library) is found vulnerable
curl -b jar -H 'content-type: application/json' -d '{"changes":[{"type":"shared_dependency_vulnerable","supplier_id":7}]}' http://127.0.0.1:8000/api/whatif/run

# Reports
curl -b jar -o exec.pdf http://127.0.0.1:8000/api/reports/executive.pdf
curl -b jar -o passport.pdf 'http://127.0.0.1:8000/api/reports/passport.pdf?supplier_id=2'
```

### What-if change types
`supplier_misses_deadline` (supplier_id, delay_months) · `supplier_unavailable` (supplier_id) · `shared_dependency_vulnerable` (supplier_id, algorithm?) · `new_vulnerability` (supplier_id) · `cloud_compat_failure` (supplier_id) · `evidence_expires` (supplier_id) · `capacity_reduced` (percent) · `cost_increase` (percent) · `crqc_earlier` (years).

### Report types
`executive`, `supplier_assessment`, `passport` (requires `supplier_id`), `asset_inventory`, `network_risk`, `financial`, `migration_roadmap`, `evidence` — each as `.pdf` or `.csv`.
