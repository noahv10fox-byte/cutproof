import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.certify import verify_plan
from cutproof.controls import build_control_index
from cutproof.feed import parse_feed
from cutproof.graph import build_graph
from cutproof.paths import enumerate_paths
from cutproof.report import plan_payload, render_analyze, render_solve, render_verify
from cutproof.solver import solve_feed


def _feed():
    return parse_feed(
        {
            "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
            "hosts": [
                {
                    "id": "h1",
                    "name": "H1",
                    "reachable_accounts": ["u1", "u2"],
                    "local_admin_accounts": ["u2"],
                }
            ],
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
            "controls": [
                {"id": "c1", "type": "disable_account", "account": "u1", "cost": 5},
                {"id": "c2", "type": "disable_account", "account": "u2", "cost": 10},
            ],
            "risk": {"start_probability": {"u1": 0.5, "u2": 0.2}, "impact": {"s1": 100}},
        },
        "t",
    )


def test_render_solve_witness():
    feed = _feed()
    run = solve_feed(feed)
    text = render_solve(run, show_witness=True)
    assert "CUTPROOF" in text


def test_render_analyze_text():
    feed = _feed()
    graph = build_graph(feed)
    pathset = enumerate_paths(graph, ["u1", "u2"], ["s1"])
    index = build_control_index(graph, feed.controls)
    text = render_analyze(feed, graph, pathset, feed.controls, index)
    assert "CUTPROOF" in text


def test_render_verify_text():
    feed = _feed()
    run = solve_feed(feed)
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    text = render_verify(report, "plan.json")
    assert "PASS" in text or "FAIL" in text
