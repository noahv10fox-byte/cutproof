import json
from pathlib import Path

from cutproof.cli import main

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


def test_validate_json_output(tmp_path, capsys):
    data = _base()
    data["accounts"][0]["id"] = 7
    code = main(["validate", str(_write(tmp_path, data)), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["valid"] is False
    assert payload["errors"][0]["path"] == "accounts[0].id"
