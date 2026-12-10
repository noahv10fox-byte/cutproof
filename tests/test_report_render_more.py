import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload, render_solve, render_verify
from cutproof.solver import solve_feed


def _tmp():
    return tempfile.mkdtemp()


def _feed():
    return parse_feed(
        {
            "accounts": [{"id": "u1", "name": "u1"}],
            "hosts": [{"id": "h1", "name": "H1"}],
            "groups": [],
            "shares": [
                {
                    "id": "s1",
                    "path": "H1/s1",
                    "host": "h1",
                    "allowed_accounts": ["u1"],
                    "sensitive": True,
                }
            ],
            "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 5}],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
        },
        "t",
    )


def test_render_uncertainty():
    feed = _feed()
    run = solve_feed(feed, metric="risk", uncertainty=0.1, seed=7)
    text = render_solve(run, show_witness=True)
    assert (
        "uncertainty" in text.lower()
        or "IC" in text
        or "p5" in text
        or "Monte" in text
        or "worst" in text.lower()
    )


def test_render_scope_warning():
    feed = _feed()
    run = solve_feed(feed, max_paths=1)
    text = render_solve(run, show_witness=False)
    assert "WARNING" in text or "scope" in text.lower()


def test_render_signed_verify():
    feed = _feed()
    run = solve_feed(feed)
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    text = render_verify(report, "p.json")
    assert "PASS" in text or "FAIL" in text
