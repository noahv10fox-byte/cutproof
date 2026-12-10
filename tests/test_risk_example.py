from __future__ import annotations

from pathlib import Path

from cutproof.feed import load_feed
from cutproof.solver import solve_feed


def test_risk_example_buys_the_control():
    root = Path(__file__).resolve().parents[1]
    feed = load_feed(root / "examples" / "risk.json")
    run = solve_feed(feed, metric="risk")
    assert run.total_cost == 40
    assert run.accepted == ()
    assert [control.id for control in run.selected] == ["c-disable-contractor"]
