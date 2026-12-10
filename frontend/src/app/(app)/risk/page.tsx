"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FileDown, Fingerprint, Settings2, Zap } from "lucide-react";
import { download, useApi } from "@/lib/api";
import type { Factor, SupplierRow } from "@/lib/types";
import { RISK_COLORS, STATUS_META, cn, fmt } from "@/lib/utils";
import { describeRisk } from "@/lib/glossary";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { PlainCallout, TechnicalDisclosure, TermTip } from "@/components/glossary-tip";
import { ChartTooltip, ConfidenceBadge, CritDots, DemoBanner, ErrorState, Loading, PageHeader, RiskBadge, Section, StatusBadge, TierBadge } from "@/components/qn";
import { FactorBars } from "@/components/factor-bars";

type Row = SupplierRow & { rank: number; factors: Factor[]; explanation: string; recommended_actions: string[] };
interface RiskResp {
  items: Row[];
  distribution: Record<string, number>;
  histogram: { bucket: string; count: number }[];
  critical_dependencies: { supplier_id: number; name: string; blast_radius: number; spof_for: string[]; risk_score: number }[];
  trend: { date: string; critical: number; high: number; avg_risk: number }[];
  weights: Record<string, number>;
  thresholds: Record<string, number>;
  factor_labels: Record<string, string>;
  disclaimer: string;
}

export default function RiskPage() {
  const sp = useSearchParams();
  const [tier, setTier] = React.useState("");
  const [crit, setCrit] = React.useState("");
  const [status, setStatus] = React.useState("");
  const [category, setCategory] = React.useState("");
  const qs = new URLSearchParams();
  if (tier) qs.set("tier", tier);
  if (crit) qs.set("criticality", crit);
  if (status) qs.set("status", status);
  if (category) qs.set("category", category);
  const { data, error, loading, reload } = useApi<RiskResp>(`/api/risk?${qs}`);
  const [selId, setSelId] = React.useState<number | null>(sp.get("supplier") ? Number(sp.get("supplier")) : null);

  if (loading && !data) return <Loading label="Ranking ecosystem risk" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  const sel = data.items.find((r) => r.id === selId) ?? data.items[0];
  const bucketColor = (b: string) => {
    const lo = parseInt(b);
    return lo >= data.thresholds.critical - 5 ? RISK_COLORS.critical : lo >= data.thresholds.high - 5 ? RISK_COLORS.high : lo >= data.thresholds.medium ? RISK_COLORS.medium : RISK_COLORS.low;
  };

  return (
    <div>
      <PageHeader
        kicker="Risk ranking"
        challenge="05"
        title="Ecosystem Risk Intelligence"
        description="Every supplier ranked by a transparent, configurable weighted model. Click any row to see exactly why it ranks where it does."
        actions={
          <>
            <Link href="/settings?tab=model"><Button variant="secondary"><Settings2 /> Adjust weights</Button></Link>
            <Button onClick={() => download("/api/reports/supplier_assessment.csv")} variant="secondary"><FileDown /> CSV</Button>
            <Button onClick={() => download("/api/reports/network_risk.pdf")}><FileDown /> Network risk report</Button>
          </>
        }
      />
      <DemoBanner />
      <PlainCallout title="How to read this ranking">
        Suppliers at the top combine exposed legacy encryption (<TermTip term="rsa" label="RSA" /> / <TermTip term="ecc" label="ECC" />), critical business services, or missing proof. Click any row to see a plain-English reason and the exact drivers.
      </PlainCallout>
      <div className="mb-5 grid gap-4 xl:grid-cols-3">
        <Section title="Risk distribution" description="Suppliers per 10-point band">
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.histogram} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="bucket" tickLine={false} axisLine={false} interval={0} tick={{ fontSize: 9 }} />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: "#172235" }} />
                <Bar dataKey="count" name="Suppliers" radius={[4, 4, 0, 0]}>
                  {data.histogram.map((h) => <Cell key={h.bucket} fill={bucketColor(h.bucket)} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex justify-between text-xs">
            {["critical", "high", "medium", "low"].map((k) => <span key={k} className="flex items-center gap-1.5"><span className="size-2 rounded-sm" style={{ background: RISK_COLORS[k] }} />{fmt.label(k)} <b className="font-mono">{data.distribution[k]}</b></span>)}
          </div>
        </Section>
        <Section title="Risk trend" description="Critical & high suppliers over time (earlier points: demo history)">
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.trend} margin={{ top: 4, right: 8, left: -24, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => new Date(d).toLocaleDateString("en-GB", { month: "short" })} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                <Tooltip content={<ChartTooltip />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line dataKey="critical" name="Critical" stroke="#EF4444" strokeWidth={2} dot={false} />
                <Line dataKey="high" name="High" stroke="#F97316" strokeWidth={2} dot={false} strokeDasharray="4 3" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Critical dependencies" description={<>Vulnerable suppliers that are <TermTip term="spof" label="single points of failure" /></>}>
          <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
            {data.critical_dependencies.map((d) => (
              <button key={d.supplier_id} onClick={() => setSelId(d.supplier_id)} className="w-full rounded-lg border border-line bg-surface-2/40 p-2 text-left text-xs hover:border-critical/40">
                <div className="flex items-center justify-between"><span className="font-medium">{d.name}</span><span className="flex items-center gap-1 font-mono text-critical"><Zap className="size-3" />{d.blast_radius.toFixed(0)}</span></div>
                <div className="truncate text-ink-3">SPOF for {d.spof_for.join(", ")}</div>
              </button>
            ))}
          </div>
        </Section>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_420px]">
        <div>
          <div className="mb-3 flex flex-wrap gap-2 rounded-xl border border-line bg-surface/70 p-3">
            <Select value={crit} onChange={(e) => setCrit(e.target.value)} aria-label="Criticality"><option value="">Any criticality</option>{[5, 4, 3, 2, 1].map((c) => <option key={c} value={c}>Criticality {c}</option>)}</Select>
            <Select value={tier} onChange={(e) => setTier(e.target.value)} aria-label="Tier"><option value="">All tiers</option>{[1, 2, 3, 4].map((t) => <option key={t} value={t}>Tier {t}</option>)}</Select>
            <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{Object.entries(STATUS_META).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select>
            <Select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Risk category"><option value="">All categories</option>{["critical", "high", "medium", "low"].map((c) => <option key={c} value={c}>{fmt.label(c)}</option>)}</Select>
            <span className="ml-auto self-center text-xs text-ink-3">{data.items.length} suppliers</span>
          </div>
          <div className="overflow-hidden rounded-xl border border-line">
            <div className="max-h-[720px] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 z-10 bg-surface text-left text-[10px] uppercase tracking-wider text-ink-3">
                  <tr><th className="px-3 py-2">#</th><th className="px-3 py-2">Supplier</th><th className="px-3 py-2">Crit.</th><th className="px-3 py-2">Risk</th><th className="hidden px-3 py-2 lg:table-cell">Top driver</th><th className="px-3 py-2">Confidence</th></tr>
                </thead>
                <tbody className="divide-y divide-line-soft">
                  {data.items.map((r) => (
                    <tr key={r.id} onClick={() => setSelId(r.id)} className={cn("cursor-pointer hover:bg-surface-2/60", sel?.id === r.id ? "bg-primary/10" : "bg-surface/40")}>
                      <td className="px-3 py-2 font-mono text-xs text-ink-3">{r.rank}</td>
                      <td className="px-3 py-2"><div className="flex items-center gap-2 font-medium">{r.name} <TierBadge tier={r.tier} /></div><div className="text-[11px] text-ink-3">{STATUS_META[r.status]?.label}</div></td>
                      <td className="px-3 py-2"><CritDots value={r.criticality} /></td>
                      <td className="px-3 py-2"><RiskBadge category={r.risk_category} score={r.risk_score} /></td>
                      <td className="hidden px-3 py-2 text-xs text-ink-2 lg:table-cell">{r.factors[0]?.label} <span className="font-mono text-ink-3">+{r.factors[0]?.contribution.toFixed(1)}</span></td>
                      <td className="px-3 py-2"><ConfidenceBadge level={r.confidence_level} score={r.confidence_score} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        {sel ? (
          <div className="xl:sticky xl:top-20 xl:self-start">
            <Section title={`#${sel.rank} ${sel.name}`} description={sel.explanation} action={<Link href={`/suppliers/${sel.id}`}><Button size="sm" variant="cyan"><Fingerprint /> Passport</Button></Link>}>
              <div className="mb-3 rounded-lg border border-line-soft bg-surface-2/40 p-3 text-xs">
                <div className="font-semibold text-ink">{describeRisk(sel.risk_score, sel.risk_category).headline}</div>
                <p className="mt-1 text-ink-2">{describeRisk(sel.risk_score, sel.risk_category).summary}</p>
              </div>
              <div className="mb-4 flex flex-wrap gap-2"><StatusBadge status={sel.status} /><RiskBadge category={sel.risk_category} score={sel.risk_score} /><ConfidenceBadge level={sel.confidence_level} score={sel.confidence_score} /></div>
              <TechnicalDisclosure title="8-factor risk breakdown" summary="Points contribution by factor">
                <FactorBars factors={sel.factors} total={sel.risk_score} />
              </TechnicalDisclosure>
              <div className="mt-4 border-t border-line pt-3">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-3">Recommended next actions</div>
                <ol className="space-y-1.5 text-sm">{sel.recommended_actions.map((a, i) => <li key={i} className="flex gap-2"><span className="font-mono text-cyan">{i + 1}.</span>{a}</li>)}</ol>
              </div>
              <p className="mt-4 text-[10px] text-ink-3">{data.disclaimer}</p>
            </Section>
          </div>
        ) : null}
      </div>
    </div>
  );
}
