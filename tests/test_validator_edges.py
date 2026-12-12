"""Branches of the bundled JSON Schema validator that feeds rarely reach."""

from __future__ import annotations

from pathlib import Path

import pytest

from cutproof import validator
from cutproof.validator import load_schema, validate_inventory


def _errors(data, schema):
    return validate_inventory(data, schema)


def test_float_value_reports_number():
    errors = _errors(1.5, {"type": "string"})
    assert errors == [{"path": "<root>", "message": "expected string, got number"}]


def test_dict_value_reports_object():
    errors = _errors({}, {"type": "string"})
    assert errors == [{"path": "<root>", "message": "expected string, got object"}]


def test_unknown_value_reports_its_type_name():
    errors = _errors({1, 2}, {"type": "string"})
    assert errors[0]["message"] == "expected string, got set"


def test_null_type_accepts_and_rejects():
    assert _errors(None, {"type": "null"}) == []
    errors = _errors(1, {"type": "null"})
    assert errors == [{"path": "<root>", "message": "expected null, got integer"}]


def test_boolean_is_not_an_integer():
    errors = _errors(True, {"type": "integer"})
    assert errors == [{"path": "<root>", "message": "expected integer, got boolean"}]


def test_external_ref_is_ignored():
    assert _errors("anything", {"$ref": "other.json"}) == []


def test_ref_to_a_non_object_yields_no_checks():
    root = {"definitions": {"x": 5}, "$ref": "#/definitions/x"}
    assert validate_inventory(5, root) == []


def test_properties_that_are_not_an_object_are_skipped():
    schema = {"type": "object", "properties": "nope", "additionalProperties": False}
    assert validate_inventory({"any": 1}, schema) == []


def test_unknown_type_keyword_accepts_anything():
    assert validate_inventory("anything", {"type": "funky"}) == []


def test_items_that_are_not_an_object_are_skipped():
    schema = {"type": "array", "items": "nope"}
    assert validate_inventory([1, 2], schema) == []


def test_enum_required_and_additional_properties_errors():
    schema = {
        "type": "object",
        "required": ["id"],
        "additionalProperties": False,
        "properties": {"kind": {"enum": ["a", "b"]}},
    }
    errors = validate_inventory({"kind": "c", "extra": 1}, schema)
    paths = {error["path"] for error in errors}
    assert paths == {"id", "kind", "extra"}
    assert any("is not one of" in error["message"] for error in errors)
    assert any("unknown field" in error["message"] for error in errors)
    assert any("required field is missing" in error["message"] for error in errors)


def test_length_and_range_errors():
    schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "minLength": 3},
            "items": {"type": "array", "minItems": 2, "maxItems": 3},
            "cost": {"type": "number", "minimum": 1, "maximum": 10},
        },
    }
    errors = validate_inventory({"name": "ab", "items": [1], "cost": 0}, schema)
    messages = [error["message"] for error in errors]
    assert "expected at least 3 character(s)" in messages
    assert "expected at least 2 item(s), got 1" in messages
    assert "expected >= 1, got 0" in messages
    errors = validate_inventory({"name": "abc", "items": [1, 2, 3, 4], "cost": 11}, schema)
    messages = [error["message"] for error in errors]
    assert "expected at most 3 item(s), got 4" in messages
    assert "expected <= 10, got 11" in messages


def test_boolean_value_skips_numeric_ranges():
    schema = {"type": "boolean", "minimum": 5}
    assert validate_inventory(True, schema) == []


def test_load_schema_falls_back_to_the_repository_copy(monkeypatch, tmp_path):
    monkeypatch.setattr(validator, "SCHEMA_FILE", tmp_path / "missing.json")
    schema = load_schema()
    assert schema.get("type") == "object"
    assert "properties" in schema


def test_load_schema_reports_a_missing_file(monkeypatch):
    monkeypatch.setattr(Path, "is_file", lambda self: False)
    with pytest.raises(FileNotFoundError, match="inventory.schema.json is missing"):
        load_schema()


def test_packaged_schema_validates_a_minimal_inventory():
    schema = load_schema()
    feed = {
        "accounts": [{"id": "a1"}],
        "hosts": [{"id": "h1"}],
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
    assert validate_inventory(feed, schema) == []
    broken = dict(feed)
    broken["accounts"] = "nope"
    errors = validate_inventory(broken, schema)
    assert any(error["path"] == "accounts" for error in errors)
