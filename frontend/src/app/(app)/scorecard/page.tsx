"use client";

import * as React from "react";
import { Award, Camera, CheckCircle2, Download, HelpCircle } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { ScorecardResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, ErrorState, Loading, PageHeader, ScoreBar, Section, StatCard } from "@/components/qn";

export default function ScorecardPage() {
  const sc = useApi<ScorecardResp>("/api/governance/scorecard");
  const [busy, setBusy] = React.useState(false);

  if (sc.error) return <ErrorState error={sc.error} retry={sc.reload} />;
  if (!sc.data) return <Loading label="Calculating 8-Dimension Quantum Readiness Scorecard" />;

  const d = sc.data;
  const capture = async () => {
    setBusy(true);
    try {
      await api.post("/api/governance/scorecard/snapshot", {});
      toast.success("Readiness scorecard snapshot saved");
      sc.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Snapshot failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="05 · Monitor · Feature #30"
        title="Explainable Quantum Readiness Scorecard"
        description={d.methodology}
        actions={
          <div className="flex flex-wrap gap-2">
            <a href="/api/governance/scorecard/export.csv" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface px-3 text-xs font-medium text-ink hover:bg-surface-2">
              <Download className="size-3.5" /> Export CSV
            </a>
            <Button onClick={capture} disabled={busy}>
              <Camera className="size-4" /> Save Historical Snapshot
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Overall Readiness"
          value={`${d.overall_score.toFixed(1)}/100`}
          sub={d.delta_vs_latest_snapshot !== null ? `${d.delta_vs_latest_snapshot >= 0 ? "+" : ""}${d.delta_vs_latest_snapshot} vs last snapshot` : "First calculation"}
          icon={Award}
          accent={d.overall_score >= 70 ? "#22C55E" : d.overall_score >= 40 ? "#F59E0B" : "#EF4444"}
        />
        <StatCard label="Assessment Status" value={d.status_label} icon={CheckCircle2} accent="#22D3EE" />
        <StatCard label="Data Completeness" value={`${d.data_completeness_pct}%`} icon={HelpCircle} accent="#A855F7" />
        <StatCard label="Confidence Level" value={fmt.label(d.confidence_level)} icon={CheckCircle2} />
      </div>

      <Section title="8 Weighted Scoring Dimensions" description="Missing workspace evidence dimensions strictly contribute 0 and never pass automatically.">
        <div className="grid gap-4 md:grid-cols-2">
          {d.dimensions.map((dim) => (
            <div key={dim.key} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-ink">{dim.label}</span>
                <div className="flex items-center gap-1.5">
                  <Badge color={dim.has_data ? "#22D3EE" : "#EF4444"}>{dim.weight_pct}% weight</Badge>
                  <span className="font-mono text-sm font-semibold text-ink">{dim.score.toFixed(1)}</span>
                </div>
              </div>
              <ScoreBar value={dim.score} color={dim.has_data ? (dim.score >= 70 ? "#22C55E" : "#F59E0B") : "#EF4444"} />
              <div className="text-ink-2">{dim.rationale}</div>
              {dim.missing_hint ? <div className="text-warning">Missing: {dim.missing_hint}</div> : null}
            </div>
          ))}
        </div>
      </Section>

      {d.missing_info.length ? (
        <Section title="Unverified / Missing Information">
          <ul className="space-y-1 text-xs text-warning">
            {d.missing_info.map((m, i) => <li key={i}>• {m}</li>)}
          </ul>
        </Section>
      ) : null}

      <Section title="Historical Snapshots" description="Compare readiness progress across reporting periods.">
        {!d.history.length ? (
          <Empty title="No saved snapshots yet">Click &ldquo;Save Historical Snapshot&rdquo; above to begin tracking periods.</Empty>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-xs">
              <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3">
                <tr>{["Date", "Overall Score", "Status Label", "Completeness", "Confidence"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {d.history.map((h) => (
                  <tr key={h.id}>
                    <td className="px-3 py-2">{fmt.date(h.created_at)}</td>
                    <td className="px-3 py-2 font-mono font-semibold text-cyan">{h.overall_score.toFixed(1)}</td>
                    <td className="px-3 py-2">{h.status_label}</td>
                    <td className="px-3 py-2 font-mono">{h.data_completeness_pct}%</td>
                    <td className="px-3 py-2">{fmt.label(h.confidence_level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}
