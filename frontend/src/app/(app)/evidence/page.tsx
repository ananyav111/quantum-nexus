"use client";

import { AiReportsPanel } from "@/components/ai-reports-panel";
import { EvidenceChecklistPanel } from "@/components/evidence-checklist-panel";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { BadgeCheck, CheckCircle2, FileDown, FileText, FileUp, FlaskConical, History, KeyRound, ScrollText, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import type { AssetRow, EvidenceRow, SupplierRow } from "@/lib/types";
import { cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BarList, DemoBanner, Empty, ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";
import { EvidenceUploadDialog } from "@/components/evidence-upload";

const VER_COLOR: Record<string, string> = { verified: "#22C55E", pending: "#F59E0B", unverified: "#64748B", rejected: "#EF4444" };
const RESULT_COLOR: Record<string, string> = { pass: "#22C55E", fail: "#EF4444", partial: "#F59E0B", not_run: "#64748B" };

export default function EvidencePage() {
  const sp = useSearchParams();
  const [tab, setTab] = React.useState(sp.get("tab") ?? "evidence");
  const { data: sups } = useApi<{ items: SupplierRow[] }>("/api/suppliers?sort=name&order=asc");
  const supplierList = (sups?.items ?? []).map((s) => ({ id: s.id, name: s.name }));
  return (
    <div>
      <PageHeader kicker="Evidence & reports" title="Evidence, inventory, attestations & reports" description="Evidence repository with verification workflow and expiry tracking, the cryptographic asset inventory (CBOM), signed attestations, the crypto-agility lab and one-click reports." />
      <DemoBanner />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="evidence"><BadgeCheck /> Evidence repository</TabsTrigger>
          <TabsTrigger value="checklist"><BadgeCheck /> Collection Checklist</TabsTrigger>
          <TabsTrigger value="inventory"><KeyRound /> Crypto inventory</TabsTrigger>
          <TabsTrigger value="reports"><FileText /> Reports</TabsTrigger>
          <TabsTrigger value="attestations"><ScrollText /> Attestations</TabsTrigger>
          <TabsTrigger value="lab"><FlaskConical /> Compatibility lab</TabsTrigger>
          <TabsTrigger value="audit"><History /> Audit timeline</TabsTrigger>
        </TabsList>
        <TabsContent value="evidence"><EvidenceTab suppliers={supplierList} /></TabsContent>
        <TabsContent value="checklist"><EvidenceChecklistPanel /></TabsContent>
        <TabsContent value="inventory"><InventoryTab /></TabsContent>
        <TabsContent value="reports"><ReportsTab suppliers={supplierList} /></TabsContent>
        <TabsContent value="attestations"><AttestationsTab /></TabsContent>
        <TabsContent value="lab"><LabTab suppliers={supplierList} /></TabsContent>
        <TabsContent value="audit"><AuditTab /></TabsContent>
      </Tabs>
    </div>
  );
}

function EvidenceTab({ suppliers }: { suppliers: { id: number; name: string }[] }) {
  const [ver, setVer] = React.useState("");
  const [type, setType] = React.useState("");
  const [expired, setExpired] = React.useState("");
  const [q, setQ] = React.useState("");
  const qs = new URLSearchParams();
  if (ver) qs.set("verification_status", ver);
  if (type) qs.set("evidence_type", type);
  if (expired) qs.set("expired", expired);
  const { data, error, loading, reload } = useApi<{ items: EvidenceRow[]; total: number; types: string[]; expiring_soon: number }>(`/api/evidence?${qs}`);
  const [open, setOpen] = React.useState(false);
  const verify = async (id: number, status: string) => {
    try {
      await api.post(`/api/evidence/${id}/verify`, { status, note: "" });
      toast.success(`Evidence ${status}`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const rows = data.items.filter((r) => !q || r.supplier_name.toLowerCase().includes(q.toLowerCase()) || r.title.toLowerCase().includes(q.toLowerCase()));
  const pending = data.items.filter((r) => r.verification_status === "pending").length;
  return (
    <div>
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Evidence items" value={data.total} accent="#3B82F6" />
        <StatCard label="Awaiting verification" value={pending} accent="#F59E0B" />
        <StatCard label="Expired" value={data.items.filter((r) => r.expired).length} accent="#EF4444" />
        <StatCard label="Expiring ≤30 days" value={data.expiring_soon} accent="#A78BFA" />
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface/70 p-3">
        <Input className="max-w-xs" placeholder="Search supplier or title…" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select value={ver} onChange={(e) => setVer(e.target.value)} aria-label="Verification"><option value="">All verification</option>{Object.keys(VER_COLOR).map((v) => <option key={v} value={v}>{fmt.label(v)}</option>)}</Select>
        <Select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type"><option value="">All types</option>{data.types.map((t) => <option key={t} value={t}>{fmt.label(t)}</option>)}</Select>
        <Select value={expired} onChange={(e) => setExpired(e.target.value)} aria-label="Expiry"><option value="">Any expiry</option><option value="true">Expired</option><option value="false">Current</option></Select>
        <Button className="ml-auto" onClick={() => setOpen(true)}><FileUp /> Upload evidence</Button>
      </div>
      <div className="overflow-x-auto rounded-xl border border-line">
        <table className="w-full min-w-[1000px] text-xs">
          <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr>{["Supplier", "Evidence", "Type", "Source", "Verification", "Issued", "Expires", "Contribution", "File", ""].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-line-soft">
            {rows.slice(0, 300).map((e) => (
              <tr key={e.id} className="bg-surface/40">
                <td className="px-3 py-2"><Link href={`/suppliers/${e.supplier_id}`} className="hover:text-cyan">{e.supplier_name}</Link></td>
                <td className="px-3 py-2">{e.title}{e.contradiction ? <Badge color="#EF4444" className="ml-1">contradictory</Badge> : null}{e.signature_reference ? <Badge color="#22D3EE" className="ml-1">ML-DSA</Badge> : null}</td>
                <td className="px-3 py-2">{fmt.label(e.evidence_type)}</td>
                <td className="px-3 py-2">{e.source}</td>
                <td className="px-3 py-2"><Badge color={VER_COLOR[e.verification_status]}>{e.verification_status}</Badge></td>
                <td className="px-3 py-2 font-mono">{fmt.date(e.issued_at)}</td>
                <td className={cn("px-3 py-2 font-mono", e.expired && "text-critical")}>{fmt.date(e.expires_at)}</td>
                <td className="px-3 py-2 font-mono">{e.confidence_contribution.toFixed(2)}</td>
                <td className="px-3 py-2">{e.has_file ? <a href={`/api/evidence/${e.id}/download`} className="text-cyan">{e.file_name}</a> : <span className="text-ink-3">{e.is_demo ? "demo record" : "—"}</span>}</td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {e.verification_status !== "verified" && e.evidence_type !== "self_declaration" ? <button onClick={() => verify(e.id, "verified")} className="mr-1" title="Verify" aria-label="Verify"><CheckCircle2 className="size-4 text-verified" /></button> : null}
                  {e.verification_status !== "rejected" ? <button onClick={() => verify(e.id, "rejected")} title="Reject" aria-label="Reject"><XCircle className="size-4 text-critical" /></button> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {loading ? <p className="mt-2 text-xs text-ink-3">Refreshing…</p> : null}
      <EvidenceUploadDialog open={open} onOpenChange={setOpen} suppliers={suppliers} onDone={reload} />
    </div>
  );
}

function InventoryTab() {
  const [page, setPage] = React.useState(1);
  const [vuln, setVuln] = React.useState("");
  const [status, setStatus] = React.useState("");
  const [search, setSearch] = React.useState("");
  const [deb, setDeb] = React.useState("");
  React.useEffect(() => { const t = setTimeout(() => { setDeb(search); setPage(1); }, 300); return () => clearTimeout(t); }, [search]);
  const qs = new URLSearchParams({ page: String(page), page_size: "50" });
  if (vuln) qs.set("vulnerable", vuln);
  if (status) qs.set("migration_status", status);
  if (deb) qs.set("search", deb);
  const { data, error, reload } = useApi<{ items: AssetRow[]; total: number; by_algorithm: Record<string, number>; by_migration_status: Record<string, number>; by_discovery_source: Record<string, number> }>(`/api/assets?${qs}`);
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const algItems = Object.entries(data.by_algorithm).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([k, v]) => ({ key: k, label: k, value: v, color: /MLKEM|ML-|SLH|AES|SHA/i.test(k) ? "#22C55E" : "#EF4444" }));
  const pages = Math.ceil(data.total / 50);
  return (
    <div className="grid gap-4 xl:grid-cols-[320px_1fr]">
      <div className="space-y-4">
        <Section title="Algorithm inventory" description="Red: quantum-vulnerable public-key"><BarList items={algItems} /></Section>
        <Section title="Discovery sources">
          <div className="space-y-1 text-xs">{Object.entries(data.by_discovery_source).map(([k, v]) => <div key={k} className="flex justify-between"><span className={cn(k.endsWith("_demo") ? "text-warning" : "text-ink-2")}>{k}</span><span className="font-mono">{v}</span></div>)}</div>
          <p className="mt-2 text-[10px] text-ink-3">Sources ending in “_demo” are synthetic demonstration records — not real scans.</p>
        </Section>
        <Button variant="secondary" className="w-full" onClick={() => download("/api/reports/asset_inventory.csv")}><FileDown /> Export full CBOM (CSV)</Button>
      </div>
      <div>
        <div className="mb-3 flex flex-wrap gap-2 rounded-xl border border-line bg-surface/70 p-3">
          <Input className="max-w-xs" placeholder="Search asset, supplier, location…" value={search} onChange={(e) => setSearch(e.target.value)} />
          <Select value={vuln} onChange={(e) => { setVuln(e.target.value); setPage(1); }} aria-label="Vulnerable"><option value="">All assets</option><option value="true">Quantum-vulnerable</option><option value="false">Not vulnerable</option></Select>
          <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Migration status"><option value="">Any migration status</option>{Object.keys(data.by_migration_status).map((s) => <option key={s} value={s}>{fmt.label(s)} ({data.by_migration_status[s]})</option>)}</Select>
          <span className="ml-auto self-center text-xs text-ink-3">{fmt.num(data.total)} assets</span>
        </div>
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-[900px] text-xs">
            <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr>{["Supplier", "Asset", "Algorithm", "Usage", "Exposure", "Source", "Verification", "Migration"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line-soft">
              {data.items.map((a) => (
                <tr key={a.id} className="bg-surface/40">
                  <td className="px-3 py-1.5"><Link href={`/suppliers/${a.supplier_id}`} className="hover:text-cyan">{a.supplier_name}</Link></td>
                  <td className="px-3 py-1.5 font-mono">{a.asset_name}</td>
                  <td className={cn("px-3 py-1.5 font-mono", a.quantum_vulnerable ? "text-critical" : "text-verified")}>{a.algorithm}{a.key_size ? `-${a.key_size}` : ""}</td>
                  <td className="px-3 py-1.5">{fmt.label(a.usage)}</td>
                  <td className="px-3 py-1.5">{a.exposure}</td>
                  <td className="px-3 py-1.5 text-ink-2">{a.discovery_source}</td>
                  <td className="px-3 py-1.5">{a.verification_status}</td>
                  <td className="px-3 py-1.5">{fmt.label(a.migration_status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 flex items-center justify-end gap-2 text-xs">
          <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page} / {pages || 1}</span>
          <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      </div>
    </div>
  );
}

function ReportsTab({ suppliers }: { suppliers: { id: number; name: string }[] }) {
  const { data } = useApi<{ key: string; title: string; formats: string[]; requires_supplier: boolean }[]>("/api/reports");
  const [picked, setSid] = React.useState<string>("");
  const sid = picked || String(suppliers.find((s) => s.name === "SecureID Systems")?.id ?? suppliers[0]?.id ?? "");
  const desc: Record<string, string> = {
    executive: "Board-level posture, top risks, financial scenarios and actions",
    supplier_assessment: "Every supplier with status, risk, confidence and dates",
    passport: "Full Quantum Passport for one supplier",
    asset_inventory: "Cryptographic Bill of Materials across the ecosystem",
    network_risk: "Blast radius, shared dependencies and single points of failure",
    financial: "Scenario comparison with all assumptions",
    migration_roadmap: "Waves, packages, dependencies and optimisation vs FCFS",
    evidence: "Evidence register, verification status and fingerprints",
  };
  if (!data) return <Loading />;
  return (
    <div>
      <p className="mb-4 text-xs text-ink-2">Every report includes organisation, date, scope, data source, risk summary, evidence confidence, assumptions, findings, recommended actions and limitations.</p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {data.map((r) => (
          <div key={r.key} className="flex flex-col rounded-xl border border-line bg-surface/70 p-4">
            <FileText className="mb-2 size-5 text-cyan" />
            <div className="text-sm font-semibold">{r.title}</div>
            <div className="mt-1 flex-1 text-xs text-ink-2">{desc[r.key]}</div>
            {r.requires_supplier ? (
              <Select className="mt-3 w-full text-xs" value={sid} onChange={(e) => setSid(e.target.value)} aria-label="Supplier">{suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
            ) : null}
            <div className="mt-3 flex gap-2">
              <Button size="sm" onClick={() => download(`/api/reports/${r.key}.pdf${r.requires_supplier ? `?supplier_id=${sid}` : ""}`)}><FileDown /> PDF</Button>
              <Button size="sm" variant="secondary" onClick={() => download(`/api/reports/${r.key}.csv${r.requires_supplier ? `?supplier_id=${sid}` : ""}`)}>CSV</Button>
            </div>
          </div>
        ))}
      </div>
      <AiReportsPanel />
    </div>
  );
}

function AttestationsTab() {
  const { data, error, reload } = useApi<{ id: number; supplier_id: number; supplier_name: string; scope: string; algorithm: string; issued_at: string; expires_at: string; revoked: boolean; disclosed_claims: Record<string, unknown>; undisclosed_count: number; is_demo: boolean }[]>("/api/attestations");
  const [results, setResults] = React.useState<Record<number, { valid: boolean; signature_valid: boolean; claims_verified: Record<string, boolean>; note: string }>>({});
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const verify = async (id: number) => {
    const r = await api.post<{ valid: boolean; signature_valid: boolean; claims_verified: Record<string, boolean>; note: string }>(`/api/attestations/${id}/verify`);
    setResults((p) => ({ ...p, [id]: r }));
  };
  return (
    <div>
      <div className="mb-4 rounded-xl border border-line bg-surface/70 p-4 text-xs text-ink-2">
        Attestations are signed with <b className="text-ink">ML-DSA-65 (FIPS 204)</b>. Each claim is committed with a salted SHA-256 digest; only digests are signed, so suppliers can selectively disclose claims. Private supplier details are never shown to your organisation.
        <b className="text-warning"> A valid signature proves origin and integrity — not that the claims are true.</b>
      </div>
      {!data.length ? <Empty title="No attestations yet" /> : (
        <div className="grid gap-3 lg:grid-cols-2">
          {data.map((a) => (
            <div key={a.id} className="rounded-xl border border-line bg-surface/70 p-4 text-xs">
              <div className="flex items-center justify-between"><Link href={`/suppliers/${a.supplier_id}`} className="text-sm font-semibold hover:text-cyan">{a.supplier_name}</Link><Badge color="#22D3EE">{a.algorithm}</Badge></div>
              <div className="text-ink-2">{a.scope}</div>
              <div className="mt-1 text-ink-3">Issued {fmt.date(a.issued_at)} · expires {fmt.date(a.expires_at)} · {a.undisclosed_count} undisclosed claim(s){a.revoked ? " · REVOKED" : ""}{a.is_demo ? " · demo claims" : ""}</div>
              <div className="mt-2 space-y-0.5">{Object.entries(a.disclosed_claims).map(([k, v]) => <div key={k} className="flex justify-between"><span className="text-ink-2">{fmt.label(k)}</span><span className="font-mono">{String(v)}{results[a.id] ? (results[a.id].claims_verified[k] ? " ✓" : " ✗") : ""}</span></div>)}</div>
              <div className="mt-3 flex items-center gap-2"><Button size="sm" variant="cyan" onClick={() => verify(a.id)}>Verify signature & claims</Button>{results[a.id] ? <Badge color={results[a.id].valid ? "#22C55E" : "#EF4444"}>{results[a.id].valid ? "Valid" : "Invalid"}</Badge> : null}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function LabTab({ suppliers }: { suppliers: { id: number; name: string }[] }) {
  const { data, error, reload } = useApi<{ items: { id: number; supplier_id: number; supplier_name: string; test_type: string; target: string; algorithm: string; result: string; details: string; source: string; executed_at: string }[]; summary: Record<string, number>; test_types: string[]; standards: Record<string, { fips: string; purpose: string }> }>("/api/compat");
  const [f, setF] = React.useState({ supplier_id: "", test_type: "tls_hybrid_kex", target: "", algorithm: "X25519MLKEM768", result: "pass", details: "" });
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading />;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/compat", { ...f, supplier_id: +f.supplier_id });
      toast.success("Test result recorded");
      reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
      <div>
        <div className="mb-4 grid gap-3 md:grid-cols-3">
          {Object.entries(data.standards).map(([k, v]) => (
            <div key={k} className="rounded-xl border border-line bg-surface/70 p-3"><div className="text-sm font-semibold">{k} <span className="font-mono text-xs text-cyan">{v.fips}</span></div><div className="text-xs text-ink-2">{v.purpose}</div></div>
          ))}
        </div>
        <div className="space-y-2">
          {data.items.map((c) => (
            <div key={c.id} className="flex items-start gap-3 rounded-xl border border-line bg-surface/60 p-3 text-xs">
              <Badge color={RESULT_COLOR[c.result]}>{c.result}</Badge>
              <div className="flex-1">
                <div className="text-sm"><Link href={`/suppliers/${c.supplier_id}`} className="font-medium hover:text-cyan">{c.supplier_name}</Link> — {fmt.label(c.test_type)}</div>
                <div className="text-ink-2">{c.target} · {c.algorithm} · {fmt.date(c.executed_at)}</div>
                <div className="text-ink-3">{c.details}</div>
              </div>
              <span className={cn("text-[10px] uppercase", c.source === "simulated_demo" ? "text-warning" : "text-ink-3")}>{c.source === "simulated_demo" ? "simulated demo" : fmt.label(c.source)}</span>
            </div>
          ))}
        </div>
      </div>
      <Section title="Record a test result" description="Tracks PQC support, hybrid support, downgrade resistance, certificate compatibility and rollback readiness">
        <form onSubmit={submit} className="space-y-3">
          <Field label="Supplier"><Select className="w-full" required value={f.supplier_id} onChange={(e) => setF({ ...f, supplier_id: e.target.value })}><option value="">Select…</option>{suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
          <Field label="Test type"><Select className="w-full" value={f.test_type} onChange={(e) => setF({ ...f, test_type: e.target.value })}>{data.test_types.map((t) => <option key={t} value={t}>{fmt.label(t)}</option>)}</Select></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Target"><Input value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })} /></Field>
            <Field label="Algorithm"><Input value={f.algorithm} onChange={(e) => setF({ ...f, algorithm: e.target.value })} /></Field>
          </div>
          <Field label="Result"><Select className="w-full" value={f.result} onChange={(e) => setF({ ...f, result: e.target.value })}>{Object.keys(RESULT_COLOR).map((r) => <option key={r} value={r}>{fmt.label(r)}</option>)}</Select></Field>
          <Field label="Details"><Textarea rows={2} value={f.details} onChange={(e) => setF({ ...f, details: e.target.value })} /></Field>
          <Button type="submit" className="w-full">Record result</Button>
          <p className="text-[10px] text-ink-3">Recorded as “manual record”. A failed test raises a drift event and schedules reassessment.</p>
        </form>
      </Section>
    </div>
  );
}

function AuditTab() {
  const { data, error } = useApi<{ id: number; action: string; user_email: string; entity_type: string; entity_id: string; details: Record<string, unknown>; ip: string; created_at: string }[]>("/api/audit");
  if (error) return <ErrorState error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-[#0b1220] font-mono text-xs">
      {data.map((r) => (
        <div key={r.id} className="grid grid-cols-[150px_200px_1fr] gap-3 border-b border-line-soft px-4 py-2">
          <span className="text-ink-3">{fmt.datetime(r.created_at)}</span>
          <span className="text-cyan">{r.action}</span>
          <span className="truncate text-ink-2">{r.user_email || "system"} · {r.entity_type} {r.entity_id} {Object.keys(r.details).length ? JSON.stringify(r.details).slice(0, 140) : ""}</span>
        </div>
      ))}
    </div>
  );
}
