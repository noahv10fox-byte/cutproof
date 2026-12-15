"""cutproof — exact minimum-cost cuts over attack-path graphs.

Exports are lazy so that ``cutproof.certify`` can be imported without loading
the solver. Verification is meant to be runnable from a small, independent
surface that does not share search code with the planner.
"""

from __future__ import annotations

from typing import Any

__version__ = "0.29.0"

__all__ = [
    "ControlIndex",
    "Feed",
    "FeedError",
    "Graph",
    "InstanceResult",
    "PathSet",
    "Run",
    "VerifyReport",
    "__version__",
    "build_control_index",
    "build_graph",
    "choke_points",
    "chokepoint_edges",
    "chokepoint_nodes",
    "default_starts",
    "default_targets",
    "edge_choke_points",
    "enumerate_paths",
    "expand_control",
    "instance_fingerprint",
    "invalid_controls",
    "isolated_nodes",
    "load_feed",
    "node_choke_points",
    "orphan_nodes",
    "parse_feed",
    "solve_feed",
    "solve_instance",
    "unused_nodes",
    "verify_plan",
]

_EXPORTS = {
    "ControlIndex": (".controls", "ControlIndex"),
    "Feed": (".feed", "Feed"),
    "FeedError": (".feed", "FeedError"),
    "Graph": (".graph", "Graph"),
    "InstanceResult": (".solver", "InstanceResult"),
    "PathSet": (".paths", "PathSet"),
    "Run": (".solver", "Run"),
    "VerifyReport": (".certify", "VerifyReport"),
    "build_control_index": (".controls", "build_control_index"),
    "build_graph": (".graph", "build_graph"),
    "default_starts": (".feed", "default_starts"),
    "default_targets": (".feed", "default_targets"),
    "enumerate_paths": (".paths", "enumerate_paths"),
    "expand_control": (".controls", "expand_control"),
    "invalid_controls": (".controls", "invalid_controls"),
    "isolated_nodes": (".graph", "isolated_nodes"),
    "node_choke_points": (".graph", "node_choke_points"),
    "edge_choke_points": (".graph", "edge_choke_points"),
    "choke_points": (".graph", "choke_points"),
    "chokepoint_nodes": (".graph", "chokepoint_nodes"),
    "chokepoint_edges": (".graph", "chokepoint_edges"),
    "orphan_nodes": (".graph", "orphan_nodes"),
    "unused_nodes": (".graph", "unused_nodes"),
    "instance_fingerprint": (".fingerprint", "instance_fingerprint"),
    "load_feed": (".feed", "load_feed"),
    "parse_feed": (".feed", "parse_feed"),
    "solve_feed": (".solver", "solve_feed"),
    "solve_instance": (".solver", "solve_instance"),
    "verify_plan": (".certify", "verify_plan"),
}


def __getattr__(name: str) -> Any:
    try:
        module_name, attribute = _EXPORTS[name]
    except KeyError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc
    from importlib import import_module

    module = import_module(module_name, __name__)
    value = getattr(module, attribute)
    globals()[name] = value
    return value
