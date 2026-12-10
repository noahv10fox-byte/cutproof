"""Enumerate simple attack paths, with explicit caps."""

from __future__ import annotations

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

    def __len__(self) -> int:
        return len(self.paths)


def enumerate_paths(
    graph: Graph,
    starts: Sequence[str],
    targets: Sequence[str],
    *,
    max_paths: int = 2000,
    max_depth: int = 12,
) -> PathSet:
    """Return every simple path from any start to any target.

    A path stops at the first target it reaches. The caps are hard stops:
    when either is hit, the corresponding flag is set and the result says so.
    """
    if max_paths < 1:
        raise ValueError("max_paths must be >= 1")
    if max_paths > MAX_PATHS_LIMIT:
        raise ValueError(f"max_paths must be <= {MAX_PATHS_LIMIT}")
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    if max_depth > MAX_DEPTH_LIMIT:
        raise ValueError(f"max_depth must be <= {MAX_DEPTH_LIMIT}")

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

    found: dict[tuple[str, ...], Path] = {}
    truncated = False
    depth_limited = False

    def walk(
        node: str,
        visited: set[str],
        node_path: tuple[str, ...],
        edge_path: tuple[str, ...],
    ) -> None:
        nonlocal truncated, depth_limited
        if truncated:
            return
        if node in target_set and edge_path:
            key = edge_path
            if key not in found:
                found[key] = Path(node_path, key)
            if len(found) >= max_paths:
                truncated = True
            return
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
            if truncated:
                return

    for start in start_list:
        walk(start, {start}, (start,), ())
        if truncated:
            break

    ordered = sorted(found.values(), key=lambda path: (len(path.edges), path.edges))
    return PathSet(paths=ordered, truncated=truncated, depth_limited=depth_limited)
