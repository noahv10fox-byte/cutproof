"""Property-based invariants of solve(): cut validity, exact cost, stability."""

from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st

from cutproof.feed import parse_feed
from cutproof.solver import solve_feed, solve_instance


@st.composite
def small_instances(draw):
    path_count = draw(st.integers(min_value=1, max_value=6))
    control_count = draw(st.integers(min_value=1, max_value=6))
    universe = (1 << path_count) - 1
    masks = draw(
        st.lists(
            st.integers(min_value=0, max_value=universe),
            min_size=control_count,
            max_size=control_count,
        )
    )
    masks = list(masks)
    for path in range(path_count):
        if not any(mask >> path & 1 for mask in masks):
            masks[draw(st.integers(min_value=0, max_value=control_count - 1))] |= 1 << path
    costs = draw(
        st.lists(
            st.integers(min_value=0, max_value=6), min_size=control_count, max_size=control_count
        )
    )
    ids = [f"c{index}" for index in range(control_count)]
    return ids, costs, masks, path_count


@settings(max_examples=200, deadline=None)
@given(instance=small_instances())
def test_no_path_survives_the_cut(instance):
    ids, costs, masks, path_count = instance
    result = solve_instance(ids, costs, masks, path_count)
    assert result.status == "optimal"
    covered = 0
    for control in result.chosen:
        covered |= masks[control]
    assert covered == (1 << path_count) - 1


@settings(max_examples=200, deadline=None)
@given(instance=small_instances())
def test_total_cost_is_the_sum_of_the_chosen_controls(instance):
    ids, costs, masks, path_count = instance
    result = solve_instance(ids, costs, masks, path_count)
    assert result.total_cost == sum(costs[control] for control in result.chosen)


@settings(max_examples=200, deadline=None)
@given(instance=small_instances(), data=st.data())
def test_input_order_does_not_change_the_cost(instance, data):
    ids, costs, masks, path_count = instance
    order = data.draw(st.permutations(range(len(ids))))
    shuffled_ids = [ids[index] for index in order]
    shuffled_costs = [costs[index] for index in order]
    shuffled_masks = [masks[index] for index in order]
    base = solve_instance(ids, costs, masks, path_count)
    shuffled = solve_instance(shuffled_ids, shuffled_costs, shuffled_masks, path_count)
    assert shuffled.total_cost == base.total_cost
    assert shuffled.status == base.status
    assert shuffled.optimal == base.optimal


@settings(max_examples=100, deadline=None)
@given(instance=small_instances())
def test_the_same_input_gives_the_same_result(instance):
    ids, costs, masks, path_count = instance
    first = solve_instance(ids, costs, masks, path_count)
    second = solve_instance(ids, costs, masks, path_count)
    assert (first.chosen, first.total_cost, first.status) == (
        second.chosen,
        second.total_cost,
        second.status,
    )


@settings(max_examples=200, deadline=None)
@given(instance=small_instances(), data=st.data())
def test_dependency_order_does_not_change_the_cost(instance, data):
    ids, costs, masks, path_count = instance
    count = len(ids)
    requirements = []
    for control in range(count):
        deps = [dependency for dependency in range(control) if data.draw(st.booleans())]
        requirements.append(deps)
    base = solve_instance(ids, costs, masks, path_count, requirements=requirements)
    permuted = solve_instance(
        list(reversed(ids)),
        list(reversed(costs)),
        list(reversed(masks)),
        path_count,
        requirements=list(reversed([[count - 1 - dep for dep in deps] for deps in requirements])),
    )
    assert permuted.total_cost == base.total_cost
    assert permuted.status == "optimal"


def _risk_feed():
    return parse_feed(
        {
            "accounts": [{"id": "u1"}, {"id": "u2"}],
            "hosts": [{"id": "h1", "reachable_accounts": ["u2"]}],
            "groups": [],
            "shares": [
                {
                    "id": "s1",
                    "path": "H1/s1",
                    "host": "h1",
                    "allowed_accounts": ["u1", "u2"],
                    "sensitive": True,
                }
            ],
            "controls": [
                {"id": "c1", "type": "disable_account", "account": "u1", "cost": 500},
                {"id": "c2", "type": "disable_account", "account": "u2", "cost": 500},
            ],
            "risk": {"start_probability": {"u1": 0.4, "u2": 0.7}, "impact": {"s1": 60}},
        },
        "risk.json",
    )


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(min_value=0, max_value=10_000))
def test_same_seed_gives_the_same_simulation(seed):
    feed = _risk_feed()
    first = solve_feed(feed, metric="risk", uncertainty=0.2, seed=seed, samples=200)
    second = solve_feed(feed, metric="risk", uncertainty=0.2, seed=seed, samples=200)
    assert first.mc_p5 == second.mc_p5
    assert first.mc_p50 == second.mc_p50
    assert first.mc_p95 == second.mc_p95
    assert first.plan_stable == second.plan_stable
    assert first.total_cost == second.total_cost
    assert first.mc_samples == 200


def test_a_different_seed_changes_the_simulation_but_not_the_plan():
    feed = _risk_feed()
    first = solve_feed(feed, metric="risk", uncertainty=0.2, seed=1, samples=200)
    second = solve_feed(feed, metric="risk", uncertainty=0.2, seed=2, samples=200)
    assert first.total_cost == second.total_cost
    assert [control.id for control in first.selected] == [control.id for control in second.selected]
    assert first.mc_p50 != second.mc_p50


def test_random_control_order_keeps_the_same_cost():
    rng = random.Random(20261212)
    for _ in range(30):
        count = rng.randint(2, 5)
        path_count = rng.randint(1, 4)
        masks = [rng.randrange(1 << path_count) for _ in range(count)]
        for path in range(path_count):
            if not any(mask >> path & 1 for mask in masks):
                masks[rng.randrange(count)] |= 1 << path
        costs = [rng.randint(0, 4) for _ in range(count)]
        ids = [f"k{index}" for index in range(count)]
        base = solve_instance(ids, costs, masks, path_count)
        order = list(range(count))
        rng.shuffle(order)
        shuffled = solve_instance(
            [ids[index] for index in order],
            [costs[index] for index in order],
            [masks[index] for index in order],
            path_count,
        )
        if base.status != "optimal":
            continue
        assert shuffled.total_cost == base.total_cost
