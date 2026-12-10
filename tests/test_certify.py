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


def test_valid_plan_is_confirmed(example_feed):
    report = verify_plan(example_feed, _payload(example_feed))
    assert report.ok is True
    assert report.cut_valid is True
    assert report.cost_matches is True
    assert report.optimal_claimed is True
    assert report.optimal_confirmed is True
    assert report.recomputed_cost == 16
    assert len(report.residual) == 1
    assert report.problems == []


def test_removing_a_control_leaves_a_counterexample(example_feed):
    payload = _payload(example_feed)
    payload["selected"] = payload["selected"][1:]
    payload["total_cost"] = sum(entry["cost"] for entry in payload["selected"])
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert report.cut_valid is False
    assert report.surviving_closable
    assert any("survive" in problem for problem in report.problems)


def test_cost_mismatch_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["total_cost"] += 1
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert report.cost_matches is False


def test_unknown_control_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["selected"].append({"id": "c-does-not-exist", "cost": 1})
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("does not exist" in problem for problem in report.problems)


def test_stale_path_count_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["paths"]["total"] += 1
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert report.paths_match is False


def test_plan_without_optimality_claim_only_needs_a_valid_cut(example_feed):
    payload = _payload(example_feed)
    payload["optimal"] = False
    payload["proof"] = "none"
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is True
    assert report.optimal_claimed is False


def test_plan_json_is_copyable(example_feed):
    payload = _payload(example_feed)
    clone = copy.deepcopy(payload)
    assert clone["total_cost"] == 16
    assert clone["settings"]["targets"]
    assert clone["fingerprint"] == payload["fingerprint"]


def test_changed_feed_breaks_the_fingerprint(example_feed):
    payload = _payload(example_feed)
    example_feed.controls[0].cost += 1
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert report.fingerprint_match is False
    assert any("fingerprint" in problem for problem in report.problems)


def test_old_plan_without_fingerprint_warns(example_feed):
    payload = _payload(example_feed)
    payload.pop("fingerprint")
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is True
    assert report.fingerprint_match is None
    assert any("fingerprint" in warning for warning in report.warnings)


def test_missing_required_control_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["settings"]["require"] = ["c-disable-maria"]
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("required control" in problem for problem in report.problems)


def test_selected_excluded_control_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["settings"]["exclude"] = ["c-laps-file01"]
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("excluded control" in problem for problem in report.problems)


def test_complete_claim_over_capped_paths_fails(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        max_paths=5,
    )
    payload = plan_payload(run)
    assert payload["scope_complete"] is False
    payload["scope_complete"] = True
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("capped" in problem for problem in report.problems)
