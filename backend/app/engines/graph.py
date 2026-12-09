"""Ecosystem graph analytics: traversal, blast radius, shared dependencies, single points of failure.

Edges point from provider (upstream) to consumer (downstream).

Blast radius (proposed, configurable model — not an industry standard):
    raw = sum over reachable downstream nodes v of  (criticality_v / 5) x path_strength(n->v) x exposure_n
    score = 100 x (1 - exp(-raw / k))   (saturating, k = blast_config.saturation, default 5)
where path_strength is the maximum product of edge strengths along any path and exposure_n is
the share of the supplier's known assets that are open quantum-vulnerable (unknown inventory
counts as 0.7 — absence of evidence is not evidence of safety).
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field

from .model import EdgeSnap, NodeSnap, Snapshot


class Graph:
    def __init__(self, nodes: dict[int, NodeSnap], edges: list[EdgeSnap]):
        self.nodes = nodes
        self.edges = edges
        self.out: dict[int, list[EdgeSnap]] = defaultdict(list)
        self.inc: dict[int, list[EdgeSnap]] = defaultdict(list)
        for e in edges:
            if e.source in nodes and e.target in nodes:
                self.out[e.source].append(e)
                self.inc[e.target].append(e)

    # -- traversal --------------------------------------------------------
    def best_strengths(self, start: int, max_depth: int = 8, min_strength: float = 0.0, skip: set[int] | None = None) -> dict[int, float]:
        """Max-product path strength from start to each reachable downstream node (Dijkstra on -log)."""
        best: dict[int, float] = {start: 1.0}
        depth: dict[int, int] = {start: 0}
        heap = [(-1.0, start)]
        skip = skip or set()
        while heap:
            neg, u = heapq.heappop(heap)
            st = -neg
            if st < best.get(u, 0) - 1e-12:
                continue
            if depth[u] >= max_depth:
                continue
            for e in self.out.get(u, []):
                if e.target in skip:
                    continue
                ns = st * e.strength
                if ns < min_strength:
                    continue
                if ns > best.get(e.target, 0) + 1e-12:
                    best[e.target] = ns
                    depth[e.target] = depth[u] + 1
                    heapq.heappush(heap, (-ns, e.target))
        best.pop(start, None)
        return best

    def upstream(self, start: int, max_depth: int = 8) -> dict[int, int]:
        seen = {start: 0}
        q = deque([start])
        while q:
            u = q.popleft()
            if seen[u] >= max_depth:
                continue
            for e in self.inc.get(u, []):
                if e.source not in seen:
                    seen[e.source] = seen[u] + 1
                    q.append(e.source)
        seen.pop(start)
        return seen

    def downstream(self, start: int, max_depth: int = 8, non_redundant_only: bool = False) -> dict[int, int]:
        seen = {start: 0}
        q = deque([start])
        while q:
            u = q.popleft()
            if seen[u] >= max_depth:
                continue
            for e in self.out.get(u, []):
                if non_redundant_only and e.redundant:
                    continue
                if e.target not in seen:
                    seen[e.target] = seen[u] + 1
                    q.append(e.target)
        seen.pop(start)
        return seen

    def paths_to(self, start: int, targets: set[int], max_depth: int = 6, limit: int = 6) -> list[tuple[list[int], float]]:
        results: list[tuple[list[int], float]] = []

        def dfs(u: int, path: list[int], strength: float):
            if len(results) > 200:
                return
            if u in targets and len(path) > 1:
                results.append((list(path), strength))
            if len(path) > max_depth:
                return
            for e in self.out.get(u, []):
                if e.target in path:
                    continue
                path.append(e.target)
                dfs(e.target, path, strength * e.strength)
                path.pop()

        dfs(start, [start], 1.0)
        results.sort(key=lambda r: (-r[1], len(r[0])))
        return results[:limit]


@dataclass
class BlastResult:
    node_id: int
    raw: float
    score: float
    structural_raw: float
    structural_factor: float
    exposure: float
    affected_nodes: list[dict] = field(default_factory=list)
    affected_services: list[int] = field(default_factory=list)
    affected_applications: list[int] = field(default_factory=list)
    affected_suppliers: list[int] = field(default_factory=list)
    spof_for: list[int] = field(default_factory=list)
    concentration: int = 0


def saturate(raw: float, k: float) -> float:
    return 1 - math.exp(-raw / k) if k > 0 else 0.0


def blast_radius(g: Graph, node_id: int, exposure: float, cfg: dict, skip: set[int] | None = None) -> BlastResult:
    count_types = set(cfg.get("count_entity_types", ["application", "business_service"]))
    k = float(cfg.get("saturation", 5.0))
    reach = g.best_strengths(node_id, max_depth=cfg.get("max_depth", 8), min_strength=cfg.get("min_path_strength", 0.05), skip=skip)
    raw_struct = 0.0
    affected = []
    services, apps, sups = [], [], []
    for nid, st in sorted(reach.items(), key=lambda kv: -kv[1]):
        n = g.nodes[nid]
        contribution = 0.0
        if n.entity_type in count_types:
            contribution = (n.criticality / 5) * st
            raw_struct += contribution
        if n.entity_type == "business_service":
            services.append(nid)
        elif n.entity_type == "application":
            apps.append(nid)
        elif n.supplier_id is not None:
            sups.append(nid)
        affected.append({"node_id": nid, "strength": round(st, 3), "contribution": round(contribution * exposure, 3)})
    raw = raw_struct * exposure
    spof = [
        nid
        for nid in g.downstream(node_id, max_depth=cfg.get("max_depth", 8), non_redundant_only=True)
        if g.nodes[nid].entity_type in ("business_service", "application") and g.nodes[nid].criticality >= 4
    ]
    concentration = len({e.target for e in g.out.get(node_id, []) if g.nodes[e.target].supplier_id is not None or g.nodes[e.target].entity_type == "application"})
    return BlastResult(
        node_id=node_id,
        raw=round(raw, 3),
        score=round(100 * saturate(raw, k), 1),
        structural_raw=round(raw_struct, 3),
        structural_factor=round(saturate(raw_struct, k), 3),
        exposure=round(exposure, 3),
        affected_nodes=affected,
        affected_services=services,
        affected_applications=apps,
        affected_suppliers=sups,
        spof_for=spof,
        concentration=concentration,
    )


def infer_tiers(g: Graph, org_node_ids: set[int]) -> dict[int, int]:
    """Tier = number of supplier hops to the organisation's own applications/services.

    Tier 1 suppliers provide directly to an internal application/service/infrastructure node.
    """
    internal = {nid for nid, n in g.nodes.items() if n.supplier_id is None}
    tiers: dict[int, int] = {}
    q = deque()
    for nid, n in g.nodes.items():
        if n.supplier_id is None:
            continue
        if any(e.target in internal for e in g.out.get(nid, [])):
            tiers[nid] = 1
            q.append(nid)
    while q:
        u = q.popleft()
        for e in g.inc.get(u, []):
            src = e.source
            if g.nodes[src].supplier_id is not None and src not in tiers:
                tiers[src] = tiers[u] + 1
                q.append(src)
    return tiers


def shared_dependencies(g: Graph) -> list[dict]:
    """Supplier nodes feeding two or more distinct suppliers/applications (concentration risk)."""
    out = []
    for nid, n in g.nodes.items():
        if n.supplier_id is None:
            continue
        consumers = {e.target for e in g.out.get(nid, [])}
        consumer_suppliers = [c for c in consumers if g.nodes[c].supplier_id is not None]
        if len(consumers) >= 2 and (len(consumer_suppliers) >= 2 or len(consumers) >= 3):
            out.append({"node_id": nid, "consumers": sorted(consumers), "supplier_consumers": len(consumer_suppliers)})
    out.sort(key=lambda d: -len(d["consumers"]))
    return out


def build_graph(snap: Snapshot, exclude_unavailable: bool = False) -> Graph:
    if not exclude_unavailable:
        return Graph(snap.nodes, snap.edges)
    unavailable = {s.entity_id for s in snap.suppliers.values() if not s.available and s.entity_id}
    nodes = {k: v for k, v in snap.nodes.items() if k not in unavailable}
    return Graph(nodes, [e for e in snap.edges if e.source in nodes and e.target in nodes])
