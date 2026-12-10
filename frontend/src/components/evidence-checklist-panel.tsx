"use client";

import * as React from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileUp,
  History,
  Plus,
  Send,
  Sparkles,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { EvidenceTaskRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, Section } from "@/components/qn";
import { fmt } from "@/lib/utils";

interface EvidenceTasksResp {
  items: EvidenceTaskRow[];
  categories: string[];
  statuses: string[];
  suppliers: { id: number; name: string }[];
  applications: { id: number; name: string }[];
}

const STATUS_COLOR: Record<string, string> = {
  not_requested: "#64748B",
  requested: "#3B82F6",
  submitted: "#F59E0B",
  under_review: "#22D3EE",
  approved: "#22C55E",
  rejected: "#EF4444",
  expired: "#F97316",
};

export function EvidenceChecklistPanel() {
  const { data, error, reload } = useApi<EvidenceTasksResp>("/api/automation/evidence-tasks");
  const [catFilter, setCatFilter] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [generating, setGenerating] = React.useState(false);
  const [showAdd, setShowAdd] = React.useState(false);
  const [newTask, setNewTask] = React.useState({
    title: "",
    description: "",
    category: "cryptographic_inventory",
    supplier_id: "",
    application_entity_id: "",
    assigned_owner: "",
    due_date: "",
    required: true,
    related_risk: "",
  });
  const [reviewNote, setReviewNote] = React.useState<Record<number, string>>({});
  const [submittingId, setSubmittingId] = React.useState<number | null>(null);
  const [historyTask, setHistoryTask] = React.useState<EvidenceTaskRow | null>(null);

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading label="Loading Evidence Collection Checklist" />;

  const filtered = data.items.filter((t) => (!catFilter || t.category === catFilter) && (!statusFilter || t.status === statusFilter));

  const generate = async () => {
    setGenerating(true);
    try {
      const r = await api.post<{ created: number }>("/api/automation/evidence-tasks/generate", {});
      await reload();
      toast.success(`Generated ${r.created} tailored evidence requirement(s)`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to generate checklist");
    } finally {
      setGenerating(false);
    }
  };

  const createCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/automation/evidence-tasks", {
        ...newTask,
        supplier_id: newTask.supplier_id ? Number(newTask.supplier_id) : null,
        application_entity_id: newTask.application_entity_id ? Number(newTask.application_entity_id) : null,
        due_date: newTask.due_date || null,
      });
      setShowAdd(false);
      setNewTask({
        title: "",
        description: "",
        category: "cryptographic_inventory",
        supplier_id: "",
        application_entity_id: "",
        assigned_owner: "",
        due_date: "",
        required: true,
        related_risk: "",
      });
      await reload();
      toast.success("Evidence requirement added");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Create failed");
    }
  };

  const requestTask = async (id: number) => {
    try {
      await api.patch(`/api/automation/evidence-tasks/${id}`, { status: "requested" });
      await reload();
      toast.success("Evidence marked as requested");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Update failed");
    }
  };

  const uploadSubmission = async (id: number, file: File) => {
    setSubmittingId(id);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await api.upload<{ task: EvidenceTaskRow; analysis: { summary: string } }>(
        `/api/automation/evidence-tasks/${id}/submit`,
        fd
      );
      await reload();
      toast.success(`Uploaded & analysed (${res.task.status.replace("_", " ")}). Human review required.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setSubmittingId(null);
    }
  };

  const reviewTask = async (id: number, decision: "approved" | "rejected" | "expired") => {
    try {
      await api.post(`/api/automation/evidence-tasks/${id}/review`, {
        decision,
        reviewer_notes: reviewNote[id] ?? "",
      });
      await reload();
      toast.success(`Evidence marked ${decision}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Review failed");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/70 p-4 text-xs">
        <div>
          <div className="flex items-center gap-1.5 font-semibold text-ink">
            <ClipboardCheck className="size-4 text-cyan" /> Smart Evidence Collection Workflow
          </div>
          <p className="mt-1 text-ink-2">
            AI Document Intelligence extracts metadata and findings automatically upon upload, while human reviewers approve or reject every submission.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => setShowAdd((v) => !v)}>
            <Plus className="size-3.5" /> Add Requirement
          </Button>
          <Button size="sm" variant="cyan" disabled={generating} onClick={generate}>
            <Sparkles className="size-3.5" /> {generating ? "Generating…" : "Generate Industry Checklist"}
          </Button>
        </div>
      </div>

      {showAdd ? (
        <Section title="Create Custom Evidence Requirement">
          <form onSubmit={createCustom} className="grid gap-3 md:grid-cols-3 text-xs">
            <Field label="Evidence Title">
              <Input required value={newTask.title} onChange={(e) => setNewTask({ ...newTask, title: e.target.value })} placeholder="Root CA Migration Plan" />
            </Field>
            <Field label="Category">
              <Select className="w-full" value={newTask.category} onChange={(e) => setNewTask({ ...newTask, category: e.target.value })}>
                {data.categories.map((c) => (
                  <option key={c} value={c}>{fmt.label(c)}</option>
                ))}
              </Select>
            </Field>
            <Field label="Assigned Owner">
              <Input value={newTask.assigned_owner} onChange={(e) => setNewTask({ ...newTask, assigned_owner: e.target.value })} placeholder="owner@org.com" />
            </Field>
            <Field label="Linked Supplier">
              <Select className="w-full" value={newTask.supplier_id} onChange={(e) => setNewTask({ ...newTask, supplier_id: e.target.value })}>
                <option value="">Organisation-wide</option>
                {data.suppliers.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Linked Application">
              <Select className="w-full" value={newTask.application_entity_id} onChange={(e) => setNewTask({ ...newTask, application_entity_id: e.target.value })}>
                <option value="">None</option>
                {data.applications.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Submission Deadline">
              <Input type="date" value={newTask.due_date} onChange={(e) => setNewTask({ ...newTask, due_date: e.target.value })} />
            </Field>
            <Field label="Description" className="md:col-span-3">
              <Textarea rows={2} value={newTask.description} onChange={(e) => setNewTask({ ...newTask, description: e.target.value })} />
            </Field>
            <div className="md:col-span-3 flex justify-end">
              <Button type="submit">Save Requirement</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Select aria-label="Filter by category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="text-xs">
          <option value="">All 10 categories</option>
          {data.categories.map((c) => (
            <option key={c} value={c}>{fmt.label(c)}</option>
          ))}
        </Select>
        <Select aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="text-xs">
          <option value="">All statuses ({data.items.length})</option>
          {data.statuses.map((s) => (
            <option key={s} value={s}>{fmt.label(s)}</option>
          ))}
        </Select>
      </div>

      {!filtered.length ? (
        <Empty title="No evidence tasks match filter">Click &ldquo;Generate Industry Checklist&rdquo; above to create recommended tasks.</Empty>
      ) : (
        <div className="space-y-3">
          {filtered.map((t) => (
            <div key={t.id} className="rounded-xl border border-line bg-surface/80 p-4 text-xs">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-ink">{t.title}</span>
                    <Badge color={STATUS_COLOR[t.status] ?? "#64748B"}>{fmt.label(t.status)}</Badge>
                    <Badge color="#3B82F6">{fmt.label(t.category)}</Badge>
                    <Badge color={t.required ? "#EF4444" : "#64748B"}>{t.required ? "Required" : "Optional"}</Badge>
                  </div>
                  <p className="text-ink-2">{t.description}</p>
                  <div className="flex flex-wrap gap-3 text-[11px] text-ink-3">
                    {t.supplier_name ? <span>Supplier: <b className="text-ink-2">{t.supplier_name}</b></span> : null}
                    {t.application_name ? <span>App: <b className="text-ink-2">{t.application_name}</b></span> : null}
                    {t.assigned_owner ? <span>Owner: <b className="text-ink-2">{t.assigned_owner}</b></span> : null}
                    {t.due_date ? <span>Due: <b className="text-ink-2">{fmt.date(t.due_date)}</b></span> : null}
                    <span>Versions: <b className="text-ink-2">{t.version_history.length}</b></span>
                  </div>
                  {t.reviewer_notes ? (
                    <div className="text-[11px] text-cyan">Reviewer note: {t.reviewer_notes}</div>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  {t.status === "not_requested" ? (
                    <Button size="sm" variant="secondary" onClick={() => requestTask(t.id)}>
                      <Send className="size-3.5" /> Request
                    </Button>
                  ) : null}

                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan/40 bg-cyan/10 px-2.5 py-1.5 font-medium text-cyan hover:bg-cyan/20">
                    <FileUp className="size-3.5" />
                    <span>{submittingId === t.id ? "Analysing…" : "Upload Proof"}</span>
                    <input
                      type="file"
                      className="hidden"
                      disabled={submittingId === t.id}
                      onChange={(e) => e.target.files?.[0] && uploadSubmission(t.id, e.target.files[0])}
                    />
                  </label>

                  {t.version_history.length > 0 ? (
                    <Button size="sm" variant="secondary" onClick={() => setHistoryTask(historyTask?.id === t.id ? null : t)}>
                      <History className="size-3.5" /> History
                    </Button>
                  ) : null}
                </div>
              </div>

              {t.status === "under_review" || t.status === "submitted" ? (
                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line-soft pt-3">
                  <Input
                    className="h-8 flex-1 min-w-[180px] text-xs"
                    placeholder="Reviewer comment (optional)…"
                    value={reviewNote[t.id] ?? ""}
                    onChange={(e) => setReviewNote((p) => ({ ...p, [t.id]: e.target.value }))}
                  />
                  <Button size="sm" variant="cyan" onClick={() => reviewTask(t.id, "approved")}>
                    <CheckCircle2 className="size-3.5" /> Approve
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => reviewTask(t.id, "rejected")}>
                    <XCircle className="size-3.5 text-critical" /> Reject
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => reviewTask(t.id, "expired")}>
                    <Clock className="size-3.5 text-warning" /> Expired
                  </Button>
                </div>
              ) : null}

              {historyTask?.id === t.id ? (
                <div className="mt-3 space-y-1.5 rounded-lg border border-line bg-surface-2/60 p-3 text-[11px]">
                  <div className="font-semibold text-cyan">Submission Version History &amp; AI Extraction</div>
                  {t.version_history.map((v) => (
                    <div key={v.version} className="border-b border-line-soft pb-1 last:border-0">
                      <span className="font-mono text-ink">v{v.version}</span> · <b>{v.file_name}</b> · {fmt.datetime(v.uploaded_at)} ({v.uploaded_by})
                      <div className="text-ink-2">{v.analysis_summary}</div>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
