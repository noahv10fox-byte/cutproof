"""The plan manifest: empty, duplicated keys, invalid YAML or a foreign major."""

from __future__ import annotations

import json
from pathlib import Path

from cutproof import cli

FEED = {
    "accounts": [{"id": "u1"}],
    "hosts": [{"id": "h1"}],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        }
    ],
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 5}],
}


def _feed(tmp_path: Path) -> Path:
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(FEED), encoding="utf-8")
    return path


def _verify(feed: Path, plan: Path, capsys):
    code = cli.main(["verify", str(feed), str(plan)])
    out, err = capsys.readouterr()
    return code, out, err


def test_empty_manifest_file_exits_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text("", encoding="utf-8")

    code, out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_MANIFEST]" in err
    assert "empty" in err
    assert "cutproof solve" in err


def test_duplicate_keys_exit_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text('{"schema_version": "1.0", "schema_version": "2.0"}', encoding="utf-8")

    code, out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_JSON]" in err
    assert "DUPLICATE" in err


def test_invalid_yaml_exits_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.yaml"
    plan.write_text("version: 1\nrules:\n  - id: ST-001\n", encoding="utf-8")

    code, out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_JSON]" in err
    assert "line 1" in err


def test_version_of_another_major_exits_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    data = {"schema_version": "2.0", "format": 2}
    plan.write_text(json.dumps(data), encoding="utf-8")

    code, out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_MANIFEST]" in err
    assert "major 2" in err
    assert "reads major 1" in err
    assert "cutproof solve" in err


def test_empty_object_exits_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")

    code, _out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert "[PLAN_MANIFEST]" in err
    assert "empty" in err


def test_missing_schema_version_exits_two(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    plan.write_text('{"format": 2}', encoding="utf-8")

    code, _out, err = _verify(feed, plan, capsys)

    assert code == 2
    assert "[PLAN_MANIFEST]" in err
    assert "no schema_version" in err


def test_a_real_plan_still_verifies(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan = tmp_path / "plan.json"
    assert cli.main(["solve", str(feed), "-o", str(plan)]) == 0
    capsys.readouterr()

    code, _out, err = _verify(feed, plan, capsys)

    assert code == 0, err
