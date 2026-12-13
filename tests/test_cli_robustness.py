"""CLI robustness cases."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_missing_file(tmp_path, capsys):
    missing = tmp_path / "does-not-exist.json"
    code, out, err = _run(["validate", str(missing)], capsys)
    assert code == 2
    assert "cannot read" in err
    assert "Traceback" not in err and "Traceback" not in out


def test_invalid_json(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    code, out, err = _run(["validate", str(bad)], capsys)
    assert code == 2
    assert "FEED_JSON" in err
    assert "Traceback" not in err and "Traceback" not in out


def test_negative_cost(tmp_path, capsys):
    feed = tmp_path / "neg.json"
    feed.write_text(
        json.dumps(
            {
                "accounts": [{"id": "a1", "name": "a1"}],
                "hosts": [
                    {
                        "id": "h1",
                        "name": "h1",
                        "reachable_accounts": ["a1"],
                        "local_admin_accounts": [],
                    }
                ],
                "groups": [],
                "shares": [
                    {
                        "id": "s1",
                        "path": "//h1/s1",
                        "host": "h1",
                        "allowed_accounts": ["a1"],
                        "sensitive": True,
                    }
                ],
                "controls": [{"id": "c1", "type": "disable_account", "account": "a1", "cost": -5}],
            }
        ),
        encoding="utf-8",
    )
    code, out, err = _run(["validate", str(feed)], capsys)
    assert code == 1
    assert "expected >= 0" in err
    assert "Traceback" not in err and "Traceback" not in out


def test_duplicate_node(tmp_path, capsys):
    feed = tmp_path / "dup.json"
    feed.write_text(
        json.dumps(
            {
                "accounts": [{"id": "a1", "name": "a1"}, {"id": "a1", "name": "dup"}],
                "hosts": [
                    {
                        "id": "h1",
                        "name": "h1",
                        "reachable_accounts": ["a1"],
                        "local_admin_accounts": [],
                    }
                ],
                "groups": [],
                "shares": [
                    {
                        "id": "s1",
                        "path": "//h1/s1",
                        "host": "h1",
                        "allowed_accounts": ["a1"],
                        "sensitive": True,
                    }
                ],
                "controls": [],
            }
        ),
        encoding="utf-8",
    )
    code, out, err = _run(["validate", str(feed)], capsys)
    assert code == 1
    assert "more than once" in err
    assert "Traceback" not in err and "Traceback" not in out


def test_control_on_missing_node(tmp_path, capsys):
    feed = tmp_path / "ctrl.json"
    feed.write_text(
        json.dumps(
            {
                "accounts": [{"id": "a1", "name": "a1"}],
                "hosts": [
                    {
                        "id": "h1",
                        "name": "h1",
                        "reachable_accounts": ["a1"],
                        "local_admin_accounts": [],
                    }
                ],
                "groups": [],
                "shares": [
                    {
                        "id": "s1",
                        "path": "//h1/s1",
                        "host": "h1",
                        "allowed_accounts": ["a1"],
                        "sensitive": True,
                    }
                ],
                "controls": [
                    {"id": "c1", "type": "disable_account", "account": "ghost", "cost": 5}
                ],
            }
        ),
        encoding="utf-8",
    )
    code, out, err = _run(["validate", str(feed)], capsys)
    assert code == 1
    assert "unknown id" in err
    assert "Traceback" not in err and "Traceback" not in out
