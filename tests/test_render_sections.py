import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.feed import parse_feed
from cutproof.report import render_solve
from cutproof.solver import solve_feed


def test_render_forced_dominated_irrelevant():
    feed = parse_feed(
        {
            "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
            "hosts": [{"id": "h1", "name": "H1", "reachable_accounts": ["u1", "u2"]}],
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
                {"id": "c2", "type": "disable_account", "account": "u2", "cost": 50},
                {
                    "id": "c3",
                    "type": "remove_share_access",
                    "principal": "u1",
                    "share": "s1",
                    "cost": 1,
                },
            ],
        },
        "t",
    )
    run = solve_feed(feed)
    text = render_solve(run, show_witness=True)
    assert "CUTPROOF" in text
