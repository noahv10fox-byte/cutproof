from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from cutproof.feed import parse_feed
from cutproof.solver import solve_feed, solve_instance


def _brute_force(costs, coverage, path_count, requirements):
    universe = (1 << path_count) - 1
    best = None
    n = len(costs)
    for subset in range(1 << n):
        chosen = subset
        changed = True
        while changed:
            changed = False
            for control in range(n):
                if chosen >> control & 1:
                    for dependency in requirements[control]:
                        if not chosen >> dependency & 1:
                            chosen |= 1 << dependency
                            changed = True
        covered = 0
        total = 0
        for control in range(n):
            if chosen >> control & 1:
                covered |= coverage[control]
                total += costs[control]
        if covered == universe and (best is None or total < best):
            best = total
    return best


@settings(max_examples=300, deadline=None)
@given(data=st.data())
def test_300_random_small_instances_match_brute_force(data):
    path_count = data.draw(st.integers(min_value=1, max_value=9))
    control_count = data.draw(st.integers(min_value=1, max_value=8))
    coverage = [0] * control_count
    for path in range(path_count):
        for control in range(control_count):
            if data.draw(st.booleans()):
                coverage[control] |= 1 << path
    # Make the instance feasible without making it trivial.
    for path in range(path_count):
        if not any(coverage[control] >> path & 1 for control in range(control_count)):
            control = data.draw(st.integers(min_value=0, max_value=control_count - 1))
            coverage[control] |= 1 << path
    costs = [data.draw(st.integers(min_value=0, max_value=5)) for _ in range(control_count)]
    requirements = []
    for control in range(control_count):
        deps = []
        for dependency in range(control):
            if data.draw(st.booleans()):
                deps.append(dependency)
        requirements.append(deps)
    ids = [f"c{index:02d}" for index in range(control_count)]

    result = solve_instance(ids, costs, coverage, path_count, requirements=requirements)
    expected = _brute_force(costs, coverage, path_count, requirements)
    assert expected is not None
    assert result.status == "optimal"
    assert result.total_cost == expected
    assert result.lower_bound <= result.total_cost

    covered = 0
    chosen = set(result.chosen)
    for control in result.chosen:
        covered |= coverage[control]
        for dependency in requirements[control]:
            assert dependency in chosen
    assert covered == (1 << path_count) - 1
    for control, load in result.dual_load.items():
        assert load <= costs[control]


@settings(max_examples=300, deadline=None)
@given(data=st.data())
def test_300_random_small_feeds_match_brute_force(data):
    reach_a1 = data.draw(st.booleans())
    reach_a2 = data.draw(st.booleans())
    admin_a1 = data.draw(st.booleans())
    admin_a2 = data.draw(st.booleans())
    member_a2 = data.draw(st.booleans())
    allow_a2 = data.draw(st.booleans())
    control_costs = [data.draw(st.integers(min_value=0, max_value=5)) for _ in range(8)]
    feed_data = {
        "accounts": [{"id": "a1"}, {"id": "a2"}],
        "hosts": [
            {
                "id": "h1",
                "reachable_accounts": [
                    account for account, enabled in (("a1", reach_a1), ("a2", reach_a2)) if enabled
                ],
                "local_admin_accounts": [
                    account for account, enabled in (("a1", admin_a1), ("a2", admin_a2)) if enabled
                ],
            }
        ],
        "groups": [
            {
                "id": "g1",
                "members": ["a1"] + (["a2"] if member_a2 else []),
            }
        ],
        "shares": [
            {
                "id": "s1",
                "host": "h1",
                "allowed_accounts": ["a1"] + (["a2"] if allow_a2 else []),
                "allowed_groups": ["g1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {
                "id": "c-disable-a1",
                "type": "disable_account",
                "account": "a1",
                "cost": control_costs[0],
            },
            {
                "id": "c-disable-a2",
                "type": "disable_account",
                "account": "a2",
                "cost": control_costs[1],
            },
            {
                "id": "c-segment-h1",
                "type": "segment_host",
                "host": "h1",
                "cost": control_costs[2],
            },
            {
                "id": "c-remove-a1",
                "type": "remove_membership",
                "account": "a1",
                "group": "g1",
                "cost": control_costs[3],
            },
            {
                "id": "c-remove-a2",
                "type": "remove_membership",
                "account": "a2",
                "group": "g1",
                "cost": control_costs[4],
            },
            {
                "id": "c-share-group",
                "type": "remove_share_access",
                "principal": "g1",
                "share": "s1",
                "cost": control_costs[5],
            },
            {
                "id": "c-share-a1",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s1",
                "cost": control_costs[6],
            },
            {
                "id": "c-share-a2",
                "type": "remove_share_access",
                "principal": "a2",
                "share": "s1",
                "cost": control_costs[7],
            },
        ],
    }
    feed = parse_feed(feed_data)
    run = solve_feed(feed, max_paths=200, max_depth=12)
    assert run.result.status == "optimal"
    paths = run.paths.paths
    assert paths

    controls = run.controls
    best = None
    for subset in range(1 << len(controls)):
        removed = set()
        total = 0
        for index, control in enumerate(controls):
            if subset >> index & 1:
                total += control.cost
                removed.update(run.index.by_control.get(control.id, ()))
        if all(any(edge in removed for edge in path.edges) for path in paths) and (
            best is None or total < best
        ):
            best = total
    assert best is not None
    assert run.total_cost == best


@settings(max_examples=500, deadline=None)
@given(data=st.data())
def test_planner_invariants_never_break(data):
    path_count = data.draw(st.integers(min_value=1, max_value=8))
    control_count = data.draw(st.integers(min_value=1, max_value=7))
    coverage = [0] * control_count
    for path in range(path_count):
        for control in range(control_count):
            if data.draw(st.booleans()):
                coverage[control] |= 1 << path
    for path in range(path_count):
        if not any(coverage[control] >> path & 1 for control in range(control_count)):
            control = data.draw(st.integers(min_value=0, max_value=control_count - 1))
            coverage[control] |= 1 << path
    costs = [data.draw(st.integers(min_value=0, max_value=6)) for _ in range(control_count)]
    requirements = []
    for control in range(control_count):
        deps = []
        for dependency in range(control):
            if data.draw(st.booleans()):
                deps.append(dependency)
        requirements.append(deps)

    ids = [f"c{index:02d}" for index in range(control_count)]
    result = solve_instance(ids, costs, coverage, path_count, requirements=requirements)

    # Chosen indices are unique (no double use of a step).
    assert len(result.chosen) == len(set(result.chosen))

    # Dependency closure: a chosen step implies its dependencies.
    chosen_set = set(result.chosen)
    for control in result.chosen:
        for dependency in requirements[control]:
            assert dependency in chosen_set, "step used without allowed dependency"

    # Every path is closed by at least one chosen step (no uncovered target).
    if result.status == "optimal":
        covered = 0
        for control in result.chosen:
            covered |= coverage[control]
        assert covered == (1 << path_count) - 1

    # Plan cost never below the minimum of its steps.
    if result.chosen:
        min_step = min(costs[c] for c in result.chosen)
        assert result.total_cost >= min_step

    # Cost never below lower bound.
    assert result.lower_bound <= result.total_cost

    # No path counted twice in coverage accounting: union size equals path_count.
    if result.chosen:
        assert bin(covered).count("1") == path_count
