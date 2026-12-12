"""Edge cases of path enumeration: cycles, depth, caps and length."""

from __future__ import annotations

import pytest

from cutproof.feed import parse_feed
from cutproof.graph import build_graph
from cutproof.paths import MAX_DEPTH_LIMIT, MAX_PATHS_LIMIT, PathSet, enumerate_paths

FEED = {
    "accounts": [{"id": "a1"}, {"id": "a2"}, {"id": "a3"}],
    "hosts": [{"id": "h1", "reachable_accounts": ["a1"]}],
    "groups": [],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["a1"],
            "sensitive": True,
        }
    ],
    "controls": [{"id": "c1", "type": "disable_account", "account": "a1", "cost": 1}],
}


def _graph():
    return build_graph(parse_feed(FEED, "feed.json"))


def test_len_reports_the_number_of_paths():
    assert len(PathSet([])) == 0
    assert len(PathSet([object(), object()])) == 2  # type: ignore[list-item]


def test_enumeration_complete_follows_every_flag():
    assert PathSet([]).enumeration_complete is True
    assert PathSet([], truncated=True).enumeration_complete is False
    assert PathSet([], depth_limited=True).enumeration_complete is False
    assert PathSet([], timed_out=True).enumeration_complete is False


def test_cycle_is_walked_once_per_node():
    graph = _graph()
    # a1 -> a2 -> a1 is a cycle; a1 -> h1 -> s1 is the real path.
    graph.add("zz_back", "a1", "a2")
    graph.add("zz_back", "a2", "a1")
    paths = enumerate_paths(graph, ["a1"], ["s1"])
    assert len(paths.paths) == 1
    assert paths.paths[0].nodes == ("a1", "s1")
    assert paths.enumeration_complete is True


def test_max_paths_below_one_is_rejected():
    with pytest.raises(ValueError, match="max_paths must be >= 1"):
        enumerate_paths(_graph(), ["a1"], ["s1"], max_paths=0)


def test_max_paths_above_the_hard_limit_is_rejected():
    with pytest.raises(ValueError, match=f"max_paths must be <= {MAX_PATHS_LIMIT}"):
        enumerate_paths(_graph(), ["a1"], ["s1"], max_paths=MAX_PATHS_LIMIT + 1)


def test_max_depth_below_one_is_rejected():
    with pytest.raises(ValueError, match="max_depth must be >= 1"):
        enumerate_paths(_graph(), ["a1"], ["s1"], max_depth=0)


def test_max_depth_above_the_hard_limit_is_rejected():
    with pytest.raises(ValueError, match=f"max_depth must be <= {MAX_DEPTH_LIMIT}"):
        enumerate_paths(_graph(), ["a1"], ["s1"], max_depth=MAX_DEPTH_LIMIT + 1)


def test_time_limit_must_be_positive():
    with pytest.raises(ValueError, match="time_limit must be > 0"):
        enumerate_paths(_graph(), ["a1"], ["s1"], time_limit=0)


def test_unknown_start_is_rejected():
    with pytest.raises(ValueError, match="unknown node id"):
        enumerate_paths(_graph(), ["ghost"], ["s1"])


def test_empty_starts_or_targets_are_rejected():
    with pytest.raises(ValueError, match="no start nodes"):
        enumerate_paths(_graph(), [], ["s1"])
    with pytest.raises(ValueError, match="no target nodes"):
        enumerate_paths(_graph(), ["a1"], [])


def test_depth_limit_is_reported_when_a_longer_route_exists():
    graph = _graph()
    # a1 -> a2 -> a3 -> s1: the walk stops at a3 because of max_depth.
    graph.add("zz1", "a1", "a2")
    graph.add("zz2", "a2", "a3")
    graph.add("zz3", "a3", "s1")
    paths = enumerate_paths(graph, ["a1"], ["s1"], max_depth=2)
    assert paths.depth_limited is True
    assert paths.enumeration_complete is False
    assert all(len(path.edges) <= 2 for path in paths.paths)


def test_truncated_flag_appears_when_the_cap_is_reached():
    graph = _graph()
    graph.add("share", "a2", "s1")
    paths = enumerate_paths(graph, ["a1", "a2"], ["s1"], max_paths=1)
    assert len(paths.paths) == 1
    assert paths.truncated is True
    assert paths.enumeration_complete is False


def test_dominance_keeps_the_number_of_paths_stable():
    graph = _graph()
    graph.add("share", "a2", "s1")
    plain = enumerate_paths(graph, ["a1", "a2"], ["s1"])
    pruned = enumerate_paths(graph, ["a1", "a2"], ["s1"], dominance=True)
    assert len(pruned.paths) == len(plain.paths)
    assert all(path.nodes for path in pruned.paths)
