import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _feed(tmp_path):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1", "local_admin_accounts": ["u1"]}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    p = tmp_path / "f.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    return p


def test_report_markdown(tmp_path, capsys):
    feed = _feed(tmp_path)
    plan_path = tmp_path / "plan.json"
    code, out, _err = _run(["solve", str(feed), "--json", "-o", str(plan_path)], capsys)
    assert code == 0

    code, out, _err = _run(["report", str(plan_path), "--format", "md"], capsys)
    assert code == 0
    assert _err == ""
    assert "# cutproof report" in out
    assert "## Selected cuts" in out
    assert "| ID | Type | Cost | Covers paths |" in out
    assert "| c1 | disable_account | 5 |" in out
    assert "## Routes and cut" in out
    assert "| Kind | Route | Covered by / risk |" in out
    assert "| cut |" in out
    assert "u1 -> h1" in out or "u1 ->" in out
    assert "## Verify" in out
    assert "cutproof verify" in out


def test_report_markdown_empty(tmp_path, capsys):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": [
            {"id": "s1", "path": "H1/s1", "host": "h1", "allowed_accounts": [], "sensitive": True}
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    fpath = tmp_path / "f.json"
    fpath.write_text(json.dumps(feed), encoding="utf-8")
    plan_path = tmp_path / "plan.json"
    code, out, _err = _run(["solve", str(fpath), "--json", "-o", str(plan_path)], capsys)
    assert code == 0

    code, out, _err = _run(["report", str(plan_path), "--format", "md"], capsys)
    assert code == 0
    assert "| (none) | | | |" in out
    assert "| (none) | | |" in out


def test_plan_diff_markdown(tmp_path, capsys):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1", "local_admin_accounts": ["u1"]}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    fpath = tmp_path / "f.json"
    fpath.write_text(json.dumps(feed), encoding="utf-8")
    plan_a = tmp_path / "a.json"
    plan_b = tmp_path / "b.json"
    code, out, _err = _run(["solve", str(fpath), "--json", "-o", str(plan_a)], capsys)
    assert code == 0
    code, out, _err = _run(["solve", str(fpath), "--json", "-o", str(plan_b)], capsys)
    assert code == 0

    code, out, _err = _run(["diff", str(plan_a), str(plan_b), "--format", "md"], capsys)
    assert code == 0
    assert "# cutproof diff (plans)" in out
    assert "## Routes" in out
    assert "## Cuts" in out


def test_inventory_diff_text_output(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "dis_u1", "type": "disable_account", "account": "u1", "cost": 5},
            {"id": "dis_u2", "type": "disable_account", "account": "u2", "cost": 5},
        ],
    }
    old.write_text(json.dumps(feed), encoding="utf-8")
    new.write_text(json.dumps(feed), encoding="utf-8")
    code, out, _err = _run(["diff", str(old), str(new)], capsys)
    assert code == 0
    assert "CUTPROOF — diff (inventories)" in out
    assert "cost before :" in out


def test_plan_diff_markdown_with_changes(tmp_path, capsys):
    feed_a = {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1", "local_admin_accounts": ["u1"]}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    feed_b = {
        "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
        "hosts": [{"id": "h1", "name": "H1", "local_admin_accounts": ["u1", "u2"]}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1", "u2"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c1", "type": "disable_account", "account": "u1", "cost": 5},
            {"id": "c2", "type": "disable_account", "account": "u2", "cost": 3},
        ],
    }
    fa = tmp_path / "a.json"
    fb = tmp_path / "b.json"
    fa.write_text(json.dumps(feed_a), encoding="utf-8")
    fb.write_text(json.dumps(feed_b), encoding="utf-8")
    plan_a = tmp_path / "pa.json"
    plan_b = tmp_path / "pb.json"
    code, out, _err = _run(["solve", str(fa), "--json", "-o", str(plan_a)], capsys)
    assert code == 0
    code, out, _err = _run(["solve", str(fb), "--json", "-o", str(plan_b)], capsys)
    assert code == 0

    code, out, _err = _run(["diff", str(plan_a), str(plan_b), "--format", "md"], capsys)
    assert code == 0
    assert "# cutproof diff (plans)" in out
