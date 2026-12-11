"use client";

import * as React from "react";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Check,
  KeyRound,
  Link2,
  LoaderCircle,
  Plus,
  Radar,
  ShieldAlert,
  ShieldCheck,
  Truck,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { CryptoDiscoveryRow, DiscoveredSupplierRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";
import { cn, fmt } from "@/lib/utils";

interface SupplierDiscoveryResp {
  items: DiscoveredSupplierRow[];
  integrations: { key: string; label: string; configured: boolean; type: string; status: string }[];
  applications: { id: number; name: string }[];
  services: { id: number; name: string }[];
}

interface CryptoDiscoveryResp {
  items: CryptoDiscoveryRow[];
  classification_counts: Record<string, number>;
  tooltips: Record<string, string>;
  suppliers: { id: number; name: string }[];
  applications: { id: number; name: string }[];
  services: { id: number; name: string }[];
}

const CLS_META: Record<string, { label: string; color: string }> = {
  quantum_vulnerable: { label: "Quantum-Vulnerable", color: "#EF4444" },
  quantum_resistant: { label: "Quantum-Resistant (PQC)", color: "#22C55E" },
  hybrid: { label: "Hybrid PQC", color: "#22D3EE" },
  symmetric: { label: "Symmetric (AES/Hash)", color: "#3B82F6" },
  unknown: { label: "Unknown", color: "#F59E0B" },
};

function DiscoveryInner() {
  const sp = useSearchParams();
  const initialTab = sp.get("tab") === "crypto" ? "crypto" : "suppliers";
  const [tab, setTab] = React.useState<"suppliers" | "crypto">(initialTab);

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="01 · Discover · Smart Discovery Pipeline"
        title="Automated Supplier & Cryptographic Discovery"
        description="Discover third-party suppliers, dependencies, X.509 certificates, CBOMs, and cipher configurations. Staging queues separate discovered items from verified records until human review."
        actions={
          <div className="flex rounded-lg border border-line bg-surface p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setTab("suppliers")}
              className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium", tab === "suppliers" ? "bg-surface-2 text-ink" : "text-ink-2 hover:text-ink")}
            >
              <Truck className="size-3.5 text-cyan" /> Supplier &amp; Dependency Discovery
            </button>
            <button
              type="button"
              onClick={() => setTab("crypto")}
              className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium", tab === "crypto" ? "bg-surface-2 text-ink" : "text-ink-2 hover:text-ink")}
            >
              <KeyRound className="size-3.5 text-cyan" /> Cryptographic Discovery
            </button>
          </div>
        }
      />

      {tab === "suppliers" ? <SupplierDiscoveryTab /> : <CryptoDiscoveryTab />}
    </div>
  );
}

function SupplierDiscoveryTab() {
  const { data, error, reload } = useApi<SupplierDiscoveryResp>("/api/automation/supplier-discovery");
  const [busy, setBusy] = React.useState(false);
  const [form, setForm] = React.useState({
    name: "",
    category: "software_vendor",
    country: "",
    criticality: 4,
    applications_supported: "",
    services_provided: "",
  });
  const fileRef = React.useRef<HTMLInputElement | null>(null);

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading label="Loading Supplier Discovery" />;

  const uploadFile = async (file: File) => {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.upload<{ extracted: number }>("/api/automation/supplier-discovery/upload", fd);
      await reload();
      toast.success(`Extracted ${r.extracted} supplier candidate(s) for review`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const addManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    setBusy(true);
    try {
      await api.post("/api/automation/supplier-discovery/manual", {
        name: form.name,
        category: form.category,
        country: form.country,
        criticality: form.criticality,
        applications_supported: form.applications_supported.split(",").map((s) => s.trim()).filter(Boolean),
        services_provided: form.services_provided.split(",").map((s) => s.trim()).filter(Boolean),
      });
      setForm({ name: "", category: "software_vendor", country: "", criticality: 4, applications_supported: "", services_provided: "" });
      await reload();
      toast.success("Supplier candidate staged");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to stage supplier");
    } finally {
      setBusy(false);
    }
  };

  const review = async (id: number, decision: "approve" | "reject") => {
    try {
      await api.post(`/api/automation/supplier-discovery/${id}/review`, { decision });
      await reload();
      toast.success(decision === "approve" ? "Supplier approved and linked to ecosystem" : "Candidate rejected");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Review failed");
    }
  };

  return (
    <div className="space-y-5">
      {/* Connectors Honest Status */}
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        {data.integrations.map((intg) => (
          <div key={intg.key} className="rounded-xl border border-line bg-surface/70 p-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-ink">{intg.label}</span>
              <Badge color={intg.configured ? "#22C55E" : "#F59E0B"}>{intg.configured ? "Active" : "Config Required"}</Badge>
            </div>
            <div className="mt-1 text-[11px] text-ink-3">{intg.status}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Extract from CSV or Procurement Document" description="Automatically detects duplicates against existing suppliers before approval.">
          <div className="flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-line bg-surface-2/40 p-6 text-center text-xs">
            <input ref={fileRef} type="file" className="hidden" accept=".csv,.pdf,.docx,.xlsx,.txt" onChange={(e) => e.target.files?.[0] && uploadFile(e.target.files[0])} />
            <Upload className="size-7 text-cyan" />
            <p className="text-ink-2">Upload vendor CSV, SOW, or procurement DOCX/PDF to identify supplier relationships.</p>
            <Button disabled={busy} onClick={() => fileRef.current?.click()}>
              {busy ? <LoaderCircle className="size-4 animate-spin" /> : <Upload className="size-4" />} Upload &amp; Discover Suppliers
            </Button>
          </div>
        </Section>

        <Section title="Register Discovered Candidate Manually" description="Link supporting applications or business services cleanly.">
          <form onSubmit={addManual} className="grid gap-3 md:grid-cols-2">
            <Field label="Supplier Name">
              <Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Vendor name" />
            </Field>
            <Field label="Category">
              <Select className="w-full" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                <option value="cloud_provider">Cloud Provider</option>
                <option value="identity_provider">Identity &amp; SSO</option>
                <option value="certificate_authority">Certificate Authority</option>
                <option value="payment_gateway">Payment Gateway</option>
                <option value="software_vendor">Software Vendor</option>
              </Select>
            </Field>
            <Field label="Supported Applications (comma-separated)">
              <Input value={form.applications_supported} onChange={(e) => setForm({ ...form, applications_supported: e.target.value })} placeholder={data.applications.map((a) => a.name).slice(0, 2).join(", ") || "App Name"} />
            </Field>
            <Field label="Services Provided (comma-separated)">
              <Input value={form.services_provided} onChange={(e) => setForm({ ...form, services_provided: e.target.value })} placeholder={data.services.map((s) => s.name).slice(0, 2).join(", ") || "Service Name"} />
            </Field>
            <div className="md:col-span-2 flex justify-end">
              <Button type="submit" disabled={busy}>
                <Plus className="size-4" /> Stage Discovery
              </Button>
            </div>
          </form>
        </Section>
      </div>

      <Section title="Discovered Supplier Review Queue" description={`${data.items.length} staged candidate(s). Pending/discovered candidates do not alter scores until approved.`}>
        {!data.items.length ? (
          <Empty title="No discovered supplier candidates">Upload a CSV/document or stage a supplier candidate above.</Empty>
        ) : (
          <div className="space-y-2.5">
            {data.items.map((item) => (
              <div key={item.id} className="flex flex-col gap-3 rounded-xl border border-line bg-surface-2/40 p-4 text-xs md:flex-row md:items-center md:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-ink">{item.name}</span>
                    <Badge color={item.status === "verified" ? "#22C55E" : item.status === "rejected" ? "#EF4444" : "#22D3EE"}>{fmt.label(item.status)}</Badge>
                    <Badge color="#3B82F6">{item.confidence_level} conf. ({item.confidence_score.toFixed(0)})</Badge>
                    {item.duplicate_of_supplier_id ? (
                      <Badge color="#F59E0B">
                        <AlertTriangle className="mr-1 size-3" /> Duplicate of {item.duplicate_of_name}
                      </Badge>
                    ) : null}
                  </div>
                  <div className="text-ink-2">
                    Category: {fmt.label(item.category)} · Criticality {item.criticality}/5 · Source: <span className="font-mono">{item.data_source}</span>
                  </div>
                  {(item.applications_supported.length > 0 || item.services_provided.length > 0) ? (
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-cyan">
                      <Link2 className="size-3" />
                      {[...item.applications_supported, ...item.services_provided].join(" · ")}
                    </div>
                  ) : null}
                </div>

                {item.status === "discovered" || item.status === "pending_review" ? (
                  <div className="flex shrink-0 gap-2">
                    <Button size="sm" variant="cyan" onClick={() => review(item.id, "approve")}>
                      <Check className="size-3.5" /> {item.duplicate_of_supplier_id ? "Link Existing" : "Approve & Add"}
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => review(item.id, "reject")}>
                      <X className="size-3.5" /> Reject
                    </Button>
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

function CryptoDiscoveryTab() {
  const { data, error, reload } = useApi<CryptoDiscoveryResp>("/api/automation/crypto-discovery");
  const [authorised, setAuthorised] = React.useState(false);
  const [supplierId, setSupplierId] = React.useState("");
  const [appId, setAppId] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [manual, setManual] = React.useState({ asset_name: "", algorithm: "ML-KEM-768", key_size: "768", usage: "key_exchange" });
  const fileRef = React.useRef<HTMLInputElement | null>(null);

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading label="Loading Cryptographic Discovery" />;

  const uploadScan = async (file: File) => {
    if (!authorised) {
      toast.error("Please confirm authorisation before scanning.");
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("authorised", "true");
      if (supplierId) fd.append("supplier_id", supplierId);
      if (appId) fd.append("application_entity_id", appId);
      const r = await api.upload<{ staged: number }>("/api/automation/crypto-discovery/scan", fd);
      await reload();
      toast.success(`Staged ${r.staged} cryptographic discovery item(s) for review`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const addManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manual.asset_name.trim()) return;
    setBusy(true);
    try {
      await api.post("/api/automation/crypto-discovery/manual", {
        ...manual,
        key_size: manual.key_size ? Number(manual.key_size) : null,
        supplier_id: supplierId ? Number(supplierId) : null,
        application_entity_id: appId ? Number(appId) : null,
      });
      setManual({ asset_name: "", algorithm: "ML-KEM-768", key_size: "768", usage: "key_exchange" });
      await reload();
      toast.success("Manual discovery staged");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to stage");
    } finally {
      setBusy(false);
    }
  };

  const review = async (id: number, decision: "approve" | "reject") => {
    try {
      const res = await api.post<{ skipped_verified: boolean }>(`/api/automation/crypto-discovery/${id}/review`, {
        decision,
        supplier_id: supplierId ? Number(supplierId) : null,
      });
      await reload();
      if (decision === "approve") {
        toast.success(res.skipped_verified ? "Approved (preserved pre-existing verified asset untouched)" : "Approved & imported into cryptographic inventory");
      } else {
        toast.info("Discovery rejected");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Review failed");
    }
  };

  return (
    <div className="space-y-5">
      {/* Classification Summary */}
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
        {Object.entries(CLS_META).map(([k, m]) => (
          <div key={k} className="rounded-xl border border-line bg-surface/70 p-3 text-xs">
            <div className="font-medium text-ink-2">{m.label}</div>
            <div className="mt-1 text-xl font-semibold font-mono" style={{ color: m.color }}>
              {data.classification_counts[k] ?? 0}
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Authorised Cryptographic Source Scan" description="Supports CycloneDX CBOM, X.509 (.pem/.crt/.cer), CSV, JSON, config, and technical docs. Private keys are blocked.">
          <div className="space-y-3 text-xs">
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Target Supplier (optional)">
                <Select className="w-full" value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                  <option value="">Assign later…</option>
                  {data.suppliers.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Target Application (optional)">
                <Select className="w-full" value={appId} onChange={(e) => setAppId(e.target.value)}>
                  <option value="">None / Ecosystem-wide</option>
                  {data.applications.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </Select>
              </Field>
            </div>

            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-warning/35 bg-warning/5 p-2.5 text-warning">
              <input type="checkbox" checked={authorised} onChange={(e) => setAuthorised(e.target.checked)} />
              <span>I confirm I am authorised to analyse this source and that it contains no private keys.</span>
            </label>

            <input ref={fileRef} type="file" className="hidden" accept=".json,.pem,.crt,.cer,.der,.csv,.txt,.conf,.yaml,.yml,.pdf,.docx,.xlsx" onChange={(e) => e.target.files?.[0] && uploadScan(e.target.files[0])} />
            <Button className="w-full" disabled={busy || !authorised} onClick={() => fileRef.current?.click()}>
              {busy ? <LoaderCircle className="size-4 animate-spin" /> : <Radar className="size-4" />} Scan &amp; Stage Discoveries
            </Button>
          </div>
        </Section>

        <Section title="Manual Cryptographic Classification" description="NIST PQC standards vs classical RSA/ECC vs symmetric AES (never equated to RSA).">
          <form onSubmit={addManual} className="grid gap-3 md:grid-cols-2">
            <Field label="Asset Name">
              <Input required value={manual.asset_name} onChange={(e) => setManual({ ...manual, asset_name: e.target.value })} placeholder="Auth Token Signer" />
            </Field>
            <Field label="Algorithm">
              <Input required value={manual.algorithm} onChange={(e) => setManual({ ...manual, algorithm: e.target.value })} placeholder="RSA-2048, AES-256, ML-KEM-768" />
            </Field>
            <Field label="Key Size">
              <Input value={manual.key_size} onChange={(e) => setManual({ ...manual, key_size: e.target.value })} placeholder="256 / 768 / 2048" />
            </Field>
            <Field label="Usage">
              <Select className="w-full" value={manual.usage} onChange={(e) => setManual({ ...manual, usage: e.target.value })}>
                <option value="key_exchange">Key Exchange</option>
                <option value="signature">Signature</option>
                <option value="encryption">Encryption</option>
                <option value="authentication">Authentication</option>
              </Select>
            </Field>
            <div className="md:col-span-2 flex justify-end">
              <Button type="submit" disabled={busy}>
                <Plus className="size-4" /> Classify &amp; Stage
              </Button>
            </div>
          </form>
        </Section>
      </div>

      <Section title="Cryptographic Discovery Review Queue" description={`${data.items.length} discovered item(s). Only approved discoveries enter the inventory.`}>
        {!data.items.length ? (
          <Empty title="No cryptographic discoveries yet">Run an authorised file scan or manual entry above.</Empty>
        ) : (
          <div className="space-y-2.5">
            {data.items.map((item) => {
              const meta = CLS_META[item.classification] ?? CLS_META.unknown;
              return (
                <div key={item.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                  <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-ink">{item.asset_name}</span>
                        <span className="font-mono text-cyan">{item.algorithm}{item.key_size ? ` · ${item.key_size}b` : ""}</span>
                        <Badge color={meta.color}>{meta.label}</Badge>
                        <Badge color={item.status === "approved" ? "#22C55E" : item.status === "rejected" ? "#EF4444" : "#F59E0B"}>
                          {fmt.label(item.status)}
                        </Badge>
                      </div>
                      <p className="text-ink-2">
                        {item.quantum_vulnerable ? <ShieldAlert className="mr-1 inline size-3.5 text-critical" /> : <ShieldCheck className="mr-1 inline size-3.5 text-low" />}
                        {item.explanation}
                      </p>
                      <div className="text-[11px] text-ink-3">
                        Source: <span className="font-mono">{item.source_name}</span>
                        {item.application_name ? ` · App: ${item.application_name}` : ""}
                        {item.supplier_name ? ` · Supplier: ${item.supplier_name}` : ""}
                        {item.cert_issuer ? ` · Issuer: ${item.cert_issuer}` : ""}
                        {item.cert_expires_at ? ` · Expires: ${fmt.date(item.cert_expires_at)}` : ""}
                      </div>
                    </div>

                    {item.status === "pending_review" ? (
                      <div className="flex shrink-0 gap-2">
                        <Button size="sm" variant="cyan" onClick={() => review(item.id, "approve")}>
                          <Check className="size-3.5" /> Approve to Inventory
                        </Button>
                        <Button size="sm" variant="secondary" onClick={() => review(item.id, "reject")}>
                          <X className="size-3.5" /> Reject
                        </Button>
                      </div>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Section>
    </div>
  );
}

export default function DiscoveryPage() {
  return (
    <Suspense fallback={<Loading label="Loading Smart Discovery" />}>
      <DiscoveryInner />
    </Suspense>
  );
}
