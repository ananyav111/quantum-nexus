"use client";

import * as React from "react";
import Link from "next/link";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, Cpu, FileDown, GitBranch, LoaderCircle, Play, Route, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import { cn, fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select } from "@/components/ui/input";
import { Slider } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ChartTooltip, DemoBanner, Empty, ErrorState, Loading, PageHeader, ScoreBar, Section, StatCard } from "@/components/qn";

interface Evalu { risk_exposure_months: number; deadline_misses: number; scheduled_cost: number; disruption_index: number; unscheduled_packages: number; residual_risk_pct: number; risk_reduced_by_month: Record<string, number>; curve: number[]; objective: number }
interface Plan {
  id: number; name: string; status: string; solver: string; solver_status: string; objective_value: number | null; total_estimated_cost: number; total_effort: number; residual_risk: number;
  scenario: Record<string, number | number[]>;
  comparison: { milp: Evalu; fcfs: Evalu; monthly: { month: number; capacity: number; milp_effort: number; fcfs_effort: number; milp_reduction_pct: number; fcfs_reduction_pct: number; freeze: boolean }[]; start_month: string };
  created_at: string;
  waves: { id: number; wave_number: number; start_date: string; end_date: string; capacity: number; used_effort: number; asset_count: number; dependencies: { package: string; depends_on: string[] }[]; estimated_cost: number; risk_reduction: number; status: string }[];
  tasks: { id: number; package_key: string; package_name: string; supplier_id: number; supplier_name: string; wave_number: number | null; period: number | null; fcfs_period: number | null; effort_hours: number; cost: number; risk_reduction: number; depends_on: string[]; deadline_period: number | null; asset_count: number; status: string }[];
  qpiai_opt: string; disclaimer: string;
}
interface Latest { plan: Plan | null; defaults: Record<string, number | number[]> }

const STATUS_COLOR: Record<string, string> = { planned: "#3B82F6", in_progress: "#F59E0B", completed: "#22D3EE", verified: "#22C55E", unscheduled: "#64748B" };

export default function UpgradePrioritiesPage() {
  const { me } = useMe();
  const { data, error, loading, reload } = useApi<Latest>("/api/migration/plans/latest");
  const [busy, setBusy] = React.useState(false);
  const [p, setP] = React.useState({ horizon_months: 18, monthly_capacity_hours: 2400, freeze: "12", alpha_residual_risk: 1, beta_cost: 0.00002, gamma_disruption: 0.4, delta_deadline: 6, hours_per_asset: 14, hourly_cost: 140, wave_length_months: 3 });
  const [taskFilter, setTaskFilter] = React.useState("");

  const generate = async () => {
    setBusy(true);
    try {
      const { freeze, ...rest } = p;
      const plan = await api.post<Plan>("/api/migration/plans", { ...rest, maintenance_freeze_months: freeze.split(",").map((x) => parseInt(x.trim())).filter((x) => !isNaN(x)), name: `Scenario — ${p.monthly_capacity_hours} h/month, ${p.horizon_months} months` });
      toast.success(`Plan generated: ${plan.solver_status}`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Optimisation failed");
    } finally {
      setBusy(false);
    }
  };
  const approve = async (id: number) => {
    try {
      await api.post(`/api/migration/plans/${id}/approve`);
      toast.success("Plan approved — scheduled assets marked planned");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Approval failed");
    }
  };
  const setTask = async (id: number, status: string) => {
    try {
      const r = await api.patch<{ note: string }>(`/api/migration/tasks/${id}`, { status });
      toast.success(r.note || "Task updated — readiness recalculated");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };

  if (loading && !data) return <Loading label="Loading migration plan" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  const plan = data.plan;
  const canApprove = me && ["platform_admin", "org_admin", "ciso", "cio"].includes(me.role);
  const start = plan ? new Date(plan.comparison.start_month) : new Date();
  const monthLabel = (m: number) => { const d = new Date(start); d.setMonth(d.getMonth() + m - 1); return d.toLocaleDateString("en-GB", { month: "short", year: "2-digit" }); };
  const curve = plan ? plan.comparison.milp.curve.map((v, i) => ({ month: i === 0 ? "Now" : monthLabel(i), optimised: v, fcfs: plan.comparison.fcfs.curve[i] })) : [];
  const horizon = plan ? (plan.scenario.horizon_months as number) : 18;
  const gantt = plan ? [...plan.tasks].filter((t) => !taskFilter || t.supplier_name.toLowerCase().includes(taskFilter.toLowerCase())).sort((a, b) => (a.period ?? 99) - (b.period ?? 99) || b.risk_reduction - a.risk_reduction) : [];

  return (
    <div>
      <PageHeader
        kicker="Upgrade priorities"
        challenge="06"
        title="Dependency-aware PQC migration planner"
        description="Mixed-integer optimisation schedules supplier migration packages to minimise accumulated residual risk, cost, disruption and deadline overruns — while respecting dependencies, capacity and change-freeze windows."
        actions={plan ? (
          <>
            <Button variant="secondary" onClick={() => download("/api/reports/migration_roadmap.csv")}><FileDown /> CSV</Button>
            <Button onClick={() => download("/api/reports/migration_roadmap.pdf")}><FileDown /> Roadmap PDF</Button>
          </>
        ) : null}
      />
      <DemoBanner />

      <div className="mb-5 grid gap-4 xl:grid-cols-[380px_1fr]">
        <Section title="Optimisation controls" description="Change capacity and assumptions, then re-optimise">
          <div className="space-y-4">
            <div>
              <div className="mb-1 flex justify-between text-xs text-ink-2"><span>Monthly engineering capacity</span><span className="font-mono text-ink">{fmt.num(p.monthly_capacity_hours)} h</span></div>
              <Slider min={600} max={6000} step={100} value={[p.monthly_capacity_hours]} onValueChange={(v) => setP({ ...p, monthly_capacity_hours: v[0] })} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Horizon (months)"><Input type="number" min={3} max={36} value={p.horizon_months} onChange={(e) => setP({ ...p, horizon_months: +e.target.value })} /></Field>
              <Field label="Wave length (months)"><Select className="w-full" value={p.wave_length_months} onChange={(e) => setP({ ...p, wave_length_months: +e.target.value })}>{[1, 2, 3, 4, 6].map((x) => <option key={x} value={x}>{x}</option>)}</Select></Field>
              <Field label="Change-freeze months" hint="Comma-separated month index"><Input value={p.freeze} onChange={(e) => setP({ ...p, freeze: e.target.value })} /></Field>
              <Field label="Hours per asset" hint="incl. testing & rollback"><Input type="number" min={1} value={p.hours_per_asset} onChange={(e) => setP({ ...p, hours_per_asset: +e.target.value })} /></Field>
              <Field label="α residual risk"><Input type="number" step={0.1} min={0} value={p.alpha_residual_risk} onChange={(e) => setP({ ...p, alpha_residual_risk: +e.target.value })} /></Field>
              <Field label="δ deadline penalty"><Input type="number" step={0.5} min={0} value={p.delta_deadline} onChange={(e) => setP({ ...p, delta_deadline: +e.target.value })} /></Field>
              <Field label="γ disruption"><Input type="number" step={0.1} min={0} value={p.gamma_disruption} onChange={(e) => setP({ ...p, gamma_disruption: +e.target.value })} /></Field>
              <Field label="Hourly cost (USD)"><Input type="number" min={1} value={p.hourly_cost} onChange={(e) => setP({ ...p, hourly_cost: +e.target.value })} /></Field>
            </div>
            <Button className="w-full" onClick={generate} disabled={busy}>{busy ? <LoaderCircle className="animate-spin" /> : <Play />} {busy ? "Optimising (HiGHS MILP)…" : "Generate optimised plan"}</Button>
            <div className="rounded-lg border border-line bg-surface-2/40 p-3 font-mono text-[11px] leading-relaxed text-ink-2">
              min Σ x[i,t]·(α·r·t + β·cost + γ·disruption + δ·r·late) + unscheduled penalty<br />
              s.t. Σₜ x[i,t] ≤ 1 · Σᵢ effort·x[i,t] ≤ capacityₜ · predecessor done before successor
            </div>
          </div>
        </Section>

        {plan ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface/70 p-4">
              <Cpu className="size-5 text-cyan" />
              <div className="flex-1">
                <div className="text-sm font-semibold">{plan.name}</div>
                <div className="text-xs text-ink-2">{plan.solver} · {plan.solver_status} · generated {fmt.datetime(plan.created_at)}</div>
              </div>
              <Badge color={plan.status === "approved" ? "#22C55E" : "#F59E0B"}>{plan.status}</Badge>
              {plan.status !== "approved" && canApprove ? <Button size="sm" onClick={() => approve(plan.id)}><ShieldCheck /> Approve plan</Button> : null}
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <StatCard label="Risk reduced by month 6" value={`${plan.comparison.milp.risk_reduced_by_month["6"] ?? "—"}%`} sub={`FCFS baseline ${plan.comparison.fcfs.risk_reduced_by_month["6"] ?? "—"}%`} accent="#22D3EE" />
              <StatCard label="Risk-exposure (risk × months)" value={fmt.num(plan.comparison.milp.risk_exposure_months)} sub={`FCFS ${fmt.num(plan.comparison.fcfs.risk_exposure_months)} · ${Math.round(100 * (1 - plan.comparison.milp.risk_exposure_months / plan.comparison.fcfs.risk_exposure_months))}% lower`} accent="#22C55E" />
              <StatCard label="Deadline misses" value={plan.comparison.milp.deadline_misses} sub={`FCFS ${plan.comparison.fcfs.deadline_misses}`} accent="#F59E0B" />
              <StatCard label="Scheduled effort / cost" value={`${fmt.num(plan.total_effort)} h`} sub={`${fmt.money(plan.total_estimated_cost)} · residual ${plan.residual_risk}%`} accent="#3B82F6" />
            </div>
            <Section title="Dependency-driven sequencing" description="Upstream providers (libraries, CAs, infrastructure) are scheduled before the suppliers that depend on them">
              <div className="space-y-1.5">
                {(() => {
                  const byKey = Object.fromEntries(plan.tasks.map((t) => [t.package_key, t]));
                  return plan.tasks
                    .filter((t) => t.period && t.depends_on.some((d) => byKey[d] && byKey[d].supplier_id !== t.supplier_id))
                    .sort((a, b) => b.risk_reduction - a.risk_reduction)
                    .slice(0, 6)
                    .map((t) => (
                      <div key={t.id} className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="font-medium">{t.package_name}</span>
                        <Badge color="#22D3EE">{monthLabel(t.period!)}</Badge>
                        <span className="text-ink-3">after</span>
                        {t.depends_on.filter((d) => byKey[d]).map((d) => (
                          <Badge key={d} color="#3B82F6">{byKey[d].supplier_name} · {byKey[d].period ? monthLabel(byKey[d].period!) : "unscheduled"}</Badge>
                        ))}
                      </div>
                    ));
                })()}
              </div>
            </Section>
          </div>
        ) : <Empty title="No plan yet">Generate the first optimised plan.</Empty>}
      </div>

      {plan ? (
        <Tabs defaultValue="compare">
          <TabsList>
            <TabsTrigger value="compare"><GitBranch /> Optimised vs FCFS</TabsTrigger>
            <TabsTrigger value="waves"><Route /> Migration waves</TabsTrigger>
            <TabsTrigger value="timeline">Timeline</TabsTrigger>
            <TabsTrigger value="tasks">Work packages ({plan.tasks.length})</TabsTrigger>
          </TabsList>
          <TabsContent value="compare">
            <div className="grid gap-4 xl:grid-cols-2">
              <Section title="Cumulative risk reduction" description="Share of total package risk removed by month">
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={curve} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="month" tickLine={false} axisLine={false} interval={2} />
                      <YAxis domain={[0, 100]} unit="%" tickLine={false} axisLine={false} />
                      <Tooltip content={<ChartTooltip formatter={(v) => `${v}%`} />} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line dataKey="optimised" name="Optimised (MILP)" stroke="#22D3EE" strokeWidth={2.5} dot={false} />
                      <Line dataKey="fcfs" name="FCFS baseline" stroke="#94A3B8" strokeWidth={2} strokeDasharray="5 4" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Section>
              <Section title="Capacity utilisation" description="Optimised engineering hours per month vs. available capacity (freeze months reduced)">
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={plan.comparison.monthly.map((m) => ({ ...m, label: monthLabel(m.month) }))} margin={{ top: 8, right: 12, left: -6, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" tickLine={false} axisLine={false} interval={2} />
                      <YAxis tickLine={false} axisLine={false} />
                      <Tooltip content={<ChartTooltip formatter={(v) => `${fmt.num(Number(v))} h`} />} cursor={{ fill: "#172235" }} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="milp_effort" name="Scheduled effort" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                      <Line dataKey="capacity" name="Capacity" stroke="#F59E0B" strokeWidth={2} dot={false} type="stepAfter" />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </Section>
            </div>
            <div className="mt-4 overflow-hidden rounded-xl border border-line">
              <table className="w-full text-sm">
                <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr><th className="px-4 py-2">Metric</th><th className="px-4 py-2">Optimised (MILP)</th><th className="px-4 py-2">FCFS baseline</th></tr></thead>
                <tbody className="divide-y divide-line-soft">
                  {([["Risk-exposure (risk × months)", "risk_exposure_months"], ["Deadline misses", "deadline_misses"], ["Disruption index", "disruption_index"], ["Unscheduled packages", "unscheduled_packages"], ["Residual risk at horizon (%)", "residual_risk_pct"], ["Scheduled cost (USD)", "scheduled_cost"]] as const).map(([l, k]) => (
                    <tr key={k} className="bg-surface/40"><td className="px-4 py-2 text-ink-2">{l}</td><td className="px-4 py-2 font-mono">{fmt.num(plan.comparison.milp[k], 1)}</td><td className="px-4 py-2 font-mono text-ink-2">{fmt.num(plan.comparison.fcfs[k], 1)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[11px] text-ink-3">{plan.disclaimer} {plan.qpiai_opt}</p>
          </TabsContent>
          <TabsContent value="waves">
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {plan.waves.map((w) => (
                <div key={w.id} className="rounded-xl border border-line bg-surface/70 p-4">
                  <div className="flex items-center justify-between"><div className="text-sm font-semibold">Wave {w.wave_number}</div><Badge color="#3B82F6">{w.status}</Badge></div>
                  <div className="text-xs text-ink-2">{fmt.date(w.start_date)} → {fmt.date(w.end_date)}</div>
                  <div className="mt-3 mb-1 flex justify-between text-xs"><span className="text-ink-2">Effort / capacity</span><span className="font-mono">{fmt.num(w.used_effort)} / {fmt.num(w.capacity)} h</span></div>
                  <ScoreBar value={w.used_effort} max={w.capacity || 1} color="#3B82F6" />
                  <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
                    <div><div className="font-mono">{w.asset_count}</div><div className="text-ink-3">assets</div></div>
                    <div><div className="font-mono">{fmt.money(w.estimated_cost)}</div><div className="text-ink-3">cost</div></div>
                    <div><div className="font-mono">{w.risk_reduction.toFixed(0)}</div><div className="text-ink-3">risk removed</div></div>
                  </div>
                  {w.dependencies.length ? <div className="mt-3 text-[11px] text-ink-3">{w.dependencies.length} package(s) wait on predecessors</div> : null}
                </div>
              ))}
            </div>
          </TabsContent>
          <TabsContent value="timeline">
            <div className="mb-2 flex items-center gap-3"><Input className="max-w-xs" placeholder="Filter by supplier…" value={taskFilter} onChange={(e) => setTaskFilter(e.target.value)} /><span className="text-xs text-ink-3">■ optimised month · ○ FCFS month · ▏deadline</span></div>
            <div className="overflow-x-auto rounded-xl border border-line bg-surface/60">
              <div className="min-w-[1100px]">
                <div className="grid border-b border-line text-[10px] uppercase text-ink-3" style={{ gridTemplateColumns: `300px repeat(${horizon}, 1fr)` }}>
                  <div className="px-3 py-2">Package</div>
                  {Array.from({ length: horizon }, (_, i) => <div key={i} className={cn("py-2 text-center", plan.comparison.monthly[i]?.freeze && "bg-warning/10 text-warning")}>{monthLabel(i + 1)}</div>)}
                </div>
                {gantt.slice(0, 80).map((t) => (
                  <div key={t.id} className="grid items-center border-b border-line-soft text-xs hover:bg-surface-2/40" style={{ gridTemplateColumns: `300px repeat(${horizon}, 1fr)` }}>
                    <div className="truncate px-3 py-1.5" title={t.package_name}><Link href={`/suppliers/${t.supplier_id}`} className="hover:text-cyan">{t.package_name}</Link></div>
                    {Array.from({ length: horizon }, (_, i) => (
                      <div key={i} className="relative flex h-7 items-center justify-center">
                        {t.deadline_period === i + 1 ? <span className="absolute right-0 h-full w-0.5 bg-critical/70" /> : null}
                        {t.period === i + 1 ? <span className="h-4 w-[85%] rounded" style={{ backgroundColor: STATUS_COLOR[t.status] ?? "#3B82F6" }} title={`${t.effort_hours} h · risk ${t.risk_reduction}`} /> : t.fcfs_period === i + 1 ? <span className="size-2.5 rounded-full border border-ink-3" /> : null}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          </TabsContent>
          <TabsContent value="tasks">
            <div className="overflow-x-auto rounded-xl border border-line">
              <table className="w-full min-w-[1000px] text-xs">
                <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr>{["Month", "Package", "Assets", "Effort", "Cost", "Risk removed", "Depends on", "Deadline", "Status"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-line-soft">
                  {gantt.map((t) => (
                    <tr key={t.id} className="bg-surface/40">
                      <td className="px-3 py-2 font-mono">{t.period ? monthLabel(t.period) : "—"}</td>
                      <td className="px-3 py-2"><Link href={`/suppliers/${t.supplier_id}`} className="hover:text-cyan">{t.package_name}</Link><div className="font-mono text-[10px] text-ink-3">{t.package_key}</div></td>
                      <td className="px-3 py-2 font-mono">{t.asset_count}</td>
                      <td className="px-3 py-2 font-mono">{fmt.num(t.effort_hours)} h</td>
                      <td className="px-3 py-2 font-mono">{fmt.money(t.cost)}</td>
                      <td className="px-3 py-2 font-mono">{t.risk_reduction.toFixed(1)}</td>
                      <td className="max-w-[180px] truncate px-3 py-2 font-mono text-[10px] text-ink-3" title={t.depends_on.join(", ")}>{t.depends_on.join(", ") || "—"}</td>
                      <td className="px-3 py-2">{t.deadline_period ? <span className={cn("font-mono", t.period && t.period > t.deadline_period ? "text-critical" : "")}>{monthLabel(t.deadline_period)}</span> : "—"}</td>
                      <td className="px-3 py-2">
                        {t.status === "unscheduled" ? <Badge color="#64748B">unscheduled</Badge> : (
                          <Select className="h-7 text-xs" value={t.status} onChange={(e) => setTask(t.id, e.target.value)} aria-label="Task status">
                            {["planned", "in_progress", "completed", "verified"].map((s) => <option key={s} value={s}>{fmt.label(s)}</option>)}
                          </Select>
                        )}
                        {t.status === "verified" ? <CheckCircle2 className="ml-1 inline size-3.5 text-verified" /> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </TabsContent>
        </Tabs>
      ) : null}
    </div>
  );
}
