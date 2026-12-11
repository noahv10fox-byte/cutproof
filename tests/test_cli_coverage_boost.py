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


def test_validate_missing_file(tmp_path, capsys):
    code, _out, err = _run(["validate", str(tmp_path / "nope.json")], capsys)
    assert code == 2
    assert "cannot read" in err.lower()


def test_validate_invalid_json(tmp_path, capsys):
    p = tmp_path / "bad.json"
    p.write_text("{", encoding="utf-8")
    code, _out, _err = _run(["validate", str(p)], capsys)
    assert code == 2


def test_validate_valid_feed(tmp_path, capsys):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _err = _run(["validate", str(p)], capsys)
    assert code == 0
    assert "valid" in out.lower()


def test_validate_invalid_feed_reports_errors(tmp_path, capsys):
    # negative cost caught by schema/semantic
    feed = _feed()
    feed["controls"][0]["cost"] = -1
    p = tmp_path / "f.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    code, _out, err = _run(["validate", str(p)], capsys)
    assert code in (1, 2)
    assert err.strip() != ""


def test_controls_command(tmp_path, capsys):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(_feed()), encoding="utf-8")
    code, out, _err = _run(["controls", str(p)], capsys)
    assert code == 0
    assert "dis_u1" in out


def test_analyze_missing_file(tmp_path, capsys):
    code, _out, _err = _run(["analyze", str(tmp_path / "nope.json")], capsys)
    assert code == 2


def test_analyze_invalid_json(tmp_path, capsys):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    code, _out, _err = _run(["analyze", str(p)], capsys)
    assert code == 2


def test_diff_missing_file(tmp_path, capsys):
    a = tmp_path / "a.json"
    a.write_text(json.dumps(_feed()), encoding="utf-8")
    code, _out, _err = _run(["diff", str(a), str(tmp_path / "nope.json")], capsys)
    assert code == 2


def test_report_missing_plan(tmp_path, capsys):
    f = tmp_path / "f.json"
    f.write_text(json.dumps(_feed()), encoding="utf-8")
    code, _out, _err = _run(["report", str(f), str(tmp_path / "missing.json")], capsys)
    assert code == 2


def test_keygen_roundtrip(tmp_path, capsys):
    out = tmp_path / "key.pem"
    code, _o, _e = _run(["keygen", "--out", str(out)], capsys)
    assert code == 0
    assert out.exists()
    data = out.read_bytes()
    assert len(data) > 16
