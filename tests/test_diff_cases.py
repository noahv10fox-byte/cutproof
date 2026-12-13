"""Plan-to-plan diff cases."""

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


def test_diff_control_becomes_blind(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"accepted": [{"path": ["u1", "s1"], "risk": 0.5}]}), encoding="utf-8")
    b.write_text(json.dumps({"blind": [{"path": ["u1", "s1"]}]}), encoding="utf-8")

    code, out, _ = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "0.5 -> blind" in out

    code, _, _ = _run(["diff", str(a), str(b), "--fail-on", "regression"], capsys)
    assert code == 1


def test_diff_new_path(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"accepted": []}), encoding="utf-8")
    b.write_text(json.dumps({"blind": [{"path": ["u2", "s2"]}]}), encoding="utf-8")

    code, out, _ = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "new      : 1" in out

    code, _, _ = _run(["diff", str(a), str(b), "--fail-on", "regression"], capsys)
    assert code == 1


def test_diff_disappearing_path(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"accepted": [{"path": ["u1", "s1"], "risk": 0.5}]}), encoding="utf-8")
    b.write_text(json.dumps({"accepted": []}), encoding="utf-8")

    code, out, _ = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "resolved : 1" in out

    code, _, _ = _run(["diff", str(a), str(b), "--fail-on", "regression"], capsys)
    assert code == 0


def test_diff_cost_only_change(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(
        json.dumps(
            {
                "accepted": [{"path": ["u1", "s1"], "risk": 0.5}],
                "selected": [{"id": "c1"}],
                "total_cost": 5,
            }
        ),
        encoding="utf-8",
    )
    b.write_text(
        json.dumps(
            {
                "accepted": [{"path": ["u1", "s1"], "risk": 0.5}],
                "selected": [{"id": "c1"}],
                "total_cost": 9,
            }
        ),
        encoding="utf-8",
    )

    code, out, _ = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "cost change" in out

    code, _, _ = _run(["diff", str(a), str(b), "--fail-on", "regression"], capsys)
    assert code == 0
