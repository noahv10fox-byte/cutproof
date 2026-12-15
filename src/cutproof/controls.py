"""What each remediation control removes from the graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .models import Control

if TYPE_CHECKING:  # pragma: no cover
    from .graph import Graph


# type -> ((parameter, allowed node kinds), ...)
CONTROL_TYPES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "disable_account": (("account", ("account",)),),
    "remove_membership": (("account", ("account",)), ("group", ("group",))),
    "remove_nested_group": (("member", ("group",)), ("parent", ("group",))),
    "remove_reach": (("account", ("account",)), ("host", ("host",))),
    "segment_host": (("host", ("host",)),),
    "remove_local_admin": (("account", ("account",)), ("host", ("host",))),
    "rotate_local_admin": (("host", ("host",)),),
    "remove_share_access": (("principal", ("account", "group")), ("share", ("share",))),
}

CONTROL_NOTES = {
    "disable_account": "Removes every outgoing edge of the account.",
    "remove_membership": "Removes one account -> group membership.",
    "remove_nested_group": "Removes one group -> group nesting.",
    "remove_reach": "Removes network reachability from an account to a host.",
    "segment_host": "Removes reachability and local-admin use of the host.",
    "remove_local_admin": "Removes one local-admin assignment (and derived share access).",
    "rotate_local_admin": "LAPS-style rotation: removes every reused local-admin login to the host.",
    "remove_share_access": "Removes one principal's ACL entry on a share.",
}


def expand_control(control: Control, graph: Graph) -> tuple[str, ...]:
    """Return the sorted edge ids this control removes, including derived edges."""
    if not control.enabled:
        return ()

    p = control.params
    t = control.type
    edges = graph.edges.values()
    seeds: set[str] = set()

    if t == "disable_account":
        account = p["account"]
        seeds = {e.id for e in edges if e.src == account}
    elif t == "remove_membership":
        account, group = p["account"], p["group"]
        seeds = {
            e.id for e in edges if e.type == "member_of" and e.src == account and e.dst == group
        }
    elif t == "remove_nested_group":
        member, parent = p["member"], p["parent"]
        seeds = {
            e.id for e in edges if e.type == "nested_group" and e.src == member and e.dst == parent
        }
    elif t == "remove_reach":
        account, host = p["account"], p["host"]
        seeds = {
            e.id for e in edges if e.type == "can_reach_host" and e.src == account and e.dst == host
        }
    elif t == "segment_host":
        host = p["host"]
        seeds = {
            e.id for e in edges if e.dst == host and e.type in ("can_reach_host", "local_admin_on")
        }
    elif t == "remove_local_admin":
        account, host = p["account"], p["host"]
        seeds = {
            e.id for e in edges if e.type == "local_admin_on" and e.src == account and e.dst == host
        }
    elif t == "rotate_local_admin":
        host = p["host"]
        seeds = {e.id for e in edges if e.type == "local_admin_on" and e.dst == host}
    elif t == "remove_share_access":
        principal, share = p["principal"], p["share"]
        seeds = {
            e.id
            for e in edges
            if e.type == "can_access_share" and e.src == principal and e.dst == share
        }

    return _close_over_derived(seeds, graph)


def _close_over_derived(seed: set[str], graph: Graph) -> tuple[str, ...]:
    """Remove edges that exist only because a removed base edge exists."""
    removed = set(seed)
    changed = bool(removed)
    while changed:
        changed = False
        for edge in graph.edges.values():
            if edge.id in removed:
                continue
            if edge.provenance & removed:
                removed.add(edge.id)
                changed = True
    return tuple(sorted(removed))


@dataclass(frozen=True)
class ControlIndex:
    """Control -> removed edges, and edge -> controls that remove it."""

    by_control: dict[str, tuple[str, ...]]
    by_edge: dict[str, tuple[str, ...]]

    def controls_for(self, edge_id: str) -> tuple[str, ...]:
        return self.by_edge.get(edge_id, ())


def is_valid_control(control: Control, graph: Graph) -> bool:
    """Return whether ``control`` references existing nodes with a sane cost."""
    if control.type not in CONTROL_TYPES:
        return False
    if control.cost < 0:
        return False
    node_kinds = getattr(graph.feed, "node_kinds", {})
    for param, allowed_kinds in CONTROL_TYPES[control.type]:
        if param not in control.params:
            return False
        node = control.params[param]
        kind = node_kinds.get(node)
        if kind is None or kind not in allowed_kinds:
            return False
    return True


def invalid_controls(graph: Graph, controls: tuple[Control, ...]) -> list[str]:
    """Return sorted ids of controls that cannot be applied to this graph."""
    return sorted(control.id for control in controls if not is_valid_control(control, graph))


def build_control_index(graph: Graph, controls: tuple[Control, ...]) -> ControlIndex:
    by_control: dict[str, tuple[str, ...]] = {}
    reverse: dict[str, list[str]] = {}
    for control in controls:
        removes = expand_control(control, graph)
        by_control[control.id] = removes
        for edge_id in removes:
            reverse.setdefault(edge_id, []).append(control.id)
    by_edge = {edge_id: tuple(sorted(ids)) for edge_id, ids in reverse.items()}
    return ControlIndex(by_control=by_control, by_edge=by_edge)


# Node-level helpers re-exported for convenience.
def isolated_nodes(graph):
    from .graph import isolated_nodes as _isolated_nodes

    return _isolated_nodes(graph)


def node_choke_points(graph, starts, targets=None, top=None):
    from .graph import node_choke_points as _node_choke_points

    return _node_choke_points(graph, starts, targets, top=top)


def edge_choke_points(graph, starts, targets=None, top=None):
    from .graph import edge_choke_points as _edge_choke_points

    return _edge_choke_points(graph, starts, targets, top=top)


orphan_nodes = isolated_nodes
unused_nodes = isolated_nodes
choke_points = node_choke_points
chokepoint_nodes = node_choke_points
chokepoint_edges = edge_choke_points
