from cutproof.feed import parse_feed
from cutproof.solver import solve_feed


def _base_feed():
    # Control costs 40. Risk is start_prob * impact.
    # At 0.5 prob, impact 100 => risk 50 > 40 (buy control).
    # At 0.2 prob, impact 100 => risk 20 < 40 (accept risk).
    return {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1-share",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {
                "id": "c-disable",
                "type": "disable_account",
                "account": "u1",
                "cost": 40,
            }
        ],
        "risk": {"start_probability": {"u1": 0.35}, "impact": {"s1": 100}},
    }


def test_uncertainty_reports_worst_and_favorable():
    feed = parse_feed(_base_feed(), "t")
    run = solve_feed(feed, metric="risk", uncertainty=0.10)
    assert run.uncertainty == 0.10
    assert run.worst_case_cost is not None
    assert run.favorable_cost is not None
    # worst case should be >= favorable case
    assert run.worst_case_cost >= run.favorable_cost


def test_uncertainty_detects_unstable_plan():
    # At 0.35 risk = 35 < 40 => accept risk. At +25% prob becomes 0.4375 risk=43.75 > 40 => buy control.
    feed = parse_feed(_base_feed(), "t")
    run = solve_feed(feed, metric="risk", uncertainty=0.25)
    assert run.plan_stable is False
