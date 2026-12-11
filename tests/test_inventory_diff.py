import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _feed(shares, control_costs):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": shares,
        "controls": [
            {"id": "dis_u1", "type": "disable_account", "account": "u1", "cost": control_costs[0]},
            {"id": "dis_u2", "type": "disable_account", "account": "u2", "cost": control_costs[1]},
        ],
    }
    return feed


def _shares(which):
    out = []
    if "s1" in which:
        out.append(
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        )
    if "s2" in which:
        out.append(
            {
                "id": "s2",
                "path": "H1/s2",
                "host": "h1",
                "allowed_accounts": ["u2"],
                "sensitive": True,
            }
        )
    return out


def test_inventory_diff_cost_down_and_route_closed(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps(_feed(_shares(["s1", "s2"]), [5, 5])), encoding="utf-8")
    new.write_text(json.dumps(_feed(_shares(["s1"]), [5, 5])), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new), "--format", "json"], capsys)
    assert code == 0
    assert _err == ""
    payload = json.loads(out)
    assert payload["cost_before"] == 10.0
    assert payload["cost_after"] == 5.0
    assert payload["cost_delta"] == -5.0
    assert payload["controls_added"] == []
    assert payload["controls_removed"] == []
    assert payload["controls_cost_changed"] == []
    closed = [" -> ".join(p) for p in payload["closed_paths"]]
    assert any("s2" in p for p in closed)
    assert payload["opened_paths"] == []
    assert payload["optimal_before"] is True
    assert payload["optimal_after"] is True
    assert payload["cuts_before"] == ["dis_u1", "dis_u2"]
    assert payload["cuts_after"] == ["dis_u1"]


def test_inventory_diff_cost_up_and_route_opened(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps(_feed(_shares(["s1"]), [5, 5])), encoding="utf-8")
    new.write_text(json.dumps(_feed(_shares(["s1", "s2"]), [5, 5])), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new), "--format", "json"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert payload["cost_before"] == 5.0
    assert payload["cost_after"] == 10.0
    assert payload["cost_delta"] == 5.0
    opened = [" -> ".join(p) for p in payload["opened_paths"]]
    assert any("s2" in p for p in opened)
    assert payload["closed_paths"] == []
    assert payload["optimal_before"] is True
    assert payload["optimal_after"] is True


def test_inventory_diff_control_cost_change(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps(_feed(_shares(["s1"]), [3, 5])), encoding="utf-8")
    new.write_text(json.dumps(_feed(_shares(["s1"]), [9, 5])), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new), "--format", "json"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert payload["cost_before"] == 3.0
    assert payload["cost_after"] == 9.0
    assert payload["cost_delta"] == 6.0
    assert payload["controls_cost_changed"] == [{"id": "dis_u1", "before": 3, "after": 9}]


def test_inventory_diff_markdown_output(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps(_feed(_shares(["s1", "s2"]), [5, 5])), encoding="utf-8")
    new.write_text(json.dumps(_feed(_shares(["s1"]), [5, 5])), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new), "--format", "md"], capsys)
    assert code == 0
    assert _err == ""
    assert "# cutproof diff (inventories)" in out
    assert "| Change | Control | Before | After |" in out
    assert "Cost before:" in out
    assert "Cost after:" in out
    assert "| Change | Route |" in out
    assert "closed" in out


def test_inventory_diff_no_changes(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    feed = _feed(_shares(["s1"]), [5, 5])
    old.write_text(json.dumps(feed), encoding="utf-8")
    new.write_text(json.dumps(feed), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new), "--format", "md"], capsys)
    assert code == 0
    assert "| (none) | | | |" in out
    assert "| (none) | |" in out


def test_inventory_diff_removed_control_text(tmp_path, capsys):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    oldf = _feed(_shares(["s1"]), [5, 5])
    newf = _feed(_shares(["s1"]), [5, 5])
    newf["controls"] = [c for c in newf["controls"] if c["id"] != "dis_u2"]
    newf["controls"].append({"id": "newc", "type": "disable_account", "account": "u2", "cost": 7})
    old.write_text(json.dumps(oldf), encoding="utf-8")
    new.write_text(json.dumps(newf), encoding="utf-8")

    code, out, _err = _run(["diff", str(old), str(new)], capsys)
    assert code == 0
    assert "controls added" in out
    assert "controls removed" in out
    assert "newc" in out
    assert "dis_u2" in out
