"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  FlaskConical,
  Layers,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useApi } from "@/lib/api";
import type { DigitalTwinResponse } from "@/lib/types";
import { RISK_COLORS, cn, fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { DemoBanner, Empty, ErrorState, Loading, PageHeader, ScoreBar, Section, StatCard } from "@/components/qn";

export default function DigitalTwinPage() {
  const [view, setView] = React.useState<"executive" | "technical" | "simulation">("executive");
  const [scenarioId, setScenarioId] = React.useState<string>("");
  const endpoint = scenarioId ? `/api/predictive/digital-twin?scenario_id=${scenarioId}` : "/api/predictive/digital-twin";
  const { data, loading, error, reload } = useApi<DigitalTwinResponse>(endpoint);

  if (loading && !data) return <Loading label="Synchronising live Digital Twin from workspace graph" />;
  if (error || !data) return <ErrorState error={error ?? "Digital Twin unavailable"} retry={reload} />;

  const s = data.summary;

  return (
    <div>
      <PageHeader
        kicker="Feature #33 · Quantum Readiness Digital Twin"
        title={`${data.organisation} — Living Ecosystem Twin`}
        description={`Real-time mirror of ${data.industry} business services, critical applications, suppliers, cryptographic assets, evidence coverage, and what-if overlays.`}
        actions={
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-line bg-surface/80 p-1">
            {[
              { id: "executive", label: "Executive View", icon: Layers },
              { id: "technical", label: "Technical View", icon: Cpu },
              { id: "simulation", label: "Simulation View", icon: FlaskConical },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setView(item.id as typeof view)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
                    view === item.id ? "bg-cyan/15 text-cyan border border-cyan/40" : "text-ink-2 hover:text-ink"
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
      <DemoBanner show={data.is_demo} />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="PQC Asset Readiness"
          value={`${s.readiness_pct}%`}
          sub={`${s.pqc_ready_assets} ready · ${s.vulnerable_crypto_open} open vulnerable`}
          icon={ShieldCheck}
          accent="#22C55E"
        />
        <StatCard
          label="Ecosystem Avg Risk"
          value={s.avg_risk.toFixed(1)}
          sub={`Avg evidence conf: ${s.avg_confidence.toFixed(0)}/100`}
          icon={Activity}
          accent="#EF4444"
        />
        <StatCard
          label="Mapped Ecosystem"
          value={`${s.suppliers_total} Sup · ${s.applications_total} App · ${s.services_total} Svc`}
          sub={`${data.edges.length} directed dependency edge(s)`}
          icon={Layers}
          accent="#22D3EE"
        />
        <StatCard
          label="Early Warnings & Evidence"
          value={`${s.open_early_warnings} Open Alerts`}
          sub={`Evidence tasks approved: ${s.evidence_completion_pct}%`}
          icon={AlertTriangle}
          accent="#F59E0B"
          href="/predictive"
        />
      </div>

      {view === "executive" ? (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-3">
            {[
              { key: "supplier", title: "Tiered Suppliers", items: data.layers.supplier, empty: "No suppliers registered yet." },
              { key: "application", title: "Business Applications", items: data.layers.application, empty: "No applications mapped yet." },
              { key: "business_service", title: "Critical Business Services", items: data.layers.business_service, empty: "No business services mapped yet." },
            ].map((col) => (
              <Section key={col.key} title={col.title} description={`${col.items.length} node(s) tracked`}>
                {!col.items.length ? (
                  <p className="text-xs text-ink-3">{col.empty}</p>
                ) : (
                  <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
                    {col.items.slice(0, 12).map((node) => (
                      <div key={node.entity_id} className="rounded-lg border border-line bg-surface-2/50 p-2.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-medium text-ink">{node.name}</span>
                          <Badge color={RISK_COLORS[node.risk_category] ?? "#64748B"}>{node.combined_risk.toFixed(0)}</Badge>
                        </div>
                        <div className="mt-1 flex items-center justify-between text-[11px] text-ink-3">
                          <span>Criticality {node.criticality}/5</span>
                          <span>Direct {node.direct_risk} · Indirect {node.indirect_risk}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Section>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Section title="Active Early Warnings" description="Real-time alerts from live workspace records" action={<Link href="/predictive" className="text-xs text-cyan hover:underline">Manage all →</Link>}>
              {!data.early_warnings.length ? (
                <p className="text-xs text-ink-3">No open early warning alerts detected.</p>
              ) : (
                <div className="space-y-2">
                  {data.early_warnings.slice(0, 5).map((ew) => (
                    <div key={ew.id} className="rounded-lg border border-line bg-surface-2/40 p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-ink">{ew.title}</span>
                        <Badge color={RISK_COLORS[ew.severity] ?? "#F59E0B"}>{fmt.label(ew.severity)}</Badge>
                      </div>
                      <p className="mt-1 text-[11px] text-ink-2">{ew.recommended_action}</p>
                    </div>
                  ))}
                </div>
              )}
            </Section>

            <Section title="6-Month Predictive Outlook" description={data.forecast.sufficient_data ? "Statistical + rule-based outlook" : "Data-sufficiency gate active"} action={<Link href="/predictive?tab=forecast" className="text-xs text-cyan hover:underline">Details →</Link>}>
              <div className="space-y-2.5 text-xs">
                <div className={cn("rounded-lg border p-3", data.forecast.sufficient_data ? "border-cyan/30 bg-cyan/5" : "border-warning/35 bg-warning/10 text-warning")}>
                  <div className="flex items-center gap-1.5 font-semibold">
                    <TrendingUp className="size-3.5" />
                    <span>{data.forecast.sufficient_data ? `Confidence: ${fmt.label(data.forecast.confidence_level)}` : "Insufficient Historical Snapshots"}</span>
                  </div>
                  <p className="mt-1 leading-relaxed">{data.forecast.summary}</p>
                </div>
                {data.forecast.forecasts.slice(0, 3).map((f) => (
                  <div key={f.key} className="rounded-lg border border-line bg-surface-2/40 p-2.5">
                    <div className="font-medium text-ink">{f.title}</div>
                    <div className="mt-0.5 text-[11px] text-ink-2">{f.prediction}</div>
                  </div>
                ))}
              </div>
            </Section>
          </div>
        </div>
      ) : view === "technical" ? (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <Section title="Cryptographic Algorithm Footprint" description={`${s.crypto_assets_total} inventory + approved discovery record(s)`}>
              {!data.algorithms.length ? (
                <p className="text-xs text-ink-3">No cryptographic algorithms discovered or recorded yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.algorithms.map((alg) => (
                    <div key={alg.algorithm} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-2 font-mono text-ink">
                          {alg.algorithm}
                          <Badge color={alg.quantum_vulnerable ? "#EF4444" : "#22C55E"}>
                            {alg.quantum_vulnerable ? "Quantum-Vulnerable" : "Resistant / Symmetric"}
                          </Badge>
                        </span>
                        <span className="font-mono text-ink-2">{alg.count} asset(s)</span>
                      </div>
                      <ScoreBar
                        value={alg.count}
                        max={Math.max(1, ...data.algorithms.map((x) => x.count))}
                        color={alg.quantum_vulnerable ? "#EF4444" : "#22C55E"}
                      />
                    </div>
                  ))}
                </div>
              )}
            </Section>

            <Section title="Highest-Risk Cascading Dependency Paths" description="Simple-path attenuated propagation (cycle-safe, non-double-counting)">
              {!data.high_risk_paths.length ? (
                <p className="text-xs text-ink-3">No high-risk multi-hop dependency paths currently triggered.</p>
              ) : (
                <div className="space-y-2">
                  {data.high_risk_paths.map((p, idx) => (
                    <div key={idx} className="rounded-lg border border-line bg-surface-2/50 p-2.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="flex flex-wrap items-center gap-1 font-medium text-ink">
                          {p.path_names.map((nm, i) => (
                            <React.Fragment key={`${nm}-${i}`}>
                              {i > 0 ? <ArrowRight className="size-3 text-ink-3" /> : null}
                              <span>{nm}</span>
                            </React.Fragment>
                          ))}
                        </span>
                        <Badge color="#A855F7">+{p.propagated_risk} pts</Badge>
                      </div>
                      <div className="mt-1 text-[11px] text-ink-3">
                        Target: {p.target_name} ({p.target_type.replace("_", " ")}) · Source driver: {p.source_name}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/75 p-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-ink-2">Compare live ecosystem against saved scenario:</span>
              <Select value={scenarioId} onChange={(e) => setScenarioId(e.target.value)} aria-label="Saved simulation scenario">
                <option value="">Select a saved What-If scenario…</option>
                {data.saved_scenarios.map((scn) => (
                  <option key={scn.id} value={String(scn.id)}>{scn.name}</option>
                ))}
              </Select>
            </div>
            <Link href="/simulator">
              <Button size="sm" variant="cyan">
                <Sparkles /> Build / Save Scenarios in Simulator
              </Button>
            </Link>
          </div>

          {!data.simulation_overlay ? (
            <Empty title="Select a saved scenario to preview simulated twin deltas">
              <FlaskConical className="mx-auto mb-2 size-6 text-cyan" />
              Save scenarios in the What-If Simulator, then select one above to compare live baseline vs simulated outcomes without altering production records.
            </Empty>
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-purple-500/40 bg-purple-500/10 p-4 text-xs">
                <div className="flex flex-wrap items-center gap-2 font-semibold text-purple-200">
                  <Badge color="#A855F7">SIMULATED OVERLAY · NON-PERSISTENT</Badge>
                  <span>{data.simulation_overlay.name}</span>
                </div>
                <p className="mt-1.5 text-ink-2">{data.simulation_overlay.disclaimer}</p>
                <ul className="mt-2 space-y-1 text-ink">
                  {data.simulation_overlay.notes.map((n, i) => (
                    <li key={i}>• {n}</li>
                  ))}
                </ul>
              </div>

              {data.simulation_overlay.disrupted_services.length > 0 ? (
                <div className="rounded-xl border border-critical/35 bg-critical/10 p-3 text-xs text-critical">
                  <strong>Disrupted Services / Applications in Simulation:</strong> {data.simulation_overlay.disrupted_services.join(", ")}
                </div>
              ) : null}

              <Section title="Simulated vs Baseline Supplier Posture" description="Only suppliers affected by this simulation scenario are shown">
                {!data.simulation_overlay.supplier_deltas.length ? (
                  <p className="text-xs text-ink-3">No supplier risk scores shifted materially under this scenario.</p>
                ) : (
                  <div className="space-y-1.5">
                    {data.simulation_overlay.supplier_deltas.map((d) => (
                      <div key={d.supplier_id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2 text-xs">
                        <span className="font-medium text-ink">{d.name}</span>
                        <div className="flex items-center gap-2 font-mono">
                          <span className="text-ink-3">{d.baseline.toFixed(1)}</span>
                          <ArrowRight className="size-3 text-ink-3" />
                          <span className="font-semibold text-ink">{d.simulated.toFixed(1)}</span>
                          <span className={cn("w-14 text-right", d.delta > 0 ? "text-critical" : "text-verified")}>
                            {d.delta > 0 ? "+" : ""}{d.delta}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Section>
            </div>
          )}
        </div>
      )}

      <p className="mt-5 text-[11px] text-ink-3">{data.disclaimer}</p>
    </div>
  );
}
