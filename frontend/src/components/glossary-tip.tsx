"use client";

import * as React from "react";
import { ChevronDown, ChevronRight, HelpCircle, Info, Sparkles } from "lucide-react";
import { GLOSSARY } from "@/lib/glossary";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export type UxMode = "guided" | "technical";

const STORAGE_KEY = "qn_ux_mode";
const listeners = new Set<() => void>();
let cachedMode: UxMode | null = null;

function readStoredMode(): UxMode {
  if (cachedMode) return cachedMode;
  if (typeof window === "undefined") return "guided";
  const raw = window.localStorage.getItem(STORAGE_KEY);
  cachedMode = raw === "technical" ? "technical" : "guided";
  return cachedMode;
}

export function setUxMode(mode: UxMode) {
  cachedMode = mode;
  if (typeof window !== "undefined") {
    window.localStorage.setItem(STORAGE_KEY, mode);
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useUxMode(): [UxMode, (m: UxMode) => void] {
  const mode = React.useSyncExternalStore<UxMode>(subscribe, readStoredMode, (): UxMode => "guided");
  return [mode, setUxMode];
}

/** Inline glossary tooltip that keeps beginner explanations accessible without clutter. */
export function TermTip({
  term,
  label,
  className,
}: {
  term: keyof typeof GLOSSARY;
  label?: React.ReactNode;
  className?: string;
}) {
  const entry = GLOSSARY[term];
  if (!entry) return <>{label ?? term}</>;

  return (
    <Tip
      content={
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-ink">{entry.label}</span>
            {entry.standard ? <span className="rounded bg-cyan/15 px-1.5 py-0.5 font-mono text-[10px] text-cyan">{entry.standard}</span> : null}
          </div>
          <p className="leading-relaxed text-ink-2">{entry.plain}</p>
          <p className="border-t border-line pt-1 text-[11px] text-ink-3">{entry.technical}</p>
        </div>
      }
    >
      <span className={cn("inline-flex cursor-help items-center gap-1 border-b border-dotted border-ink-3/60", className)}>
        <span>{label ?? entry.label}</span>
        <HelpCircle className="size-3 text-cyan/80" />
      </span>
    </Tip>
  );
}

/** Progressive disclosure panel: stays collapsed in Guided mode and expands in Technical mode. */
export function TechnicalDisclosure({
  title = "Technical methodology & raw details",
  summary,
  children,
  className,
}: {
  title?: string;
  summary?: string;
  children: React.ReactNode;
  className?: string;
}) {
  const [mode] = useUxMode();
  const [manualOpen, setManualOpen] = React.useState<boolean | null>(null);
  const open = manualOpen ?? mode === "technical";

  return (
    <div className={cn("rounded-xl border border-line bg-surface-2/40", className)}>
      <button
        type="button"
        onClick={() => setManualOpen(!open)}
        className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-xs hover:bg-surface-2/60"
      >
        <div className="flex items-center gap-2">
          <Info className="size-3.5 text-cyan" />
          <span className="font-medium text-ink">{title}</span>
          {summary && !open ? <span className="hidden text-ink-3 sm:inline">— {summary}</span> : null}
        </div>
        <span className="flex items-center gap-1 text-[11px] text-cyan">
          {open ? "Hide" : "Learn more"}
          {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        </span>
      </button>
      {open ? <div className="border-t border-line-soft px-4 py-3 text-xs text-ink-2">{children}</div> : null}
    </div>
  );
}

export function PlainCallout({ title, children }: { title: string; children: React.ReactNode }) {
  const [mode] = useUxMode();
  if (mode === "technical") return null;
  return (
    <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-cyan/25 bg-cyan/5 px-4 py-3 text-xs text-ink-2">
      <Sparkles className="mt-0.5 size-4 shrink-0 text-cyan" />
      <div>
        <span className="font-semibold text-ink">{title}: </span>
        {children}
      </div>
    </div>
  );
}
