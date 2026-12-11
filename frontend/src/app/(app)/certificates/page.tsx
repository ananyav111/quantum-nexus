"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Clock, KeyRound, Plus } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { CertificateWatchboardResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

export default function CertificatesPage() {
  const wb = useApi<CertificateWatchboardResp>("/api/governance/certificates");
  const [busyId, setBusyId] = React.useState<number | null>(null);

  if (wb.error) return <ErrorState error={wb.error} retry={wb.reload} />;
  if (!wb.data) return <Loading label="Loading Certificate & Key Expiry Watchboard" />;

  const { summary, certificates, disclaimer } = wb.data;

  const createCertSla = async (cert: CertificateWatchboardResp["certificates"][number]) => {
    setBusyId(cert.asset_id);
    try {
      await api.post("/api/governance/slas", {
        title: `Remediate cert: ${cert.asset_name} (${cert.algorithm})`,
        source_type: "certificate",
        source_id: String(cert.asset_id),
        supplier_id: cert.supplier_id,
        priority: (cert.days_remaining !== null && cert.days_remaining <= 30) ? "critical" : "high",
        owner: cert.supplier_name,
        remediation_notes: `Target replacement: ${cert.recommended_target}. Conditions: ${cert.conditions.join(", ")}`,
      });
      toast.success(`Created Remediation SLA for ${cert.asset_name}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to create SLA");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="05 · Monitor · Feature #36"
        title="Certificate & Key Expiry Watchboard"
        description="Inventory-based lifecycle monitor tracking X.509 expiration windows, quantum-vulnerable signature/public keys, missing owners, and PQC migration gaps."
      />

      <div className="rounded-lg border border-cyan/25 bg-cyan/5 px-3.5 py-2.5 text-xs text-ink-2">
        {disclaimer}
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Tracked Certificates" value={summary.total ?? 0} icon={KeyRound} />
        <StatCard label="Expired" value={summary.expired ?? 0} icon={AlertTriangle} accent="#EF4444" />
        <StatCard label="Expiring <= 30d" value={summary.expiring_30d ?? 0} icon={Clock} accent="#EF4444" />
        <StatCard label="Expiring <= 90d" value={summary.expiring_90d ?? 0} icon={Clock} accent="#F59E0B" />
        <StatCard label="Quantum Vulnerable" value={summary.quantum_vulnerable ?? 0} icon={CheckCircle2} accent="#F59E0B" />
      </div>

      <Section title="Certificate Watchboard Inventory" description="Sorted by nearest expiration window and quantum vulnerability.">
        {!certificates.length ? (
          <Empty title="No certificates imported in workspace inventory yet">
            Upload PEM/CRT/CBOM certificates under Smart Discovery or Document Intelligence.
          </Empty>
        ) : (
          <div className="space-y-3">
            {certificates.map((c) => (
              <div key={c.asset_id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-ink">{c.asset_name}</div>
                    <div className="mt-0.5 text-ink-3">
                      {c.supplier_name}{c.application_name ? ` · ${c.application_name}` : ""} · Algorithm <span className="font-mono text-ink">{c.algorithm}</span> · Issuer {c.cert_issuer || "unknown"}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {c.days_remaining !== null ? (
                      <Badge color={c.days_remaining <= 30 ? "#EF4444" : c.days_remaining <= 90 ? "#F59E0B" : "#22C55E"}>
                        {c.days_remaining < 0 ? `Expired ${Math.abs(c.days_remaining)}d ago` : `${c.days_remaining}d remaining`}
                      </Badge>
                    ) : <Badge color="#64748B">No expiry date</Badge>}
                    {c.quantum_vulnerable ? <Badge color="#EF4444">Quantum Vulnerable</Badge> : <Badge color="#22C55E">PQC Safe</Badge>}
                    <Button size="sm" variant="secondary" disabled={busyId === c.asset_id} onClick={() => createCertSla(c)}>
                      <Plus className="size-3.5" /> Track SLA
                    </Button>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {c.conditions.map((cond, i) => (
                    <span key={i} className="rounded border border-line bg-bg/60 px-2 py-0.5 text-[11px] text-ink-2">{fmt.label(cond)}</span>
                  ))}
                  {c.recommended_target ? (
                    <span className="rounded border border-cyan/30 bg-cyan/5 px-2 py-0.5 text-[11px] text-cyan">Target: {c.recommended_target}</span>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
