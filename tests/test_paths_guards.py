"""Path enumeration guards and stop flags."""

from __future__ import annotations

import pytest

from cutproof import paths as paths_module
from cutproof.feed import default_starts, default_targets
from cutproof.graph import build_graph
from cutproof.paths import enumerate_paths


def test_max_depth_must_be_positive(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="max_depth must be >= 1"):
        enumerate_paths(graph, ["u-juan"], ["s-finance"], max_depth=0)


def test_time_limit_must_be_positive(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="time_limit must be > 0"):
        enumerate_paths(graph, ["u-juan"], ["s-finance"], time_limit=0)


def test_scope_needs_a_start(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="no start nodes"):
        enumerate_paths(graph, [], ["s-finance"])


def test_scope_needs_a_target(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="no target nodes"):
        enumerate_paths(graph, ["u-juan"], [])


def test_expired_deadline_stops_the_walk(example_feed, monkeypatch):
    graph = build_graph(example_feed)
    clock = iter([0.0, 100.0] * 1000)
    monkeypatch.setattr(paths_module.time, "monotonic", lambda: next(clock))
    pathset = enumerate_paths(
        graph,
        default_starts(example_feed),
        default_targets(example_feed),
        time_limit=1.0,
    )
    assert pathset.timed_out is True
    assert pathset.enumeration_complete is False
