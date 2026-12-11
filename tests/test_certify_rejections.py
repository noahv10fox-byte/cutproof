"""Verify must reject a tampered plan with a specific problem message."""

from __future__ import annotations

import copy

import pytest

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed

FEED = {
    "accounts": [{"id": "u1", "name": "u1"}],
    "hosts": [{"id": "h1", "name": "H1"}],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        }
    ],
    "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 1}],
}


@pytest.fixture
def feed():
    return parse_feed(FEED, "feed.json")


@pytest.fixture
def plan(feed):
    return copy.deepcopy(plan_payload(solve_feed(feed)))


def _problems(feed, plan):
    return verify_plan(feed, plan).problems


def test_generated_plan_verifies(feed, plan):
    report = verify_plan(feed, plan)
    assert report.ok is True
    assert report.problems == []


def test_plan_must_be_an_object(feed):
    assert verify_plan(feed, []).problems == ["plan must be a JSON object"]


def test_schema_and_hash_mismatches(feed, plan):
    plan["schema_version"] = "0.9"
    assert any("schema_version" in p for p in _problems(feed, plan))

    plan = copy.deepcopy(plan)
    plan["feed_sha256"] = "0" * 64
    assert any("feed SHA-256" in p for p in _problems(feed, plan))

    plan = copy.deepcopy(plan)
    plan.pop("feed_sha256")
    assert any("feed SHA-256" in p for p in _problems(feed, plan))

    plan = copy.deepcopy(plan)
    plan.pop("plan_sha256")
    assert any("plan SHA-256" in p for p in _problems(feed, plan))


def test_missing_settings_is_rejected(feed, plan):
    plan["settings"] = "nope"
    assert "plan has no settings object" in _problems(feed, plan)


def test_metric_must_be_known(feed, plan):
    plan["settings"]["metric"] = "nope"
    assert any("settings.metric must be" in p for p in _problems(feed, plan))


def test_plan_and_settings_metric_must_agree(feed, plan):
    plan["metric"] = "risk"
    assert any("disagree" in p for p in _problems(feed, plan))


def test_settings_starts_must_be_a_list(feed, plan):
    plan["settings"]["starts"] = "u1"
    assert any("settings.starts must be a list" in p for p in _problems(feed, plan))


def test_settings_targets_must_be_a_list(feed, plan):
    plan["settings"]["targets"] = [1]
    assert any("settings.targets must be a list" in p for p in _problems(feed, plan))


def test_settings_numbers_must_be_positive(feed, plan):
    plan["settings"]["max_paths"] = 0
    assert any("settings.max_paths must be a positive integer" in p for p in _problems(feed, plan))

    plan = copy.deepcopy(plan)
    plan["settings"]["time_limit"] = 0
    assert any("settings.time_limit must be a positive number" in p for p in _problems(feed, plan))


def test_plan_paths_must_be_an_object(feed, plan):
    plan["paths"] = []
    assert any("plan.paths is missing" in p for p in _problems(feed, plan))


def test_incomplete_scope_is_a_warning(feed, plan):
    plan["scope_incomplete"] = True
    report = verify_plan(feed, plan)
    assert any("scope is incomplete" in w for w in report.warnings)


def test_missing_fingerprint_is_a_warning(feed, plan):
    plan.pop("fingerprint")
    report = verify_plan(feed, plan)
    assert any("no fingerprint" in w for w in report.warnings)


def test_wrong_total_cost_is_rejected(feed, plan):
    plan["total_cost"] = "999"
    assert any("plan claims cost" in p for p in _problems(feed, plan))


def test_selected_entries_are_checked(feed, plan):
    plan["selected"] = "nope"
    assert any("plan.selected must be a list" in p for p in _problems(feed, plan))

    plan["selected"] = [5]
    assert any("not a control id" in p for p in _problems(feed, plan))

    plan["selected"] = [{"id": "c1"}, {"id": "c1"}]
    assert any("more than once" in p for p in _problems(feed, plan))

    plan["selected"] = [{"id": "ghost"}]
    assert any("does not exist" in p for p in _problems(feed, plan))


def test_accepted_entries_are_checked(feed, plan):
    plan["accepted"] = "nope"
    assert any("plan.accepted must be a list" in p for p in _problems(feed, plan))

    plan["accepted"] = [{"edges": "nope"}]
    assert any("metric is not 'risk'" in p for p in _problems(feed, plan))
