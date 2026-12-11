"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, LoaderCircle, Send, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { AiAnswer, AiMode, AiProposedAction, AiStatus } from "@/lib/types";
import { Sheet } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AiStructuredAnswer } from "@/components/ai-structured-answer";
import { cn } from "@/lib/utils";

const MODES: { key: AiMode; label: string }[] = [
  { key: "beginner", label: "Beginner" },
  { key: "analyst", label: "Analyst" },
  { key: "executive", label: "Executive" },
];

export function AnalystPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { data: suggestions } = useApi<string[]>(open ? "/api/analyst/suggestions" : null);
  const { data: aiStatus } = useApi<AiStatus>(open ? "/api/ai/status" : null);
  const [selectedMode, setSelectedMode] = React.useState<AiMode | null>(null);
  const [q, setQ] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [history, setHistory] = React.useState<AiAnswer[]>([]);
  const [feedbackMap, setFeedbackMap] = React.useState<Record<number, string>>({});

  const mode: AiMode = selectedMode ?? aiStatus?.preferred_ai_mode ?? "beginner";

  const changeMode = async (m: AiMode) => {
    setSelectedMode(m);
    try {
      await api.put("/api/ai/preferences", { preferred_ai_mode: m });
    } catch {
      // non-fatal preference save
    }
  };

  const ask = async (question: string) => {
    const clean = question.trim();
    if (!clean || busy) return;
    setBusy(true);
    try {
      const convId = history[history.length - 1]?.conversation_id;
      const r = await api.post<AiAnswer>("/api/ai/ask", { question: clean, mode, conversation_id: convId });
      setHistory((prev) => [...prev, r]);
      setQ("");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to answer");
    } finally {
      setBusy(false);
    }
  };

  const runAction = async (a: AiProposedAction) => {
    try {
      if (a.method === "POST") await api.post(a.endpoint, {});
      toast.success(`Executed: ${a.label}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };

  const handleFeedback = async (msgId: number, val: "up" | "down") => {
    try {
      await api.post(`/api/ai/messages/${msgId}/feedback`, { feedback: val });
      setFeedbackMap((p) => ({ ...p, [msgId]: val }));
    } catch {
      toast.error("Could not save feedback");
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title="Quantum Nexus AI"
      description={
        aiStatus
          ? aiStatus.external_llm_available
            ? `External LLM (${aiStatus.active_provider}) + RAG`
            : "Deterministic Grounded RAG — workspace records & NIST/CISA/NSA standards"
          : "Grounded in workspace & PQC standards"
      }
      width="max-w-2xl"
    >
      <div className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2 rounded-lg border border-line bg-surface-2/60 p-1.5">
          <div className="flex items-center gap-1.5">
            <span className="px-1.5 text-[11px] font-medium text-ink-2">Mode</span>
            {MODES.map((m) => (
              <button
                key={m.key}
                type="button"
                onClick={() => changeMode(m.key)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors",
                  mode === m.key ? "bg-cyan/15 text-cyan" : "text-ink-2 hover:text-ink"
                )}
              >
                {m.label}
              </button>
            ))}
          </div>
          <Link
            href="/assistant"
            onClick={() => onOpenChange(false)}
            className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-2 py-1 text-[11px] font-medium text-cyan hover:border-cyan/40"
          >
            Full view <ArrowUpRight className="size-3" />
          </Link>
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-ink-3">
            <Sparkles className="size-3 text-cyan" /> Suggested queries
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(suggestions ?? []).slice(0, 5).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => ask(s)}
                className="rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 text-left text-xs text-ink-2 transition-colors hover:border-cyan/40 hover:text-ink"
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto py-1">
          {!history.length ? (
            <div className="rounded-xl border border-dashed border-line p-4 text-xs text-ink-2">
              Ask about quantum readiness, NIST FIPS 203/204/205 standards, RSA/ECC exposure, supplier risk drivers, or missing evidence. Facts are strictly separated from assumptions.
            </div>
          ) : (
            history.map((item, idx) => (
              <div key={idx} className="space-y-2 rounded-xl border border-line bg-surface/90 p-3.5">
                <div className="border-b border-line-soft pb-2 text-xs font-medium text-ink">
                  {item.question}
                </div>
                <AiStructuredAnswer
                  answer={item.answer}
                  mode={item.mode}
                  provider={item.provider}
                  model={item.model}
                  usedFallback={item.used_fallback}
                  fallbackReason={item.fallback_reason}
                  facts={item.facts}
                  assumptions={item.assumptions}
                  predictions={item.predictions}
                  optimisationResults={item.optimisation_results}
                  calculatedResults={item.calculated_results}
                  recommendations={item.recommendations}
                  missingInfo={item.missing_info}
                  learnMore={item.learn_more}
                  citations={item.citations}
                  references={item.references}
                  proposedActions={item.proposed_actions}
                  notice={item.notice}
                  messageId={item.message_id}
                  feedback={item.message_id ? feedbackMap[item.message_id] ?? "" : ""}
                  onFeedback={handleFeedback}
                  onRunAction={runAction}
                  onNavigate={() => onOpenChange(false)}
                />
              </div>
            ))
          )}
          {busy ? (
            <div className="flex items-center gap-2 rounded-xl border border-line bg-surface p-3 text-xs text-ink-2">
              <LoaderCircle className="size-4 animate-spin text-cyan" /> Retrieving workspace records &amp; authoritative PQC sources…
            </div>
          ) : null}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(q);
          }}
          className="flex gap-2 border-t border-line pt-3"
        >
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask in plain English or name a supplier…" disabled={busy} />
          <Button type="submit" disabled={busy || !q.trim()} aria-label="Ask AI Assistant">
            <Send className="size-4" />
          </Button>
        </form>
      </div>
    </Sheet>
  );
}
