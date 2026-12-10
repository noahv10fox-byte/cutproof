"""Exact minimum-cost cut over enumerated attack paths.

The instance is a weighted set-cover / minimum hitting-set problem:

    min   sum(cost[c] * x[c])
    s.t.  for every path p: sum(x[c] for c hitting p) >= 1

We solve it with reduction rules and branch and bound. Every node gets a
lower bound from a feasible dual solution:

    max   sum(y[p])
    s.t.  for every control c: sum(y[p] for p hit by c) <= cost[c]

Any feasible dual is a valid lower bound; if it equals the incumbent cost,
the incumbent is proven optimal. Costs and dual values use exact rationals.

Controls can be excluded from the catalog or required in every solution. A
required control is paid up front and the paths it cuts are removed before
the solver runs.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Sequence

from .controls import ControlIndex, build_control_index
from .feed import Feed, default_starts, default_targets
from .fingerprint import instance_fingerprint
from .graph import Graph, build_graph
from .models import Control, Path
from .paths import PathSet, enumerate_paths


def _popcount(value: int) -> int:
    try:
        return value.bit_count()
    except AttributeError:  # pragma: no cover - Python 3.9
        return bin(value).count("1")


@dataclass(frozen=True)
class InstanceResult:
    status: str  # optimal | budget_exhausted | infeasible
    optimal: bool
    proof: str  # bound | search | none
    chosen: tuple[int, ...]
    forced: tuple[int, ...]
    dominated: tuple[int, ...]
    irrelevant: tuple[int, ...]
    total_cost: int
    lower_bound: Fraction
    nodes: int
    elapsed: float
    dual_y: dict[int, Fraction] = field(default_factory=dict)
    dual_load: dict[int, Fraction] = field(default_factory=dict)
    missing: tuple[int, ...] = ()


class _BudgetExceeded(Exception):
    pass


def solve_instance(
    control_ids: Sequence[str],
    costs: Sequence[int],
    coverage: Sequence[int],
    path_count: int,
    *,
    budget_nodes: int = 200_000,
    time_limit: float = 10.0,
) -> InstanceResult:
    """Solve an abstract instance where bit p of coverage[c] means "c hits p"."""
    if not (len(control_ids) == len(costs) == len(coverage)):
        raise ValueError("control_ids, costs and coverage must have the same length")
    if len(set(control_ids)) != len(control_ids):
        raise ValueError("control ids must be unique")
    if path_count < 0:
        raise ValueError("path_count must be >= 0")
    if any(
        isinstance(cost, bool) or not isinstance(cost, int) or cost < 0
        for cost in costs
    ):
        raise ValueError("costs must be non-negative integers")
    if budget_nodes < 1:
        raise ValueError("budget_nodes must be >= 1")
    if time_limit <= 0:
        raise ValueError("time_limit must be > 0")

    started = time.monotonic()
    n = len(control_ids)
    universe = (1 << path_count) - 1
    cov = [mask & universe for mask in coverage]
    active = {control for control in range(n) if cov[control]}
    path_controls = tuple(
        tuple(control for control in range(n) if cov[control] >> path & 1)
        for path in range(path_count)
    )
    missing = tuple(path for path in range(path_count) if not path_controls[path])
    if missing:
        return InstanceResult(
            status="infeasible",
            optimal=False,
            proof="none",
            chosen=(),
            forced=(),
            dominated=(),
            irrelevant=(),
            total_cost=0,
            lower_bound=Fraction(0),
            nodes=0,
            elapsed=time.monotonic() - started,
            missing=missing,
        )

    chosen: list[int] = []
    forced: list[int] = []
    dominated: list[int] = []
    irrelevant: list[int] = []
    remaining = universe

    def prune(active_set: set[int], rem: int) -> tuple[list[int], list[int]]:
        dropped_dominated: list[int] = []
        dropped_irrelevant: list[int] = []
        while True:
            changed = False
            ordered = sorted(active_set)
            for candidate in ordered:
                if candidate not in active_set:
                    continue
                candidate_mask = cov[candidate] & rem
                if not candidate_mask:
                    active_set.remove(candidate)
                    dropped_irrelevant.append(candidate)
                    changed = True
                    continue
                for other in ordered:
                    if other == candidate or other not in active_set:
                        continue
                    other_mask = cov[other] & rem
                    if (other_mask | candidate_mask) != other_mask:
                        continue
                    if costs[other] < costs[candidate] or (
                        costs[other] == costs[candidate]
                        and control_ids[other] < control_ids[candidate]
                    ):
                        active_set.remove(candidate)
                        dropped_dominated.append(candidate)
                        changed = True
                        break
            if not changed:
                break
        return dropped_dominated, dropped_irrelevant

    def force(active_set: set[int], rem: int) -> tuple[list[int], int]:
        picked: list[int] = []
        while rem:
            single: int | None = None
            bits = rem
            while bits:
                bit = bits & -bits
                path = bit.bit_length() - 1
                bits ^= bit
                candidates = [c for c in path_controls[path] if c in active_set]
                if not candidates:
                    raise RuntimeError(
                        f"path {path} has no candidate control in the residual instance"
                    )
                if len(candidates) == 1:
                    single = candidates[0]
                    break
            if single is None:
                break
            picked.append(single)
            active_set.discard(single)
            rem &= ~cov[single]
        return picked, rem

    while remaining:
        changed = False
        dropped_dominated, dropped_irrelevant = prune(active, remaining)
        if dropped_dominated or dropped_irrelevant:
            dominated.extend(dropped_dominated)
            irrelevant.extend(dropped_irrelevant)
            changed = True
        picked, remaining = force(active, remaining)
        if picked:
            chosen.extend(picked)
            forced.extend(picked)
            changed = True
        if not changed:
            break

    forced_cost = sum(costs[control] for control in forced)

    if remaining == 0:
        return InstanceResult(
            status="optimal",
            optimal=True,
            proof="bound",
            chosen=tuple(chosen),
            forced=tuple(forced),
            dominated=tuple(dominated),
            irrelevant=tuple(irrelevant),
            total_cost=forced_cost,
            lower_bound=Fraction(forced_cost),
            nodes=0,
            elapsed=time.monotonic() - started,
        )

    # Only post-reduction candidates matter from here on.
    active_candidates: tuple[tuple[int, ...], ...] = tuple(
        tuple(control for control in path_controls[path] if control in active)
        for path in range(path_count)
    )

    def order_by_candidates(path: int) -> int:
        return len(active_candidates[path])

    def order_by_cheapest(path: int) -> int:
        return min(costs[control] for control in active_candidates[path])

    def order_by_expensive(path: int) -> int:
        return -max(costs[control] for control in active_candidates[path])

    def build_orders(rem: int) -> tuple[tuple[int, ...], ...]:
        paths = [path for path in range(path_count) if rem >> path & 1]
        return (
            tuple(sorted(paths, key=lambda p: (order_by_candidates(p), p))),
            tuple(
                sorted(
                    paths,
                    key=lambda p: (
                        order_by_cheapest(p),
                        order_by_candidates(p),
                        p,
                    ),
                )
            ),
            tuple(
                sorted(
                    paths,
                    key=lambda p: (
                        order_by_expensive(p),
                        order_by_candidates(p),
                        p,
                    ),
                )
            ),
        )

    def dual_total(rem: int, order: tuple[int, ...]) -> Fraction:
        loads = [Fraction(0)] * n
        total = Fraction(0)
        for path in order:
            if not (rem >> path) & 1:
                continue
            candidates = active_candidates[path]
            if not candidates:
                continue
            rhs: Fraction | None = None
            for control in candidates:
                value = costs[control] - loads[control]
                if rhs is None or value < rhs:
                    rhs = value
            if rhs is not None and rhs > 0:
                total += rhs
                for control in candidates:
                    loads[control] += rhs
        return total

    def dual_details(
        rem: int, order: tuple[int, ...]
    ) -> tuple[Fraction, dict[int, Fraction], dict[int, Fraction]]:
        loads = [Fraction(0)] * n
        total = Fraction(0)
        y: dict[int, Fraction] = {}
        for path in order:
            if not (rem >> path) & 1:
                continue
            candidates = active_candidates[path]
            if not candidates:
                continue
            rhs: Fraction | None = None
            for control in candidates:
                value = costs[control] - loads[control]
                if rhs is None or value < rhs:
                    rhs = value
            if rhs is not None and rhs > 0:
                total += rhs
                y[path] = rhs
                for control in candidates:
                    loads[control] += rhs
        loads_out = {
            control: loads[control] for control in sorted(active) if loads[control] > 0
        }
        return total, y, loads_out

    orders = build_orders(remaining)
    root_gap, root_y, root_load = dual_details(remaining, orders[0])
    best_order = orders[0]
    for order in orders[1:]:
        gap, y, load = dual_details(remaining, order)
        if gap > root_gap:
            root_gap, root_y, root_load, best_order = gap, y, load, order
    root_lb = forced_cost + root_gap

    def greedy(rem: int, active_set: set[int]) -> list[int]:
        picked: list[int] = []
        available = set(active_set)
        while rem:
            best: int | None = None
            best_key: tuple[Fraction, int, str] | None = None
            for control in available:
                newly = _popcount(cov[control] & rem)
                if not newly:
                    continue
                key = (
                    Fraction(costs[control], newly),
                    costs[control],
                    control_ids[control],
                )
                if best_key is None or key < best_key:
                    best_key = key
                    best = control
            if best is None:
                return []
            picked.append(best)
            rem &= ~cov[best]
            available.discard(best)
        return picked

    def clean(selection: list[int]) -> list[int]:
        """Drop controls that are unnecessary once the full set is chosen."""
        changed = True
        while changed:
            changed = False
            for control in sorted(
                selection, key=lambda c: (-costs[c], control_ids[c])
            ):
                others = 0
                for other in selection:
                    if other != control:
                        others |= cov[other]
                if others == universe:
                    selection.remove(control)
                    changed = True
                    break
        return selection

    greedy_choice = greedy(remaining, active)
    if not greedy_choice:
        return InstanceResult(
            status="infeasible",
            optimal=False,
            proof="none",
            chosen=(),
            forced=(),
            dominated=tuple(dominated),
            irrelevant=tuple(irrelevant),
            total_cost=0,
            lower_bound=root_lb,
            nodes=0,
            elapsed=time.monotonic() - started,
            dual_y=root_y,
            dual_load=root_load,
        )

    incumbent = clean(list(forced) + list(greedy_choice))
    best_cost = sum(costs[control] for control in incumbent)
    best_choice: tuple[int, ...] = tuple(incumbent)
    nodes = 0
    budget_hit = False
    memo: dict[int, int] = {}

    def search(rem: int, cost: int, selected: tuple[int, ...]) -> None:
        nonlocal best_cost, best_choice, nodes, budget_hit
        nodes += 1
        if nodes > budget_nodes or time.monotonic() - started > time_limit:
            budget_hit = True
            raise _BudgetExceeded
        if rem == 0:
            if cost < best_cost:
                best_cost = cost
                best_choice = selected
            return
        previous = memo.get(rem)
        if previous is not None and previous <= cost:
            return
        memo[rem] = cost
        if cost + dual_total(rem, best_order) >= best_cost:
            return

        pivot = -1
        pivot_count: int | None = None
        bits = rem
        while bits:
            bit = bits & -bits
            path = bit.bit_length() - 1
            bits ^= bit
            count = len(active_candidates[path])
            if pivot_count is None or count < pivot_count:
                pivot = path
                pivot_count = count
                if count == 1:
                    break

        candidates = list(active_candidates[pivot])
        candidates.sort(
            key=lambda control: (
                -_popcount(cov[control] & rem),
                costs[control],
                control_ids[control],
            )
        )
        for control in candidates:
            search(rem & ~cov[control], cost + costs[control], selected + (control,))

    try:
        search(remaining, forced_cost, tuple(forced))
    except _BudgetExceeded:
        pass

    if best_cost == root_lb:
        optimal, proof = True, "bound"
    elif not budget_hit:
        optimal, proof = True, "search"
    else:
        optimal, proof = False, "none"

    mask = 0
    for control in best_choice:
        mask |= cov[control]
    if mask != universe:  # pragma: no cover - defensive
        raise RuntimeError("internal error: chosen controls do not cover every path")

    return InstanceResult(
        status="optimal" if optimal else "budget_exhausted",
        optimal=optimal,
        proof=proof,
        chosen=tuple(best_choice),
        forced=tuple(forced),
        dominated=tuple(dominated),
        irrelevant=tuple(irrelevant),
        total_cost=sum(costs[control] for control in best_choice),
        lower_bound=root_lb,
        nodes=nodes,
        elapsed=time.monotonic() - started,
        dual_y=root_y,
        dual_load=root_load,
    )


@dataclass
class Run:
    feed: Feed
    graph: Graph
    paths: PathSet
    controls: tuple[Control, ...]
    index: ControlIndex
    result: InstanceResult
    selected: tuple[Control, ...]
    forced: tuple[Control, ...]
    required: tuple[Control, ...]
    dominated: tuple[Control, ...]
    irrelevant: tuple[Control, ...]
    witness: tuple[tuple[Path, str], ...]
    blind: tuple[tuple[Path, tuple[str, ...]], ...]
    selected_hits: dict[str, int]
    solver_paths: tuple[Path, ...]
    fingerprint: str
    settings: dict

    @property
    def required_cost(self) -> int:
        return sum(control.cost for control in self.required)

    @property
    def total_cost(self) -> int:
        return self.required_cost + self.result.total_cost

    @property
    def lower_bound(self) -> Fraction:
        return Fraction(self.required_cost) + self.result.lower_bound

    @property
    def scope_complete(self) -> bool:
        return (
            self.result.status == "optimal"
            and self.result.optimal
            and not self.blind
            and not self.paths.truncated
            and not self.paths.depth_limited
        )


def solve_feed(
    feed: Feed,
    starts: Sequence[str] | None = None,
    targets: Sequence[str] | None = None,
    *,
    max_paths: int = 2000,
    max_depth: int = 12,
    budget_nodes: int = 200_000,
    time_limit: float = 10.0,
    exclude: Sequence[str] = (),
    require: Sequence[str] = (),
) -> Run:
    start_list = list(dict.fromkeys(starts if starts is not None else default_starts(feed)))
    target_list = list(dict.fromkeys(targets if targets is not None else default_targets(feed)))
    if not start_list:
        raise ValueError("no start identities")
    if not target_list:
        raise ValueError(
            "no targets: pass --targets or mark high-privilege groups or sensitive shares"
        )

    excluded = tuple(dict.fromkeys(exclude))
    required_ids = tuple(dict.fromkeys(require))
    conflict = set(excluded) & set(required_ids)
    if conflict:
        raise ValueError(
            "controls cannot be both required and excluded: "
            + ", ".join(sorted(conflict))
        )
    known = {control.id: control for control in feed.controls}
    for control_id in [*excluded, *required_ids]:
        control = known.get(control_id)
        if control is None:
            raise ValueError(f"unknown control: {control_id!r}")
        if not control.enabled:
            raise ValueError(f"control is disabled: {control_id!r}")

    graph = build_graph(feed)
    pathset = enumerate_paths(
        graph,
        start_list,
        target_list,
        max_paths=max_paths,
        max_depth=max_depth,
    )
    catalog = tuple(
        control
        for control in feed.controls
        if control.enabled and control.id not in set(excluded)
    )
    required_controls = tuple(
        control for control in catalog if control.id in set(required_ids)
    )
    index = build_control_index(graph, catalog)

    closable: list[Path] = []
    blind: list[tuple[Path, tuple[str, ...]]] = []
    for path in pathset.paths:
        uncuttable = tuple(
            edge_id for edge_id in path.edges if not index.by_edge.get(edge_id)
        )
        if uncuttable:
            blind.append((path, uncuttable))
        else:
            closable.append(path)

    required_sorted = sorted(required_controls, key=lambda control: control.id)

    covered_by_required: dict[Path, str] = {}
    solver_paths: list[Path] = []
    for path in closable:
        match = next(
            (
                control.id
                for control in required_sorted
                if any(
                    edge_id in index.by_control.get(control.id, ())
                    for edge_id in path.edges
                )
            ),
            None,
        )
        if match is not None:
            covered_by_required[path] = match
        else:
            solver_paths.append(path)

    position = {control.id: pos for pos, control in enumerate(catalog)}
    masks = [0] * len(catalog)
    for path_index, path in enumerate(solver_paths):
        bit = 1 << path_index
        for edge_id in path.edges:
            for control_id in index.by_edge.get(edge_id, ()):
                masks[position[control_id]] |= bit

    result = solve_instance(
        [control.id for control in catalog],
        [control.cost for control in catalog],
        masks,
        len(solver_paths),
        budget_nodes=budget_nodes,
        time_limit=time_limit,
    )

    solver_selected = tuple(catalog[index_] for index_ in result.chosen)
    forced = tuple(catalog[index_] for index_ in result.forced)
    dominated = tuple(catalog[index_] for index_ in result.dominated)
    irrelevant = tuple(catalog[index_] for index_ in result.irrelevant)
    selected = tuple(
        sorted(
            {control.id: control for control in (*required_controls, *solver_selected)}.values(),
            key=lambda control: control.id,
        )
    )

    selected_sorted = sorted(solver_selected, key=lambda control: control.id)
    witness: list[tuple[Path, str]] = []
    for path in closable:
        match = covered_by_required.get(path)
        if match is None:
            match = next(
                (
                    control.id
                    for control in selected_sorted
                    if any(
                        edge_id in index.by_control.get(control.id, ())
                        for edge_id in path.edges
                    )
                ),
                None,
            )
        if match is None:  # pragma: no cover - defensive
            raise RuntimeError("solution does not cover an enumerated path")
        witness.append((path, match))

    selected_hits: dict[str, int] = {control.id: 0 for control in selected}
    for path in closable:
        for control in selected:
            if any(
                edge_id in index.by_control.get(control.id, ())
                for edge_id in path.edges
            ):
                selected_hits[control.id] += 1

    settings = {
        "starts": sorted(start_list),
        "targets": sorted(target_list),
        "max_paths": max_paths,
        "max_depth": max_depth,
        "budget_nodes": budget_nodes,
        "time_limit": time_limit,
        "exclude": sorted(excluded),
        "require": sorted(required_ids),
    }
    fingerprint = instance_fingerprint(graph, index, catalog, settings)

    return Run(
        feed=feed,
        graph=graph,
        paths=pathset,
        controls=catalog,
        index=index,
        result=result,
        selected=selected,
        forced=forced,
        required=required_controls,
        dominated=dominated,
        irrelevant=irrelevant,
        witness=tuple(witness),
        blind=tuple(blind),
        selected_hits=selected_hits,
        solver_paths=tuple(solver_paths),
        fingerprint=fingerprint,
        settings=settings,
    )
