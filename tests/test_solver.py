from __future__ import annotations

import random

import pytest

from cutproof.feed import default_starts, default_targets
from cutproof.solver import solve_feed, solve_instance


def _brute_force(costs, coverage, path_count):
    universe = (1 << path_count) - 1
    best = None
    for subset in range(1 << len(costs)):
        covered = 0
        total = 0
        for index, cost in enumerate(costs):
            if subset >> index & 1:
                covered |= coverage[index]
                total += cost
        if covered == universe and (best is None or total < best):
            best = total
    return best


def _example_run(example_feed):
    return solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
    )


def test_example_optimum(example_feed):
    run = _example_run(example_feed)
    assert run.result.status == "optimal"
    assert run.result.optimal is True
    assert run.result.total_cost == 16
    assert len(run.paths.paths) == 10
    assert len(run.witness) == 9
    assert len(run.blind) == 1
    assert run.blind[0][0].nodes[0] == "u-svc-backup"
    assert run.result.lower_bound <= run.result.total_cost
    assert run.scope_complete is False  # the deliberate blind spot


def test_example_selected_controls(example_feed):
    run = _example_run(example_feed)
    selected = {control.id for control in run.selected}
    assert "c-laps-file01" in selected
    assert "c-remove-maria-membership" in selected
    assert "c-remove-admin-membership" in selected
    assert "c-remove-share-maria-finance" in selected
    assert "c-remove-share-admin-finance" in selected
    assert "c-remove-share-admin-backups" in selected
    assert len(selected) == 6


def test_example_certificate_is_feasible(example_feed):
    run = _example_run(example_feed)
    for control_index, load in run.result.dual_load.items():
        assert load <= run.controls[control_index].cost
    forced_cost = sum(control.cost for control in run.forced)
    assert forced_cost + sum(run.result.dual_y.values()) == run.result.lower_bound
    assert run.lower_bound == run.required_cost + run.result.lower_bound
    assert run.result.proof == "bound"
    assert run.result.total_cost == run.lower_bound


def test_required_control_is_kept(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        require=["c-disable-maria"],
    )
    selected = {control.id for control in run.selected}
    assert "c-disable-maria" in selected
    assert run.required_cost == 7
    assert run.total_cost == 17
    assert run.lower_bound <= run.total_cost
    assert run.result.optimal is True


def test_excluded_control_is_absent(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        exclude=["c-laps-file01"],
    )
    selected = {control.id for control in run.selected}
    assert "c-laps-file01" not in selected
    assert run.total_cost == 17
    assert run.result.optimal is True


def test_require_and_exclude_conflict(example_feed):
    with pytest.raises(ValueError, match="both required and excluded"):
        solve_feed(
            example_feed,
            default_starts(example_feed),
            default_targets(example_feed),
            exclude=["c-laps-file01"],
            require=["c-laps-file01"],
        )


def test_unknown_required_control(example_feed):
    with pytest.raises(ValueError, match="unknown control"):
        solve_feed(
            example_feed,
            default_starts(example_feed),
            default_targets(example_feed),
            require=["c-ghost"],
        )


def test_every_witness_control_is_selected_and_covers(example_feed):
    run = _example_run(example_feed)
    selected = {control.id for control in run.selected}
    for path, control_id in run.witness:
        assert control_id in selected
        assert control_id in run.selected_hits
        assert run.index.by_control[control_id]
        assert not run.index.by_edge.get("does-not-exist")
        assert any(
            control_id in run.index.by_edge.get(edge_id, ()) for edge_id in path.edges
        )


def test_solver_is_deterministic(example_feed):
    first = _example_run(example_feed)
    second = _example_run(example_feed)
    assert [control.id for control in first.selected] == [
        control.id for control in second.selected
    ]
    assert first.result.total_cost == second.result.total_cost


def test_single_path_single_control():
    result = solve_instance(["c"], [3], [0b1], 1)
    assert result.status == "optimal"
    assert result.total_cost == 3
    assert result.chosen == (0,)


def test_zero_cost_control():
    result = solve_instance(["free", "paid"], [0, 5], [0b11, 0b11], 2)
    assert result.status == "optimal"
    assert result.total_cost == 0
    assert result.chosen == (0,)


def test_forced_control_is_selected():
    result = solve_instance(["only"], [4], [0b111], 3)
    assert result.forced == (0,)
    assert result.total_cost == 4


def test_infeasible_instance():
    result = solve_instance(["c"], [1], [0b01], 2)
    assert result.status == "infeasible"
    assert result.missing == (1,)


def test_budget_exhaustion_reports_a_feasible_cut(example_feed):
    # Three paths, three pairs: greedy needs two controls, the dual bound is 2.
    coverage = [0b011, 0b110, 0b101]
    result = solve_instance(
        ["a", "b", "c"], [2, 2, 2], coverage, 3, budget_nodes=1
    )
    assert result.status == "budget_exhausted"
    assert result.optimal is False
    assert result.total_cost == 4
    assert result.lower_bound == 2
    assert result.proof == "none"


def test_random_instances_match_brute_force():
    rng = random.Random(20261210)
    checked = 0
    for _ in range(80):
        path_count = rng.randint(1, 9)
        control_count = rng.randint(1, 8)
        coverage = [0] * control_count
        for path in range(path_count):
            for control in range(control_count):
                if rng.random() < 0.4:
                    coverage[control] |= 1 << path
        if any(
            not any((coverage[control] >> path) & 1 for control in range(control_count))
            for path in range(path_count)
        ):
            continue
        costs = [rng.choice([0, 1, 1, 2, 3, 5]) for _ in range(control_count)]
        ids = [f"c{index:02d}" for index in range(control_count)]
        result = solve_instance(ids, costs, coverage, path_count)
        expected = _brute_force(costs, coverage, path_count)
        assert result.status == "optimal"
        assert result.total_cost == expected
        covered = 0
        for control in result.chosen:
            covered |= coverage[control]
        assert covered == (1 << path_count) - 1
        assert result.total_cost == sum(costs[control] for control in result.chosen)
        for control, load in result.dual_load.items():
            assert load <= costs[control]
        assert sum(result.dual_y.values()) + sum(
            costs[control] for control in result.forced
        ) == result.lower_bound
        checked += 1
    assert checked >= 20
