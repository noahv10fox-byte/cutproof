from __future__ import annotations

import pytest

from cutproof.feed import default_starts, default_targets
from cutproof.graph import build_graph
from cutproof.paths import enumerate_paths


def _paths(example_feed, **kwargs):
    graph = build_graph(example_feed)
    return graph, enumerate_paths(
        graph,
        default_starts(example_feed),
        default_targets(example_feed),
        **kwargs,
    )


def test_example_paths(example_feed):
    _graph, pathset = _paths(example_feed)
    assert len(pathset.paths) == 10
    assert pathset.truncated is False
    assert pathset.depth_limited is False
    targets = set(default_targets(example_feed))
    for path in pathset.paths:
        assert path.nodes[-1] in targets
        assert len(path.nodes) == len(path.edges) + 1


def test_paths_are_simple(example_feed):
    _, pathset = _paths(example_feed)
    for path in pathset.paths:
        assert len(set(path.nodes)) == len(path.nodes)
        assert len(set(path.edges)) == len(path.edges)


def test_path_cap(example_feed):
    _, pathset = _paths(example_feed, max_paths=3)
    assert len(pathset.paths) == 3
    assert pathset.truncated is True


def test_depth_cap(example_feed):
    _, pathset = _paths(example_feed, max_depth=1)
    # Every target path in this feed is one edge long; the cap still cuts
    # non-target branches, which is what the depth_limited flag reports.
    assert len(pathset.paths) == 10
    assert pathset.depth_limited is True
    assert all(len(path.edges) == 1 for path in pathset.paths)


def test_start_limits_the_scope(example_feed):
    graph = build_graph(example_feed)
    pathset = enumerate_paths(graph, ["u-juan"], ["s-finance", "s-backups"])
    assert len(pathset.paths) == 2
    assert all(path.nodes[0] == "u-juan" for path in pathset.paths)


def test_start_equal_to_target_has_no_zero_length_path(example_feed):
    graph = build_graph(example_feed)
    pathset = enumerate_paths(graph, ["u-admin"], ["u-admin"])
    assert pathset.paths == []


def test_unknown_node_is_rejected(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="unknown node"):
        enumerate_paths(graph, ["ghost"], ["s-finance"])


def test_at_least_one_path_required(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="max_paths"):
        enumerate_paths(graph, ["u-juan"], ["s-finance"], max_paths=0)


def test_path_cap_has_a_hard_limit(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="max_paths must be <="):
        enumerate_paths(graph, ["u-juan"], ["s-finance"], max_paths=1_000_000)


def test_depth_cap_has_a_hard_limit(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="max_depth must be <="):
        enumerate_paths(graph, ["u-juan"], ["s-finance"], max_depth=1000)
