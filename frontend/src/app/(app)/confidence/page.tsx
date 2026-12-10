"use client";

import * as React from "react";
import Link from "next/link";
import { CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { AlertTriangle, ChevronDown, ChevronRight, Info } from "lucide-react";
import { useApi } from "@/lib/api";
import { CONF_COLORS, fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { PlainCallout, TechnicalDisclosure, TermTip } from "@/components/glossary-tip";
import { BarList, ConfidenceBadge, CritDots, DemoBanner, ErrorState, Loading, PageHeader, RiskBadge, ScoreBar, Section, StatCard, TierBadge } from "@/components/qn";

interface ConfResp {
  coverage_pct: number;
  avg_confidence: number;
  distribution: Record<string, number>;
  source_breakdown: { type: string; valid: number; expired: number; rejected: number; strength_sum: number }[];
  expired: { supplier_id: number; supplier_name: string; evidence_id: number; title: string; type: string }[];
  missing: { supplier_id: number; supplier_name: string; criticality: number; missing: string[] }[];
  contradictory: { supplier_id: number; supplier_name: string; note: string }[];
  suppliers: { supplier_id: number; name: string; tier: number; criticality: number; score: number; level: string; strength: number; freshness: number; coverage: number; completeness: number; contradictions: number; expired: number; risk_score: number; risk_category: string; explanation: string[]; evidence_count: number }[];
  risk_confidence_quadrant: { supplier_id: number; name: string; risk: number; confidence: number; criticality: number }[];
  model: { type_weights: Record<string, number>; verification_multipliers: Record<string, number>; fresh_days: number; stale_days: number; component_weights: Record<string, number>; contradiction_penalty: number; levels: Record<string, number> };
  principles: string[];
}

function QuadTip({ active, payload }: { active?: boolean; payload?: { payload: ConfResp["risk_confidence_quadrant"][number] }[] }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg border border-line bg-surface-3 px-3 py-2 text-xs shadow-xl">
      <div className="font-medium">{p.name}</div>
      <div className="text-ink-2">Risk <span className="font-mono text-ink">{p.risk.toFixed(1)}</span> · Confidence <span className="font-mono text-ink">{p.confidence.toFixed(0)}</span> · Crit {p.criticality}</div>
    </div>
  );
}

export default function ConfidencePage() {
  const { data, error, loading, reload } = useApi<ConfResp>("/api/confidence");
  const [open, setOpen] = React.useState<number | null>(null);
  const [filter, setFilter] = React.useState<string>("");
  if (loading && !data) return <Loading label="Scoring evidence confidence" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  const rows = data.suppliers.filter((s) => !filter || s.level === filter);
  const lowConfLowRisk = data.risk_confidence_quadrant.filter((q) => q.risk < 50 && q.confidence < 55).length;

  return (
    <div>
      <PageHeader kicker="Confidence" challenge="02" title="Evidence Confidence Engine" description="How much can we trust what we know? Confidence is scored separately from risk from evidence source, verification, freshness, scope coverage, completeness and contradictions." />
      <DemoBanner />
      <PlainCallout title="Why Confidence is separate from Risk">
        <TermTip term="confidence_score" label="Confidence" /> measures how much we can trust a supplier&apos;s data. A supplier claiming to be safe with missing, expired, or contradictory proof is flagged here—never silently marked safe.
      </PlainCallout>
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Evidence coverage" value={`${data.coverage_pct}%`} sub="suppliers with any evidence" accent="#22D3EE" />
        <StatCard label="Average confidence" value={data.avg_confidence.toFixed(0)} sub="0–100" accent="#3B82F6" />
        <StatCard label="High confidence" value={data.distribution.high ?? 0} accent="#22C55E" />
        <StatCard label="Low / unknown" value={(data.distribution.low ?? 0) + (data.distribution.unknown ?? 0)} sub="never treated as safe" accent="#EF4444" />
        <StatCard label="Expired evidence" value={data.expired.length} sub="contributes nothing" accent="#F59E0B" />
        <StatCard label="Contradictions" value={data.contradictory.length} sub="declaration vs. inventory/tests" accent="#EC4899" />
      </div>

      <div className="mb-5 grid gap-4 xl:grid-cols-3">
        <Section className="xl:col-span-2" title="Risk vs. confidence" description={`Each dot is a supplier. Low-risk but low-confidence suppliers (shaded, ${lowConfLowRisk}) may only look safe because evidence is weak.`}>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 10, right: 16, bottom: 18, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <ReferenceArea x1={0} x2={50} y1={0} y2={55} fill="#F59E0B" fillOpacity={0.06} />
                <XAxis type="number" dataKey="risk" name="Risk" domain={[0, 100]} tickLine={false} label={{ value: "Risk score →", position: "insideBottom", offset: -10, fill: "#64748B", fontSize: 11 }} />
                <YAxis type="number" dataKey="confidence" name="Confidence" domain={[0, 100]} tickLine={false} label={{ value: "Confidence →", angle: -90, position: "insideLeft", fill: "#64748B", fontSize: 11 }} />
                <ZAxis type="number" dataKey="criticality" range={[40, 200]} />
                <ReferenceLine x={65} stroke="#EF4444" strokeDasharray="4 4" />
                <ReferenceLine y={55} stroke="#F59E0B" strokeDasharray="4 4" />
                <Tooltip content={<QuadTip />} />
                <Scatter data={data.risk_confidence_quadrant} fill="#3B82F6" fillOpacity={0.7} stroke="#101827" strokeWidth={2} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
          <p className="text-[11px] text-ink-3">Dashed lines: High-risk threshold (65) and Medium-confidence threshold (55). Dot size = criticality.</p>
        </Section>
        <Section title="Confidence distribution">
          <BarList items={["high", "medium", "low", "unknown"].map((k) => ({ key: k, label: fmt.label(k), value: data.distribution[k] ?? 0, color: CONF_COLORS[k] }))} onClick={(k) => setFilter(filter === k ? "" : k)} />
          <div className="mt-4 rounded-lg border border-line bg-surface-2/40 p-3">
            <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold"><Info className="size-3.5 text-cyan" /> Principles</div>
            <ul className="space-y-1 text-[11px] text-ink-2">{data.principles.map((p) => <li key={p}>• {p}</li>)}</ul>
          </div>
        </Section>
      </div>

      <div className="mb-5 grid gap-4 xl:grid-cols-3">
        <Section title="Evidence source breakdown" description="Valid / expired / rejected items and total strength contributed">
          <table className="w-full text-xs">
            <thead className="text-left text-[10px] uppercase text-ink-3"><tr><th className="py-1">Type</th><th>Weight</th><th>Valid</th><th>Expired</th><th>Rejected</th></tr></thead>
            <tbody className="divide-y divide-line-soft">
              {data.source_breakdown.map((s) => (
                <tr key={s.type}><td className="py-1.5">{fmt.label(s.type)}</td><td className="font-mono">{data.model.type_weights[s.type]}</td><td className="font-mono">{s.valid}</td><td className="font-mono text-warning">{s.expired}</td><td className="font-mono text-critical">{s.rejected}</td></tr>
              ))}
            </tbody>
          </table>
          <TechnicalDisclosure title="Scoring weights & decay rules" summary="Configurable evidence multipliers">
            <p>
              Verification multipliers: {Object.entries(data.model.verification_multipliers).map(([k, v]) => `${k} ×${v}`).join(", ")}. Fresh ≤{data.model.fresh_days}d, zero at {data.model.stale_days}d. Edit in Settings.
            </p>
          </TechnicalDisclosure>
        </Section>
        <Section title="Missing evidence" description="Highest-criticality gaps first">
          <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {data.missing.slice(0, 30).map((m) => (
              <Link key={m.supplier_id} href={`/suppliers/${m.supplier_id}`} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-surface-2">
                <span className="flex items-center gap-2"><CritDots value={m.criticality} /> {m.supplier_name}</span>
                <span className="text-right text-ink-3">{m.missing.map(fmt.label).join(", ")}</span>
              </Link>
            ))}
          </div>
        </Section>
        <Section title="Contradictory & expired evidence">
          <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {data.contradictory.map((c, i) => (
              <Link key={i} href={`/suppliers/${c.supplier_id}`} className="block rounded-lg border border-critical/30 bg-critical/5 p-2 text-xs hover:bg-critical/10">
                <div className="flex items-center gap-1.5 font-medium"><AlertTriangle className="size-3.5 text-critical" /> {c.supplier_name}</div>
                <div className="mt-0.5 text-ink-2">{c.note}</div>
              </Link>
            ))}
            {data.expired.slice(0, 20).map((e) => (
              <Link key={e.evidence_id} href={`/suppliers/${e.supplier_id}`} className="flex justify-between rounded-lg px-2 py-1.5 text-xs hover:bg-surface-2">
                <span>{e.supplier_name}</span><Badge color="#F59E0B">expired {fmt.label(e.type)}</Badge>
              </Link>
            ))}
          </div>
        </Section>
      </div>

      <Section title="Supplier-level confidence" description={`Lowest confidence first${filter ? ` · filtered to ${filter}` : ""}. Expand a row to see how the score was computed.`}>
        <div className="divide-y divide-line-soft">
          {rows.slice(0, 120).map((s) => (
            <div key={s.supplier_id}>
              <button className="flex w-full items-center gap-3 py-2 text-left text-sm hover:bg-surface-2/40" onClick={() => setOpen(open === s.supplier_id ? null : s.supplier_id)}>
                {open === s.supplier_id ? <ChevronDown className="size-4 text-ink-3" /> : <ChevronRight className="size-4 text-ink-3" />}
                <span className="flex-1 truncate">{s.name}</span>
                <TierBadge tier={s.tier} />
                <span className="hidden w-40 md:block"><ScoreBar value={s.score} color={CONF_COLORS[s.level]} /></span>
                <ConfidenceBadge level={s.level} score={s.score} />
                <RiskBadge category={s.risk_category} score={s.risk_score} />
              </button>
              {open === s.supplier_id ? (
                <div className="mb-3 ml-7 grid gap-3 rounded-lg border border-line bg-surface-2/40 p-3 text-xs md:grid-cols-2">
                  <div className="space-y-1.5">
                    {[["Strength", s.strength], ["Freshness", s.freshness], ["Coverage", s.coverage], ["Completeness", s.completeness]].map(([k, v]) => (
                      <div key={k as string} className="flex items-center gap-2"><span className="w-24 text-ink-2">{k}</span><ScoreBar value={(v as number) * 100} /><span className="w-10 text-right font-mono">{(v as number).toFixed(2)}</span></div>
                    ))}
                  </div>
                  <ul className="space-y-0.5 text-ink-2">{s.explanation.map((e, i) => <li key={i}>• {e}</li>)}<li><Link href={`/suppliers/${s.supplier_id}`} className="text-cyan">Open passport evidence →</Link></li></ul>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
