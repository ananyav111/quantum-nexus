// End-to-end CISO user journey + supplier portal journey (Playwright).
// Usage: node e2e/journey.mjs [baseUrl] [screenshotDir]
// Requires both servers running and the demo seed loaded.
import { createRequire } from "module";
import fs from "fs";

const require = createRequire(import.meta.url);
let playwright;
try {
  playwright = require("playwright");
} catch {
  playwright = require(`${process.env.NODE_PATH || ""}/playwright`);
}
const { chromium } = playwright;

const BASE = process.argv[2] || "http://localhost:3000";
const OUT = process.argv[3] || "e2e/screenshots";
const PW = "QuantumNexus#2026";
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const step = async (name, fn) => {
  const t = Date.now();
  try {
    await fn();
    results.push({ name, ok: true, ms: Date.now() - t });
    console.log(`  ✓ ${name}`);
  } catch (e) {
    results.push({ name, ok: false, error: String(e).slice(0, 300) });
    console.log(`  ✗ ${name}: ${String(e).slice(0, 300)}`);
  }
};

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
const page = await ctx.newPage();
const consoleErrors = [];
page.on("pageerror", (e) => consoleErrors.push(e.message));
page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });
const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png` });

console.log("CISO journey");
await step("CISO logs in", async () => {
  await page.goto(`${BASE}/login`);
  await page.fill("input[type=email]", "ciso@apexbank.demo");
  await page.fill("input[type=password]", PW);
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/`);
  await page.getByText("quantum readiness").first().waitFor();
});
await step("Overview shows ecosystem KPIs", async () => {
  await page.getByText("Total suppliers").waitFor();
  const body = await page.textContent("main");
  for (const s of ["120", "85", "Vulnerable assets", "Critical dependencies", "Avg evidence confidence", "Est. financial exposure", "Top five risky suppliers"]) {
    if (!body.includes(s)) throw new Error(`missing ${s}`);
  }
  await shot("01-overview");
});
await step("Partner Readiness → search SecureID", async () => {
  await page.click("text=Partner Readiness");
  await page.waitForURL(/\/suppliers/);
  await page.fill("input[aria-label='Search suppliers']", "SecureID");
  await page.locator("a", { hasText: "SecureID Systems" }).first().waitFor();
  await shot("02-partner-readiness");
});
let passportUrl = "";
await step("Supplier Quantum Passport opens", async () => {
  await page.locator("a", { hasText: "SecureID Systems" }).first().click();
  await page.getByText("Supplier Quantum Passport").waitFor();
  passportUrl = page.url();
  const body = await page.textContent("main");
  for (const s of ["Risk score", "Evidence confidence", "PQC readiness", "Migration progress", "Connected business services", "Customer Identity & Onboarding"]) {
    if (!body.includes(s)) throw new Error(`missing ${s}`);
  }
  await shot("03-passport");
  await page.click("text=Crypto inventory");
  await page.getByText("Algorithm mix").waitFor();
  await page.click("text=Evidence & confidence");
  await page.getByText("Gaps & contradictions").waitFor();
});
await step("Network View with SecureID blast radius", async () => {
  await page.locator("button", { hasText: "Network" }).first().click();
  await page.waitForURL(/\/network\?focus=/);
  await page.getByText("Affected business services").waitFor({ timeout: 15000 });
  await page.keyboard.press("Escape");
  await page.getByText("Blast radius — SecureID Systems").waitFor();
  await page.waitForTimeout(1200);
  await shot("04-network-blast");
});
await step("Risk Ranking explains SecureID", async () => {
  await page.goto(`${BASE}/risk`);
  await page.getByText("Why").first().waitFor({ timeout: 2000 }).catch(() => {});
  await page.locator("tr", { hasText: "SecureID Systems" }).first().click();
  await page.getByText("#1 SecureID Systems").waitFor();
  await page.getByText("Recommended next actions").waitFor();
  await shot("05-risk");
});
await step("Financial Exposure: edit assumptions & compare", async () => {
  await page.goto(`${BASE}/financial`);
  await page.getByText("Scenario comparison").waitFor();
  const before = await page.locator("text=Total estimated exposure").locator("..").textContent();
  const input = page.locator("input[aria-label='Engineering hourly cost']");
  await input.fill("200");
  await page.waitForTimeout(1500);
  const after = await page.locator("text=Total estimated exposure").locator("..").textContent();
  if (before === after) throw new Error("totals did not recalculate");
  await shot("06-financial");
});
await step("Upgrade Priorities: generate dependency-aware plan", async () => {
  await page.goto(`${BASE}/upgrade-priorities`);
  await page.getByText("Optimisation controls").waitFor();
  await page.click("text=Generate optimised plan");
  await page.getByText(/Plan generated/).first().waitFor({ timeout: 90000 });
  await page.getByText("Cumulative risk reduction").waitFor();
  await shot("07-upgrade-priorities");
});
await step("Export executive report (PDF)", async () => {
  await page.goto(`${BASE}/`);
  await page.getByText("Total suppliers").waitFor();
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("text=Executive report")]);
  const path = `${OUT}/executive-report.pdf`;
  await dl.saveAs(path);
  const head = fs.readFileSync(path).subarray(0, 4).toString();
  if (head !== "%PDF") throw new Error("not a PDF");
});
await step("Drift monitoring: run scan & triage", async () => {
  await page.goto(`${BASE}/drift`);
  await page.getByText("Detection frequency").waitFor();
  await page.click("text=Run drift scan now");
  await page.getByText(/Scan complete/).waitFor({ timeout: 20000 });
  await page.locator("button", { hasText: "Ack" }).first().click();
  await page.getByText(/Event acknowledged/).waitFor();
  await shot("08-drift");
});
await step("What-if: PaymentCore misses deadline", async () => {
  await page.goto(`${BASE}/simulator`);
  await page.getByText("Run simulation").waitFor({ timeout: 20000 });
  await page.click("text=PaymentCore misses its deadline");
  await page.click("text=Run simulation");
  await page.getByText("Migration timeline impact").waitFor({ timeout: 60000 });
  await shot("09-simulator");
});
await step("AI analyst answers with references", async () => {
  await page.click("text=AI Analyst");
  await page.getByText("Why is SecureID Systems critical?").click();
  await page.getByText("Sources (platform records)").waitFor({ timeout: 15000 });
  await shot("10-analyst");
  await page.keyboard.press("Escape");
});
for (const p of ["/confidence", "/record-lifetime", "/evidence", "/settings", "/brief"]) {
  await step(`Page ${p} renders`, async () => {
    await page.goto(`${BASE}${p}`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500);
    const txt = await page.textContent("main");
    if (!txt || txt.includes("Something went wrong")) throw new Error("error state");
    await shot(`page${p.replace(/\//g, "-")}`);
  });
}
await step("Sign out", async () => {
  await page.click("text=Ananya Rao");
  await page.click("text=Sign out");
  await page.waitForURL(/\/login/);
});

console.log("Supplier journey");
await step("Supplier user lands on portal only", async () => {
  await page.fill("input[type=email]", "supplier@cryptolib.demo");
  await page.fill("input[type=password]", PW);
  await page.click("button[type=submit]");
  await page.waitForURL(/\/portal/);
  await page.getByText("Your Quantum Passport").waitFor();
  await shot("11-supplier-portal");
});
await step("Supplier submits questionnaire", async () => {
  await page.click("text=Readiness assessment");
  await page.click("text=Submit assessment");
  await page.getByText(/Assessment submitted/).waitFor();
});
await step("Supplier cannot open customer pages", async () => {
  await page.goto(`${BASE}/network`);
  await page.waitForURL(/\/portal/, { timeout: 15000 });
});

await browser.close();
const failed = results.filter((r) => !r.ok);
const unexpected = consoleErrors.filter((e) => !/Failed to load resource|401|403/.test(e));
fs.writeFileSync(`${OUT}/results.json`, JSON.stringify({ results, consoleErrors: unexpected }, null, 2));
console.log(`\n${results.length - failed.length}/${results.length} steps passed; ${unexpected.length} unexpected console error(s)`);
if (unexpected.length) console.log(unexpected.slice(0, 5));
process.exit(failed.length ? 1 : 0);
