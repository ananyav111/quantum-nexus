"use client";

import * as React from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  FileDown,
  HelpCircle,
  LoaderCircle,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import type { AiMode, AiReportType, GeneratedAiReport } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Empty, ErrorState, Loading } from "@/components/qn";
import { cn, fmt } from "@/lib/utils";

export function AiReportsPanel() {
  const { data: types, error: tErr } = useApi<AiReportType[]>("/api/ai/reports/types");
  const { data: saved, error: sErr, reload } = useApi<GeneratedAiReport[]>("/api/ai/reports");
  const [reportType, setReportType] = React.useState("quantum_readiness");
  const [mode, setMode] = React.useState<AiMode>("executive");
  const [generating, setGenerating] = React.useState(false);
  const [active, setActive] = React.useState<GeneratedAiReport | null>(null);

  const generate = async () => {
    if (generating) return;
    setGenerating(true);
    try {
      const res = await api.post<GeneratedAiReport>("/api/ai/reports/generate", { report_type: reportType, mode });
      setActive(res);
      reload();
      toast.success(`Generated ${res.title}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to generate AI report");
    } finally {
      setGenerating(false);
    }
  };

  const inspect = async (id: number) => {
    try {
      const res = await api.get<GeneratedAiReport>(`/api/ai/reports/${id}`);
      setActive(res);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to open report");
    }
  };

  if (tErr || sErr) return <ErrorState error={tErr || sErr || "Error"} retry={reload} />;
  if (!types || !saved) return <Loading label="Loading AI Report Generator" />;

  const c = active?.content;

  return (
    <div className="mt-8 space-y-5 border-t border-line pt-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan">
            <Sparkles className="size-3.5" /> Enterprise AI Report Generator (RAG-Grounded)
          </div>
          <h3 className="mt-1 text-base font-semibold tracking-tight">Generate Structured AI Security Reports</h3>
          <p className="mt-0.5 text-xs text-ink-2">
            Every report strictly separates verified organisational records, AI-synthesised analysis, assumptions, missing information, and authoritative NIST/CISA/NSA references.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="AI report type"
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="text-xs"
          >
            {types.map((t) => (
              <option key={t.key} value={t.key}>
                {t.title}
              </option>
            ))}
          </Select>
          <Select aria-label="Report tone" value={mode} onChange={(e) => setMode(e.target.value as AiMode)} className="text-xs">
            <option value="executive">Executive</option>
            <option value="analyst">Analyst</option>
            <option value="beginner">Beginner</option>
          </Select>
          <Button variant="cyan" disabled={generating} onClick={generate}>
            {generating ? <LoaderCircle className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
            {generating ? "Generating…" : "Generate AI Report"}
          </Button>
        </div>
      </div>

      {/* Report Type Cards quick picker */}
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        {types.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setReportType(t.key)}
            className={cn(
              "rounded-xl border p-3 text-left text-xs transition-colors",
              reportType === t.key ? "border-cyan/50 bg-cyan/10" : "border-line bg-surface/60 hover:bg-surface-2"
            )}
          >
            <div className="font-semibold text-ink">{t.title}</div>
            <div className="mt-1 text-[11px] leading-relaxed text-ink-2">{t.description}</div>
          </button>
        ))}
      </div>

      {/* Active Report Preview */}
      {active && c ? (
        <div className="space-y-4 rounded-xl border border-cyan/30 bg-surface/90 p-5 text-xs">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line-soft pb-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h4 className="text-base font-semibold text-ink">{c.title}</h4>
                <Badge color="#22D3EE">{fmt.label(c.mode)} mode</Badge>
                <Badge color={c.provider === "deterministic" ? "#3B82F6" : "#22C55E"}>{c.provider}</Badge>
              </div>
              <div className="mt-1 text-ink-2">
                {c.organisation} · {c.industry} · Generated {c.generated_at} · v{c.report_version}
              </div>
              <div className="mt-1 text-[11px] text-warning">{c.data_source}</div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => download(`/api/ai/reports/${active.id}/pdf`)}>
                <FileDown /> Export PDF
              </Button>
              <Button size="sm" variant="secondary" onClick={() => download(`/api/ai/reports/${active.id}/csv`)}>
                Export CSV
              </Button>
            </div>
          </div>

          <div className="rounded-lg border border-cyan/25 bg-cyan/5 p-3.5 leading-relaxed text-ink">
            <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-cyan">AI Analytical Synthesis</div>
            {c.ai_analysis}
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg border border-low/25 bg-low/5 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-low">
                <CheckCircle2 className="size-3.5" /> Verified Organisational Facts
              </div>
              <ul className="space-y-1 text-ink">
                {c.verified_facts.map((f, i) => (
                  <li key={i}>• {f}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-dashed border-warning/35 bg-warning/5 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-warning">
                <AlertCircle className="size-3.5" /> Assumptions &amp; Missing Info
              </div>
              <ul className="space-y-1 text-ink-2">
                {c.assumptions.map((a, i) => (
                  <li key={`a-${i}`}>• [Assumption] {a}</li>
                ))}
                {c.missing_info.map((m, i) => (
                  <li key={`m-${i}`} className="text-warning">
                    • [Missing] {m}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {c.recommendations.length > 0 ? (
            <div className="rounded-lg border border-line bg-surface-2/50 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-ink">
                <HelpCircle className="size-3.5 text-cyan" /> Recommended Actions
              </div>
              <ul className="space-y-1 text-ink-2">
                {c.recommendations.map((r, i) => (
                  <li key={i}>• {r}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {c.citations.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {c.citations.map((cite, idx) => (
                <a
                  key={idx}
                  href={cite.source_url || "#"}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded border border-line bg-surface-2 px-2 py-0.5 text-[11px] text-cyan hover:border-cyan/50"
                >
                  {cite.title} ({cite.section}) <ExternalLink className="size-2.5" />
                </a>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* History of Saved AI Reports */}
      <div>
        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-2">Saved AI Reports ({saved.length})</div>
        {!saved.length ? (
          <Empty title="No AI reports generated yet">Select a report type above and click Generate AI Report.</Empty>
        ) : (
          <div className="grid gap-2.5 md:grid-cols-2 lg:grid-cols-3">
            {saved.map((r) => (
              <div key={r.id} className="flex flex-col justify-between rounded-xl border border-line bg-surface/70 p-3.5 text-xs">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-ink">{r.title}</span>
                    <Badge color="#22D3EE">{r.mode}</Badge>
                  </div>
                  <div className="mt-1 text-[11px] text-ink-3">
                    {fmt.datetime(r.created_at)} · {r.provider}
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  <Button size="sm" variant="secondary" onClick={() => inspect(r.id)}>
                    Preview
                  </Button>
                  <Button size="sm" onClick={() => download(`/api/ai/reports/${r.id}/pdf`)}>
                    <FileDown /> PDF
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => download(`/api/ai/reports/${r.id}/csv`)}>
                    CSV
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
