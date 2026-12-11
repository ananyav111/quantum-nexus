"use client";

import * as React from "react";
import { Bell, Lock, Play, Plus } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { WebhooksResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";

export default function WebhooksPage() {
  const { me } = useMe();
  const wh = useApi<WebhooksResp>("/api/governance/webhooks");
  const [showNew, setShowNew] = React.useState(false);
  const [name, setName] = React.useState("");
  const [url, setUrl] = React.useState("");
  const [secret, setSecret] = React.useState("");
  const [minSev, setMinSev] = React.useState("high");
  const [busy, setBusy] = React.useState(false);

  if (wh.error) return <ErrorState error={wh.error} retry={wh.reload} />;
  if (!wh.data) return <Loading label="Loading Alert & Webhook Connectors" />;

  const { connectors, deliveries, notice } = wh.data;
  const canEdit = Boolean(me?.role && ["platform_admin", "org_admin", "ciso"].includes(me.role));

  const createHook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !url.trim() || busy) return;
    setBusy(true);
    try {
      await api.post("/api/governance/webhooks", {
        name,
        url,
        secret,
        min_severity: minSev,
        enabled: false,
        confirmed_active: false,
      });
      toast.success("Webhook saved safely (starts inactive until confirmed active)");
      setName("");
      setUrl("");
      setSecret("");
      setShowNew(false);
      wh.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to register webhook");
    } finally {
      setBusy(false);
    }
  };

  const toggleState = async (id: number, patch: { enabled?: boolean; confirmed_active?: boolean }) => {
    try {
      await api.patch(`/api/governance/webhooks/${id}`, patch);
      toast.success("Webhook state updated");
      wh.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  const testTrigger = async (id: number) => {
    try {
      const r = await api.post<{ status: string; message?: string; http_status?: number }>(`/api/governance/webhooks/${id}/trigger`, {
        event_type: "critical_warning",
        severity: "high",
        summary: { message: "Quantum Nexus manual verification test" },
      });
      toast[r.status === "delivered" ? "success" : "info"](`Dispatch status: ${r.status}${r.http_status ? ` (HTTP ${r.http_status})` : ""}`);
      wh.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Trigger failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="05 · Monitor · Feature #38"
        title="Alert & Webhook Connector Configuration"
        description="Configure external SIEM / SOC webhook targets with SSRF URL validation, Fernet-encrypted secrets, HMAC-SHA256 payload signatures, and delivery tracking."
        actions={
          canEdit ? (
            <Button onClick={() => setShowNew((v) => !v)}>
              <Plus className="size-4" /> Register Webhook
            </Button>
          ) : null
        }
      />

      <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
        {notice}
      </div>

      {showNew ? (
        <Section title="Register SSRF-Guarded Webhook Connector" description="Localhost, private RFC-1918 subnets, link-local metadata endpoints, and non-HTTP(S) schemes are blocked.">
          <form onSubmit={createHook} className="grid gap-4 md:grid-cols-2">
            <Field label="Connector Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. SOC SIEM PQC Alerts" required /></Field>
            <Field label="Minimum Severity Threshold">
              <Select value={minSev} onChange={(e) => setMinSev(e.target.value)}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </Select>
            </Field>
            <Field label="External HTTPS Endpoint URL"><Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://hooks.example.org/pqc" required /></Field>
            <Field label="HMAC Signing Secret (Encrypted at rest, never shown again)"><Input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="whsec_…" /></Field>
            <div className="flex justify-end gap-2 md:col-span-2">
              <Button type="button" variant="secondary" onClick={() => setShowNew(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}>Save Connector</Button>
            </div>
          </form>
        </Section>
      ) : null}

      <Section title="Configured Connectors">
        {!connectors.length ? (
          <Empty title="No webhook connectors configured" />
        ) : (
          <div className="space-y-3">
            {connectors.map((c) => (
              <div key={c.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Bell className="size-4 text-cyan" />
                      <span className="text-sm font-medium text-ink">{c.name}</span>
                      {c.has_secret ? <Badge color="#22C55E"><Lock className="size-3" /> HMAC Encrypted</Badge> : null}
                      <Badge color={c.enabled && c.confirmed_active ? "#22C55E" : "#64748B"}>
                        {c.enabled && c.confirmed_active ? "Active" : "Inactive (Safe Skip)"}
                      </Badge>
                    </div>
                    <div className="mt-1 font-mono text-ink-3">{c.url} · min severity: {c.min_severity}</div>
                  </div>
                  {canEdit ? (
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" variant="secondary" onClick={() => toggleState(c.id, { enabled: !c.enabled })}>
                        {c.enabled ? "Disable" : "Enable"}
                      </Button>
                      <Button size="sm" variant="secondary" onClick={() => toggleState(c.id, { confirmed_active: !c.confirmed_active })}>
                        {c.confirmed_active ? "Unconfirm" : "Confirm Active"}
                      </Button>
                      <Button size="sm" onClick={() => testTrigger(c.id)}>
                        <Play className="size-3.5" /> Test Dispatch
                      </Button>
                    </div>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section title="Recent Delivery Logs">
        {!deliveries.length ? (
          <Empty title="No webhook dispatch attempts logged yet" />
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-xs">
              <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3">
                <tr>{["Time", "Event", "Severity", "Status", "HMAC Preview", "Detail"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {deliveries.map((d) => (
                  <tr key={d.id}>
                    <td className="px-3 py-2">{fmt.date(d.created_at)}</td>
                    <td className="px-3 py-2 font-mono">{d.event_type}</td>
                    <td className="px-3 py-2">{d.severity}</td>
                    <td className="px-3 py-2"><Badge color={d.status === "delivered" ? "#22C55E" : d.status === "failed" ? "#EF4444" : "#F59E0B"}>{d.status}</Badge></td>
                    <td className="px-3 py-2 font-mono text-[10px] text-ink-3">{d.signature_header || "none"}</td>
                    <td className="px-3 py-2 text-ink-2">{d.error_message || `HTTP ${d.http_status}`}</td>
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
