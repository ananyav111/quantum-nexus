"use client";

import * as React from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CalendarClock, Check, Eye, RefreshCw, RotateCcw, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { EventRow } from "@/lib/types";
import { SEVERITY_COLORS, cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { ChartTooltip, DemoBanner, Empty, ErrorState, Kv, Loading, PageHeader, Section, StatCard } from "@/components/qn";

interface EventsResp {
  items: EventRow[];
  by_type: Record<string, number>;
  by_status: Record<string, number>;
  by_severity: Record<string, number>;
  by_day: { date: string; count: number }[];
  schedule: Record<string, string | number | boolean>;
  last_scan_at: string | null;
  assignees: { id: number; name: string }[];
}

const STATUS_COLOR: Record<string, string> = { open: "#EF4444", acknowledged: "#F59E0B", assigned: "#3B82F6", resolved: "#22C55E" };

export default function DriftPage() {
  const [status, setStatus] = React.useState("open");
  const [severity, setSeverity] = React.useState("");
  const [type, setType] = React.useState("");
  const qs = new URLSearchParams();
  if (status) qs.set("status", status);
  if (severity) qs.set("severity", severity);
  if (type) qs.set("event_type", type);
  const { data, error, loading, reload } = useApi<EventsResp>(`/api/monitoring/events?${qs}`);
  const [scanning, setScanning] = React.useState(false);

  const scan = async () => {
    setScanning(true);
    try {
      const r = await api.post<{ candidates: number; created: number; reassessments_scheduled: number }>("/api/monitoring/scan");
      toast.success(`Scan complete: ${r.candidates} conditions checked, ${r.created} new event(s), ${r.reassessments_scheduled} reassessment(s) scheduled`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setScanning(false);
    }
  };
  const act = async (id: number, action: string, extra: Record<string, unknown> = {}) => {
    try {
      await api.post(`/api/monitoring/events/${id}`, { action, ...extra });
      toast.success(`Event ${action === "assign" ? "assigned" : action + "d"}`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };

  if (loading && !data) return <Loading label="Loading drift events" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} retry={reload} />;
  return (
    <div>
      <PageHeader
        kicker="Drift monitoring"
        title="Quantum Readiness Drift Detector"
        description="Continuous detection of changes that erode readiness: expiring evidence and certificates, missed milestones, new vulnerable assets, failed compatibility tests, contradictions and readiness changes."
        actions={<Button onClick={scan} disabled={scanning}><RefreshCw className={cn(scanning && "animate-spin")} /> Run drift scan now</Button>}
      />
      <DemoBanner />
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
        {["open", "acknowledged", "assigned", "resolved"].map((s) => <StatCard key={s} label={fmt.label(s)} value={data.by_status[s] ?? 0} accent={STATUS_COLOR[s]} />)}
        <StatCard label="Last scan" value={fmt.ago(data.last_scan_at)} sub={fmt.datetime(data.last_scan_at)} accent="#22D3EE" icon={CalendarClock} />
      </div>
      <div className="mb-5 grid gap-4 xl:grid-cols-3">
        <Section className="xl:col-span-2" title="Detection frequency" description="Events detected per day — how often readiness drifts">
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_day} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => fmt.date(d).slice(0, 6)} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                <Tooltip content={<ChartTooltip />} cursor={{ fill: "#172235" }} labelFormatter={(d) => fmt.date(String(d))} />
                <Bar dataKey="count" name="Events" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Reassessment schedule" description="Proposed demonstration defaults — configurable in Settings">
          <Kv k="Technical checks" v={String(data.schedule.technical_checks)} />
          <Kv k="Supplier evidence review" v={String(data.schedule.evidence_review)} />
          <Kv k="Readiness reassessment" v={String(data.schedule.readiness_reassessment)} />
          <Kv k="Event-triggered reassessment" v={data.schedule.event_triggered ? "immediate (next 14 days)" : "off"} />
          <Kv k="Evidence expiry warning" v={`${data.schedule.evidence_expiry_warning_days} days`} />
          <Kv k="Certificate expiry warning" v={`${data.schedule.certificate_expiry_warning_days} days`} />
          <p className="mt-2 text-[10px] text-ink-3">{String(data.schedule.note)}</p>
        </Section>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface/70 p-3">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{Object.keys(STATUS_COLOR).map((s) => <option key={s} value={s}>{fmt.label(s)}</option>)}</Select>
        <Select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Severity"><option value="">All severities</option>{["high", "medium", "low", "info"].map((s) => <option key={s} value={s}>{fmt.label(s)}</option>)}</Select>
        <Select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type"><option value="">All event types</option>{Object.entries(data.by_type).map(([k, v]) => <option key={k} value={k}>{fmt.label(k)} ({v})</option>)}</Select>
        <span className="ml-auto text-xs text-ink-3">{data.items.length} event(s)</span>
      </div>

      {data.items.length === 0 ? <Empty title="No events match">Run a drift scan or change filters.</Empty> : (
        <div className="overflow-hidden rounded-xl border border-line bg-[#0b1220] font-mono">
          {data.items.map((e) => (
            <div key={e.id} className="grid grid-cols-[150px_70px_1fr_auto] items-start gap-3 border-b border-line-soft px-4 py-2.5 text-xs hover:bg-surface/60">
              <span className="text-ink-3">{fmt.datetime(e.detected_at)}</span>
              <span className="uppercase" style={{ color: SEVERITY_COLORS[e.severity] }}>{e.severity}</span>
              <div className="font-sans">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {e.supplier_id ? <Link href={`/suppliers/${e.supplier_id}`} className="hover:text-cyan">{e.title}</Link> : e.title}
                  <Badge color={STATUS_COLOR[e.status]}>{e.status}</Badge>
                  <span className="text-[10px] text-ink-3">{fmt.label(e.event_type)} · trigger: {e.trigger}{e.reassessment_required ? " · reassessment scheduled" : ""}{e.is_demo ? " · demo" : ""}</span>
                </div>
                <div className="mt-0.5 text-ink-2">{e.description}</div>
                {e.assignee_name ? <div className="mt-0.5 text-[11px] text-blue-300">Assigned to {e.assignee_name}</div> : null}
                {e.resolution_note ? <div className="mt-0.5 text-[11px] text-verified">Note: {e.resolution_note}</div> : null}
              </div>
              <div className="flex items-center gap-1 font-sans">
                {e.status === "open" ? <Button size="sm" variant="ghost" onClick={() => act(e.id, "acknowledge")}><Eye /> Ack</Button> : null}
                {e.status !== "resolved" ? (
                  <Select className="h-8 w-28 text-xs" value="" onChange={(ev) => ev.target.value && act(e.id, "assign", { assignee_id: +ev.target.value })} aria-label="Assign">
                    <option value="">Assign…</option>
                    {data.assignees.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
                  </Select>
                ) : null}
                {e.status !== "resolved" ? (
                  <Button size="sm" variant="ghost" onClick={() => { const note = window.prompt("Resolution note:"); if (note !== null) act(e.id, "resolve", { note }); }}><Check /> Resolve</Button>
                ) : <Button size="sm" variant="ghost" onClick={() => act(e.id, "reopen")}><RotateCcw /> Reopen</Button>}
              </div>
            </div>
          ))}
        </div>
      )}
      <p className="mt-3 flex items-center gap-1 text-[11px] text-ink-3"><UserPlus className="size-3" /> Assignment, acknowledgement and resolution are audit-logged.</p>
    </div>
  );
}
