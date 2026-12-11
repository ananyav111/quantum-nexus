"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  Check,
  CheckCircle2,
  Compass,
  Copy,
  ExternalLink,
  HelpCircle,
  Lightbulb,
  ThumbsDown,
  ThumbsUp,
  TrendingUp,
} from "lucide-react";
import { toast } from "sonner";
import type { AiCitation, AiMode, AiProposedAction, AiWorkspaceRef } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface StructuredAnswerProps {
  answer: string;
  mode: AiMode;
  provider?: string;
  model?: string;
  usedFallback?: boolean;
  fallbackReason?: string;
  facts?: string[];
  assumptions?: string[];
  predictions?: string[];
  optimisationResults?: string[];
  calculatedResults?: string[];
  recommendations?: string[];
  missingInfo?: string[];
  learnMore?: { term: string; explanation: string }[];
  citations?: AiCitation[];
  references?: AiWorkspaceRef[];
  proposedActions?: AiProposedAction[];
  notice?: string;
  feedback?: string;
  messageId?: number;
  onFeedback?: (msgId: number, val: "up" | "down") => void;
  onRunAction?: (a: AiProposedAction) => void;
  onNavigate?: () => void;
}

const MODE_BADGE: Record<AiMode, { label: string; color: string }> = {
  beginner: { label: "Beginner Mode", color: "#22C55E" },
  analyst: { label: "Analyst Mode", color: "#22D3EE" },
  executive: { label: "Executive Mode", color: "#A855F7" },
};

export function AiStructuredAnswer({
  answer,
  mode,
  provider,
  model,
  usedFallback,
  fallbackReason,
  facts = [],
  assumptions = [],
  predictions = [],
  optimisationResults = [],
  calculatedResults = [],
  recommendations = [],
  missingInfo = [],
  learnMore = [],
  citations = [],
  references = [],
  proposedActions = [],
  notice,
  feedback = "",
  messageId,
  onFeedback,
  onRunAction,
  onNavigate,
}: StructuredAnswerProps) {
  const [copied, setCopied] = React.useState(false);
  const [showRaw, setShowRaw] = React.useState(false);

  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(answer);
      setCopied(true);
      toast.success("Copied response");
      setTimeout(() => setCopied(false), 1800);
    } catch {
      toast.error("Clipboard access unavailable");
    }
  };

  const mMeta = MODE_BADGE[mode] ?? MODE_BADGE.beginner;
  const hasStructured = facts.length > 0 || assumptions.length > 0 || predictions.length > 0 || optimisationResults.length > 0 || calculatedResults.length > 0 || recommendations.length > 0 || missingInfo.length > 0;

  return (
    <div className="space-y-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge color={mMeta.color}>{mMeta.label}</Badge>
          {provider ? (
            <span className="rounded border border-line bg-surface-2 px-1.5 py-0.5 font-mono text-[10px] text-ink-2">
              {provider}
              {model ? ` · ${model}` : ""}
            </span>
          ) : null}
          {usedFallback ? <Badge color="#F59E0B">Deterministic Fallback</Badge> : null}
        </div>
        <div className="flex items-center gap-1">
          {hasStructured ? (
            <button
              type="button"
              onClick={() => setShowRaw((v) => !v)}
              className="rounded px-1.5 py-0.5 text-[11px] text-ink-3 hover:bg-surface-2 hover:text-ink"
            >
              {showRaw ? "Structured view" : "Full narrative"}
            </button>
          ) : null}
          <button
            type="button"
            onClick={copyText}
            title="Copy answer"
            className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-ink-3 hover:bg-surface-2 hover:text-ink"
          >
            {copied ? <Check className="size-3 text-low" /> : <Copy className="size-3" />}
          </button>
          {messageId && onFeedback ? (
            <>
              <button
                type="button"
                onClick={() => onFeedback(messageId, "up")}
                title="Helpful"
                className={cn(
                  "rounded p-1 hover:bg-surface-2",
                  feedback === "up" ? "text-low" : "text-ink-3 hover:text-ink"
                )}
              >
                <ThumbsUp className="size-3" />
              </button>
              <button
                type="button"
                onClick={() => onFeedback(messageId, "down")}
                title="Needs improvement"
                className={cn(
                  "rounded p-1 hover:bg-surface-2",
                  feedback === "down" ? "text-critical" : "text-ink-3 hover:text-ink"
                )}
              >
                <ThumbsDown className="size-3" />
              </button>
            </>
          ) : null}
        </div>
      </div>

      {usedFallback && fallbackReason ? (
        <div className="rounded-md border border-warning/30 bg-warning/10 px-2.5 py-1.5 text-[11px] text-warning">
          {fallbackReason}
        </div>
      ) : null}

      {!hasStructured || showRaw ? (
        <div className="whitespace-pre-wrap rounded-lg border border-line bg-surface-2/50 p-3 leading-relaxed text-ink">
          {answer}
        </div>
      ) : (
        <div className="space-y-2">
          {facts.length > 0 ? (
            <div className="rounded-lg border border-low/25 bg-low/5 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-low">
                <CheckCircle2 className="size-3.5" />
                <span>Verified Facts</span>
              </div>
              <ul className="space-y-1 text-ink">
                {facts.map((f, i) => (
                  <li key={i} className="leading-relaxed">
                    • {f}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {calculatedResults.length > 0 ? (
            <div className="rounded-lg border border-cyan/35 bg-cyan/10 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-cyan">
                <TrendingUp className="size-3.5" />
                <span>Calculated Scorecard Metrics</span>
              </div>
              <ul className="space-y-1 text-ink">
                {calculatedResults.map((c, i) => (
                  <li key={i} className="leading-relaxed">
                    • {c}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {optimisationResults.length > 0 ? (
            <div className="rounded-lg border border-primary/35 bg-primary/10 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-blue-300">
                <TrendingUp className="size-3.5" />
                <span>HiGHS Optimisation &amp; Budget Outputs</span>
              </div>
              <ul className="space-y-1 text-ink">
                {optimisationResults.map((o, i) => (
                  <li key={i} className="leading-relaxed">
                    • {o}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {predictions.length > 0 ? (
            <div className="rounded-lg border border-purple-500/30 bg-purple-500/10 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-purple-300">
                <TrendingUp className="size-3.5" />
                <span>Predictive Outlook &amp; Simulated Estimates</span>
              </div>
              <ul className="space-y-1 text-ink">
                {predictions.map((p, i) => (
                  <li key={i} className="leading-relaxed">
                    • {p}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {assumptions.length > 0 ? (
            <div className="rounded-lg border border-dashed border-warning/35 bg-warning/5 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-warning">
                <AlertCircle className="size-3.5" />
                <span>Assumptions (Not Yet Proven)</span>
              </div>
              <ul className="space-y-1 text-ink-2">
                {assumptions.map((a, i) => (
                  <li key={i} className="leading-relaxed">
                    • {a}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {missingInfo.length > 0 ? (
            <div className="rounded-lg border border-line bg-surface-2/60 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-ink-2">
                <HelpCircle className="size-3.5 text-ink-3" />
                <span>Missing Information &amp; Evidence Gaps</span>
              </div>
              <ul className="space-y-1 text-ink-2">
                {missingInfo.map((m, i) => (
                  <li key={i} className="leading-relaxed">
                    • {m}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {recommendations.length > 0 ? (
            <div className="rounded-lg border border-cyan/30 bg-cyan/5 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-cyan">
                <Lightbulb className="size-3.5" />
                <span>Recommended Actions</span>
              </div>
              <ul className="space-y-1 text-ink">
                {recommendations.map((r, i) => (
                  <li key={i} className="leading-relaxed">
                    • {r}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {learnMore.length > 0 ? (
            <div className="rounded-lg border border-line-soft bg-surface/60 p-2.5">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-ink-2">
                <BookOpen className="size-3.5 text-cyan" />
                <span>Learn More (Key Terms)</span>
              </div>
              <div className="space-y-1.5">
                {learnMore.map((item) => (
                  <div key={item.term} className="text-[11px] leading-relaxed text-ink-2">
                    <span className="font-semibold text-ink">{item.term}:</span> {item.explanation}
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {citations.length > 0 ? (
        <div className="pt-1">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-ink-3">Authoritative Citations</div>
          <div className="flex flex-wrap gap-1.5">
            {citations.slice(0, 4).map((c, idx) => (
              <a
                key={`${c.title}-${idx}`}
                href={c.source_url || "#"}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded border border-line bg-surface-2/80 px-2 py-0.5 text-[11px] text-ink-2 hover:border-cyan/40 hover:text-cyan"
                title={`${c.publisher} · v${c.version} · ${c.section}`}
              >
                <span className="max-w-[200px] truncate">{c.title}</span>
                <span className="text-[10px] text-ink-3">({c.section})</span>
                {c.source_url ? <ExternalLink className="size-2.5 shrink-0" /> : null}
              </a>
            ))}
          </div>
        </div>
      ) : null}

      {references.length > 0 ? (
        <div className="pt-1">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-ink-3">Workspace Records</div>
          <div className="flex flex-wrap gap-1.5">
            {references.map((r, idx) => (
              <Link
                key={`${r.link}-${idx}`}
                href={r.link}
                onClick={onNavigate}
                className="inline-flex items-center gap-1 rounded border border-line bg-surface px-2 py-0.5 text-[11px] text-cyan hover:border-cyan/50"
              >
                <Compass className="size-2.5" />
                {r.label}
              </Link>
            ))}
          </div>
        </div>
      ) : null}

      {proposedActions.length > 0 && onRunAction ? (
        <div className="space-y-1.5 border-t border-line-soft pt-2">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-warning">
            Proposed Actions (Human Approval Required)
          </div>
          {proposedActions.map((a, i) => (
            <div key={i} className="flex items-center justify-between gap-2 rounded-lg border border-warning/30 bg-warning/5 px-2.5 py-2">
              <span className="text-ink">{a.label}</span>
              <Button size="sm" variant="cyan" onClick={() => onRunAction(a)}>
                Approve
              </Button>
            </div>
          ))}
        </div>
      ) : null}

      {notice ? <div className="text-[10px] text-ink-3">{notice}</div> : null}
    </div>
  );
}
