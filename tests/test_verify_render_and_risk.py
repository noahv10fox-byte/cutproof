"""Verification of plans with accepted risk and with an incomplete scope."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets, load_feed, parse_feed
from cutproof.report import plan_payload, render_verify
from cutproof.solver import solve_feed

RISK = json.loads((ROOT / "examples" / "risk.json").read_text(encoding="utf-8"))


def _run(path, feed=None, **kwargs):
    loaded = parse_feed(feed, path) if feed is not None else load_feed(path)
    return loaded, solve_feed(loaded, default_starts(loaded), default_targets(loaded), **kwargs)


def _accepted_plan():
    feed = json.loads(json.dumps(RISK))
    feed["controls"][0]["cost"] = 500
    loaded, run = _run("expensive.json", feed, metric="risk")
    return loaded, run, plan_payload(run)


def test_a_plan_that_accepts_risk_verifies():
    feed, run, payload = _accepted_plan()
    assert run.accepted

    report = verify_plan(feed, payload)

    assert report.ok, report.problems
    assert report.optimal_confirmed


def test_changing_the_accepted_risk_fails_verification():
    feed, _run_value, payload = _accepted_plan()
    payload["accepted"][0]["risk"] = "1"

    report = verify_plan(feed, payload)

    assert not report.ok
    assert any("does not match feed risk" in problem for problem in report.problems)


def test_a_path_cannot_be_cut_and_accepted_at_the_same_time():
    feed, run = _run(str(ROOT / "examples" / "risk.json"), metric="risk")
    payload = plan_payload(run)
    assert run.selected and not run.accepted
    payload["accepted"] = [
        {"edges": list(run.solver_paths[0].edges), "risk": "100"},
    ]

    report = verify_plan(feed, payload)

    assert any("both cut and marked as accepted risk" in problem for problem in report.problems)


def test_a_plan_cannot_claim_a_complete_scope_over_a_capped_enumeration():
    feed, run = _run(str(ROOT / "examples" / "realistic-network.json"), max_paths=1)
    payload = plan_payload(run)
    assert payload["scope_incomplete"]
    payload["scope_complete"] = True

    report = verify_plan(feed, payload)
    text = render_verify(report, "plan.json")

    assert any("capped, depth-limited or timed out" in problem for problem in report.problems)
    assert "scope       : incomplete" in text


def test_verify_text_says_when_the_plan_claims_no_optimality():
    feed, run = _run(str(ROOT / "examples" / "risk.json"))
    payload = plan_payload(run)
    payload["optimal"] = False

    text = render_verify(verify_plan(feed, payload), "plan.json")

    assert "optimality  : not claimed by the plan" in text


def test_verify_text_lists_many_surviving_paths_with_a_count():
    feed, run = _run(str(ROOT / "examples" / "posture.json"))
    payload = plan_payload(run)
    payload["selected"] = []
    payload["total_cost"] = 0

    report = verify_plan(feed, payload)
    text = render_verify(report, "plan.json")

    assert len(report.surviving_closable) > 5
    assert "more" in text
    assert "cuttable path(s) survive" in text
