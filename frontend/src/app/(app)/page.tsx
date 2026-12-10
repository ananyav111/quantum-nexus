"use client";

import Link from "next/link";
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, AlertTriangle, ArrowRight, Boxes, DollarSign, FileDown, Gauge, Layers, RefreshCw, ShieldAlert, Users } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import type { EventRow, Factor, IndustryProfile, Metrics, SupplierRow } from "@/lib/types";
import { CONF_COLORS, RISK_COLORS, SEVERITY_COLORS, STATUS_META, TIER_SEQ, fmt } from "@/lib/utils";
import { describeConfidence, describeRisk } from "@/lib/glossary";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { TermTip, useUxMode } from "@/components/glossary-tip";
import { GuidedWorkflowStrip, RoleDashboardLens } from "@/components/role-overview";
import { BarList, ChartTooltip, CritDots, DemoBanner, ErrorState, Loading, PageHeader, RiskBadge, ScoreBar, Section, SegmentBar, StatCard, StatusBadge, TierBadge } from "@/components/qn";

interface Overview {
  organisation: string;
  is_demo: boolean;
  industry_profile?: IndustryProfile;
  metrics: Metrics;
  financial_exposure: { planned: number; reactive: number; delayed: number; currency: string };
  top_risky: (SupplierRow & { top_factors: Factor[] })[];
  critical_alerts: (SupplierRow & { reason: string })[];
  recent_events: EventRow[];
  recommended_actions: { priority: number; action: string; link: string }[];
  trend: { date: string; avg_risk: number; avg_confidence: number; migration_progress: number; critical: number; high: number; is_demo: boolean }[];
  migration_summary: { plan_id: number; name: string; status: string; total_cost: number; total_effort: number; residual_risk_pct: number; risk_reduced_by_month: Record<string, number> } | null;
}

export default function OverviewPage() {
  const { data, error, loading, reload } = useApi<Overview>("/api/overview");
  const [uxMode] = useUxMode();
  if (loading && !data) return <Loading label="Computing ecosystem posture" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  const m = data.metrics;
  const fe = data.financial_exposure;

  const scan = async () => {
    const r = await api.post<{ created: number; candidates: number }>("/api/monitoring/scan");
    toast.success(`Drift scan complete — ${r.created} new event(s) from ${r.candidates} checks`);
    reload();
  };

  const statusItems = Object.entries(STATUS_META).map(([k, v]) => ({ key: k, label: v.label, value: m.status_distribution[k] ?? 0, color: v.color }));
  const riskItems = ["critical", "high", "medium", "low"].map((k) => ({ key: k, label: fmt.label(k), value: m.risk_distribution[k] ?? 0, color: RISK_COLORS[k] }));
  const tierItems = Object.entries(m.tier_distribution).map(([k, v], i) => ({ key: k, label: k, value: v, color: TIER_SEQ[Math.min(i + 1, TIER_SEQ.length - 1)] }));
  const confItems = ["high", "medium", "low", "unknown"].map((k) => ({ key: k, label: fmt.label(k), value: m.confidence_distribution[k] ?? 0, color: CONF_COLORS[k] }));
  const top = data.top_risky[0];
  const atRiskSuppliers = (m.risk_distribution.critical ?? 0) + (m.risk_distribution.high ?? 0);
  const confSummary = describeConfidence(m.avg_confidence, m.avg_confidence >= 80 ? "high" : m.avg_confidence >= 55 ? "medium" : "low");

  return (
    <div>
      <PageHeader
        kicker="Command centre"
        title={`${data.organisation} — quantum readiness`}
        description="Ecosystem-wide exposure across suppliers, sub-suppliers and the business services that depend on them."
        actions={
          <>
            <Button variant="secondary" onClick={scan}><RefreshCw /> Run drift scan</Button>
            <Button onClick={() => download("/api/reports/executive.pdf")}><FileDown /> Executive report</Button>
          </>
        }
      />
      <DemoBanner show={data.is_demo} />

      {data.industry_profile ? (
        <div className="mb-4 flex flex-col gap-2 rounded-xl border border-line bg-surface/70 px-4 py-3 text-xs md:flex-row md:items-center md:justify-between">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold uppercase tracking-wider text-cyan">Industry profile: {data.industry_profile.label}</span>
              <span className="text-ink-3">·</span>
              <span className="text-ink-2">{data.industry_profile.hndl_focus}</span>
            </div>
            <p className="mt-1 text-ink-2">{data.industry_profile.impact_explanation}</p>
          </div>
          <Link href="/settings?tab=industry" className="shrink-0 text-xs font-medium text-cyan hover:underline">
            Configure industry →
          </Link>
        </div>
      ) : null}

      <RoleDashboardLens
        metrics={m}
        financial={fe}
        topRisky={data.top_risky}
        recentEvents={data.recent_events}
        migrationSummary={data.migration_summary}
      />

      {m.total_suppliers === 0 ? (
        <div className="mb-6 flex flex-col gap-3 rounded-[var(--radius-card)] border border-cyan/30 bg-cyan/5 p-5 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-cyan">Workspace initialized</div>
            <div className="mt-1 text-base font-semibold text-ink">{data.organisation} is ready for supplier discovery</div>
            <p className="mt-1 text-xs text-ink-2">
              {m.business_services} starter business services and {m.applications} applications have been initialized for {data.industry_profile?.label ?? "your industry"}. Add suppliers or import a CSV to begin scoring readiness and blast radius.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href="/suppliers"><Button>Add or import suppliers <ArrowRight /></Button></Link>
            <Link href="/network"><Button variant="secondary">View starter network</Button></Link>
          </div>
        </div>
      ) : null}

      {/* 6 Level-1 Executive Questions */}
      <div className="mb-6 grid gap-3 rounded-[var(--radius-card)] border border-line bg-gradient-to-br from-surface via-surface to-primary/5 p-5 md:grid-cols-2 xl:grid-cols-3">
        {[
          {
            q: "How quantum-ready is our organisation?",
            a: `${m.migration_progress_pct.toFixed(0)}% of vulnerable cryptography migrated (${m.status_distribution.verified_ready ?? 0} verified-ready suppliers out of ${m.total_suppliers}).`,
            href: "/upgrade-priorities",
          },
          {
            q: "How many suppliers are at risk?",
            a: `${atRiskSuppliers} suppliers rated Critical or High risk (${m.unassessed_suppliers} still unassessed and treated conservatively).`,
            href: "/suppliers",
          },
          {
            q: "Which suppliers are most dangerous?",
            a: top ? `${top.name} (${describeRisk(top.risk_score, top.risk_category).headline.toLowerCase()}, ${top.risk_score.toFixed(0)}/100), followed by ${data.top_risky.slice(1, 3).map((s) => s.name).join(", ")}.` : "—",
            href: "/risk",
          },
          {
            q: "How reliable is our information?",
            a: `${confSummary.headline} (${m.avg_confidence.toFixed(0)}/100 avg); ${m.suppliers_incomplete_evidence} suppliers have low or unknown proof.`,
            href: "/confidence",
          },
          {
            q: "What is the potential business impact?",
            a: `${m.critical_downstream_services} critical services potentially affected; ${fmt.money(fe.planned, fe.currency)} planned vs ${fmt.money(fe.delayed, fe.currency)} if delayed.`,
            href: "/financial",
          },
          {
            q: "What should we do next?",
            a: data.recommended_actions[0]?.action ?? "Review critical suppliers and schedule remediation waves.",
            href: data.recommended_actions[0]?.link ?? "/upgrade-priorities",
          },
        ].map((x) => (
          <Link key={x.q} href={x.href} className="group rounded-xl border border-transparent p-2.5 transition-colors hover:border-line-soft hover:bg-surface-2/60">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-cyan">{x.q}</div>
            <div className="mt-1.5 text-sm leading-snug text-ink">{x.a}</div>
            <div className="mt-1.5 flex items-center gap-1 text-[11px] text-ink-3 group-hover:text-cyan">Explore <ArrowRight className="size-3" /></div>
          </Link>
        ))}
      </div>

      {uxMode === "guided" ? <GuidedWorkflowStrip /> : null}

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <StatCard delay={0} label="Total suppliers" value={m.total_suppliers} sub={`${m.supplier_tiers} tiers · ${m.shared_dependencies} shared`} icon={Users} href="/suppliers" accent="#3B82F6" />
        <StatCard delay={0.04} label="Assessed suppliers" value={m.assessed_suppliers} sub={`${m.assessment_coverage_pct}% coverage · ${m.unassessed_suppliers} pending`} icon={Layers} href="/suppliers?status=not_yet_assessed" accent="#22D3EE" />
        <StatCard delay={0.08} label="Vulnerable assets" value={fmt.num(m.open_vulnerable_assets)} sub={`of ${fmt.num(m.crypto_assets)} cryptographic assets`} icon={Boxes} href="/evidence?tab=inventory" accent="#EF4444" tip="Digital locks (such as RSA or ECC) still active across suppliers that future quantum computers could break." />
        <StatCard delay={0.12} label="Critical dependencies" value={m.high_risk_dependencies} sub={`${m.critical_downstream_services} critical services potentially affected`} icon={ShieldAlert} href="/risk" accent="#F97316" tip="Suppliers rated Critical or High risk, and the count of criticality ≥4 applications/services reachable from suppliers with open vulnerable or unknown cryptography." />
        <StatCard delay={0.16} label="Avg evidence confidence" value={`${m.avg_confidence.toFixed(0)}/100`} sub={`${m.confidence_distribution.high ?? 0} high · ${m.confidence_distribution.unknown ?? 0} unknown`} icon={Gauge} href="/confidence" accent="#F59E0B" tip="Measures how fresh, complete, and independently verified supplier proof is—kept separate from risk so missing evidence never looks safe." />
        <StatCard delay={0.2} label="Est. financial exposure" value={fmt.money(fe.planned, fe.currency)} sub={`Planned scenario · delayed ${fmt.money(fe.delayed, fe.currency)}`} icon={DollarSign} href="/financial" accent="#22C55E" tip="Scenario estimate from editable assumptions on the Financial Exposure page. Not a forecast." />
      </div>

      <div className="mb-6 grid gap-4 xl:grid-cols-3">
        <Section title="Supplier readiness distribution" description="Evidence-based status — a declaration alone never yields Verified Ready">
          <SegmentBar items={statusItems} />
        </Section>
        <Section title="Risk distribution" description="Configurable weighted model (0–100)">
          <BarList items={riskItems} />
          <div className="mt-4 border-t border-line pt-3">
            <div className="mb-2 text-[11px] uppercase tracking-wider text-ink-3">Evidence confidence</div>
            <BarList items={confItems} />
          </div>
        </Section>
        <Section title="Supplier tier breakdown" description="Multi-tier visibility: unassessed suppliers concentrate in deeper tiers">
          <BarList items={tierItems} />
          <div className="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-3 text-center">
            <div><div className="text-lg font-semibold tabular">{m.graph_edges}</div><div className="text-[10px] uppercase text-ink-3">Dependencies</div></div>
            <div><div className="text-lg font-semibold tabular">{m.business_services}</div><div className="text-[10px] uppercase text-ink-3">Business services</div></div>
            <div><div className="text-lg font-semibold tabular">{m.hndl_sensitive_assets}</div><div className="text-[10px] uppercase text-ink-3"><TermTip term="hndl" label="HNDL-urgent" /></div></div>
          </div>
        </Section>
      </div>

      <div className="mb-6 grid gap-4 xl:grid-cols-3">
        <Section className="xl:col-span-2" title="Risk & confidence trend" description={data.trend.some((t) => t.is_demo) ? "Earlier points are synthetic demo history; latest point computed live" : "Daily snapshots"}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.trend} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => new Date(d).toLocaleDateString("en-GB", { month: "short" })} tickLine={false} axisLine={false} />
                <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                <Tooltip content={<ChartTooltip />} />
                <Legend iconType="plainline" wrapperStyle={{ fontSize: 11, color: "#94A3B8" }} />
                <Line type="monotone" dataKey="avg_risk" name="Avg risk" stroke="#EC4899" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="avg_confidence" name="Avg confidence" stroke="#3B82F6" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="migration_progress" name="Migration progress %" stroke="#0891B2" strokeWidth={2} dot={false} strokeDasharray="4 3" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Migration progress" description={data.migration_summary ? data.migration_summary.name : "No plan yet"} action={<Link href="/upgrade-priorities" className="text-xs text-cyan">Open plan →</Link>}>
          <div className="mb-3 flex items-end justify-between">
            <div>
              <div className="text-3xl font-semibold tabular">{m.migration_progress_pct.toFixed(1)}%</div>
              <div className="text-xs text-ink-2">of vulnerable assets migrated (in-progress counts half)</div>
            </div>
            <div className="text-right text-xs text-ink-2">
              <div><span className="font-mono text-ink">{m.migrated_assets}</span> migrated</div>
              <div><span className="font-mono text-ink">{m.in_progress_assets}</span> in progress</div>
            </div>
          </div>
          <ScoreBar value={m.migration_progress_pct} color="#22C55E" />
          {data.migration_summary ? (
            <>
              <div className="mt-4 h-28">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={Object.entries(data.migration_summary.risk_reduced_by_month).map(([k, v]) => ({ month: `M${k}`, v }))} margin={{ top: 4, right: 4, left: -28, bottom: 0 }}>
                    <XAxis dataKey="month" tickLine={false} axisLine={false} />
                    <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                    <Tooltip content={<ChartTooltip formatter={(v) => `${v}%`} />} />
                    <Area type="monotone" dataKey="v" name="Planned risk reduction" stroke="#22D3EE" fill="#22D3EE22" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 grid grid-cols-3 gap-2 text-center text-xs">
                <div><div className="font-mono text-ink">{fmt.money(data.migration_summary.total_cost)}</div><div className="text-ink-3">Planned cost</div></div>
                <div><div className="font-mono text-ink">{fmt.num(data.migration_summary.total_effort)} h</div><div className="text-ink-3">Effort</div></div>
                <div><div className="font-mono text-ink">{data.migration_summary.residual_risk_pct}%</div><div className="text-ink-3">Residual at horizon</div></div>
              </div>
            </>
          ) : null}
        </Section>
      </div>

      <div className="mb-6 grid gap-4 xl:grid-cols-2">
        <Section title="Top five risky suppliers" description="Click to open the Supplier Quantum Passport" action={<Link href="/risk" className="text-xs text-cyan">Full ranking →</Link>}>
          {data.top_risky.length ? (
            <div className="divide-y divide-line-soft">
              {data.top_risky.map((s, i) => (
                <Link key={s.id} href={`/suppliers/${s.id}`} className="flex items-center gap-3 py-2.5 hover:bg-surface-2/40">
                  <span className="w-5 font-mono text-xs text-ink-3">{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 text-sm font-medium"><span className="truncate">{s.name}</span> <TierBadge tier={s.tier} /> <CritDots value={s.criticality} /></div>
                    <div className="mt-0.5 truncate text-[11px] text-ink-3">
                      {uxMode === "guided" ? `${describeRisk(s.risk_score, s.risk_category).headline} · ` : ""}Drivers: {s.top_factors.map((f) => f.label.toLowerCase()).join(" · ")}
                    </div>
                  </div>
                  <StatusBadge status={s.status} />
                  <RiskBadge category={s.risk_category} score={s.risk_score} />
                </Link>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-line p-4 text-xs text-ink-2">
              No suppliers added yet. <Link href="/suppliers" className="text-cyan underline">Add or import suppliers</Link> to compute risk rankings.
            </div>
          )}
        </Section>
        <Section title="Critical supplier alerts" description="Critical risk or high-risk dependency status">
          {data.critical_alerts.length ? (
            <div className="space-y-2">
              {data.critical_alerts.map((s) => (
                <Link key={s.id} href={`/suppliers/${s.id}`} className="flex items-start gap-3 rounded-lg border border-critical/20 bg-critical/5 p-3 hover:bg-critical/10">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-critical" />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium">{s.name}</div>
                    <div className="text-[11px] text-ink-2">{s.reason}</div>
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-line p-4 text-xs text-ink-2">No critical supplier alerts active in this workspace.</div>
          )}
        </Section>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="Recommended next actions" description="Derived from current scores, evidence gaps and drift">
          <ol className="space-y-2">
            {data.recommended_actions.map((a, i) => (
              <li key={i}>
                <Link href={a.link} className="flex items-center gap-3 rounded-lg border border-line bg-surface-2/40 px-3 py-2.5 text-sm hover:border-cyan/40">
                  <span className="grid size-6 shrink-0 place-items-center rounded-full bg-cyan/15 font-mono text-xs text-cyan">{i + 1}</span>
                  <span className="flex-1">{a.action}</span>
                  <Badge color={a.priority === 1 ? "#EF4444" : a.priority === 2 ? "#F59E0B" : "#3B82F6"}>P{a.priority}</Badge>
                </Link>
              </li>
            ))}
          </ol>
        </Section>
        <Section title="Recently detected changes" description="Quantum Readiness Drift Detector" action={<Link href="/drift" className="text-xs text-cyan">All events →</Link>}>
          {data.recent_events.length ? (
            <div className="space-y-1">
              {data.recent_events.map((e) => (
                <div key={e.id} className="flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-surface-2/40">
                  <Activity className="mt-0.5 size-4 shrink-0" style={{ color: SEVERITY_COLORS[e.severity] }} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm">{e.title}</div>
                    <div className="text-[11px] text-ink-3">{fmt.label(e.event_type)} · {fmt.ago(e.detected_at)} · {e.status}{e.is_demo ? " · demo" : ""}</div>
                  </div>
                  <Badge color={SEVERITY_COLORS[e.severity]}>{e.severity}</Badge>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-line p-4 text-xs text-ink-2">No drift or monitoring events recorded yet.</div>
          )}
        </Section>
      </div>
    </div>
  );
}
