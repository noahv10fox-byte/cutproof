from __future__ import annotations

from fractions import Fraction

from cutproof.solver import solve_instance

# 3 paths, 2 controls. The broad control closes all three for 5. A naive
# greedy picks the cheap narrow control first, then still has to buy the
# broad one: 2 + 5 = 7. The exact answer is 5, so greedy loses 2.
IDS = ["narrow", "broad"]
COSTS = [2, 5]
COVERAGE = [0b011, 0b111]


def _naive_greedy(ids, costs, coverage, path_count):
    remaining = (1 << path_count) - 1
    chosen = []
    total = 0
    while remaining:
        best = None
        best_key = None
        for index, mask in enumerate(coverage):
            newly = bin(mask & remaining).count("1")
            if not newly:
                continue
            key = (Fraction(costs[index], newly), costs[index], ids[index])
            if best_key is None or key < best_key:
                best_key = key
                best = index
        assert best is not None
        chosen.append(ids[best])
        total += costs[best]
        remaining &= ~coverage[best]
    return chosen, total


def test_exact_plan_beats_naive_greedy():
    greedy, greedy_cost = _naive_greedy(IDS, COSTS, COVERAGE, 3)
    exact = solve_instance(IDS, COSTS, COVERAGE, 3)
    assert greedy == ["narrow", "broad"]
    assert greedy_cost == 7
    assert exact.status == "optimal"
    assert exact.total_cost == 5
    assert exact.total_cost < greedy_cost
    assert greedy_cost - exact.total_cost == 2
