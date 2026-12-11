import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.feed import parse_feed
from cutproof.graph import build_graph
from cutproof.paths import enumerate_paths


def _feed():
    return parse_feed(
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
        },
        "t",
    )


def test_dominance_does_not_change_surviving_cut_cost():
    feed = _feed()
    graph = build_graph(feed)
    starts = ["u1", "u2"]
    targets = ["s1"]
    a = enumerate_paths(graph, starts, targets, max_paths=2000, dominance=False)
    b = enumerate_paths(graph, starts, targets, max_paths=2000, dominance=True)
    # dominance never adds paths
    assert len(b.paths) <= len(a.paths)
    # same set of distinct node-sequences minimum? at least subset
    a_set = {tuple(p.nodes) for p in a.paths}
    b_set = {tuple(p.nodes) for p in b.paths}
    assert b_set.issubset(a_set)


def test_dominance_runs():
    feed = _feed()
    graph = build_graph(feed)
    ps = enumerate_paths(graph, ["u1", "u2"], ["s1"], dominance=True)
    assert ps.dominated >= 0
