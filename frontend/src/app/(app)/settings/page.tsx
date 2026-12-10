"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { Briefcase, Building2, Globe2, RotateCcw, Save, Scale, ShieldCheck, SlidersHorizontal, Users } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import { fmt } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { IndustryTab } from "@/components/industry-settings";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select } from "@/components/ui/input";
import { Slider } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ErrorState, Kv, Loading, PageHeader, Section } from "@/components/qn";

interface SettingsResp {
  effective: {
    risk_weights: Record<string, number>;
    risk_thresholds: Record<string, number>;
    confidence_config: { type_weights: Record<string, number>; fresh_days: number; stale_days: number; levels: Record<string, number> };
    lifetime_scenario: { active: string; scenarios: Record<string, { label: string; z_years: number }> };
    monitoring_schedule: Record<string, string | number | boolean>;
  };
  can_edit: boolean;
  notice: string;
}

export default function SettingsPage() {
  const sp = useSearchParams();
  return (
    <div>
      <PageHeader kicker="Workspace" title="Settings" description="Model configuration, users, customer workspaces, market comparison and security." />
      <Tabs defaultValue={sp.get("tab") ?? "model"}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="model"><SlidersHorizontal /> Model configuration</TabsTrigger>
          <TabsTrigger value="industry"><Globe2 /> Industry &amp; templates</TabsTrigger>
          <TabsTrigger value="users"><Users /> Users &amp; roles</TabsTrigger>
          <TabsTrigger value="workspaces"><Building2 /> Workspaces</TabsTrigger>
          <TabsTrigger value="market"><Scale /> Market comparison</TabsTrigger>
          <TabsTrigger value="security"><ShieldCheck /> Security</TabsTrigger>
        </TabsList>
        <TabsContent value="model"><ModelTab /></TabsContent>
        <TabsContent value="industry"><IndustryTab /></TabsContent>
        <TabsContent value="users"><UsersTab /></TabsContent>
        <TabsContent value="workspaces"><WorkspacesTab /></TabsContent>
        <TabsContent value="market"><MarketTab /></TabsContent>
        <TabsContent value="security"><SecurityTab /></TabsContent>
      </Tabs>
    </div>
  );
}

function ModelTab() {
  const { data, error, reload } = useApi<SettingsResp>("/api/settings");
  const [wE, setW] = React.useState<Record<string, number> | null>(null);
  const [tE, setT] = React.useState<Record<string, number> | null>(null);
  const [lifeE, setLife] = React.useState<SettingsResp["effective"]["lifetime_scenario"] | null>(null);
  const [twE, setTw] = React.useState<Record<string, number> | null>(null);
  const [monE, setMon] = React.useState<Record<string, string | number | boolean> | null>(null);
  const [busy, setBusy] = React.useState(false);
  const w = wE ?? data?.effective.risk_weights ?? null;
  const t = tE ?? data?.effective.risk_thresholds ?? null;
  const life = lifeE ?? data?.effective.lifetime_scenario ?? null;
  const tw = twE ?? data?.effective.confidence_config.type_weights ?? null;
  const mon = monE ?? data?.effective.monitoring_schedule ?? null;
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data || !w || !t || !life || !tw || !mon) return <Loading />;
  const sum = Object.values(w).reduce((a, b) => a + b, 0);
  const save = async () => {
    setBusy(true);
    try {
      await api.put("/api/settings", { risk_weights: w, risk_thresholds: t, lifetime_scenario: { active: life.active, scenarios: Object.fromEntries(Object.entries(life.scenarios).map(([k, v]) => [k, { z_years: v.z_years }])) }, confidence_config: { type_weights: tw }, monitoring_schedule: mon });
      toast.success("Configuration saved — all scores recalculated across the workspace");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };
  const reset = async () => {
    if (!window.confirm("Reset all model parameters to defaults?")) return;
    await api.post("/api/settings/reset");
    setW(null); setT(null); setLife(null); setTw(null); setMon(null);
    toast.success("Defaults restored");
    reload();
  };
  return (
    <div>
      <div className="mb-4 flex items-center justify-between rounded-xl border border-warning/30 bg-warning/5 px-4 py-2 text-xs text-warning">
        <span>{data.notice} Weights are normalised by their sum ({sum.toFixed(2)}).</span>
        {data.can_edit ? <div className="flex gap-2"><Button size="sm" variant="ghost" onClick={reset}><RotateCcw /> Defaults</Button><Button size="sm" onClick={save} disabled={busy}><Save /> Save & recalculate</Button></div> : <Badge>read-only for your role</Badge>}
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Section title="Risk weights" description="Risk = 100 × Σ wᵢ·fᵢ / Σ wᵢ">
          <div className="space-y-3">
            {Object.entries(w).map(([k, v]) => (
              <div key={k}>
                <div className="mb-1 flex justify-between text-xs"><span className="text-ink-2">{fmt.label(k)}</span><span className="font-mono">{v.toFixed(2)} · {((100 * v) / (sum || 1)).toFixed(0)}%</span></div>
                <Slider min={0} max={0.5} step={0.01} value={[v]} disabled={!data.can_edit} onValueChange={(x) => setW({ ...w, [k]: x[0] })} />
              </div>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2">
            {["medium", "high", "critical"].map((k) => <Field key={k} label={`${fmt.label(k)} ≥`}><Input type="number" min={1} max={100} value={t[k]} disabled={!data.can_edit} onChange={(e) => setT({ ...t, [k]: +e.target.value })} /></Field>)}
          </div>
        </Section>
        <Section title="Record lifetime (Mosca Z)" description="CRQC planning scenarios — uncertain assumptions">
          <Field label="Active scenario"><Select className="w-full" value={life.active} disabled={!data.can_edit} onChange={(e) => setLife({ ...life, active: e.target.value })}>{Object.entries(life.scenarios).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select></Field>
          <div className="mt-3 space-y-3">
            {Object.entries(life.scenarios).map(([k, v]) => (
              <div key={k}>
                <div className="mb-1 flex justify-between text-xs"><span className="text-ink-2">{v.label}</span><span className="font-mono">Z = {v.z_years}y</span></div>
                <Slider min={2} max={30} step={1} value={[v.z_years]} disabled={!data.can_edit} onValueChange={(x) => setLife({ ...life, scenarios: { ...life.scenarios, [k]: { ...v, z_years: x[0] } } })} />
              </div>
            ))}
          </div>
          <div className="mt-5 border-t border-line pt-4">
            <div className="mb-2 text-xs font-semibold">Monitoring schedule</div>
            <div className="grid grid-cols-2 gap-2">
              {(["technical_checks", "evidence_review", "readiness_reassessment"] as const).map((k) => (
                <Field key={k} label={fmt.label(k)}><Select className="w-full" value={String(mon[k])} disabled={!data.can_edit} onChange={(e) => setMon({ ...mon, [k]: e.target.value })}>{["daily", "weekly", "monthly", "quarterly", "annually"].map((x) => <option key={x}>{x}</option>)}</Select></Field>
              ))}
              <Field label="Evidence expiry warning (days)"><Input type="number" min={1} max={365} value={Number(mon.evidence_expiry_warning_days)} disabled={!data.can_edit} onChange={(e) => setMon({ ...mon, evidence_expiry_warning_days: +e.target.value })} /></Field>
            </div>
          </div>
        </Section>
        <Section title="Evidence confidence weights" description="Base strength of each evidence type (0–1)">
          <div className="space-y-3">
            {Object.entries(tw).map(([k, v]) => (
              <div key={k}>
                <div className="mb-1 flex justify-between text-xs"><span className="text-ink-2">{fmt.label(k)}</span><span className="font-mono">{v.toFixed(2)}</span></div>
                <Slider min={0} max={1} step={0.05} value={[v]} disabled={!data.can_edit} onValueChange={(x) => setTw({ ...tw, [k]: x[0] })} />
              </div>
            ))}
          </div>
          <div className="mt-3 text-[11px] text-ink-3">Freshness: full ≤ {data.effective.confidence_config.fresh_days} days, zero at {data.effective.confidence_config.stale_days} days. Levels: high ≥ {data.effective.confidence_config.levels.high}, medium ≥ {data.effective.confidence_config.levels.medium}.</div>
        </Section>
      </div>
    </div>
  );
}

function UsersTab() {
  const { data, error, reload } = useApi<{ roles: Record<string, string>; items: { id: number; name: string; email: string; role: string; role_label: string; is_active: boolean; last_login_at: string | null; supplier_id: number | null }[]; can_manage: boolean }>("/api/users");
  const [f, setF] = React.useState({ name: "", email: "", role: "security_analyst", password: "" });
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/users", f);
      toast.success("User created");
      setF({ name: "", email: "", role: "security_analyst", password: "" });
      reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
      <div className="overflow-hidden rounded-xl border border-line">
        <table className="w-full text-sm">
          <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr><th className="px-4 py-2">Name</th><th className="px-4 py-2">Email</th><th className="px-4 py-2">Role</th><th className="px-4 py-2">Last login</th></tr></thead>
          <tbody className="divide-y divide-line-soft">
            {data.items.map((u) => <tr key={u.id} className="bg-surface/40"><td className="px-4 py-2">{u.name}</td><td className="px-4 py-2 font-mono text-xs">{u.email}</td><td className="px-4 py-2"><Badge color={u.role === "supplier_user" ? "#A78BFA" : "#3B82F6"}>{u.role_label}</Badge></td><td className="px-4 py-2 text-xs text-ink-2">{fmt.datetime(u.last_login_at)}</td></tr>)}
          </tbody>
        </table>
      </div>
      <Section title="Add user" description={data.can_manage ? "Supplier users are created through scoped invitations" : "Only administrators can add users"}>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Name"><Input required value={f.name} disabled={!data.can_manage} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Email"><Input type="email" required value={f.email} disabled={!data.can_manage} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Role"><Select className="w-full" value={f.role} disabled={!data.can_manage} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(data.roles).filter(([k]) => !["platform_admin", "supplier_user"].includes(k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <Field label="Initial password" hint="Minimum 10 characters"><Input type="password" required minLength={10} value={f.password} disabled={!data.can_manage} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <Button type="submit" className="w-full" disabled={!data.can_manage}>Create user</Button>
        </form>
      </Section>
    </div>
  );
}

function WorkspacesTab() {
  const { me } = useMe();
  const { data, error, reload } = useApi<{ id: number; name: string; industry: string; industry_key?: string; region: string; is_demo: boolean; suppliers: number; assessed: number; avg_risk: number; created_at: string; active: boolean }[]>("/api/workspaces");
  const { data: indData } = useApi<{ templates: { key: string; label: string }[] }>("/api/industries");
  const [f, setF] = React.useState({ name: "", industry: "Banking & Financial Services", industry_key: "banking_finance", region: "Global" });
  const canCreate = me && ["consultant", "platform_admin"].includes(me.role);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const r = await api.post<{ id: number }>("/api/workspaces", f);
      toast.success("Customer workspace created — switching to it");
      await api.post("/api/auth/switch-workspace", { organisation_id: r.id });
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
      window.location.assign("/suppliers");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };
  const sw = async (id: number) => {
    await api.post("/api/auth/switch-workspace", { organisation_id: id });
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
    window.location.assign("/");
  };
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
      <div className="grid gap-3 md:grid-cols-2">
        {data.map((w) => (
          <div key={w.id} className="rounded-xl border border-line bg-surface/70 p-4">
            <div className="flex items-center justify-between"><div className="flex items-center gap-2 text-sm font-semibold"><Building2 className="size-4 text-cyan" /> {w.name}</div>{w.active ? <Badge color="#22D3EE">active</Badge> : <Button size="sm" variant="secondary" onClick={() => sw(w.id)}>Switch</Button>}</div>
            <div className="mt-1 text-xs text-ink-2">{w.industry} · {w.region}{w.is_demo ? " · demo data" : ""}</div>
            <div className="mt-3"><Kv k="Suppliers" v={w.suppliers} /><Kv k="Assessed" v={w.assessed} /><Kv k="Average risk" v={w.avg_risk} /></div>
          </div>
        ))}
      </div>
      <Section title="Create customer workspace" description="Consultants assess customer environments in isolated workspaces">
        <form onSubmit={create} className="space-y-3">
          <Field label="Organisation name"><Input required minLength={3} value={f.name} disabled={!canCreate} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Industry template">
            <Select
              className="w-full"
              value={f.industry_key}
              disabled={!canCreate}
              onChange={(e) => {
                const k = e.target.value;
                const found = indData?.templates.find((t) => t.key === k);
                setF({ ...f, industry_key: k, industry: found?.label ?? f.industry });
              }}
            >
              {(indData?.templates ?? [
                { key: "banking_finance", label: "Banking & Financial Services" },
                { key: "healthcare", label: "Healthcare" },
                { key: "aerospace", label: "Aerospace" },
                { key: "defence", label: "Defence" },
                { key: "pharmaceuticals", label: "Pharmaceuticals" },
                { key: "telecommunications", label: "Telecommunications" },
                { key: "manufacturing", label: "Manufacturing" },
                { key: "energy", label: "Energy & Utilities" },
                { key: "logistics", label: "Logistics & Supply Chain" },
                { key: "government", label: "Government & Public Sector" },
                { key: "custom", label: "Custom Industry" },
              ]).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
            </Select>
          </Field>
          {f.industry_key === "custom" ? (
            <Field label="Custom industry label"><Input value={f.industry} disabled={!canCreate} onChange={(e) => setF({ ...f, industry: e.target.value })} /></Field>
          ) : null}
          <Field label="Region"><Input value={f.region} disabled={!canCreate} onChange={(e) => setF({ ...f, region: e.target.value })} /></Field>
          <Button className="w-full" type="submit" disabled={!canCreate}><Briefcase /> Create & open workspace</Button>
          {!canCreate ? <p className="text-[11px] text-ink-3">Sign in as consultant@nexus.demo to create workspaces.</p> : <p className="text-[11px] text-ink-3">Next step: import a supplier CSV — coverage, risk distribution and next actions appear immediately.</p>}
        </form>
      </Section>
    </div>
  );
}

function MarketTab() {
  const { data, error, reload } = useApi<{ capabilities: Record<string, string>; legend: Record<string, string>; entries: { id: number; solution_category: string; examples: string; description: string; capabilities: Record<string, string>; sources: { label: string; url: string }[]; notes: string }[]; disclaimer: string; can_edit: boolean }>("/api/market");
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const color: Record<string, string> = { documented: "#22C55E", varies: "#F59E0B", not_evaluated: "#64748B", not_applicable: "#334155" };
  const update = async (id: number, cap: string, value: string) => {
    try {
      await api.put(`/api/market/${id}`, { capabilities: { [cap]: value } });
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  return (
    <div>
      <p className="mb-3 rounded-lg border border-warning/30 bg-warning/5 px-3 py-2 text-xs text-warning">{data.disclaimer}</p>
      <div className="mb-3 flex flex-wrap gap-3 text-xs">{Object.entries(data.legend).map(([k, v]) => <span key={k} className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: color[k] }} />{v}</span>)}</div>
      <div className="overflow-x-auto rounded-xl border border-line">
        <table className="w-full min-w-[1200px] text-xs">
          <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr><th className="px-3 py-2">Solution category</th>{Object.values(data.capabilities).map((c) => <th key={c} className="px-2 py-2 text-center">{c}</th>)}</tr></thead>
          <tbody className="divide-y divide-line-soft">
            {data.entries.map((e) => (
              <tr key={e.id} className={e.solution_category.startsWith("Quantum Nexus") ? "bg-primary/10" : "bg-surface/40"}>
                <td className="max-w-[280px] px-3 py-2 align-top">
                  <div className="font-semibold">{e.solution_category}</div>
                  <div className="text-ink-2">{e.examples}</div>
                  <div className="mt-1 text-[10px] text-ink-3">{e.notes}</div>
                  {e.sources.map((s) => <a key={s.url} href={s.url} target="_blank" rel="noopener noreferrer" className="block text-[10px] text-cyan">{s.label} ↗</a>)}
                </td>
                {Object.keys(data.capabilities).map((c) => (
                  <td key={c} className="px-2 py-2 text-center align-middle">
                    {data.can_edit ? (
                      <Select className="h-7 text-[10px]" value={e.capabilities[c]} onChange={(ev) => update(e.id, c, ev.target.value)} aria-label={c}>{Object.keys(color).map((s) => <option key={s} value={s}>{s}</option>)}</Select>
                    ) : <span className="inline-block size-3 rounded-sm" title={e.capabilities[c]} style={{ background: color[e.capabilities[c]] }} />}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SecurityTab() {
  const rows: [string, string][] = [
    ["Authentication", "bcrypt password hashing; signed JWT session in an httpOnly, SameSite=Strict cookie (Bearer tokens also accepted for API clients)."],
    ["Role-based access control", "8 roles with explicit permission sets enforced server-side on every endpoint (see API_DOCUMENTATION.md)."],
    ["Organisation isolation", "Every query is scoped to the active workspace; consultants only access workspaces they are granted."],
    ["Supplier isolation", "Supplier users can only reach /api/portal endpoints bound to their own supplier record; the customer's internal graph is never exposed."],
    ["Evidence handling", "Allow-listed file types, 10 MB limit, stored outside the web root under random names with SHA-256 fingerprints; downloads are permission-checked and audited."],
    ["Signing keys", "ML-DSA-65 private keys encrypted at rest with Fernet (KEY_ENCRYPTION_KEY)."],
    ["Scans", "Real TLS probes only against per-supplier authorised target lists; refusals are audited."],
    ["Rate limiting", "Login and API rate limits per client IP (in-process; use a shared store in multi-instance deployments)."],
    ["Audit", "Logins, uploads, verifications, settings changes, plan generation and exports are recorded in the audit log."],
    ["Errors", "Unhandled errors return a generic message; details are logged server-side only."],
  ];
  return (
    <div className="grid gap-2 md:grid-cols-2">
      {rows.map(([k, v]) => <div key={k} className="rounded-xl border border-line bg-surface/70 p-4"><div className="text-sm font-semibold">{k}</div><div className="mt-1 text-xs text-ink-2">{v}</div></div>)}
    </div>
  );
}
