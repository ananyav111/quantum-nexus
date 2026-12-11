"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Cpu, KeyRound, Plus, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { DecisionCentreResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

export default function DecisionsPage() {
  const { me } = useMe();
  const dc = useApi<DecisionCentreResp>("/api/governance/decisions");
  const [tab, setTab] = React.useState<"executive" | "technical">("executive");
  const [showNew, setShowNew] = React.useState(false);

  const [title, setTitle] = React.useState("");
  const [problem, setProblem] = React.useState("");
  const [justification, setJustification] = React.useState("");
  const [owner, setOwner] = React.useState("");
  const [deadline, setDeadline] = React.useState("");
  const [evRef, setEvRef] = React.useState("Readiness Scorecard & Early Warnings");
  const [actionsText, setActionsText] = React.useState("Prioritise hybrid ML-KEM upgrade");
  const [busy, setBusy] = React.useState(false);

  if (dc.error) return <ErrorState error={dc.error} retry={dc.reload} />;
  if (!dc.data) return <Loading label="Loading Enterprise Decision Centre" />;

  const { executive_view: ev, technical_view: tv, decisions } = dc.data;
  const canApprove = Boolean(me?.role && ["platform_admin", "org_admin", "ciso", "cio"].includes(me.role));

  const createDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/decisions", {
        title,
        problem_statement: problem,
        business_justification: justification,
        supporting_evidence: [{ type: "governance_record", label: evRef }],
        proposed_actions: actionsText.split("\n").map((x) => x.trim()).filter(Boolean),
        owner,
        deadline_date: deadline || null,
      });
      toast.success("Decision submitted for executive review");
      setShowNew(false);
      setTitle("");
      setProblem("");
      setJustification("");
      dc.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Creation failed");
    } finally {
      setBusy(false);
    }
  };

  const setStatus = async (id: number, status: string) => {
    try {
      await api.patch(`/api/governance/decisions/${id}`, { status, decision_notes: `Updated via Decision Centre -> ${status}` });
      toast.success(`Decision marked ${fmt.label(status)}`);
      dc.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #29"
        title="Enterprise Decision Centre"
        description="Unified Executive & Technical command views backed by traceable decision records tied to real evidence."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-lg border border-line bg-surface p-0.5 text-xs">
              <button type="button" onClick={() => setTab("executive")} className={`rounded-md px-3 py-1 font-medium ${tab === "executive" ? "bg-cyan/15 text-cyan" : "text-ink-2"}`}>Executive View</button>
              <button type="button" onClick={() => setTab("technical")} className={`rounded-md px-3 py-1 font-medium ${tab === "technical" ? "bg-cyan/15 text-cyan" : "text-ink-2"}`}>Technical View</button>
            </div>
            <Button onClick={() => setShowNew((v) => !v)}>
              <Plus className="size-4" /> Record Decision
            </Button>
          </div>
        }
      />

      {tab === "executive" ? (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <StatCard label="Readiness Score" value={`${ev.overall_readiness_score}/100`} sub={String(ev.readiness_status)} icon={ShieldCheck} accent="#22D3EE" href="/scorecard" />
          <StatCard label="Open Vulnerable Assets" value={ev.critical_vulnerable_assets} icon={AlertTriangle} accent="#EF4444" href="/certificates" />
          <StatCard label="High-Risk Suppliers" value={`${ev.high_risk_suppliers}/${ev.total_suppliers}`} icon={ShieldCheck} accent="#F59E0B" href="/risk" />
          <StatCard label="Compliance Gaps" value={ev.outstanding_compliance_gaps} sub={`${ev.cert_expiry_risks_30d} certs <=30d`} icon={CheckCircle2} accent="#F59E0B" href="/compliance" />
          <StatCard label="Overdue SLAs" value={ev.overdue_remediations} sub={`${ev.critical_unresolved_alerts} critical alerts`} icon={AlertTriangle} accent="#EF4444" href="/slas" />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <StatCard label="RSA / ECC Exposure" value={tv.rsa_ecc_exposure} sub={`of ${tv.total_assets} assets`} icon={KeyRound} accent="#EF4444" />
          <StatCard label="ML-KEM Targets" value={tv.ml_kem_assets_or_targets} icon={Cpu} accent="#22D3EE" />
          <StatCard label="ML-DSA / SLH-DSA" value={`${tv.ml_dsa_assets_or_targets} / ${tv.slh_dsa_assets_or_targets}`} icon={ShieldCheck} accent="#22C55E" />
          <StatCard label="Hybrid Crypto" value={tv.hybrid_crypto_count} sub={`${tv.unknown_algorithms} unknown`} icon={Cpu} accent="#A855F7" />
          <StatCard label="Migration Progress" value={`${tv.migration_completed}/${tv.migration_recommendations_total}`} sub={`${tv.migration_in_progress} active`} icon={CheckCircle2} accent="#22C55E" />
        </div>
      )}

      {showNew ? (
        <Section title="Create Governance Decision" description="Every decision must cite concrete supporting evidence or workspace records.">
          <form onSubmit={createDecision} className="grid gap-4 md:grid-cols-2">
            <Field label="Decision Title">
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Require Hybrid ML-KEM on Tier-1 APIs" required />
            </Field>
            <Field label="Accountable Owner">
              <Input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="e.g. CISO Office" required />
            </Field>
            <Field label="Supporting Evidence / Record Reference">
              <Input value={evRef} onChange={(e) => setEvRef(e.target.value)} required />
            </Field>
            <Field label="Target Deadline">
              <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </Field>
            <Field label="Problem Statement">
              <Textarea rows={2} value={problem} onChange={(e) => setProblem(e.target.value)} required />
            </Field>
            <Field label="Business Justification">
              <Textarea rows={2} value={justification} onChange={(e) => setJustification(e.target.value)} required />
            </Field>
            <Field label="Proposed Actions (one per line)" className="md:col-span-2">
              <Textarea rows={2} value={actionsText} onChange={(e) => setActionsText(e.target.value)} />
            </Field>
            <div className="flex justify-end gap-2 md:col-span-2">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Submit Decision</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Decision Register & Approval Trail" description="Formal decision approvals require CISO, CIO, or Admin authorisation.">
        {!decisions.length ? (
          <Empty title="No formal executive decisions recorded yet" />
        ) : (
          <div className="space-y-3">
            {decisions.map((d) => (
              <div key={d.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-ink">{d.title}</div>
                    <div className="text-ink-3">Owner: {d.owner} · Deadline: {d.deadline_date ? fmt.date(d.deadline_date) : "Unset"}</div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge color={d.status === "approved" || d.status === "implemented" ? "#22C55E" : d.status === "rejected" ? "#EF4444" : "#F59E0B"}>
                      {fmt.label(d.status)}
                    </Badge>
                    {d.status === "pending_approval" && canApprove ? (
                      <>
                        <Button size="sm" onClick={() => setStatus(d.id, "approved")}>Approve</Button>
                        <Button size="sm" variant="secondary" onClick={() => setStatus(d.id, "rejected")}>Reject</Button>
                      </>
                    ) : null}
                    {d.status === "approved" ? (
                      <Button size="sm" variant="secondary" onClick={() => setStatus(d.id, "implemented")}>Mark Implemented</Button>
                    ) : null}
                  </div>
                </div>
                <p className="mt-2 text-ink-2"><b>Problem:</b> {d.problem_statement}</p>
                <p className="mt-1 text-ink-2"><b>Justification:</b> {d.business_justification}</p>
                {d.proposed_actions?.length ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {d.proposed_actions.map((act, i) => (
                      <span key={i} className="rounded border border-line bg-bg/50 px-2 py-0.5 text-[11px] text-ink-2">{act}</span>
                    ))}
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
