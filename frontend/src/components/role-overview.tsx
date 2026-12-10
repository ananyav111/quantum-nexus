"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Briefcase, Compass, Eye, FileCheck2, ShieldAlert, SlidersHorizontal, UserCheck } from "lucide-react";
import type { EventRow, Metrics, SupplierRow } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { describeConfidence, describeRisk } from "@/lib/glossary";
import { Badge } from "@/components/ui/badge";
import { useMe } from "@/components/app-shell";

export type LensKey = "executive" | "ciso" | "analyst" | "procurement" | "admin";

const ROLE_TO_LENS: Record<string, LensKey> = {
  cio: "executive",
  ciso: "ciso",
  security_analyst: "analyst",
  tprm_manager: "procurement",
  org_admin: "admin",
  platform_admin: "ciso",
  consultant: "executive",
};

const LENS_META: Record<LensKey, { label: string; badge: string; icon: React.ElementType; focus: string }> = {
  executive: {
    label: "Executive / CEO",
    badge: "Business & Board View",
    icon: Briefcase,
    focus: "Focuses on business services at risk, financial impact of delaying upgrades, and migration approvals.",
  },
  ciso: {
    label: "CISO Command",
    badge: "Security Leadership",
    icon: ShieldAlert,
    focus: "Balances ecosystem exposure, critical supplier bottlenecks, evidence trustworthiness, and remediation waves.",
  },
  analyst: {
    label: "Security Analyst",
    badge: "Technical & Evidence",
    icon: FileCheck2,
    focus: "Highlights unverified evidence, conflicting claims, open RSA/ECC inventory, and long-lived HNDL records.",
  },
  procurement: {
    label: "Procurement / TPRM",
    badge: "Supplier Onboarding",
    icon: UserCheck,
    focus: "Tracks unassessed supplier coverage gaps, supplier invitations, and deeper-tier visibility.",
  },
  admin: {
    label: "Org Administrator",
    badge: "Governance & Setup",
    icon: SlidersHorizontal,
    focus: "Monitors workspace coverage, model configuration, user permissions, and audit posture.",
  },
};

export function RoleDashboardLens({
  metrics,
  financial,
  topRisky,
  recentEvents,
  migrationSummary,
}: {
  metrics: Metrics;
  financial: { planned: number; reactive: number; delayed: number; currency: string };
  topRisky: SupplierRow[];
  recentEvents: EventRow[];
  migrationSummary: { plan_id: number; name: string; status: string; total_cost: number; total_effort: number; residual_risk_pct: number } | null;
}) {
  const { me } = useMe();
  const defaultLens: LensKey = ROLE_TO_LENS[me?.role ?? "ciso"] ?? "ciso";
  const [selectedLens, setSelectedLens] = React.useState<LensKey | null>(null);
  const lens = selectedLens ?? defaultLens;
  const meta = LENS_META[lens];
  const Icon = meta.icon;
  const canPreview = me && ["ciso", "platform_admin", "consultant", "org_admin"].includes(me.role);
  const top = topRisky[0];
  const openDrift = recentEvents.filter((e) => e.status === "open").length;

  const cards = React.useMemo(() => {
    if (lens === "executive") {
      return {
        highlights: [
          {
            label: "Business services exposed",
            value: `${metrics.critical_downstream_services} critical services`,
            note: "Services reachable from suppliers with vulnerable or unknown encryption.",
            href: "/network",
            cta: "View ecosystem impact",
          },
          {
            label: "Cost of delaying upgrades",
            value: fmt.money(Math.max(0, financial.delayed - financial.planned), financial.currency),
            note: `${fmt.money(financial.planned, financial.currency)} planned vs ${fmt.money(financial.delayed, financial.currency)} delayed (model estimate).`,
            href: "/financial",
            cta: "Review financial case",
          },
          {
            label: "Migration plan status",
            value: migrationSummary ? `${fmt.label(migrationSummary.status)} · ${migrationSummary.residual_risk_pct}% residual` : "Not generated yet",
            note: migrationSummary ? migrationSummary.name : "Generate a dependency-aware roadmap for executive sign-off.",
            href: "/upgrade-priorities",
            cta: "Open upgrade plan",
          },
        ],
      };
    }
    if (lens === "analyst") {
      return {
        highlights: [
          {
            label: "Open legacy cryptography",
            value: `${fmt.num(metrics.open_vulnerable_assets)} assets`,
            note: "RSA, ECC, or DH assets not yet upgraded to quantum-safe alternatives.",
            href: "/evidence?tab=inventory",
            cta: "Inspect CBOM inventory",
          },
          {
            label: "Evidence reliability gaps",
            value: `${metrics.suppliers_incomplete_evidence} suppliers`,
            note: `Average evidence confidence is ${metrics.avg_confidence.toFixed(0)}/100 (${describeConfidence(metrics.avg_confidence, metrics.avg_confidence >= 80 ? "high" : metrics.avg_confidence >= 55 ? "medium" : "low").headline}).`,
            href: "/confidence",
            cta: "Verify evidence & contradictions",
          },
          {
            label: "Urgent HNDL records",
            value: `${metrics.hndl_sensitive_assets} assets`,
            note: "Long-lived data where upgrade + retention time exceeds the quantum scenario.",
            href: "/record-lifetime",
            cta: "Review Mosca analysis",
          },
        ],
      };
    }
    if (lens === "procurement") {
      return {
        highlights: [
          {
            label: "Suppliers awaiting assessment",
            value: `${metrics.unassessed_suppliers} pending`,
            note: `${metrics.assessment_coverage_pct}% of ${metrics.total_suppliers} suppliers have any readiness evidence.`,
            href: "/suppliers?status=not_yet_assessed",
            cta: "Invite & onboard suppliers",
          },
          {
            label: "Multi-tier blind spots",
            value: `${metrics.supplier_tiers} supplier tiers`,
            note: `${metrics.shared_dependencies} shared upstream providers feed multiple partners.`,
            href: "/network",
            cta: "Trace multi-tier chain",
          },
          {
            label: "Top supplier to follow up",
            value: top ? top.name : "—",
            note: top ? `${describeRisk(top.risk_score, top.risk_category).headline} · ${top.top_action}` : "No suppliers yet.",
            href: top ? `/suppliers/${top.id}` : "/suppliers",
            cta: "Open supplier passport",
          },
        ],
      };
    }
    if (lens === "admin") {
      return {
        highlights: [
          {
            label: "Active workspace",
            value: me?.organisation?.name ?? "Workspace",
            note: `Industry: ${me?.organisation?.industry ?? "Configured"} · ${metrics.total_suppliers} tracked suppliers.`,
            href: "/settings?tab=workspaces",
            cta: "Manage workspaces",
          },
          {
            label: "Model & scoring weights",
            value: "Configurable (8 factors)",
            note: "Adjust risk weights, CRQC horizon (Z), confidence decay, and drift scan schedule.",
            href: "/settings?tab=model",
            cta: "Configure models",
          },
          {
            label: "Users & access governance",
            value: `${me?.role_label ?? "Administrator"}`,
            note: "8 RBAC roles with strict workspace isolation and audit logging.",
            href: "/settings?tab=users",
            cta: "Manage users & roles",
          },
        ],
      };
    }
    return {
      highlights: [
        {
          label: "Highest-risk dependency",
          value: top ? `${top.name}` : "—",
          note: top ? `${describeRisk(top.risk_score, top.risk_category).headline} (${top.risk_score.toFixed(0)}/100) · confidence ${top.confidence_level}` : "No suppliers",
          href: top ? `/suppliers/${top.id}` : "/risk",
          cta: "Inspect passport",
        },
        {
          label: "Open drift & warning events",
          value: `${openDrift} active alert(s)`,
          note: "Detects expired proof, failing TLS tests, missed milestones, and new exposures.",
          href: "/drift",
          cta: "Triage monitoring",
        },
        {
          label: "Planned risk reduction",
          value: migrationSummary ? `${100 - migrationSummary.residual_risk_pct}% reduced` : "Plan pending",
          note: migrationSummary ? `${fmt.num(migrationSummary.total_effort)} engineering hours scheduled` : "Run MILP optimisation to prioritise upgrades.",
          href: "/upgrade-priorities",
          cta: "Open roadmap",
        },
      ],
    };
  }, [lens, metrics, financial, top, openDrift, migrationSummary, me]);

  return (
    <div className="mb-6 rounded-[var(--radius-card)] border border-line bg-surface/80 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="grid size-8 place-items-center rounded-lg border border-cyan/30 bg-cyan/10 text-cyan">
            <Icon className="size-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold">{meta.label}</span>
              <Badge color="#22D3EE" dot={false}>{meta.badge}</Badge>
            </div>
            <p className="text-xs text-ink-2">{meta.focus}</p>
          </div>
        </div>
        {canPreview ? (
          <div className="flex flex-wrap items-center gap-1">
            <span className="mr-1 flex items-center gap-1 text-[11px] text-ink-3"><Eye className="size-3" /> Role view:</span>
            {(Object.keys(LENS_META) as LensKey[]).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setSelectedLens(k)}
                className={
                  lens === k
                    ? "rounded-md border border-cyan/40 bg-cyan/15 px-2 py-1 text-[11px] font-medium text-cyan"
                    : "rounded-md border border-line bg-surface-2/50 px-2 py-1 text-[11px] text-ink-2 hover:text-ink"
                }
              >
                {LENS_META[k].label.split(" ")[0]}
              </button>
            ))}
          </div>
        ) : null}
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        {cards.highlights.map((h) => (
          <Link key={h.label} href={h.href} className="group flex flex-col justify-between rounded-xl border border-line-soft bg-surface-2/40 p-3.5 transition-colors hover:border-cyan/40 hover:bg-surface-2/70">
            <div>
              <div className="text-[11px] font-medium uppercase tracking-wider text-ink-3">{h.label}</div>
              <div className="mt-1 text-base font-semibold text-ink">{h.value}</div>
              <p className="mt-1 text-xs leading-relaxed text-ink-2">{h.note}</p>
            </div>
            <div className="mt-2.5 flex items-center gap-1 text-xs font-medium text-cyan">
              <span>{h.cta}</span>
              <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}

const WORKFLOW_STEPS = [
  { n: "01", title: "Discover", desc: "Add suppliers & import inventories", href: "/suppliers" },
  { n: "02", title: "Assess", desc: "Check evidence trust & data lifespan", href: "/confidence" },
  { n: "03", title: "Understand", desc: "See network blast radius & ranking", href: "/network" },
  { n: "04", title: "Act", desc: "Plan upgrades & simulate scenarios", href: "/upgrade-priorities" },
  { n: "05", title: "Monitor", desc: "Track changes & expiring proof", href: "/drift" },
];

export function GuidedWorkflowStrip() {
  return (
    <div className="mb-6 rounded-[var(--radius-card)] border border-line bg-surface/60 p-3">
      <div className="mb-2 flex items-center gap-2 px-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-3">
        <Compass className="size-3.5 text-cyan" /> Guided workspace workflow
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {WORKFLOW_STEPS.map((s) => (
          <Link key={s.n} href={s.href} className="group flex items-start gap-2.5 rounded-lg border border-line-soft bg-surface-2/40 px-3 py-2 transition-colors hover:border-cyan/40 hover:bg-surface-2">
            <span className="mt-0.5 rounded border border-cyan/30 bg-cyan/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-cyan">{s.n}</span>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-ink group-hover:text-cyan">{s.title}</div>
              <div className="truncate text-[11px] text-ink-3">{s.desc}</div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
