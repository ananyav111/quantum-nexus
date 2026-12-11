"use client";

import * as React from "react";
import { CheckCircle2, Clock, Plus, ShieldCheck, Users, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { CollabRequestRow } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

interface CollabResp {
  items: CollabRequestRow[];
  summary: Record<string, number>;
  notice: string;
}

export default function CollaborationPage() {
  const { me } = useMe();
  const collab = useApi<CollabResp>("/api/governance/collaboration");
  const sups = useApi<{ items: { id: number; name: string }[] }>("/api/suppliers");

  const [showNew, setShowNew] = React.useState(false);
  const [supplierId, setSupplierId] = React.useState("");
  const [title, setTitle] = React.useState("");
  const [reqType, setReqType] = React.useState("pqc_readiness");
  const [dueDate, setDueDate] = React.useState("");
  const [desc, setDesc] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  const [reviewId, setReviewId] = React.useState<number | null>(null);
  const [revNotes, setRevNotes] = React.useState("");
  const [issueAtt, setIssueAtt] = React.useState(true);
  const [trustLvl, setTrustLvl] = React.useState("evidence_supported");

  if (collab.error) return <ErrorState error={collab.error} retry={collab.reload} />;
  if (!collab.data) return <Loading label="Loading Supplier Collaboration Portal" />;

  const { items, summary, notice } = collab.data;
  const canVerify = Boolean(me?.role && ["platform_admin", "org_admin", "ciso", "security_analyst", "consultant"].includes(me.role));

  const createReq = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supplierId || !title.trim() || busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/collaboration/requests", {
        supplier_id: Number(supplierId),
        title,
        description: desc,
        request_type: reqType,
        due_date: dueDate || null,
      });
      toast.success("Information request created");
      setTitle("");
      setDesc("");
      setShowNew(false);
      collab.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to create request");
    } finally {
      setBusy(false);
    }
  };

  const submitReview = async (id: number, decision: "approved" | "changes_requested" | "rejected") => {
    setBusy(true);
    try {
      await api.post(`/api/governance/collaboration/requests/${id}/review`, {
        decision,
        reviewer_notes: revNotes,
        issue_attestation: decision === "approved" && issueAtt,
        trust_level: trustLvl,
      });
      toast.success(`Submission marked ${fmt.label(decision)}`);
      setReviewId(null);
      setRevNotes("");
      collab.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Review failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #27"
        title="Enterprise Supplier Collaboration Portal"
        description="Assign PQC readiness information requests to external suppliers, review submitted evidence & timelines, and prevent self-approval."
        actions={
          <Button onClick={() => setShowNew((v) => !v)}>
            <Plus className="size-4" /> New Info Request
          </Button>
        }
      />

      <div className="rounded-lg border border-cyan/25 bg-cyan/5 px-3.5 py-2.5 text-xs text-ink-2">
        {notice}
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Total Requests" value={summary.total ?? 0} icon={Users} />
        <StatCard label="Awaiting Supplier" value={summary.requested ?? 0} icon={Clock} accent="#F59E0B" />
        <StatCard label="Submitted / Review" value={summary.submitted ?? 0} icon={ShieldCheck} accent="#22D3EE" />
        <StatCard label="Approved" value={summary.approved ?? 0} icon={CheckCircle2} accent="#22C55E" />
        <StatCard label="Overdue" value={summary.overdue ?? 0} icon={XCircle} accent="#EF4444" />
      </div>

      {showNew ? (
        <Section title="Create Supplier Information Request" description="Suppliers view and respond inside their isolated Supplier Portal.">
          <form onSubmit={createReq} className="grid gap-4 md:grid-cols-2">
            <Field label="Supplier">
              <Select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} required>
                <option value="">Select supplier…</option>
                {(sups.data?.items ?? []).map((s) => (
                  <option key={s.id} value={String(s.id)}>{s.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Request Type">
              <Select value={reqType} onChange={(e) => setReqType(e.target.value)}>
                <option value="pqc_readiness">PQC Readiness Disclosure</option>
                <option value="cbom_inventory">CycloneDX CBOM Inventory</option>
                <option value="migration_timeline">Migration Timeline &amp; Roadmap</option>
                <option value="security_questionnaire">Security Questionnaire</option>
              </Select>
            </Field>
            <Field label="Title">
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Submit ML-KEM / ML-DSA CBOM" required />
            </Field>
            <Field label="Submission Deadline">
              <Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
            </Field>
            <Field label="Instructions" className="md:col-span-2">
              <Textarea rows={2} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Specify required cryptographic algorithms, certificates, or proof scopes…" />
            </Field>
            <div className="flex justify-end gap-2 md:col-span-2">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Create Request</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Supplier Information Requests & Reviewer Queue" description="Workflow: Requested -> Submitted -> Under Review -> Approved / Rejected / Changes Requested.">
        {!items.length ? (
          <Empty title="No supplier collaboration requests yet">
            Click &ldquo;New Info Request&rdquo; above to invite a supplier to submit cryptographic evidence.
          </Empty>
        ) : (
          <div className="space-y-3">
            {items.map((r) => (
              <div key={r.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-ink">{r.title}</div>
                    <div className="mt-0.5 text-ink-3">
                      {r.supplier_name} · {fmt.label(r.request_type)} · Due {r.due_date ? fmt.date(r.due_date) : "No deadline"}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {r.overdue ? <Badge color="#EF4444">overdue</Badge> : null}
                    {r.attestation_id ? <Badge color="#22C55E">Attestation #{r.attestation_id}</Badge> : null}
                    <Badge color={r.status === "approved" ? "#22C55E" : r.status === "rejected" ? "#EF4444" : "#22D3EE"}>
                      {fmt.label(r.status)}
                    </Badge>
                    {r.status !== "approved" ? (
                      <Button size="sm" variant="secondary" onClick={() => setReviewId(reviewId === r.id ? null : r.id)}>
                        {reviewId === r.id ? "Close" : "Review Submission"}
                      </Button>
                    ) : null}
                  </div>
                </div>
                {r.description ? <p className="mt-2 text-ink-2">{r.description}</p> : null}
                {r.supplier_payload && Object.keys(r.supplier_payload).length > 0 ? (
                  <div className="mt-3 rounded-lg border border-line bg-bg/50 p-3 space-y-1">
                    <div className="font-medium text-cyan">Supplier Submission</div>
                    {r.supplier_payload.supported_algorithms?.length ? (
                      <div>Supported algorithms: <span className="font-mono text-ink">{r.supplier_payload.supported_algorithms.join(", ")}</span></div>
                    ) : null}
                    {r.supplier_payload.migration_timeline ? (
                      <div>Timeline: <span className="text-ink">{r.supplier_payload.migration_timeline}</span></div>
                    ) : null}
                    {r.supplier_payload.crypto_inventory_notes ? (
                      <div>Notes: <span className="text-ink-2">{r.supplier_payload.crypto_inventory_notes}</span></div>
                    ) : null}
                    {r.evidence_id ? (
                      <div className="text-low">Linked Evidence Record #{r.evidence_id}</div>
                    ) : null}
                  </div>
                ) : null}

                {reviewId === r.id ? (
                  <div className="mt-3 space-y-3 rounded-lg border border-cyan/30 bg-surface p-3">
                    <Field label="Reviewer Notes / Correction Feedback">
                      <Textarea rows={2} value={revNotes} onChange={(e) => setRevNotes(e.target.value)} placeholder="Explain verification findings or required corrections…" />
                    </Field>
                    <div className="flex flex-wrap items-center gap-4">
                      <label className="flex items-center gap-1.5 text-xs text-ink-2">
                        <input type="checkbox" checked={issueAtt} onChange={(e) => setIssueAtt(e.target.checked)} />
                        Issue ML-DSA-65 Attestation upon approval
                      </label>
                      <Select value={trustLvl} onChange={(e) => setTrustLvl(e.target.value)} className="w-56">
                        <option value="self_declared">Self-Declared</option>
                        <option value="evidence_supported">Evidence-Supported</option>
                        {canVerify ? <option value="independently_verified">Independently Verified</option> : null}
                      </Select>
                    </div>
                    <div className="flex flex-wrap justify-end gap-2">
                      <Button size="sm" variant="secondary" disabled={busy} onClick={() => submitReview(r.id, "changes_requested")}>Request Changes</Button>
                      <Button size="sm" variant="secondary" disabled={busy} onClick={() => submitReview(r.id, "rejected")}>Reject</Button>
                      <Button size="sm" disabled={busy || !canVerify} onClick={() => submitReview(r.id, "approved")}>
                        {canVerify ? "Approve Submission" : "Approve (Requires Verifier Role)"}
                      </Button>
                    </div>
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
