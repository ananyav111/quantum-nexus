"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CheckCircle2,
  GitBranch,
  Info,
  LoaderCircle,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type {
  EarlyWarningAlertRow,
  EarlyWarningsResp,
  ForecastResponse,
  PropagationResponse,
} from "@/lib/types";
import { RISK_COLORS, cn, fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { ChartTooltip, DemoBanner, Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";

const SEV_COLOR: Record<string, string> = {
  critical: "#EF4444",
  high: "#F97316",
  medium: "#F59E0B",
  low: "#22D3EE",
  informational: "#64748B",
};

const ALERT_STATUS_COLOR: Record<string, string> = {
  new: "#EF4444",
  acknowledged: "#F59E0B",
  investigating: "#3B82F6",
  resolved: "#22C55E",
  dismissed: "#64748B",
};

export default function PredictivePage() {
  const sp = useSearchParams();
  const initialTab = sp.get("tab") === "forecast" ? "forecast" : sp.get("tab") === "propagation" ? "propagation" : "warnings";
  const [tab, setTab] = React.useState<"warnings" | "forecast" | "propagation">(initialTab);

  // Tab 1: Early Warnings
  const [statusF, setStatusF] = React.useState("");
  const [sevF, setSevF] = React.useState("");
  const [catF, setCatF] = React.useState("");
  const [evalBusy, setEvalBusy] = React.useState(false);
  const [noteFor, setNoteFor] = React.useState<Record<number, string>>({});
  const ewPath = React.useMemo(() => {
    const p = new URLSearchParams();
    if (statusF) p.set("status", statusF);
    if (sevF) p.set("severity", sevF);
    if (catF) p.set("category", catF);
    const qs = p.toString();
    return `/api/predictive/alerts${qs ? `?${qs}` : ""}`;
  }, [statusF, sevF, catF]);
  const ewApi = useApi<EarlyWarningsResp>(ewPath);

  // Tab 2: Predictive Forecast
  const [horizon, setHorizon] = React.useState<number>(6);
  const [savingForecast, setSavingForecast] = React.useState(false);
  const forecastApi = useApi<ForecastResponse>(`/api/predictive/forecast?horizon_months=${horizon}`);
  const historyApi = useApi<{ id: number; horizon_months: number; sufficient_data: boolean; methodology: string; confidence_level: string; summary: string; created_at: string }[]>(
    "/api/predictive/forecast/history"
  );

  // Tab 3: Risk Propagation
  const [propSev, setPropSev] = React.useState("");
  const [propType, setPropType] = React.useState("");
  const [attenuation, setAttenuation] = React.useState("0.72");
  const propPath = React.useMemo(() => {
    const p = new URLSearchParams({ max_depth: "6", attenuation });
    if (propSev) p.set("severity", propSev);
    if (propType) p.set("entity_type", propType);
    return `/api/predictive/propagation?${p.toString()}`;
  }, [propSev, propType, attenuation]);
  const propApi = useApi<PropagationResponse>(propPath);

  const reevaluate = async () => {
    setEvalBusy(true);
    try {
      const r = await api.post<{ evaluated: number }>("/api/predictive/alerts/evaluate", {});
      toast.success(`Evaluated ${r.evaluated} early warning signal(s) against live records.`);
      ewApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to evaluate early warnings");
    } finally {
      setEvalBusy(false);
    }
  };

  const patchAlert = async (alert: EarlyWarningAlertRow, status: string) => {
    try {
      await api.patch(`/api/predictive/alerts/${alert.id}`, {
        status,
        reviewer_notes: noteFor[alert.id] ?? alert.reviewer_notes ?? "",
      });
      toast.success(`Alert updated to ${fmt.label(status)}`);
      ewApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update alert");
    }
  };

  const saveForecast = async () => {
    setSavingForecast(true);
    try {
      await api.post("/api/predictive/forecast", { horizon_months: horizon });
      toast.success(`Saved ${horizon}-month forecast snapshot.`);
      forecastApi.reload();
      historyApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Forecast snapshot failed");
    } finally {
      setSavingForecast(false);
    }
  };

  const chartData = React.useMemo(() => {
    const f = forecastApi.data;
    if (!f) return [];
    const pts = f.series.map((s) => ({
      label: s.date,
      observed_risk: s.avg_risk,
      observed_mig: s.migration_progress ?? s.readiness_pct ?? 0,
      projected_risk: null as number | null,
      projected_mig: null as number | null,
    }));
    if (f.sufficient_data && f.projected_point && pts.length > 0) {
      const last = pts[pts.length - 1];
      last.projected_risk = last.observed_risk;
      last.projected_mig = last.observed_mig;
      pts.push({
        label: `+${f.projected_point.horizon_months}m est.`,
        observed_risk: null as unknown as number,
        observed_mig: null as unknown as number,
        projected_risk: f.projected_point.avg_risk,
        projected_mig: f.projected_point.migration_progress,
      });
    }
    return pts;
  }, [forecastApi.data]);

  return (
    <div>
      <PageHeader
        kicker="Phase 6 · Predictive Intelligence"
        title="Early Warnings, Forecasting & Risk Propagation"
        description="Detect emerging quantum risks, distinguish direct vs propagated ecosystem risk without cycle double-counting, and project trends only when historical data is sufficient."
        actions={
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-line bg-surface/80 p-1">
            {[
              { id: "warnings", label: "Early Warnings", icon: BellRing },
              { id: "forecast", label: "Predictive Forecast", icon: TrendingUp },
              { id: "propagation", label: "Risk Propagation", icon: GitBranch },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id as typeof tab)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
                    tab === item.id ? "bg-cyan/15 text-cyan border border-cyan/40" : "text-ink-2 hover:text-ink"
                  )}
                >
                  <Icon className="size-3.5" />
                  {item.label}
                </button>
              );
            })}
          </div>
        }
      />
      <DemoBanner />

      {tab === "warnings" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/75 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <Select value={sevF} onChange={(e) => setSevF(e.target.value)} aria-label="Severity filter">
                <option value="">All severities</option>
                {["critical", "high", "medium", "low", "informational"].map((s) => (
                  <option key={s} value={s}>{fmt.label(s)}</option>
                ))}
              </Select>
              <Select value={statusF} onChange={(e) => setStatusF(e.target.value)} aria-label="Status filter">
                <option value="">All statuses</option>
                {(ewApi.data?.summary.statuses ?? ["new", "acknowledged", "investigating", "resolved", "dismissed"]).map((st) => (
                  <option key={st} value={st}>{fmt.label(st)}</option>
                ))}
              </Select>
              <Select value={catF} onChange={(e) => setCatF(e.target.value)} aria-label="Category filter">
                <option value="">All warning categories</option>
                {Object.entries(ewApi.data?.summary.categories ?? {}).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </Select>
            </div>
            <div className="flex items-center gap-3">
              {ewApi.data ? (
                <div className="flex flex-wrap gap-1.5 text-xs">
                  <Badge color="#EF4444">{ewApi.data.summary.critical} critical</Badge>
                  <Badge color="#F97316">{ewApi.data.summary.high} high</Badge>
                  <Badge color="#22D3EE">{ewApi.data.summary.new} new</Badge>
                </div>
              ) : null}
              <Button size="sm" variant="cyan" onClick={reevaluate} disabled={evalBusy}>
                {evalBusy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                Re-evaluate Signals
              </Button>
            </div>
          </div>

          {ewApi.loading && !ewApi.data ? (
            <Loading label="Evaluating early warning triggers" />
          ) : ewApi.error ? (
            <ErrorState error={ewApi.error} retry={ewApi.reload} />
          ) : !ewApi.data?.alerts.length ? (
            <Empty title="No early warning alerts match the current filters">
              <CheckCircle2 className="mx-auto mb-2 size-6 text-verified" />
              Click Re-evaluate Signals after onboarding suppliers, certificates, or applications to detect emerging risks.
            </Empty>
          ) : (
            <div className="space-y-3">
              {ewApi.data.alerts.map((a) => (
                <div key={a.id} className="rounded-xl border border-line bg-surface/80 p-4">
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge color={SEV_COLOR[a.severity] ?? "#64748B"}>{fmt.label(a.severity)}</Badge>
                        <Badge color={ALERT_STATUS_COLOR[a.status] ?? "#64748B"}>{fmt.label(a.status)}</Badge>
                        <span className="rounded border border-line bg-surface-2 px-2 py-0.5 text-[11px] text-ink-2">{a.category_label}</span>
                        <span className="text-[11px] text-ink-3">Confidence: {fmt.label(a.confidence_level)}</span>
                      </div>
                      <h3 className="text-sm font-semibold text-ink">{a.title}</h3>
                      <p className="text-xs leading-relaxed text-ink-2">{a.description}</p>
                      <div className="flex flex-wrap gap-3 pt-1 text-[11px] text-ink-3">
                        <span>Asset: <strong className="text-ink-2">{a.affected_asset_name}</strong></span>
                        {a.supplier_id ? (
                          <Link href={`/suppliers/${a.supplier_id}`} className="text-cyan hover:underline">
                            Supplier: {a.supplier_name || `#${a.supplier_id}`} →
                          </Link>
                        ) : null}
                        <span>Detected: {fmt.date(a.detected_at)}</span>
                      </div>
                      {a.supporting_evidence ? (
                        <div className="rounded-lg bg-surface-2/60 px-2.5 py-1.5 text-[11px] text-ink-2">
                          <span className="font-semibold text-ink">Evidence:</span> {a.supporting_evidence}
                        </div>
                      ) : null}
                      {a.missing_info ? (
                        <div className="rounded-lg border border-warning/25 bg-warning/5 px-2.5 py-1.5 text-[11px] text-warning">
                          <span className="font-semibold">Missing Info:</span> {a.missing_info}
                        </div>
                      ) : null}
                      <div className="text-[11px] text-cyan">
                        <span className="font-semibold">Recommended Action:</span> {a.recommended_action}
                      </div>
                    </div>

                    <div className="flex shrink-0 flex-col gap-2 lg:w-64">
                      <Input
                        placeholder="Reviewer note..."
                        value={noteFor[a.id] ?? a.reviewer_notes ?? ""}
                        onChange={(e) => setNoteFor((prev) => ({ ...prev, [a.id]: e.target.value }))}
                        className="h-8 text-xs"
                      />
                      <div className="flex flex-wrap gap-1.5">
                        <Button size="sm" variant="secondary" onClick={() => patchAlert(a, "acknowledged")}>Acknowledge</Button>
                        <Button size="sm" variant="secondary" onClick={() => patchAlert(a, "investigating")}>Investigate</Button>
                        <Button size="sm" variant="cyan" onClick={() => patchAlert(a, "resolved")}>Resolve</Button>
                        <Button size="sm" variant="ghost" onClick={() => patchAlert(a, "dismissed")}>Dismiss</Button>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : tab === "forecast" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/75 p-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="text-ink-2">Forecast horizon:</span>
              <Select value={String(horizon)} onChange={(e) => setHorizon(Number(e.target.value))} aria-label="Forecast horizon">
                <option value="3">3 months</option>
                <option value="6">6 months</option>
                <option value="12">12 months</option>
                <option value="24">24 months</option>
              </Select>
            </div>
            <Button size="sm" variant="cyan" onClick={saveForecast} disabled={savingForecast}>
              {savingForecast ? <LoaderCircle className="animate-spin" /> : <TrendingUp />}
              Capture &amp; Save Forecast Snapshot
            </Button>
          </div>

          {forecastApi.loading && !forecastApi.data ? (
            <Loading label="Computing statistical & rule-based forecast" />
          ) : forecastApi.error ? (
            <ErrorState error={forecastApi.error} retry={forecastApi.reload} />
          ) : forecastApi.data ? (
            <>
              <div
                className={cn(
                  "rounded-xl border p-4 text-xs",
                  forecastApi.data.sufficient_data
                    ? "border-cyan/35 bg-cyan/5 text-ink"
                    : "border-warning/40 bg-warning/10 text-warning"
                )}
              >
                <div className="flex flex-wrap items-center gap-2 font-semibold">
                  {forecastApi.data.sufficient_data ? <TrendingUp className="size-4 text-cyan" /> : <AlertTriangle className="size-4" />}
                  <span>
                    {forecastApi.data.sufficient_data
                      ? `Forecast Ready (${forecastApi.data.snapshot_count} dated snapshots · Confidence: ${fmt.label(forecastApi.data.confidence_level)})`
                      : `Insufficient Historical Data (${forecastApi.data.snapshot_count} snapshot(s) found — trends not fabricated)`}
                  </span>
                </div>
                <p className="mt-1.5 leading-relaxed opacity-90">{forecastApi.data.summary}</p>
                {forecastApi.data.required_data ? (
                  <p className="mt-1 font-medium">Required data: {forecastApi.data.required_data}</p>
                ) : null}
              </div>

              {forecastApi.data.sufficient_data && chartData.length > 0 ? (
                <Section
                  title="Historical & Projected Risk Trajectory"
                  description={`Observed snapshots vs linear regression projection (+${forecastApi.data.horizon_months}m)`}
                >
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData} margin={{ top: 8, right: 16, left: -16, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="label" tickLine={false} axisLine={false} />
                        <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                        <Tooltip content={<ChartTooltip />} />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line dataKey="observed_risk" name="Observed Avg Risk" stroke="#EF4444" strokeWidth={2.5} dot={{ r: 3 }} />
                        <Line dataKey="projected_risk" name="Projected Avg Risk" stroke="#F59E0B" strokeDasharray="5 4" strokeWidth={2.5} dot={{ r: 4 }} />
                        <Line dataKey="observed_mig" name="Observed Migration %" stroke="#22C55E" strokeWidth={2} dot={false} />
                        <Line dataKey="projected_mig" name="Projected Migration %" stroke="#22D3EE" strokeDasharray="5 4" strokeWidth={2} dot={{ r: 3 }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Section>
              ) : null}

              <div className="grid gap-3 md:grid-cols-2">
                {forecastApi.data.forecasts.map((item) => (
                  <div key={item.key} className="rounded-xl border border-line bg-surface/80 p-4 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-ink">{item.title}</h3>
                      <Badge color={item.sufficient_data ? "#22D3EE" : "#F59E0B"}>{fmt.label(item.confidence_level)} conf.</Badge>
                    </div>
                    <p className="mt-2 leading-relaxed text-ink">{item.prediction}</p>
                    <div className="mt-2.5 flex flex-wrap gap-3 font-mono text-[11px] text-ink-2">
                      <span>Current: {item.current_value ?? "—"}</span>
                      <span>Projected: {item.projected_value ?? "Unavailable"}</span>
                      <span>Horizon: {item.horizon}</span>
                    </div>
                    <div className="mt-2.5 space-y-1 border-t border-line-soft pt-2 text-[11px] text-ink-3">
                      <div><strong className="text-ink-2">Supporting data:</strong> {item.supporting_data}</div>
                      <div><strong className="text-ink-2">Methodology:</strong> {item.methodology}</div>
                      {item.limitations[0] ? <div><strong className="text-warning">Limitation:</strong> {item.limitations[0]}</div> : null}
                      <div className="text-cyan"><strong>Next step:</strong> {item.recommended_action}</div>
                    </div>
                  </div>
                ))}
              </div>

              {historyApi.data?.length ? (
                <Section title="Saved Forecast Snapshots" description="Previously recorded forecast runs for this organisation">
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead className="text-left text-[10px] uppercase text-ink-3">
                        <tr>
                          <th className="py-1.5">Captured</th>
                          <th>Horizon</th>
                          <th>Data Status</th>
                          <th>Confidence</th>
                          <th>Methodology</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-line-soft">
                        {historyApi.data.map((h) => (
                          <tr key={h.id}>
                            <td className="py-2 font-mono text-ink-2">{fmt.date(h.created_at)}</td>
                            <td className="font-mono">{h.horizon_months}m</td>
                            <td>
                              <Badge color={h.sufficient_data ? "#22C55E" : "#F59E0B"}>
                                {h.sufficient_data ? "Sufficient" : "Insufficient"}
                              </Badge>
                            </td>
                            <td>{fmt.label(h.confidence_level)}</td>
                            <td className="text-ink-2">{h.methodology}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Section>
              ) : null}
            </>
          ) : null}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/75 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <Select value={propSev} onChange={(e) => setPropSev(e.target.value)} aria-label="Combined severity">
                <option value="">All risk levels</option>
                {["critical", "high", "medium", "low"].map((s) => (
                  <option key={s} value={s}>{fmt.label(s)}</option>
                ))}
              </Select>
              <Select value={propType} onChange={(e) => setPropType(e.target.value)} aria-label="Entity type">
                <option value="">All entity layers</option>
                <option value="supplier">Suppliers</option>
                <option value="application">Applications</option>
                <option value="business_service">Business Services</option>
                <option value="infrastructure">Infrastructure</option>
              </Select>
              <Select value={attenuation} onChange={(e) => setAttenuation(e.target.value)} aria-label="Propagation attenuation">
                <option value="0.60">Conservative hop decay (0.60)</option>
                <option value="0.72">Balanced hop decay (0.72)</option>
                <option value="0.85">High sensitivity decay (0.85)</option>
              </Select>
            </div>
            {propApi.data ? (
              <div className="flex flex-wrap gap-2 text-xs">
                <Badge color="#EF4444">{propApi.data.summary.direct_high_or_critical} direct high/critical</Badge>
                <Badge color="#A855F7">{propApi.data.summary.indirect_high_or_critical} indirect propagated</Badge>
              </div>
            ) : null}
          </div>

          {propApi.loading && !propApi.data ? (
            <Loading label="Calculating cycle-safe dependency risk propagation" />
          ) : propApi.error ? (
            <ErrorState error={propApi.error} retry={propApi.reload} />
          ) : propApi.data ? (
            <>
              <div className="flex items-start gap-2 rounded-xl border border-cyan/30 bg-cyan/5 p-3 text-xs text-ink-2">
                <Info className="mt-0.5 size-4 shrink-0 text-cyan" />
                <span>{propApi.data.disclaimer}</span>
              </div>

              {!propApi.data.nodes.length ? (
                <Empty title="No matching nodes in propagation filter">
                  <ShieldAlert className="mx-auto mb-2 size-6 text-cyan" />
                  Try clearing filters or map dependencies under Guided Onboarding / Network View.
                </Empty>
              ) : (
                <div className="space-y-3">
                  {propApi.data.nodes.slice(0, 30).map((n) => (
                    <div key={n.node_id} className="rounded-xl border border-line bg-surface/80 p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge color={RISK_COLORS[n.risk_category] ?? "#64748B"}>{fmt.label(n.risk_category)}</Badge>
                          <span className="text-sm font-semibold text-ink">{n.name}</span>
                          <span className="rounded border border-line bg-surface-2 px-1.5 py-0.5 text-[10px] uppercase text-ink-3">
                            {n.entity_type.replace("_", " ")}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px]">
                          <span className="text-ink-2">Direct: <strong className="text-ink">{n.direct_risk}</strong></span>
                          <span className="text-purple-300">Indirect: <strong>{n.indirect_risk}</strong></span>
                          <span className="text-cyan">Combined: <strong>{n.combined_risk}</strong></span>
                        </div>
                      </div>

                      {n.propagated_from.length ? (
                        <div className="mt-2.5 space-y-1.5 border-t border-line-soft pt-2">
                          <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">Top Upstream Propagation Paths</div>
                          {n.propagated_from.slice(0, 3).map((src) => (
                            <div key={src.source_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-surface-2/60 px-2.5 py-1.5 text-[11px]">
                              <span className="flex flex-wrap items-center gap-1 text-ink">
                                {src.path.map((pt, idx) => (
                                  <React.Fragment key={`${pt.id}-${idx}`}>
                                    {idx > 0 ? <ArrowRight className="size-3 text-ink-3" /> : null}
                                    <span className={idx === 0 ? "font-semibold text-warning" : ""}>{pt.name}</span>
                                  </React.Fragment>
                                ))}
                              </span>
                              <span className="font-mono text-purple-300">+{src.propagated_score} pts ({src.hops} hop{src.hops > 1 ? "s" : ""})</span>
                            </div>
                          ))}
                        </div>
                      ) : null}

                      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-3">
                        <span>Mitigation: <span className="text-cyan">{n.mitigation_actions[0] ?? "Monitor"}</span></span>
                        <div className="flex items-center gap-2">
                          <span>Downstream reach: {n.downstream_impacted_count} node(s)</span>
                          <Link href={`/network?focus=${n.node_id}`} className="text-cyan hover:underline">Inspect in Network →</Link>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}
