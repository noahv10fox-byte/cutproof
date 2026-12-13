"""Hand-checked optimality cases for the solver."""

from __future__ import annotations

import json
from pathlib import Path

from cutproof.feed import default_starts, default_targets, parse_feed
from cutproof.solver import solve_feed


def _solve(feed):
    f = parse_feed(feed, "<memory>")
    return solve_feed(f, default_starts(f), default_targets(f))


def test_two_paths_prefers_the_cheaper_control():
    feed = {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [
            {"id": "h1", "name": "h1", "reachable_accounts": ["a1"], "local_admin_accounts": []}
        ],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "//h1/s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c_disable", "type": "disable_account", "account": "a1", "cost": 10},
            {
                "id": "c_remove",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s1",
                "cost": 5,
            },
        ],
    }
    run = _solve(feed)
    assert run.result.optimal is True
    assert run.total_cost == 5
    assert [c.id for c in run.selected] == ["c_remove"]


def test_no_solution_leaves_a_blind_path():
    feed = {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [
            {"id": "h1", "name": "h1", "reachable_accounts": ["a1"], "local_admin_accounts": []}
        ],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "//h1/s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "sensitive": True,
            }
        ],
        "controls": [],
    }
    run = _solve(feed)
    assert run.result.optimal is True
    assert len(run.blind) == 1
    assert run.total_cost == 0


def test_cheap_control_pays_for_its_required_dependency():
    feed = {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [
            {"id": "h1", "name": "h1", "reachable_accounts": ["a1"], "local_admin_accounts": []}
        ],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "//h1/s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c_prereq", "type": "segment_host", "host": "h1", "cost": 10},
            {
                "id": "c_cheap",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s1",
                "cost": 5,
                "requires": ["c_prereq"],
            },
            {"id": "c_alt", "type": "disable_account", "account": "a1", "cost": 20},
        ],
    }
    run = _solve(feed)
    assert run.result.optimal is True
    assert run.total_cost == 15
    assert {c.id for c in run.selected} == {"c_cheap", "c_prereq"}


def test_example_inventory_optimum():
    feed = json.loads(Path("examples/inventory.json").read_text(encoding="utf-8"))
    run = _solve(feed)
    assert run.result.optimal is True
    assert run.total_cost == 45
    assert len(run.blind) == 0
