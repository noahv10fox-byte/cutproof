"""Property: a manipulated plan is never accepted by verify.

Every mutation keeps the plan hash valid (it is recomputed after the edit), so
the rejection must come from a semantic check, not from the integrity hash.
"""

from __future__ import annotations

import copy
from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.fingerprint import document_hash
from cutproof.report import plan_payload
from cutproof.solver import solve_feed

FEED = {
    "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
    "hosts": [{"id": "h1", "name": "H1"}],
    "groups": [],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        },
        {
            "id": "s2",
            "path": "H1/s2",
            "host": "h1",
            "allowed_accounts": ["u2"],
            "sensitive": True,
        },
    ],
    "controls": [
        {"id": "dis_u1", "type": "disable_account", "account": "u1", "cost": 100},
        {"id": "dis_u2", "type": "disable_account", "account": "u2", "cost": 1},
        {"id": "seg_h1", "type": "segment_host", "host": "h1", "cost": 500},
    ],
    "risk": {
        "start_probability": {"u1": "1/2", "u2": "9/10"},
        "impact": {"s1": 20, "s2": 20},
    },
}

MUTATIONS = (
    "remove_control",
    "change_control_cost",
    "change_total_cost",
    "lower_risk",
    "raise_risk",
    "add_control",
    "add_unknown_control",
    "duplicate_control",
    "drop_accepted",
    "add_accepted",
)


def _plan():
    feed = parse_feed(copy.deepcopy(FEED), "feed.json")
    plan = plan_payload(solve_feed(feed, metric="risk"))
    assert plan["optimal"] is True
    assert plan["selected"], "the fixture must select at least one control"
    assert plan["accepted"], "the fixture must accept at least one risk"
    return feed, plan


def _rehash(plan):
    plan.pop("plan_sha256", None)
    plan.pop("signature", None)
    plan["plan_sha256"] = document_hash(plan)
    return plan


def _mutate(plan, mutation, amount):
    plan = copy.deepcopy(plan)
    if mutation == "remove_control":
        plan["selected"].pop()
    elif mutation == "change_control_cost":
        plan["selected"][0]["cost"] = plan["selected"][0]["cost"] + amount
    elif mutation == "change_total_cost":
        plan["total_cost"] = str(Fraction(str(plan["total_cost"])) + amount)
    elif mutation == "lower_risk":
        old = Fraction(str(plan["accepted"][0]["risk"]))
        plan["accepted"][0]["risk"] = str(max(Fraction(0), old - Fraction(amount, 10)))
    elif mutation == "raise_risk":
        old = Fraction(str(plan["accepted"][0]["risk"]))
        plan["accepted"][0]["risk"] = str(old + Fraction(amount, 10))
    elif mutation == "add_control":
        plan["selected"].append(
            {"id": "seg_h1", "type": "segment_host", "cost": 500, "covers_paths": 0}
        )
    elif mutation == "add_unknown_control":
        plan["selected"].append({"id": f"ghost{amount}", "type": "disable_account", "cost": 1})
    elif mutation == "duplicate_control":
        plan["selected"].append(copy.deepcopy(plan["selected"][0]))
    elif mutation == "drop_accepted":
        plan["accepted"].pop()
    elif mutation == "add_accepted":
        plan["accepted"].append({"edges": [f"ghost-edge-{amount}"], "risk": "1"})
    else:  # pragma: no cover - the strategy only draws known names
        raise AssertionError(mutation)
    return _rehash(plan)


@settings(max_examples=200, deadline=None)
@given(mutation=st.sampled_from(MUTATIONS), amount=st.integers(min_value=1, max_value=9))
def test_any_mutation_is_rejected_with_a_reason(mutation, amount):
    feed, plan = _plan()
    mutated = _mutate(plan, mutation, amount)
    report = verify_plan(feed, mutated)
    assert report.ok is False, f"{mutation} was accepted"
    assert report.problems, f"{mutation} was rejected without a problem message"


def test_the_untouched_plan_is_accepted():
    feed, plan = _plan()
    report = verify_plan(feed, plan)
    assert report.ok is True, report.problems


def test_removing_a_control_reports_surviving_paths():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "remove_control", 1))
    assert any("survive" in problem for problem in report.problems)


def test_changing_a_control_cost_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "change_control_cost", 5))
    assert any("lists cost" in problem for problem in report.problems)


def test_changing_the_total_cost_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "change_total_cost", 1))
    assert any("plan claims cost" in problem for problem in report.problems)


def test_understating_risk_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "lower_risk", 5))
    assert any("does not match feed risk" in problem for problem in report.problems)


def test_adding_a_control_that_was_not_selected_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "add_control", 1))
    assert any("plan claims cost" in problem for problem in report.problems)


def test_adding_an_unknown_control_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "add_unknown_control", 1))
    assert any("does not exist" in problem for problem in report.problems)


def test_duplicating_a_control_is_reported():
    feed, plan = _plan()
    report = verify_plan(feed, _mutate(plan, "duplicate_control", 1))
    assert any("more than once" in problem for problem in report.problems)
