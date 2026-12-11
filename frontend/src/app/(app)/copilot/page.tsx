"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  DollarSign,
  Gauge,
  LoaderCircle,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type {
  AiAnswer,
  CopilotDashboardResp,
  MigrationRecommendationRow,
  OptimisationRunRow,
} from "@/lib/types";
import { RISK_COLORS, cn, fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { AiStructuredAnswer } from "@/components/ai-structured-answer";
import { DemoBanner, Empty, ErrorState, Loading, PageHeader, ScoreBar, Section, StatCard } from "@/components/qn";

const STATUS_BADGE: Record<string, string> = {
  not_started: "#64748B",
  assessment: "#3B82F6",
  planned: "#22D3EE",
  in_progress: "#F59E0B",
  testing: "#A855F7",
  completed: "#22C55E",
  blocked: "#EF4444",
};

const OBJECTIVE_LABELS: Record<string, string> = {
  balanced: "Balanced Risk, Cost & Timeline",
  min_cost: "Minimum Total Migration Cost",
  min_duration: "Minimum Calendar Duration (Makespan)",
  max_risk_reduction: "Maximum Risk Reduction",
  max_critical_within_budget: "Maximum Critical Assets Within Budget",
};

export default function CopilotPage() {
  const { me } = useMe();
  const [tab, setTab] = React.useState<"command" | "optimiser" | "ask">("command");
  const dashApi = useApi<CopilotDashboardResp>("/api/copilot/dashboard");
  const [prioF, setPrioF] = React.useState("");
  const [statF, setStatF] = React.useState("");
  const recsPath = React.useMemo(() => {
    const p = new URLSearchParams();
    if (prioF) p.set("priority", prioF);
    if (statF) p.set("workflow_status", statF);
    const qs = p.toString();
    return `/api/copilot/recommendations${qs ? `?${qs}` : ""}`;
  }, [prioF, statF]);
  const recsApi = useApi<{ items: MigrationRecommendationRow[]; workflow_statuses: string[]; priority_tiers: string[] }>(recsPath);
  const runsApi = useApi<OptimisationRunRow[]>("/api/copilot/optimise/runs");

  const [regenBusy, setRegenBusy] = React.useState(false);
  const [expandedId, setExpandedId] = React.useState<number | null>(null);
  const [overrideTarget, setOverrideTarget] = React.useState<Record<number, string>>({});
  const [overrideReason, setOverrideReason] = React.useState<Record<number, string>>({});
  const [ownerDraft, setOwnerDraft] = React.useState<Record<number, string>>({});

  // HiGHS Optimiser form
  const [objective, setObjective] = React.useState("balanced");
  const [horizon, setHorizon] = React.useState("12");
  const [budgetLimit, setBudgetLimit] = React.useState("250000");
  const [capHours, setCapHours] = React.useState("320");
  const [mustCrit, setMustCrit] = React.useState(false);
  const [strictDeadlines, setStrictDeadlines] = React.useState(false);
  const [optBusy, setOptBusy] = React.useState(false);
  const [latestOpt, setLatestOpt] = React.useState<OptimisationRunRow | null>(null);

  // Ask Copilot AI
  const [question, setQuestion] = React.useState("");
  const [aiBusy, setAiBusy] = React.useState(false);
  const [aiAns, setAiAns] = React.useState<AiAnswer | null>(null);

  const canApprove = !!me && ["platform_admin", "org_admin", "ciso", "cio"].includes(me.role);
  const activeRun = latestOpt ?? runsApi.data?.[0] ?? dashApi.data?.latest_optimisation ?? null;

  const regenerate = async () => {
    setRegenBusy(true);
    try {
      const r = await api.post<{ count: number }>("/api/copilot/recommendations/generate", {});
      toast.success(`Analysed ${r.count} cryptographic asset(s) with explainable PQC targets.`);
      dashApi.reload();
      recsApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to refresh migration plan");
    } finally {
      setRegenBusy(false);
    }
  };

  const patchRec = async (id: number, body: Record<string, unknown>, msg: string) => {
    try {
      await api.patch(`/api/copilot/recommendations/${id}`, body);
      toast.success(msg);
      dashApi.reload();
      recsApi.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Update failed");
    }
  };

  const runOptimiser = async () => {
    setOptBusy(true);
    try {
      const run = await api.post<OptimisationRunRow>("/api/copilot/optimise", {
        name: `HiGHS ${OBJECTIVE_LABELS[objective] ?? objective}`,
        objective_mode: objective,
        horizon_months: Math.max(1, Number(horizon) || 12),
        budget_limit: budgetLimit.trim() ? Number(budgetLimit) : null,
        monthly_capacity_hours: Math.max(1, Number(capHours) || 320),
        must_include_critical: mustCrit,
        strict_deadlines: strictDeadlines,
        respect_dependencies: true,
      });
      setLatestOpt(run);
      runsApi.reload();
      dashApi.reload();
      if (run.solver_status === "infeasible") {
        toast.warning("HiGHS proved constraints infeasible — inspect conflict explanation below.");
      } else {
        toast.success(`HiGHS ${run.solver_status.toUpperCase()} in ${run.solve_time_ms} ms`);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "HiGHS optimisation failed");
    } finally {
      setOptBusy(false);
    }
  };

  const askCopilot = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (!q) return;
    if (qOverride) setQuestion(qOverride);
    setAiBusy(true);
    try {
      const res = await api.post<AiAnswer>("/api/ai/ask", { question: q, mode: "executive" });
      setAiAns(res);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "AI Copilot request failed");
    } finally {
      setAiBusy(false);
    }
  };

  if (dashApi.loading && !dashApi.data) return <Loading label="Loading Migration Copilot Command Centre" />;
  if (dashApi.error || !dashApi.data) return <ErrorState error={dashApi.error ?? "Copilot unavailable"} retry={dashApi.reload} />;

  const sum = dashApi.data.summary;
  const stages = dashApi.data.stage_counts;

  return (
    <div>
      <PageHeader
        kicker="Phase 7 · Features #24 & #26"
        title="AI Migration Copilot & Command Centre"
        description="Algorithm replacement intelligence (FIPS 203/204/205), transparent multi-factor prioritisation, and exact HiGHS mathematical optimisation — without altering live production configs automatically."
        actions={
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-line bg-surface/80 p-1">
            {[
              { id: "command", label: "Command Centre & Plan", icon: ShieldCheck },
              { id: "optimiser", label: "HiGHS Optimiser", icon: Cpu },
              { id: "ask", label: "Ask Copilot AI", icon: Bot },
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
      <DemoBanner show={dashApi.data.is_demo} />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="Migration Progress"
          value={`${sum.completion_pct}%`}
          sub={`${sum.assets_already_migrated} completed / ${sum.assets_requiring_migration} requiring PQC (${sum.total_crypto_assets} total)`}
          icon={CheckCircle2}
          accent="#22C55E"
        />
        <StatCard
          label="Est. Migration Cost"
          value={fmt.money(sum.estimated_total_cost)}
          sub={`Available budget: ${fmt.money(sum.available_budget)}`}
          icon={DollarSign}
          accent="#22D3EE"
          href="/budget"
        />
        <StatCard
          label="Critical Blockers"
          value={sum.critical_blockers}
          sub={`${sum.overdue_count} overdue deadline(s)`}
          icon={AlertTriangle}
          accent="#EF4444"
        />
        <StatCard
          label="Latest HiGHS Run"
          value={activeRun ? fmt.label(activeRun.solver_status) : "Not Run"}
          sub={activeRun ? `${activeRun.solve_time_ms} ms · ${activeRun.summary.selected_count ?? 0} scheduled` : "Run solver in HiGHS tab"}
          icon={Cpu}
          accent="#A855F7"
        />
      </div>

      {tab === "command" ? (
        <div className="space-y-4">
          <Section title="Migration Workflow Stages" description="Asset roadmap lifecycle from Assessment through Validation (live configs remain untouched)">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
              {["not_started", "assessment", "planned", "in_progress", "testing", "completed", "blocked"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatF(statF === st ? "" : st)}
                  className={cn(
                    "rounded-xl border p-2.5 text-left transition-colors",
                    statF === st ? "border-cyan/60 bg-cyan/10" : "border-line bg-surface-2/40 hover:border-line"
                  )}
                >
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">{fmt.label(st)}</div>
                  <div className="mt-1 text-xl font-semibold tabular" style={{ color: STATUS_BADGE[st] ?? "#E2E8F0" }}>
                    {stages[st] ?? 0}
                  </div>
                </button>
              ))}
            </div>
          </Section>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface/75 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <Select value={prioF} onChange={(e) => setPrioF(e.target.value)} aria-label="Priority filter">
                <option value="">All priorities</option>
                {["critical", "high", "medium", "low"].map((p) => (
                  <option key={p} value={p}>{fmt.label(p)}</option>
                ))}
              </Select>
              <Select value={statF} onChange={(e) => setStatF(e.target.value)} aria-label="Workflow status filter">
                <option value="">All workflow statuses</option>
                {(recsApi.data?.workflow_statuses ?? ["not_started", "assessment", "planned", "in_progress", "testing", "completed", "blocked"]).map((s) => (
                  <option key={s} value={s}>{fmt.label(s)}</option>
                ))}
              </Select>
            </div>
            <div className="flex items-center gap-2">
              <Link href="/budget">
                <Button size="sm" variant="secondary"><DollarSign /> Budget Simulator</Button>
              </Link>
              <Button size="sm" variant="cyan" onClick={regenerate} disabled={regenBusy}>
                {regenBusy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                Refresh Asset Analysis
              </Button>
            </div>
          </div>

          {recsApi.loading && !recsApi.data ? (
            <Loading label="Analysing cryptographic assets and factor priorities" />
          ) : !recsApi.data?.items.length ? (
            <Empty title="No migration recommendations match these filters">
              <Wrench className="mx-auto mb-2 size-6 text-cyan" />
              Import cryptographic assets via Smart Discovery or Document Intelligence, then click Refresh Asset Analysis.
            </Empty>
          ) : (
            <div className="space-y-3">
              {recsApi.data.items.slice(0, 35).map((r) => {
                const isOpen = expandedId === r.id;
                return (
                  <div key={r.id} className="rounded-xl border border-line bg-surface/80 p-4 text-xs">
                    <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge color={RISK_COLORS[r.effective_priority] ?? "#64748B"}>
                            {fmt.label(r.effective_priority)} · {r.priority_score}
                          </Badge>
                          <Badge color={STATUS_BADGE[r.workflow_status] ?? "#64748B"}>{fmt.label(r.workflow_status)}</Badge>
                          <span className="rounded border border-line bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-cyan">
                            {r.current_algorithm} → {r.recommended_target}
                          </span>
                          {r.priority_override ? <Badge color="#A855F7">Manual Override</Badge> : null}
                          {r.approved_at ? <Badge color="#22C55E">Approved Plan</Badge> : null}
                        </div>
                        <div className="text-sm font-semibold text-ink">{r.asset_name}</div>
                        <div className="flex flex-wrap gap-3 text-[11px] text-ink-3">
                          <span>Standard: <strong className="text-ink-2">{r.target_standard || "NIST PQC"}</strong></span>
                          {r.supplier_name ? <span>Supplier: <strong className="text-ink-2">{r.supplier_name}</strong></span> : null}
                          {r.application_name ? <span>App: <strong className="text-ink-2">{r.application_name}</strong></span> : null}
                          <span className="font-mono">Est. {fmt.money(r.estimated_cost)} ({r.estimated_effort_hours}h)</span>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                        <Select
                          value={r.workflow_status}
                          onChange={(e) => patchRec(r.id, { workflow_status: e.target.value }, `Status set to ${fmt.label(e.target.value)}`)}
                          aria-label={`Status for ${r.asset_name}`}
                          className="h-8 text-xs"
                        >
                          {(recsApi.data?.workflow_statuses ?? []).map((ws) => (
                            <option key={ws} value={ws}>{fmt.label(ws)}</option>
                          ))}
                        </Select>
                        {canApprove && !r.approved_at ? (
                          <Button size="sm" variant="cyan" onClick={() => patchRec(r.id, { approve: true }, "Migration recommendation approved (live config unchanged)")}>
                            Approve Plan
                          </Button>
                        ) : null}
                        <Button size="sm" variant="secondary" onClick={() => setExpandedId(isOpen ? null : r.id)}>
                          <Gauge /> {isOpen ? "Hide Explainability" : "Explain Priority & Controls"}
                        </Button>
                      </div>
                    </div>

                    {isOpen ? (
                      <div className="mt-3 grid gap-4 border-t border-line-soft pt-3 lg:grid-cols-2">
                        <div className="space-y-2.5">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-3">
                            Factor Contribution Breakdown (Total {r.priority_score}/100)
                          </div>
                          {(r.priority_breakdown.factors ?? []).map((f) => (
                            <div key={f.factor} className="space-y-0.5">
                              <div className="flex justify-between text-[11px]">
                                <span className="text-ink-2">{f.label} ({f.weight_pct}% weight)</span>
                                <span className="font-mono text-ink">+{f.points} pts</span>
                              </div>
                              <ScoreBar value={f.points} max={Math.max(1, f.weight_pct)} color="#22D3EE" />
                            </div>
                          ))}
                          <div className="space-y-1 rounded-lg bg-surface-2/60 p-2.5 text-[11px] leading-relaxed">
                            <div><strong className="text-low">Observed Risk:</strong> {r.priority_breakdown.observed_risk}</div>
                            <div><strong className="text-cyan">Calculated Score:</strong> {r.priority_breakdown.calculated_risk}</div>
                            <div><strong className="text-warning">Assumed Info:</strong> {r.priority_breakdown.assumed_info}</div>
                            <div><strong className="text-critical">If Delayed:</strong> {r.priority_breakdown.delay_consequence}</div>
                            {r.priority_breakdown.missing_info?.length ? (
                              <div className="text-warning"><strong>Missing Info:</strong> {r.priority_breakdown.missing_info.join("; ")}</div>
                            ) : null}
                          </div>
                        </div>

                        <div className="space-y-2.5">
                          <div className="space-y-1.5 rounded-lg border border-line bg-surface-2/40 p-2.5 text-[11px]">
                            <div><strong>Compatibility & Trade-offs:</strong> {r.compatibility_notes}</div>
                            <div><strong>Validation Requirements:</strong> {r.validation_requirements}</div>
                            <div><strong>Rollback Considerations:</strong> {r.rollback_considerations}</div>
                            <div><strong>Completion Criteria:</strong> {r.completion_criteria}</div>
                          </div>

                          <div className="rounded-lg border border-line bg-surface-2/40 p-2.5 space-y-2">
                            <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">Owner &amp; Audited Manual Override</div>
                            <div className="flex gap-2">
                              <Input
                                placeholder="Assign owner (e.g. PKI Platform Lead)"
                                value={ownerDraft[r.id] ?? r.owner ?? ""}
                                onChange={(e) => setOwnerDraft((p) => ({ ...p, [r.id]: e.target.value }))}
                                className="h-8 text-xs"
                              />
                              <Button size="sm" variant="secondary" onClick={() => patchRec(r.id, { owner: ownerDraft[r.id] ?? r.owner ?? "" }, "Owner saved")}>
                                Save Owner
                              </Button>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <Select
                                value={overrideTarget[r.id] ?? r.priority_override ?? r.effective_priority}
                                onChange={(e) => setOverrideTarget((p) => ({ ...p, [r.id]: e.target.value }))}
                                className="h-8 text-xs"
                                aria-label="Override tier"
                              >
                                {["critical", "high", "medium", "low"].map((t) => (
                                  <option key={t} value={t}>Override: {fmt.label(t)}</option>
                                ))}
                              </Select>
                              <Input
                                placeholder="Audit justification (required min 5 chars)…"
                                value={overrideReason[r.id] ?? r.override_justification ?? ""}
                                onChange={(e) => setOverrideReason((p) => ({ ...p, [r.id]: e.target.value }))}
                                className="h-8 flex-1 text-xs"
                              />
                              <Button
                                size="sm"
                                variant="cyan"
                                onClick={() =>
                                  patchRec(
                                    r.id,
                                    {
                                      priority_override: overrideTarget[r.id] ?? r.effective_priority,
                                      override_justification: overrideReason[r.id] ?? r.override_justification ?? "",
                                    },
                                    "Manual priority override recorded in audit trail"
                                  )
                                }
                              >
                                Apply Override
                              </Button>
                            </div>
                          </div>
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : tab === "optimiser" ? (
        <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
          <Section className="min-w-0 overflow-hidden" title="HiGHS MILP Parameters" description="Exact Mixed-Integer Linear Programming via highspy">
            <div className="space-y-3 text-xs min-w-0">
              <div className="min-w-0">
                <div className="mb-1 text-ink-2">Optimisation Objective</div>
                <Select value={objective} onChange={(e) => setObjective(e.target.value)} aria-label="Optimisation objective" className="w-full min-w-0 max-w-full">
                  {Object.entries(OBJECTIVE_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>{v}</option>
                  ))}
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <div className="mb-1 text-ink-2">Horizon (months)</div>
                  <Input type="number" min={1} max={36} value={horizon} onChange={(e) => setHorizon(e.target.value)} />
                </div>
                <div>
                  <div className="mb-1 text-ink-2">Monthly capacity (hrs)</div>
                  <Input type="number" min={10} max={50000} value={capHours} onChange={(e) => setCapHours(e.target.value)} />
                </div>
              </div>
              <div>
                <div className="mb-1 text-ink-2">Total budget cap (leave empty for unconstrained)</div>
                <Input type="number" min={0} value={budgetLimit} onChange={(e) => setBudgetLimit(e.target.value)} />
              </div>
              <label className="flex items-center gap-2 text-ink-2">
                <input type="checkbox" checked={mustCrit} onChange={(e) => setMustCrit(e.target.checked)} />
                Mandate all Critical-priority assets (detects infeasibility if budget/hours insufficient)
              </label>
              <label className="flex items-center gap-2 text-ink-2">
                <input type="checkbox" checked={strictDeadlines} onChange={(e) => setStrictDeadlines(e.target.checked)} />
                Enforce strict asset deadlines as hard constraints
              </label>
              <Button className="w-full" onClick={runOptimiser} disabled={optBusy}>
                {optBusy ? <LoaderCircle className="animate-spin" /> : <Play />}
                Solve with HiGHS MILP
              </Button>
            </div>
          </Section>

          <div className="min-w-0 space-y-4">
            {!activeRun ? (
              <Empty title="Configure constraints and run the HiGHS solver">
                <Cpu className="mx-auto mb-2 size-6 text-cyan" />
                The solver outputs global optimality status, runtime in ms, budget/capacity utilisation, and constraint conflict diagnostics if infeasible.
              </Empty>
            ) : (
              <>
                <div
                  className={cn(
                    "rounded-xl border p-4 text-xs",
                    activeRun.solver_status === "infeasible" || activeRun.solver_status === "unavailable"
                      ? "border-critical/40 bg-critical/10"
                      : "border-cyan/35 bg-cyan/5"
                  )}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge color={activeRun.solver_status === "optimal" ? "#22C55E" : activeRun.solver_status === "infeasible" ? "#EF4444" : "#F59E0B"}>
                        {activeRun.solver_status.toUpperCase()}
                      </Badge>
                      <span className="font-semibold text-ink">{activeRun.solver_name}</span>
                    </div>
                    <span className="font-mono text-ink-2">{activeRun.solve_time_ms} ms · Obj: {activeRun.objective_value ?? "N/A"}</span>
                  </div>
                  <p className="mt-1.5 text-ink">{activeRun.solver_message}</p>
                  {activeRun.summary.infeasibility_conflicts?.length ? (
                    <div className="mt-2 space-y-1 text-critical">
                      <div className="font-semibold">Conflicting Constraints:</div>
                      {activeRun.summary.infeasibility_conflicts.map((c, i) => (
                        <div key={i}>• {c}</div>
                      ))}
                    </div>
                  ) : null}
                </div>

                {activeRun.summary.constraints_satisfied ? (
                  <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                    <StatCard label="Scheduled Cost" value={fmt.money(activeRun.summary.total_cost ?? 0)} sub={`Budget util: ${activeRun.summary.budget_utilisation_pct ?? 0}%`} accent="#22D3EE" />
                    <StatCard label="Calendar Makespan" value={`${activeRun.summary.total_months ?? 0} mo`} sub={`Resource util: ${activeRun.summary.resource_utilisation_pct ?? 0}%`} accent="#3B82F6" />
                    <StatCard label="Risk Reduction" value={`${activeRun.summary.expected_risk_reduction_pct ?? 0}%`} sub={`${activeRun.summary.selected_count ?? 0}/${activeRun.summary.total_candidates ?? 0} selected`} accent="#22C55E" />
                    <StatCard label="Critical Covered" value={`${activeRun.summary.critical_migrated ?? 0}/${activeRun.summary.critical_total ?? 0}`} sub="Hard constraints satisfied" accent="#A855F7" />
                  </div>
                ) : null}

                {activeRun.summary.mathematical_model ? (
                  <Section className="min-w-0 overflow-hidden" title="Mathematical Formulation" description={activeRun.summary.mathematical_model.decision_variables}>
                    <div className="space-y-1.5 text-xs text-ink-2">
                      <div><strong className="text-ink">Objective:</strong> {activeRun.summary.mathematical_model.objective}</div>
                      <div><strong className="text-ink">Constraints:</strong></div>
                      {activeRun.summary.mathematical_model.constraints.map((c, idx) => (
                        <div key={idx} className="pl-2">• {c}</div>
                      ))}
                    </div>
                  </Section>
                ) : null}

                {activeRun.schedule.length ? (
                  <Section className="min-w-0 overflow-hidden" title="HiGHS Optimal Migration Sequence" description={`${activeRun.schedule.length} scheduled asset migration(s)`}>
                    <div className="max-h-96 overflow-y-auto overflow-x-auto">
                      <table className="w-full text-xs">
                        <thead className="text-left text-[10px] uppercase text-ink-3">
                          <tr>
                            <th className="py-1.5">Month</th>
                            <th>Asset</th>
                            <th>Target Algorithm</th>
                            <th>Priority</th>
                            <th className="text-right">Effort</th>
                            <th className="text-right">Est. Cost</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line-soft">
                          {activeRun.schedule.map((row) => (
                            <tr key={row.recommendation_id}>
                              <td className="py-2 font-mono text-cyan">M{row.month}</td>
                              <td className="font-medium text-ink">{row.asset_name}</td>
                              <td className="font-mono text-ink-2">{row.recommended_target}</td>
                              <td><Badge color={RISK_COLORS[row.priority_tier] ?? "#64748B"}>{fmt.label(row.priority_tier)}</Badge></td>
                              <td className="text-right font-mono">{row.effort_hours}h</td>
                              <td className="text-right font-mono">{fmt.money(row.cost)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Section>
                ) : null}
              </>
            )}
          </div>
        </div>
      ) : (
        <Section title="Conversational Migration Copilot" description="Grounded in HiGHS optimisation results, inventory priorities, and budget scenarios">
          <div className="space-y-3">
            <div className="flex flex-wrap gap-1.5">
              {[
                "Which cryptographic assets should we migrate first?",
                "What is the cheapest feasible migration plan?",
                "What happens if our budget decreases by 20%?",
                "How much would accelerated migration cost?",
                "Which applications are blocked?",
              ].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => askCopilot(prompt)}
                  className="rounded-full border border-line bg-surface-2/60 px-3 py-1 text-[11px] text-ink-2 hover:border-cyan/50 hover:text-cyan"
                >
                  {prompt}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <Input
                placeholder="Ask the Migration Copilot about HiGHS schedules, budgets, dependencies, or PQC standards…"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") askCopilot(); }}
              />
              <Button variant="cyan" onClick={() => askCopilot()} disabled={aiBusy || !question.trim()}>
                {aiBusy ? <LoaderCircle className="animate-spin" /> : <Sparkles />} Ask Copilot
              </Button>
            </div>
            {aiAns ? (
              <div className="rounded-xl border border-line bg-surface-2/40 p-4">
                <AiStructuredAnswer
                  answer={aiAns.answer}
                  mode={aiAns.mode}
                  provider={aiAns.provider}
                  model={aiAns.model}
                  usedFallback={aiAns.used_fallback}
                  fallbackReason={aiAns.fallback_reason}
                  facts={aiAns.facts}
                  assumptions={aiAns.assumptions}
                  predictions={aiAns.predictions}
                  optimisationResults={aiAns.optimisation_results}
                  recommendations={aiAns.recommendations}
                  missingInfo={aiAns.missing_info}
                  citations={aiAns.citations}
                  references={aiAns.references}
                  notice={aiAns.notice}
                />
              </div>
            ) : null}
          </div>
        </Section>
      )}
    </div>
  );
}
