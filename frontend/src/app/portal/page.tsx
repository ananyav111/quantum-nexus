"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Atom, FileUp, KeyRound, ListChecks, LogOut, Plus, ScrollText, ShieldCheck, Trash2, Wrench } from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { AssetRow, CollabRequestRow, EvidenceRow } from "@/lib/types";
import { CONF_COLORS, cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Empty, ErrorState, Loading, ScoreBar, Section, StatusBadge } from "@/components/qn";
import { EvidenceUploadDialog } from "@/components/evidence-upload";

interface Q { key: string; label: string; type: string; options?: string[] }
interface PortalResp {
  customer: string;
  supplier: { id: number; name: string; industry: string; tier: number; migration_target_date: string | null; data_lifetime_years: number; next_assessment_at: string | null; is_demo: boolean };
  passport: { status: string; readiness_score: number; migration_progress: number; confidence_score: number; confidence_level: string; confidence_explanation: string[]; missing_scope: string[]; contradictions: string[]; open_vulnerable: number; asset_total: number; lifetime_reason: string };
  requested_actions: string[];
  remediation_items: { id: number; title: string; description: string; severity: string; status: string; detected_at: string }[];
  questionnaire: { questions: Q[]; answers: Record<string, unknown>; status: string; completeness: number };
  evidence: EvidenceRow[];
  assets: AssetRow[];
  attestations: { id: number; scope: string; issued_at: string; expires_at: string; revoked: boolean; trust_level?: string; claim_category?: string; claims: Record<string, unknown>; disclosed: string[] }[];
  collab_requests?: CollabRequestRow[];
  privacy: string;
}

export default function PortalPage() {
  const router = useRouter();
  const { data, error, loading, reload } = useApi<PortalResp>("/api/portal/me");
  const [edited, setAnswers] = React.useState<Record<string, unknown> | null>(null);
  const answers = edited ?? data?.questionnaire.answers ?? null;
  const [uploadOpen, setUploadOpen] = React.useState(false);
  const [claims, setClaims] = React.useState<{ k: string; v: string; disclose: boolean }[]>([{ k: "pqc_ready", v: "false", disclose: true }, { k: "kem", v: "ML-KEM-768", disclose: true }, { k: "internal_hosts", v: "", disclose: false }]);
  const [scope, setScope] = React.useState("PQC readiness of services provided");
  const [activeReqId, setActiveReqId] = React.useState<number | null>(null);
  const [reqAlgos, setReqAlgos] = React.useState("ML-KEM-768, ML-DSA-65");
  const [reqTimeline, setReqTimeline] = React.useState("Q4 2026 phased hybrid TLS cutover");
  const [reqCryptoNotes, setReqCryptoNotes] = React.useState("");
  const [reqEvId, setReqEvId] = React.useState<string>("");
  const [reqNotes, setReqNotes] = React.useState("");


  if (loading && !data) return <div className="grid min-h-screen place-items-center"><Loading label="Loading supplier portal" /></div>;
  if (error) return <div className="p-10"><ErrorState error={error} retry={() => router.push("/login")} /></div>;
  if (!data || !answers) return null;
  const p = data.passport;

  const saveQ = async (submit: boolean) => {
    try {
      const r = await api.post<{ completeness: number; status: string }>("/api/portal/questionnaire", { answers, submit });
      toast.success(submit ? `Assessment submitted (${Math.round(r.completeness * 100)}% complete) — recorded as a self-declaration` : "Draft saved");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  const sign = async () => {
    const c = Object.fromEntries(claims.filter((x) => x.k.trim()).map((x) => [x.k.trim(), x.v === "true" ? true : x.v === "false" ? false : x.v]));
    try {
      const r = await api.post<{ verification: { valid: boolean } }>("/api/portal/attestations", { scope, claims: c, disclosed: claims.filter((x) => x.disclose).map((x) => x.k.trim()), valid_days: 365 });
      toast.success(`Attestation signed with ML-DSA-65 — self-check ${r.verification.valid ? "valid" : "INVALID"}`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Signing failed");
    }
  };
  const revoke = async (id: number) => {
    if (!window.confirm("Revoke this attestation?")) return;
    await api.post(`/api/portal/attestations/${id}/revoke`);
    toast.success("Attestation revoked");
    reload();
  };
  const ackRemediation = async (id: number) => {
    const note = window.prompt("Response to the customer (e.g. remediation plan / date):");
    if (!note) return;
    await api.post(`/api/portal/remediation/${id}`, { note });
    toast.success("Response recorded");
    reload();
  };
  const submitCollabRequest = async (reqId: number) => {
    try {
      await api.post(`/api/portal/requests/${reqId}/submit`, {
        supported_algorithms: reqAlgos.split(",").map((x) => x.trim()).filter(Boolean),
        migration_timeline: reqTimeline,
        crypto_inventory_notes: reqCryptoNotes,
        evidence_id: reqEvId ? Number(reqEvId) : null,
        notes: reqNotes,
      });
      toast.success("Information request submission sent for customer review");
      setActiveReqId(null);
      setReqNotes("");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to submit request");
    }
  };
  const logout = async () => { await api.post("/api/auth/logout"); router.push("/login"); };

  return (
    <TooltipProvider>
      <div className="min-h-screen">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-bg/80 px-6 backdrop-blur">
          <div className="grid size-8 place-items-center rounded-lg border border-cyan/40 bg-primary/20"><Atom className="size-4 text-cyan" /></div>
          <div className="leading-tight"><div className="text-xs font-bold tracking-[0.2em]">QUANTUM NEXUS</div><div className="text-[10px] text-ink-3">Supplier portal</div></div>
          <div className="flex-1" />
          <div className="text-right text-xs"><div className="font-medium">{data.supplier.name}</div><div className="text-ink-3">Requested by {data.customer}</div></div>
          <Button variant="ghost" size="sm" onClick={logout}><LogOut /> Sign out</Button>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">
          {data.supplier.is_demo ? <div className="mb-4 rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">Demonstration data — fictional supplier.</div> : null}
          <div className="mb-6 rounded-2xl border border-line bg-gradient-to-br from-surface to-primary/10 p-6">
            <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan">Your Quantum Passport</div>
            <h1 className="mt-1 text-2xl font-semibold">{data.supplier.name}</h1>
            <p className="mt-1 text-xs text-ink-2">{data.privacy}</p>
            <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
              <div className="rounded-xl border border-line bg-bg/40 p-3"><div className="text-[10px] uppercase text-ink-3">Status</div><div className="mt-2"><StatusBadge status={p.status} /></div></div>
              <div className="rounded-xl border border-line bg-bg/40 p-3"><div className="text-[10px] uppercase text-ink-3">PQC readiness</div><div className="text-2xl font-semibold text-cyan">{p.asset_total ? `${p.readiness_score.toFixed(0)}%` : "Unknown"}</div><div className="text-[11px] text-ink-3">{p.open_vulnerable} of {p.asset_total} assets open</div></div>
              <div className="rounded-xl border border-line bg-bg/40 p-3"><div className="text-[10px] uppercase text-ink-3">Evidence confidence</div><div className="text-2xl font-semibold" style={{ color: CONF_COLORS[p.confidence_level] }}>{p.confidence_score.toFixed(0)}</div><div className="text-[11px] text-ink-3">{fmt.label(p.confidence_level)}</div></div>
              <div className="rounded-xl border border-line bg-bg/40 p-3"><div className="text-[10px] uppercase text-ink-3">Next reassessment</div><div className="text-lg font-semibold">{fmt.date(data.supplier.next_assessment_at)}</div><div className="text-[11px] text-ink-3">Milestone {fmt.date(data.supplier.migration_target_date)}</div></div>
            </div>
          </div>

          <Tabs defaultValue="actions">
            <TabsList className="flex-wrap">
              <TabsTrigger value="actions"><Wrench /> Requested remediation</TabsTrigger>
              <TabsTrigger value="collab"><ShieldCheck /> Info Requests ({data.collab_requests?.length ?? 0})</TabsTrigger>
              <TabsTrigger value="assessment"><ListChecks /> Readiness assessment</TabsTrigger>
              <TabsTrigger value="evidence"><FileUp /> Evidence ({data.evidence.length})</TabsTrigger>
              <TabsTrigger value="attest"><ScrollText /> Signed attestations</TabsTrigger>
              <TabsTrigger value="inventory"><KeyRound /> Inventory ({data.assets.length})</TabsTrigger>
            </TabsList>
            <TabsContent value="actions">
              <div className="grid gap-4 lg:grid-cols-2">
                <Section title="Actions requested by your customer">
                  <ol className="space-y-2">{data.requested_actions.map((a, i) => <li key={i} className="flex gap-2 rounded-lg border border-line bg-surface-2/40 p-2.5 text-sm"><span className="font-mono text-cyan">{i + 1}.</span>{a}</li>)}</ol>
                  {p.missing_scope.length ? <p className="mt-3 text-xs text-ink-2">Evidence gaps: {p.missing_scope.map(fmt.label).join(", ")}</p> : null}
                  {p.contradictions.map((c, i) => <p key={i} className="mt-2 rounded-lg border border-critical/30 bg-critical/5 p-2 text-xs">{c}</p>)}
                </Section>
                <Section title="Open remediation items">
                  <div className="space-y-2">
                    {data.remediation_items.map((r) => (
                      <div key={r.id} className="rounded-lg border border-line bg-surface-2/40 p-3 text-xs">
                        <div className="flex items-center justify-between gap-2"><span className="text-sm font-medium">{r.title}</span><Badge color={r.status === "open" ? "#EF4444" : "#F59E0B"}>{r.status}</Badge></div>
                        <div className="mt-1 text-ink-2">{r.description}</div>
                        <Button size="sm" variant="secondary" className="mt-2" onClick={() => ackRemediation(r.id)}>Respond</Button>
                      </div>
                    ))}
                    {!data.remediation_items.length ? <Empty title="No open items" /> : null}
                  </div>
                </Section>
              </div>
            </TabsContent>
            <TabsContent value="collab">
              <Section title="Customer Information Requests" description="Respond to PQC readiness requests, link uploaded evidence, declare supported algorithms, and track reviewer feedback.">
                <div className="space-y-3">
                  {(data.collab_requests ?? []).map((r) => (
                    <div key={r.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="text-sm font-medium text-ink">{r.title}</div>
                          <div className="text-ink-3">{fmt.label(r.request_type)} · Due {r.due_date ? fmt.date(r.due_date) : "Unset"}</div>
                        </div>
                        <div className="flex items-center gap-2">
                          {r.overdue ? <Badge color="#EF4444">overdue</Badge> : null}
                          <Badge color={r.status === "approved" ? "#22C55E" : r.status === "rejected" ? "#EF4444" : "#22D3EE"}>{fmt.label(r.status)}</Badge>
                          {r.status !== "approved" ? (
                            <Button size="sm" variant="secondary" onClick={() => setActiveReqId(activeReqId === r.id ? null : r.id)}>
                              {activeReqId === r.id ? "Cancel" : r.status === "changes_requested" ? "Revise & Resubmit" : "Respond"}
                            </Button>
                          ) : null}
                        </div>
                      </div>
                      {r.description ? <p className="mt-2 text-ink-2">{r.description}</p> : null}
                      {r.reviewer_notes ? <p className="mt-2 rounded border border-warning/30 bg-warning/10 p-2 text-warning">Reviewer feedback: {r.reviewer_notes}</p> : null}
                      {activeReqId === r.id ? (
                        <div className="mt-3 space-y-3 rounded-lg border border-line bg-bg/50 p-3">
                          <div className="grid gap-3 md:grid-cols-2">
                            <Field label="Supported PQC / Classical Algorithms"><Input value={reqAlgos} onChange={(e) => setReqAlgos(e.target.value)} /></Field>
                            <Field label="Target Migration Timeline"><Input value={reqTimeline} onChange={(e) => setReqTimeline(e.target.value)} /></Field>
                          </div>
                          <Field label="Attach Uploaded Evidence (Optional)">
                            <Select value={reqEvId} onChange={(e) => setReqEvId(e.target.value)}>
                              <option value="">No evidence linked yet</option>
                              {data.evidence.map((ev) => <option key={ev.id} value={String(ev.id)}>{ev.title} ({ev.verification_status})</option>)}
                            </Select>
                          </Field>
                          <Field label="Cryptographic Inventory Notes"><Textarea rows={2} value={reqCryptoNotes} onChange={(e) => setReqCryptoNotes(e.target.value)} /></Field>
                          <Field label="Response Notes"><Textarea rows={2} value={reqNotes} onChange={(e) => setReqNotes(e.target.value)} /></Field>
                          <div className="flex justify-end"><Button size="sm" onClick={() => submitCollabRequest(r.id)}>Submit for Review</Button></div>
                        </div>
                      ) : null}
                    </div>
                  ))}
                  {!(data.collab_requests ?? []).length ? <Empty title="No open collaboration requests" /> : null}
                </div>
              </Section>
            </TabsContent>
            <TabsContent value="assessment">
              <Section title="Guided PQC readiness questionnaire" description={`Status: ${data.questionnaire.status} · completeness ${Math.round(data.questionnaire.completeness * 100)}%. Submitted answers are recorded as a self-declaration (not independent verification).`}>
                <div className="grid gap-4 md:grid-cols-2">
                  {data.questionnaire.questions.map((q) => (
                    <Field key={q.key} label={q.label} className={q.type === "text" ? "md:col-span-2" : ""}>
                      {q.type === "choice" ? (
                        <Select className="w-full" value={String(answers[q.key] ?? "")} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })}><option value="">Select…</option>{q.options!.map((o) => <option key={o} value={o}>{fmt.label(o)}</option>)}</Select>
                      ) : q.type === "multi" ? (
                        <div className="flex flex-wrap gap-1.5">
                          {q.options!.map((o) => {
                            const cur = (answers[q.key] as string[] | undefined) ?? [];
                            const on = cur.includes(o);
                            return <button key={o} type="button" onClick={() => setAnswers({ ...answers, [q.key]: on ? cur.filter((x) => x !== o) : [...cur, o] })} className={cn("rounded-full border px-2.5 py-1 text-xs", on ? "border-cyan bg-cyan/15 text-cyan" : "border-line text-ink-2")}>{o}</button>;
                          })}
                        </div>
                      ) : q.type === "date" ? (
                        <Input type="date" value={String(answers[q.key] ?? "")} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })} />
                      ) : q.type === "number" ? (
                        <Input type="number" min={0} max={100} value={String(answers[q.key] ?? "")} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })} />
                      ) : (
                        <Textarea rows={2} value={String(answers[q.key] ?? "")} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })} />
                      )}
                    </Field>
                  ))}
                </div>
                <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={() => saveQ(false)}>Save draft</Button><Button onClick={() => saveQ(true)}><ShieldCheck /> Submit assessment</Button></div>
              </Section>
            </TabsContent>
            <TabsContent value="evidence">
              <div className="mb-3 flex justify-end"><Button onClick={() => setUploadOpen(true)}><FileUp /> Upload evidence / CBOM</Button></div>
              <div className="space-y-2">
                {data.evidence.map((e) => (
                  <div key={e.id} className="flex items-center gap-3 rounded-xl border border-line bg-surface/60 p-3 text-xs">
                    <div className="flex-1"><div className="text-sm">{e.title}</div><div className="text-ink-3">{fmt.label(e.evidence_type)} · issued {fmt.date(e.issued_at)} · expires {fmt.date(e.expires_at)}</div></div>
                    <Badge color={e.verification_status === "verified" ? "#22C55E" : e.verification_status === "rejected" ? "#EF4444" : "#F59E0B"}>{e.verification_status}</Badge>
                    {e.expired ? <Badge color="#EF4444">expired</Badge> : null}
                    <div className="w-24"><ScoreBar value={e.confidence_contribution * 100} /></div>
                  </div>
                ))}
              </div>
              <EvidenceUploadDialog open={uploadOpen} onOpenChange={setUploadOpen} endpoint="/api/portal/evidence" onDone={reload} />
            </TabsContent>
            <TabsContent value="attest">
              <div className="grid gap-4 lg:grid-cols-2">
                <Section title="Sign a scoped attestation (ML-DSA-65)" description="Only the claims you mark ‘disclose’ are visible to the customer; others are committed as salted hashes.">
                  <Field label="Scope"><Input value={scope} onChange={(e) => setScope(e.target.value)} /></Field>
                  <div className="mt-3 space-y-2">
                    {claims.map((c, i) => (
                      <div key={i} className="flex items-center gap-2">
                        <Input className="w-40" placeholder="claim" value={c.k} onChange={(e) => setClaims(claims.map((x, j) => (j === i ? { ...x, k: e.target.value } : x)))} />
                        <Input placeholder="value" value={c.v} onChange={(e) => setClaims(claims.map((x, j) => (j === i ? { ...x, v: e.target.value } : x)))} />
                        <label className="flex items-center gap-1 text-[11px] text-ink-2"><input type="checkbox" checked={c.disclose} onChange={(e) => setClaims(claims.map((x, j) => (j === i ? { ...x, disclose: e.target.checked } : x)))} /> disclose</label>
                        <Button size="icon" variant="ghost" onClick={() => setClaims(claims.filter((_, j) => j !== i))} aria-label="Remove claim"><Trash2 /></Button>
                      </div>
                    ))}
                  </div>
                  <div className="mt-3 flex gap-2"><Button variant="secondary" size="sm" onClick={() => setClaims([...claims, { k: "", v: "", disclose: true }])}><Plus /> Claim</Button><Button size="sm" onClick={sign}><ScrollText /> Sign attestation</Button></div>
                  <p className="mt-3 text-[11px] text-ink-3">Demo note: the signing key is generated and held encrypted by the platform; in production the supplier would hold its own key (e.g. in an HSM). A signature proves origin and integrity, not truth.</p>
                </Section>
                <Section title="Your attestations">
                  <div className="space-y-2">
                    {data.attestations.map((a) => (
                      <div key={a.id} className="rounded-lg border border-line bg-surface-2/40 p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-medium">{a.scope}</span>
                          <div className="flex items-center gap-1.5">
                            <Badge color={a.trust_level === "independently_verified" ? "#22C55E" : a.trust_level === "evidence_supported" ? "#22D3EE" : "#F59E0B"}>{fmt.label(a.trust_level ?? "self_declared")}</Badge>
                            {a.revoked ? <Badge color="#EF4444">revoked</Badge> : <Button size="sm" variant="ghost" onClick={() => revoke(a.id)}>Revoke</Button>}
                          </div>
                        </div>
                        <div className="text-ink-3">Issued {fmt.date(a.issued_at)} · expires {fmt.date(a.expires_at)}</div>
                        {Object.entries(a.claims).map(([k, v]) => <div key={k} className="flex justify-between"><span className="text-ink-2">{k}{a.disclosed.includes(k) ? "" : " (private)"}</span><span className="font-mono">{String(v)}</span></div>)}
                      </div>
                    ))}
                    {!data.attestations.length ? <Empty title="No attestations yet" /> : null}
                  </div>
                </Section>
              </div>
            </TabsContent>
            <TabsContent value="inventory">
              <div className="overflow-x-auto rounded-xl border border-line">
                <table className="w-full text-xs">
                  <thead className="bg-surface-2/60 text-left text-[10px] uppercase text-ink-3"><tr>{["Asset", "Algorithm", "Usage", "Source", "Migration"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
                  <tbody className="divide-y divide-line-soft">{data.assets.map((a) => <tr key={a.id}><td className="px-3 py-1.5 font-mono">{a.asset_name}</td><td className={cn("px-3 py-1.5 font-mono", a.quantum_vulnerable ? "text-critical" : "text-verified")}>{a.algorithm}</td><td className="px-3 py-1.5">{fmt.label(a.usage)}</td><td className="px-3 py-1.5 text-ink-2">{a.discovery_source}</td><td className="px-3 py-1.5">{fmt.label(a.migration_status)}</td></tr>)}</tbody>
                </table>
              </div>
            </TabsContent>
          </Tabs>
        </main>
      </div>
    </TooltipProvider>
  );
}
