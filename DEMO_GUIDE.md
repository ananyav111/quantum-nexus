# Quantum Nexus — Demo Guide (CISO journey, ~8 minutes)

Before the demo: run `python -m app.seed` (backend) to reset the fictional ecosystem, start both servers, open http://localhost:3000 in a 1440-px-wide window. Keep `samples/` handy for the optional live-upload moments.

> Say it once, early: *“Everything you see is a fictional bank and fictional suppliers. Anything labelled demo or simulated is synthetic. The models are ours, configurable and explained — not NIST formulas — and the optimiser is classical; we claim no quantum advantage.”*

## 0. The problem (30 s) — Product Brief
Sidebar → **Product Brief**. Point at the central concept: *you can fix your own crypto and still be exposed through identity providers, CAs, cloud and their sub-suppliers.* Show the Before/After panel and the 10-step journey.

## 1. Log in as the CISO (15 s)
`ciso@apexbank.demo` / `QuantumNexus#2026` (click the demo account on the login page).

## 2. Overview — the 30-second answer (60 s)
* The top strip answers the five questions: exposure, most concerning suppliers, evidence reliability, financial exposure, next action.
* KPIs: **120 suppliers, 85 assessed, 35 pending**, ~2,400 cryptographic assets with ~1,700 still quantum-vulnerable, ~20 high-risk dependencies, **28 critical services potentially affected** (figures are computed live from demo data).
* Readiness distribution shows *Verified Ready* only where evidence supports it; tier breakdown shows the visibility gap in deeper tiers.
* Recommended next actions are generated from the data.

## 3. Partner Readiness → SecureID Systems (60 s)
Sidebar → **Partner Readiness**. Type “SecureID” in search; note filters (tier, status, risk, confidence, criticality). Open **SecureID Systems** — the **Supplier Quantum Passport**:
* Risk **~90 (critical)** vs. evidence confidence **~13 (low)** — two separate measures.
* **Why this risk score?** waterfall: crypto exposure, criticality, downstream impact, evidence uncertainty, Mosca urgency, missed milestone.
* **Contradiction**: the supplier self-declared PQC readiness, but 48 of 48 assets are open RSA/ECC and a hybrid-TLS test failed — confidence is penalised.
* Connected business services and the **single-point-of-failure** warning.
* Tabs: Crypto inventory (RSA-2048 SAML signing, ECDSA tokens, ECDHE TLS), Evidence (expired scan contributes nothing), Readiness timeline, Compatibility & attestations.

Optional live moment: **Add evidence** → type *Cryptographic inventory* → upload `samples/sample_cbom.cdx.json` → the platform parses the CBOM (real discovery), creates assets and recalculates confidence/risk immediately.

## 4. Network View — blast radius (75 s)
Click **Network** on the passport (or sidebar → Network View; it auto-focuses SecureID).
* The graph is the ecosystem digital twin: tiers on the left, infrastructure → applications → business services → the bank on the right.
* Blast-radius mode highlights SecureID's downstream reach in red (**8 business services, 6 applications**) and its upstream suppliers (CryptoLib, IdentityFlow, NetTrust, InfraGrid) in blue; critical paths animate.
* Open **Details**: blast score, affected services, SPOF list, critical dependency paths, upstream chain.
* Toggle *Key ecosystem / All suppliers*, tier chips T1–T4+, risk/readiness filters, search (Enter centres), reset. Click **CryptoLib Solutions** to show a *shared dependency* (concentration risk across four Tier-1 suppliers).

## 5. Risk Ranking (45 s)
Sidebar → **Risk Ranking**. SecureID is #1; the right panel explains every factor (value × weight = points) and lists next actions. Show the histogram, trend, and *Critical dependencies* (vulnerable SPOFs). Mention **Adjust weights** (Settings → Model configuration) — changing a weight recalculates every page.

## 6. Confidence & Record Lifetime (45 s, optional)
* **Confidence**: risk-vs-confidence scatter — the shaded quadrant shows suppliers that only *look* safe because evidence is weak.
* **Record Lifetime**: X + Y > Z explained; switch the CRQC scenario (Conservative Z=7) or drag the custom Z slider — HealthVault Systems (30-year health-benefit records) jumps out even though its business criticality is only 3.

## 7. Financial Exposure (45 s)
Sidebar → **Financial Exposure**. Planned ≈ $9.3M vs reactive ≈ $16M vs delayed ≈ $22.6M *under the displayed assumptions*. Change e.g. *Engineering hourly cost* or a scenario multiplier — totals and the savings statements update instantly. Every component is counted once; incident cost is probability-weighted, not a forecast. **Financial report** exports PDF.

## 8. Upgrade Priorities (60 s)
Sidebar → **Upgrade Priorities**. Drag capacity (e.g. 1,800 h/month), click **Generate optimised plan** (HiGHS MILP, a few seconds).
* KPIs vs **FCFS baseline**: more risk removed by month 6, lower risk-exposure, fewer deadline misses.
* **Dependency-driven sequencing**: SecureID's packages are scheduled after CryptoLib/IdentityFlow/NetTrust.
* Tabs: cumulative risk curve, capacity vs effort (December change-freeze), waves, Gantt timeline (■ optimised, ○ FCFS, deadline marker), work packages with status updates (completed migrations stay unverified until verified).
* As CIO/CISO: **Approve plan**. Export **Roadmap PDF**.

## 9. Export the executive report (15 s)
Overview → **Executive report** (PDF). Mention all eight report types on *Evidence & Reports → Reports* (PDF + CSV), each with scope, data source, assumptions and limitations.

## 10. Continuous monitoring (45 s)
Sidebar → **Drift Monitoring** → **Run drift scan now** (re-scans are deduplicated). Acknowledge, assign and resolve an event; show schedule defaults (daily technical, monthly evidence, quarterly reassessment, immediate on events).

## 11. What-if & AI analyst (60 s, optional)
* **What-If Simulator** → preset *PaymentCore misses its deadline* or *CryptoLib shared library vulnerable* → Run: baseline vs simulated risk, affected services, re-optimised migration curve and financial exposure. Nothing is persisted.
* **AI Analyst** (top bar) → “Why is SecureID Systems critical?” — answers cite platform records; proposed actions need human approval.

## 12. Supplier experience & isolation (45 s, optional)
Sign out → `supplier@secureid.demo`. The supplier lands on the **supplier portal** only: own passport, requested remediation, guided questionnaire, evidence upload, ML-DSA-signed attestations with selective disclosure. Navigating to `/network` bounces back to the portal; API calls to customer endpoints return 403.
Also: `consultant@nexus.demo` can switch between Apex and Meridian Health Trust and **create a customer workspace**, then import `samples/suppliers_import.csv` to show immediate coverage, missing information, initial risk distribution and the next action.

## Fallbacks
* If a page looks stale: refresh — scores are recomputed on every change.
* To reset everything: `cd backend && python -m app.seed`.
