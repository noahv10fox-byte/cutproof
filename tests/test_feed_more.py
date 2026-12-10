from __future__ import annotations

import copy

import pytest

from cutproof.feed import FeedError, parse_feed


def test_unknown_risk_key_is_rejected(minimal_feed):
    minimal_feed["risk"] = {"probability": {}}
    with pytest.raises(FeedError, match="unknown risk"):
        parse_feed(minimal_feed)


def test_unknown_edge_probability_is_rejected(minimal_feed):
    minimal_feed["risk"] = {"edge_probability": {"magic_edge": 0.5}}
    with pytest.raises(FeedError, match="unknown edge type"):
        parse_feed(minimal_feed)


def test_invalid_risk_number_is_rejected(minimal_feed):
    minimal_feed["risk"] = {"impact": {"s1": "not-a-number"}}
    with pytest.raises(FeedError, match="rational"):
        parse_feed(minimal_feed)


def test_negative_impact_is_rejected(minimal_feed):
    minimal_feed["risk"] = {"impact": {"s1": -1}}
    with pytest.raises(FeedError, match=">= 0"):
        parse_feed(minimal_feed)


def test_disabled_control_cannot_be_required(minimal_feed):
    from cutproof.solver import solve_feed

    data = copy.deepcopy(minimal_feed)
    data["controls"][0]["enabled"] = False
    feed = parse_feed(data)
    with pytest.raises(ValueError, match="disabled"):
        solve_feed(feed, require=["c1"])


def test_unknown_control_in_catalog(minimal_feed):
    from cutproof.solver import solve_feed

    feed = parse_feed(minimal_feed)
    with pytest.raises(ValueError, match="unknown control"):
        solve_feed(feed, exclude=["ghost"])
