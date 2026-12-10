from __future__ import annotations

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def test_verifier_confirms_a_plan_without_a_tight_dual():
    # Five paths; the dual bound is 8 but the integer optimum is 12.
    feed = parse_feed(
        {
            "accounts": [{"id": "a1"}, {"id": "a2"}],
            "hosts": [
                {
                    "id": "h1",
                    "reachable_accounts": ["a2"],
                    "local_admin_accounts": ["a1", "a2"],
                }
            ],
            "groups": [{"id": "g1", "members": ["a1", "a2"]}],
            "shares": [
                {
                    "id": "s1",
                    "host": "h1",
                    "allowed_accounts": ["a1"],
                    "allowed_groups": ["g1"],
                    "sensitive": True,
                }
            ],
            "controls": [
                {"id": "c1", "type": "disable_account", "account": "a1", "cost": 6},
                {"id": "c2", "type": "disable_account", "account": "a2", "cost": 6},
                {"id": "c3", "type": "segment_host", "host": "h1", "cost": 5},
                {
                    "id": "c4",
                    "type": "remove_membership",
                    "account": "a1",
                    "group": "g1",
                    "cost": 4,
                },
                {
                    "id": "c5",
                    "type": "remove_membership",
                    "account": "a2",
                    "group": "g1",
                    "cost": 2,
                },
                {
                    "id": "c6",
                    "type": "remove_share_access",
                    "principal": "g1",
                    "share": "s1",
                    "cost": 3,
                },
                {
                    "id": "c7",
                    "type": "remove_share_access",
                    "principal": "a1",
                    "share": "s1",
                    "cost": 5,
                },
                {
                    "id": "c8",
                    "type": "remove_share_access",
                    "principal": "a2",
                    "share": "s1",
                    "cost": 2,
                },
            ],
        }
    )
    run = solve_feed(feed, max_paths=200)
    assert run.result.proof == "search"
    assert run.total_cost == 12
    assert run.lower_bound == 8
    plan = plan_payload(run)
    report = verify_plan(feed, plan)
    assert report.ok is True, report.problems
    assert report.optimal_confirmed is True
    assert report.optimality_method == "independent search"
    assert report.recomputed_optimum == 12
