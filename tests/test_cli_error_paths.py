"""CLI error paths: bad input must fail with a clear message and exit != 0."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _valid_feed():
    return {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 1}],
    }


def _write(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_missing_file_is_a_clear_error(tmp_path, capsys):
    missing = tmp_path / "missing.json"

    code, out, err = _run(["solve", str(missing)], capsys)

    assert code != 0
    assert code == 2
    assert out == ""
    assert "cutproof:" in err
    assert "cannot read" in err
    assert str(missing) in err


def test_invalid_json_names_the_file_and_the_problem(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text('{"accounts": [}', encoding="utf-8")

    code, out, err = _run(["solve", str(bad)], capsys)

    assert code != 0
    assert code == 2
    assert out == ""
    assert "[FEED_JSON]" in err
    assert str(bad) in err
    # json.JSONDecodeError text, e.g. "Expecting value"
    assert "Expecting" in err or "line" in err


def test_negative_control_cost_is_rejected(tmp_path, capsys):
    feed = _valid_feed()
    feed["controls"][0]["cost"] = -1
    path = _write(tmp_path, "negative.json", feed)

    code, out, err = _run(["solve", str(path)], capsys)

    assert code != 0
    assert code == 2
    assert out == ""
    assert "controls[0].cost" in err
    assert "non-negative integer" in err


def test_duplicate_node_id_is_rejected(tmp_path, capsys):
    feed = _valid_feed()
    feed["accounts"] = [{"id": "u1", "name": "u1"}, {"id": "u1", "name": "u1 again"}]
    path = _write(tmp_path, "duplicate.json", feed)

    code, out, err = _run(["solve", str(path)], capsys)

    assert code != 0
    assert code == 2
    assert out == ""
    assert "[FEED_DUPLICATE]" in err
    assert "'u1'" in err
    assert "more than once" in err


def test_control_on_missing_node_is_rejected(tmp_path, capsys):
    feed = _valid_feed()
    feed["controls"][0]["account"] = "ghost"
    path = _write(tmp_path, "ghost.json", feed)

    code, out, err = _run(["solve", str(path)], capsys)

    assert code != 0
    assert code == 2
    assert out == ""
    assert "[FEED_DANGLING]" in err
    assert "ghost" in err
    assert "unknown id" in err
