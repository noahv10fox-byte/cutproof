import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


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


def test_solve_json_has_schema_version(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _ = _run(["solve", str(f), "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["schema_version"] == "1.0"


def test_diff_inventory_json_has_schema_version(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps(_feed()), encoding="utf-8")
    b.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _ = _run(["diff", str(a), str(b), "--format", "json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["schema_version"] == "1.0"


def test_diff_plan_json_has_schema_version(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    pa = tmp_path / "pa.json"
    pb = tmp_path / "pb.json"
    code, out, _ = _run(["solve", str(f), "--json", "-o", str(pa)], capsys)
    assert code == 0
    code, out, _ = _run(["solve", str(f), "--json", "-o", str(pb)], capsys)
    assert code == 0
    code, out, _ = _run(["diff", str(pa), str(pb), "--format", "json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["schema_version"] == "1.0"
