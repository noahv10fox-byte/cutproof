from __future__ import annotations

import json

from cutproof.cli import main


def test_solve_json_with_blind_spot(example_path, capsys):
    code = main(["solve", str(example_path), "--json", "--allow-residual"])
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert code == 0
    assert payload["total_cost"] == 16
    assert payload["paths"]["blind"] == 1
    assert payload["scope_complete"] is False
    assert len(payload["selected"]) == 6


def test_solve_default_exit_is_one_for_incomplete_scope(example_path):
    assert main(["solve", str(example_path)]) == 1


def test_narrow_scope_is_complete(example_path):
    assert (
        main(
            [
                "solve",
                str(example_path),
                "--targets",
                "s-finance",
                "--json",
            ]
        )
        == 0
    )


def test_solve_write_and_verify(example_path, tmp_path, capsys):
    plan_path = tmp_path / "plan.json"
    assert (
        main(
            [
                "solve",
                str(example_path),
                "--allow-residual",
                "-o",
                str(plan_path),
            ]
        )
        == 0
    )
    assert plan_path.exists()
    capsys.readouterr()

    assert main(["verify", str(example_path), str(plan_path), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["optimal_confirmed"] is True


def test_verify_rejects_tampering(example_path, tmp_path, capsys):
    plan_path = tmp_path / "plan.json"
    assert (
        main(
            [
                "solve",
                str(example_path),
                "--allow-residual",
                "-o",
                str(plan_path),
            ]
        )
        == 0
    )
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["selected"] = plan["selected"][1:]
    plan["total_cost"] = sum(entry["cost"] for entry in plan["selected"])
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    capsys.readouterr()

    assert main(["verify", str(example_path), str(plan_path)]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_analyze_and_controls(example_path, capsys):
    assert main(["analyze", str(example_path)]) == 0
    assert "inventory" in capsys.readouterr().out
    assert main(["controls", str(example_path)]) == 0
    assert "c-laps-file01" in capsys.readouterr().out


def test_analyze_json_with_exclusion(example_path, capsys):
    code = main(
        [
            "analyze",
            str(example_path),
            "--exclude",
            "c-laps-file01",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["paths"]["total"] == 10
    assert payload["settings"]["exclude"] == ["c-laps-file01"]
    assert all(
        control["id"] != "c-laps-file01" for control in payload["controls"]
    )


def test_solve_require_and_exclude(example_path, capsys):
    code = main(
        [
            "solve",
            str(example_path),
            "--require",
            "c-disable-maria",
            "--allow-residual",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["total_cost"] == 17
    assert payload["required"] == ["c-disable-maria"]
    assert "c-disable-maria" in [entry["id"] for entry in payload["selected"]]

    code = main(
        [
            "solve",
            str(example_path),
            "--exclude",
            "c-laps-file01",
            "--allow-residual",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["total_cost"] == 17
    assert "c-laps-file01" not in [entry["id"] for entry in payload["selected"]]


def test_unknown_excluded_control_is_an_error(example_path, capsys):
    assert main(["solve", str(example_path), "--exclude", "c-ghost"]) == 2
    assert "unknown control" in capsys.readouterr().err


def test_missing_file_exits_two(tmp_path, capsys):
    assert main(["solve", str(tmp_path / "nope.json")]) == 2
    assert "cutproof:" in capsys.readouterr().err


def test_no_targets_is_a_usage_error(tmp_path, capsys):
    feed_path = tmp_path / "posture.json"
    feed_path.write_text(
        json.dumps(
            {
                "accounts": [{"id": "a1"}],
                "hosts": [],
                "groups": [],
                "shares": [],
            }
        ),
        encoding="utf-8",
    )
    assert main(["solve", str(feed_path)]) == 2
    assert "no targets" in capsys.readouterr().err
