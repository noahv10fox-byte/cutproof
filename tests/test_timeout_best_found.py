import sys

sys.path.insert(0, "src")
from cutproof.feed import default_starts, default_targets, parse_feed
from cutproof.solver import solve_feed

_GAP_FEED = {
    "accounts": [
        {"id": "a0", "name": "a0"},
        {"id": "a1", "name": "a1"},
        {"id": "a2", "name": "a2"},
        {"id": "a3", "name": "a3"},
    ],
    "hosts": [
        {
            "id": "h0",
            "name": "H0",
            "reachable_accounts": ["a2", "a2"],
            "local_admin_accounts": ["a1"],
        },
        {
            "id": "h1",
            "name": "H1",
            "reachable_accounts": ["a1", "a2"],
            "local_admin_accounts": ["a0"],
        },
    ],
    "groups": [],
    "shares": [
        {"id": "s0", "path": "//h0/s0", "host": "h1", "allowed_accounts": ["a0"], "sensitive": True}
    ],
    "controls": [
        {"id": "dis0", "type": "disable_account", "account": "a0", "cost": 16},
        {"id": "dis1", "type": "disable_account", "account": "a1", "cost": 16},
        {"id": "dis2", "type": "disable_account", "account": "a2", "cost": 24},
        {"id": "dis3", "type": "disable_account", "account": "a3", "cost": 13},
        {"id": "seg0", "type": "segment_host", "host": "h0", "cost": 30},
        {"id": "seg1", "type": "segment_host", "host": "h1", "cost": 6},
        {
            "id": "rev0_0",
            "type": "remove_share_access",
            "principal": "a0",
            "share": "s0",
            "cost": 13,
        },
        {
            "id": "rev0_1",
            "type": "remove_share_access",
            "principal": "a1",
            "share": "s0",
            "cost": 9,
        },
        {
            "id": "rev0_2",
            "type": "remove_share_access",
            "principal": "a2",
            "share": "s0",
            "cost": 10,
        },
        {
            "id": "rev0_3",
            "type": "remove_share_access",
            "principal": "a3",
            "share": "s0",
            "cost": 3,
        },
    ],
}


def _hard_feed():
    return _GAP_FEED


def test_budget_limit_returns_best_found_with_honest_optimal_flag():
    f = parse_feed(_hard_feed(), "t")
    r = solve_feed(
        f,
        default_starts(f),
        default_targets(f),
        max_paths=100,
        max_depth=8,
        time_limit=30,
        budget_nodes=1,
    )
    # best found is a valid cut and never below the lower bound
    assert r.total_cost >= r.lower_bound
    assert r.total_cost > 0
    # optimal flag is honest: if not optimal, status shows why
    if not r.result.optimal:
        assert r.result.status in ("budget_exhausted", "timeout")
    else:
        assert r.result.status == "optimal"
        assert r.total_cost == r.lower_bound


def test_full_search_returns_optimal():
    f = parse_feed(_hard_feed(), "t")
    r = solve_feed(
        f,
        default_starts(f),
        default_targets(f),
        max_paths=100,
        max_depth=8,
        time_limit=30,
        budget_nodes=200000,
    )
    assert r.result.optimal is True
    assert r.result.status == "optimal"
    assert r.total_cost == r.lower_bound
