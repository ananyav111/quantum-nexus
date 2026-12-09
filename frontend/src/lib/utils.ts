import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const fmt = {
  num: (v: number | null | undefined, digits = 0) =>
    v === null || v === undefined || Number.isNaN(v) ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits }),
  money: (v: number | null | undefined, currency = "USD", compact = true) =>
    v === null || v === undefined
      ? "—"
      : new Intl.NumberFormat("en-US", { style: "currency", currency, notation: compact ? "compact" : "standard", maximumFractionDigits: compact ? 1 : 0 }).format(v),
  pct: (v: number | null | undefined, digits = 0) => (v === null || v === undefined ? "—" : `${v.toFixed(digits)}%`),
  date: (v: string | null | undefined) => (v ? new Date(v).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "—"),
  datetime: (v: string | null | undefined) =>
    v ? new Date(v).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—",
  label: (v: string | null | undefined) => (v ? v.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "—"),
  ago: (v: string | null | undefined) => {
    if (!v) return "—";
    const d = (Date.now() - new Date(v).getTime()) / 86400000;
    if (d < 0) return `in ${Math.ceil(-d)}d`;
    if (d < 1) return "today";
    if (d < 60) return `${Math.floor(d)}d ago`;
    return `${Math.floor(d / 30)}mo ago`;
  },
};

/** Status colours used consistently across the product (always paired with a text label). */
export const RISK_COLORS: Record<string, string> = {
  critical: "#EF4444",
  high: "#F97316",
  medium: "#F59E0B",
  low: "#22C55E",
  unknown: "#64748B",
};

export const CONF_COLORS: Record<string, string> = {
  high: "#22C55E",
  medium: "#F59E0B",
  low: "#EF4444",
  unknown: "#64748B",
};

export const STATUS_META: Record<string, { label: string; color: string }> = {
  verified_ready: { label: "Verified Ready", color: "#22C55E" },
  migration_in_progress: { label: "Migration in Progress", color: "#3B82F6" },
  classical_crypto_detected: { label: "Classical Crypto Detected", color: "#F97316" },
  evidence_incomplete: { label: "Evidence Incomplete", color: "#F59E0B" },
  high_risk_dependency: { label: "High-Risk Dependency", color: "#EF4444" },
  reassessment_required: { label: "Reassessment Required", color: "#A78BFA" },
  not_yet_assessed: { label: "Not Yet Assessed", color: "#64748B" },
};

export const SEVERITY_COLORS: Record<string, string> = {
  critical: "#EF4444",
  high: "#EF4444",
  medium: "#F59E0B",
  low: "#3B82F6",
  info: "#64748B",
};

/** Validated categorical order for dark surface (see dataviz validator): blue, pink, teal, violet. */
export const CATEGORICAL = ["#3B82F6", "#EC4899", "#0891B2", "#8B5CF6"];

export const TIER_SEQ = ["#93C5FD", "#60A5FA", "#3B82F6", "#1D4ED8", "#1E3A8A", "#172554"];
