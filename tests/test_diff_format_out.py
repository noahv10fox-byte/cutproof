"""cutproof diff: markdown output and --out for both plan and inventory diffs."""

from __future__ import annotations

import json
from pathlib import Path

from cutproof import cli
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _feed(shares, cost=5):
    return {
        "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": shares,
        "controls": [
            {"id": "dis_u1", "type": "disable_account", "account": "u1", "cost": cost},
            {"id": "dis_u2", "type": "disable_account", "account": "u2", "cost": cost},
        ],
    }


def _share(share_id, account):
    return {
        "id": share_id,
        "path": f"H1/{share_id}",
        "host": "h1",
        "allowed_accounts": [account],
        "sensitive": True,
    }


def test_inventory_markdown_goes_to_the_file(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    target = tmp_path / "diff.md"
    old.write_text(json.dumps(_feed([_share("s1", "u1"), _share("s2", "u2")])), encoding="utf-8")
    new.write_text(json.dumps(_feed([_share("s1", "u1")])), encoding="utf-8")

    code, out, err = _run(
        ["diff", str(old), str(new), "--format", "markdown", "--out", str(target)], capsys
    )
    assert code == 0
    assert out == ""
    assert err == ""
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# cutproof diff (inventories)")
    assert "| Change | Control | Before | After |" in text


def test_inventory_markdown_alias_matches_md(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps(_feed([_share("s1", "u1")])), encoding="utf-8")
    new.write_text(json.dumps(_feed([_share("s1", "u1")], cost=9)), encoding="utf-8")

    code_md, out_md, _ = _run(["diff", str(old), str(new), "--format", "md"], capsys)
    code_word, out_word, _ = _run(["diff", str(old), str(new), "--format", "markdown"], capsys)
    assert code_md == code_word == 0
    assert out_md == out_word
    assert "Cost after:" in out_word


def test_inventory_text_output_can_go_to_a_file(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    target = tmp_path / "diff.txt"
    old.write_text(json.dumps(_feed([_share("s1", "u1")])), encoding="utf-8")
    new.write_text(json.dumps(_feed([_share("s1", "u1"), _share("s2", "u2")])), encoding="utf-8")

    code, out, _ = _run(["diff", str(old), str(new), "--out", str(target)], capsys)
    assert code == 0
    assert out == ""
    text = target.read_text(encoding="utf-8")
    assert "CUTPROOF — diff (inventories)" in text
    assert "routes opened" in text
    assert text.endswith("\n")


def _plan_file(tmp_path, name, shares):
    data = _feed(shares)
    # No controls: every route stays a finding, so the plan diff has rows.
    data["controls"] = []
    feed = parse_feed(data, "feed.json")
    plan = plan_payload(solve_feed(feed))
    path = tmp_path / name
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def test_plan_markdown_goes_to_the_file(tmp_path, capsys):
    old = _plan_file(tmp_path, "old.json", [_share("s1", "u1")])
    new = _plan_file(tmp_path, "new.json", [_share("s1", "u1"), _share("s2", "u2")])
    target = tmp_path / "plans.md"

    code, out, err = _run(
        ["diff", str(old), str(new), "--format", "markdown", "--out", str(target)], capsys
    )
    assert code == 0
    assert out == ""
    assert err == ""
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# cutproof diff (plans)")
    assert "## Routes" in text
    assert "## Cuts" in text
    assert "| new |" in text


def test_plan_json_output_can_go_to_a_file(tmp_path, capsys):
    old = _plan_file(tmp_path, "old.json", [_share("s1", "u1")])
    new = _plan_file(tmp_path, "new.json", [_share("s1", "u1"), _share("s2", "u2")])
    target = tmp_path / "plans.json"

    code, out, _ = _run(
        ["diff", str(old), str(new), "--format", "json", "--out", str(target)], capsys
    )
    assert code == 0
    assert out == ""
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert len(payload["new"]) >= 1


def test_fail_on_still_works_with_out(tmp_path, capsys):
    old = _plan_file(tmp_path, "old.json", [_share("s1", "u1")])
    new = _plan_file(tmp_path, "new.json", [_share("s1", "u1"), _share("s2", "u2")])
    target = tmp_path / "plans.md"

    code, out, _ = _run(
        [
            "diff",
            str(old),
            str(new),
            "--format",
            "markdown",
            "--fail-on",
            "new",
            "--out",
            str(target),
        ],
        capsys,
    )
    assert code == 1
    assert out == ""
    assert Path(target).is_file()
