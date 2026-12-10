from __future__ import annotations

import copy

from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets
from cutproof.fingerprint import document_hash
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def _payload(example_feed):
    run = solve_feed(example_feed, default_starts(example_feed), default_targets(example_feed))
    return plan_payload(run)


def _resign(payload):
    payload.pop("plan_sha256", None)
    payload["plan_sha256"] = document_hash(payload)
    return payload


def test_non_object_plan_is_rejected(example_feed):
    report = verify_plan(example_feed, [])
    assert report.ok is False
    assert report.problems


def test_missing_settings_is_rejected(example_feed):
    payload = _payload(example_feed)
    payload.pop("settings")
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False


def test_selected_must_be_a_list(example_feed):
    payload = _payload(example_feed)
    payload["selected"] = "c-laps-file01"
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False


def test_duplicate_selection_is_rejected(example_feed):
    payload = _payload(example_feed)
    payload["selected"].append(copy.deepcopy(payload["selected"][0]))
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("more than once" in problem for problem in report.problems)


def test_scope_override_is_rejected(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        max_paths=5,
    )
    payload = plan_payload(run)
    payload["scope_complete"] = True
    payload["scope_incomplete"] = False
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("complete scope" in problem for problem in report.problems)


def test_bad_dual_is_rejected(example_feed):
    payload = _payload(example_feed)
    payload["certificate"]["dual_paths"][0]["y"] = "999999"
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("dual" in problem.lower() for problem in report.problems)


def test_missing_dual_paths_is_rejected(example_feed):
    payload = _payload(example_feed)
    payload["certificate"].pop("dual_paths")
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False
