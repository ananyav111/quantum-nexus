"use client";

import * as React from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FileDown, Info, RotateCcw, Save } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import { CATEGORICAL, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ChartTooltip, DemoBanner, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

type Scen = { label: string; engineering_multiplier: number; technology_multiplier: number; coordination_multiplier: number; downtime_multiplier: number; incident_probability: number; deadline_penalty: number };
interface Assumptions { currency: string; supplier_count: number; asset_count: number; suppliers_in_scope: number; engineering_hours_per_asset: number; engineering_hourly_cost: number; technology_upgrade_cost_per_supplier: number; testing_cost_per_asset: number; deployment_cost_per_asset: number; assessment_hours_per_supplier: number; assessment_hourly_cost: number; supplier_coordination_cost_per_supplier: number; downtime_hours_planned: number; downtime_cost_per_hour: number; incident_scenario_cost: number; scenarios: Record<string, Scen> }
interface FinResp {
  assumptions: Assumptions;
  scenarios: Record<string, { label: string; migration_cost: number; total: number; breakdown: Record<string, number>; cost_per_supplier: number; cost_per_asset: number }>;
  comparisons: Record<string, { difference_vs_planned: number; statement: string }>;
  notes: string[];
  derived_from_data?: { supplier_count: number; asset_count: number; suppliers_in_scope: number };
}

const FIELDS: [keyof Assumptions, string, string][] = [
  ["supplier_count", "Supplier count", "derived from workspace"],
  ["suppliers_in_scope", "Suppliers in migration scope", "open vulnerable or unknown inventory"],
  ["asset_count", "Assets to migrate", "open quantum-vulnerable assets"],
  ["engineering_hours_per_asset", "Engineering hours / asset", "excludes testing"],
  ["engineering_hourly_cost", "Engineering hourly cost", ""],
  ["technology_upgrade_cost_per_supplier", "Technology upgrade / supplier", "HSM, libraries, licences"],
  ["testing_cost_per_asset", "Compatibility testing / asset", ""],
  ["deployment_cost_per_asset", "Deployment / asset", ""],
  ["assessment_hours_per_supplier", "Assessment hours / supplier", ""],
  ["assessment_hourly_cost", "Assessment hourly cost", ""],
  ["supplier_coordination_cost_per_supplier", "Supplier coordination / supplier", "distinct from assessment"],
  ["downtime_hours_planned", "Planned downtime hours", ""],
  ["downtime_cost_per_hour", "Downtime cost / hour", ""],
  ["incident_scenario_cost", "Incident & recovery scenario cost", "probability-weighted per scenario"],
];
const SCEN_FIELDS: [keyof Scen, string][] = [["engineering_multiplier", "Engineering ×"], ["technology_multiplier", "Technology ×"], ["coordination_multiplier", "Coordination ×"], ["downtime_multiplier", "Downtime ×"], ["incident_probability", "Incident probability"], ["deadline_penalty", "Deadline-related cost"]];
const GROUPS: { key: string; label: string; parts: string[] }[] = [
  { key: "migration", label: "Migration (eng., tech, test, deploy)", parts: ["engineering", "technology", "testing", "deployment"] },
  { key: "assessment", label: "Assessment & coordination", parts: ["assessment", "supplier_coordination"] },
  { key: "downtime", label: "Downtime", parts: ["downtime"] },
  { key: "incident", label: "Incident scenario & deadline", parts: ["incident_recovery_expected", "deadline_related"] },
];

export default function FinancialPage() {
  const { data: defaults, error, loading, reload } = useApi<FinResp>("/api/finance/defaults");
  const { data: saved, reload: reloadSaved } = useApi<{ id: number; scenario_name: string; total_estimated_cost: number; created_at: string }[]>("/api/finance/scenarios");
  const [edited, setA] = React.useState<Assumptions | null>(null);
  const [calc, setRes] = React.useState<FinResp | null>(null);
  const a = edited ?? defaults?.assumptions ?? null;
  const res = edited ? calc ?? defaults ?? null : defaults ?? null;
  const [name, setName] = React.useState("");

  React.useEffect(() => {
    if (!edited) return;
    const t = setTimeout(async () => {
      try {
        setRes(await api.post<FinResp>("/api/finance/calculate", { assumptions: edited }));
      } catch (e) {
        toast.error(e instanceof Error ? e.message : "Invalid assumptions");
      }
    }, 300);
    return () => clearTimeout(t);
  }, [edited]);

  if (loading && !defaults) return <Loading label="Calculating exposure" />;
  if (error || !defaults || !a || !res) return error ? <ErrorState error={error} retry={reload} /> : <Loading />;
  const cur = a.currency;
  const chart = Object.entries(res.scenarios).map(([k, v]) => {
    const row: Record<string, string | number> = { scenario: v.label.split(" (")[0], key: k };
    for (const g of GROUPS) row[g.key] = g.parts.reduce((s, p) => s + (v.breakdown[p] ?? 0), 0);
    return row;
  });
  const save = async () => {
    try {
      await api.post("/api/finance/scenarios", { scenario_name: name || `Scenario ${new Date().toLocaleString()}`, assumptions: a });
      toast.success("Scenario saved");
      setName("");
      reloadSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Save failed");
    }
  };
  const planned = res.scenarios.planned;

  return (
    <div>
      <PageHeader
        kicker="Financial exposure"
        title="Quantum Financial Exposure Calculator"
        description="Connect cryptographic risk to budget decisions. Every number below is driven by the editable assumptions on the left — nothing is a forecast, benchmark or guaranteed saving."
        actions={<><Button variant="secondary" onClick={() => download("/api/reports/financial.csv")}><FileDown /> CSV</Button><Button onClick={() => download("/api/reports/financial.pdf")}><FileDown /> Financial report</Button></>}
      />
      <DemoBanner />
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        {Object.entries(res.scenarios).map(([k, v], i) => (
          <StatCard key={k} label={v.label} value={fmt.money(v.total, cur)} sub={`${fmt.money(v.cost_per_supplier, cur)} per supplier`} accent={CATEGORICAL[i]} />
        ))}
        <StatCard label="Planned vs delayed (scenario)" value={fmt.money(res.comparisons.delayed?.difference_vs_planned ?? 0, cur)} sub="difference under these assumptions only" accent="#22C55E" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[420px_1fr]">
        <Section title="Assumptions" description="Edit any value — results recalculate instantly" action={<Button size="sm" variant="ghost" onClick={() => { setA(null); setRes(null); }}><RotateCcw /> Reset</Button>}>
          <div className="space-y-2.5">
            {FIELDS.map(([k, label, hint]) => (
              <div key={k} className="grid grid-cols-[1fr_130px] items-center gap-2">
                <div><div className="text-xs">{label}</div>{hint ? <div className="text-[10px] text-ink-3">{hint}</div> : null}</div>
                <Input type="number" min={0} step="any" className="h-8 text-right font-mono text-xs" value={a[k] as number} onChange={(e) => setA({ ...a, [k]: Math.max(0, Number(e.target.value)) })} aria-label={label} />
              </div>
            ))}
          </div>
          <div className="mt-5 border-t border-line pt-4">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-3">Scenario multipliers</div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="text-left text-[10px] uppercase text-ink-3"><th className="py-1"></th>{Object.keys(a.scenarios).map((s) => <th key={s} className="px-1 text-right">{s}</th>)}</tr></thead>
                <tbody>
                  {SCEN_FIELDS.map(([f, label]) => (
                    <tr key={f}>
                      <td className="py-1 pr-2 text-ink-2">{label}</td>
                      {Object.entries(a.scenarios).map(([sk, sv]) => (
                        <td key={sk} className="px-1"><Input type="number" min={0} step="any" className="h-7 w-full px-1.5 text-right font-mono text-[11px]" value={sv[f] as number} onChange={(e) => setA({ ...a, scenarios: { ...a.scenarios, [sk]: { ...sv, [f]: Math.max(0, Number(e.target.value)) } } })} aria-label={`${sk} ${label}`} /></td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Section>

        <div className="space-y-4">
          <Section title="Scenario comparison" description="Grouped cost components per scenario">
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 0 }} barSize={26}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tickFormatter={(v) => fmt.money(v, cur)} tickLine={false} axisLine={false} />
                  <YAxis type="category" dataKey="scenario" width={110} tickLine={false} axisLine={false} />
                  <Tooltip content={<ChartTooltip formatter={(v) => fmt.money(Number(v), cur, false)} />} cursor={{ fill: "#172235" }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {GROUPS.map((g, i) => <Bar key={g.key} dataKey={g.key} name={g.label} stackId="a" fill={CATEGORICAL[i]} stroke="#101827" strokeWidth={2} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Section>
          <Section title="Cost breakdown" description="Each component counted once">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-[10px] uppercase text-ink-3"><tr><th className="py-2">Component</th>{Object.values(res.scenarios).map((s) => <th key={s.label} className="py-2 text-right">{s.label.split(" (")[0]}</th>)}</tr></thead>
                <tbody className="divide-y divide-line-soft">
                  {Object.keys(planned.breakdown).map((k) => (
                    <tr key={k}><td className="py-1.5 text-ink-2">{fmt.label(k)}</td>{Object.values(res.scenarios).map((s) => <td key={s.label} className="py-1.5 text-right font-mono">{fmt.money(s.breakdown[k], cur, false)}</td>)}</tr>
                  ))}
                  <tr className="font-semibold"><td className="py-2">Total estimated exposure</td>{Object.values(res.scenarios).map((s) => <td key={s.label} className="py-2 text-right font-mono">{fmt.money(s.total, cur, false)}</td>)}</tr>
                  <tr className="text-xs text-ink-2"><td className="py-1">Cost per asset</td>{Object.values(res.scenarios).map((s) => <td key={s.label} className="py-1 text-right font-mono">{fmt.money(s.cost_per_asset, cur, false)}</td>)}</tr>
                </tbody>
              </table>
            </div>
            <div className="mt-4 space-y-1.5">
              {Object.values(res.comparisons).map((c) => <p key={c.statement} className="rounded-lg border border-verified/30 bg-verified/5 px-3 py-2 text-xs">{c.statement}</p>)}
            </div>
          </Section>
          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Assumption notes">
              <ul className="space-y-1.5 text-xs text-ink-2">{res.notes.map((n) => <li key={n} className="flex gap-2"><Info className="mt-0.5 size-3.5 shrink-0 text-cyan" />{n}</li>)}<li className="flex gap-2"><Info className="mt-0.5 size-3.5 shrink-0 text-cyan" />Defaults are illustrative demonstration values, not industry averages.</li></ul>
            </Section>
            <Section title="Saved scenarios">
              <div className="mb-3 flex gap-2"><Input placeholder="Scenario name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} /><Button onClick={save}><Save /> Save</Button></div>
              <div className="max-h-40 space-y-1 overflow-y-auto">
                {(saved ?? []).map((s) => <div key={s.id} className="flex justify-between text-xs"><span>{s.scenario_name}</span><span className="font-mono text-ink-2">{fmt.money(s.total_estimated_cost, cur)} · {fmt.date(s.created_at)}</span></div>)}
              </div>
            </Section>
          </div>
        </div>
      </div>
    </div>
  );
}
