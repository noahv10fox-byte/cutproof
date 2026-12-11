"""Enumerate simple attack paths, with explicit caps."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Sequence

from .graph import Graph
from .models import Path

# Hard limits keep an untrusted feed from turning enumeration into a resource
# problem. They are deliberately higher than the CLI defaults.
MAX_PATHS_LIMIT = 20_000
MAX_DEPTH_LIMIT = 64


@dataclass
class PathSet:
    paths: list[Path]
    truncated: bool = False
    depth_limited: bool = False
    timed_out: bool = False
    dominated: int = 0

    def __len__(self) -> int:
        return len(self.paths)

    @property
    def enumeration_complete(self) -> bool:
        return not self.truncated and not self.depth_limited and not self.timed_out


def enumerate_paths(
    graph: Graph,
    starts: Sequence[str],
    targets: Sequence[str],
    *,
    max_paths: int = 2000,
    max_depth: int = 12,
    time_limit: float | None = None,
    dominance: bool = False,
) -> PathSet:
    """Return every simple path from any start to any target.

    A path stops at the first target it reaches. The caps are hard stops:
    when a cap is hit, the corresponding flag is set and the result says so.
    A wall-clock limit also stops the walk and sets ``timed_out``.
    """
    if max_paths < 1:
        raise ValueError("max_paths must be >= 1")
    if max_paths > MAX_PATHS_LIMIT:
        raise ValueError(f"max_paths must be <= {MAX_PATHS_LIMIT}")
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    if max_depth > MAX_DEPTH_LIMIT:
        raise ValueError(f"max_depth must be <= {MAX_DEPTH_LIMIT}")
    if time_limit is not None and time_limit <= 0:
        raise ValueError("time_limit must be > 0")

    known = graph.feed.node_kinds
    unknown = [node for node in [*starts, *targets] if node not in known]
    if unknown:
        raise ValueError(f"unknown node id(s): {', '.join(sorted(set(unknown)))}")
    start_list = sorted(dict.fromkeys(starts))
    target_set = set(targets)
    if not start_list:
        raise ValueError("no start nodes")
    if not target_set:
        raise ValueError("no target nodes")

    deadline = None if time_limit is None else time.monotonic() + time_limit
    found: dict[tuple[str, ...], Path] = {}
    # Dominance pruning: keep minimal edge-sets per target. A path whose edge
    # set is a strict superset of an already found path to the same target is
    # redundant (any cut that blocks the smaller path also blocks it).
    minimal_by_target: dict[str, list[frozenset[str]]] = {}
    truncated = False
    depth_limited = False
    timed_out = False
    dominated = 0

    def _is_dominated(target: str, edge_set: frozenset[str]) -> bool:
        for known in minimal_by_target.get(target, ()):
            if known.issubset(edge_set):
                return True
        return False

    def _add_minimal(target: str, edge_set: frozenset[str]) -> None:
        bucket = minimal_by_target.setdefault(target, [])
        # drop existing supersets of the new path
        bucket[:] = [k for k in bucket if not edge_set.issubset(k)]
        bucket.append(edge_set)

    def walk(
        node: str,
        visited: set[str],
        node_path: tuple[str, ...],
        edge_path: tuple[str, ...],
    ) -> None:
        nonlocal truncated, depth_limited, timed_out, dominated
        if truncated or timed_out:
            return
        if deadline is not None and time.monotonic() > deadline:
            timed_out = True
            return
        edge_set = frozenset(edge_path)
        # prune dominated partial path early
        for target in target_set:
            if target != node and minimal_by_target.get(target):
                pass
        if node in target_set and edge_path:
            if dominance and len(found) < 5000 and _is_dominated(node, edge_set):
                dominated += 1
                return
            if dominance and len(found) < 5000:
                _add_minimal(node, edge_set)
            key = edge_path
            if key not in found:
                found[key] = Path(node_path, key)
            if len(found) >= max_paths:
                truncated = True
            return
        # if this partial path already dominates no known target but is itself
        # dominated by a known complete path to any target, we cannot safely
        # prune it (it may reach a different target). Only prune when target reached.
        if len(edge_path) >= max_depth:
            if node not in target_set:
                for edge_id in graph.out_adj.get(node, ()):
                    if graph.edges[edge_id].dst not in visited:
                        depth_limited = True
                        break
            return
        for edge_id in graph.out_adj.get(node, ()):
            nxt = graph.edges[edge_id].dst
            if nxt in visited:
                continue
            walk(
                nxt,
                visited | {nxt},
                node_path + (nxt,),
                edge_path + (edge_id,),
            )
            if truncated or timed_out:
                return

    for start in start_list:
        walk(start, {start}, (start,), ())
        if truncated or timed_out:
            break

    ordered = sorted(found.values(), key=lambda path: (len(path.edges), path.edges))
    return PathSet(
        paths=ordered,
        truncated=truncated,
        depth_limited=depth_limited,
        timed_out=timed_out,
        dominated=dominated,
    )
