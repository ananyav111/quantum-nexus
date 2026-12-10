"use client";

import * as React from "react";
import Link from "next/link";
import { AlertTriangle, FlaskConical, Inbox, LoaderCircle } from "lucide-react";
import { motion } from "framer-motion";
import { Badge } from "@/components/ui/badge";
import { Tip } from "@/components/ui/tooltip";
import { CONF_COLORS, RISK_COLORS, STATUS_META, cn, fmt } from "@/lib/utils";

export function StatusBadge({ status }: { status: string }) {
  const m = STATUS_META[status] ?? { label: fmt.label(status), color: "#64748B" };
  return <Badge color={m.color}>{m.label}</Badge>;
}

export function RiskBadge({ category, score }: { category: string; score?: number }) {
  const c = RISK_COLORS[category] ?? RISK_COLORS.unknown;
  return (
    <Badge color={c}>
      {fmt.label(category)}
      {score !== undefined ? <span className="tabular font-mono opacity-90">{score.toFixed(1)}</span> : null}
    </Badge>
  );
}

export function ConfidenceBadge({ level, score }: { level: string; score?: number }) {
  const c = CONF_COLORS[level] ?? CONF_COLORS.unknown;
  return (
    <Badge color={c} className="border-dashed">
      {fmt.label(level)} conf.
      {score !== undefined ? <span className="tabular font-mono opacity-90">{score.toFixed(0)}</span> : null}
    </Badge>
  );
}

export function TierBadge({ tier }: { tier: number | null | undefined }) {
  if (!tier) return null;
  return <span className="inline-flex rounded border border-line bg-surface-2 px-1.5 py-0.5 font-mono text-[10px] text-ink-2">T{tier}</span>;
}

export function ScoreBar({ value, color, max = 100, className }: { value: number; color?: string; max?: number; className?: string }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-surface-3", className)}>
      <div className="h-full rounded-full" style={{ width: `${pct}%`, backgroundColor: color ?? "#22D3EE" }} />
    </div>
  );
}

export function PageHeader({ title, kicker, description, actions, challenge }: { title: string; kicker?: string; description?: string; actions?: React.ReactNode; challenge?: string }) {
  return (
    <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div>
        <div className="mb-1 flex items-center gap-2">
          {kicker ? <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan">{kicker}</span> : null}
          {challenge ? <span className="rounded border border-cyan/30 bg-cyan/10 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-cyan">Challenge area · {challenge}</span> : null}
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description ? <p className="mt-1 max-w-3xl text-sm text-ink-2">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function StatCard({ label, value, sub, icon: Icon, accent = "#22D3EE", href, tip, delay = 0 }: { label: string; value: React.ReactNode; sub?: React.ReactNode; icon?: React.ElementType; accent?: string; href?: string; tip?: string; delay?: number }) {
  const inner = (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay }}
      className="group relative h-full overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface/80 p-4 transition-colors hover:border-line hover:bg-surface-2/60"
    >
      <div className="absolute inset-x-0 top-0 h-px" style={{ background: `linear-gradient(90deg, transparent, ${accent}, transparent)` }} />
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-wider text-ink-2">{label}</span>
        {Icon ? <Icon className="size-4" style={{ color: accent }} /> : null}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular tracking-tight">{value}</div>
      {sub ? <div className="mt-1 text-xs text-ink-2">{sub}</div> : null}
    </motion.div>
  );
  const wrapped = href ? <Link href={href} className="block h-full">{inner}</Link> : inner;
  return tip ? <Tip content={tip}><div className="h-full">{wrapped}</div></Tip> : wrapped;
}

export function DemoBanner({ show = true }: { show?: boolean }) {
  if (!show) return null;
  return (
    <div className="mb-5 flex items-center gap-2 rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
      <FlaskConical className="size-3.5 shrink-0" />
      <span>
        <b>Demonstration data.</b> Apex National Bank and its suppliers are fictional. Scan, test and discovery results marked “demo”/“simulated” are synthetic — not real assessments of any company.
      </span>
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex min-h-[240px] items-center justify-center gap-2 text-sm text-ink-2">
      <LoaderCircle className="size-4 animate-spin text-cyan" /> {label}…
    </div>
  );
}

export function ErrorState({ error, retry }: { error: string; retry?: () => void }) {
  return (
    <div className="flex min-h-[200px] flex-col items-center justify-center gap-3 rounded-xl border border-critical/30 bg-critical/5 p-6 text-center text-sm">
      <AlertTriangle className="size-5 text-critical" />
      <p className="text-ink-2">{error}</p>
      {retry ? (
        <button onClick={retry} className="text-xs text-cyan underline">
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="flex min-h-[140px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line p-6 text-center">
      <Inbox className="size-5 text-ink-3" />
      <p className="text-sm font-medium">{title}</p>
      {children ? <div className="text-xs text-ink-2">{children}</div> : null}
    </div>
  );
}

export function Kv({ k, v, mono }: { k: string; v: React.ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-line-soft py-1.5 text-xs last:border-0">
      <span className="text-ink-2">{k}</span>
      <span className={cn("text-right text-ink", mono && "font-mono tabular")}>{v}</span>
    </div>
  );
}

/** Accessible horizontal bar list (label + value always visible; colour is secondary). */
export function BarList({ items, total, onClick }: { items: { key: string; label: string; value: number; color: string }[]; total?: number; onClick?: (key: string) => void }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  const sum = total ?? items.reduce((a, b) => a + b.value, 0);
  return (
    <div className="space-y-2">
      {items.map((i) => (
        <button key={i.key} type="button" onClick={onClick ? () => onClick(i.key) : undefined} className={cn("group block w-full text-left", onClick && "cursor-pointer")}>
          <div className="mb-1 flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 text-ink-2 group-hover:text-ink">
              <span className="size-2 rounded-sm" style={{ backgroundColor: i.color }} />
              {i.label}
            </span>
            <span className="tabular font-mono text-ink">
              {i.value}
              <span className="ml-1.5 text-ink-3">{sum ? Math.round((100 * i.value) / sum) : 0}%</span>
            </span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-surface-3">
            <div className="h-full rounded-full transition-all" style={{ width: `${(100 * i.value) / max}%`, backgroundColor: i.color }} />
          </div>
        </button>
      ))}
    </div>
  );
}

/** Segmented single bar (status mix) with legend below. */
export function SegmentBar({ items }: { items: { key: string; label: string; value: number; color: string }[] }) {
  const sum = items.reduce((a, b) => a + b.value, 0) || 1;
  return (
    <div>
      <div className="flex h-3 w-full gap-[2px] overflow-hidden rounded-full">
        {items.filter((i) => i.value > 0).map((i) => (
          <Tip key={i.key} content={`${i.label}: ${i.value} (${Math.round((100 * i.value) / sum)}%)`}>
            <div className="h-full first:rounded-l-full last:rounded-r-full" style={{ width: `${(100 * i.value) / sum}%`, backgroundColor: i.color }} />
          </Tip>
        ))}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5">
        {items.map((i) => (
          <div key={i.key} className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 text-ink-2">
              <span className="size-2 rounded-sm" style={{ backgroundColor: i.color }} />
              {i.label}
            </span>
            <span className="tabular font-mono">{i.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ChartTooltip({ active, payload, label, formatter }: { active?: boolean; payload?: { name?: string; value?: number | string; color?: string; dataKey?: string }[]; label?: string | number; formatter?: (v: number | string, name: string) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-surface-3/95 px-3 py-2 text-xs shadow-xl">
      {label !== undefined ? <div className="mb-1 font-medium text-ink">{label}</div> : null}
      {payload.map((p, i) => (
        <div key={i} className="flex items-center gap-2 text-ink-2">
          <span className="size-2 rounded-sm" style={{ backgroundColor: p.color }} />
          <span>{p.name}</span>
          <span className="ml-auto pl-3 font-mono tabular text-ink">{formatter ? formatter(p.value ?? "", p.name ?? "") : p.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Section({ title, description, children, action, className }: { title: string; description?: React.ReactNode; children: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-[var(--radius-card)] border border-line bg-surface/80", className)}>
      <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-2">
        <div>
          <h3 className="text-sm font-semibold tracking-tight">{title}</h3>
          {description ? <p className="mt-0.5 text-xs text-ink-2">{description}</p> : null}
        </div>
        {action}
      </div>
      <div className="px-5 pb-5 pt-1">{children}</div>
    </div>
  );
}

export function CritDots({ value }: { value: number }) {
  return (
    <span className="inline-flex gap-0.5" aria-label={`Criticality ${value} of 5`} title={`Criticality ${value}/5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className="h-2.5 w-1 rounded-sm" style={{ backgroundColor: i <= value ? (value >= 5 ? "#EF4444" : value >= 4 ? "#F97316" : "#3B82F6") : "#27364B" }} />
      ))}
    </span>
  );
}
