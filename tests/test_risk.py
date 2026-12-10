from __future__ import annotations

import copy

import pytest

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload, render_solve
from cutproof.solver import solve_feed

RISK_FEED = {
    "accounts": [{"id": "a1"}],
    "hosts": [{"id": "h1"}],
    "groups": [],
    "shares": [
        {
            "id": "s1",
            "host": "h1",
            "allowed_accounts": ["a1"],
            "sensitive": True,
        }
    ],
    "controls": [
        {
            "id": "c1",
            "type": "remove_share_access",
            "principal": "a1",
            "share": "s1",
            "cost": 150,
        }
    ],
    "risk": {
        "start_probability": {"a1": 0.5},
        "impact": {"s1": 200},
    },
}


def test_risk_acceptance_trades_control_cost_for_expected_loss():
    feed = parse_feed(copy.deepcopy(RISK_FEED))
    run = solve_feed(feed, metric="risk")
    assert run.total_cost == 100
    assert run.lower_bound == 100
    assert run.accepted_cost == 100
    assert len(run.accepted) == 1
    assert run.selected == ()
    assert run.scope_complete is True
    assert "Accepted risk" in render_solve(run)

    plan = plan_payload(run)
    assert plan["metric"] == "risk"
    assert plan["accepted"][0]["risk"] == "100"
    report = verify_plan(feed, plan)
    assert report.ok is True, report.problems
    assert report.optimal_confirmed is True


def test_risk_mode_prefers_a_cheaper_control():
    data = copy.deepcopy(RISK_FEED)
    data["controls"][0]["cost"] = 40
    feed = parse_feed(data)
    run = solve_feed(feed, metric="risk")
    assert run.total_cost == 40
    assert run.accepted == ()
    assert [control.id for control in run.selected] == ["c1"]
    report = verify_plan(feed, plan_payload(run))
    assert report.ok is True, report.problems


def test_cost_mode_does_not_accept_risk():
    feed = parse_feed(copy.deepcopy(RISK_FEED))
    run = solve_feed(feed)
    assert run.total_cost == 150
    assert run.accepted == ()
    assert [control.id for control in run.selected] == ["c1"]


def test_risk_mode_needs_the_risk_model(minimal_feed):
    feed = parse_feed(minimal_feed)
    with pytest.raises(ValueError, match="RISK_MODEL"):
        solve_feed(feed, metric="risk")


def test_bad_probability_is_rejected(minimal_feed):
    minimal_feed["risk"] = {
        "start_probability": {"a1": 1.5},
        "impact": {"s1": 10},
    }
    with pytest.raises(ValueError, match="FEED_RISK"):
        parse_feed(minimal_feed)
