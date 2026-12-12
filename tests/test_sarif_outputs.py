"""SARIF results and the CLI paths around them, exercised in-process.

The subprocess tests cannot add to coverage, so the same logic is checked here
by calling ``cli.main`` directly.
"""

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutproof import cli
from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets, load_feed
from cutproof.report import _sarif_level, plan_payload, sarif_from_run, sarif_from_verify
from cutproof.solver import solve_feed


def _example(name: str) -> str:
    return str(ROOT / "examples" / name)


def _solve(name: str, **kwargs):
    feed = load_feed(_example(name))
    return solve_feed(feed, default_starts(feed), default_targets(feed), **kwargs)


def _results(doc: dict) -> list[dict]:
    return doc["runs"][0]["results"]


def test_sarif_lists_blind_paths_with_their_uncuttable_edges():
    run = _solve("posture.json")
    assert run.blind, "posture.json keeps one deliberate blind path"

    blind = [r for r in _results(sarif_from_run(run)) if r["ruleId"] == "cutproof/blind-path"]

    assert len(blind) == len(run.blind)
    assert blind[0]["level"] == "error"
    assert blind[0]["properties"]["path"] == list(run.blind[0][0].nodes)
    assert blind[0]["properties"]["uncuttable"] == list(run.blind[0][1])
    assert "no control" in blind[0]["message"]["text"]


def test_sarif_reports_accepted_risk_with_the_level_from_its_value(tmp_path):
    feed = json.loads((ROOT / "examples" / "risk.json").read_text(encoding="utf-8"))
    feed["controls"][0]["cost"] = 500
    path = tmp_path / "expensive.json"
    path.write_text(json.dumps(feed), encoding="utf-8")

    loaded = load_feed(str(path))
    run = solve_feed(loaded, default_starts(loaded), default_targets(loaded), metric="risk")
    assert run.accepted, "risk 100 is lower than the cost-500 control, so the path stays open"

    accepted = [r for r in _results(sarif_from_run(run)) if r["ruleId"] == "cutproof/accepted-risk"]

    assert len(accepted) == len(run.accepted)
    assert accepted[0]["properties"]["risk"] == "100"
    assert accepted[0]["level"] == "error"


def test_sarif_flags_a_capped_enumeration():
    run = _solve("realistic-network.json", max_paths=1)
    assert run.scope_incomplete and run.paths.truncated

    scope = [r for r in _results(sarif_from_run(run)) if r["ruleId"] == "cutproof/incomplete-scope"]

    assert len(scope) == 1
    assert scope[0]["level"] == "warning"
    assert scope[0]["properties"]["status"] == "capped (incomplete)"
    assert "Scope incomplete" in scope[0]["message"]["text"]


def test_sarif_level_bands():
    assert _sarif_level(100) == "error"
    assert _sarif_level(49.5) == "warning"
    assert _sarif_level(0) == "note"
    assert _sarif_level("not-a-number") == "warning"


def test_sarif_from_verify_lists_every_problem_of_a_tampered_plan():
    feed = load_feed(_example("posture.json"))
    run = solve_feed(feed, default_starts(feed), default_targets(feed))
    payload = plan_payload(run)
    payload["total_cost"] = 999

    report = verify_plan(feed, payload)
    assert report.problems, "a plan that claims cost 999 cannot verify"

    doc = sarif_from_verify(report, "plan.json", feed.path)
    failed = [r for r in _results(doc) if r["ruleId"] == "cutproof/verify-failed"]

    assert len(failed) == len(report.problems)
    assert any("999" in r["message"]["text"] for r in failed)
    assert failed[0]["properties"]["plan"] == "plan.json"


def test_cli_solve_sarif_writes_the_document_and_the_plan(tmp_path):
    sarif_path = tmp_path / "out.sarif"
    plan_path = tmp_path / "plan.json"

    code = cli.main(
        [
            "solve",
            _example("posture.json"),
            "--allow-residual",
            "--format",
            "sarif",
            "-o",
            str(sarif_path),
            "--plan-out",
            str(plan_path),
        ]
    )

    assert code == 0
    doc = json.loads(sarif_path.read_text(encoding="utf-8"))
    assert doc["version"] == "2.1.0"
    assert doc["runs"][0]["results"]

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["tool"] == "cutproof"
    assert plan["paths"]["blind"] == 1


def test_cli_solve_sarif_to_stdout_shows_accepted_risk(tmp_path, capsys):
    feed = json.loads((ROOT / "examples" / "risk.json").read_text(encoding="utf-8"))
    feed["controls"][0]["cost"] = 500
    feed_path = tmp_path / "expensive.json"
    feed_path.write_text(json.dumps(feed), encoding="utf-8")

    code = cli.main(["solve", str(feed_path), "--metric", "risk", "--format", "sarif"])
    out = capsys.readouterr().out
    doc = json.loads(out)

    rule_ids = {r["ruleId"] for r in _results(doc)}
    assert code == 0
    assert "cutproof/accepted-risk" in rule_ids


def test_cli_verify_sarif_reports_a_cost_mismatch(tmp_path, capsys):
    feed = _example("posture.json")
    plan_path = tmp_path / "plan.json"
    assert (
        cli.main(["solve", feed, "--allow-residual", "-o", str(plan_path), "--fail-on", "never"])
        == 0
    )
    capsys.readouterr()  # drop the text report solve printed next to the file
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["total_cost"] = 999
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    code = cli.main(["verify", feed, str(plan_path), "--format", "sarif"])
    doc = json.loads(capsys.readouterr().out)

    assert code == 1
    failed = [r for r in _results(doc) if r["ruleId"] == "cutproof/verify-failed"]
    assert failed
    assert any("999" in r["message"]["text"] for r in failed)


def test_cli_verify_accepts_a_valid_signature(tmp_path, capsys):
    feed = _example("risk.json")
    keys = tmp_path / "keys"
    assert cli.main(["keygen", "--out", str(keys)]) == 0
    plan_path = tmp_path / "plan.json"
    assert (
        cli.main(["solve", feed, "-o", str(plan_path), "--sign-key", str(keys / "cutproof.key")])
        == 0
    )

    code = cli.main(["verify", feed, str(plan_path), "--pubkey", str(keys / "cutproof.pub")])
    out = capsys.readouterr().out

    assert code == 0
    assert "signed: ed25519" in out


def test_cli_verify_rejects_a_broken_signature_with_exit_3(tmp_path, capsys):
    feed = _example("risk.json")
    keys = tmp_path / "keys"
    assert cli.main(["keygen", "--out", str(keys)]) == 0
    plan_path = tmp_path / "plan.json"
    assert (
        cli.main(["solve", feed, "-o", str(plan_path), "--sign-key", str(keys / "cutproof.key")])
        == 0
    )
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["signature"] = base64.b64encode(b"\x00" * 64).decode()
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    code = cli.main(["verify", feed, str(plan_path), "--pubkey", str(keys / "cutproof.pub")])

    assert code == 3
