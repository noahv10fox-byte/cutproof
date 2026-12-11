import json
from pathlib import Path

from cutproof.cli import main
from cutproof.validator import validate_inventory

ROOT = Path(__file__).resolve().parents[1]


def _base() -> dict:
    return {
        "accounts": [{"id": "alice", "name": "Alice"}],
        "groups": [],
        "hosts": [{"id": "file01", "name": "FILE01", "reachable_accounts": ["alice"]}],
        "shares": [{"id": "payroll", "host": "file01", "sensitive": True}],
        "controls": [
            {"id": "c-1", "type": "disable_account", "account": "alice", "cost": 5},
            {
                "id": "c-2",
                "type": "remove_share_access",
                "principal": "alice",
                "share": "payroll",
                "cost": 3,
            },
        ],
    }


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_schema_copies_match():
    root = ROOT / "schema" / "inventory.schema.json"
    packaged = ROOT / "src" / "cutproof" / "schema" / "inventory.schema.json"
    assert root.read_text(encoding="utf-8") == packaged.read_text(encoding="utf-8")


def test_validate_accepts_realistic_example(capsys):
    code = main(["validate", str(ROOT / "examples" / "realistic-network.json")])
    out = capsys.readouterr().out
    assert code == 0
    assert "valid:" in out


def test_validate_reports_wrong_id_type(tmp_path, capsys):
    data = _base()
    data["accounts"][0]["id"] = 42
    code = main(["validate", str(_write(tmp_path, data))])
    err = capsys.readouterr().err
    assert code == 1
    assert "accounts[0].id" in err
    assert "expected string" in err


def test_validate_reports_wrong_cost_type(tmp_path, capsys):
    data = _base()
    # Build a third control so the path is controls[2].cost, as in the request.
    data["controls"].append({"id": "c-3", "type": "segment_host", "host": "file01", "cost": "ten"})
    code = main(["validate", str(_write(tmp_path, data))])
    err = capsys.readouterr().err
    assert code == 1
    assert "controls[2].cost" in err
    assert "expected integer" in err


def test_validate_reports_wrong_account_list_type(tmp_path, capsys):
    data = _base()
    data["hosts"].append({"id": "web01", "name": "WEB01", "reachable_accounts": "alice"})
    code = main(["validate", str(_write(tmp_path, data))])
    err = capsys.readouterr().err
    assert code == 1
    assert "hosts[1].reachable_accounts" in err
    assert "expected array" in err


def test_validate_reports_semantic_error(tmp_path, capsys):
    data = _base()
    data["shares"][0]["host"] = "missing-host"
    code = main(["validate", str(_write(tmp_path, data))])
    err = capsys.readouterr().err
    assert code == 1
    assert "FEED_DANGLING" not in err
    assert "missing-host" in err


def test_validator_number_and_bounds():
    schema = {
        "type": "object",
        "properties": {"x": {"type": "number", "minimum": 0, "maximum": 10}},
    }
    assert "expected number" in validate_inventory({"x": "a"}, schema)[0]["message"]
    assert "null" in validate_inventory({"x": None}, schema)[0]["message"]
    assert "<= 10" in validate_inventory({"x": 11}, schema)[0]["message"]
    assert ">= 0" in validate_inventory({"x": -1}, schema)[0]["message"]


def test_validator_array_bounds():
    schema = {
        "type": "array",
        "items": {"type": "string"},
        "minItems": 2,
        "maxItems": 3,
    }
    assert "at least 2" in validate_inventory([], schema)[0]["message"]
    assert "at most 3" in validate_inventory(["a", "b", "c", "d"], schema)[0]["message"]
    assert "expected string" in validate_inventory([1], schema)[0]["message"]


def test_validator_boolean_and_min_length():
    schema = {
        "type": "object",
        "properties": {
            "flag": {"type": "boolean"},
            "name": {"type": "string", "minLength": 3},
        },
    }
    errors = validate_inventory({"flag": "yes", "name": "ab"}, schema)
    messages = {error["path"]: error["message"] for error in errors}
    assert "expected boolean" in messages["flag"]
    assert "at least 3" in messages["name"]


def test_validator_enum_and_required(tmp_path, capsys):
    data = _base()
    data["controls"][0]["type"] = "bogus"
    data["controls"].append({"id": "c-4", "cost": 1})
    code = main(["validate", str(_write(tmp_path, data))])
    err = capsys.readouterr().err
    assert code == 1
    assert "controls[0].type" in err
    assert "controls[2].type" in err
    assert "required field is missing" in err


def test_validator_typename_and_unknown_fields():
    assert "boolean" in validate_inventory(True, {"type": "string"})[0]["message"]
    assert "array" in validate_inventory([], {"type": "object"})[0]["message"]
    assert "null" in validate_inventory(None, {"type": "integer"})[0]["message"]
    assert validate_inventory(1.5, {"type": "number"}) == []
    errors = validate_inventory(
        {"a": 1, "b": 2},
        {"type": "object", "properties": {"a": {"type": "integer"}}, "additionalProperties": False},
    )
    assert any(error["path"] == "b" and error["message"] == "unknown field" for error in errors)


def test_validate_json_output(tmp_path, capsys):
    data = _base()
    data["accounts"][0]["id"] = 7
    code = main(["validate", str(_write(tmp_path, data)), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["valid"] is False
    assert payload["errors"][0]["path"] == "accounts[0].id"
