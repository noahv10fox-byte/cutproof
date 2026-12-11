"""Feed validation guards: every rejected shape has a specific message."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import feed as feed_module
from cutproof.feed import (
    FeedError,
    _fraction,
    _risk_map,
    default_targets,
    load_feed,
    loads_feed,
    parse_feed,
)


def _minimal():
    return {"accounts": [{"id": "a1", "name": "a1"}]}


def test_duplicate_json_keys_are_rejected():
    with pytest.raises(FeedError, match="FEED_JSON_DUPLICATE"):
        loads_feed('{"a": 1, "a": 2}', "<test>")


def test_section_must_be_a_list():
    with pytest.raises(FeedError, match=r"accounts must be a list"):
        parse_feed({"accounts": {}})


def test_entity_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(feed_module, "MAX_ENTITIES", 0)
    with pytest.raises(FeedError, match="limit is 0"):
        parse_feed(_minimal())


def test_entity_id_must_be_a_non_empty_string():
    with pytest.raises(FeedError, match=r"accounts\[0\]\.id must be a non-empty string"):
        parse_feed({"accounts": [{"id": 5}]})


def test_share_host_must_be_a_node_id():
    with pytest.raises(FeedError, match=r"shares\[0\]\.host must be a node id"):
        parse_feed({"shares": [{"id": "s1", "host": 5}]})


def test_controls_must_be_a_list():
    with pytest.raises(FeedError, match="controls must be a list"):
        parse_feed({"controls": {}})


def test_control_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(feed_module, "MAX_CONTROLS", 0)
    data = _minimal()
    data["controls"] = [{"id": "c1", "type": "disable_account", "account": "a1"}]
    with pytest.raises(FeedError, match="limit is 0"):
        parse_feed(data)


def test_control_id_cannot_collide_with_a_node():
    data = _minimal()
    data["controls"] = [{"id": "a1", "type": "disable_account", "account": "a1"}]
    with pytest.raises(FeedError, match="collides with a node id"):
        parse_feed(data)


def test_starts_must_be_a_list_of_ids():
    data = _minimal()
    data["starts"] = "a1"
    with pytest.raises(FeedError, match=r"starts must be a list of node ids"):
        parse_feed(data)


def test_node_list_fields_reject_non_lists():
    data = _minimal()
    data["hosts"] = [{"id": "h1", "reachable_accounts": 5}]
    with pytest.raises(FeedError, match=r"hosts\[0\]\.reachable_accounts must be a list"):
        parse_feed(data)


def test_non_finite_values_inside_lists_are_rejected():
    data = {"accounts": [{"id": "a1", "weight": float("nan")}]}
    with pytest.raises(FeedError, match="contains NaN or Infinity"):
        parse_feed(data)


def test_feed_size_limit_is_enforced(monkeypatch, tmp_path):
    path = tmp_path / "big.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(feed_module, "MAX_FEED_BYTES", 1)
    with pytest.raises(FeedError, match="limit is 1"):
        load_feed(path)


def test_control_shape_errors():
    with pytest.raises(FeedError, match=r"controls\[0\] must be an object"):
        parse_feed({**_minimal(), "controls": ["nope"]})
    with pytest.raises(FeedError, match=r"controls\[0\]\.id must be a non-empty string"):
        parse_feed({**_minimal(), "controls": [{"type": "disable_account", "account": "a1"}]})
    with pytest.raises(FeedError, match=r"controls\[0\]\.enabled must be true or false"):
        parse_feed(
            {
                **_minimal(),
                "controls": [
                    {"id": "c1", "type": "disable_account", "account": "a1", "enabled": "yes"}
                ],
            }
        )
    with pytest.raises(FeedError, match=r"controls\[0\]\.note must be a string"):
        parse_feed(
            {
                **_minimal(),
                "controls": [{"id": "c1", "type": "disable_account", "account": "a1", "note": 3}],
            }
        )
    with pytest.raises(FeedError, match=r"controls\[0\]\.account is required"):
        parse_feed({**_minimal(), "controls": [{"id": "c1", "type": "disable_account"}]})


def test_risk_must_be_an_object():
    with pytest.raises(FeedError, match="risk must be an object"):
        parse_feed({**_minimal(), "risk": 5})


def test_risk_unknown_keys_are_rejected():
    with pytest.raises(FeedError, match="unknown risk key"):
        parse_feed({**_minimal(), "risk": {"nope": {}}})


def test_risk_edge_probability_must_be_an_object():
    with pytest.raises(FeedError, match="risk.edge_probability must be an object"):
        parse_feed({**_minimal(), "risk": {"edge_probability": []}})


def test_risk_unknown_edge_type_is_rejected():
    with pytest.raises(FeedError, match="unknown edge type"):
        parse_feed({**_minimal(), "risk": {"edge_probability": {"bogus": 0.5}}})


def test_risk_maps_must_be_objects():
    with pytest.raises(FeedError, match="risk.start_probability must be an object"):
        parse_feed({**_minimal(), "risk": {"start_probability": []}})


def test_risk_map_keys_must_be_node_ids():
    with pytest.raises(FeedError, match="keys must be node ids"):
        _risk_map({"start_probability": {1: 0.5}}, "start_probability")


def test_risk_map_rejects_unknown_nodes():
    with pytest.raises(FeedError, match="unknown id 'ghost'"):
        parse_feed({**_minimal(), "risk": {"start_probability": {"ghost": 0.5}}})


def test_risk_fraction_errors():
    with pytest.raises(FeedError, match="must be a number"):
        _fraction(True, "risk.x")
    with pytest.raises(FeedError, match="must be finite"):
        _fraction(float("nan"), "risk.x")
    with pytest.raises(FeedError, match="must not be empty"):
        _fraction("  ", "risk.x")
    with pytest.raises(FeedError, match="not a rational number"):
        _fraction("half", "risk.x")
    with pytest.raises(FeedError, match="must be >= 0"):
        _fraction(-1, "risk.x")
    with pytest.raises(FeedError, match="must be <= 1"):
        _fraction(2, "risk.x", maximum=feed_module.Fraction(1))


def test_probability_above_one_is_rejected():
    with pytest.raises(FeedError, match="must be <= 1"):
        parse_feed({**_minimal(), "risk": {"start_probability": {"a1": 2}}})


def test_default_targets_includes_crown_jewel_hosts():
    data = _minimal()
    data["hosts"] = [{"id": "h1", "crown_jewel": True}]
    parsed = parse_feed(data)
    assert default_targets(parsed) == ["h1"]
