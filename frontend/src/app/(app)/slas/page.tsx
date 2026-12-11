"use client";

import * as React from "react";
import { Activity, AlertTriangle, CheckCircle2, Clock, Plus } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { SlasResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

export default function SlasPage() {
  const slas = useApi<SlasResp>("/api/governance/slas");
  const sups = useApi<{ items: { id: number; name: string }[] }>("/api/suppliers");

  const [showNew, setShowNew] = React.useState(false);
  const [title, setTitle] = React.useState("");
  const [sourceType, setSourceType] = React.useState("certificate");
  const [supplierId, setSupplierId] = React.useState("");
  const [priority, setPriority] = React.useState("high");
  const [owner, setOwner] = React.useState("");
  const [dueDate, setDueDate] = React.useState("");
  const [notes, setNotes] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  const [verifyId, setVerifyId] = React.useState<number | null>(null);
  const [closureEv, setClosureEv] = React.useState("");
  const [verifyNote, setVerifyNote] = React.useState("");

  if (slas.error) return <ErrorState error={slas.error} retry={slas.reload} />;
  if (!slas.data) return <Loading label="Loading Remediation SLA Tracker" />;

  const { items, summary, verification_rule } = slas.data;

  const createSla = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/slas", {
        title,
        source_type: sourceType,
        supplier_id: supplierId ? Number(supplierId) : null,
        priority,
        owner,
        due_date: dueDate || null,
        remediation_notes: notes,
      });
      toast.success("Remediation SLA task created");
      setTitle("");
      setNotes("");
      setShowNew(false);
      slas.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to create SLA");
    } finally {
      setBusy(false);
    }
  };

  const setInProgress = async (id: number) => {
    try {
      await api.patch(`/api/governance/slas/${id}`, { status: "in_progress" });
      toast.success("Moved SLA to in_progress");
      slas.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  const closeVerified = async (id: number) => {
    if (closureEv.trim().length < 5) {
      toast.error("Please provide concrete closure evidence (>= 5 chars)");
      return;
    }
    try {
      await api.post(`/api/governance/slas/${id}/verify-close`, {
        closure_evidence: closureEv,
        verification_note: verifyNote,
      });
      toast.success("SLA verified and closed");
      setVerifyId(null);
      setClosureEv("");
      setVerifyNote("");
      slas.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Verified close failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #40"
        title="Continuous Verification & Remediation SLA Tracker"
        description={verification_rule}
        actions={
          <Button onClick={() => setShowNew((v) => !v)}>
            <Plus className="size-4" /> New SLA Task
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Total SLAs" value={summary.total ?? 0} icon={Activity} />
        <StatCard label="Open / Escalated" value={summary.open ?? 0} icon={Clock} accent="#F59E0B" />
        <StatCard label="Overdue" value={summary.overdue ?? 0} icon={AlertTriangle} accent="#EF4444" />
        <StatCard label="Verified Closed" value={summary.closed_verified ?? 0} icon={CheckCircle2} accent="#22C55E" />
      </div>

      {showNew ? (
        <Section title="Create Remediation SLA Task">
          <form onSubmit={createSla} className="grid gap-4 md:grid-cols-3">
            <Field label="Task Title" className="md:col-span-2"><Input value={title} onChange={(e) => setTitle(e.target.value)} required /></Field>
            <Field label="Source">
              <Select value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
                <option value="certificate">Certificate Expiry</option>
                <option value="compliance">Compliance Gap</option>
                <option value="risk">Supplier / Crypto Risk</option>
                <option value="early_warning">Early Warning Alert</option>
              </Select>
            </Field>
            <Field label="Priority">
              <Select value={priority} onChange={(e) => setPriority(e.target.value)}>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>
            </Field>
            <Field label="Supplier (Optional)">
              <Select value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                <option value="">Organisation-wide…</option>
                {(sups.data?.items ?? []).map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
              </Select>
            </Field>
            <Field label="Owner"><Input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="e.g. PKI Engineering" /></Field>
            <Field label="Target SLA Deadline"><Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} /></Field>
            <Field label="Remediation Notes" className="md:col-span-2"><Textarea rows={1} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
            <div className="flex justify-end gap-2 md:col-span-3">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Create SLA</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Remediation SLA Queue" description="Deadlines escalate automatically when breached; closure requires documented proof.">
        {!items.length ? (
          <Empty title="No remediation SLA tasks tracked yet" />
        ) : (
          <div className="space-y-3">
            {items.map((s) => (
              <div key={s.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-ink">{s.title}</div>
                    <div className="mt-0.5 text-ink-3">
                      {fmt.label(s.source_type)}{s.supplier_name ? ` · ${s.supplier_name}` : ""} · Owner: {s.owner || "Unassigned"} · Due: {s.due_date ? fmt.date(s.due_date) : "Unset"}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {s.overdue ? <Badge color="#EF4444">Overdue ({Math.abs(s.days_remaining ?? 0)}d)</Badge> : null}
                    <Badge color={s.priority === "critical" ? "#EF4444" : s.priority === "high" ? "#F59E0B" : "#22D3EE"}>{fmt.label(s.priority)}</Badge>
                    <Badge color={s.status === "closed" ? "#22C55E" : s.status === "escalated" ? "#EF4444" : "#22D3EE"}>{fmt.label(s.status)}</Badge>
                    {s.status === "open" ? <Button size="sm" variant="secondary" onClick={() => setInProgress(s.id)}>Start</Button> : null}
                    {s.status !== "closed" ? (
                      <Button size="sm" onClick={() => setVerifyId(verifyId === s.id ? null : s.id)}>
                        {verifyId === s.id ? "Cancel" : "Verify & Close"}
                      </Button>
                    ) : null}
                  </div>
                </div>
                {s.closure_evidence ? <div className="mt-2 text-low">Closure evidence: {s.closure_evidence}</div> : null}
                {verifyId === s.id ? (
                  <div className="mt-3 space-y-2 rounded-lg border border-low/30 bg-surface p-3">
                    <Field label="Closure Evidence Reference / Serial / CBOM Link (Required)">
                      <Input value={closureEv} onChange={(e) => setClosureEv(e.target.value)} placeholder="e.g. Uploaded ML-DSA-65 cert #4421 + verified scan pass" />
                    </Field>
                    <Field label="Reviewer Verification Note (Optional)">
                      <Input value={verifyNote} onChange={(e) => setVerifyNote(e.target.value)} />
                    </Field>
                    <div className="flex justify-end"><Button size="sm" onClick={() => closeVerified(s.id)}>Confirm Verified Closure</Button></div>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
