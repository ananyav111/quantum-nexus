"use client";

import * as React from "react";
import Link from "next/link";
import { Bot, Send, ShieldQuestion } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import { Sheet } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface Answer {
  question: string;
  intent: string;
  answer: string;
  references: { type: string; id: number; label: string; link: string }[];
  proposed_actions: { label: string; endpoint: string; method: string; requires_approval: boolean; supplier_id?: number }[];
  engine: string;
  notice: string;
}

export function AnalystPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { data: suggestions } = useApi<string[]>(open ? "/api/analyst/suggestions" : null);
  const [q, setQ] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [history, setHistory] = React.useState<Answer[]>([]);
  const endRef = React.useRef<HTMLDivElement>(null);

  const ask = async (question: string) => {
    if (!question.trim()) return;
    setBusy(true);
    try {
      const a = await api.post<Answer>("/api/analyst/ask", { question });
      setHistory((h) => [...h, a]);
      setQ("");
      setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Analyst unavailable");
    } finally {
      setBusy(false);
    }
  };

  const approve = async (a: Answer["proposed_actions"][number]) => {
    if (!window.confirm(`Approve action: ${a.label}?`)) return;
    try {
      if (a.endpoint.endsWith("/invite")) {
        const email = window.prompt("Supplier contact email for the invitation:");
        if (!email) return;
        const r = await api.post<{ accept_path: string }>(a.endpoint, { email });
        toast.success(`Invitation created: ${window.location.origin}${r.accept_path}`);
      } else {
        await api.post(a.endpoint, {});
        toast.success("Action completed");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Action failed");
    }
  };

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="AI Quantum Security Analyst" description="Answers are grounded in this workspace's records and cite them. Proposed actions require your approval." width="max-w-lg">
      <div className="flex h-[calc(100vh-120px)] flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto pr-1">
          {history.length === 0 ? (
            <div className="rounded-xl border border-line bg-surface-2/50 p-4">
              <div className="mb-3 flex items-center gap-2 text-sm font-medium"><ShieldQuestion className="size-4 text-cyan" /> Try asking</div>
              <div className="flex flex-wrap gap-2">
                {(suggestions ?? []).map((s) => (
                  <button key={s} onClick={() => ask(s)} className="rounded-full border border-line bg-surface px-3 py-1 text-xs text-ink-2 hover:border-cyan/40 hover:text-ink">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          {history.map((h, i) => (
            <div key={i} className="space-y-2">
              <div className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-primary/20 px-3 py-2 text-sm">{h.question}</div>
              <div className="rounded-xl rounded-bl-sm border border-line bg-surface-2/60 p-3">
                <div className="mb-2 flex items-center gap-2 text-[11px] text-ink-3"><Bot className="size-3.5 text-cyan" /> {h.engine} · intent: {h.intent}</div>
                <div className="whitespace-pre-line text-sm leading-relaxed">{h.answer}</div>
                {h.references.length ? (
                  <div className="mt-3 border-t border-line pt-2">
                    <div className="mb-1 text-[10px] uppercase tracking-wider text-ink-3">Sources (platform records)</div>
                    <div className="flex flex-wrap gap-1.5">
                      {h.references.map((r, j) => (
                        <Link key={j} href={r.link} onClick={() => onOpenChange(false)} className="rounded border border-line px-2 py-0.5 text-[11px] text-cyan hover:bg-surface-3">
                          [{j + 1}] {r.label}
                        </Link>
                      ))}
                    </div>
                  </div>
                ) : null}
                {h.proposed_actions.length ? (
                  <div className="mt-3 space-y-1.5 border-t border-line pt-2">
                    <div className="text-[10px] uppercase tracking-wider text-ink-3">Proposed actions — human approval required</div>
                    {h.proposed_actions.map((a, j) => (
                      <Button key={j} size="sm" variant="cyan" onClick={() => approve(a)}>Review & approve: {a.label}</Button>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          ))}
          <div ref={endRef} />
        </div>
        <form
          className="mt-3 flex gap-2 border-t border-line pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            ask(q);
          }}
        >
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about suppliers, evidence, risk, migration…" maxLength={500} />
          <Button type="submit" disabled={busy || !q.trim()} size="icon" aria-label="Ask">
            <Send />
          </Button>
        </form>
      </div>
    </Sheet>
  );
}
