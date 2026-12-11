"""Exact minimum-cost cut over enumerated attack paths.

The instance is a weighted set-cover / minimum hitting-set problem:

    min   sum(cost[c] * x[c])
    s.t.  for every path p: sum(x[c] for c hitting p) >= 1

Controls may require other controls. In that case selecting ``c`` also selects
its whole dependency closure, and every control is paid once. With
``metric="risk"``, each path gets a synthetic "accept the risk" option with
cost ``probability(path) * impact(target)``. The objective then minimises
control cost plus accepted expected loss. Risk values are rational; they are
scaled by a common denominator so the solver keeps exact integer arithmetic.

The solver uses reduction rules and branch and bound. Every node gets a lower
bound from a feasible dual solution of the set-cover relaxation:

    max   sum(y[p])
    s.t.  for every control c: sum(y[p] for p hit by c) <= cost[c]

Any feasible dual is a valid lower bound (also with dependencies, because the
dependency problem is a subset of the relaxation). If it equals the incumbent
cost, the incumbent is proven optimal.
"""

from __future__ import annotations

import copy
import random
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Sequence

from .controls import ControlIndex
from .feed import Feed
from .graph import Graph
from .instance import build_instance
from .models import Control, Path
from .paths import PathSet


def _popcount(value: int) -> int:
    try:
        return value.bit_count()
    except AttributeError:  # pragma: no cover - Python 3.9
        return bin(value).count("1")


def _bits(mask: int) -> list[int]:
    found: list[int] = []
    while mask:
        bit = mask & -mask
        found.append(bit.bit_length() - 1)
        mask ^= bit
    return found


@dataclass(frozen=True)
class InstanceResult:
    status: str  # optimal | budget_exhausted | infeasible | timeout
    optimal: bool
    proof: str  # bound | search | none
    chosen: tuple[int, ...]
    forced: tuple[int, ...]
    dominated: tuple[int, ...]
    irrelevant: tuple[int, ...]
    total_cost: int  # scaled integer; divide by Run.scale
    lower_bound: Fraction  # scaled
    nodes: int
    elapsed: float
    dual_y: dict[int, Fraction] = field(default_factory=dict)
    dual_load: dict[int, Fraction] = field(default_factory=dict)
    missing: tuple[int, ...] = ()


class _BudgetExceeded(Exception):
    pass


def _dependency_closures(requirements: Sequence[Sequence[int]], n: int) -> list[int]:
    closures: list[int] = []
    for control in range(n):
        seen = 0
        stack = [control]
        while stack:
            item = stack.pop()
            if seen >> item & 1:
                continue
            seen |= 1 << item
            stack.extend(requirements[item])
        closures.append(seen)
    return closures


def solve_instance(
    control_ids: Sequence[str],
    costs: Sequence[int],
    coverage: Sequence[int],
    path_count: int,
    *,
    budget_nodes: int = 200_000,
    time_limit: float = 10.0,
    requirements: Sequence[Sequence[int]] | None = None,
    pre_selected: Sequence[int] = (),
    force_dependency_mode: bool = False,
) -> InstanceResult:
    """Solve an abstract instance where bit p of coverage[c] means "c hits p"."""
    if not (len(control_ids) == len(costs) == len(coverage)):
        raise ValueError("control_ids, costs and coverage must have the same length")
    if len(set(control_ids)) != len(control_ids):
        raise ValueError("control ids must be unique")
    if path_count < 0:
        raise ValueError("path_count must be >= 0")
    if any(isinstance(cost, bool) or not isinstance(cost, int) or cost < 0 for cost in costs):
        raise ValueError("costs must be non-negative integers")
    if budget_nodes < 1:
        raise ValueError("budget_nodes must be >= 1")
    if time_limit <= 0:
        raise ValueError("time_limit must be > 0")

    n = len(control_ids)
    req: tuple[tuple[int, ...], ...]
    if requirements is None:
        req = tuple(() for _ in range(n))
    else:
        if len(requirements) != n:
            raise ValueError("requirements must have one entry per control")
        req = tuple(tuple(dict.fromkeys(item)) for item in requirements)
    for control, dependencies in enumerate(req):
        for dependency in dependencies:
            if dependency < 0 or dependency >= n:
                raise ValueError("requirements contain an out-of-range control index")
            if dependency == control:
                raise ValueError("a control cannot require itself")
    preselected = tuple(dict.fromkeys(pre_selected))
    if any(index < 0 or index >= n for index in preselected):
        raise ValueError("pre_selected contains an out-of-range control index")

    started = time.monotonic()
    universe = (1 << path_count) - 1
    cov = [mask & universe for mask in coverage]
    dependency_mode = force_dependency_mode or bool(preselected) or any(req)
    if dependency_mode:
        return _solve_dependencies(
            control_ids,
            costs,
            cov,
            path_count,
            universe,
            req,
            preselected,
            budget_nodes=budget_nodes,
            time_limit=time_limit,
            started=started,
        )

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
        loads_out = {control: loads[control] for control in sorted(active) if loads[control] > 0}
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
            for control in sorted(selection, key=lambda c: (-costs[c], control_ids[c])):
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

    # Local search (destroy-and-repair) guided by the incumbent and the LP
    # lower bound: try dropping each selected control and re-covering its
    # paths with the cheapest available controls; accept if cost drops.
    def _repair(rem: int, available: set[int]) -> list[int] | None:
        picked = greedy(rem, available)
        if rem and not picked:
            return None
        return picked

    improved = True
    rounds = 0
    while improved and rounds < 8:
        improved = False
        rounds += 1
        for i in range(len(incumbent)):
            removed = incumbent[i]
            rest = incumbent[:i] + incumbent[i + 1 :]
            covered = 0
            for c in rest:
                covered |= cov[c]
            uncovered = universe & ~covered
            if uncovered == 0:
                new_cost = sum(costs[c] for c in rest)
                if new_cost < sum(costs[c] for c in incumbent):
                    incumbent = clean(list(rest))
                    improved = True
                    break
                continue
            available = set(active) - set(rest) - {removed}
            repair = _repair(uncovered, available)
            if repair is None:
                continue
            candidate = clean(list(rest) + list(repair))
            if sum(costs[c] for c in candidate) < sum(costs[c] for c in incumbent):
                incumbent = candidate
                improved = True
                break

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

    timed_out = False
    try:
        search(remaining, forced_cost, tuple(forced))
    except _BudgetExceeded:
        timed_out = time.monotonic() - started > time_limit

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

    if optimal:
        status = "optimal"
    elif timed_out:
        status = "timeout"
    else:
        status = "budget_exhausted"

    return InstanceResult(
        status=status,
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


def _solve_dependencies(
    control_ids: Sequence[str],
    costs: Sequence[int],
    cov: list[int],
    path_count: int,
    universe: int,
    requirements: tuple[tuple[int, ...], ...],
    pre_selected: tuple[int, ...],
    *,
    budget_nodes: int,
    time_limit: float,
    started: float,
) -> InstanceResult:
    """Branch and bound over dependency-closed selections."""
    n = len(control_ids)
    closures = _dependency_closures(requirements, n)

    selected0 = 0
    for control in pre_selected:
        selected0 |= 1 << control
    pre_covered = 0
    for control in pre_selected:
        pre_covered |= cov[control]
    remaining = universe & ~pre_covered

    path_controls = tuple(
        tuple(
            control
            for control in range(n)
            if cov[control] >> path & 1 and not (selected0 >> control & 1)
        )
        for path in range(path_count)
    )
    missing = tuple(
        path for path in range(path_count) if remaining >> path & 1 and not path_controls[path]
    )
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

    def active_candidates_for(rem: int) -> tuple[tuple[int, ...], ...]:
        return tuple(
            tuple(control for control in path_controls[path] if cov[control] & rem)
            if (rem >> path & 1)
            else ()
            for path in range(path_count)
        )

    active_candidates = active_candidates_for(remaining)

    def dual_total(rem: int) -> Fraction:
        loads = [Fraction(0)] * n
        total = Fraction(0)
        paths = [path for path in range(path_count) if rem >> path & 1]
        paths.sort(key=lambda p: (len(active_candidates[p]), p))
        for path in paths:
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

    def dual_details(rem: int) -> tuple[Fraction, dict[int, Fraction], dict[int, Fraction]]:
        loads = [Fraction(0)] * n
        total = Fraction(0)
        y: dict[int, Fraction] = {}
        paths = [path for path in range(path_count) if rem >> path & 1]
        paths.sort(key=lambda p: (len(active_candidates[p]), p))
        for path in paths:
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
        return total, y, {control: loads[control] for control in range(n) if loads[control] > 0}

    root_lb, root_y, root_load = dual_details(remaining)

    def add_closure(control: int, selected: int) -> tuple[int, int, int]:
        add = closures[control] & ~selected
        added_cost = 0
        covered = 0
        bits = add
        while bits:
            bit = bits & -bits
            item = bit.bit_length() - 1
            bits ^= bit
            added_cost += costs[item]
            covered |= cov[item]
        return selected | add, added_cost, covered

    def greedy(rem: int) -> tuple[list[int], int]:
        selected = selected0
        picked: list[int] = []
        total = 0
        while rem:
            best: int | None = None
            best_key: tuple[Fraction, int, str] | None = None
            for control in range(n):
                if selected >> control & 1:
                    continue
                if not (cov[control] & rem):
                    continue
                _, added_cost, covered = add_closure(control, selected)
                newly = _popcount(covered & rem)
                if not newly:
                    continue
                key = (
                    Fraction(added_cost, newly),
                    added_cost,
                    control_ids[control],
                )
                if best_key is None or key < best_key:
                    best_key = key
                    best = control
            if best is None:
                return [], 0
            new_selected, added_cost, covered = add_closure(best, selected)
            if new_selected == selected:
                return [], 0
            added = _bits(new_selected & ~selected)
            selected = new_selected
            total += added_cost
            picked.extend(added)
            rem &= ~covered
        return picked, total

    def clean(selection: list[int]) -> list[int]:
        selected = selected0
        for control in selection:
            selected |= 1 << control
        changed = True
        while changed:
            changed = False
            for control in sorted(selection, key=lambda c: (-costs[c], control_ids[c])):
                if selected0 >> control & 1:
                    continue
                others = selected & ~(1 << control)
                covered = 0
                bits = others
                while bits:
                    bit = bits & -bits
                    covered |= cov[bit.bit_length() - 1]
                    bits ^= bit
                if covered == universe:
                    # Do not remove a control that a remaining control requires.
                    if any(
                        control in requirements[other]
                        for other in _bits(selected & ~(1 << control))
                    ):
                        continue
                    selected = others
                    selection.remove(control)
                    changed = True
                    break
        return selection

    greedy_choice, greedy_cost = greedy(remaining)
    if not greedy_choice and remaining:
        return InstanceResult(
            status="infeasible",
            optimal=False,
            proof="none",
            chosen=(),
            forced=(),
            dominated=(),
            irrelevant=(),
            total_cost=0,
            lower_bound=root_lb,
            nodes=0,
            elapsed=time.monotonic() - started,
            dual_y=root_y,
            dual_load=root_load,
        )

    # With dependencies, removing a redundant control can break the closure
    # required by another selected control. Keep the greedy incumbent intact;
    # the exact search below still finds a cheaper closed selection.
    incumbent = list(greedy_choice)
    best_cost = greedy_cost
    best_choice: tuple[int, ...] = tuple(incumbent)
    nodes = 0
    budget_hit = False
    memo: dict[tuple[int, int], int] = {}

    def search(rem: int, selected: int, cost: int, picked: tuple[int, ...]) -> None:
        nonlocal best_cost, best_choice, nodes, budget_hit
        nodes += 1
        if nodes > budget_nodes or time.monotonic() - started > time_limit:
            budget_hit = True
            raise _BudgetExceeded
        if rem == 0:
            if cost < best_cost:
                best_cost = cost
                best_choice = picked
            return
        key = (rem, selected)
        previous = memo.get(key)
        if previous is not None and previous <= cost:
            return
        memo[key] = cost
        if cost + dual_total(rem) >= best_cost:
            return

        pivot = -1
        pivot_count: int | None = None
        bits = rem
        while bits:
            bit = bits & -bits
            path = bit.bit_length() - 1
            bits ^= bit
            count = len(path_controls[path])
            if pivot_count is None or count < pivot_count:
                pivot = path
                pivot_count = count
                if count == 1:
                    break
        candidates = sorted(
            path_controls[pivot],
            key=lambda control: (
                -_popcount(cov[control] & rem),
                costs[control],
                control_ids[control],
            ),
        )
        for control in candidates:
            new_selected, added_cost, covered = add_closure(control, selected)
            if new_selected == selected:
                continue
            added = _bits(new_selected & ~selected)
            search(
                rem & ~covered,
                new_selected,
                cost + added_cost,
                picked + tuple(added),
            )

    try:
        search(remaining, selected0, 0, ())
    except _BudgetExceeded:
        pass

    if best_cost == root_lb:
        optimal, proof = True, "bound"
    elif not budget_hit:
        optimal, proof = True, "search"
    else:
        optimal, proof = False, "none"

    return InstanceResult(
        status="optimal" if optimal else "budget_exhausted",
        optimal=optimal,
        proof=proof,
        chosen=tuple(best_choice),
        forced=(),
        dominated=(),
        irrelevant=(),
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
    accepted: tuple[tuple[Path, Fraction], ...] = ()
    scale: int = 1
    metric: str = "cost"
    solver_ids: tuple[str, ...] = ()
    solver_costs: tuple[int, ...] = ()
    real_count: int = 0
    uncertainty: float | None = None
    worst_case_cost: Fraction | None = None
    favorable_cost: Fraction | None = None
    plan_stable: bool | None = None
    mc_seed: int | None = None
    mc_samples: int = 0
    mc_p5: float | None = None
    mc_p50: float | None = None
    mc_p95: float | None = None

    @property
    def required_cost(self) -> int:
        return sum(control.cost for control in self.required)

    @property
    def total_cost(self) -> Fraction:
        return Fraction(self.required_cost) + Fraction(self.result.total_cost, self.scale)

    @property
    def accepted_cost(self) -> Fraction:
        return sum((risk for _, risk in self.accepted), Fraction(0))

    @property
    def lower_bound(self) -> Fraction:
        return Fraction(self.required_cost) + Fraction(self.result.lower_bound, self.scale)

    @property
    def scope_incomplete(self) -> bool:
        return not self.paths.enumeration_complete

    @property
    def scope_complete(self) -> bool:
        return (
            self.result.status == "optimal"
            and self.result.optimal
            and not self.blind
            and not self.scope_incomplete
        )


def _perturb_feed(feed: Feed, uncertainty: float, *, direction: str) -> Feed:
    """Return a copy of feed with risk inputs perturbed."""
    data = copy.deepcopy(feed.data)
    risk = data.get("risk")
    if not isinstance(risk, dict):
        return feed
    factor_up = 1.0 + uncertainty
    factor_down = max(0.0, 1.0 - uncertainty)
    # Worst case for defender: higher probability/impact => more expected loss.
    if direction == "worst":
        p_factor = factor_up
        i_factor = factor_up
    else:
        p_factor = factor_down
        i_factor = factor_down

    def scale_prob_map(key: str) -> None:
        m = risk.get(key)
        if not isinstance(m, dict):
            return
        for k, v in list(m.items()):
            try:
                val = float(v) * p_factor
            except (TypeError, ValueError):
                continue
            if key in ("start_probability", "edge_probability"):
                val = min(1.0, val)
            val = max(0.0, val)
            m[k] = round(val, 12)

    scale_prob_map("start_probability")
    scale_prob_map("edge_probability")
    imp = risk.get("impact")
    if isinstance(imp, dict):
        for k, v in list(imp.items()):
            try:
                val = float(v) * i_factor
            except (TypeError, ValueError):
                continue
            imp[k] = max(0.0, round(val, 12))

    from .feed import parse_feed

    return parse_feed(data, feed.path)


def solve_feed(
    feed: Feed,
    starts: Sequence[str] | None = None,
    targets: Sequence[str] | None = None,
    *,
    max_paths: int = 2000,
    max_depth: int = 12,
    budget_nodes: int = 200_000,
    time_limit: float | None = 10.0,
    exclude: Sequence[str] = (),
    require: Sequence[str] = (),
    metric: str = "cost",
    uncertainty: float | None = None,
    seed: int = 42,
    samples: int = 10000,
) -> Run:
    started = time.monotonic()
    if time_limit is None:
        deadline = None
    else:
        deadline = started + time_limit
    instance = build_instance(
        feed,
        starts,
        targets,
        max_paths=max_paths,
        max_depth=max_depth,
        budget_nodes=budget_nodes,
        time_limit=time_limit,
        deadline=deadline,
        exclude=exclude,
        require=require,
        metric=metric,
    )
    if instance.paths.timed_out:
        result = InstanceResult(
            status="timeout",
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
        )
        selected = instance.required
        return Run(
            feed=feed,
            graph=instance.graph,
            paths=instance.paths,
            controls=instance.catalog,
            index=instance.index,
            result=result,
            selected=selected,
            forced=(),
            required=instance.required,
            dominated=(),
            irrelevant=(),
            witness=(),
            blind=instance.blind,
            selected_hits={control.id: 0 for control in selected},
            solver_paths=instance.solver_paths,
            fingerprint=instance.fingerprint,
            settings=instance.settings,
            scale=instance.scale,
            metric=instance.metric,
            solver_ids=instance.solver_ids,
            solver_costs=instance.solver_costs,
            real_count=instance.real_count,
        )

    if deadline is None:
        remaining = float(10**9)
    else:
        remaining = max(0.001, deadline - time.monotonic())
    result = solve_instance(
        instance.solver_ids,
        instance.solver_costs,
        instance.solver_masks,
        len(instance.solver_paths),
        budget_nodes=budget_nodes,
        time_limit=remaining,
        requirements=instance.requirements,
        pre_selected=instance.pre_selected,
        force_dependency_mode=instance.metric == "risk",
    )

    real_chosen = tuple(index for index in result.chosen if index < instance.real_count)
    dummy_chosen = tuple(index for index in result.chosen if index >= instance.real_count)
    solver_selected = tuple(instance.catalog[index] for index in real_chosen)
    forced = tuple(
        instance.catalog[index] for index in result.forced if index < instance.real_count
    )
    dominated = tuple(
        instance.catalog[index] for index in result.dominated if index < instance.real_count
    )
    irrelevant = tuple(
        instance.catalog[index] for index in result.irrelevant if index < instance.real_count
    )
    selected = tuple(
        sorted(
            {control.id: control for control in (*instance.required, *solver_selected)}.values(),
            key=lambda control: control.id,
        )
    )

    def covers(control: Control, path: Path) -> bool:
        return any(control.id in instance.index.by_edge.get(edge_id, ()) for edge_id in path.edges)

    accepted: list[tuple[Path, Fraction]] = []
    for dummy_index in dummy_chosen:
        path_index = dummy_index - instance.real_count
        path = instance.solver_paths[path_index]
        risk = instance.accepted_risk[dummy_index]
        if any(covers(control, path) for control in selected):
            if risk:
                raise RuntimeError("internal error: a paid risk acceptance is already covered")
            continue
        accepted.append((path, risk))

    witness: list[tuple[Path, str]] = []
    for path in instance.closable:
        match = next(
            (control.id for control in selected if covers(control, path)),
            None,
        )
        if match is not None:
            witness.append((path, match))

    selected_hits: dict[str, int] = {control.id: 0 for control in selected}
    for path in instance.closable:
        for control in selected:
            if covers(control, path):
                selected_hits[control.id] += 1

    run = Run(
        feed=feed,
        graph=instance.graph,
        paths=instance.paths,
        controls=instance.catalog,
        index=instance.index,
        result=result,
        selected=selected,
        forced=forced,
        required=instance.required,
        dominated=dominated,
        irrelevant=irrelevant,
        witness=tuple(witness),
        blind=instance.blind,
        selected_hits=selected_hits,
        solver_paths=instance.solver_paths,
        fingerprint=instance.fingerprint,
        settings=instance.settings,
        accepted=tuple(accepted),
        scale=instance.scale,
        metric=instance.metric,
        solver_ids=instance.solver_ids,
        solver_costs=instance.solver_costs,
        real_count=instance.real_count,
    )

    if uncertainty is not None:
        if metric != "risk":
            raise ValueError("--uncertainty requires --metric risk")
        if not (0 < uncertainty < 1):
            raise ValueError("uncertainty must be between 0 and 1")
        worst_feed = _perturb_feed(feed, uncertainty, direction="worst")
        fav_feed = _perturb_feed(feed, uncertainty, direction="favorable")
        worst_run = solve_feed(
            worst_feed,
            starts,
            targets,
            max_paths=max_paths,
            max_depth=max_depth,
            budget_nodes=budget_nodes,
            time_limit=time_limit,
            exclude=exclude,
            require=require,
            metric=metric,
            uncertainty=None,
        )
        fav_run = solve_feed(
            fav_feed,
            starts,
            targets,
            max_paths=max_paths,
            max_depth=max_depth,
            budget_nodes=budget_nodes,
            time_limit=time_limit,
            exclude=exclude,
            require=require,
            metric=metric,
            uncertainty=None,
        )
        # Evaluate chosen plans' costs under perturbed risks for reporting.
        # "Worst case" = recomputed plan cost under worse risk inputs.
        run.uncertainty = uncertainty
        run.worst_case_cost = worst_run.total_cost
        run.favorable_cost = fav_run.total_cost
        base_sel = {c.id for c in run.selected}
        run.plan_stable = {c.id for c in worst_run.selected} == base_sel and {
            c.id for c in fav_run.selected
        } == base_sel

    if uncertainty is not None and metric == "risk" and run.accepted:
        rng = random.Random(seed)
        u = uncertainty
        path_bases = []
        for path, risk in run.accepted:
            impact = float(feed.risk.impact[path.nodes[-1]]) if feed.risk is not None else 0.0
            prob = float(risk) / impact if impact else 0.0
            path_bases.append((prob, impact))
        control_cost = float(run.total_cost - run.accepted_cost)
        totals = []
        for _ in range(samples):
            s_risk = 0.0
            for prob, impact in path_bases:
                while True:
                    pp = rng.gauss(prob, max(prob * u, 1e-12))
                    if 0.0 <= pp <= 1.0:
                        break
                lo = impact * (1 - u)
                hi = impact * (1 + u)
                ii = rng.uniform(lo, hi)
                s_risk += pp * ii
            totals.append(control_cost + s_risk)
        totals.sort()
        n = len(totals)
        run.mc_seed = seed
        run.mc_samples = n
        run.mc_p5 = totals[int(0.05 * (n - 1))]
        run.mc_p50 = totals[int(0.50 * (n - 1))]
        run.mc_p95 = totals[int(0.95 * (n - 1))]
    elif uncertainty is not None:
        run.mc_seed = seed
        run.mc_samples = 0
    return run
