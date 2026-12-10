from __future__ import annotations

import copy

import pytest

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed, solve_instance


def test_dependency_closure_is_selected_and_paid_once():
    result = solve_instance(["a", "b"], [1, 1], [0b01, 0b10], 2, requirements=[[1], []])
    assert result.status == "optimal"
    assert result.total_cost == 2
    assert set(result.chosen) == {0, 1}
    assert result.proof == "bound"


def test_dependency_cycle_is_closed():
    result = solve_instance(["a", "b"], [1, 1], [0b01, 0b10], 2, requirements=[[1], [0]])
    assert result.status == "optimal"
    assert result.total_cost == 2
    assert set(result.chosen) == {0, 1}


def test_preselected_dependency_is_not_charged_twice():
    result = solve_instance(
        ["a", "b"],
        [1, 5],
        [0b01, 0b10],
        2,
        requirements=[[1], []],
        pre_selected=[1],
    )
    assert result.status == "optimal"
    assert result.total_cost == 1
    assert result.chosen == (0,)


def test_feed_level_requires_adds_the_dependency(minimal_feed):
    data = copy.deepcopy(minimal_feed)
    data["controls"].append(
        {
            "id": "c2",
            "type": "remove_membership",
            "account": "a1",
            "group": "g1",
            "cost": 5,
            "requires": ["c1"],
        }
    )
    feed = parse_feed(data)
    run = solve_feed(feed, require=["c2"])
    selected = {control.id for control in run.selected}
    assert selected == {"c1", "c2"}
    assert run.required_cost == 6
    assert run.total_cost == 6
    assert run.result.optimal is True

    plan = plan_payload(run)
    report = verify_plan(feed, plan)
    assert report.ok is True, report.problems


def test_verifier_rejects_a_missing_dependency(minimal_feed):
    data = copy.deepcopy(minimal_feed)
    data["controls"].append(
        {
            "id": "c2",
            "type": "remove_membership",
            "account": "a1",
            "group": "g1",
            "cost": 5,
            "requires": ["c1"],
        }
    )
    feed = parse_feed(data)
    run = solve_feed(feed, require=["c2"])
    plan = plan_payload(run)
    plan["selected"] = [entry for entry in plan["selected"] if entry["id"] != "c1"]
    plan["total_cost"] = sum(entry["cost"] for entry in plan["selected"])
    plan.pop("plan_sha256", None)
    from cutproof.fingerprint import document_hash

    plan["plan_sha256"] = document_hash(plan)
    report = verify_plan(feed, plan)
    assert report.ok is False
    assert any("requires" in problem for problem in report.problems)


def test_missing_dependency_is_a_feed_error(minimal_feed):
    minimal_feed["controls"][0]["requires"] = ["does-not-exist"]
    with pytest.raises(ValueError, match="FEED_REQUIRES"):
        parse_feed(minimal_feed)


def test_excluding_a_dependency_is_rejected(minimal_feed):
    data = copy.deepcopy(minimal_feed)
    data["controls"].append(
        {
            "id": "c2",
            "type": "remove_membership",
            "account": "a1",
            "group": "g1",
            "cost": 5,
            "requires": ["c1"],
        }
    )
    feed = parse_feed(data)
    with pytest.raises(ValueError, match="requires unavailable"):
        solve_feed(feed, exclude=["c1"])
