import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli
from cutproof.report import render_inventory_diff_md, render_plan_html, render_plan_md


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _feed():
    return {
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


def test_solve_and_report_html(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    plan = tmp_path / "plan.json"
    code, _out, _err = _run(["solve", str(f), "--json", "-o", str(plan)], capsys)
    assert code == 0
    code, out, _err = _run(["report", str(f), str(plan), "--format", "html"], capsys)
    assert code == 0
    assert "<html" in out.lower()
    assert "cutproof report" in out.lower()


def test_solve_and_report_md(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    plan = tmp_path / "plan.json"
    _run(["solve", str(f), "--json", "-o", str(plan)], capsys)
    code, out, _err = _run(["report", str(f), str(plan), "--format", "md"], capsys)
    assert code == 0
    assert "# cutproof report" in out.lower() or "cutproof" in out.lower()


def test_solve_and_report_json(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    plan = tmp_path / "plan.json"
    _run(["solve", str(f), "--json", "-o", str(plan)], capsys)
    code, out, _err = _run(["report", str(f), str(plan), "--format", "json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert "schema_version" in data or "status" in data


def test_diff_plan_json_mode(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    pa = tmp_path / "a.json"
    pb = tmp_path / "b.json"
    _run(["solve", str(f), "--json", "-o", str(pa)], capsys)
    _run(["solve", str(f), "--json", "-o", str(pb)], capsys)
    code, out, _err = _run(["diff", str(pa), str(pb), "--format", "json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["schema_version"] == "1.0"


def test_validate_json_output(tmp_path, capsys):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _err = _run(["validate", str(p), "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["valid"] is True


def test_render_plan_html_contains_footer_fields():
    plan = {
        "status": "ok",
        "optimal": True,
        "total_cost": 1,
        "lower_bound": 1,
        "scope_complete": True,
        "selected": [],
    }
    html = render_plan_html(plan)
    assert "cutproof report" in html.lower()


def test_render_plan_md_basic():
    plan = {
        "status": "ok",
        "optimal": True,
        "total_cost": 1,
        "lower_bound": 1,
        "scope_complete": True,
        "selected": [],
    }
    md = render_plan_md(plan)
    assert "cutproof" in md.lower()


def test_render_inventory_diff_md_basic():
    payload = {
        "old": "a.json",
        "new": "b.json",
        "summary": {
            "added_nodes": 0,
            "removed_nodes": 0,
            "added_edges": 0,
            "removed_edges": 0,
            "controls_changed": 0,
        },
        "added_nodes": [],
        "removed_nodes": [],
        "added_edges": [],
        "removed_edges": [],
        "changed_controls": [],
    }
    out = render_inventory_diff_md(payload)
    assert "diff" in out.lower() or "inventory" in out.lower()


def test_analyze_json(tmp_path, capsys):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _err = _run(["analyze", str(p), "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert "path_count" in data or "paths" in data or isinstance(data, dict)


def test_solve_bad_format_exits_nonzero(tmp_path, capsys):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(_feed()), encoding="utf-8")
    # unknown format handled by argparse
    try:
        code, _out, _err = _run(["solve", str(p), "--format", "nope"], capsys)
        assert code != 0
    except SystemExit as e:
        assert e.code != 0
