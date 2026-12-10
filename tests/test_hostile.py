from __future__ import annotations

import os

import pytest

from cutproof.feed import FeedError, load_feed, parse_feed


def _write(tmp_path, text, name="feed.json"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_duplicate_json_keys_are_rejected(tmp_path):
    path = _write(tmp_path, '{"accounts": [], "accounts": []}')
    with pytest.raises(FeedError, match="FEED_JSON_DUPLICATE"):
        load_feed(path)


def test_nan_and_infinity_are_rejected(tmp_path):
    path = _write(
        tmp_path,
        '{"accounts": [], "controls": [{"id": "c", "type": "disable_account", '
        '"account": "a", "cost": NaN}]}',
    )
    with pytest.raises(FeedError, match="FEED_JSON_CONSTANT"):
        load_feed(path)

    path = _write(tmp_path, '{"accounts": [], "value": 1e999}', "inf.json")
    with pytest.raises(FeedError, match="FEED_JSON_CONSTANT"):
        load_feed(path)


def test_non_finite_from_memory_is_rejected():
    with pytest.raises(FeedError, match="FEED_JSON_CONSTANT"):
        parse_feed({"accounts": [], "value": float("nan")})


def test_mixed_types_are_rejected(minimal_feed):
    minimal_feed["accounts"] = ["not-an-object"]
    with pytest.raises(FeedError, match="FEED_SHAPE"):
        parse_feed(minimal_feed)

    minimal_feed["accounts"] = [{"id": "a1"}]
    minimal_feed["controls"][0]["cost"] = 1.5
    with pytest.raises(FeedError, match="FEED_CONTROL"):
        parse_feed(minimal_feed)

    minimal_feed["controls"][0]["cost"] = 1
    minimal_feed["controls"][0]["requires"] = "c1"
    with pytest.raises(FeedError, match="FEED_CONTROL"):
        parse_feed(minimal_feed)


def test_directory_is_not_a_regular_feed(tmp_path):
    with pytest.raises(FeedError, match="FEED_FILE"):
        load_feed(tmp_path)


def test_symlink_is_rejected(tmp_path):
    target = _write(tmp_path, '{"accounts": []}')
    link = tmp_path / "link.json"
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("symlinks need extra privileges on this platform")
    with pytest.raises(FeedError, match="FEED_FILE"):
        load_feed(link)


def test_duplicate_control_requires_are_deduplicated(minimal_feed):
    minimal_feed["controls"][0]["requires"] = ["c1", "c1"]
    with pytest.raises(FeedError, match="FEED_REQUIRES"):
        parse_feed(minimal_feed)
