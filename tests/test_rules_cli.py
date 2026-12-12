"""`cutproof rules` and `cutproof explain`: both formats, errors and examples."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cutproof import cli
from cutproof.rules import RULES, catalogue_payload, find_rule, rule_ids

ROOT = Path(__file__).resolve().parents[1]


def _run(argv, capsys):
    code = cli.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def _write(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_explain_text_has_reason_fix_and_two_examples(capsys):
    code, out, err = _run(["explain", "--rule", "cutproof/blind-path"], capsys)

    assert code == 0
    assert err == ""
    for part in (
        "cutproof/blind-path",
        "WHY IT FIRES",
        "HOW TO FIX IT",
        "EXAMPLE THAT TRIGGERS IT",
        "EXAMPLE THAT DOES NOT TRIGGER IT",
        "feed.json",
        "cutproof solve",
    ):
        assert part in out, part


def test_explain_json_has_the_same_content(capsys):
    code, out, err = _run(["explain", "--rule", "cutproof/verify-failed", "--json"], capsys)

    assert code == 0
    assert err == ""
    data = json.loads(out)
    rule = find_rule("cutproof/verify-failed")
    assert rule is not None
    assert data["id"] == rule.id
    assert data["severity"] == rule.severity
    assert data["applies_to"] == list(rule.applies_to)
    assert data["reason"] == rule.reason
    assert data["remediation"] == rule.remediation
    assert data["triggers"]["feed"] == rule.trigger.feed
    assert data["does_not_trigger"]["plan_edit"] is None
    assert data["triggers"]["plan_edit"] == "total_cost"


def test_explain_unknown_rule_exits_two(capsys):
    code, out, err = _run(["explain", "--rule", "cutproof/nope"], capsys)

    assert code == 2
    assert out == ""
    assert "[RULE_ID]" in err
    assert "cutproof/nope" in err
    assert "cutproof/blind-path" in err


def test_explain_needs_the_rule_flag(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["explain"])

    assert excinfo.value.code == 2


def test_every_rule_explains_in_both_formats(capsys):
    for rule_id in rule_ids():
        code, out, _err = _run(["explain", "--rule", rule_id, "--json"], capsys)
        assert code == 0, rule_id
        assert json.loads(out)["id"] == rule_id

        code, out, _err = _run(["explain", "--rule", rule_id], capsys)
        assert code == 0, rule_id
        assert rule_id in out


def test_rules_json_is_sorted_and_complete(capsys):
    code, out, err = _run(["rules", "--format", "json"], capsys)

    assert code == 0
    assert err == ""
    data = json.loads(out)
    listed = [row["id"] for row in data["rules"]]
    assert listed == sorted(listed)
    assert listed == rule_ids()
    assert data["count"] == len(RULES)
    for row in data["rules"]:
        assert set(row) == {"id", "name", "severity", "applies_to", "summary"}
        assert row["severity"] in ("error", "warning", "note")
        assert row["applies_to"]
        assert row["summary"]


def test_rules_text_lists_every_rule(capsys):
    code, out, _err = _run(["rules"], capsys)

    assert code == 0
    for rule_id in rule_ids():
        assert rule_id in out


def test_catalogue_covers_every_rule_id_in_the_code():
    source = (ROOT / "src" / "cutproof" / "report.py").read_text(encoding="utf-8")
    in_code = set(re.findall(r'"(cutproof/[a-z-]+)"', source))

    assert in_code
    assert in_code == set(rule_ids())


def test_catalogue_covers_the_rules_that_a_run_emits(tmp_path, capsys):
    feed = _write(
        tmp_path / "feed.json",
        {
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
        },
    )
    code, out, _err = _run(["solve", str(feed), "--format", "sarif"], capsys)
    assert code == 1
    emitted = {row["ruleId"] for row in json.loads(out)["runs"][0]["results"]}
    assert emitted == {"cutproof/blind-path"}

    plan = tmp_path / "plan.json"
    assert _run(["solve", str(feed), "-o", str(plan), "--fail-on", "never"], capsys)[0] == 0
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["total_cost"] = "0"
    plan.write_text(json.dumps(data), encoding="utf-8")
    _code, out, _err = _run(["verify", str(feed), str(plan), "--format", "sarif"], capsys)
    emitted = {row["ruleId"] for row in json.loads(out)["runs"][0]["results"]}
    assert "cutproof/verify-failed" in emitted

    known = set(rule_ids())
    assert emitted <= known


def _run_example(example, tmp_path, capsys) -> set[str]:
    feed = _write(tmp_path / "feed.json", example.feed)
    if example.plan_edit is None:
        cli.main(["solve", str(feed), *example.solve_args, "--format", "sarif"])
        out, err = capsys.readouterr()
        assert err == "", err
        sarif = json.loads(out)
    else:
        plan = tmp_path / "plan.json"
        assert cli.main(["solve", str(feed), *example.solve_args, "-o", str(plan)]) in (0, 1)
        capsys.readouterr()
        data = json.loads(plan.read_text(encoding="utf-8"))
        if example.plan_edit == "total_cost":
            data["total_cost"] = "0"
        elif example.plan_edit == "drop_fingerprint":
            data.pop("fingerprint", None)
        plan.write_text(json.dumps(data), encoding="utf-8")
        cli.main(["verify", str(feed), str(plan), "--format", "sarif"])
        out, err = capsys.readouterr()
        assert err == "", err
        sarif = json.loads(out)
    return {row["ruleId"] for row in sarif["runs"][0]["results"]}


@pytest.mark.parametrize("rule", RULES, ids=[rule.id for rule in RULES])
def test_the_two_examples_do_what_the_sheet_says(rule, tmp_path, capsys):
    fired = _run_example(rule.trigger, tmp_path, capsys)
    assert rule.id in fired, fired

    quiet = _run_example(rule.clean, tmp_path, capsys)
    assert rule.id not in quiet, quiet


def test_catalogue_payload_is_json_serialisable():
    text = json.dumps(catalogue_payload(), ensure_ascii=False)
    assert "cutproof/" in text
