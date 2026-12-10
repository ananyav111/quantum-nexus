"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Cpu,
  HelpCircle,
  KeyRound,
  Layers,
  LoaderCircle,
  Plus,
  SkipForward,
  Sparkles,
  Trash2,
  Truck,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { OnboardingResponse } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { ErrorState, Loading, PageHeader, Section, StatCard } from "@/components/qn";
import { cn } from "@/lib/utils";

const STEPS = [
  { n: 1, title: "Organisation Profile", icon: Building2, optional: false },
  { n: 2, title: "Business Services", icon: Layers, optional: false },
  { n: 3, title: "Critical Applications", icon: Cpu, optional: true },
  { n: 4, title: "Cryptographic Environment", icon: KeyRound, optional: true },
  { n: 5, title: "Supplier Identification", icon: Truck, optional: true },
  { n: 6, title: "Evidence Collection", icon: ClipboardCheck, optional: true },
  { n: 7, title: "Readiness Summary", icon: Sparkles, optional: false },
];

export default function OnboardingPage() {
  const { data, error, reload } = useApi<OnboardingResponse>("/api/automation/onboarding");
  const { data: tplResp } = useApi<{ onboarding_templates: { key: string; label: string }[] }>("/api/industries/templates");

  const [stepOverride, setStepOverride] = React.useState<number | null>(null);
  const [saving, setSaving] = React.useState(false);

  // Step 1 local edits
  const [profileForm, setProfileForm] = React.useState<{
    name: string;
    industry_key: string;
    size_band: string;
    region: string;
    description: string;
  } | null>(null);

  // Step 2 service form
  const [svcForm, setSvcForm] = React.useState({ name: "", criticality: 4, description: "" });
  // Step 3 app form
  const [appForm, setAppForm] = React.useState({
    name: "",
    purpose: "",
    business_owner: "",
    criticality: 4,
    deployment_environment: "Cloud",
    data_sensitivity: "confidential",
    service_ids: [] as number[],
  });
  // Step 4 manual crypto form
  const [cryptoForm, setCryptoForm] = React.useState({
    asset_name: "",
    algorithm: "RSA-2048",
    key_size: "2048",
    usage: "key_exchange",
    application_entity_id: "",
  });
  // Step 5 supplier form
  const [supForm, setSupForm] = React.useState({
    name: "",
    category: "software_vendor",
    country: "",
    criticality: 4,
  });

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading label="Loading 7-Step Guided Onboarding" />;

  const activeStep = stepOverride ?? data.state.current_step ?? 1;
  const p = profileForm ?? {
    name: data.profile.name,
    industry_key: data.profile.industry_key,
    size_band: data.profile.size_band || "",
    region: data.profile.region || "",
    description: data.profile.description || "",
  };

  const persistStep = async (opts: {
    nextStep: number;
    markCompleted?: number;
    markSkipped?: number;
    withProfile?: boolean;
    finish?: boolean;
  }) => {
    setSaving(true);
    try {
      await api.put("/api/automation/onboarding/step", {
        current_step: opts.nextStep,
        mark_completed: opts.markCompleted,
        mark_skipped: opts.markSkipped,
        profile_patch: opts.withProfile ? p : undefined,
        finish: Boolean(opts.finish),
      });
      setStepOverride(opts.nextStep);
      await reload();
      if (opts.finish) toast.success("Onboarding progress completed & saved");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to save onboarding progress");
    } finally {
      setSaving(false);
    }
  };

  const addService = async (name: string, criticality: number, description = "") => {
    if (!name.trim()) return;
    try {
      await api.post("/api/automation/onboarding/services", { name: name.trim(), criticality, description });
      setSvcForm({ name: "", criticality: 4, description: "" });
      await reload();
      toast.success(`Added service '${name}'`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not add service");
    }
  };

  const deleteService = async (id: number) => {
    try {
      await api.del(`/api/automation/onboarding/services/${id}`);
      await reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const addApplication = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!appForm.name.trim()) return;
    try {
      await api.post("/api/automation/onboarding/applications", appForm);
      setAppForm({
        name: "",
        purpose: "",
        business_owner: "",
        criticality: 4,
        deployment_environment: "Cloud",
        data_sensitivity: "confidential",
        service_ids: [],
      });
      await reload();
      toast.success("Application registered");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not add application");
    }
  };

  const deleteApplication = async (id: number) => {
    try {
      await api.del(`/api/automation/onboarding/applications/${id}`);
      await reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const addManualCrypto = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cryptoForm.asset_name.trim()) return;
    try {
      await api.post("/api/automation/crypto-discovery/manual", {
        asset_name: cryptoForm.asset_name,
        algorithm: cryptoForm.algorithm,
        key_size: cryptoForm.key_size ? Number(cryptoForm.key_size) : null,
        usage: cryptoForm.usage,
        application_entity_id: cryptoForm.application_entity_id ? Number(cryptoForm.application_entity_id) : null,
      });
      setCryptoForm({ asset_name: "", algorithm: "RSA-2048", key_size: "2048", usage: "key_exchange", application_entity_id: "" });
      await reload();
      toast.success("Cryptographic asset staged for review in Smart Discovery");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to stage asset");
    }
  };

  const stageSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supForm.name.trim()) return;
    try {
      await api.post("/api/automation/supplier-discovery/manual", supForm);
      setSupForm({ name: "", category: "software_vendor", country: "", criticality: 4 });
      await reload();
      toast.success("Supplier candidate staged in Smart Discovery");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to stage supplier");
    }
  };

  const generateEvidenceChecklist = async () => {
    try {
      const r = await api.post<{ created: number }>("/api/automation/evidence-tasks/generate", {});
      await reload();
      toast.success(`Generated ${r.created} tailored evidence requirement(s)`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Checklist generation failed");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="01 · Discover · Guided 7-Step Setup"
        title="AI-Powered Organisation Onboarding"
        description="Configure your organisation profile, services, critical applications, cryptography, suppliers, and evidence checklist in plain language. Save and resume anytime."
        actions={
          <div className="flex items-center gap-2">
            <Badge color="#22D3EE">{data.state.progress_pct}% Complete</Badge>
            <Button size="sm" variant="secondary" disabled={saving} onClick={() => persistStep({ nextStep: activeStep, withProfile: activeStep === 1 })}>
              {saving ? <LoaderCircle className="size-3.5 animate-spin" /> : <Check className="size-3.5" />} Save Progress
            </Button>
          </div>
        }
      />

      {/* 7-Step Progress Stepper */}
      <div className="rounded-xl border border-line bg-surface/80 p-3">
        <div className="mb-3 h-1.5 w-full overflow-hidden rounded-full bg-surface-3">
          <div className="h-full rounded-full bg-cyan transition-all" style={{ width: `${data.state.progress_pct}%` }} />
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {STEPS.map((st) => {
            const Icon = st.icon;
            const isDone = data.state.completed_steps.includes(st.n);
            const isSkipped = data.state.skipped_steps.includes(st.n);
            const isCurrent = activeStep === st.n;
            return (
              <button
                key={st.n}
                type="button"
                onClick={() => setStepOverride(st.n)}
                className={cn(
                  "flex flex-col items-start gap-1 rounded-lg border p-2.5 text-left text-xs transition-colors",
                  isCurrent
                    ? "border-cyan bg-cyan/10 text-ink"
                    : isDone
                      ? "border-low/30 bg-low/5 text-ink"
                      : "border-line bg-surface-2/40 text-ink-2 hover:text-ink"
                )}
              >
                <div className="flex w-full items-center justify-between">
                  <span className="font-mono text-[10px] text-cyan">0{st.n}</span>
                  {isDone ? <CheckCircle2 className="size-3.5 text-low" /> : isSkipped ? <span className="text-[10px] text-ink-3">Skipped</span> : <Icon className="size-3.5 text-ink-3" />}
                </div>
                <span className="font-medium leading-tight">{st.title}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Step 1: Organisation Profile */}
      {activeStep === 1 ? (
        <Section title="Step 1 · Organisation Profile" description="Verify your organisation details and operating sector.">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="Organisation Name">
              <Input value={p.name} onChange={(e) => setProfileForm({ ...p, name: e.target.value })} />
            </Field>
            <Field label="Industry Sector">
              <Select className="w-full" value={p.industry_key} onChange={(e) => setProfileForm({ ...p, industry_key: e.target.value })}>
                {(tplResp?.onboarding_templates ?? []).map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Organisation Size">
              <Select className="w-full" value={p.size_band} onChange={(e) => setProfileForm({ ...p, size_band: e.target.value })}>
                <option value="">Select size…</option>
                <option value="1-50">1–50 employees</option>
                <option value="51-250">51–250 employees</option>
                <option value="251-1000">251–1,000 employees</option>
                <option value="1001-5000">1,001–5,000 employees</option>
                <option value="5000+">5,000+ employees</option>
              </Select>
            </Field>
            <Field label="Country / Operating Regions">
              <Input value={p.region} onChange={(e) => setProfileForm({ ...p, region: e.target.value })} placeholder="e.g., Global, EU, US, India" />
            </Field>
          </div>
          <Field label="Business Operations Description" className="mt-4">
            <Textarea rows={3} value={p.description} onChange={(e) => setProfileForm({ ...p, description: e.target.value })} placeholder="Describe primary products, customer records, or critical operations…" />
          </Field>
        </Section>
      ) : null}

      {/* Step 2: Business Services */}
      {activeStep === 2 ? (
        <Section title="Step 2 · Business Services" description={`Identify core services for ${data.profile.industry_label}. Click suggestions or add custom services.`}>
          {data.suggested_services.length > 0 ? (
            <div className="mb-4 flex flex-wrap gap-2">
              {data.suggested_services.map((s) => {
                const exists = data.services.some((x) => x.name.toLowerCase() === s.name.toLowerCase());
                return (
                  <Button
                    key={s.name}
                    size="sm"
                    variant={exists ? "secondary" : "cyan"}
                    disabled={exists}
                    onClick={() => addService(s.name, s.criticality)}
                  >
                    <Plus className="size-3.5" /> {s.name} {exists ? "(Added)" : ""}
                  </Button>
                );
              })}
            </div>
          ) : null}

          <div className="grid gap-3 md:grid-cols-[1fr_140px_1fr_auto]">
            <Input value={svcForm.name} onChange={(e) => setSvcForm({ ...svcForm, name: e.target.value })} placeholder="Service name (e.g. Payment Clearing)" />
            <Select value={String(svcForm.criticality)} onChange={(e) => setSvcForm({ ...svcForm, criticality: Number(e.target.value) })}>
              {[5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>Criticality {n}/5</option>
              ))}
            </Select>
            <Input value={svcForm.description} onChange={(e) => setSvcForm({ ...svcForm, description: e.target.value })} placeholder="Short description (optional)" />
            <Button type="button" onClick={() => addService(svcForm.name, svcForm.criticality, svcForm.description)}>
              <Plus className="size-4" /> Add
            </Button>
          </div>

          <div className="mt-4 space-y-2">
            {data.services.map((s) => (
              <div key={s.id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-ink">{s.name}</span>
                  <span className="ml-2 font-mono text-cyan">Criticality {s.criticality}/5</span>
                  {s.description ? <span className="ml-2 text-ink-3">— {s.description}</span> : null}
                </div>
                <button type="button" onClick={() => deleteService(s.id)} className="rounded p-1 text-ink-3 hover:text-critical" aria-label={`Delete ${s.name}`}>
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
        </Section>
      ) : null}

      {/* Step 3: Critical Applications */}
      {activeStep === 3 ? (
        <Section title="Step 3 · Critical Applications" description="Map software applications that power your business services.">
          <form onSubmit={addApplication} className="grid gap-3 rounded-xl border border-line bg-surface-2/40 p-4 md:grid-cols-2">
            <Field label="Application Name">
              <Input required value={appForm.name} onChange={(e) => setAppForm({ ...appForm, name: e.target.value })} placeholder="e.g., Core Banking API Gateway" />
            </Field>
            <Field label="Business Owner">
              <Input value={appForm.business_owner} onChange={(e) => setAppForm({ ...appForm, business_owner: e.target.value })} placeholder="e.g., Head of Digital Channels" />
            </Field>
            <Field label="Purpose">
              <Input value={appForm.purpose} onChange={(e) => setAppForm({ ...appForm, purpose: e.target.value })} placeholder="Customer sign-on & payment routing" />
            </Field>
            <div className="grid grid-cols-3 gap-2">
              <Field label="Criticality">
                <Select className="w-full" value={String(appForm.criticality)} onChange={(e) => setAppForm({ ...appForm, criticality: Number(e.target.value) })}>
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n} value={n}>{n}/5</option>
                  ))}
                </Select>
              </Field>
              <Field label="Environment">
                <Input value={appForm.deployment_environment} onChange={(e) => setAppForm({ ...appForm, deployment_environment: e.target.value })} />
              </Field>
              <Field label="Sensitivity">
                <Select className="w-full" value={appForm.data_sensitivity} onChange={(e) => setAppForm({ ...appForm, data_sensitivity: e.target.value })}>
                  <option value="public">Public</option>
                  <option value="internal">Internal</option>
                  <option value="confidential">Confidential</option>
                  <option value="restricted">Restricted</option>
                </Select>
              </Field>
            </div>
            {data.services.length > 0 ? (
              <div className="md:col-span-2">
                <div className="mb-1 text-xs font-medium text-ink-2">Supports Business Services</div>
                <div className="flex flex-wrap gap-2">
                  {data.services.map((s) => {
                    const checked = appForm.service_ids.includes(s.id);
                    return (
                      <label key={s.id} className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setAppForm((prev) => ({
                              ...prev,
                              service_ids: checked ? prev.service_ids.filter((x) => x !== s.id) : [...prev.service_ids, s.id],
                            }))
                          }
                        />
                        {s.name}
                      </label>
                    );
                  })}
                </div>
              </div>
            ) : null}
            <div className="md:col-span-2 flex justify-end">
              <Button type="submit">
                <Plus className="size-4" /> Register Application
              </Button>
            </div>
          </form>

          <div className="mt-4 space-y-2">
            {data.applications.map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2.5 text-xs">
                <div>
                  <span className="font-semibold text-ink">{a.name}</span>
                  <span className="ml-2 font-mono text-cyan">{a.criticality}/5</span>
                  <span className="ml-2 text-ink-3">
                    {a.metadata?.deployment_environment || "Cloud"} · {a.metadata?.data_sensitivity || "confidential"}
                    {a.metadata?.business_owner ? ` · Owner: ${a.metadata.business_owner}` : ""}
                  </span>
                </div>
                <button type="button" onClick={() => deleteApplication(a.id)} className="rounded p-1 text-ink-3 hover:text-critical" aria-label={`Delete ${a.name}`}>
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
        </Section>
      ) : null}

      {/* Step 4: Cryptographic Environment */}
      {activeStep === 4 ? (
        <Section title="Step 4 · Cryptographic Environment" description="Identify encryption & signing technologies used across your systems. Plain-English guide included.">
          <div className="mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(data.tooltips).map(([term, desc]) => (
              <div key={term} className="rounded-lg border border-line bg-surface-2/40 p-2.5 text-[11px]">
                <div className="flex items-center gap-1 font-semibold text-cyan">
                  <HelpCircle className="size-3" /> {term}
                </div>
                <p className="mt-1 leading-relaxed text-ink-2">{desc}</p>
              </div>
            ))}
          </div>

          <form onSubmit={addManualCrypto} className="grid gap-3 rounded-xl border border-line bg-surface-2/40 p-4 md:grid-cols-5">
            <Field label="Asset Name">
              <Input required value={cryptoForm.asset_name} onChange={(e) => setCryptoForm({ ...cryptoForm, asset_name: e.target.value })} placeholder="TLS API Endpoint" />
            </Field>
            <Field label="Algorithm">
              <Input required value={cryptoForm.algorithm} onChange={(e) => setCryptoForm({ ...cryptoForm, algorithm: e.target.value })} placeholder="RSA-2048 / ECDSA / AES-256" />
            </Field>
            <Field label="Key Size (bits)">
              <Input value={cryptoForm.key_size} onChange={(e) => setCryptoForm({ ...cryptoForm, key_size: e.target.value })} placeholder="2048" />
            </Field>
            <Field label="Usage">
              <Select className="w-full" value={cryptoForm.usage} onChange={(e) => setCryptoForm({ ...cryptoForm, usage: e.target.value })}>
                <option value="key_exchange">Key Exchange</option>
                <option value="signature">Digital Signature</option>
                <option value="encryption">Encryption</option>
                <option value="authentication">Authentication</option>
              </Select>
            </Field>
            <div className="flex items-end">
              <Button type="submit" className="w-full">Stage Asset</Button>
            </div>
          </form>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan/30 bg-cyan/5 px-4 py-3 text-xs">
            <span>Have a CycloneDX CBOM, X.509 certificate (.pem/.crt), CSV, or config file? Upload and review it cleanly in Smart Discovery.</span>
            <Link href="/discovery?tab=crypto" className="font-semibold text-cyan hover:underline">
              Open Cryptographic Discovery →
            </Link>
          </div>
        </Section>
      ) : null}

      {/* Step 5: Supplier Identification */}
      {activeStep === 5 ? (
        <Section title="Step 5 · Supplier Identification" description="Stage external software, cloud, identity, and CA vendors for verification.">
          <form onSubmit={stageSupplier} className="grid gap-3 rounded-xl border border-line bg-surface-2/40 p-4 md:grid-cols-4">
            <Field label="Supplier Name">
              <Input required value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} placeholder="e.g., SecureCloud Identity" />
            </Field>
            <Field label="Category">
              <Select className="w-full" value={supForm.category} onChange={(e) => setSupForm({ ...supForm, category: e.target.value })}>
                <option value="cloud_provider">Cloud Provider</option>
                <option value="identity_provider">Identity &amp; SSO</option>
                <option value="certificate_authority">Certificate Authority</option>
                <option value="payment_gateway">Payment Gateway</option>
                <option value="software_vendor">Software Vendor</option>
              </Select>
            </Field>
            <Field label="Country">
              <Input value={supForm.country} onChange={(e) => setSupForm({ ...supForm, country: e.target.value })} placeholder="US / UK / IN" />
            </Field>
            <div className="flex items-end">
              <Button type="submit" className="w-full">Stage Candidate</Button>
            </div>
          </form>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan/30 bg-cyan/5 px-4 py-3 text-xs">
            <span>
              Currently recorded: <b>{data.summary.suppliers_count}</b> registered supplier(s), <b>{data.summary.pending_supplier_discoveries}</b> pending discovery review.
            </span>
            <Link href="/discovery" className="font-semibold text-cyan hover:underline">
              Import CSV / Approve Suppliers in Smart Discovery →
            </Link>
          </div>
        </Section>
      ) : null}

      {/* Step 6: Evidence Collection */}
      {activeStep === 6 ? (
        <Section title="Step 6 · Smart Evidence Checklist" description={`Generate an evidence collection checklist tailored to ${data.profile.industry_label}.`}>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
            <div>
              <div className="font-semibold text-ink">
                Evidence Tasks: {data.summary.evidence_tasks_total} total · {data.summary.evidence_tasks_approved} approved
              </div>
              <p className="mt-1 text-ink-2">
                Click Generate Checklist to create industry-relevant requirements for inventories, certificates, key management, and supplier attestations.
              </p>
            </div>
            <div className="flex gap-2">
              <Button variant="cyan" onClick={generateEvidenceChecklist}>
                <Sparkles className="size-4" /> Generate Checklist
              </Button>
              <Link href="/evidence?tab=checklist">
                <Button variant="secondary">Manage Uploads &amp; Reviews →</Button>
              </Link>
            </div>
          </div>
        </Section>
      ) : null}

      {/* Step 7: Initial Readiness Summary */}
      {activeStep === 7 ? (
        <Section title="Step 7 · Initial Readiness Summary" description={data.summary.honest_notice}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <StatCard label="Business Services" value={data.summary.services_count} sub="Step 2 mapped" accent="#22D3EE" />
            <StatCard label="Critical Apps" value={data.summary.applications_count} sub="Step 3 mapped" accent="#3B82F6" />
            <StatCard label="Crypto Assets" value={data.summary.crypto_assets_count} sub={`${data.summary.pending_crypto_discoveries} pending review`} accent="#F59E0B" />
            <StatCard label="Suppliers" value={data.summary.suppliers_count} sub={`${data.summary.pending_supplier_discoveries} pending review`} accent="#A855F7" />
            <StatCard label="Evidence Approved" value={`${data.summary.evidence_tasks_approved}/${data.summary.evidence_tasks_total}`} sub={data.summary.readiness_assessed ? "Baseline assessed" : "Not yet assessed"} accent="#22C55E" />
          </div>

          <div className="mt-5 grid gap-4 md:grid-cols-2 text-xs">
            <div className="rounded-xl border border-warning/35 bg-warning/5 p-4">
              <div className="mb-2 flex items-center gap-1.5 font-semibold text-warning">
                <AlertCircle className="size-4" /> Missing Information
              </div>
              {data.summary.missing_info.length ? (
                <ul className="space-y-1.5 text-ink-2">
                  {data.summary.missing_info.map((m, i) => (
                    <li key={i}>• {m}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-low">Core baseline inventories are populated.</p>
              )}
            </div>
            <div className="rounded-xl border border-cyan/35 bg-cyan/5 p-4">
              <div className="mb-2 flex items-center gap-1.5 font-semibold text-cyan">
                <CheckCircle2 className="size-4" /> Recommended Next Actions
              </div>
              <ul className="space-y-1.5 text-ink">
                {data.summary.recommended_actions.map((r, i) => (
                  <li key={i}>• {r}</li>
                ))}
              </ul>
            </div>
          </div>
        </Section>
      ) : null}

      {/* Footer Stepper Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/70 px-4 py-3">
        <Button
          variant="secondary"
          disabled={activeStep <= 1 || saving}
          onClick={() => persistStep({ nextStep: Math.max(1, activeStep - 1), withProfile: activeStep === 1 })}
        >
          <ArrowLeft className="size-4" /> Back
        </Button>

        <div className="flex flex-wrap gap-2">
          {STEPS[activeStep - 1]?.optional ? (
            <Button
              variant="secondary"
              disabled={saving}
              onClick={() => persistStep({ nextStep: Math.min(7, activeStep + 1), markSkipped: activeStep })}
            >
              <SkipForward className="size-4" /> Skip Step
            </Button>
          ) : null}

          {activeStep < 7 ? (
            <Button
              variant="cyan"
              disabled={saving}
              onClick={() => persistStep({ nextStep: activeStep + 1, markCompleted: activeStep, withProfile: activeStep === 1 })}
            >
              Save &amp; Continue <ArrowRight className="size-4" />
            </Button>
          ) : (
            <Button
              variant="cyan"
              disabled={saving}
              onClick={() => persistStep({ nextStep: 7, markCompleted: 7, finish: true })}
            >
              <Check className="size-4" /> Complete Guided Onboarding
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
