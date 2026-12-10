import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli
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
        },
        "t",
    )


def test_render_solve_no_witness():
    feed = _feed()
    run = solve_feed(feed)
    text = render_solve(run, show_witness=False)
    assert "CUTPROOF" in text


def test_render_verify_fail():
    feed = _feed()
    run = solve_feed(feed)
    payload = plan_payload(run)
    payload["total_cost"] = 999
    report = verify_plan(feed, payload)
    text = render_verify(report, "p.json")
    assert "FAIL" in text


def test_render_verify_pass():
    feed = _feed()
    run = solve_feed(feed)
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    text = render_verify(report, "p.json")
    assert "PASS" in text


def test_cli_main_no_args():
    old = sys.argv
    sys.argv = ["cutproof"]
    try:
        try:
            cli.main()
        except SystemExit as e:
            assert e.code in (0, 2)
    finally:
        sys.argv = old
