"use client";

import * as React from "react";
import { CheckCircle2, Download, History, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { AuditLogRow, AuditVerifyResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";

interface AuditResp {
  items: AuditLogRow[];
  total_matched: number;
  integrity: AuditVerifyResp;
}

export default function AuditPage() {
  const [q, setQ] = React.useState("");
  const [action, setAction] = React.useState("");
  const [userEmail, setUserEmail] = React.useState("");
  const path = React.useMemo(() => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (action) p.set("action", action);
    if (userEmail) p.set("user_email", userEmail);
    const qs = p.toString();
    return `/api/governance/audit${qs ? `?${qs}` : ""}`;
  }, [q, action, userEmail]);

  const auditApi = useApi<AuditResp>(path);
  const [checking, setChecking] = React.useState(false);

  const runVerify = async () => {
    setChecking(true);
    try {
      const res = await api.get<AuditVerifyResp>("/api/governance/audit/verify");
      toast[res.chain_valid ? "success" : "error"](res.note);
      auditApi.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Verification check failed");
    } finally {
      setChecking(false);
    }
  };

  if (auditApi.error) return <ErrorState error={auditApi.error} retry={auditApi.reload} />;
  if (!auditApi.data) return <Loading label="Loading Enterprise Audit Explorer" />;

  const { items, integrity } = auditApi.data;

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="06 · Govern · Feature #31"
        title="Enterprise Audit Trail Explorer"
        description="Searchable immutable security audit log protected by sequential SHA-256 application hash chaining for tamper detection."
        actions={
          <div className="flex flex-wrap gap-2">
            <a href="/api/governance/audit/export.csv" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-surface px-3 text-xs font-medium text-ink hover:bg-surface-2">
              <Download className="size-3.5" /> Export CSV
            </a>
            <Button onClick={runVerify} disabled={checking}>
              <History className="size-4" /> Verify Hash Chain
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        <StatCard
          label="Chain Integrity"
          value={integrity.chain_valid ? "Intact" : "Tamper Alert"}
          sub={integrity.note}
          icon={integrity.chain_valid ? CheckCircle2 : ShieldAlert}
          accent={integrity.chain_valid ? "#22C55E" : "#EF4444"}
        />
        <StatCard label="Hash-Chained Entries" value={integrity.chained_records} sub={`of ${integrity.total_records} total`} icon={History} accent="#22D3EE" />
        <StatCard label="Filtered Events" value={items.length} icon={CheckCircle2} />
      </div>

      <Section title="Filter Audit Events" description="Strict organisation-isolated audit records; restricted to CISO and Administrator roles.">
        <div className="mb-4 grid gap-3 md:grid-cols-3">
          <Input placeholder="Search keyword…" value={q} onChange={(e) => setQ(e.target.value)} />
          <Input placeholder="Filter action (e.g. decision, webhook, sla)…" value={action} onChange={(e) => setAction(e.target.value)} />
          <Input placeholder="Filter actor email…" value={userEmail} onChange={(e) => setUserEmail(e.target.value)} />
        </div>

        {!items.length ? (
          <Empty title="No matching audit events" />
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-xs">
              <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3">
                <tr>{["ID", "Timestamp", "Actor", "Action", "Resource", "Entry Hash"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {items.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 font-mono text-ink-3">#{r.id}</td>
                    <td className="px-3 py-2">{fmt.date(r.created_at)}</td>
                    <td className="px-3 py-2">{r.user_email || "system"}</td>
                    <td className="px-3 py-2"><Badge color="#22D3EE">{r.action}</Badge></td>
                    <td className="px-3 py-2 font-mono text-ink-2">{r.entity_type} {r.entity_id}</td>
                    <td className="px-3 py-2 font-mono text-[10px] text-ink-3">{r.entry_hash ? `${r.entry_hash.slice(0, 14)}…` : "legacy"}</td>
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
