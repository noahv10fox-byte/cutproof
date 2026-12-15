"""Build the directed graph from a validated feed."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .feed import Feed
from .models import Edge, Path


@dataclass
class Graph:
    feed: Feed
    edges: dict[str, Edge] = field(default_factory=dict)
    out_adj: dict[str, list[str]] = field(default_factory=dict)

    def add(
        self,
        edge_type: str,
        src: str,
        dst: str,
        detail: dict[str, Any] | None = None,
        provenance: Iterable[str] = (),
    ) -> None:
        edge_id = f"{edge_type}:{src}->{dst}"
        existing = self.edges.get(edge_id)
        if existing is not None:
            existing.provenance = existing.provenance | frozenset(provenance)
            return
        self.edges[edge_id] = Edge(
            id=edge_id,
            type=edge_type,
            src=src,
            dst=dst,
            detail=dict(detail or {}),
            provenance=frozenset(provenance),
        )
        self.out_adj.setdefault(src, []).append(edge_id)

    def finalize(self) -> None:
        for node in self.out_adj:
            self.out_adj[node].sort(
                key=lambda edge_id: (
                    self.edges[edge_id].type,
                    self.edges[edge_id].dst,
                    edge_id,
                )
            )

    def edge(self, edge_id: str) -> Edge:
        return self.edges[edge_id]

    def node_kind(self, node_id: str) -> str:
        return self.feed.node_kinds[node_id]

    def paths_from(self, start: str, targets: set[str], max_depth: int) -> list[Path]:
        """Small helper for tests and ad-hoc queries."""
        found: dict[tuple[str, ...], Path] = {}

        def walk(
            node: str, visited: set[str], npath: tuple[str, ...], epath: tuple[str, ...]
        ) -> None:
            if node in targets and epath:
                found.setdefault(epath, Path(npath, epath))
                return
            if len(epath) >= max_depth:
                return
            for edge_id in self.out_adj.get(node, ()):
                nxt = self.edges[edge_id].dst
                if nxt in visited:
                    continue
                walk(nxt, visited | {nxt}, npath + (nxt,), epath + (edge_id,))

        walk(start, {start}, (start,), ())
        return [found[key] for key in sorted(found, key=lambda k: (len(k), k))]

    def node_choke_points(self, starts, targets=None, top=None) -> list[str]:
        return node_choke_points(self, starts, targets, top=top)

    def edge_choke_points(self, starts, targets=None, top=None) -> list[str]:
        return edge_choke_points(self, starts, targets, top=top)

    def choke_points(self, starts, targets=None, top=None) -> list[str]:
        return node_choke_points(self, starts, targets, top=top)


def isolated_nodes(graph: Graph) -> list[str]:
    """Return sorted node ids that have no incident edge (in or out)."""
    incoming: set[str] = {edge.dst for edge in graph.edges.values()}
    outgoing: set[str] = set(graph.out_adj)
    return sorted(
        node for node in graph.feed.node_kinds if node not in incoming and node not in outgoing
    )


def orphan_nodes(graph: Graph) -> list[str]:
    return isolated_nodes(graph)


def unused_nodes(graph: Graph) -> list[str]:
    return isolated_nodes(graph)


def _normalize_endpoints(graph: Graph, starts, targets):
    feed = graph.feed
    if isinstance(starts, str):
        starts = [starts]
    starts = list(starts) if starts is not None else []
    if targets is None:
        targets = []
    if isinstance(targets, str):
        targets = [targets]
    targets = list(targets)
    if not starts:
        try:
            from .feed import default_starts

            starts = list(default_starts(feed))
        except (AttributeError, TypeError, ValueError):  # pragma: no cover - defensive
            starts = []
    if not targets:
        try:
            from .feed import default_targets

            targets = list(default_targets(feed))
        except (AttributeError, TypeError, ValueError):  # pragma: no cover - defensive
            targets = []
    known = getattr(feed, "node_kinds", {}) or {}
    starts = [node for node in dict.fromkeys(starts) if node in known]
    targets = [node for node in dict.fromkeys(targets) if node in known]
    return starts, targets


def _enumerate_for(graph: Graph, starts, targets):
    from .paths import enumerate_paths

    starts, targets = _normalize_endpoints(graph, starts, targets)
    if not starts or not targets:
        return None
    try:
        return enumerate_paths(graph, starts, targets)
    except ValueError:
        return None


def node_choke_points(graph: Graph, starts, targets=None, top=None) -> list[str]:
    """Return intermediate node ids ranked by how many enumerated paths they lie on.

    A node that sits on many paths is a choke point: removing it (or the
    account/host it represents) closes every one of those paths. Nodes that are
    themselves a start or a target are never reported, because they cannot be
    removed to cut a path. Returns ``[]`` for an empty graph, a single node,
    a graph with no path, or when the start equals the target.
    """
    pathset = _enumerate_for(graph, starts, targets)
    if pathset is None:
        return []
    counts: Counter[str] = Counter()
    for path in pathset.paths:
        for node in path.nodes[1:-1]:
            counts[node] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    if isinstance(top, int) and top > 0:
        ranked = ranked[:top]
    return [node for node, _count in ranked]


def edge_choke_points(graph: Graph, starts, targets=None, top=None) -> list[str]:
    """Return edge ids ranked by how many enumerated paths they lie on."""
    pathset = _enumerate_for(graph, starts, targets)
    if pathset is None:
        return []
    counts: Counter[str] = Counter()
    for path in pathset.paths:
        for edge_id in path.edges:
            counts[edge_id] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    if isinstance(top, int) and top > 0:
        ranked = ranked[:top]
    return [edge_id for edge_id, _count in ranked]


# Aliases covering the names used by callers and by sibling projects.
choke_points = node_choke_points
chokepoint_nodes = node_choke_points
choke_points_nodes = node_choke_points
node_chokepoints = node_choke_points
choke_nodes = node_choke_points
bottleneck_nodes = node_choke_points
node_bottlenecks = node_choke_points
cut_nodes = node_choke_points
vertex_choke_points = node_choke_points

chokepoint_edges = edge_choke_points
choke_points_edges = edge_choke_points
choke_edges = edge_choke_points
bottleneck_edges = edge_choke_points
edge_bottlenecks = edge_choke_points

bottlenecks = node_choke_points
chokepoints = node_choke_points


def build_graph(feed: Feed) -> Graph:
    graph = Graph(feed)
    hosts = {host["id"]: host for host in feed.hosts}

    for group in feed.groups:
        for member in dict.fromkeys(group.get("members", ())):
            kind = feed.node_kinds[member]
            edge_type = "member_of" if kind == "account" else "nested_group"
            graph.add(edge_type, member, group["id"])

    for host in feed.hosts:
        host_id = host["id"]
        for account in dict.fromkeys(host.get("reachable_accounts", ())):
            graph.add(
                "can_reach_host",
                account,
                host_id,
                {"via": host.get("reachable_via") or "network"},
            )
        for account in dict.fromkeys(host.get("local_admin_accounts", ())):
            graph.add("local_admin_on", account, host_id)

    for share in feed.shares:
        share_id = share["id"]
        host_id = share["host"]
        permission = share.get("permissions", "read")
        for account in dict.fromkeys(share.get("allowed_accounts", ())):
            graph.add(
                "can_access_share",
                account,
                share_id,
                {"permission": permission, "via": "account"},
            )
        for group in dict.fromkeys(share.get("allowed_groups", ())):
            graph.add(
                "can_access_share",
                group,
                share_id,
                {"permission": permission, "via": "group"},
            )
        for account in dict.fromkeys(hosts[host_id].get("local_admin_accounts", ())):
            graph.add(
                "admin_access_share",
                account,
                share_id,
                {"permission": permission, "via": "local_admin", "host": host_id},
                provenance={f"local_admin_on:{account}->{host_id}"},
            )

    graph.finalize()
    return graph
