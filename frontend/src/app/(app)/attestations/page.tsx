"use client";

import * as React from "react";
import { CheckCircle2, Plus, ScrollText, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { AttestationLedgerRow } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

interface AttResp {
  items: AttestationLedgerRow[];
  summary: Record<string, number>;
}

const TRUST_COLOR: Record<string, string> = {
  independently_verified: "#22C55E",
  evidence_supported: "#22D3EE",
  self_declared: "#F59E0B",
};

export default function AttestationsPage() {
  const attApi = useApi<AttResp>("/api/governance/attestations");
  const sups = useApi<{ items: { id: number; name: string }[] }>("/api/suppliers");

  const [showNew, setShowNew] = React.useState(false);
  const [supplierId, setSupplierId] = React.useState("");
  const [category, setCategory] = React.useState("pqc_readiness");
  const [scope, setScope] = React.useState("Supports ML-KEM-768 / ML-DSA-65");
  const [trust, setTrust] = React.useState("evidence_supported");
  const [claimKey, setClaimKey] = React.useState("supported_standard");
  const [claimVal, setClaimVal] = React.useState("NIST FIPS 203 & 204");
  const [busy, setBusy] = React.useState(false);

  if (attApi.error) return <ErrorState error={attApi.error} retry={attApi.reload} />;
  if (!attApi.data) return <Loading label="Loading Attestation Ledger" />;

  const { items, summary } = attApi.data;

  const issueNew = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supplierId || busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/attestations", {
        supplier_id: Number(supplierId),
        claim_category: category,
        scope,
        trust_level: trust,
        claims: { [claimKey.trim() || "claim"]: claimVal.trim(), timestamp_note: "Issued via Quantum Nexus" },
        disclosed_keys: [claimKey.trim() || "claim"],
        valid_days: 365,
      });
      toast.success("Signed ML-DSA-65 attestation issued");
      setShowNew(false);
      attApi.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Issue failed");
    } finally {
      setBusy(false);
    }
  };

  const verifyOne = async (id: number) => {
    try {
      const r = await api.post<AttestationLedgerRow>(`/api/governance/attestations/${id}/verify`, {});
      toast[r.valid ? "success" : "error"](r.valid ? `Attestation #${id} signature valid` : `Attestation #${id} invalid: ${r.reason ?? "revoked"}`);
      attApi.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Verification failed");
    }
  };

  const revokeOne = async (id: number) => {
    const reason = window.prompt("Revocation reason:");
    if (!reason) return;
    try {
      await api.post(`/api/governance/attestations/${id}/revoke`, { reason });
      toast.success(`Attestation #${id} revoked`);
      attApi.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Revocation failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #28"
        title="Privacy-Preserving Attestations"
        description="Canonical ML-DSA-65 signed supplier and organisation claims with selective field disclosure, trust classification, and revocation checks."
        actions={
          <Button onClick={() => setShowNew((v) => !v)}>
            <Plus className="size-4" /> Issue Attestation
          </Button>
        }
      />

      <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
        Signed attestations use ML-DSA-65 digital signatures over canonical JSON with salted selective claim disclosure. Zero-knowledge proofs are never falsely claimed, and self-declared items remain strictly labelled.
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Total Attestations" value={summary.total ?? 0} icon={ScrollText} />
        <StatCard label="Signature Valid" value={summary.valid ?? 0} icon={CheckCircle2} accent="#22C55E" />
        <StatCard label="Indep. Verified" value={summary.independently_verified ?? 0} icon={ShieldCheck} accent="#22C55E" />
        <StatCard label="Evidence Supported" value={summary.evidence_supported ?? 0} icon={ShieldAlert} accent="#22D3EE" />
        <StatCard label="Revoked" value={summary.revoked ?? 0} icon={XCircle} accent="#EF4444" />
      </div>

      {showNew ? (
        <Section title="Issue Signed ML-DSA-65 Attestation" description="Evidence-supported and independently verified levels strictly require existing uploaded evidence.">
          <form onSubmit={issueNew} className="grid gap-4 md:grid-cols-3">
            <Field label="Subject Supplier">
              <Select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} required>
                <option value="">Select supplier…</option>
                {(sups.data?.items ?? []).map((s) => (
                  <option key={s.id} value={String(s.id)}>{s.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Claim Category">
              <Select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="pqc_readiness">PQC Readiness Roadmap</option>
                <option value="ml_kem_support">ML-KEM Support</option>
                <option value="inventory_reviewed">Crypto Inventory Reviewed</option>
                <option value="controls_verified">Security Controls Verified</option>
              </Select>
            </Field>
            <Field label="Trust Classification">
              <Select value={trust} onChange={(e) => setTrust(e.target.value)}>
                <option value="self_declared">Self-Declared</option>
                <option value="evidence_supported">Evidence-Supported</option>
                <option value="independently_verified">Independently Verified</option>
              </Select>
            </Field>
            <Field label="Scope Description" className="md:col-span-3">
              <Input value={scope} onChange={(e) => setScope(e.target.value)} required />
            </Field>
            <Field label="Disclosed Claim Key">
              <Input value={claimKey} onChange={(e) => setClaimKey(e.target.value)} />
            </Field>
            <Field label="Disclosed Claim Value" className="md:col-span-2">
              <Input value={claimVal} onChange={(e) => setClaimVal(e.target.value)} />
            </Field>
            <div className="flex justify-end gap-2 md:col-span-3">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Sign &amp; Issue</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Attestation Verification Ledger" description="Verify canonical ML-DSA-65 cryptographic integrity, trust classification, and verification history.">
        {!items.length ? (
          <Empty title="No attestations recorded yet" />
        ) : (
          <div className="space-y-3">
            {items.map((a) => (
              <div key={a.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-ink">#{a.id} · {a.supplier_name} — {a.scope}</div>
                    <div className="mt-0.5 text-ink-3">
                      Algorithm {a.algorithm} · Issued {fmt.date(a.issued_at)} · Expires {fmt.date(a.expires_at)}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge color={TRUST_COLOR[a.trust_level] ?? "#64748B"}>{fmt.label(a.trust_level)}</Badge>
                    <Badge color={a.valid ? "#22C55E" : "#EF4444"}>{a.revoked ? "Revoked" : a.valid ? "Valid Signature" : "Invalid"}</Badge>
                    <Button size="sm" variant="secondary" onClick={() => verifyOne(a.id)}>Verify Signature</Button>
                    {!a.revoked ? <Button size="sm" variant="ghost" onClick={() => revokeOne(a.id)}>Revoke</Button> : null}
                  </div>
                </div>
                {a.disclosed_claims && Object.keys(a.disclosed_claims).length > 0 ? (
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    {Object.entries(a.disclosed_claims).map(([k, v]) => (
                      <span key={k} className="rounded border border-line bg-bg/60 px-2 py-1 font-mono text-[11px] text-ink-2">
                        {k}: <span className="text-ink">{typeof v === "object" ? JSON.stringify(v) : String(v)}</span>
                      </span>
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
