"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import {
  ArrowLeft, BadgeCheck, CheckCircle2, CircleX, Clock, FileDown, FileUp, Fingerprint, Hourglass, KeyRound, Network, Pencil, Radar, ShieldAlert, Trash2, UserPlus, XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi } from "@/lib/api";
import type { AssetRow, EventRow, EvidenceRow, Factor, SupplierRow } from "@/lib/types";
import { CONF_COLORS, RISK_COLORS, SEVERITY_COLORS, cn, fmt } from "@/lib/utils";
import { describeConfidence, describeExposure, describeRisk } from "@/lib/glossary";
import { useMe } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tip } from "@/components/ui/tooltip";
import { PlainCallout, TechnicalDisclosure, TermTip } from "@/components/glossary-tip";
import { ChartTooltip, CritDots, DemoBanner, Empty, ErrorState, Kv, Loading, ScoreBar, Section, StatusBadge, TierBadge } from "@/components/qn";
import { FactorBars } from "@/components/factor-bars";
import { EvidenceUploadDialog } from "@/components/evidence-upload";

interface Contribution { evidence_id: number; title: string; evidence_type: string; source: string; verification_status: string; freshness: number; strength: number; status: string; scope: string[]; note: string }
interface Passport {
  supplier: SupplierRow;
  entity_id: number | null;
  authorised_scan_targets: string[];
  score: {
    risk_score: number; risk_category: string; factors: Factor[]; explanation: string; status: string; status_label: string; readiness_score: number; migration_progress: number;
    open_vulnerable: number; vulnerable_total: number; asset_total: number; recommended_actions: string[];
    confidence: { score: number; level: string; strength: number; freshness: number; coverage: number; completeness: number; contradiction_count: number; penalty: number; contributions: Contribution[]; missing_scope: string[]; expired_count: number; contradictions: string[]; explanation: string[] };
    lifetime: { x: number; y: number; z: number; margin: number; urgency: string; hndl_assets: number; reason: string };
    blast: { score: number; structural_factor: number; affected_services: { id: number; name: string; criticality: number }[]; affected_applications: { id: number; name: string; criticality: number }[]; affected_suppliers: { id: number; name: string }[]; spof_for: { id: number; name: string }[] } | null;
  };
  business_services: { id: number; name: string; criticality: number }[];
  dependencies: { upstream: Dep[]; downstream: Dep[] };
  assets: AssetRow[];
  algorithm_breakdown: Record<string, number>;
  evidence: EvidenceRow[];
  risk_history: { assessed_at: string; risk_score: number; confidence_score: number }[];
  events: EventRow[];
  compatibility_tests: { id: number; test_type: string; target: string; algorithm: string; result: string; details: string; source: string; executed_at: string; is_demo: boolean }[];
  attestations: { id: number; scope: string; algorithm: string; issued_at: string; expires_at: string; revoked: boolean; disclosed_claims: Record<string, unknown>; undisclosed_count: number }[];
  questionnaire: { answers: Record<string, unknown>; completeness: number; status: string; submitted_at: string | null } | null;
  timeline: { date: string; label: string; kind: string }[];
  industry_context?: { industry_key: string; industry_label: string; criticality_meaning: string; impact_explanation: string; hndl_focus: string };
  data_notice: string;
}
interface Dep { id: number; entity_id: number; name: string; entity_type: string; supplier_id: number | null; relationship_type: string; strength: number; redundant: boolean }

const RESULT_COLOR: Record<string, string> = { pass: "#22C55E", fail: "#EF4444", partial: "#F59E0B", not_run: "#64748B" };
const VER_COLOR: Record<string, string> = { verified: "#22C55E", pending: "#F59E0B", unverified: "#64748B", rejected: "#EF4444" };

export default function PassportPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { me } = useMe();
  const { data, error, loading, reload } = useApi<Passport>(`/api/suppliers/${id}/passport`);
  const [uploadOpen, setUploadOpen] = React.useState(false);
  const [inviteOpen, setInviteOpen] = React.useState(false);
  const [editOpen, setEditOpen] = React.useState(false);

  if (loading && !data) return <Loading label="Building Quantum Passport" />;
  if (error || !data) return <ErrorState error={error ?? "Not found"} retry={reload} />;
  const s = data.supplier;
  const sc = data.score;
  const canVerify = me && ["platform_admin", "org_admin", "ciso", "security_analyst", "consultant"].includes(me.role);

  const verify = async (evId: number, status: "verified" | "rejected") => {
    const note = window.prompt(`Note for marking evidence ${status} (optional):`) ?? "";
    try {
      await api.post(`/api/evidence/${evId}/verify`, { status, note });
      toast.success(`Evidence ${status} — scores recalculated`);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  const setAssetStatus = async (assetId: number, migration_status: string) => {
    try {
      await api.patch(`/api/assets/${assetId}`, { migration_status });
      toast.success("Asset updated");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  const remove = async () => {
    if (!window.confirm(`Delete ${s.name} and all its records? This cannot be undone.`)) return;
    try {
      await api.del(`/api/suppliers/${s.id}`);
      toast.success("Supplier deleted");
      router.push("/suppliers");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };

  const conf = sc.confidence;
  return (
    <div>
      <Link href="/suppliers" className="mb-3 inline-flex items-center gap-1 text-xs text-ink-2 hover:text-cyan"><ArrowLeft className="size-3.5" /> Partner Readiness</Link>
      <div className="relative mb-5 overflow-hidden rounded-2xl border border-line bg-gradient-to-br from-surface via-surface to-primary/10 p-6">
        <div className="grid-bg absolute inset-0 opacity-40" />
        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="mb-2 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan"><Fingerprint className="size-3.5" /> Supplier Quantum Passport</div>
            <h1 className="text-3xl font-semibold tracking-tight">{s.name}</h1>
            <p className="mt-1 max-w-2xl text-sm text-ink-2">{s.description}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <TierBadge tier={s.tier} />
              <Badge>{fmt.label(s.category)}</Badge>
              <Badge>{s.industry}</Badge>
              {s.country ? <Badge>{s.country}</Badge> : null}
              <span className="flex items-center gap-1.5 text-xs text-ink-2" title={data.industry_context?.criticality_meaning}>
                Criticality <CritDots value={s.criticality} />
                {data.industry_context?.criticality_meaning ? <span className="hidden text-[11px] text-ink-3 xl:inline">({data.industry_context.criticality_meaning.split("—")[0].trim()})</span> : null}
              </span>
              <StatusBadge status={sc.status} />
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => setInviteOpen(true)}><UserPlus /> Invite supplier</Button>
            <Button variant="secondary" onClick={() => setUploadOpen(true)}><FileUp /> Add evidence</Button>
            {data.entity_id ? <Button variant="secondary" onClick={() => router.push(`/network?focus=${data.entity_id}`)}><Network /> Network</Button> : null}
            <Button variant="ghost" size="icon" onClick={() => setEditOpen(true)} aria-label="Edit supplier"><Pencil /></Button>
            <Button onClick={() => download(`/api/reports/passport.pdf?supplier_id=${s.id}`)}><FileDown /> Passport PDF</Button>
          </div>
        </div>
        <div className="relative mt-6 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Metric label="Risk score" value={sc.risk_score.toFixed(1)} color={RISK_COLORS[sc.risk_category]} sub={fmt.label(sc.risk_category)} />
          <Metric label="Evidence confidence" value={conf.score.toFixed(0)} color={CONF_COLORS[conf.level]} sub={`${fmt.label(conf.level)} — separate from risk`} />
          <Metric label="PQC readiness" value={sc.asset_total ? `${sc.readiness_score.toFixed(0)}%` : "Unknown"} color="#22D3EE" sub={`${sc.open_vulnerable} of ${sc.asset_total} assets open`} />
          <Metric label="Migration progress" value={sc.vulnerable_total ? `${sc.migration_progress.toFixed(0)}%` : "—"} color="#22C55E" sub={s.migration_target_date ? `Milestone ${fmt.date(s.migration_target_date)}` : "No committed milestone"} />
          <Metric label="Blast radius" value={sc.blast ? sc.blast.score.toFixed(0) : "—"} color="#F97316" sub={sc.blast ? `${sc.blast.affected_services.length} services reached` : "not mapped"} />
          <Metric label="Record lifetime" value={fmt.label(sc.lifetime.urgency)} color={RISK_COLORS[sc.lifetime.urgency] ?? "#64748B"} sub={`X+Y−Z = ${sc.lifetime.margin > 0 ? "+" : ""}${sc.lifetime.margin}y`} />
        </div>
      </div>
      <DemoBanner show={s.is_demo} />
      <PlainCallout title={`${describeRisk(sc.risk_score, sc.risk_category).headline} · ${describeConfidence(conf.score, conf.level).headline}`}>
        {describeExposure(sc.open_vulnerable, sc.asset_total)} {describeConfidence(conf.score, conf.level).summary}
      </PlainCallout>

      <Tabs defaultValue="overview">
        <TabsList className="flex-wrap">
          <TabsTrigger value="overview"><ShieldAlert /> Risk & impact</TabsTrigger>
          <TabsTrigger value="inventory"><KeyRound /> Crypto inventory ({data.assets.length})</TabsTrigger>
          <TabsTrigger value="evidence"><BadgeCheck /> Evidence & confidence ({data.evidence.length})</TabsTrigger>
          <TabsTrigger value="timeline"><Clock /> Readiness timeline</TabsTrigger>
          <TabsTrigger value="lab"><Radar /> Compatibility & attestations</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-4 xl:grid-cols-3">
            <Section title="Why this risk score?" description={sc.explanation} className="xl:col-span-1">
              <div className="mb-3 rounded-lg border border-line-soft bg-surface-2/40 p-3 text-xs">
                <div className="font-semibold text-ink">{describeRisk(sc.risk_score, sc.risk_category).headline}</div>
                <p className="mt-1 text-ink-2">{describeRisk(sc.risk_score, sc.risk_category).summary}</p>
              </div>
              <TechnicalDisclosure title="8-factor scoring weights & points" summary="Exact model contributions">
                <FactorBars factors={sc.factors} total={sc.risk_score} />
              </TechnicalDisclosure>
            </Section>
            <Section title="Recommended actions" description="Generated from evidence gaps, lifetime urgency, deadlines and dependencies">
              <ol className="space-y-2">
                {sc.recommended_actions.map((a, i) => (
                  <li key={i} className="flex gap-3 rounded-lg border border-line bg-surface-2/40 p-2.5 text-sm">
                    <span className="grid size-5 shrink-0 place-items-center rounded-full bg-cyan/15 font-mono text-[10px] text-cyan">{i + 1}</span>{a}
                  </li>
                ))}
              </ol>
              <div className="mt-4 rounded-lg border border-line p-3">
                <div className="mb-1 flex items-center gap-2 text-xs font-semibold"><Hourglass className="size-3.5 text-cyan" /> <TermTip term="record_lifetime" label="Record lifetime (Mosca)" /></div>
                <p className="text-xs text-ink-2">{sc.lifetime.reason}</p>
                <div className="mt-2 grid grid-cols-3 gap-2 text-center font-mono text-xs">
                  <div className="rounded bg-surface-2 p-1.5">X {sc.lifetime.x}y</div>
                  <div className="rounded bg-surface-2 p-1.5">Y {sc.lifetime.y}y</div>
                  <div className="rounded bg-surface-2 p-1.5">Z {sc.lifetime.z}y</div>
                </div>
              </div>
            </Section>
            <Section title="Connected business services" description={sc.blast ? `Blast radius ${sc.blast.score}/100 — downstream reach weighted by criticality` : "Not mapped"}>
              {data.business_services.length ? (
                <div className="space-y-1.5">
                  {data.business_services.map((b) => (
                    <div key={b.id} className="flex items-center justify-between rounded-lg bg-surface-2/40 px-3 py-1.5 text-sm">
                      {b.name} <CritDots value={b.criticality} />
                    </div>
                  ))}
                </div>
              ) : <Empty title="No downstream business services" />}
              {sc.blast?.spof_for.length ? (
                <div className="mt-3 rounded-lg border border-critical/30 bg-critical/5 p-3 text-xs">
                  <b className="text-critical"><TermTip term="spof" label="Single point of failure" /></b> (no redundant path) for: {sc.blast.spof_for.map((x) => x.name).join(", ")}
                </div>
              ) : null}
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <div className="mb-1 font-semibold text-ink-2">Upstream ({data.dependencies.upstream.length})</div>
                  {data.dependencies.upstream.map((d) => <DepLink key={d.id} d={d} />)}
                  {!data.dependencies.upstream.length ? <span className="text-ink-3">None mapped</span> : null}
                </div>
                <div>
                  <div className="mb-1 font-semibold text-ink-2">Downstream ({data.dependencies.downstream.length})</div>
                  {data.dependencies.downstream.map((d) => <DepLink key={d.id} d={d} />)}
                </div>
              </div>
            </Section>
          </div>
        </TabsContent>

        <TabsContent value="inventory">
          <div className="mb-4 grid gap-4 lg:grid-cols-3">
            <Section title="Algorithm mix" description="RSA/ECC/DH exposure">
              <div className="space-y-1.5">
                {Object.entries(data.algorithm_breakdown).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                  <div key={k} className="flex items-center gap-3 text-xs">
                    <span className="w-36 truncate font-mono">{k}</span>
                    <ScoreBar value={v} max={Math.max(...Object.values(data.algorithm_breakdown))} color={/RSA|EC|DH|X25519$|ED/i.test(k) && !/MLKEM/i.test(k) ? "#EF4444" : "#22C55E"} />
                    <span className="w-8 text-right font-mono">{v}</span>
                  </div>
                ))}
                {!Object.keys(data.algorithm_breakdown).length ? <Empty title="No inventory">Upload a CBOM or certificate, or run an authorised scan.</Empty> : null}
              </div>
            </Section>
            <ScanCard supplierId={s.id} targets={data.authorised_scan_targets} onDone={reload} />
            <Section title="Recording migration" description="Completed migrations stay 'migrated' until verified by technical evidence">
              <ul className="space-y-1.5 text-xs text-ink-2">
                <li>• Use the status selector per asset to record progress.</li>
                <li>• Only verifier roles can set <b>verified</b>.</li>
                <li>• Discovery sources ending in <code>_demo</code> are synthetic demonstration records.</li>
              </ul>
            </Section>
          </div>
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full min-w-[900px] text-xs">
              <thead className="bg-surface-2/60 text-left text-[10px] uppercase tracking-wider text-ink-3">
                <tr>{["Asset", "Type", "Algorithm", "Usage", "Exposure", "Lifetime", "Source", "Target", "Migration status"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {data.assets.map((a) => (
                  <tr key={a.id} className="bg-surface/40">
                    <td className="px-3 py-2 font-mono">{a.asset_name}</td>
                    <td className="px-3 py-2">{fmt.label(a.asset_type)}</td>
                    <td className="px-3 py-2"><span className={cn("font-mono", a.quantum_vulnerable ? "text-critical" : "text-verified")}>{a.algorithm}{a.key_size ? `-${a.key_size}` : ""}</span></td>
                    <td className="px-3 py-2">{fmt.label(a.usage)}</td>
                    <td className="px-3 py-2">{a.exposure}</td>
                    <td className="px-3 py-2 font-mono">{a.data_lifetime_years}y</td>
                    <td className="px-3 py-2 text-ink-2">{a.discovery_source}</td>
                    <td className="max-w-[180px] truncate px-3 py-2 text-ink-2" title={a.target_algorithm}>{a.target_algorithm || "—"}</td>
                    <td className="px-3 py-2">
                      {a.quantum_vulnerable ? (
                        <Select className="h-7 text-xs" value={a.migration_status} onChange={(e) => setAssetStatus(a.id, e.target.value)} aria-label="Migration status">
                          {["not_started", "planned", "in_progress", "migrated", "verified"].map((x) => <option key={x} value={x} disabled={x === "verified" && !canVerify}>{fmt.label(x)}</option>)}
                        </Select>
                      ) : <span className="text-ink-3">n/a</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </TabsContent>

        <TabsContent value="evidence">
          <div className="mb-4 grid gap-4 lg:grid-cols-3">
            <Section title={`Confidence ${conf.score.toFixed(0)}/100 (${conf.level})`} description="How much we can trust what we know — independent from risk">
              <div className="space-y-2">
                {[["Evidence strength", conf.strength], ["Freshness", conf.freshness], ["Scope coverage", conf.coverage], ["Questionnaire completeness", conf.completeness]].map(([k, v]) => (
                  <div key={k as string}>
                    <div className="mb-1 flex justify-between text-xs"><span className="text-ink-2">{k}</span><span className="font-mono">{(v as number).toFixed(2)}</span></div>
                    <ScoreBar value={(v as number) * 100} color="#22D3EE" />
                  </div>
                ))}
              </div>
              {conf.penalty ? <p className="mt-3 text-xs text-critical">Contradiction penalty −{conf.penalty}</p> : null}
              <ul className="mt-3 space-y-1 text-[11px] text-ink-3">{conf.explanation.map((e, i) => <li key={i}>• {e}</li>)}</ul>
            </Section>
            <Section title="Gaps & contradictions" className="lg:col-span-2">
              {conf.missing_scope.length ? <p className="mb-2 text-sm">Missing evidence dimensions: {conf.missing_scope.map((m) => <Badge key={m} color="#F59E0B" className="mr-1">{fmt.label(m)}</Badge>)}</p> : <p className="mb-2 text-sm text-verified">All evidence dimensions covered.</p>}
              {conf.contradictions.map((c, i) => <div key={i} className="mb-2 rounded-lg border border-critical/30 bg-critical/5 p-2.5 text-xs">{c}</div>)}
              {conf.expired_count ? <p className="text-xs text-warning">{conf.expired_count} expired item(s) no longer contribute.</p> : null}
              <p className="mt-3 text-[11px] text-ink-3">A valid ML-DSA signature on an attestation proves who issued the record and that it was not altered — not that its claims are true.</p>
            </Section>
          </div>
          <div className="space-y-2">
            {data.evidence.map((e) => {
              const c = conf.contributions.find((x) => x.evidence_id === e.id);
              return (
                <div key={e.id} className="flex flex-col gap-3 rounded-xl border border-line bg-surface/60 p-4 md:flex-row md:items-center">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
                      {e.title}
                      <Badge color={VER_COLOR[e.verification_status]}>{e.verification_status}</Badge>
                      {e.expired ? <Badge color="#EF4444">expired</Badge> : null}
                      {e.contradiction ? <Badge color="#EF4444">contradictory</Badge> : null}
                      {e.claims_pqc_ready ? <Badge color="#A78BFA">claims PQC-ready</Badge> : null}
                      {e.signature_reference ? <Badge color="#22D3EE">ML-DSA signed</Badge> : null}
                    </div>
                    <div className="mt-1 text-[11px] text-ink-3">
                      {fmt.label(e.evidence_type)} · source {e.source} · issued {fmt.date(e.issued_at)} · expires {fmt.date(e.expires_at)} · scope {e.scope.join(", ")}
                      {e.file_name ? <> · <a className="text-cyan" href={`/api/evidence/${e.id}/download`}>{e.file_name}</a> <span className="font-mono">sha256 {e.file_sha256?.slice(0, 12)}…</span></> : null}
                    </div>
                  </div>
                  <div className="w-40 text-xs">
                    <div className="flex justify-between text-ink-2"><span>Contribution</span><span className="font-mono text-ink">{c ? c.strength.toFixed(2) : "0"}</span></div>
                    <ScoreBar value={(c?.strength ?? 0) * 100} color="#22D3EE" />
                    <div className="mt-0.5 text-[10px] text-ink-3">freshness {c ? c.freshness.toFixed(2) : "—"}</div>
                  </div>
                  {canVerify ? (
                    <div className="flex gap-1">
                      <Tip content={e.evidence_type === "self_declaration" ? "Self-declarations cannot be independently verified" : "Mark verified"}>
                        <span><Button size="icon" variant="ghost" disabled={e.evidence_type === "self_declaration" || e.verification_status === "verified"} onClick={() => verify(e.id, "verified")} aria-label="Verify"><CheckCircle2 className="text-verified" /></Button></span>
                      </Tip>
                      <Tip content="Reject"><Button size="icon" variant="ghost" disabled={e.verification_status === "rejected"} onClick={() => verify(e.id, "rejected")} aria-label="Reject"><XCircle className="text-critical" /></Button></Tip>
                    </div>
                  ) : null}
                </div>
              );
            })}
            {!data.evidence.length ? <Empty title="No evidence yet">Missing evidence is not treated as safe. Invite the supplier or upload evidence.</Empty> : null}
          </div>
        </TabsContent>

        <TabsContent value="timeline">
          <div className="grid gap-4 xl:grid-cols-2">
            <Section title="Readiness timeline" description="Assessments, evidence, tests and upcoming milestones">
              <ol className="relative ml-2 border-l border-line">
                {data.timeline.map((t, i) => {
                  const future = new Date(t.date) > new Date();
                  return (
                    <li key={i} className="mb-3 ml-4">
                      <span className={cn("absolute -left-[5px] mt-1.5 size-2.5 rounded-full border", future ? "border-cyan bg-bg" : t.kind === "test" ? "border-primary bg-primary" : "border-ink-3 bg-ink-3")} />
                      <div className="text-[11px] font-mono text-ink-3">{fmt.date(t.date)} {future ? <span className="text-cyan">· upcoming</span> : null}</div>
                      <div className="text-sm">{t.label}</div>
                    </li>
                  );
                })}
              </ol>
            </Section>
            <div className="space-y-4">
              <Section title="Score history" description="Recorded whenever risk or confidence changes">
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.risk_history} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="assessed_at" tickFormatter={(d) => fmt.date(d)} tickLine={false} axisLine={false} />
                      <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                      <Tooltip content={<ChartTooltip />} labelFormatter={(d) => fmt.datetime(String(d))} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="stepAfter" dataKey="risk_score" name="Risk" stroke="#EC4899" strokeWidth={2} dot={{ r: 3 }} />
                      <Line type="stepAfter" dataKey="confidence_score" name="Confidence" stroke="#3B82F6" strokeWidth={2} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Section>
              <Section title="Monitoring events">
                <div className="space-y-1">
                  {data.events.slice(0, 10).map((e) => (
                    <div key={e.id} className="flex items-center gap-2 text-xs">
                      <span className="size-2 rounded-full" style={{ backgroundColor: SEVERITY_COLORS[e.severity] }} />
                      <span className="flex-1 truncate">{e.title}</span>
                      <span className="text-ink-3">{fmt.ago(e.detected_at)} · {e.status}</span>
                    </div>
                  ))}
                  {!data.events.length ? <span className="text-xs text-ink-3">No events</span> : null}
                </div>
              </Section>
              <div className="grid grid-cols-2 gap-3 rounded-xl border border-line bg-surface/60 p-4 text-xs">
                <Kv k="Last assessed" v={fmt.date(s.last_assessed_at)} />
                <Kv k="Next reassessment" v={fmt.date(s.next_assessment_at)} />
                <Kv k="Questionnaire" v={data.questionnaire ? `${data.questionnaire.status} · ${Math.round(data.questionnaire.completeness * 100)}%` : "not started"} />
                <Kv k="Contact" v={s.contact_email || "—"} />
              </div>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="lab">
          <div className="grid gap-4 xl:grid-cols-2">
            <Section title="Crypto-agility & compatibility tests" description="ML-KEM (FIPS 203) · ML-DSA (FIPS 204) · SLH-DSA (FIPS 205)">
              <div className="space-y-2">
                {data.compatibility_tests.map((c) => (
                  <div key={c.id} className="flex items-start gap-3 rounded-lg border border-line bg-surface-2/40 p-3">
                    {c.result === "pass" ? <CheckCircle2 className="size-4 text-verified" /> : c.result === "fail" ? <CircleX className="size-4 text-critical" /> : <Clock className="size-4 text-warning" />}
                    <div className="flex-1 text-xs">
                      <div className="flex items-center gap-2 text-sm font-medium">{fmt.label(c.test_type)} <Badge color={RESULT_COLOR[c.result]}>{c.result}</Badge></div>
                      <div className="text-ink-2">{c.target} · {c.algorithm} · {fmt.date(c.executed_at)}</div>
                      <div className="mt-1 text-ink-3">{c.details}</div>
                      <div className="mt-1 text-[10px] uppercase tracking-wider text-warning">{c.source === "simulated_demo" ? "Simulated demonstration result — not a real test" : fmt.label(c.source)}</div>
                    </div>
                  </div>
                ))}
                {!data.compatibility_tests.length ? <Empty title="No compatibility tests recorded" /> : null}
              </div>
            </Section>
            <Section title="Signed attestations" description="Privacy-preserving: only disclosed claims are visible to your organisation">
              <div className="space-y-2">
                {data.attestations.map((a) => <AttestationCard key={a.id} a={a} />)}
                {!data.attestations.length ? <Empty title="No attestations">Suppliers can sign scoped attestations with ML-DSA-65 from the supplier portal.</Empty> : null}
              </div>
            </Section>
          </div>
        </TabsContent>
      </Tabs>

      <div className="mt-8 flex justify-end"><Button variant="ghost" onClick={remove} className="text-critical"><Trash2 /> Delete supplier</Button></div>

      <EvidenceUploadDialog open={uploadOpen} onOpenChange={setUploadOpen} supplierId={s.id} onDone={reload} />
      <InviteDialog open={inviteOpen} onOpenChange={setInviteOpen} supplier={s} />
      <EditDialog open={editOpen} onOpenChange={setEditOpen} supplier={s} onDone={reload} />
    </div>
  );
}

function Metric({ label, value, sub, color }: { label: string; value: React.ReactNode; sub: string; color: string }) {
  return (
    <div className="rounded-xl border border-line bg-bg/40 p-3">
      <div className="text-[10px] uppercase tracking-wider text-ink-3">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular" style={{ color }}>{value}</div>
      <div className="text-[11px] text-ink-2">{sub}</div>
    </div>
  );
}

function DepLink({ d }: { d: Dep }) {
  const content = (
    <div className="mb-1 rounded bg-surface-2/40 px-2 py-1">
      <div className="truncate">{d.name}</div>
      <div className="text-[10px] text-ink-3">{fmt.label(d.relationship_type)} · strength {d.strength}{d.redundant ? " · redundant" : ""}</div>
    </div>
  );
  return d.supplier_id ? <Link href={`/suppliers/${d.supplier_id}`} className="block hover:text-cyan">{content}</Link> : content;
}

function AttestationCard({ a }: { a: Passport["attestations"][number] }) {
  const [res, setRes] = React.useState<{ valid: boolean; signature_valid: boolean; claims_verified: Record<string, boolean>; expired: boolean; revoked: boolean; note: string; key_fingerprint: string } | null>(null);
  const [busy, setBusy] = React.useState(false);
  const check = async () => {
    setBusy(true);
    try {
      setRes(await api.post(`/api/attestations/${a.id}/verify`));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="rounded-lg border border-line bg-surface-2/40 p-3 text-xs">
      <div className="flex items-center justify-between">
        <div className="text-sm font-medium">{a.scope}</div>
        <Badge color="#22D3EE">{a.algorithm}</Badge>
      </div>
      <div className="mt-1 text-ink-3">Issued {fmt.date(a.issued_at)} · expires {fmt.date(a.expires_at)}{a.revoked ? " · REVOKED" : ""} · {a.undisclosed_count} claim(s) undisclosed</div>
      <div className="mt-2 grid grid-cols-2 gap-x-3">
        {Object.entries(a.disclosed_claims).map(([k, v]) => <Kv key={k} k={fmt.label(k)} v={String(v)} mono />)}
      </div>
      <div className="mt-2 flex items-center gap-2">
        <Button size="sm" variant="cyan" onClick={check} disabled={busy}>{busy ? "Verifying…" : "Verify ML-DSA signature"}</Button>
        {res ? <Badge color={res.valid ? "#22C55E" : "#EF4444"}>{res.valid ? "Valid" : "Invalid"} · sig {res.signature_valid ? "ok" : "bad"}{res.expired ? " · expired" : ""}{res.revoked ? " · revoked" : ""}</Badge> : null}
      </div>
      {res ? <p className="mt-1 text-[10px] text-ink-3">{res.note} Key {res.key_fingerprint.slice(0, 16)}…</p> : null}
    </div>
  );
}

function InviteDialog({ open, onOpenChange, supplier }: { open: boolean; onOpenChange: (o: boolean) => void; supplier: SupplierRow }) {
  const [email, setEmail] = React.useState(supplier.contact_email);
  const [link, setLink] = React.useState<string | null>(null);
  const [note, setNote] = React.useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const r = await api.post<{ accept_path: string; delivery: string }>(`/api/suppliers/${supplier.id}/invite`, { email });
      setLink(`${window.location.origin}${r.accept_path}`);
      setNote(r.delivery);
      toast.success("Scoped invitation created");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) setLink(null); }}>
      <DialogContent title={`Invite ${supplier.name}`} description="Creates a single-use, 14-day invitation scoped to this supplier only. The supplier will see only its own records.">
        {link ? (
          <div className="space-y-3 text-sm">
            <p className="text-xs text-ink-2">{note}</p>
            <div className="break-all rounded-lg border border-cyan/30 bg-cyan/5 p-3 font-mono text-xs">{link}</div>
            <Button onClick={() => { navigator.clipboard.writeText(link); toast.success("Copied"); }}>Copy link</Button>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <Field label="Supplier contact email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <div className="flex justify-end"><Button type="submit"><UserPlus /> Create invitation</Button></div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function EditDialog({ open, onOpenChange, supplier, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; supplier: SupplierRow; onDone: () => void }) {
  const [f, setF] = React.useState({ tier: supplier.tier, criticality: supplier.criticality, data_lifetime_years: supplier.data_lifetime_years, migration_years_estimate: supplier.migration_years_estimate, migration_target_date: supplier.migration_target_date ?? "", contact_email: supplier.contact_email });
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.patch(`/api/suppliers/${supplier.id}`, { ...f, migration_target_date: f.migration_target_date || null, contact_email: f.contact_email || null });
      toast.success("Supplier updated — scores recalculated");
      onOpenChange(false);
      onDone();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={`Edit ${supplier.name}`}>
        <form onSubmit={submit} className="grid grid-cols-2 gap-4">
          <Field label="Tier"><Select className="w-full" value={f.tier} onChange={(e) => setF({ ...f, tier: +e.target.value })}>{[1, 2, 3, 4, 5, 6].map((t) => <option key={t} value={t}>{t}</option>)}</Select></Field>
          <Field label="Criticality"><Select className="w-full" value={f.criticality} onChange={(e) => setF({ ...f, criticality: +e.target.value })}>{[1, 2, 3, 4, 5].map((t) => <option key={t} value={t}>{t}</option>)}</Select></Field>
          <Field label="Confidentiality lifetime (y)"><Input type="number" min={0} max={100} step={0.5} value={f.data_lifetime_years} onChange={(e) => setF({ ...f, data_lifetime_years: +e.target.value })} /></Field>
          <Field label="Migration time (y)"><Input type="number" min={0} max={20} step={0.5} value={f.migration_years_estimate} onChange={(e) => setF({ ...f, migration_years_estimate: +e.target.value })} /></Field>
          <Field label="PQC milestone"><Input type="date" value={f.migration_target_date} onChange={(e) => setF({ ...f, migration_target_date: e.target.value })} /></Field>
          <Field label="Contact email"><Input type="email" value={f.contact_email} onChange={(e) => setF({ ...f, contact_email: e.target.value })} /></Field>
          <div className="col-span-2 flex justify-end"><Button type="submit">Save</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ScanCard({ supplierId, targets, onDone }: { supplierId: number; targets: string[]; onDone: () => void }) {
  const [list, setList] = React.useState(targets.join(", "));
  const [target, setTarget] = React.useState(targets[0] ?? "");
  const [busy, setBusy] = React.useState(false);
  const save = async () => {
    try {
      await api.patch(`/api/suppliers/${supplierId}`, { authorised_scan_targets: list.split(",").map((x) => x.trim()).filter(Boolean) });
      toast.success("Authorised scan list updated (audited)");
      onDone();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed");
    }
  };
  const run = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ executed: boolean; error?: string; result?: { tls_version: string; cipher: string } }>(`/api/suppliers/${supplierId}/scan`, { target, port: 443 });
      if (r.executed) toast.success(`Real TLS probe: ${r.result?.tls_version} ${r.result?.cipher}`);
      else toast.error(r.error ?? "Probe failed");
      onDone();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Scan refused");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Section title="Authorised discovery" description="Real TLS probes run only against hosts on this list (with recorded authorisation)">
      <Field label="Authorised targets (comma separated)"><Input value={list} onChange={(e) => setList(e.target.value)} placeholder="e.g. login.supplier.example" /></Field>
      <div className="mt-2 flex gap-2"><Button size="sm" variant="secondary" onClick={save}>Save list</Button></div>
      <div className="mt-3 flex gap-2">
        <Input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="host to probe" />
        <Button size="sm" onClick={run} disabled={busy || !target}><Radar /> Probe</Button>
      </div>
      <p className="mt-2 text-[10px] text-ink-3">Hosts not on the list are refused and the attempt is audit-logged.</p>
    </Section>
  );
}
