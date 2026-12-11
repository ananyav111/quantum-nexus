"use client";

import * as React from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Bookmark, Cpu, DollarSign, LoaderCircle, Scale, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { BudgetScenarioRow, BudgetSimulateResponse } from "@/lib/types";
import { cn, fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ChartTooltip, DemoBanner, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

interface PresetsResp {
  presets: Record<string, { label: string; description: string; overrides: Record<string, number> }>;
  default_assumptions: Record<string, number | string>;
  cost_categories: { key: string; label: string }[];
}

const INPUT_LABELS: [string, string][] = [
  ["total_budget", "Total Available Budget"],
  ["applications_in_scope", "Applications in Scope"],
  ["assets_in_scope", "Cryptographic Assets in Scope"],
  ["suppliers_in_scope", "Suppliers in Scope"],
  ["cost_per_asset_assessment", "Asset Assessment Cost / Asset"],
  ["engineering_hourly_rate", "Engineering Hourly Rate"],
  ["engineering_hours_per_asset", "Engineering Hours / Asset"],
  ["cost_per_application_base", "Base Engineering Cost / Application"],
  ["software_upgrade_per_asset", "Software Upgrade / Asset"],
  ["hardware_upgrade_total", "Hardware & HSM Upgrades (Total)"],
  ["supplier_migration_cost_per_supplier", "Supplier Migration Cost / Supplier"],
  ["testing_validation_per_asset", "Testing & Validation / Asset"],
  ["infrastructure_changes_total", "Infrastructure Changes (Total)"],
  ["security_audits_total", "Security Audits & Sign-Off (Total)"],
  ["training_total", "Team Training & Readiness (Total)"],
  ["ongoing_maintenance_annual", "Ongoing Maintenance / Year"],
  ["contingency_pct", "Contingency Buffer (%)"],
  ["migration_duration_months", "Migration Duration (Months)"],
];

export default function BudgetSimulatorPage() {
  const presetsApi = useApi<PresetsResp>("/api/copilot/budget/presets");
  const savedApi = useApi<BudgetScenarioRow[]>("/api/copilot/budget/scenarios");

  const [scenarioType, setScenarioType] = React.useState<"conservative" | "standard" | "accelerated" | "custom">("standard");
  const [editedAssumptions, setAssumptions] = React.useState<Record<string, number | string> | null>(null);
  const assumptions = editedAssumptions ?? presetsApi.data?.default_assumptions ?? null;
  const [sim, setSim] = React.useState<BudgetSimulateResponse | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [saveName, setSaveName] = React.useState("");
  const [compareIds, setCompareIds] = React.useState<number[]>([]);

  React.useEffect(() => {
    if (!assumptions) return;
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const res = await api.post<BudgetSimulateResponse>("/api/copilot/budget/simulate", {
          scenario_type: scenarioType,
          assumptions,
        });
        setSim(res);
      } catch {
        // handled cleanly
      } finally {
        setBusy(false);
      }
    }, 180);
    return () => clearTimeout(t);
  }, [assumptions, scenarioType]);

  const applyPreset = (type: "conservative" | "standard" | "accelerated" | "custom") => {
    setScenarioType(type);
    if (!presetsApi.data) return;
    const ov = presetsApi.data.presets[type]?.overrides ?? {};
    setAssumptions({ ...presetsApi.data.default_assumptions, ...ov });
  };

  const saveScenario = async () => {
    if (!assumptions || !saveName.trim()) return toast.error("Enter a name to save this budget scenario.");
    try {
      await api.post("/api/copilot/budget/scenarios", {
        name: saveName.trim(),
        scenario_type: scenarioType,
        assumptions,
      });
      toast.success("Budget scenario saved");
      setSaveName("");
      savedApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save scenario (requires CISO/CIO/Finance permission)");
    }
  };

  const removeScenario = async (id: number) => {
    try {
      await api.del(`/api/copilot/budget/scenarios/${id}`);
      setCompareIds((p) => p.filter((x) => x !== id));
      savedApi.reload();
      toast.success("Budget scenario deleted");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed");
    }
  };

  if (presetsApi.loading && !presetsApi.data) return <Loading label="Loading PQC Migration Budget Simulator" />;
  if (presetsApi.error || !presetsApi.data) return <ErrorState error={presetsApi.error ?? "Unavailable"} retry={presetsApi.reload} />;

  const cur = String(sim?.currency ?? assumptions?.currency ?? "USD");
  const catData = (presetsApi.data.cost_categories ?? []).map((c) => ({
    name: c.label.split("&")[0].trim(),
    cost: sim?.categories[c.key] ?? 0,
  }));

  const selectedCompare = (savedApi.data ?? []).filter((s) => compareIds.includes(s.id));
  const minCompareCost = selectedCompare.length ? Math.min(...selectedCompare.map((s) => s.total_cost)) : 0;

  return (
    <div>
      <PageHeader
        kicker="Phase 7 · Feature #25"
        title="PQC Migration Budget Simulator"
        description="Model Conservative, Standard, Accelerated, and Custom PQC transition budgets across all 10 cost categories. Figures are editable financial estimates — never vendor quotes."
        actions={
          <Link href="/copilot">
            <Button size="sm" variant="cyan"><Cpu /> Open HiGHS Copilot</Button>
          </Link>
        }
      />
      <DemoBanner />

      <div className="mb-4 flex flex-wrap gap-2">
        {(["conservative", "standard", "accelerated", "custom"] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => applyPreset(t)}
            className={cn(
              "rounded-xl border px-3.5 py-2 text-left text-xs transition-colors",
              scenarioType === t ? "border-cyan/60 bg-cyan/15 text-cyan" : "border-line bg-surface/80 text-ink-2 hover:text-ink"
            )}
          >
            <div className="font-semibold">{presetsApi.data?.presets[t]?.label ?? fmt.label(t)}</div>
            <div className="text-[11px] opacity-80">{presetsApi.data?.presets[t]?.description}</div>
          </button>
        ))}
      </div>

      {sim ? (
        <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatCard
            label="Estimated Total Cost"
            value={fmt.money(sim.total_estimated_cost, cur)}
            sub={`Includes ${fmt.money(sim.contingency, cur)} contingency`}
            icon={DollarSign}
            accent="#22D3EE"
          />
          <StatCard
            label="Budget Utilisation"
            value={`${sim.budget_utilisation_pct}%`}
            sub={sim.cost_overrun > 0 ? `Overrun: ${fmt.money(sim.cost_overrun, cur)}` : `Remaining: ${fmt.money(sim.remaining_budget, cur)}`}
            accent={sim.cost_overrun > 0 ? "#EF4444" : "#22C55E"}
          />
          <StatCard
            label="Unit Cost Efficiency"
            value={fmt.money(sim.cost_per_asset, cur)}
            sub={`${fmt.money(sim.cost_per_application, cur)} / application`}
            accent="#3B82F6"
          />
          <StatCard
            label="Estimated Rollout Window"
            value={`${sim.estimated_completion_months} months`}
            sub={busy ? "Recalculating…" : "Live scenario model"}
            accent="#A855F7"
          />
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,390px)_minmax(0,1fr)]">
        <Section title="Editable Cost Assumptions" description="Customise any assumption to match internal quotes">
          <div className="max-h-[540px] space-y-2.5 overflow-y-auto pr-1 text-xs">
            {INPUT_LABELS.map(([key, label]) => (
              <div key={key} className="flex items-center justify-between gap-2">
                <span className="text-ink-2">{label}</span>
                <Input
                  type="number"
                  min={0}
                  className="h-8 w-32 text-right font-mono text-xs"
                  value={assumptions?.[key] ?? 0}
                  onChange={(e) => {
                    setScenarioType("custom");
                    setAssumptions((prev) => ({ ...(prev ?? presetsApi.data?.default_assumptions ?? {}), [key]: Number(e.target.value) }));
                  }}
                />
              </div>
            ))}
          </div>
          <div className="mt-3 flex gap-2 border-t border-line-soft pt-3">
            <Input
              placeholder="Scenario name to save…"
              value={saveName}
              onChange={(e) => setSaveName(e.target.value)}
              className="h-8 text-xs"
            />
            <Button size="sm" variant="cyan" onClick={saveScenario} disabled={!saveName.trim()}>
              {busy ? <LoaderCircle className="animate-spin" /> : <Bookmark />} Save
            </Button>
          </div>
        </Section>

        <div className="space-y-4">
          {sim ? (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                <Section title="Cost Distribution (10 Categories)" description="Editable planning estimates, not vendor quotes">
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={catData} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={50} />
                        <YAxis tick={{ fontSize: 10 }} />
                        <Tooltip content={<ChartTooltip formatter={(v) => fmt.money(Number(v), cur)} />} />
                        <Bar dataKey="cost" name="Est. Cost" fill="#22D3EE" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Section>

                <Section title="Cumulative Spend vs Risk Reduction" description={`${sim.estimated_completion_months}-month projected expenditure curve`}>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={sim.monthly_trajectory} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="month" tickFormatter={(m) => `M${m}`} />
                        <YAxis yAxisId="left" />
                        <YAxis yAxisId="right" orientation="right" domain={[0, 100]} />
                        <Tooltip content={<ChartTooltip />} />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line yAxisId="left" dataKey="cumulative_spend" name="Cumulative Spend" stroke="#3B82F6" strokeWidth={2.5} dot={false} />
                        <Line yAxisId="right" dataKey="estimated_risk_reduction_pct" name="Risk Reduced %" stroke="#22C55E" strokeWidth={2.5} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Section>
              </div>

              <Section title="Saved Budget Scenarios & Side-by-Side Comparison" description="Select two or more saved scenarios to compare potential savings">
                {!savedApi.data?.length ? (
                  <p className="text-xs text-ink-3">No saved budget scenarios yet. Customise assumptions on the left and click Save.</p>
                ) : (
                  <div className="space-y-3">
                    <div className="grid gap-2 md:grid-cols-2">
                      {savedApi.data.map((scn) => {
                        const picked = compareIds.includes(scn.id);
                        return (
                          <div key={scn.id} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-surface-2/40 p-3 text-xs">
                            <div className="min-w-0">
                              <div className="truncate font-semibold text-ink">{scn.name}</div>
                              <div className="mt-0.5 font-mono text-[11px] text-ink-2">
                                {fmt.money(scn.total_cost, scn.currency)} · {scn.budget_utilisation_pct}% of budget
                              </div>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <Button
                                size="sm"
                                variant={picked ? "cyan" : "secondary"}
                                onClick={() => setCompareIds((p) => (p.includes(scn.id) ? p.filter((x) => x !== scn.id) : [...p, scn.id]))}
                              >
                                <Scale className="size-3.5" /> {picked ? "Selected" : "Compare"}
                              </Button>
                              <button type="button" onClick={() => removeScenario(scn.id)} aria-label="Delete budget scenario" className="p-1.5 text-ink-3 hover:text-critical">
                                <Trash2 className="size-3.5" />
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {selectedCompare.length >= 2 ? (
                      <div className="rounded-xl border border-cyan/35 bg-cyan/5 p-3 text-xs">
                        <div className="mb-2 font-semibold text-cyan">Side-by-Side Scenario Comparison</div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-xs">
                            <thead className="text-left text-[10px] uppercase text-ink-3">
                              <tr>
                                <th className="py-1.5">Scenario</th>
                                <th>Type</th>
                                <th className="text-right">Total Cost</th>
                                <th className="text-right">Utilisation</th>
                                <th className="text-right">Delta vs Lowest</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-line-soft">
                              {selectedCompare.map((s) => (
                                <tr key={s.id}>
                                  <td className="py-1.5 font-medium text-ink">{s.name}</td>
                                  <td><Badge color="#22D3EE">{fmt.label(s.scenario_type)}</Badge></td>
                                  <td className="text-right font-mono">{fmt.money(s.total_cost, s.currency)}</td>
                                  <td className="text-right font-mono">{s.budget_utilisation_pct}%</td>
                                  <td className="text-right font-mono text-warning">
                                    {s.total_cost <= minCompareCost + 0.01 ? "Lowest Cost" : `+${fmt.money(s.total_cost - minCompareCost, s.currency)}`}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : null}
                  </div>
                )}
              </Section>
              <p className="text-[11px] text-ink-3">{sim.estimate_disclaimer}</p>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
