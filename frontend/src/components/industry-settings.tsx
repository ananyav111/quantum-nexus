"use client";

import * as React from "react";
import { Building2, Check, Globe2, Plus, Save, ShieldCheck, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { IndustryCategoryMeta, IndustryTemplate } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { ErrorState, Loading, Section } from "@/components/qn";

interface ActiveIndustry {
  industry_key: string;
  label: string;
  summary: string;
  impact_explanation: string;
  hndl_focus: string;
  criticality_scale: Record<string, string>;
  evidence_priorities: string[];
  supplier_categories: IndustryCategoryMeta[];
  assessment_questions: { key: string; label: string; type: string; options?: string[] }[];
  engine_note: string;
}

interface IndustriesResp {
  active: ActiveIndustry;
  templates: IndustryTemplate[];
  can_edit: boolean;
}

export function IndustryTab() {
  const { refresh } = useMe();
  const { data, error, reload } = useApi<IndustriesResp>("/api/industries");
  const [selectedKey, setSelectedKey] = React.useState<string | null>(null);
  const [customLabel, setCustomLabel] = React.useState("");
  const [customImpact, setCustomImpact] = React.useState("");
  const [customHndl, setCustomHndl] = React.useState("");
  const [customCats, setCustomCats] = React.useState<IndustryCategoryMeta[]>([]);
  const [newCatLabel, setNewCatLabel] = React.useState("");
  const [newCatCrit, setNewCatCrit] = React.useState(4);
  const [newCatLife, setNewCatLife] = React.useState(15);
  const [confirmOpen, setConfirmOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <Loading label="Loading industry templates" />;

  const activeKey = selectedKey ?? data.active.industry_key;
  const tpl = data.templates.find((t) => t.key === activeKey) ?? data.templates[0];
  const isCurrentActive = tpl.key === data.active.industry_key;
  const displayImpact = tpl.key === "custom" ? (customImpact || (isCurrentActive ? data.active.impact_explanation : tpl.impact_explanation)) : (isCurrentActive ? data.active.impact_explanation : tpl.impact_explanation);
  const displayHndl = tpl.key === "custom" ? (customHndl || (isCurrentActive ? data.active.hndl_focus : tpl.hndl_focus)) : (isCurrentActive ? data.active.hndl_focus : tpl.hndl_focus);

  const selectTemplate = (t: IndustryTemplate) => {
    setSelectedKey(t.key);
    if (t.key === "custom") {
      setCustomLabel(data.active.industry_key === "custom" ? data.active.label : "Custom Enterprise Sector");
      setCustomImpact(t.impact_explanation);
      setCustomHndl(t.hndl_focus);
      setCustomCats(data.active.industry_key === "custom" ? data.active.supplier_categories : t.supplier_categories);
    }
  };

  const addCustomCategory = () => {
    const label = newCatLabel.trim();
    if (!label) return;
    const key = label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 50);
    if (!key || customCats.some((c) => c.key === key)) {
      toast.error("Provide a unique category label");
      return;
    }
    setCustomCats([
      ...customCats,
      { key, label, default_criticality: newCatCrit, typical_lifetime_years: newCatLife, impact_note: "Organisation-defined supplier category." },
    ]);
    setNewCatLabel("");
  };

  const applyIndustry = async () => {
    setBusy(true);
    try {
      const payload =
        tpl.key === "custom"
          ? {
              industry_key: "custom",
              custom_label: customLabel.trim() || "Custom Industry",
              impact_explanation: customImpact.trim() || tpl.impact_explanation,
              hndl_focus: customHndl.trim() || tpl.hndl_focus,
              custom_categories: customCats,
            }
          : { industry_key: tpl.key };
      await api.put("/api/industry", payload);
      toast.success("Industry profile updated — all existing suppliers, assets, and cryptographic scores preserved");
      setConfirmOpen(false);
      setSelectedKey(null);
      await refresh();
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update industry");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 rounded-xl border border-cyan/30 bg-cyan/5 p-4 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan">
            <Globe2 className="size-4" /> Active industry: {data.active.label}
          </div>
          <p className="mt-1 text-xs text-ink-2">{data.active.engine_note}</p>
        </div>
        <Badge color="#22C55E">Existing data preserved on switch</Badge>
      </div>

      <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
        <Section title="Industry templates (11)" description="Select an industry to preview its assessment template and categories">
          <div className="space-y-1.5">
            {data.templates.map((t) => {
              const selected = t.key === tpl.key;
              const current = t.key === data.active.industry_key;
              return (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => selectTemplate(t)}
                  className={cn(
                    "flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors",
                    selected ? "border-cyan/50 bg-cyan/10 text-ink" : "border-line-soft bg-surface-2/40 text-ink-2 hover:border-line hover:text-ink"
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 font-medium">
                      <Building2 className="size-3.5 shrink-0 text-cyan" />
                      <span className="truncate">{t.label}</span>
                    </div>
                    <div className="mt-0.5 truncate text-[11px] text-ink-3">{t.supplier_categories.length} supplier categories · {t.assessment_questions.length} extra questions</div>
                  </div>
                  {current ? <Badge color="#22D3EE">Active</Badge> : selected ? <Check className="size-4 shrink-0 text-cyan" /> : null}
                </button>
              );
            })}
          </div>
        </Section>

        <Section
          title={`${tpl.label} — template & impact model`}
          description={tpl.summary}
          action={
            <Button onClick={() => setConfirmOpen(true)} disabled={!data.can_edit || busy || (isCurrentActive && tpl.key !== "custom")}>
              <Save /> {busy ? "Applying…" : isCurrentActive && tpl.key !== "custom" ? "Active profile" : "Apply industry profile"}
            </Button>
          }
        >
          {tpl.key === "custom" ? (
            <div className="mb-5 space-y-3 rounded-xl border border-line bg-surface-2/40 p-4">
              <div className="text-xs font-semibold uppercase tracking-wider text-cyan">Custom industry configuration</div>
              <Field label="Industry name">
                <Input value={customLabel} disabled={!data.can_edit} onChange={(e) => setCustomLabel(e.target.value)} placeholder="e.g. Maritime Logistics" />
              </Field>
              <Field label="Business impact explanation">
                <Textarea rows={2} value={customImpact} disabled={!data.can_edit} onChange={(e) => setCustomImpact(e.target.value)} />
              </Field>
              <Field label="HNDL retention focus">
                <Input value={customHndl} disabled={!data.can_edit} onChange={(e) => setCustomHndl(e.target.value)} />
              </Field>
              <div className="pt-2">
                <div className="mb-2 text-xs font-medium text-ink">Custom supplier categories</div>
                <div className="mb-2 flex flex-wrap gap-2">
                  <Input className="min-w-[180px] flex-1" placeholder="Category label (e.g. Avionics Firmware)" value={newCatLabel} disabled={!data.can_edit} onChange={(e) => setNewCatLabel(e.target.value)} />
                  <Input type="number" min={1} max={5} className="w-20" title="Default criticality (1-5)" value={newCatCrit} disabled={!data.can_edit} onChange={(e) => setNewCatCrit(+e.target.value)} />
                  <Input type="number" min={1} max={100} className="w-24" title="Typical lifetime (years)" value={newCatLife} disabled={!data.can_edit} onChange={(e) => setNewCatLife(+e.target.value)} />
                  <Button type="button" size="sm" variant="secondary" disabled={!data.can_edit} onClick={addCustomCategory}><Plus /> Add</Button>
                </div>
                <div className="space-y-1">
                  {customCats.map((c) => (
                    <div key={c.key} className="flex items-center justify-between rounded border border-line-soft px-2.5 py-1.5 text-xs">
                      <span><b>{c.label}</b> <span className="font-mono text-ink-3">({c.key})</span> · Crit {c.default_criticality}/5 · {c.typical_lifetime_years}y</span>
                      <button type="button" onClick={() => setCustomCats(customCats.filter((x) => x.key !== c.key))} className="text-ink-3 hover:text-critical" aria-label="Remove"><Trash2 className="size-3.5" /></button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}

          <div className="space-y-4 text-xs">
            <div className="rounded-lg border border-line-soft bg-surface-2/40 p-3">
              <div className="font-semibold text-ink">Business impact & HNDL sensitivity</div>
              <p className="mt-1 leading-relaxed text-ink-2">{displayImpact}</p>
              <p className="mt-2 text-cyan"><b>Long-lived data focus:</b> {displayHndl}</p>
            </div>

            <div>
              <div className="mb-2 font-semibold text-ink">Supplier categories & recommended priors</div>
              <div className="grid gap-2 md:grid-cols-2">
                {tpl.supplier_categories.map((c) => (
                  <div key={c.key} className="rounded-lg border border-line-soft bg-surface/60 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ink">{c.label}</span>
                      <span className="font-mono text-[11px] text-cyan">Crit {c.default_criticality}/5 · {c.typical_lifetime_years}y</span>
                    </div>
                    <p className="mt-1 text-[11px] text-ink-3">{c.impact_note}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-line-soft bg-surface/60 p-3">
                <div className="mb-2 font-semibold text-ink">Industry criticality scale (1–5)</div>
                <div className="space-y-1.5">
                  {Object.entries(tpl.criticality_scale).map(([k, v]) => (
                    <div key={k} className="flex gap-2">
                      <span className="font-mono font-semibold text-cyan">{k}</span>
                      <span className="text-ink-2">{v}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-lg border border-line-soft bg-surface/60 p-3">
                <div className="mb-2 flex items-center gap-1.5 font-semibold text-ink"><ShieldCheck className="size-3.5 text-cyan" /> Evidence & assessment template</div>
                <ul className="space-y-1.5 text-ink-2">
                  {tpl.evidence_priorities.map((p, i) => <li key={i}>• {p}</li>)}
                </ul>
                {tpl.assessment_questions.length ? (
                  <div className="mt-3 border-t border-line-soft pt-2">
                    <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-3">Supplier portal industry questions</div>
                    <ul className="space-y-1 text-ink-2">
                      {tpl.assessment_questions.map((q) => <li key={q.key}>→ {q.label}</li>)}
                    </ul>
                  </div>
                ) : null}
              </div>
            </div>

            {!data.can_edit ? (
              <p className="text-[11px] text-warning">Read-only preview. CISO, Organisation Administrator, or Platform Administrator permissions are required to change the workspace industry.</p>
            ) : null}
          </div>
        </Section>
      </div>

      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent
          title={`Switch workspace industry to ${tpl.key === "custom" ? (customLabel.trim() || "Custom Industry") : tpl.label}?`}
          description="Confirm industry template update and data preservation safeguards."
        >
          <div className="space-y-3 text-xs text-ink-2">
            <div className="rounded-lg border border-verified/30 bg-verified/5 p-3">
              <div className="font-semibold text-verified">Safe migration guarantee</div>
              <p className="mt-1">
                All existing suppliers, cryptographic inventories, uploaded evidence, attestations, migration plans, and historical risk snapshots are preserved without loss. Core cryptographic risk calculations remain unchanged.
              </p>
            </div>
            <div className="rounded-lg border border-line bg-surface-2/40 p-3">
              <div className="font-semibold text-ink">What will update</div>
              <ul className="mt-1 space-y-1">
                <li>• Active industry label &amp; business-impact context ({data.active.label} → {tpl.key === "custom" ? (customLabel.trim() || "Custom Industry") : tpl.label})</li>
                <li>• Recommended supplier categories and default criticality/lifetime priors for new suppliers</li>
                <li>• Supplementary industry questions in the Supplier Portal</li>
              </ul>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="ghost" onClick={() => setConfirmOpen(false)} disabled={busy}>Cancel</Button>
              <Button type="button" onClick={applyIndustry} disabled={busy}>
                <Save /> {busy ? "Applying…" : "Confirm & apply industry"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
