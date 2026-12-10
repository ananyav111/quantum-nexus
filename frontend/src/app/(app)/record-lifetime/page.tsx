"use client";

import * as React from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Hourglass, Info } from "lucide-react";
import { useApi } from "@/lib/api";
import { RISK_COLORS, fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Slider } from "@/components/ui/switch";
import { PlainCallout, TermTip } from "@/components/glossary-tip";
import { ChartTooltip, DemoBanner, ErrorState, Loading, PageHeader, Section, StatCard, TierBadge } from "@/components/qn";

interface LifeResp {
  z: number;
  scenario: string;
  scenarios: Record<string, { label: string; z_years: number }>;
  bands: Record<string, number>;
  urgency_counts: Record<string, number>;
  suppliers: { supplier_id: number; name: string; tier: number; criticality: number; data_sensitivity: string; x: number; y: number; z: number; margin: number; urgency: string; reason: string; hndl_assets: number; risk_score: number; inventory_known: boolean }[];
  hndl_assets: { supplier_id: number; supplier_name: string; asset_id: number; asset_name: string; algorithm: string; usage: string; x: number; y: number; z: number; margin: number; urgency: string; hndl_relevant: boolean; reason: string }[];
  hndl_asset_total: number;
  explanation: string;
}

export default function RecordLifetimePage() {
  const [scenario, setScenario] = React.useState("");
  const [custom, setCustom] = React.useState<number | null>(null);
  const [debounced, setDebounced] = React.useState<number | null>(null);
  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(custom), 300);
    return () => clearTimeout(t);
  }, [custom]);
  const qs = new URLSearchParams();
  if (scenario) qs.set("scenario", scenario);
  if (debounced !== null) qs.set("z", String(debounced));
  const { data, error, loading, reload } = useApi<LifeResp>(`/api/lifetime?${qs}`);
  const [onlyHndl, setOnlyHndl] = React.useState(true);

  if (loading && !data) return <Loading label="Evaluating Mosca's inequality" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  const chartRows = data.suppliers.filter((s) => s.urgency !== "low").slice(0, 16).map((s) => ({ name: s.name.length > 24 ? s.name.slice(0, 23) + "…" : s.name, X: s.x, Y: s.y, margin: s.margin }));
  const assets = data.hndl_assets.filter((a) => !onlyHndl || a.hndl_relevant);

  return (
    <div>
      <PageHeader kicker="Record lifetime" challenge="03" title="Harvest-Now-Decrypt-Later urgency" description="Mosca's inequality X + Y > Z — if migration time plus required confidentiality lifetime exceeds the time until a cryptographically relevant quantum computer (CRQC) may exist, data captured today is at risk." />
      <DemoBanner />
      <PlainCallout title="Why data lifespan matters today">
        Under <TermTip term="hndl" label="Harvest Now, Decrypt Later (HNDL)" />, encrypted data stolen today could be unlocked years from now when quantum computers mature. <TermTip term="record_lifetime" label="Mosca's X + Y > Z" /> flags long-lived records that need urgent upgrades even if the breach happens later.
      </PlainCallout>
      <div className="mb-5 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <div className="relative overflow-hidden rounded-[var(--radius-card)] border border-line bg-gradient-to-br from-surface to-primary/10 p-6">
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan">Mosca&apos;s inequality</div>
          <div className="mt-3 flex flex-wrap items-center gap-3 font-mono text-2xl">
            <span className="rounded-lg border border-primary/40 bg-primary/10 px-3 py-1 text-blue-300">X</span>+
            <span className="rounded-lg border border-pink-500/40 bg-pink-500/10 px-3 py-1 text-pink-300">Y</span>&gt;
            <span className="rounded-lg border border-cyan/40 bg-cyan/10 px-3 py-1 text-cyan">Z = {data.z}y</span>
          </div>
          <div className="mt-4 grid gap-2 text-xs text-ink-2 md:grid-cols-3">
            <div><b className="text-blue-300">X</b> — estimated migration time (supplier-specific)</div>
            <div><b className="text-pink-300">Y</b> — years the data/signature must stay protected</div>
            <div><b className="text-cyan">Z</b> — scenario years until a CRQC; uncertain, not a countdown</div>
          </div>
          <p className="mt-4 text-xs text-ink-3">{data.explanation}</p>
        </div>
        <Section title="Scenario assumptions" description="Z is a planning assumption — change it to test sensitivity">
          <div className="space-y-4">
            <Select className="w-full" value={debounced !== null ? "custom" : scenario || data.scenario} onChange={(e) => { if (e.target.value !== "custom") { setCustom(null); setScenario(e.target.value); } else setCustom(data.z); }} aria-label="Scenario">
              {Object.entries(data.scenarios).map(([k, v]) => <option key={k} value={k}>{v.label} — Z = {v.z_years}y</option>)}
              <option value="custom">Custom Z</option>
            </Select>
            <div>
              <div className="mb-1 flex justify-between text-xs text-ink-2"><span>Custom Z (years)</span><span className="font-mono text-ink">{custom ?? data.z}</span></div>
              <Slider min={2} max={25} step={1} value={[custom ?? data.z]} onValueChange={(v) => setCustom(v[0])} />
            </div>
            <div className="grid grid-cols-4 gap-2">
              {["critical", "high", "medium", "low"].map((k) => (
                <div key={k} className="rounded-lg border border-line p-2 text-center">
                  <div className="text-xl font-semibold tabular" style={{ color: RISK_COLORS[k] }}>{data.urgency_counts[k] ?? 0}</div>
                  <div className="text-[10px] uppercase text-ink-3">{k}</div>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-ink-3">Bands on margin (X+Y−Z): critical &gt; {data.bands.critical}y, high &gt; {data.bands.high}y, medium &gt; {data.bands.medium}y.</p>
          </div>
        </Section>
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="HNDL-urgent assets" value={data.hndl_asset_total} sub="critical/high margin, open vulnerability" accent="#EF4444" icon={Hourglass} />
        <StatCard label="Suppliers X+Y > Z" value={(data.urgency_counts.critical ?? 0) + (data.urgency_counts.high ?? 0)} accent="#F97316" />
        <StatCard label="Longest lifetime" value={`${Math.max(...data.suppliers.map((s) => s.y))}y`} sub={data.suppliers.reduce((a, b) => (b.y > a.y ? b : a)).name} accent="#EC4899" />
        <StatCard label="Unknown inventory" value={data.suppliers.filter((s) => !s.inventory_known).length} sub="estimated from declared lifetime" accent="#64748B" />
      </div>

      <Section className="mb-5" title="Migration time + lifetime vs. CRQC scenario" description="Top suppliers with elevated urgency; bars crossing the Z line need prioritised migration">
        <div style={{ height: Math.max(220, chartRows.length * 30 + 60) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartRows} layout="vertical" margin={{ top: 22, right: 24, left: 8, bottom: 4 }} barSize={14}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tickLine={false} axisLine={false} unit="y" />
              <YAxis type="category" dataKey="name" width={170} tickLine={false} axisLine={false} />
              <Tooltip content={<ChartTooltip formatter={(v) => `${v} years`} />} cursor={{ fill: "#172235" }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="X" name="X · migration time" stackId="a" fill="#3B82F6" stroke="#101827" strokeWidth={2} />
              <Bar dataKey="Y" name="Y · protection lifetime" stackId="a" fill="#EC4899" stroke="#101827" strokeWidth={2} radius={[0, 4, 4, 0]} />
              <ReferenceLine x={data.z} stroke="#22D3EE" strokeWidth={2} strokeDasharray="5 4" label={{ value: `Z = ${data.z}y (CRQC scenario)`, fill: "#22D3EE", fontSize: 11, position: "top", offset: 8 }} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Section>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="Supplier urgency" description="Sorted by Mosca margin">
          <div className="max-h-[520px] overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-surface text-left text-[10px] uppercase text-ink-3"><tr><th className="py-1.5">Supplier</th><th>X</th><th>Y</th><th>Margin</th><th>Urgency</th></tr></thead>
              <tbody className="divide-y divide-line-soft">
                {data.suppliers.slice(0, 80).map((s) => (
                  <tr key={s.supplier_id} title={s.reason}>
                    <td className="py-1.5"><Link href={`/suppliers/${s.supplier_id}`} className="hover:text-cyan">{s.name}</Link> <TierBadge tier={s.tier} />{!s.inventory_known ? <span className="ml-1 text-[10px] text-ink-3">(declared)</span> : null}</td>
                    <td className="font-mono">{s.x}</td><td className="font-mono">{s.y}</td>
                    <td className="font-mono" style={{ color: s.margin > 0 ? "#F87171" : "#94A3B8" }}>{s.margin > 0 ? "+" : ""}{s.margin}</td>
                    <td><Badge color={RISK_COLORS[s.urgency]}>{s.urgency}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
        <Section title="HNDL-sensitive assets" description="Open quantum-vulnerable assets with critical/high urgency" action={<label className="flex items-center gap-2 text-xs text-ink-2"><input type="checkbox" checked={onlyHndl} onChange={(e) => setOnlyHndl(e.target.checked)} /> Confidentiality only</label>}>
          <div className="max-h-[520px] space-y-1.5 overflow-y-auto pr-1">
            {assets.slice(0, 120).map((a) => (
              <div key={a.asset_id} className="rounded-lg border border-line bg-surface-2/40 p-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono">{a.asset_name}</span>
                  <Badge color={RISK_COLORS[a.urgency]}>{a.urgency} · {a.margin > 0 ? "+" : ""}{a.margin}y</Badge>
                </div>
                <div className="mt-0.5 text-ink-3"><Link href={`/suppliers/${a.supplier_id}`} className="hover:text-cyan">{a.supplier_name}</Link> · {a.algorithm} · {fmt.label(a.usage)} · {a.hndl_relevant ? "HNDL (confidentiality)" : "long-lived signature"}</div>
                <div className="mt-1 text-ink-2">{a.reason}</div>
              </div>
            ))}
            {!assets.length ? <div className="flex items-center gap-2 text-xs text-ink-3"><Info className="size-3.5" /> No assets above the threshold under this scenario.</div> : null}
          </div>
        </Section>
      </div>
    </div>
  );
}
