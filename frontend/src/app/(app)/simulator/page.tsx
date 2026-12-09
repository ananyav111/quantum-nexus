"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, FlaskConical, LoaderCircle, Play, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { SupplierRow } from "@/lib/types";
import { RISK_COLORS, cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/input";
import { ChartTooltip, DemoBanner, Empty, Loading, PageHeader, Section } from "@/components/qn";

interface Summary {
  avg_risk: number; risk_distribution: Record<string, number>; open_vulnerable_assets: number; critical_downstream_services: number; avg_confidence: number;
  migration: { risk_reduced_by_month: Record<string, number>; deadline_misses: number; unscheduled_packages: number; residual_risk_pct: number; total_effort: number; curve: number[] };
  financial: Record<string, number>;
  focus: { risk_score: number; risk_category: string; blast_radius: number; affected_services: string[]; status: string; confidence: number } | null;
}
interface SimResp { notes: string[]; baseline: Summary; simulated: Summary; supplier_deltas: { supplier_id: number; name: string; baseline: number; simulated: number; delta: number; baseline_category: string; simulated_category: string }[]; disrupted_services: string[]; disclaimer: string }
type Change = { type: string; supplier_id?: number; delay_months?: number; percent?: number; years?: number; algorithm?: string };
const NEEDS_SUPPLIER = new Set(["supplier_misses_deadline", "supplier_unavailable", "shared_dependency_vulnerable", "cloud_compat_failure", "new_vulnerability", "evidence_expires"]);

export default function SimulatorPage() {
  const sp = useSearchParams();
  const { data: scenarios } = useApi<Record<string, string>>("/api/whatif/scenarios");
  const { data: sups } = useApi<{ items: SupplierRow[] }>("/api/suppliers?sort=risk_score&order=desc");
  const [changes, setChanges] = React.useState<Change[]>(() => {
    const t = sp.get("type");
    return t ? [{ type: t, supplier_id: sp.get("supplier_id") ? +sp.get("supplier_id")! : undefined, delay_months: 6 }] : [{ type: "supplier_misses_deadline", delay_months: 6 }];
  });
  const [res, setRes] = React.useState<SimResp | null>(null);
  const [busy, setBusy] = React.useState(false);

  const defaultSupplier = sups?.items.find((s) => s.name === "SecureID Systems")?.id ?? sups?.items[0]?.id;

  const presets: { label: string; changes: (find: (n: string) => number) => Change[] }[] = [
    { label: "PaymentCore misses its deadline", changes: (f) => [{ type: "supplier_misses_deadline", supplier_id: f("PaymentCore Services"), delay_months: 9 }] },
    { label: "CryptoLib shared library vulnerable", changes: (f) => [{ type: "shared_dependency_vulnerable", supplier_id: f("CryptoLib Solutions"), algorithm: "RSA" }] },
    { label: "CloudSphere fails hybrid TLS test", changes: (f) => [{ type: "cloud_compat_failure", supplier_id: f("CloudSphere Technologies") }] },
    { label: "Capacity −40% & costs +25%", changes: () => [{ type: "capacity_reduced", percent: 40 }, { type: "cost_increase", percent: 25 }] },
    { label: "CRQC 3 years earlier", changes: () => [{ type: "crqc_earlier", years: 3 }] },
  ];
  const ready = !!sups;
  const find = (n: string) => sups?.items.find((s) => s.name === n)?.id ?? sups?.items[0]?.id;

  const run = async () => {
    setBusy(true);
    try {
      const filled = changes.map((c) => (NEEDS_SUPPLIER.has(c.type) && !c.supplier_id ? { ...c, supplier_id: defaultSupplier } : c));
      setRes(await api.post<SimResp>("/api/whatif/run", { changes: filled }));
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Simulation failed");
    } finally {
      setBusy(false);
    }
  };
  const upd = (i: number, patch: Partial<Change>) => setChanges((cs) => cs.map((c, j) => (j === i ? { ...c, ...patch } : c)));

  return (
    <div>
      <PageHeader kicker="What-if simulator" title="Ecosystem what-if simulator" description="Simulate supplier failures, missed deadlines, new vulnerabilities, capacity cuts and cost increases. The same engines re-run on a copy of the ecosystem — nothing is saved." />
      <DemoBanner />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Section title="Scenario builder" description="Combine up to six changes">
          <div className="mb-4 flex flex-wrap gap-1.5">
            {presets.map((p) => <button key={p.label} disabled={!ready} onClick={() => { setChanges(p.changes(find as (n: string) => number)); setRes(null); }} className="rounded-full border border-line px-2.5 py-1 text-[11px] text-ink-2 hover:border-cyan/50 hover:text-ink disabled:opacity-40">{p.label}</button>)}
          </div>
          <div className="space-y-3">
            {changes.map((c, i) => (
              <div key={i} className="space-y-2 rounded-xl border border-line bg-surface-2/40 p-3">
                <div className="flex min-w-0 gap-2">
                  <Select className="w-full min-w-0 flex-1" value={c.type} onChange={(e) => upd(i, { type: e.target.value })} aria-label="Scenario type">
                    {Object.entries(scenarios ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </Select>
                  <Button size="icon" variant="ghost" onClick={() => setChanges((cs) => cs.filter((_, j) => j !== i))} disabled={changes.length === 1} aria-label="Remove"><Trash2 /></Button>
                </div>
                {NEEDS_SUPPLIER.has(c.type) ? (
                  <Select className="w-full min-w-0" value={c.supplier_id ?? defaultSupplier ?? ""} onChange={(e) => upd(i, { supplier_id: +e.target.value })} aria-label="Supplier">
                    {(sups?.items ?? []).map((s) => <option key={s.id} value={s.id}>{s.name} (T{s.tier}, risk {s.risk_score.toFixed(0)})</option>)}
                  </Select>
                ) : null}
                {c.type === "supplier_misses_deadline" ? <label className="flex items-center gap-2 text-xs text-ink-2">Delay (months) <Input type="number" min={1} max={36} className="h-8 w-20" value={c.delay_months ?? 6} onChange={(e) => upd(i, { delay_months: +e.target.value })} /></label> : null}
                {c.type === "capacity_reduced" || c.type === "cost_increase" ? <label className="flex items-center gap-2 text-xs text-ink-2">Percent <Input type="number" min={1} max={90} className="h-8 w-20" value={c.percent ?? 30} onChange={(e) => upd(i, { percent: +e.target.value })} /></label> : null}
                {c.type === "crqc_earlier" ? <label className="flex items-center gap-2 text-xs text-ink-2">Years earlier <Input type="number" min={1} max={8} className="h-8 w-20" value={c.years ?? 3} onChange={(e) => upd(i, { years: +e.target.value })} /></label> : null}
              </div>
            ))}
          </div>
          <div className="mt-3 flex gap-2">
            <Button variant="secondary" onClick={() => setChanges((cs) => [...cs, { type: "capacity_reduced", percent: 30 }])} disabled={changes.length >= 6}><Plus /> Add change</Button>
            <Button className="flex-1" onClick={run} disabled={busy || !ready}>{busy || !ready ? <LoaderCircle className="animate-spin" /> : <Play />} {!ready ? "Loading suppliers…" : busy ? "Simulating (re-optimising plan)…" : "Run simulation"}</Button>
          </div>
        </Section>

        <div>
          {!res ? (busy ? <Loading label="Re-scoring ecosystem and re-optimising migration" /> : <Empty title="Configure a scenario and run the simulation"><FlaskConical className="mx-auto mb-1 size-5 text-cyan" />Baseline vs. simulated risk, blast radius, affected services, migration timeline and financial exposure will appear here.</Empty>) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-cyan/30 bg-cyan/5 p-4 text-sm">
                {res.notes.map((n) => <p key={n}>• {n}</p>)}
                <p className="mt-2 text-[11px] text-ink-3">{res.disclaimer}</p>
              </div>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Delta label="Average risk" a={res.baseline.avg_risk} b={res.simulated.avg_risk} digits={1} badUp />
                <Delta label="Critical suppliers" a={res.baseline.risk_distribution.critical} b={res.simulated.risk_distribution.critical} badUp />
                <Delta label="Open vulnerable assets" a={res.baseline.open_vulnerable_assets} b={res.simulated.open_vulnerable_assets} badUp />
                <Delta label="Critical services affected" a={res.baseline.critical_downstream_services} b={res.simulated.critical_downstream_services} badUp />
                <Delta label="Risk reduced by month 6 (%)" a={res.baseline.migration.risk_reduced_by_month["6"]} b={res.simulated.migration.risk_reduced_by_month["6"]} digits={1} />
                <Delta label="Deadline misses" a={res.baseline.migration.deadline_misses} b={res.simulated.migration.deadline_misses} badUp />
                <Delta label="Residual risk at horizon (%)" a={res.baseline.migration.residual_risk_pct} b={res.simulated.migration.residual_risk_pct} digits={1} badUp />
                <Delta label="Planned-scenario exposure" a={res.baseline.financial.planned} b={res.simulated.financial.planned} money badUp />
              </div>
              {res.simulated.focus && res.baseline.focus ? (
                <Section title="Focus supplier" description="Risk, blast radius and affected services">
                  <div className="grid gap-3 md:grid-cols-3">
                    <Delta label="Risk score" a={res.baseline.focus.risk_score} b={res.simulated.focus.risk_score} digits={1} badUp />
                    <Delta label="Blast radius" a={res.baseline.focus.blast_radius} b={res.simulated.focus.blast_radius} digits={1} badUp />
                    <Delta label="Evidence confidence" a={res.baseline.focus.confidence} b={res.simulated.focus.confidence} digits={0} />
                  </div>
                  <div className="mt-3 text-xs text-ink-2">Affected services: {res.simulated.focus.affected_services.join(", ") || "—"}</div>
                </Section>
              ) : null}
              {res.disrupted_services.length ? (
                <div className="rounded-xl border border-critical/30 bg-critical/5 p-4 text-sm"><b className="text-critical">Services losing a provider:</b> {res.disrupted_services.join(", ")}</div>
              ) : null}
              <div className="grid gap-4 xl:grid-cols-2">
                <Section title="Migration timeline impact" description="Cumulative risk reduction — baseline vs simulated (re-optimised)">
                  <div className="h-60">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={res.baseline.migration.curve.map((v, i) => ({ m: `M${i}`, baseline: v, simulated: res.simulated.migration.curve[i] }))} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="m" tickLine={false} axisLine={false} interval={2} />
                        <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                        <Tooltip content={<ChartTooltip formatter={(v) => `${v}%`} />} />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line dataKey="baseline" name="Baseline" stroke="#94A3B8" strokeDasharray="5 4" strokeWidth={2} dot={false} />
                        <Line dataKey="simulated" name="Simulated" stroke="#EC4899" strokeWidth={2.5} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Section>
                <Section title="Financial exposure by scenario">
                  <table className="w-full text-sm">
                    <thead className="text-left text-[10px] uppercase text-ink-3"><tr><th className="py-1">Scenario</th><th className="text-right">Baseline</th><th className="text-right">Simulated</th></tr></thead>
                    <tbody className="divide-y divide-line-soft">
                      {Object.keys(res.baseline.financial).map((k) => <tr key={k}><td className="py-1.5">{fmt.label(k)}</td><td className="text-right font-mono">{fmt.money(res.baseline.financial[k])}</td><td className="text-right font-mono">{fmt.money(res.simulated.financial[k])}</td></tr>)}
                    </tbody>
                  </table>
                </Section>
              </div>
              <Section title="Suppliers whose risk changes" description={`${res.supplier_deltas.length} supplier(s) with |Δ| ≥ 0.5`}>
                <div className="max-h-72 space-y-1 overflow-y-auto">
                  {res.supplier_deltas.map((d) => (
                    <Link key={d.supplier_id} href={`/suppliers/${d.supplier_id}`} className="flex items-center gap-3 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                      <span className="flex-1">{d.name}</span>
                      <Badge color={RISK_COLORS[d.baseline_category]}>{d.baseline.toFixed(1)}</Badge><ArrowRight className="size-3 text-ink-3" /><Badge color={RISK_COLORS[d.simulated_category]}>{d.simulated.toFixed(1)}</Badge>
                      <span className={cn("w-14 text-right font-mono text-xs", d.delta > 0 ? "text-critical" : "text-verified")}>{d.delta > 0 ? "+" : ""}{d.delta}</span>
                    </Link>
                  ))}
                  {!res.supplier_deltas.length ? <span className="text-xs text-ink-3">No supplier risk scores changed materially.</span> : null}
                </div>
              </Section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Delta({ label, a, b, digits = 0, money, badUp }: { label: string; a?: number; b?: number; digits?: number; money?: boolean; badUp?: boolean }) {
  const av = a ?? 0, bv = b ?? 0;
  const d = bv - av;
  const worse = badUp ? d > 0 : d < 0;
  const f = (v: number) => (money ? fmt.money(v) : fmt.num(v, digits));
  return (
    <div className="rounded-xl border border-line bg-surface/70 p-3">
      <div className="text-[10px] uppercase tracking-wider text-ink-3">{label}</div>
      <div className="mt-1 flex items-baseline gap-2"><span className="text-sm text-ink-3 line-through decoration-ink-3/40">{f(av)}</span><span className="text-xl font-semibold tabular">{f(bv)}</span></div>
      <div className={cn("text-xs font-mono", Math.abs(d) < 1e-9 ? "text-ink-3" : worse ? "text-critical" : "text-verified")}>{Math.abs(d) < 1e-9 ? "no change" : `${d > 0 ? "+" : ""}${money ? fmt.money(d) : d.toFixed(digits)}`}</div>
    </div>
  );
}
