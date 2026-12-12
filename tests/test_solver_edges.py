"""Edge cases of the abstract solver: empty graphs, cycles, blocked controls."""

from __future__ import annotations

import pytest

from cutproof.solver import solve_instance


def test_inputs_must_have_the_same_length():
    with pytest.raises(ValueError, match="same length"):
        solve_instance(["a"], [1, 2], [0b1], 1)


def test_control_ids_must_be_unique():
    with pytest.raises(ValueError, match="unique"):
        solve_instance(["a", "a"], [1, 2], [0b1, 0b1], 1)


def test_path_count_must_be_non_negative():
    with pytest.raises(ValueError, match="path_count"):
        solve_instance(["a"], [1], [0], -1)


@pytest.mark.parametrize("bad_cost", [-1, True, 1.5, "2"])
def test_costs_must_be_non_negative_integers(bad_cost):
    with pytest.raises(ValueError, match="non-negative integers"):
        solve_instance(["a"], [bad_cost], [0b1], 1)


def test_budget_nodes_must_be_positive():
    with pytest.raises(ValueError, match="budget_nodes"):
        solve_instance(["a"], [1], [0b1], 1, budget_nodes=0)


def test_time_limit_must_be_positive():
    with pytest.raises(ValueError, match="time_limit"):
        solve_instance(["a"], [1], [0b1], 1, time_limit=0)


def test_requirements_need_one_entry_per_control():
    with pytest.raises(ValueError, match="one entry per control"):
        solve_instance(["a"], [1], [0b1], 1, requirements=[[], []])


def test_dependency_index_must_be_in_range():
    with pytest.raises(ValueError, match="out-of-range"):
        solve_instance(["a"], [1], [0b1], 1, requirements=[[1]])


def test_control_cannot_require_itself():
    with pytest.raises(ValueError, match="require itself"):
        solve_instance(["a"], [1], [0b1], 1, requirements=[[0]])


def test_pre_selected_index_must_be_in_range():
    with pytest.raises(ValueError, match="pre_selected"):
        solve_instance(["a"], [1], [0b1], 1, pre_selected=[2])


def test_empty_graph_needs_no_control():
    result = solve_instance(["a", "b"], [3, 4], [0b0, 0b0], 0)
    assert result.status == "optimal"
    assert result.optimal is True
    assert result.chosen == ()
    assert result.total_cost == 0
    assert result.lower_bound == 0
    assert result.nodes == 0


def test_empty_graph_with_dependencies_needs_no_control():
    result = solve_instance(["a", "b"], [3, 4], [0b0, 0b0], 0, requirements=[[1], []])
    assert result.status == "optimal"
    assert result.chosen == ()
    assert result.total_cost == 0


def test_dependency_cycle_terminates_and_pays_each_control_once():
    result = solve_instance(["a", "b"], [1, 2], [0b1, 0b1], 1, requirements=[[1], [0]])
    assert result.status == "optimal"
    assert set(result.chosen) == {0, 1}
    assert result.total_cost == 3
    assert result.lower_bound <= result.total_cost


def test_dependency_cycle_with_pre_selected_control():
    result = solve_instance(
        ["a", "b"], [1, 0], [0b1, 0b1], 1, requirements=[[1], [0]], pre_selected=[0]
    )
    assert result.status == "optimal"
    assert result.chosen == ()
    assert result.total_cost == 0


def test_pre_selected_control_that_covers_every_path_is_free():
    result = solve_instance(["blocked", "open"], [5, 5], [0b11, 0b11], 2, pre_selected=[0])
    assert result.status == "optimal"
    assert result.chosen == ()
    assert result.total_cost == 0
    assert result.lower_bound == 0


def test_pre_selected_control_only_pays_for_the_rest():
    result = solve_instance(["blocked", "open"], [5, 4], [0b01, 0b10], 2, pre_selected=[0])
    assert result.status == "optimal"
    assert result.chosen == (1,)
    assert result.total_cost == 4


def test_duplicate_pre_selected_control_is_paid_once():
    result = solve_instance(["blocked", "open"], [5, 4], [0b01, 0b10], 2, pre_selected=[0, 0])
    assert result.total_cost == 4
    assert result.chosen == (1,)


def test_zero_cost_controls_are_free():
    result = solve_instance(["free-a", "free-b", "paid"], [0, 0, 7], [0b01, 0b10, 0b11], 2)
    assert result.status == "optimal"
    assert result.total_cost == 0
    chosen_cost = sum([0, 0, 7][index] for index in result.chosen)
    assert chosen_cost == 0


def test_zero_cost_instance_reports_a_zero_lower_bound():
    result = solve_instance(["a", "b"], [0, 0], [0b01, 0b10], 2)
    assert result.total_cost == 0
    assert result.lower_bound == 0
    assert result.proof == "bound"
    assert len(result.chosen) == 2


def test_dominated_zero_cost_control_is_dropped():
    # c-less covers less than c-more and both are free, so c-less never helps.
    result = solve_instance(["c-less", "c-more"], [0, 0], [0b01, 0b11], 2)
    assert result.status == "optimal"
    assert result.total_cost == 0
    assert 1 in result.chosen
    assert 0 not in result.chosen


def test_budget_exhaustion_keeps_the_best_cut_found():
    result = solve_instance(["a", "b", "c"], [2, 2, 2], [0b011, 0b110, 0b101], 3, budget_nodes=1)
    assert result.status == "budget_exhausted"
    assert result.optimal is False
    assert result.proof == "none"
    assert result.total_cost == 4
    assert result.lower_bound == 2


def test_dependency_budget_exhaustion_returns_the_greedy_cut():
    # Two pairs and one round control; one node is not enough to prove the bound.
    coverage = [0b011, 0b110, 0b101]
    result = solve_instance(
        ["a", "b", "c"],
        [2, 2, 2],
        coverage,
        3,
        requirements=[[1], [], []],
        budget_nodes=1,
    )
    assert result.status == "budget_exhausted"
    assert result.optimal is False
    covered = 0
    for control in result.chosen:
        covered |= coverage[control]
    assert covered == 0b111
    assert result.total_cost == sum([2, 2, 2][control] for control in result.chosen)


def test_infeasible_dependency_instance_reports_missing_paths():
    result = solve_instance(["a"], [1], [0b01], 2, requirements=[[]], pre_selected=[0])
    assert result.status == "infeasible"
    assert result.missing == (1,)


def test_control_with_no_coverage_is_ignored():
    # c2 covers nothing, so it can never be part of a cut.
    result = solve_instance(["c1", "c2"], [1, 1], [0b1, 0b0], 1)
    assert result.status == "optimal"
    assert result.chosen == (0,)
    assert result.total_cost == 1


def test_dominated_control_is_never_chosen():
    # c0 covers less than c1 for the same price.
    result = solve_instance(["c0", "c1"], [3, 3], [0b01, 0b11], 2)
    assert result.status == "optimal"
    assert result.chosen == (1,)
    assert result.total_cost == 3
