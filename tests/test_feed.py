from __future__ import annotations

import pytest

from cutproof.feed import FeedError, default_targets, parse_feed


def test_minimal_feed_parses(minimal_feed):
    feed = parse_feed(minimal_feed)
    assert set(feed.node_kinds) == {"a1", "h1", "g1", "s1"}
    assert [control.id for control in feed.controls] == ["c1"]


def test_example_feed(example_feed):
    assert len(example_feed.accounts) == 4
    assert len(example_feed.controls) == 13
    assert len(example_feed.controls) == len(
        [control for control in example_feed.controls if control.enabled]
    )
    assert set(default_targets(example_feed)) == {
        "g-domain-admins",
        "g-server-admins",
        "s-finance",
        "s-backups",
    }


def test_dangling_member(minimal_feed):
    minimal_feed["groups"][0]["members"] = ["ghost"]
    with pytest.raises(FeedError, match="FEED_DANGLING"):
        parse_feed(minimal_feed)


def test_wrong_node_kind(minimal_feed):
    minimal_feed["shares"][0]["host"] = "a1"
    with pytest.raises(FeedError, match="FEED_KIND"):
        parse_feed(minimal_feed)


def test_duplicate_node_id(minimal_feed):
    minimal_feed["hosts"].append({"id": "a1"})
    with pytest.raises(FeedError, match="FEED_DUPLICATE"):
        parse_feed(minimal_feed)


def test_duplicate_control_id(minimal_feed):
    minimal_feed["controls"].append(dict(minimal_feed["controls"][0]))
    with pytest.raises(FeedError, match="FEED_DUPLICATE"):
        parse_feed(minimal_feed)


def test_control_unknown_node(minimal_feed):
    minimal_feed["controls"][0]["group"] = "g9"
    with pytest.raises(FeedError, match="FEED_DANGLING"):
        parse_feed(minimal_feed)


def test_control_negative_cost(minimal_feed):
    minimal_feed["controls"][0]["cost"] = -1
    with pytest.raises(FeedError, match="FEED_CONTROL"):
        parse_feed(minimal_feed)


def test_control_unknown_type(minimal_feed):
    minimal_feed["controls"][0]["type"] = "magic"
    with pytest.raises(FeedError, match="FEED_CONTROL"):
        parse_feed(minimal_feed)


def test_top_level_must_be_object():
    with pytest.raises(FeedError, match="FEED_ROOT"):
        parse_feed([])
