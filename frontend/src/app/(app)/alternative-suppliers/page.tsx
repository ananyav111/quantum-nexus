"use client";

import * as React from "react";
import { Plus, Scale, Star } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { AlternativeSupplierResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, ScoreBar, Section } from "@/components/qn";

export default function AlternativeSuppliersPage() {
  const alt = useApi<AlternativeSupplierResp>("/api/governance/alternative-suppliers");
  const [showNew, setShowNew] = React.useState(false);
  const [name, setName] = React.useState("");
  const [sourceLabel, setSourceLabel] = React.useState("manual_entry");
  const [linkedId, setLinkedId] = React.useState("");
  const [pqcScore, setPqcScore] = React.useState("80");
  const [agilityScore, setAgilityScore] = React.useState("75");
  const [docsScore, setDocsScore] = React.useState("");
  const [evScore, setEvScore] = React.useState("");
  const [notes, setNotes] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  if (alt.error) return <ErrorState error={alt.error} retry={alt.reload} />;
  if (!alt.data) return <Loading label="Loading Alternative Supplier Intelligence" />;

  const { entries, workspace_suppliers, notice } = alt.data;

  const createCandidate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      const factors: Record<string, number> = {};
      if (pqcScore !== "") factors.pqc_support = Number(pqcScore);
      if (agilityScore !== "") factors.crypto_agility = Number(agilityScore);
      if (docsScore !== "") factors.security_docs = Number(docsScore);
      if (evScore !== "") factors.evidence_completeness = Number(evScore);
      await api.post("/api/governance/alternative-suppliers", {
        candidate_name: name,
        linked_supplier_id: linkedId ? Number(linkedId) : null,
        source_label: sourceLabel,
        factors,
        shortlisted: false,
        notes,
      });
      toast.success("Candidate added to structured comparison matrix");
      setShowNew(false);
      setName("");
      setNotes("");
      alt.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save candidate");
    } finally {
      setBusy(false);
    }
  };

  const toggleShortlist = async (id: number, shortlisted: boolean) => {
    try {
      await api.patch(`/api/governance/alternative-suppliers/${id}/shortlist`, { shortlisted });
      toast.success(shortlisted ? "Candidate shortlisted" : "Removed from shortlist");
      alt.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="07 · Learn & Compare · Feature #35"
        title="Alternative Supplier Intelligence"
        description="Structured weighted vendor comparison separating workspace-verified records from self-reported or manual entries."
        actions={
          <Button onClick={() => setShowNew((v) => !v)}>
            <Plus className="size-4" /> Compare Candidate
          </Button>
        }
      />

      <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
        {notice}
      </div>

      {showNew ? (
        <Section title="Add Comparison Candidate" description="Leave criteria blank if unknown; omitted factors count as 0 rather than guessing.">
          <form onSubmit={createCandidate} className="grid gap-4 md:grid-cols-3">
            <Field label="Candidate Name">
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. PQShield Cloud KMS" required />
            </Field>
            <Field label="Data Source Provenance">
              <Select value={sourceLabel} onChange={(e) => setSourceLabel(e.target.value)}>
                <option value="manual_entry">Manual Entry (Unverified)</option>
                <option value="self_reported">Vendor Self-Reported</option>
                <option value="workspace_verified">Workspace Verified Supplier</option>
              </Select>
            </Field>
            <Field label="Link Existing Workspace Supplier (Optional)">
              <Select value={linkedId} onChange={(e) => setLinkedId(e.target.value)}>
                <option value="">Standalone candidate…</option>
                {workspace_suppliers.map((w) => (
                  <option key={w.supplier_id} value={String(w.supplier_id)}>{w.name} (risk {w.risk_score ?? "?"})</option>
                ))}
              </Select>
            </Field>
            <Field label="PQC Standard Support (0–100)"><Input type="number" min={0} max={100} value={pqcScore} onChange={(e) => setPqcScore(e.target.value)} /></Field>
            <Field label="Crypto-Agility Score (0–100)"><Input type="number" min={0} max={100} value={agilityScore} onChange={(e) => setAgilityScore(e.target.value)} /></Field>
            <Field label="Security Docs Score (0–100)"><Input type="number" min={0} max={100} value={docsScore} onChange={(e) => setDocsScore(e.target.value)} placeholder="Optional" /></Field>
            <Field label="Verified Evidence Coverage (0–100)"><Input type="number" min={0} max={100} value={evScore} onChange={(e) => setEvScore(e.target.value)} placeholder="Optional" /></Field>
            <Field label="Evaluation Notes" className="md:col-span-2"><Textarea rows={1} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
            <div className="flex justify-end gap-2 md:col-span-3">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Score &amp; Save</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Candidate Comparison Matrix" description="Candidates ranked by shortlist status and weighted PQC readiness score.">
        {!entries.length ? (
          <Empty title="No alternative supplier candidates evaluated yet" />
        ) : (
          <div className="space-y-3">
            {entries.map((e) => (
              <div key={e.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Scale className="size-4 text-cyan" />
                    <span className="text-sm font-medium text-ink">{e.candidate_name}</span>
                    <Badge color={e.source_label === "workspace_verified" ? "#22C55E" : "#F59E0B"}>{fmt.label(e.source_label)}</Badge>
                    {e.shortlisted ? <Badge color="#22D3EE">Shortlisted</Badge> : null}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-base font-semibold text-cyan">{e.total_score}/100</span>
                    <Button size="sm" variant="secondary" onClick={() => toggleShortlist(e.id, !e.shortlisted)}>
                      <Star className="size-3.5" /> {e.shortlisted ? "Unshortlist" : "Shortlist"}
                    </Button>
                  </div>
                </div>
                <ScoreBar value={e.total_score} color={e.total_score >= 70 ? "#22C55E" : "#F59E0B"} />
                {e.missing_info.length ? (
                  <div className="text-[11px] text-warning">Missing factors scored 0: {e.missing_info.slice(0, 4).join(" · ")}{e.missing_info.length > 4 ? ` (+${e.missing_info.length - 4} more)` : ""}</div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
