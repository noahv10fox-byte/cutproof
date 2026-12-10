"""Build the exact abstract cut instance from a feed.

This module deliberately does not import the solver. The verifier uses the
same instance builder, so both sides agree on paths, dependencies, required
controls, risk costs and scaling without sharing search code.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

from .controls import ControlIndex, build_control_index
from .feed import Feed, default_starts, default_targets
from .fingerprint import instance_fingerprint
from .graph import Graph, build_graph
from .models import Control, Path
from .paths import PathSet, enumerate_paths

METRICS = ("cost", "risk")


@dataclass
class CutInstance:
    feed: Feed
    graph: Graph
    paths: PathSet
    catalog: tuple[Control, ...]
    index: ControlIndex
    closable: tuple[Path, ...]
    blind: tuple[tuple[Path, tuple[str, ...]], ...]
    required: tuple[Control, ...]
    required_cost: int
    solver_paths: tuple[Path, ...]
    solver_ids: tuple[str, ...]
    solver_costs: tuple[int, ...]  # scaled integers, exact
    solver_masks: tuple[int, ...]
    requirements: tuple[tuple[int, ...], ...]
    pre_selected: tuple[int, ...]
    real_count: int
    scale: int
    metric: str
    path_risk: dict[int, Fraction]
    accepted_risk: dict[int, Fraction]
    settings: dict
    fingerprint: str

    @property
    def scope_incomplete(self) -> bool:
        return not self.paths.enumeration_complete


def build_instance(
    feed: Feed,
    starts: Sequence[str] | None = None,
    targets: Sequence[str] | None = None,
    *,
    max_paths: int = 2000,
    max_depth: int = 12,
    budget_nodes: int = 200_000,
    time_limit: float | None = 10.0,
    deadline: float | None = None,
    exclude: Sequence[str] = (),
    require: Sequence[str] = (),
    metric: str = "cost",
) -> CutInstance:
    if metric not in METRICS:
        raise ValueError(f"metric must be one of {', '.join(METRICS)}")
    if time_limit is not None and time_limit <= 0:
        raise ValueError("time_limit must be > 0")

    start_list = sorted(dict.fromkeys(starts if starts is not None else default_starts(feed)))
    target_list = sorted(dict.fromkeys(targets if targets is not None else default_targets(feed)))
    if not start_list:
        raise ValueError("no start identities")
    if not target_list:
        raise ValueError(
            "no targets: pass --targets or mark high-privilege groups or sensitive shares"
        )

    excluded = tuple(dict.fromkeys(exclude))
    requested = tuple(dict.fromkeys(require))
    conflict = set(excluded) & set(requested)
    if conflict:
        raise ValueError(
            "controls cannot be both required and excluded: " + ", ".join(sorted(conflict))
        )
    known = {control.id: control for control in feed.controls}
    for control_id in [*excluded, *requested]:
        control = known.get(control_id)
        if control is None:
            raise ValueError(f"unknown control: {control_id!r}")
        if not control.enabled:
            raise ValueError(f"control is disabled: {control_id!r}")

    graph = build_graph(feed)
    remaining = None
    if deadline is not None:
        remaining = max(0.001, deadline - time.monotonic())
    elif time_limit is not None:
        remaining = time_limit
    pathset = enumerate_paths(
        graph,
        start_list,
        target_list,
        max_paths=max_paths,
        max_depth=max_depth,
        time_limit=remaining,
    )

    catalog = tuple(
        control for control in feed.controls if control.enabled and control.id not in set(excluded)
    )
    catalog_by_id = {control.id: control for control in catalog}
    for control in catalog:
        for dependency in control.requires:
            if dependency not in catalog_by_id:
                raise ValueError(
                    f"control {control.id!r} requires unavailable control "
                    f"{dependency!r} (disabled or excluded)"
                )

    # A required control implies its whole dependency closure. Pay once.
    required_ids: list[str] = []
    stack = [control_id for control_id in requested]
    while stack:
        control_id = stack.pop()
        if control_id in required_ids:
            continue
        control = catalog_by_id.get(control_id)
        if control is None:
            raise ValueError(
                f"required control {control_id!r} is unavailable (disabled or excluded)"
            )
        required_ids.append(control_id)
        stack.extend(control.requires)
    required_set = set(required_ids)
    required_controls = tuple(control for control in catalog if control.id in required_set)
    required_cost = sum(control.cost for control in required_controls)

    index = build_control_index(graph, catalog)
    closable: list[Path] = []
    blind: list[tuple[Path, tuple[str, ...]]] = []
    for path in pathset.paths:
        uncuttable = tuple(edge_id for edge_id in path.edges if not index.by_edge.get(edge_id))
        if uncuttable:
            blind.append((path, uncuttable))
        else:
            closable.append(path)

    required_removed: set[str] = set()
    for control in required_controls:
        required_removed.update(index.by_control.get(control.id, ()))

    solver_paths: list[Path] = []
    for path in closable:
        # A path is cut when at least one of its edges is removed. Keep it
        # only when required controls leave every edge in place.
        if all(edge_id not in required_removed for edge_id in path.edges):
            solver_paths.append(path)

    position = {control.id: pos for pos, control in enumerate(catalog)}
    real_masks = [0] * len(catalog)
    for path_index, path in enumerate(solver_paths):
        bit = 1 << path_index
        for edge_id in path.edges:
            for control_id in index.by_edge.get(edge_id, ()):
                real_masks[position[control_id]] |= bit

    path_risk: dict[int, Fraction] = {}
    if metric == "risk":
        if feed.risk is None:
            raise ValueError(
                "[RISK_MODEL] --metric risk needs a top-level 'risk' object "
                "with start_probability and impact"
            )
        for path_index, path in enumerate(solver_paths):
            path_risk[path_index] = feed.risk.path_risk(path)

    denominators = [value.denominator for value in path_risk.values()]
    scale = 1
    for denominator in denominators:
        scale = math.lcm(scale, denominator)
    if metric == "cost":
        scale = 1

    solver_ids = [control.id for control in catalog]
    solver_costs = [control.cost * scale for control in catalog]
    dummies: list[int] = []
    accepted_risk: dict[int, Fraction] = {}
    for path_index, risk in sorted(path_risk.items()):
        dummy_index = len(solver_ids)
        dummy_id = f"__accepted_path_{path_index}__"
        if dummy_id in position:
            raise ValueError(f"control id {dummy_id!r} is reserved for risk accounting")
        solver_ids.append(dummy_id)
        solver_costs.append(risk.numerator * (scale // risk.denominator))
        dummies.append(1 << path_index)
        accepted_risk[dummy_index] = risk

    solver_masks = (*real_masks, *dummies)
    requirements = tuple(
        tuple(position[dependency] for dependency in control.requires) for control in catalog
    ) + tuple(() for _ in dummies)
    pre_selected = tuple(position[control.id] for control in required_controls)

    settings = {
        "starts": start_list,
        "targets": target_list,
        "max_paths": max_paths,
        "max_depth": max_depth,
        "budget_nodes": budget_nodes,
        "time_limit": time_limit if time_limit is not None else None,
        "exclude": sorted(excluded),
        "require": sorted(required_ids),
        "metric": metric,
    }
    fingerprint = instance_fingerprint(
        graph,
        index,
        catalog,
        settings,
        risk=feed.risk,
        metric=metric,
    )

    return CutInstance(
        feed=feed,
        graph=graph,
        paths=pathset,
        catalog=catalog,
        index=index,
        closable=tuple(closable),
        blind=tuple(blind),
        required=required_controls,
        required_cost=required_cost,
        solver_paths=tuple(solver_paths),
        solver_ids=tuple(solver_ids),
        solver_costs=tuple(solver_costs),
        solver_masks=solver_masks,
        requirements=requirements,
        pre_selected=pre_selected,
        real_count=len(catalog),
        scale=scale,
        metric=metric,
        path_risk=path_risk,
        accepted_risk=accepted_risk,
        settings=settings,
        fingerprint=fingerprint,
    )
