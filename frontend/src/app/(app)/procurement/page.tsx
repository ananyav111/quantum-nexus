"use client";

import * as React from "react";
import { CheckCircle2, Copy, Scale, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { ProcurementClausesResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Select, Textarea } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";

export default function ProcurementPage() {
  const { me } = useMe();
  const pr = useApi<ProcurementClausesResp>("/api/governance/procurement");
  const [supplierType, setSupplierType] = React.useState("cloud_provider");
  const [category, setCategory] = React.useState("pqc_migration_commitments");
  const [expectations, setExpectations] = React.useState("Annual CycloneDX CBOM disclosure and hybrid TLS transition before 2030");
  const [busy, setBusy] = React.useState(false);

  const [editId, setEditId] = React.useState<number | null>(null);
  const [editText, setEditText] = React.useState("");

  if (pr.error) return <ErrorState error={pr.error} retry={pr.reload} />;
  if (!pr.data) return <Loading label="Loading PQC Procurement Clause Generator" />;

  const { categories, items, legal_disclaimer } = pr.data;
  const canApprove = Boolean(me?.role && ["platform_admin", "org_admin", "ciso", "cio"].includes(me.role));

  const generateClause = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/procurement/generate", {
        supplier_type: supplierType,
        clause_category: category,
        standards: ["NIST FIPS 203", "NIST FIPS 204", "NIST FIPS 205"],
        migration_expectations: expectations,
      });
      toast.success("Generated RAG-grounded procurement clause draft");
      pr.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Clause generation failed");
    } finally {
      setBusy(false);
    }
  };

  const saveOrApprove = async (id: number, status?: string) => {
    try {
      await api.patch(`/api/governance/procurement/${id}`, {
        draft_text: editId === id ? editText : undefined,
        status,
      });
      toast.success(status ? `Clause marked ${status}` : "Clause text saved");
      setEditId(null);
      pr.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  const copyClause = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success("Clause draft copied to clipboard");
    } catch {
      toast.error("Clipboard unavailable");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="04 · Act · Feature #39"
        title="PQC Procurement & Contract Clause Generator"
        description="Generate structured, editable procurement contract clause drafts tailored to supplier type and industry expectations."
      />

      <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
        {legal_disclaimer}
      </div>

      <Section title="Generate Contract Clause Draft" description="Combines industry profile, NIST FIPS 203/204/205 RAG excerpts, and supplier obligations.">
        <form onSubmit={generateClause} className="grid gap-4 md:grid-cols-2">
          <Field label="Supplier Category">
            <Select value={supplierType} onChange={(e) => setSupplierType(e.target.value)}>
              <option value="cloud_provider">Cloud Provider</option>
              <option value="identity_provider">Identity Provider</option>
              <option value="certificate_authority">Certificate Authority</option>
              <option value="payment_gateway">Payment Gateway</option>
              <option value="software_vendor">Software Vendor</option>
            </Select>
          </Field>
          <Field label="Clause Category">
            <Select value={category} onChange={(e) => setCategory(e.target.value)}>
              {Object.entries(categories).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </Select>
          </Field>
          <Field label="Migration & Disclosure Expectations" className="md:col-span-2">
            <Textarea rows={2} value={expectations} onChange={(e) => setExpectations(e.target.value)} />
          </Field>
          <div className="flex justify-end md:col-span-2">
            <Button type="submit" disabled={busy}>
              <Sparkles className="size-4" /> Generate Draft Clause
            </Button>
          </div>
        </form>
      </Section>

      <Section title="Saved Clause Drafts">
        {!items.length ? (
          <Empty title="No procurement clauses drafted yet" />
        ) : (
          <div className="space-y-4">
            {items.map((c) => (
              <div key={c.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Scale className="size-4 text-cyan" />
                    <span className="text-sm font-medium text-ink">{c.title}</span>
                    <Badge color={c.status === "approved" ? "#22C55E" : "#F59E0B"}>{fmt.label(c.status)}</Badge>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Button size="sm" variant="secondary" onClick={() => copyClause(c.draft_text)}><Copy className="size-3.5" /> Copy</Button>
                    <Button size="sm" variant="secondary" onClick={() => { setEditId(editId === c.id ? null : c.id); setEditText(c.draft_text); }}>
                      {editId === c.id ? "Cancel Edit" : "Edit Text"}
                    </Button>
                    {c.status !== "approved" && canApprove ? (
                      <Button size="sm" onClick={() => saveOrApprove(c.id, "approved")}><CheckCircle2 className="size-3.5" /> Approve</Button>
                    ) : null}
                  </div>
                </div>
                {editId === c.id ? (
                  <div className="space-y-2">
                    <Textarea rows={8} value={editText} onChange={(e) => setEditText(e.target.value)} className="font-mono text-xs" />
                    <div className="flex justify-end"><Button size="sm" onClick={() => saveOrApprove(c.id)}>Save Edits</Button></div>
                  </div>
                ) : (
                  <pre className="whitespace-pre-wrap rounded-lg border border-line bg-bg/50 p-3 font-sans leading-relaxed text-ink">{c.draft_text}</pre>
                )}
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
