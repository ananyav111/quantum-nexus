"use client";

import * as React from "react";
import { CheckCircle2, ClipboardCheck, ExternalLink, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { ComplianceControlRow, ComplianceDashboardResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

const STATUS_COLOR: Record<string, string> = {
  implemented: "#22C55E",
  partially_implemented: "#22D3EE",
  evidence_required: "#F59E0B",
  not_implemented: "#EF4444",
  not_assessed: "#64748B",
  not_applicable: "#64748B",
};

export default function CompliancePage() {
  const { me } = useMe();
  const comp = useApi<ComplianceDashboardResp>("/api/governance/compliance");
  const [fwFilter, setFwFilter] = React.useState("");
  const [editing, setEditing] = React.useState<ComplianceControlRow | null>(null);
  const [status, setStatus] = React.useState("partially_implemented");
  const [verStatus, setVerStatus] = React.useState("evidence_supported");
  const [owner, setOwner] = React.useState("");
  const [gap, setGap] = React.useState("");
  const [createSla, setCreateSla] = React.useState(true);
  const [busy, setBusy] = React.useState(false);

  if (comp.error) return <ErrorState error={comp.error} retry={comp.reload} />;
  if (!comp.data) return <Loading label="Loading Compliance Intelligence" />;

  const { frameworks, controls, summary, disclaimer } = comp.data;
  const canVerify = Boolean(me?.role && ["platform_admin", "org_admin", "ciso", "security_analyst", "consultant"].includes(me.role));
  const visible = fwFilter ? controls.filter((c) => c.framework === fwFilter) : controls;

  const openEditor = (c: ComplianceControlRow) => {
    setEditing(c);
    setStatus(c.status);
    setVerStatus(c.verification_status);
    setOwner(c.owner);
    setGap(c.gap_summary);
    setCreateSla(c.status !== "implemented");
  };

  const saveControl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing || busy) return;
    setBusy(true);
    try {
      const r = await api.patch<{ created_sla_id?: number | null }>(`/api/governance/compliance/controls/${editing.id}`, {
        status,
        verification_status: verStatus,
        owner,
        gap_summary: gap,
        create_sla_if_gap: createSla,
      });
      toast.success(r.created_sla_id ? `Updated control & created Remediation SLA #${r.created_sla_id}` : "Control updated");
      setEditing(null);
      comp.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #32"
        title="PQC Compliance & Control Intelligence"
        description="Track internal readiness controls aligned with NIST FIPS 203/204/205, NIST IR 8547, CISA Guidance, and NSA CNSA 2.0."
      />

      <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
        {disclaimer}
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Tracked Controls" value={summary.total ?? 0} icon={ClipboardCheck} />
        <StatCard label="Implemented" value={summary.implemented ?? 0} icon={CheckCircle2} accent="#22C55E" />
        <StatCard label="Partial" value={summary.partially_implemented ?? 0} icon={ClipboardCheck} accent="#22D3EE" />
        <StatCard label="Open Gaps" value={summary.gaps_open ?? 0} icon={ShieldAlert} accent="#EF4444" />
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setFwFilter("")}
          className={`rounded-lg border px-3 py-1.5 text-xs ${!fwFilter ? "border-cyan bg-cyan/15 text-cyan" : "border-line bg-surface text-ink-2"}`}
        >
          All Frameworks ({controls.length})
        </button>
        {frameworks.map((fw) => (
          <button
            key={fw.framework}
            type="button"
            onClick={() => setFwFilter(fw.framework)}
            className={`rounded-lg border px-3 py-1.5 text-xs ${fwFilter === fw.framework ? "border-cyan bg-cyan/15 text-cyan" : "border-line bg-surface text-ink-2"}`}
          >
            {fw.framework} ({fw.implemented}/{fw.total})
          </button>
        ))}
      </div>

      {editing ? (
        <Section title={`Assess Control: ${editing.framework} · ${editing.requirement_id}`} description={editing.title}>
          <form onSubmit={saveControl} className="grid gap-4 md:grid-cols-3">
            <Field label="Implementation Status">
              <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="not_assessed">Not Assessed</option>
                <option value="not_implemented">Not Implemented</option>
                <option value="evidence_required">Evidence Required</option>
                <option value="partially_implemented">Partially Implemented</option>
                <option value="implemented">Implemented</option>
                <option value="not_applicable">Not Applicable</option>
              </Select>
            </Field>
            <Field label="Verification Status">
              <Select value={verStatus} onChange={(e) => setVerStatus(e.target.value)}>
                <option value="unverified">Unverified</option>
                <option value="evidence_supported">Evidence Supported</option>
                {canVerify ? <option value="internal_verified">Internally Verified</option> : null}
              </Select>
            </Field>
            <Field label="Control Owner">
              <Input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="e.g. Cryptographic Engineering Lead" />
            </Field>
            <Field label="Gap Summary / Remediation Notes" className="md:col-span-3">
              <Textarea rows={2} value={gap} onChange={(e) => setGap(e.target.value)} placeholder="Document missing evidence or transition blockers…" />
            </Field>
            <label className="flex items-center gap-2 text-xs text-ink-2 md:col-span-2">
              <input type="checkbox" checked={createSla} onChange={(e) => setCreateSla(e.target.checked)} />
              Auto-create linked Remediation SLA if control has open gap
            </label>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Save Control</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Control Assessment Matrix" description="Click any control to update evidence linkage, owner, or create a linked remediation SLA.">
        <div className="space-y-3">
          {visible.map((c) => (
            <div key={c.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-cyan">{c.framework} · {c.requirement_id}</span>
                    {c.source_url ? (
                      <a href={c.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-ink-3 hover:text-cyan">
                        Standard <ExternalLink className="size-3" />
                      </a>
                    ) : null}
                  </div>
                  <div className="mt-1 text-sm font-medium text-ink">{c.title}</div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge color={STATUS_COLOR[c.status] ?? "#64748B"}>{fmt.label(c.status)}</Badge>
                  <Badge color={c.verification_status === "internal_verified" ? "#22C55E" : "#64748B"}>{fmt.label(c.verification_status)}</Badge>
                  <Button size="sm" variant="secondary" onClick={() => openEditor(c)}>Assess</Button>
                </div>
              </div>
              <p className="mt-2 text-ink-2">{c.description}</p>
              {c.gap_summary ? <div className="mt-1.5 text-warning">Gap: {c.gap_summary}</div> : null}
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
