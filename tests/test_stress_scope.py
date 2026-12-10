from __future__ import annotations

from cutproof.feed import parse_feed
from cutproof.graph import build_graph
from cutproof.paths import MAX_PATHS_LIMIT, enumerate_paths


def test_dense_graph_hits_the_hard_cap_without_hanging():
    # A group DAG that fans upward: every group is a member of two parent
    # groups. From two accounts this yields more than 130k simple paths. The
    # hard cap must stop enumeration instead of building them all.
    groups: list[dict] = []
    level = ["g0a", "g0b"]
    for node in level:
        groups.append({"id": node, "members": ["a1", "a2"]})
    for _ in range(1, 16):
        next_level: list[str] = []
        for node in level:
            left = f"{node}p1"
            right = f"{node}p2"
            groups.append({"id": left, "members": [node]})
            groups.append({"id": right, "members": [node]})
            next_level.extend([left, right])
        level = next_level

    feed = parse_feed(
        {
            "accounts": [{"id": "a1"}, {"id": "a2"}],
            "hosts": [],
            "groups": groups,
            "shares": [],
            "starts": ["a1", "a2"],
            "targets": level,
        }
    )
    pathset = enumerate_paths(
        build_graph(feed),
        ["a1", "a2"],
        level,
        max_paths=MAX_PATHS_LIMIT,
        max_depth=64,
    )
    assert pathset.truncated is True
    assert len(pathset.paths) == MAX_PATHS_LIMIT
