"use client";

import * as React from "react";
import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Atom,
  Building2,
  Check,
  Cpu,
  Factory,
  FlaskConical,
  Gauge,
  GraduationCap,
  HeartPulse,
  Landmark,
  LoaderCircle,
  LogOut,
  Network,
  Plane,
  Radio,
  ShieldCheck,
  ShoppingBag,
  SlidersHorizontal,
  Zap,
} from "lucide-react";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { IndustryTemplate, Me } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Loading } from "@/components/qn";

const INDUSTRY_ICONS: Record<string, React.ElementType> = {
  banking_finance: Landmark,
  healthcare: HeartPulse,
  government: Building2,
  telecommunications: Radio,
  manufacturing: Factory,
  energy: Zap,
  retail_ecommerce: ShoppingBag,
  aerospace_defence: Plane,
  it_technology: Cpu,
  education: GraduationCap,
  custom: SlidersHorizontal,
};

const SIZE_OPTIONS = [
  { value: "", label: "Select size (optional)" },
  { value: "1-50", label: "1–50 employees" },
  { value: "51-250", label: "51–250 employees" },
  { value: "251-1000", label: "251–1,000 employees" },
  { value: "1001-5000", label: "1,001–5,000 employees" },
  { value: "5000+", label: "5,000+ employees" },
];

function WelcomeFlow() {
  const router = useRouter();
  const sp = useSearchParams();
  const isNewWorkspaceMode = sp.get("mode") === "new";

  const [me, setMe] = React.useState<Me | null>(null);
  const [templates, setTemplates] = React.useState<IndustryTemplate[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [step, setStep] = React.useState<"welcome" | "industry" | "setup">(isNewWorkspaceMode ? "industry" : "welcome");

  const [selectedKey, setSelectedKey] = React.useState<string>("");
  const [customLabel, setCustomLabel] = React.useState("");
  const [orgName, setOrgName] = React.useState("");
  const [sizeBand, setSizeBand] = React.useState("");
  const [region, setRegion] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [formError, setFormError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => {
    let alive = true;
    Promise.all([
      api.get<Me>("/api/auth/me"),
      api.get<{ onboarding_templates: IndustryTemplate[] }>("/api/industries/templates"),
    ]).then(
      ([user, tplResp]) => {
        if (!alive) return;
        if (user.role === "supplier_user") {
          router.replace("/portal");
          return;
        }
        if (user.organisation && !isNewWorkspaceMode) {
          router.replace("/");
          return;
        }
        setMe(user);
        setTemplates(tplResp.onboarding_templates);
        setLoading(false);
      },
      () => {
        if (alive) router.replace("/login");
      }
    );
    return () => {
      alive = false;
    };
  }, [router, isNewWorkspaceMode]);

  const selectedTpl = templates.find((t) => t.key === selectedKey) ?? null;

  const enterDemo = async () => {
    setBusy(true);
    try {
      await api.post("/api/auth/enter-demo");
      toast.success("Loaded demonstration workspace (Apex National Bank · DEMO DATA)");
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload ensures clean workspace state
      window.location.assign("/");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not enter demonstration environment");
      setBusy(false);
    }
  };

  const initialize = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!selectedKey) {
      setFormError("Please select an industry first.");
      setStep("industry");
      return;
    }
    const cleanName = orgName.trim();
    if (cleanName.length < 2) {
      setFormError("Please enter an organisation name (at least 2 characters).");
      return;
    }
    if (selectedKey === "custom" && customLabel.trim().length < 2) {
      setFormError("Please enter your custom industry name.");
      return;
    }

    setBusy(true);
    try {
      await api.post("/api/workspaces/initialize", {
        name: cleanName,
        industry_key: selectedKey,
        custom_label: selectedKey === "custom" ? customLabel.trim() : null,
        size_band: sizeBand,
        region: region.trim() || "Global",
        description: description.trim(),
      });
      toast.success(`${cleanName} workspace initialized`);
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload loads the newly initialized workspace
      window.location.assign("/");
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not initialize workspace");
      setBusy(false);
    }
  };

  const logout = async () => {
    await api.post("/api/auth/logout");
    router.replace("/login");
  };

  if (loading || !me) {
    return (
      <div className="grid min-h-screen place-items-center bg-bg">
        <Loading label="Preparing Quantum Nexus" />
      </div>
    );
  }

  return (
    <div className="relative min-h-screen overflow-x-clip bg-bg">
      <div className="grid-bg pointer-events-none fixed inset-0 opacity-45" />
      <div className="pointer-events-none fixed -left-24 top-1/4 size-[480px] rounded-full bg-primary/10 blur-3xl" />
      <div className="pointer-events-none fixed -right-24 top-0 size-[420px] rounded-full bg-cyan/10 blur-3xl" />

      <header className="relative z-10 border-b border-line bg-bg/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 md:px-8">
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-xl border border-cyan/40 bg-gradient-to-br from-primary/30 to-cyan/20">
              <Atom className="size-4.5 text-cyan" />
            </div>
            <div className="leading-tight">
              <div className="text-[13px] font-bold tracking-[0.2em]">QUANTUM</div>
              <div className="text-[10px] font-semibold tracking-[0.42em] text-cyan">NEXUS</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {me.organisation && isNewWorkspaceMode ? (
              <Button variant="ghost" size="sm" onClick={() => router.push("/")}>
                <ArrowLeft /> Back to {me.organisation.name}
              </Button>
            ) : null}
            <span className="hidden text-xs text-ink-2 sm:inline">{me.name} · {me.email}</span>
            <Button variant="ghost" size="sm" onClick={logout}>
              <LogOut /> Sign out
            </Button>
          </div>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-6xl px-4 py-10 md:px-8 md:py-12">
        {/* Progress indicator */}
        <div className="mx-auto mb-8 flex max-w-xl items-center justify-center gap-2 text-xs">
          {[
            { k: "welcome", n: "01", label: "Welcome" },
            { k: "industry", n: "02", label: "Select Industry" },
            { k: "setup", n: "03", label: "Organisation Setup" },
          ].map((s, idx) => {
            const active = step === s.k;
            const passed = (step === "industry" && idx === 0) || (step === "setup" && idx < 2);
            return (
              <React.Fragment key={s.k}>
                <div
                  className={cn(
                    "flex items-center gap-2 rounded-full border px-3 py-1 transition-colors",
                    active
                      ? "border-cyan/50 bg-cyan/15 text-ink"
                      : passed
                        ? "border-verified/40 bg-verified/10 text-verified"
                        : "border-line bg-surface/70 text-ink-3"
                  )}
                >
                  <span className="font-mono text-[10px]">{passed ? "✓" : s.n}</span>
                  <span className="font-medium">{s.label}</span>
                </div>
                {idx < 2 ? <div className="h-px w-6 bg-line" /> : null}
              </React.Fragment>
            );
          })}
        </div>

        {step === "welcome" ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
            className="mx-auto max-w-4xl"
          >
            <div className="rounded-2xl border border-line bg-surface/85 p-8 shadow-2xl backdrop-blur md:p-10">
              <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-cyan/30 bg-cyan/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan">
                <Atom className="size-3.5" /> Enterprise Post-Quantum Readiness
              </div>
              <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">Welcome to Quantum Nexus</h1>
              <p className="mt-2 text-lg text-cyan">Prepare your organisation for the quantum era.</p>
              <p className="mt-4 max-w-2xl text-sm leading-relaxed text-ink-2">
                Quantum Nexus gives your organisation clear visibility into quantum-vulnerable cryptography across your third-party suppliers,
                weighs the reliability of available evidence, maps downstream service impact, and builds an explainable migration roadmap—tailored to your industry.
              </p>

              <div className="mt-8 grid gap-4 md:grid-cols-3">
                {[
                  {
                    icon: ShieldCheck,
                    title: "Assess Supplier Readiness",
                    desc: "Evaluate vendor cryptography and separate verified evidence from unverified declarations.",
                  },
                  {
                    icon: Gauge,
                    title: "Quantify Confidence & Urgency",
                    desc: "Never treat missing evidence as safe; identify long-lived records exposed to Harvest-Now-Decrypt-Later.",
                  },
                  {
                    icon: Network,
                    title: "Map Blast Radius & Act",
                    desc: "Visualise multi-tier supplier dependencies and prioritise upgrades with dependency-aware scheduling.",
                  },
                ].map((item) => {
                  const Icon = item.icon;
                  return (
                    <div key={item.title} className="rounded-xl border border-line-soft bg-surface-2/40 p-4">
                      <div className="mb-2.5 grid size-8 place-items-center rounded-lg border border-cyan/30 bg-cyan/10 text-cyan">
                        <Icon className="size-4" />
                      </div>
                      <h2 className="text-sm font-semibold text-ink">{item.title}</h2>
                      <p className="mt-1 text-xs leading-relaxed text-ink-2">{item.desc}</p>
                    </div>
                  );
                })}
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-3 border-t border-line-soft pt-6">
                <Button size="lg" onClick={() => setStep("industry")} disabled={busy}>
                  Set Up Your Organisation <ArrowRight />
                </Button>
                {me.has_demo ? (
                  <Button size="lg" variant="secondary" onClick={enterDemo} disabled={busy}>
                    <FlaskConical /> Explore Demo Environment (DEMO DATA)
                  </Button>
                ) : null}
              </div>
              {me.has_demo ? (
                <p className="mt-3 text-xs text-ink-3">
                  The demonstration environment opens a fictional sample organisation (Apex National Bank) clearly marked as <b>DEMO DATA</b>. Setting up your own organisation creates a clean, isolated workspace for your industry.
                </p>
              ) : null}
            </div>
          </motion.div>
        ) : null}

        {step === "industry" ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            className="mx-auto max-w-5xl"
          >
            <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan">Step 02 · Industry Profile</div>
                <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-3xl">Select your organisation&apos;s industry</h1>
                <p className="mt-1 text-sm text-ink-2">
                  Industry selection configures supplier categories, criticality definitions, HNDL retention guidance, and assessment templates without altering core cryptographic risk math.
                </p>
              </div>
              <div className="flex gap-2">
                {!isNewWorkspaceMode ? (
                  <Button variant="ghost" onClick={() => setStep("welcome")}>
                    <ArrowLeft /> Back
                  </Button>
                ) : null}
                <Button
                  disabled={!selectedKey}
                  onClick={() => {
                    setFormError(null);
                    setStep("setup");
                  }}
                >
                  Continue <ArrowRight />
                </Button>
              </div>
            </div>

            <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
              {templates.map((t) => {
                const Icon = INDUSTRY_ICONS[t.key] ?? Building2;
                const selected = selectedKey === t.key;
                return (
                  <motion.button
                    key={t.key}
                    type="button"
                    whileHover={{ y: -2 }}
                    onClick={() => setSelectedKey(t.key)}
                    className={cn(
                      "group relative flex h-full flex-col justify-between rounded-[var(--radius-card)] border p-4 text-left transition-all",
                      selected
                        ? "border-cyan bg-cyan/10 ring-1 ring-cyan/50 shadow-[0_0_24px_rgba(34,211,238,0.12)]"
                        : "border-line bg-surface/80 hover:border-primary/50 hover:bg-surface-2/60"
                    )}
                  >
                    <div>
                      <div className="mb-3 flex items-start justify-between gap-2">
                        <div
                          className={cn(
                            "grid size-9 place-items-center rounded-lg border transition-colors",
                            selected
                              ? "border-cyan/50 bg-cyan/20 text-cyan"
                              : "border-line bg-surface-2 text-cyan group-hover:border-primary/40"
                          )}
                        >
                          <Icon className="size-4.5" />
                        </div>
                        {selected ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-cyan/50 bg-cyan/20 px-2 py-0.5 text-[10px] font-semibold text-cyan">
                            <Check className="size-3" /> Selected
                          </span>
                        ) : null}
                      </div>
                      <div className="text-sm font-semibold text-ink">{t.label}</div>
                      <p className="mt-1 text-xs leading-relaxed text-ink-2">{t.summary}</p>
                    </div>
                    <div className="mt-3 border-t border-line-soft pt-2.5 text-[11px] text-ink-3">
                      {t.supplier_categories.length} supplier categories · {t.assessment_questions.length ? `${t.assessment_questions.length} sector checks` : "flexible template"}
                    </div>
                  </motion.button>
                );
              })}
            </div>

            {selectedTpl ? (
              <div className="mt-6 flex flex-col gap-3 rounded-xl border border-cyan/30 bg-surface/90 p-4 md:flex-row md:items-center md:justify-between">
                <div className="text-xs">
                  <div className="font-semibold text-cyan">Selected: {selectedTpl.label}</div>
                  <div className="mt-0.5 text-ink-2">{selectedTpl.hndl_focus}</div>
                </div>
                <Button onClick={() => setStep("setup")} className="shrink-0">
                  Continue with {selectedTpl.label} <ArrowRight />
                </Button>
              </div>
            ) : null}
          </motion.div>
        ) : null}

        {step === "setup" ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            className="mx-auto max-w-2xl"
          >
            <div className="rounded-2xl border border-line bg-surface/85 p-6 shadow-2xl backdrop-blur md:p-8">
              <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan">Step 03 · Organisation Setup</div>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight">Configure your organisation workspace</h1>
              <p className="mt-1 text-sm text-ink-2">
                Quantum Nexus will initialize an isolated workspace with {selectedTpl?.label ?? "your selected industry"} templates and starter business-service nodes.
              </p>

              <form onSubmit={initialize} className="mt-6 space-y-4">
                <Field label="Organisation name *">
                  <Input
                    required
                    minLength={2}
                    maxLength={200}
                    placeholder="e.g. Meridian Clinical Systems"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                  />
                </Field>

                <div className="rounded-xl border border-line bg-surface-2/40 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="text-[11px] uppercase tracking-wider text-ink-3">Selected industry</div>
                      <div className="mt-0.5 text-sm font-semibold text-cyan">{selectedTpl?.label ?? "—"}</div>
                    </div>
                    <Button type="button" size="sm" variant="secondary" onClick={() => setStep("industry")}>
                      Change industry
                    </Button>
                  </div>
                  {selectedKey === "custom" ? (
                    <div className="mt-3">
                      <Field label="Custom industry name *">
                        <Input
                          required
                          minLength={2}
                          maxLength={120}
                          placeholder="e.g. Maritime Robotics"
                          value={customLabel}
                          onChange={(e) => setCustomLabel(e.target.value)}
                        />
                      </Field>
                    </div>
                  ) : null}
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <Field label="Organisation size">
                    <Select className="w-full" value={sizeBand} onChange={(e) => setSizeBand(e.target.value)}>
                      {SIZE_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>{o.label}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Country / region">
                    <Input placeholder="e.g. India, United Kingdom, Global" value={region} onChange={(e) => setRegion(e.target.value)} />
                  </Field>
                </div>

                <Field label="Organisation description" hint="Optional context about your key systems or regulatory scope">
                  <Textarea
                    rows={3}
                    maxLength={2000}
                    placeholder="Optional description of critical services, records, or supply-chain priorities…"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </Field>

                {formError ? <p className="rounded-lg border border-critical/30 bg-critical/10 px-3 py-2 text-xs text-critical">{formError}</p> : null}

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line-soft pt-4">
                  <Button type="button" variant="secondary" onClick={() => setStep("industry")} disabled={busy}>
                    <ArrowLeft /> Back
                  </Button>
                  <Button type="submit" disabled={busy}>
                    {busy ? <LoaderCircle className="animate-spin" /> : <Check />}
                    {busy ? "Initializing workspace…" : "Continue & Initialize Workspace"}
                  </Button>
                </div>
              </form>
            </div>
          </motion.div>
        ) : null}
      </main>
    </div>
  );
}

export default function WelcomePage() {
  return (
    <Suspense fallback={<div className="grid min-h-screen place-items-center bg-bg"><Loading label="Preparing Quantum Nexus" /></div>}>
      <WelcomeFlow />
    </Suspense>
  );
}
