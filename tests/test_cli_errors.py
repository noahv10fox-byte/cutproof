from __future__ import annotations

import json

from cutproof.cli import main


def test_verify_missing_plan_exits_two(example_path, tmp_path, capsys):
    assert main(["verify", str(example_path), str(tmp_path / "missing.json")]) == 2
    assert "PLAN_IO" in capsys.readouterr().err


def test_verify_directory_plan_exits_two(example_path, tmp_path, capsys):
    assert main(["verify", str(example_path), str(tmp_path)]) == 2
    assert "PLAN_FILE" in capsys.readouterr().err


def test_verify_invalid_json_exits_two(example_path, tmp_path, capsys):
    plan = tmp_path / "bad.json"
    plan.write_text("{", encoding="utf-8")
    assert main(["verify", str(example_path), str(plan)]) == 2
    assert "PLAN_JSON" in capsys.readouterr().err


def test_verify_duplicate_keys_exits_two(example_path, tmp_path, capsys):
    plan = tmp_path / "dup.json"
    plan.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    assert main(["verify", str(example_path), str(plan)]) == 2
    assert "DUPLICATE" in capsys.readouterr().err


def test_risk_without_model_is_a_usage_error(example_path, capsys):
    assert main(["solve", str(example_path), "--metric", "risk"]) == 2
    assert "RISK_MODEL" in capsys.readouterr().err


def test_capped_scope_exits_one_even_with_allow_residual(example_path):
    assert (
        main(
            [
                "solve",
                str(example_path),
                "--max-paths",
                "5",
                "--allow-residual",
            ]
        )
        == 1
    )


def test_plan_is_json_serializable(example_path, tmp_path, capsys):
    plan = tmp_path / "plan.json"
    assert main(["solve", str(example_path), "--allow-residual", "-o", str(plan)]) == 0
    capsys.readouterr()
    data = json.loads(plan.read_text(encoding="utf-8"))
    assert data["plan_sha256"]
