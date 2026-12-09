"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, Check, CircleX, Layers, Scale, Users } from "lucide-react";
import { useApi } from "@/lib/api";
import type { Metrics } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Section } from "@/components/qn";

interface Scale { metrics: Metrics; graph_depth_tiers: number; entities_by_type: Record<string, number>; shared_dependencies: { name: string; consumers: number }[]; vulnerable_by_algorithm: Record<string, number>; relationship_count: number }

const BEFORE = ["Fragmented supplier information", "Limited cryptographic visibility", "Unverified supplier declarations", "Hidden multi-tier dependencies", "Disconnected risk assessments", "Difficult financial estimation", "Unclear migration priorities", "Scattered evidence and reporting"];
const AFTER = ["Centralised supplier visibility", "Cryptographic assets linked to suppliers", "Confidence-aware evidence", "Interactive dependency mapping", "Quantum-specific risk ranking", "Financial exposure estimates", "Dependency-aware migration planning", "Traceable migration verification"];
const JOURNEY_OLD = ["Collect supplier lists manually", "Contact suppliers", "Distribute questionnaires", "Collect evidence", "Validate declarations", "Map dependencies separately", "Calculate risk manually", "Create migration plans", "Track progress in separate systems"];
const JOURNEY_NEW: [string, string][] = [["Create workspace", "/settings?tab=workspaces"], ["Import supplier list", "/suppliers"], ["Invite suppliers", "/suppliers"], ["Collect & discover evidence", "/evidence"], ["Generate Quantum Passports", "/suppliers"], ["Map the ecosystem", "/network"], ["Calculate confidence & risk", "/risk"], ["Estimate financial exposure", "/financial"], ["Generate migration roadmap", "/upgrade-priorities"], ["Verify & monitor", "/drift"]];
const PERSONAS: [string, string, string][] = [
  ["CISO", "Organisation-wide exposure, riskiest suppliers, evidence behind scores, budget justification", "Overview · Risk Ranking"],
  ["CIO", "Migration timelines, budgets, dependencies, disruption", "Upgrade Priorities · Financial Exposure"],
  ["Third-Party Risk Manager", "Inventory, questionnaires, evidence, readiness, reassessment alerts", "Partner Readiness · Confidence"],
  ["Security Architect", "CBOM, algorithm inventory, dependency graph, PQC compatibility", "Network View · Record Lifetime · Evidence"],
  ["Consultant", "Customer workspaces, supplier invitations, reports, recommendations", "Workspaces · Reports"],
  ["Supplier user", "Guided assessment, evidence upload, own passport, remediation", "Supplier portal"],
];
const DIFF = ["Quantum-specific supplier intelligence", "Confidence-aware supplier assessments", "Multi-tier quantum blast-radius mapping", "Financial exposure analysis", "Dependency-aware PQC migration optimisation"];

export default function BriefPage() {
  const { data } = useApi<Scale>("/api/ecosystem-scale");
  const m = data?.metrics;
  return (
    <div className="space-y-6">
      <div className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-br from-surface via-surface to-cyan/10 p-8">
        <div className="grid-bg absolute inset-0 opacity-50" />
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="relative max-w-4xl">
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan">Product brief · Unisys CODE RED 2026 · Problem Statement 03</div>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">Quantum Nexus transforms fragmented supplier quantum-readiness information into an evidence-backed, connected and financially prioritised migration roadmap.</h1>
          <p className="mt-4 text-sm text-ink-2">An organisation may upgrade its own cryptography and still remain exposed through suppliers, cloud providers, software vendors, identity providers and certificate authorities. Quantum Nexus extends cryptographic discovery into that extended ecosystem — and turns it into decisions.</p>
        </motion.div>
      </div>

      <Section title="Problem validation" description="The five questions behind the business case — answered with live workspace data">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          {[
            ["A · Metrics", m ? `${m.total_suppliers} suppliers, ${m.assessment_coverage_pct}% assessed, ${fmt.num(m.crypto_assets)} assets, avg confidence ${m.avg_confidence.toFixed(0)}` : "…", "/"],
            ["B · Size", m ? `${data?.graph_depth_tiers} tiers deep, ${data?.relationship_count} dependencies, ${m.shared_dependencies} shared suppliers, ${m.suppliers_unknown_readiness} unknown readiness` : "…", "/network"],
            ["C · Frequency", "Drift detector re-checks evidence, certificates, milestones and tests on schedule and on events", "/drift"],
            ["D · Money", "Delayed vs reactive vs planned migration — all assumptions editable, no invented losses", "/financial"],
            ["E · Existing solutions", "Source-backed, configurable comparison — never claims competitors lack capabilities", "/settings?tab=market"],
          ].map(([k, v, href]) => (
            <Link key={k} href={href} className="rounded-xl border border-line bg-surface-2/40 p-4 hover:border-cyan/40">
              <div className="text-xs font-semibold text-cyan">{k}</div>
              <div className="mt-1 text-sm">{v}</div>
            </Link>
          ))}
        </div>
      </Section>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="Before Quantum Nexus">
          <ul className="space-y-2">{BEFORE.map((b) => <li key={b} className="flex items-center gap-2 text-sm text-ink-2"><CircleX className="size-4 text-critical" />{b}</li>)}</ul>
        </Section>
        <Section title="After Quantum Nexus" description="Reduces — does not guarantee elimination of — risk">
          <ul className="space-y-2">{AFTER.map((b) => <li key={b} className="flex items-center gap-2 text-sm"><Check className="size-4 text-verified" />{b}</li>)}</ul>
        </Section>
      </div>

      <Section title="From fragmented workflow to one journey">
        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-3">Today (disconnected tools & spreadsheets)</div>
            <ol className="space-y-1.5 text-sm text-ink-2">{JOURNEY_OLD.map((s, i) => <li key={s}><span className="mr-2 font-mono text-ink-3">{i + 1}.</span>{s}</li>)}</ol>
          </div>
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-cyan">With Quantum Nexus</div>
            <div className="flex flex-wrap items-center gap-1.5">
              {JOURNEY_NEW.map(([s, href], i) => (
                <span key={s} className="flex items-center gap-1.5">
                  <Link href={href} className="rounded-lg border border-cyan/30 bg-cyan/5 px-2.5 py-1.5 text-xs hover:bg-cyan/15"><span className="mr-1 font-mono text-cyan">{i + 1}</span>{s}</Link>
                  {i < JOURNEY_NEW.length - 1 ? <ArrowRight className="size-3 text-ink-3" /> : null}
                </span>
              ))}
            </div>
            <p className="mt-3 text-xs text-ink-2">After importing even a small supplier list, users immediately see assessment coverage, missing information, initial risk distribution and the recommended next action.</p>
          </div>
        </div>
      </Section>

      <div className="grid gap-4 xl:grid-cols-3">
        <Section title="Personas" className="xl:col-span-2">
          <div className="grid gap-2 md:grid-cols-2">
            {PERSONAS.map(([p, n, d]) => <div key={p} className="rounded-lg border border-line bg-surface-2/40 p-3"><div className="flex items-center gap-2 text-sm font-semibold"><Users className="size-3.5 text-cyan" />{p}</div><div className="mt-1 text-xs text-ink-2">{n}</div><div className="mt-1 text-[11px] text-cyan">{d}</div></div>)}
          </div>
        </Section>
        <Section title="Five differentiators" description="Integration is the differentiator — not a claim others lack any single feature">
          <ol className="space-y-2">{DIFF.map((d, i) => <li key={d} className="flex gap-2 text-sm"><span className="font-mono text-cyan">0{i + 1}</span>{d}</li>)}</ol>
        </Section>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="Potential value to Unisys" description="Positioned as a possible extension/accelerator. Unisys has not endorsed, adopted or committed to this prototype.">
          <ul className="space-y-1.5 text-sm text-ink-2">
            {["Better supplier ecosystem visibility for PQC readiness engagements", "More structured customer PQC assessments with evidence confidence", "Multi-tier dependency intelligence and blast-radius reporting", "Financial exposure reporting for executive sponsors", "Optimised, dependency-aware migration roadmaps", "Potential continuous-monitoring and managed-service workflows"].map((x) => <li key={x} className="flex gap-2"><Layers className="mt-0.5 size-3.5 shrink-0 text-cyan" />{x}</li>)}
          </ul>
        </Section>
        <Section title="Technical honesty" description="What this prototype does and does not claim">
          <ul className="space-y-1.5 text-sm text-ink-2">
            {["No quantum advantage is claimed — migration planning uses classical MILP (HiGHS).", "Synthetic data is labelled; simulated scans/tests are never presented as real.", "Risk weights are configurable Quantum Nexus parameters, not NIST formulas.", "Signatures prove origin and integrity, not the truth of attested claims.", "Mosca's Z is a scenario assumption with explicit uncertainty.", "ML-KEM (FIPS 203) for key establishment; ML-DSA (FIPS 204) and SLH-DSA (FIPS 205) for signatures."].map((x) => <li key={x} className="flex gap-2"><Scale className="mt-0.5 size-3.5 shrink-0 text-warning" />{x}</li>)}
          </ul>
        </Section>
      </div>
    </div>
  );
}
