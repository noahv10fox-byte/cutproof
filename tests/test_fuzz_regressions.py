"""Fuzz the feed loader and the CLI with arbitrary JSON.

The rule is simple: bad input gets a clean error and exit code 2, never a
Python traceback. Every crash found by the fuzzer is kept here as a fixed
regression case, with the exact payload that used to break it.
"""

from __future__ import annotations

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from cutproof import cli
from cutproof.feed import FeedError, load_feed, parse_feed

SCALARS = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(10**6), max_value=10**6),
    st.floats(allow_nan=False, allow_infinity=False, width=32),
    st.text(max_size=12),
)
JSON_VALUES = st.recursive(
    SCALARS,
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(max_size=8), children, max_size=4),
    ),
    max_leaves=10,
)
FUZZ = settings(
    max_examples=250,
    deadline=None,
    suppress_health_check=[
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
        HealthCheck.function_scoped_fixture,
    ],
)


def _write(tmp_path, payload):
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@FUZZ
@given(payload=JSON_VALUES)
def test_parse_feed_only_raises_feed_errors(payload):
    try:
        parse_feed(payload)
    except FeedError:
        pass


@FUZZ
@given(payload=JSON_VALUES)
def test_load_feed_only_raises_feed_errors(tmp_path, payload):
    path = _write(tmp_path, payload)
    try:
        load_feed(path)
    except FeedError:
        pass


@FUZZ
@given(payload=JSON_VALUES)
def test_solve_on_arbitrary_json_exits_cleanly(tmp_path, capsys, payload):
    path = _write(tmp_path, payload)
    code = cli.main(["solve", str(path), "--format", "json"])
    captured = capsys.readouterr()
    assert code in (0, 1, 2)
    assert "Traceback (most recent call last)" not in captured.err
    if code == 2:
        assert captured.err.startswith("cutproof: ")


@FUZZ
@given(payload=JSON_VALUES)
def test_validate_on_arbitrary_json_exits_cleanly(tmp_path, capsys, payload):
    path = _write(tmp_path, payload)
    code = cli.main(["validate", str(path)])
    captured = capsys.readouterr()
    assert code in (0, 1, 2)
    assert "Traceback (most recent call last)" not in captured.err


VALID_FEED = {
    "accounts": [{"id": "a1"}, {"id": "a2"}],
    "hosts": [{"id": "h1", "reachable_accounts": ["a1"], "local_admin_accounts": ["a2"]}],
    "groups": [{"id": "g1", "members": ["a1"], "is_high_privilege": True}],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["a1"],
            "allowed_groups": ["g1"],
            "sensitive": True,
        }
    ],
    "controls": [
        {"id": "c1", "type": "disable_account", "account": "a1", "cost": 1},
        {"id": "c2", "type": "segment_host", "host": "h1", "cost": 2, "requires": ["c1"]},
    ],
    "starts": ["a1"],
    "targets": ["s1"],
    "risk": {
        "start_probability": {"a1": 0.5},
        "edge_probability": {"member_of": 0.5},
        "impact": {"s1": 10},
    },
}


def _mutate(value, draw):
    """Replace, drop or add a part of a valid feed, keeping JSON shape."""
    if draw(st.integers(0, 6)) == 0:
        return draw(SCALARS)
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if draw(st.booleans()):
                out[key] = _mutate(item, draw) if draw(st.booleans()) else item
        if draw(st.booleans()):
            out[draw(st.text(max_size=6))] = draw(SCALARS)
        return out
    if isinstance(value, list):
        return [_mutate(item, draw) for item in value if draw(st.booleans())]
    return value


@st.composite
def mutated_feeds(draw):
    return _mutate(VALID_FEED, draw)


@FUZZ
@given(payload=mutated_feeds())
def test_near_valid_feed_only_raises_feed_errors(payload):
    try:
        parse_feed(payload)
    except FeedError:
        pass


@FUZZ
@given(payload=mutated_feeds())
def test_near_valid_feed_solves_or_exits_cleanly(tmp_path, capsys, payload):
    path = _write(tmp_path, payload)
    code = cli.main(["verify", str(path), str(path)])
    captured = capsys.readouterr()
    assert code in (0, 1, 2, 3)
    assert "Traceback (most recent call last)" not in captured.err


ARBITRARY_TEXT = st.text(max_size=60)


@FUZZ
@given(text=ARBITRARY_TEXT)
def test_arbitrary_text_is_not_valid_json(tmp_path, text):
    path = tmp_path / "feed.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(FeedError):
        load_feed(path)


# --- fixed regression cases -------------------------------------------------

REGRESSIONS = [
    # A list at the top level is not a feed.
    [],
    [{"accounts": []}],
    # Sections that are not lists.
    {"accounts": "nope"},
    {"hosts": 5},
    {"controls": {}},
    # Entities that are not objects, or have no usable id.
    {"accounts": [1, 2]},
    {"accounts": [{}]},
    {"accounts": [{"id": ""}]},
    {"accounts": [{"id": None}]},
    # Duplicate ids across sections.
    {"accounts": [{"id": "x"}], "hosts": [{"id": "x"}]},
    # Dangling and mistyped references.
    {"groups": [{"id": "g", "members": ["ghost"]}]},
    {"hosts": [{"id": "h", "reachable_accounts": ["h"]}]},
    {"shares": [{"id": "s", "host": "s"}]},
    {"shares": [{"id": "s"}]},
    # Controls.
    {"controls": [{"id": "c"}]},
    {"controls": [{"id": "c", "type": "nope"}]},
    {"controls": [{"id": "c", "type": "disable_account", "account": "ghost"}]},
    {"controls": [{"id": "c", "type": "disable_account", "account": "a", "cost": -1}]},
    {"controls": [{"id": "c", "type": "disable_account", "account": "a", "cost": True}]},
    {"controls": [{"id": "c", "type": "disable_account", "account": "a", "requires": [1]}]},
    {"controls": [{"id": "c", "type": "disable_account", "account": "a", "requires": ["c"]}]},
    # Risk inputs.
    {"risk": []},
    {"risk": {"unknown": {}}},
    {"risk": {"start_probability": []}},
    {"risk": {"edge_probability": {"member_of": 2}}},
    {"risk": {"impact": {"ghost": 1}}},
    {"risk": {"impact": {"a": "abc"}}},
    {"risk": {"impact": {"a": -1}}},
    # Starts and targets.
    {"starts": "a"},
    {"targets": [1]},
    {"starts": ["ghost"]},
]


@pytest.mark.parametrize("payload", REGRESSIONS)
def test_regression_payloads_are_rejected_cleanly(payload):
    with pytest.raises(FeedError):
        parse_feed(payload)


def test_regression_cli_reports_exit_code_two(tmp_path, capsys):
    path = _write(tmp_path, {"accounts": [{"id": ""}]})
    code = cli.main(["solve", str(path)])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.err.startswith("cutproof: ")
    assert captured.out == ""


def test_empty_object_is_rejected_for_a_missing_scope(tmp_path, capsys):
    path = _write(tmp_path, {})
    code = cli.main(["solve", str(path)])
    captured = capsys.readouterr()
    assert code == 2
    assert "no starts" in captured.err
