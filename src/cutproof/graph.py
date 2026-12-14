"""Build the directed graph from a validated feed."""

from __future__ import annotations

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
