from __future__ import annotations

import random

import pytest

from cutproof.solver import solve_instance

pytestmark = pytest.mark.slow


def test_medium_instance_matches_ilp():
    pulp = pytest.importorskip("pulp")
    rng = random.Random(20261210)
    path_count = 24
    control_count = 16
    coverage = [0] * control_count
    for path in range(path_count):
        for control in range(control_count):
            if rng.random() < 0.22:
                coverage[control] |= 1 << path
    for path in range(path_count):
        if not any(coverage[control] >> path & 1 for control in range(control_count)):
            coverage[rng.randrange(control_count)] |= 1 << path
    costs = [rng.randint(1, 9) for _ in range(control_count)]
    ids = [f"c{index:02d}" for index in range(control_count)]

    result = solve_instance(ids, costs, coverage, path_count)
    assert result.status == "optimal"

    problem = pulp.LpProblem("cutproof", pulp.LpMinimize)
    variables = [pulp.LpVariable(f"x{index}", cat="Binary") for index in range(control_count)]
    problem += pulp.lpSum(costs[index] * variables[index] for index in range(control_count))
    for path in range(path_count):
        problem += (
            pulp.lpSum(
                variables[index] for index in range(control_count) if coverage[index] >> path & 1
            )
            >= 1
        )
    status = problem.solve(pulp.PULP_CBC_CMD(msg=False))
    assert pulp.LpStatus[status] == "Optimal"
    ilp_cost = round(pulp.value(problem.objective))
    assert result.total_cost == ilp_cost
