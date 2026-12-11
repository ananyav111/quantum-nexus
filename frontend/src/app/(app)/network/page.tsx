"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Background, Controls, Handle, MarkerType, MiniMap, Panel, Position, ReactFlow, ReactFlowProvider, useReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import { Building2, BrainCircuit, CircleDot, Cloud, CreditCard, Database, Fingerprint, KeyRound, Layers, LoaderCircle, Package, RotateCcw, Search, Server, Target, Waypoints, X, Zap } from "lucide-react";
import { api, useApi } from "@/lib/api";
import type { AiAnswer, PropagationNode } from "@/lib/types";
import { STATUS_META, cn, fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/input";
import { Sheet } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { AiStructuredAnswer } from "@/components/ai-structured-answer";
import { CritDots, ErrorState, Kv, Loading, PageHeader, RiskBadge, StatusBadge, TierBadge, ConfidenceBadge } from "@/components/qn";

interface GNode {
  id: number; name: string; entity_type: string; criticality: number; supplier_id: number | null; tier: number | null;
  risk_score: number | null; risk_category: string | null; status: string | null; confidence_level: string | null; blast_score: number | null;
  open_vulnerable: number | null; shared: boolean; shared_consumers: number; spof: boolean; key: boolean;
}
interface GEdge { id: number; source: number; target: number; relationship_type: string; strength: number; redundant: boolean }
interface GraphResp { nodes: GNode[]; edges: GEdge[]; shared_count: number; spof_count: number; is_demo: boolean }
interface Blast {
  entity: { id: number; name: string; entity_type: string; supplier_id: number | null };
  score: number; raw: number; exposure: number; structural_factor: number;
  downstream: { id: number; name: string; entity_type: string; criticality: number; strength: number; contribution: number }[];
  upstream: { id: number; name: string; entity_type: string; hops: number }[];
  affected_services: { id: number; name: string; criticality: number }[];
  affected_applications: { id: number; name: string; criticality: number }[];
  affected_suppliers: { id: number; name: string }[];
  spof_for: { id: number; name: string }[];
  critical_paths: { nodes: { id: number; name: string }[]; strength: number }[];
  risk_score: number | null; model: string; saturation_k: number;
}

const COL: Record<string, number> = { t4: 0, t3: 1, t2: 2, t1: 3, infrastructure: 4, application: 5, business_service: 6, organisation: 7 };
const COL_LABEL = ["Tier 4+", "Tier 3", "Tier 2", "Tier 1 suppliers", "Infrastructure", "Applications", "Business services", "Organisation"];
const TYPE_ICON: Record<string, React.ElementType> = {
  cloud_provider: Cloud, identity_provider: Fingerprint, certificate_authority: KeyRound, payment_gateway: CreditCard, data_centre: Database,
  software_vendor: Package, supplier: Building2, application: Layers, business_service: Target, infrastructure: Server, organisation: Building2,
};

function nodeColor(n: GNode): string {
  if (n.supplier_id === null) return "#3B82F6";
  if (n.status === "verified_ready") return "#22C55E";
  if (n.status === "not_yet_assessed" || n.confidence_level === "unknown") return "#64748B";
  if (n.risk_category === "critical" || n.status === "high_risk_dependency") return "#EF4444";
  if (n.risk_category === "high" || n.status === "evidence_incomplete" || n.status === "reassessment_required") return "#F59E0B";
  return "#3B82F6";
}

function colOf(n: GNode): number {
  if (n.supplier_id !== null) return COL[`t${Math.min(n.tier ?? 1, 4)}`];
  return COL[n.entity_type] ?? 5;
}

type QNData = { n: GNode; color: string; state: "normal" | "dim" | "focus" | "down" | "up" | "match" };

function QNode({ data }: NodeProps<Node<QNData>>) {
  const { n, color, state } = data;
  const Icon = TYPE_ICON[n.entity_type] ?? CircleDot;
  const isSupplier = n.supplier_id !== null;
  return (
    <div
      className={cn(
        "relative w-[210px] rounded-xl border bg-surface/95 px-3 py-2 shadow-lg transition-all",
        state === "dim" && "opacity-20",
        state === "focus" && "ring-2 ring-cyan shadow-[0_0_30px_rgba(34,211,238,0.45)]",
        state === "down" && "ring-2 ring-critical/80 shadow-[0_0_24px_rgba(239,68,68,0.35)]",
        state === "up" && "ring-2 ring-primary/80",
        state === "match" && "ring-2 ring-warning"
      )}
      style={{ borderColor: `${color}88` }}
    >
      <Handle type="target" position={Position.Left} className="!size-1.5 !border-0 !bg-line" />
      <div className="flex items-center gap-2">
        <div className="grid size-7 shrink-0 place-items-center rounded-lg" style={{ backgroundColor: `${color}22`, color }}>
          <Icon className="size-3.5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[12px] font-semibold leading-tight text-ink">{n.name}</div>
          <div className="truncate text-[10px] text-ink-3">
            {isSupplier ? `T${n.tier} · ${n.risk_score?.toFixed(0)} risk · ${n.open_vulnerable ?? 0} open` : `${fmt.label(n.entity_type)} · crit ${n.criticality}`}
          </div>
        </div>
      </div>
      {n.shared || n.spof || state === "down" ? (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {n.shared ? <span className="rounded bg-primary/20 px-1 text-[9px] text-blue-300">shared ×{n.shared_consumers}</span> : null}
          {n.spof ? <span className="rounded bg-critical/20 px-1 text-[9px] text-red-300">SPOF</span> : null}
          {state === "down" ? <span className="rounded bg-critical/20 px-1 text-[9px] text-red-300">in blast radius</span> : null}
        </div>
      ) : null}
      <Handle type="source" position={Position.Right} className="!size-1.5 !border-0 !bg-line" />
    </div>
  );
}

function HeaderNode({ data }: NodeProps<Node<{ label: string }>>) {
  return <div className="pointer-events-none w-[210px] border-b border-line pb-1 text-[10px] font-semibold uppercase tracking-[0.2em] text-ink-3">{data.label}</div>;
}

const nodeTypes = { qn: QNode, header: HeaderNode };

function NetworkInner() {
  const sp = useSearchParams();
  const { data, error, loading, reload } = useApi<GraphResp>("/api/network");
  const rf = useReactFlow();
  const [scope, setScope] = React.useState<"key" | "all">("key");
  const [viewMode, setViewMode] = React.useState<"technical" | "executive">("technical");
  const [tiers, setTiers] = React.useState<number[]>([1, 2, 3, 4]);
  const [riskF, setRiskF] = React.useState("");
  const [statusF, setStatusF] = React.useState("");
  const [entityTypeF, setEntityTypeF] = React.useState("");
  const [search, setSearch] = React.useState("");
  const [nlQuery, setNlQuery] = React.useState("");
  const [nlBusy, setNlBusy] = React.useState(false);
  const [nlAnswer, setNlAnswer] = React.useState<AiAnswer | null>(null);
  const [selected, setSelected] = React.useState<GNode | null>(null);
  const [blast, setBlast] = React.useState<Blast | null>(null);
  const [propNode, setPropNode] = React.useState<PropagationNode | null>(null);
  const [blastMode, setBlastMode] = React.useState(true);
  const [showInternal, setShowInternal] = React.useState(true);
  const [drawer, setDrawer] = React.useState(false);
  const [layoutKey, setLayoutKey] = React.useState(0);
  const focusParam = sp.get("focus");

  const visible = React.useMemo(() => {
    if (!data) return [] as GNode[];
    return data.nodes.filter((n) => {
      if (viewMode === "executive" && n.entity_type === "infrastructure") return false;
      if (entityTypeF && (entityTypeF === "supplier" ? n.supplier_id === null : n.entity_type !== entityTypeF)) return false;
      if (n.supplier_id === null) return showInternal;
      if ((scope === "key" || viewMode === "executive") && !n.key && !(blast && blast.entity.id === n.id)) return false;
      if (!tiers.includes(Math.min(n.tier ?? 1, 4))) return false;
      if (riskF && n.risk_category !== riskF) return false;
      if (statusF && n.status !== statusF) return false;
      return true;
    });
  }, [data, scope, viewMode, tiers, riskF, statusF, entityTypeF, showInternal, blast]);

  const downSet = React.useMemo(() => new Set(blast && blastMode ? blast.downstream.map((d) => d.id) : []), [blast, blastMode]);
  const upSet = React.useMemo(() => new Set(blast && blastMode ? blast.upstream.map((d) => d.id) : []), [blast, blastMode]);
  const matches = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return q.length >= 2 ? new Set(visible.filter((n) => n.name.toLowerCase().includes(q)).map((n) => n.id)) : new Set<number>();
  }, [search, visible]);

  const { nodes, edges } = React.useMemo(() => {
    const byCol: Record<number, GNode[]> = {};
    for (const n of visible) (byCol[colOf(n)] ??= []).push(n);
    const pos: Record<number, { x: number; y: number }> = {};
    const MAXROWS = 13;
    const headers: { label: string; x: number }[] = [];
    let x = 0;
    const tallest = Math.min(MAXROWS, Math.max(1, ...Object.values(byCol).map((c) => c.length)));
    for (let c = 0; c <= 7; c++) {
      const list = byCol[c];
      if (!list?.length) continue;
      list.sort((a, b) => (b.risk_score ?? b.criticality * 10) - (a.risk_score ?? a.criticality * 10));
      const sub = Math.ceil(list.length / MAXROWS);
      const perCol = Math.ceil(list.length / sub);
      headers.push({ label: COL_LABEL[c], x });
      for (let k = 0; k < sub; k++) {
        const chunk = list.slice(k * perCol, (k + 1) * perCol);
        const offset = ((tallest - chunk.length) * 74) / 2;
        chunk.forEach((n, i) => (pos[n.id] = { x: x + k * 240, y: 60 + offset + i * 74 }));
      }
      x += sub * 240 + 70;
    }
    const ids = new Set(visible.map((n) => n.id));
    const focusId = blast?.entity.id ?? selected?.id;
    const headerNodes: Node[] = headers.map((h, i) => ({ id: `h${i}`, type: "header", position: { x: h.x, y: 0 }, data: { label: h.label }, draggable: false, selectable: false }));
    const nodes: Node<QNData>[] = visible.map((n) => {
      let state: QNData["state"] = "normal";
      if (blast && blastMode) state = n.id === blast.entity.id ? "focus" : downSet.has(n.id) ? "down" : upSet.has(n.id) ? "up" : "dim";
      else if (focusId === n.id) state = "focus";
      if (matches.size) state = matches.has(n.id) ? "match" : state === "normal" ? "dim" : state;
      return { id: String(n.id), type: "qn", position: pos[n.id], data: { n, color: nodeColor(n), state } };
    });
    const pathIds = new Set([...(blast?.critical_paths ?? []).flatMap((p) => p.nodes.map((x) => x.id))]);
    const edges: Edge[] = (data?.edges ?? [])
      .filter((e) => ids.has(e.source) && ids.has(e.target))
      .map((e) => {
        const inBlast = blast && blastMode && (e.source === blast.entity.id || downSet.has(e.source)) && downSet.has(e.target);
        const inUp = blast && blastMode && (upSet.has(e.source) && (upSet.has(e.target) || e.target === blast.entity.id));
        const onPath = blast && blastMode && pathIds.has(e.source) && pathIds.has(e.target);
        const dim = blast && blastMode && !inBlast && !inUp;
        return {
          id: String(e.id),
          source: String(e.source),
          target: String(e.target),
          animated: !!onPath,
          label: inBlast && e.source === blast?.entity.id ? fmt.label(e.relationship_type) : undefined,
          labelStyle: { fill: "#94A3B8", fontSize: 10 },
          labelBgStyle: { fill: "#101827" },
          style: {
            stroke: onPath ? "#EF4444" : inBlast ? "#F87171" : inUp ? "#3B82F6" : "#2F4260",
            strokeWidth: onPath ? 2.5 : inBlast || inUp ? 1.6 : 1,
            strokeDasharray: e.redundant ? "4 4" : undefined,
            opacity: dim ? 0.08 : 0.9,
          },
          markerEnd: { type: MarkerType.ArrowClosed, width: 12, height: 12, color: inBlast ? "#F87171" : "#2F4260" },
        } as Edge;
      });
    return { nodes: [...headerNodes, ...nodes] as Node[], edges };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible, data, blast, blastMode, downSet, upSet, matches, selected, layoutKey]);

  const openNode = React.useCallback(async (n: GNode) => {
    setSelected(n);
    setDrawer(true);
    setPropNode(null);
    try {
      const [b, p] = await Promise.all([
        api.get<Blast>(`/api/network/blast/${n.id}`),
        api.get<{ nodes: PropagationNode[] }>(`/api/predictive/propagation?focus_node_id=${n.id}`).catch(() => ({ nodes: [] })),
      ]);
      setBlast(b);
      setPropNode(p.nodes.find((x) => x.node_id === n.id) ?? null);
    } catch {
      setBlast(null);
    }
  }, []);

  const askNetworkAi = async (promptText?: string) => {
    const q = (promptText ?? nlQuery).trim();
    if (!q) return;
    if (promptText) setNlQuery(promptText);
    setNlBusy(true);
    try {
      const ans = await api.post<AiAnswer>("/api/ai/ask", { question: q, mode: viewMode === "executive" ? "executive" : "analyst" });
      setNlAnswer(ans);
    } catch {
      setNlAnswer(null);
    } finally {
      setNlBusy(false);
    }
  };

  React.useEffect(() => {
    if (focusParam && data && !selected) {
      const n = data.nodes.find((x) => String(x.id) === focusParam);
      // Deep-link from Passport/Analyst: open the node once graph data has loaded.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (n) openNode(n);
    }
  }, [focusParam, data, selected, openNode]);

  React.useEffect(() => {
    const t = setTimeout(() => rf.fitView({ padding: 0.1, duration: 400 }), 60);
    return () => clearTimeout(t);
  }, [visible.length, layoutKey, rf]);

  React.useEffect(() => {
    if (!blast || !blastMode) return;
    const ids = [blast.entity.id, ...blast.downstream.map((d) => d.id), ...blast.upstream.slice(0, 6).map((u) => u.id)].filter((i) => visible.some((n) => n.id === i));
    const t = setTimeout(() => rf.fitView({ nodes: ids.map((i) => ({ id: String(i) })), padding: 0.12, duration: 600, maxZoom: 1.2 }), 120);
    return () => clearTimeout(t);
  }, [blast, blastMode, rf, visible]);

  const centerOn = (id: number) => {
    const n = nodes.find((x) => x.id === String(id));
    if (n) rf.setCenter(n.position.x + 105, n.position.y + 25, { zoom: 1.1, duration: 500 });
  };

  if (loading && !data) return <Loading label="Building ecosystem digital twin" />;
  if (error || !data) return <ErrorState error={error ?? "No graph"} retry={reload} />;

  const suppliersVisible = visible.filter((n) => n.supplier_id !== null).length;
  return (
    <div>
      <PageHeader
        kicker="Network view"
        challenge="04"
        title="Supplier ecosystem digital twin"
        description="Every supplier, sub-supplier, application and business service — with blast-radius, shared-dependency and single-point-of-failure intelligence. Click any node."
        actions={
          <div className="flex items-center gap-1 rounded-xl border border-line bg-surface/80 p-1">
            <button
              type="button"
              onClick={() => setViewMode("executive")}
              className={cn("rounded-lg px-3 py-1.5 text-xs font-medium", viewMode === "executive" ? "bg-cyan/15 text-cyan border border-cyan/40" : "text-ink-2 hover:text-ink")}
            >
              Executive View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("technical")}
              className={cn("rounded-lg px-3 py-1.5 text-xs font-medium", viewMode === "technical" ? "bg-cyan/15 text-cyan border border-cyan/40" : "text-ink-2 hover:text-ink")}
            >
              Technical View
            </button>
          </div>
        }
      />
      <div className="mb-3 space-y-2 rounded-xl border border-line bg-surface/70 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-3" />
            <Input className="pl-9" placeholder="Highlight node name…" value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && matches.size) centerOn([...matches][0]); }} aria-label="Search nodes" />
          </div>
          <Select value={scope} onChange={(e) => setScope(e.target.value as "key" | "all")} aria-label="Scope">
            <option value="key">Key ecosystem (critical suppliers &amp; concentration points)</option>
            <option value="all">All suppliers</option>
          </Select>
          <Select value={entityTypeF} onChange={(e) => setEntityTypeF(e.target.value)} aria-label="Entity type filter">
            <option value="">All node types</option>
            <option value="supplier">Suppliers only</option>
            <option value="application">Applications</option>
            <option value="business_service">Business services</option>
          </Select>
          <div className="flex items-center gap-1 rounded-lg border border-line px-2 py-1">
            {[1, 2, 3, 4].map((t) => (
              <button key={t} onClick={() => setTiers((p) => (p.includes(t) ? p.filter((x) => x !== t) : [...p, t]))} className={cn("rounded px-2 py-1 font-mono text-[11px]", tiers.includes(t) ? "bg-primary/30 text-ink" : "text-ink-3")}>
                T{t}{t === 4 ? "+" : ""}
              </button>
            ))}
          </div>
          <Select value={riskF} onChange={(e) => setRiskF(e.target.value)} aria-label="Risk filter"><option value="">All risk</option>{["critical", "high", "medium", "low"].map((r) => <option key={r} value={r}>{fmt.label(r)}</option>)}</Select>
          <Select value={statusF} onChange={(e) => setStatusF(e.target.value)} aria-label="Readiness filter"><option value="">All readiness</option>{Object.entries(STATUS_META).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select>
          <label className="flex items-center gap-2 text-xs text-ink-2"><Switch checked={blastMode} onCheckedChange={setBlastMode} /> Blast radius</label>
          <label className="flex items-center gap-2 text-xs text-ink-2"><Switch checked={showInternal} onCheckedChange={setShowInternal} /> Internal services</label>
          <Button variant="ghost" size="sm" onClick={() => { setBlast(null); setSelected(null); setSearch(""); setEntityTypeF(""); setRiskF(""); setStatusF(""); setLayoutKey((k) => k + 1); }}><RotateCcw /> Reset</Button>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-line-soft pt-2">
          <div className="relative min-w-[240px] flex-1">
            <BrainCircuit className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-cyan" />
            <Input
              className="pl-9 text-xs"
              placeholder="Ask AI about this graph (e.g. 'Which supplier has the largest dependency impact?' or 'Which suppliers have unknown posture?')"
              value={nlQuery}
              onChange={(e) => setNlQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") askNetworkAi(); }}
            />
          </div>
          <Button size="sm" variant="cyan" onClick={() => askNetworkAi()} disabled={nlBusy || !nlQuery.trim()}>
            {nlBusy ? <LoaderCircle className="animate-spin" /> : <BrainCircuit />} Ask Graph AI
          </Button>
          <button type="button" onClick={() => askNetworkAi("Which supplier creates the largest dependency risk?")} className="rounded-full border border-line px-2.5 py-1 text-[11px] text-ink-2 hover:border-cyan/50 hover:text-cyan">Largest dependency risk</button>
          <button type="button" onClick={() => askNetworkAi("Which suppliers have not been verified yet?")} className="rounded-full border border-line px-2.5 py-1 text-[11px] text-ink-2 hover:border-cyan/50 hover:text-cyan">Unknown posture</button>
        </div>

        {nlAnswer ? (
          <div className="relative rounded-xl border border-cyan/30 bg-bg/85 p-3">
            <button type="button" onClick={() => setNlAnswer(null)} aria-label="Close AI query" className="absolute right-2.5 top-2.5 rounded p-1 text-ink-3 hover:bg-surface-2 hover:text-ink">
              <X className="size-3.5" />
            </button>
            <AiStructuredAnswer
              answer={nlAnswer.answer}
              mode={nlAnswer.mode}
              provider={nlAnswer.provider}
              model={nlAnswer.model}
              usedFallback={nlAnswer.used_fallback}
              fallbackReason={nlAnswer.fallback_reason}
              facts={nlAnswer.facts}
              assumptions={nlAnswer.assumptions}
              predictions={nlAnswer.predictions}
              recommendations={nlAnswer.recommendations}
              missingInfo={nlAnswer.missing_info}
              citations={nlAnswer.citations}
              references={nlAnswer.references}
              notice={nlAnswer.notice}
            />
          </div>
        ) : null}
      </div>

      <div className="relative h-[calc(100vh-260px)] min-h-[560px] overflow-hidden rounded-2xl border border-line bg-surface/40 grid-bg">
        <ReactFlow
          key={layoutKey}
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodeClick={(_, node) => { if (node.type === "qn") openNode((node.data as QNData).n); }}
          onPaneClick={() => { if (!drawer) { setBlast(null); setSelected(null); } }}
          fitView
          minZoom={0.1}
          maxZoom={2}
          nodesDraggable
          onlyRenderVisibleElements
          proOptions={{ hideAttribution: false }}
        >
          <Background gap={28} color="#1d2a3d" />
          <Controls showInteractive={false} position="bottom-left" />
          <MiniMap pannable zoomable nodeColor={(n) => (n.type === "qn" ? (n.data as QNData).color : "transparent")} maskColor="rgba(8,13,24,0.7)" position="bottom-right" />
          <Panel position="top-left">
            <div className="rounded-xl border border-line bg-surface/95 p-3 text-[11px] shadow-xl">
              <div className="mb-2 font-semibold uppercase tracking-wider text-ink-3">Legend</div>
              {[
                ["#EF4444", "Critical exposure"],
                ["#F59E0B", "Warning / incomplete evidence"],
                ["#22C55E", "Verified readiness"],
                ["#3B82F6", "Ordinary / internal dependency"],
                ["#64748B", "Unknown (not assessed)"],
              ].map(([c, l]) => (
                <div key={l} className="flex items-center gap-2 py-0.5 text-ink-2"><span className="size-2.5 rounded-sm" style={{ backgroundColor: c }} />{l}</div>
              ))}
              <div className="mt-1.5 flex items-center gap-2 text-ink-2"><span className="w-5 border-t border-dashed border-ink-3" /> redundant path</div>
              <div className="flex items-center gap-2 text-ink-2"><span className="w-5 border-t-2 border-critical" /> critical path</div>
              <div className="mt-2 border-t border-line pt-2 text-ink-3">
                {suppliersVisible} suppliers shown · {data.shared_count} shared · {data.spof_count} SPOF
              </div>
            </div>
          </Panel>

          {blast && blastMode ? (
            <Panel position="top-right">
              <div className="w-72 rounded-xl border border-critical/40 bg-surface/95 p-3 text-xs shadow-xl">
                <div className="flex items-center gap-2 font-semibold"><Zap className="size-3.5 text-critical" /> Blast radius — {blast.entity.name}</div>
                <div className="mt-2 flex items-end gap-2"><span className="text-3xl font-semibold text-critical">{blast.score.toFixed(0)}</span><span className="pb-1 text-ink-3">/100</span></div>
                <div className="mt-1 text-ink-2">{blast.affected_services.length} business services · {blast.affected_applications.length} applications · {blast.affected_suppliers.length} downstream suppliers · {blast.upstream.length} upstream</div>
                <Button size="sm" variant="ghost" className="mt-2" onClick={() => setDrawer(true)}>Details</Button>
              </div>
            </Panel>
          ) : null}
        </ReactFlow>
      </div>

      <Sheet open={drawer} onOpenChange={setDrawer} title={selected?.name ?? ""} description={selected ? `${fmt.label(selected.entity_type)}${selected.tier ? ` · Tier ${selected.tier}` : ""}` : undefined} width="max-w-md">
        {selected ? (
          <div className="space-y-5 text-sm">
            {selected.supplier_id ? (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  {selected.status ? <StatusBadge status={selected.status} /> : null}
                  {selected.risk_category ? <RiskBadge category={selected.risk_category} score={selected.risk_score ?? 0} /> : null}
                  {selected.confidence_level ? <ConfidenceBadge level={selected.confidence_level} /> : null}
                  <TierBadge tier={selected.tier} />
                </div>
                <Link href={`/suppliers/${selected.supplier_id}`}><Button className="w-full"><Fingerprint /> Open Quantum Passport</Button></Link>
              </div>
            ) : (
              <div className="flex items-center gap-2 text-xs text-ink-2">Criticality <CritDots value={selected.criticality} /></div>
            )}
            {blast ? (
              <>
                {propNode ? (
                  <div className="rounded-xl border border-purple-500/35 bg-purple-500/10 p-3 text-xs">
                    <div className="mb-1.5 font-semibold uppercase tracking-wider text-purple-200">Direct vs Propagated Risk</div>
                    <div className="grid grid-cols-3 gap-2 font-mono">
                      <div><div className="text-[10px] text-ink-3">Direct</div><div className="text-sm font-semibold">{propNode.direct_risk}</div></div>
                      <div><div className="text-[10px] text-ink-3">Indirect</div><div className="text-sm font-semibold text-purple-300">{propNode.indirect_risk}</div></div>
                      <div><div className="text-[10px] text-ink-3">Combined</div><div className="text-sm font-semibold text-cyan">{propNode.combined_risk}</div></div>
                    </div>
                  </div>
                ) : null}
                <div className="rounded-xl border border-line p-3">
                  <Kv k="Blast radius score" v={`${blast.score} / 100`} mono />
                  <Kv k="Exposure factor" v={blast.exposure.toFixed(2)} mono />
                  <Kv k="Structural reach" v={blast.structural_factor.toFixed(2)} mono />
                  <p className="mt-2 text-[10px] text-ink-3">{blast.model} k = {blast.saturation_k}</p>
                </div>
                <div>
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-ink-3">Affected business services ({blast.affected_services.length})</div>
                  <div className="flex flex-wrap gap-1.5">{blast.affected_services.map((s) => <button key={s.id} onClick={() => centerOn(s.id)}><Badge color={s.criticality >= 5 ? "#EF4444" : "#F59E0B"}>{s.name}</Badge></button>)}</div>
                </div>
                <div>
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-ink-3">Affected applications ({blast.affected_applications.length})</div>
                  <div className="flex flex-wrap gap-1.5">{blast.affected_applications.map((s) => <button key={s.id} onClick={() => centerOn(s.id)}><Badge color="#3B82F6">{s.name}</Badge></button>)}</div>
                </div>
                {blast.affected_suppliers.length ? (
                  <div>
                    <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-ink-3">Downstream suppliers / organisations</div>
                    <div className="text-xs text-ink-2">{blast.affected_suppliers.map((s) => s.name).join(", ")}</div>
                  </div>
                ) : null}
                {blast.spof_for.length ? (
                  <div className="rounded-lg border border-critical/30 bg-critical/5 p-3 text-xs"><b className="text-critical">Single point of failure</b> — no redundant provider for: {blast.spof_for.map((s) => s.name).join(", ")}</div>
                ) : null}
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-3"><Waypoints className="size-3.5" /> Critical dependency paths</div>
                  <div className="space-y-1.5">
                    {blast.critical_paths.map((p, i) => (
                      <div key={i} className="rounded-lg bg-surface-2/60 p-2 text-[11px]">
                        {p.nodes.map((x) => x.name).join(" → ")}
                        <span className="ml-1 font-mono text-ink-3">(strength {p.strength})</span>
                      </div>
                    ))}
                    {!blast.critical_paths.length ? <span className="text-xs text-ink-3">No path to a criticality ≥4 business service.</span> : null}
                  </div>
                </div>
                <div>
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-ink-3">Upstream dependencies ({blast.upstream.length})</div>
                  <div className="text-xs text-ink-2">{blast.upstream.slice(0, 20).map((u) => `${u.name} (${u.hops} hop${u.hops > 1 ? "s" : ""})`).join(", ") || "None mapped"}</div>
                </div>
              </>
            ) : <Loading label="Tracing dependencies" />}
          </div>
        ) : null}
      </Sheet>
    </div>
  );
}

export default function NetworkPage() {
  return (
    <ReactFlowProvider>
      <NetworkInner />
    </ReactFlowProvider>
  );
}
