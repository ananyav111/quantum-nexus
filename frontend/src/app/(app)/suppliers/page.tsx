"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowDown, ArrowUp, Download, FileUp, Plus, Search, X } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import type { IndustryCategoryMeta, Metrics, SupplierRow } from "@/lib/types";
import { CONF_COLORS, STATUS_META, cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { ConfidenceBadge, CritDots, DemoBanner, Empty, ErrorState, Loading, PageHeader, RiskBadge, ScoreBar, StatCard, StatusBadge, TierBadge } from "@/components/qn";

interface ListResp { items: SupplierRow[]; total: number; metrics: Metrics; categories: string[]; category_meta?: IndustryCategoryMeta[] }
interface ImportResp {
  created: number;
  skipped: { row: number; name: string; reason: string }[];
  errors: { row: number; error: string }[];
  unresolved_links: { supplier: string; provides_to: string }[];
  imported: SupplierRow[];
  initial_risk_distribution: Record<string, number>;
  missing_information: Record<string, string[]>;
  assessment_coverage_pct: number;
  recommended_next_action: string;
  note: string;
}

const COLS: { key: keyof SupplierRow; label: string; sortable?: boolean; className?: string }[] = [
  { key: "name", label: "Supplier", sortable: true },
  { key: "tier", label: "Tier", sortable: true },
  { key: "criticality", label: "Crit.", sortable: true },
  { key: "status", label: "Readiness status" },
  { key: "risk_score", label: "Risk", sortable: true },
  { key: "confidence_score", label: "Confidence", sortable: true },
  { key: "migration_progress", label: "Migration", sortable: true },
  { key: "last_assessed_at", label: "Last assessed", sortable: true },
];

export default function SuppliersPage() {
  const sp = useSearchParams();
  const router = useRouter();
  const [search, setSearch] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  const [tier, setTier] = React.useState("");
  const [status, setStatus] = React.useState(sp.get("status") ?? "");
  const [risk, setRisk] = React.useState(sp.get("risk") ?? "");
  const [confidence, setConfidence] = React.useState("");
  const [criticality, setCriticality] = React.useState("");
  const [category, setCategory] = React.useState("");
  const [sort, setSort] = React.useState("risk_score");
  const [order, setOrder] = React.useState<"asc" | "desc">("desc");
  const [addOpen, setAddOpen] = React.useState(false);
  const [importOpen, setImportOpen] = React.useState(false);

  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(search), 250);
    return () => clearTimeout(t);
  }, [search]);

  const qs = new URLSearchParams({ sort, order });
  if (debounced) qs.set("search", debounced);
  if (tier) qs.set("tier", tier);
  if (status) qs.set("status", status);
  if (risk) qs.set("risk", risk);
  if (confidence) qs.set("confidence", confidence);
  if (criticality) qs.set("criticality", criticality);
  if (category) qs.set("category", category);
  const { data, error, loading, reload } = useApi<ListResp>(`/api/suppliers?${qs.toString()}`);

  const toggleSort = (k: string) => {
    if (sort === k) setOrder(order === "asc" ? "desc" : "asc");
    else {
      setSort(k);
      setOrder(k === "name" ? "asc" : "desc");
    }
  };
  const anyFilter = !!(search || tier || status || risk || confidence || criticality || category);
  const clear = () => {
    setSearch(""); setTier(""); setStatus(""); setRisk(""); setConfidence(""); setCriticality(""); setCategory("");
  };

  const m = data?.metrics;
  return (
    <div>
      <PageHeader
        kicker="Partner readiness"
        challenge="01"
        title="Supplier ecosystem readiness"
        description="Every supplier, its evidence-backed PQC readiness status, risk and confidence. A supplier declaration is never treated as independent verification."
        actions={
          <>
            <Button variant="ghost" onClick={() => download("/api/suppliers/import/template")}><Download /> CSV template</Button>
            <Button variant="secondary" onClick={() => setImportOpen(true)}><FileUp /> Import CSV</Button>
            <Button onClick={() => setAddOpen(true)}><Plus /> Add supplier</Button>
          </>
        }
      />
      <DemoBanner show={!!data?.items.some((s) => s.is_demo)} />
      {m ? (
        <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
          <StatCard label="Assessment coverage" value={`${m.assessment_coverage_pct}%`} sub={`${m.assessed_suppliers}/${m.total_suppliers} assessed`} accent="#22D3EE" />
          <StatCard label="Verified ready" value={m.status_distribution.verified_ready ?? 0} sub={`${m.supplier_readiness_pct}% of suppliers`} accent="#22C55E" />
          <StatCard label="Unknown readiness" value={m.suppliers_unknown_readiness} sub="not assessed or no valid evidence" accent="#64748B" />
          <StatCard label="Reassessment required" value={m.status_distribution.reassessment_required ?? 0} sub="overdue or expired evidence" accent="#A78BFA" />
          <StatCard label="RSA/ECC-dependent assets" value={fmt.num(m.rsa_ecc_assets)} sub={`${fmt.num(m.open_vulnerable_assets)} still open`} accent="#EF4444" />
        </div>
      ) : null}

      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface/70 p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-3" />
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search suppliers or industries…" className="pl-9" aria-label="Search suppliers" />
        </div>
        <Select value={tier} onChange={(e) => setTier(e.target.value)} aria-label="Tier"><option value="">All tiers</option>{[1, 2, 3, 4, 5].map((t) => <option key={t} value={t}>Tier {t}</option>)}</Select>
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{Object.entries(STATUS_META).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select>
        <Select value={risk} onChange={(e) => setRisk(e.target.value)} aria-label="Risk"><option value="">All risk</option>{["critical", "high", "medium", "low"].map((r) => <option key={r} value={r}>{fmt.label(r)}</option>)}</Select>
        <Select value={confidence} onChange={(e) => setConfidence(e.target.value)} aria-label="Confidence"><option value="">All confidence</option>{Object.keys(CONF_COLORS).map((r) => <option key={r} value={r}>{fmt.label(r)}</option>)}</Select>
        <Select value={criticality} onChange={(e) => setCriticality(e.target.value)} aria-label="Criticality"><option value="">Any criticality</option>{[5, 4, 3, 2, 1].map((c) => <option key={c} value={c}>Criticality {c}</option>)}</Select>
        <Select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category"><option value="">All categories</option>{(data?.categories ?? []).map((c) => <option key={c} value={c}>{fmt.label(c)}</option>)}</Select>
        {anyFilter ? <Button variant="ghost" size="sm" onClick={clear}><X /> Clear</Button> : null}
      </div>

      {error ? <ErrorState error={error} retry={reload} /> : !data && loading ? <Loading /> : data && data.items.length === 0 ? (
        <Empty title="No suppliers match these filters">Adjust filters or add a supplier.</Empty>
      ) : data ? (
        <div className="overflow-hidden rounded-xl border border-line">
          <div className="flex items-center justify-between border-b border-line bg-surface-2/50 px-4 py-2 text-xs text-ink-2">
            <span>{data.total} supplier(s){loading ? " · refreshing…" : ""}</span>
            <span>Click a row to open its Quantum Passport</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px] text-sm">
              <thead className="bg-surface/80 text-left text-[11px] uppercase tracking-wider text-ink-3">
                <tr>
                  {COLS.map((c) => (
                    <th key={c.key} className="px-4 py-2.5 font-medium">
                      {c.sortable ? (
                        <button onClick={() => toggleSort(c.key)} className="flex items-center gap-1 hover:text-ink">
                          {c.label}
                          {sort === c.key ? order === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" /> : null}
                        </button>
                      ) : c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {data.items.map((s) => (
                  <tr key={s.id} onClick={() => router.push(`/suppliers/${s.id}`)} className="cursor-pointer bg-surface/40 hover:bg-surface-2/60">
                    <td className="px-4 py-2.5">
                      <Link href={`/suppliers/${s.id}`} className="font-medium hover:text-cyan" onClick={(e) => e.stopPropagation()}>{s.name}</Link>
                      <div className="text-[11px] text-ink-3">{fmt.label(s.category)} · {s.industry}</div>
                    </td>
                    <td className="px-4 py-2.5"><TierBadge tier={s.tier} /></td>
                    <td className="px-4 py-2.5"><CritDots value={s.criticality} /></td>
                    <td className="px-4 py-2.5"><StatusBadge status={s.status} /></td>
                    <td className="px-4 py-2.5"><RiskBadge category={s.risk_category} score={s.risk_score} /></td>
                    <td className="px-4 py-2.5"><ConfidenceBadge level={s.confidence_level} score={s.confidence_score} /></td>
                    <td className="w-36 px-4 py-2.5">
                      <div className="mb-1 font-mono text-[11px] text-ink-2">{s.asset_total ? `${s.migration_progress.toFixed(0)}%` : "unknown"}</div>
                      <ScoreBar value={s.asset_total ? s.migration_progress : 0} color="#22C55E" />
                    </td>
                    <td className="px-4 py-2.5 text-xs text-ink-2">{s.last_assessed_at ? fmt.date(s.last_assessed_at) : <span className="text-ink-3">never</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <AddSupplierDialog open={addOpen} onOpenChange={setAddOpen} categories={data?.categories ?? []} categoryMeta={data?.category_meta ?? []} onCreated={(id) => { reload(); router.push(`/suppliers/${id}`); }} />
      <ImportDialog open={importOpen} onOpenChange={setImportOpen} onDone={reload} />
    </div>
  );
}

function AddSupplierDialog({ open, onOpenChange, categories, categoryMeta, onCreated }: { open: boolean; onOpenChange: (o: boolean) => void; categories: string[]; categoryMeta: IndustryCategoryMeta[]; onCreated: (id: number) => void }) {
  const { data: entities } = useApi<{ id: number; name: string; entity_type: string }[]>(open ? "/api/entities" : null);
  const [f, setF] = React.useState({ name: "", industry: "Technology", category: "software_vendor", tier: 1, criticality: 3, country: "", contact_email: "", internet_exposed: false, data_sensitivity: "confidential", data_lifetime_years: 5, migration_years_estimate: 2, migration_target_date: "", provides_to: [] as number[], relationship_type: "supplies" });
  const [busy, setBusy] = React.useState(false);
  const set = (k: string, v: unknown) => setF((p) => ({ ...p, [k]: v }));
  const selectedMeta = categoryMeta.find((c) => c.key === f.category);
  const onCategoryChange = (key: string) => {
    const meta = categoryMeta.find((c) => c.key === key);
    setF((p) => ({
      ...p,
      category: key,
      criticality: meta ? meta.default_criticality : p.criticality,
      data_lifetime_years: meta ? meta.typical_lifetime_years : p.data_lifetime_years,
    }));
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.post<SupplierRow>("/api/suppliers", { ...f, contact_email: f.contact_email || null, migration_target_date: f.migration_target_date || null });
      toast.success(`${r.name} added — initial risk ${r.risk_score} (${r.risk_category}) using unknown-evidence priors`);
      onOpenChange(false);
      onCreated(r.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not add supplier");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Add supplier" description="Risk and confidence are calculated immediately. Missing evidence is never treated as safe." wide>
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-2">
          <Field label="Name *"><Input required minLength={2} value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
          <Field label="Industry"><Input value={f.industry} onChange={(e) => set("industry", e.target.value)} /></Field>
          <Field label="Category" hint={selectedMeta?.impact_note}>
            <Select className="w-full" value={f.category} onChange={(e) => onCategoryChange(e.target.value)}>
              {categoryMeta.length
                ? categoryMeta.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)
                : categories.map((c) => <option key={c} value={c}>{fmt.label(c)}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Tier"><Select className="w-full" value={f.tier} onChange={(e) => set("tier", +e.target.value)}>{[1, 2, 3, 4, 5, 6].map((t) => <option key={t} value={t}>Tier {t}</option>)}</Select></Field>
            <Field label="Criticality"><Select className="w-full" value={f.criticality} onChange={(e) => set("criticality", +e.target.value)}>{[1, 2, 3, 4, 5].map((t) => <option key={t} value={t}>{t}</option>)}</Select></Field>
          </div>
          <Field label="Contact email"><Input type="email" value={f.contact_email} onChange={(e) => set("contact_email", e.target.value)} /></Field>
          <Field label="Country"><Input value={f.country} onChange={(e) => set("country", e.target.value)} /></Field>
          <Field label="Data sensitivity"><Select className="w-full" value={f.data_sensitivity} onChange={(e) => set("data_sensitivity", e.target.value)}>{["public", "internal", "confidential", "restricted"].map((c) => <option key={c} value={c}>{fmt.label(c)}</option>)}</Select></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Confidentiality lifetime (y)" hint="Mosca Y"><Input type="number" min={0} max={100} step={0.5} value={f.data_lifetime_years} onChange={(e) => set("data_lifetime_years", +e.target.value)} /></Field>
            <Field label="Migration time (y)" hint="Mosca X"><Input type="number" min={0} max={20} step={0.5} value={f.migration_years_estimate} onChange={(e) => set("migration_years_estimate", +e.target.value)} /></Field>
          </div>
          <Field label="Committed PQC milestone"><Input type="date" value={f.migration_target_date} onChange={(e) => set("migration_target_date", e.target.value)} /></Field>
          <div className="flex items-center gap-3 pt-6"><Switch checked={f.internet_exposed} onCheckedChange={(v) => set("internet_exposed", v)} /> <span className="text-sm text-ink-2">Internet-exposed service</span></div>
          <Field label="Provides to (dependency mapping)" className="md:col-span-2" hint="Hold Ctrl/Cmd to select several. Links the supplier into the Network View.">
            <select multiple className="h-32 w-full rounded-lg border border-line bg-surface-2/70 p-2 text-sm" value={f.provides_to.map(String)} onChange={(e) => set("provides_to", Array.from(e.target.selectedOptions).map((o) => +o.value))}>
              {(entities ?? []).filter((x) => x.entity_type !== "organisation").map((x) => <option key={x.id} value={x.id}>{x.name} — {fmt.label(x.entity_type)}</option>)}
            </select>
          </Field>
          <div className="flex justify-end gap-2 md:col-span-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" disabled={busy}>Add supplier</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ImportDialog({ open, onOpenChange, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; onDone: () => void }) {
  const [file, setFile] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [res, setRes] = React.useState<ImportResp | null>(null);
  const submit = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.upload<ImportResp>("/api/suppliers/import", fd);
      setRes(r);
      toast.success(`Imported ${r.created} supplier(s)`);
      onDone();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Import failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) { setRes(null); setFile(null); } }}>
      <DialogContent title="Import suppliers from CSV" description="Columns: name (required), industry, category, tier, criticality, country, contact_email, internet_exposed, data_sensitivity, data_lifetime_years, migration_years_estimate, migration_target_date, provides_to (semicolon-separated entity names)." wide>
        {!res ? (
          <div className="space-y-4">
            <label className={cn("flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-line p-8 text-sm text-ink-2 hover:border-cyan/50", file && "border-cyan/50")}>
              <FileUp className="size-6 text-cyan" />
              {file ? <span className="text-ink">{file.name} ({Math.round(file.size / 1024)} KB)</span> : <span>Choose a CSV file (max 2 MB)</span>}
              <input type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
            <div className="flex justify-between">
              <Button variant="ghost" onClick={() => download("/api/suppliers/import/template")}><Download /> Template</Button>
              <Button onClick={submit} disabled={!file || busy}>{busy ? "Importing…" : "Import"}</Button>
            </div>
          </div>
        ) : (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-3 gap-3">
              <StatCard label="Imported" value={res.created} accent="#22C55E" />
              <StatCard label="Skipped" value={res.skipped.length} accent="#F59E0B" />
              <StatCard label="Errors" value={res.errors.length} accent="#EF4444" />
            </div>
            <div className="rounded-xl border border-cyan/30 bg-cyan/5 p-3">
              <div className="text-xs font-semibold uppercase tracking-wider text-cyan">Immediate results</div>
              <p className="mt-1">Assessment coverage is now <b>{res.assessment_coverage_pct}%</b>. Initial risk distribution of imported suppliers: {Object.entries(res.initial_risk_distribution).map(([k, v]) => `${v} ${k}`).join(", ") || "—"}.</p>
              <p className="mt-1"><b>Recommended next action:</b> {res.recommended_next_action}</p>
              <p className="mt-1 text-xs text-ink-2">{res.note}</p>
            </div>
            {Object.keys(res.missing_information).length ? (
              <div>
                <div className="mb-1 text-xs font-medium text-ink-2">Missing supplier information</div>
                <ul className="max-h-32 space-y-0.5 overflow-y-auto text-xs">{Object.entries(res.missing_information).map(([k, v]) => <li key={k}><b>{k}</b>: {v.map(fmt.label).join(", ")}</li>)}</ul>
              </div>
            ) : null}
            {res.imported.length ? (
              <div className="max-h-40 overflow-y-auto rounded-lg border border-line">
                {res.imported.map((s) => (
                  <Link key={s.id} href={`/suppliers/${s.id}`} className="flex items-center justify-between border-b border-line-soft px-3 py-1.5 text-xs hover:bg-surface-2" onClick={() => onOpenChange(false)}>
                    <span>{s.name}</span><RiskBadge category={s.risk_category} score={s.risk_score} />
                  </Link>
                ))}
              </div>
            ) : null}
            {res.errors.length ? <ul className="text-xs text-critical">{res.errors.map((e, i) => <li key={i}>Row {e.row}: {e.error}</li>)}</ul> : null}
            {res.unresolved_links.length ? <p className="text-xs text-warning">{res.unresolved_links.length} dependency link(s) could not be matched to an existing entity.</p> : null}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
