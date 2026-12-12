from pathlib import Path

import yaml


def test_action_yml_is_valid_and_has_required_fields():
    root = Path(__file__).resolve().parents[1]
    data = yaml.safe_load((root / "action.yml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    # required top-level fields for an action
    assert isinstance(data.get("name"), str) and data["name"]
    assert isinstance(data.get("description"), str) and data["description"]
    assert "runs" in data
    runs = data["runs"]
    assert runs.get("using") == "composite"
    steps = runs.get("steps")
    assert isinstance(steps, list) and len(steps) >= 1
    # inputs used by our action
    inputs = data.get("inputs")
    assert isinstance(inputs, dict)
    assert "feed" in inputs
    # must install, solve, and upload sarif
    all_text = str(steps).lower()
    assert "cutproof" in all_text
    assert "sarif" in all_text
    assert any("upload-sarif" in str(s).lower() for s in steps)
    # installs from release wheel (not local checkout)
    assert "releases/download" in all_text
    assert "version" in inputs
    # fail-on decides the exit code; the empty default keeps the solve default (blind)
    assert inputs["fail-on"]["default"] == ""
    # the regression gate compares with a baseline plan, and the action saves one
    assert inputs["fail-on-regression"]["default"] == "false"
    assert "baseline" in inputs
    solve_steps = [s for s in steps if "solve" in str(s).lower()]
    assert any("--fail-on" in str(s) for s in solve_steps)
    assert any("inputs.fail-on" in str(s) for s in solve_steps)
    assert any("--plan-out" in str(s) for s in solve_steps)
    assert any("inputs.baseline" in str(s) for s in solve_steps)
    assert any("--baseline" in str(s) for s in solve_steps)
