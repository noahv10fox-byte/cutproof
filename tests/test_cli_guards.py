"""CLI guard branches: exclude, signing, verify IO, report and diff modes."""

import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _feed(cost=1, extra_accounts=()):
    return {
        "accounts": [{"id": "u1", "name": "u1"}] + [{"id": a, "name": a} for a in extra_accounts],
        "hosts": [{"id": "h1", "name": "H1"}],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "c1", "type": "disable_account", "account": "u1", "cost": cost}],
    }


def _write(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_analyze_unknown_exclude_is_an_error(tmp_path, capsys):
    path = _write(tmp_path, "f.json", _feed())

    code, out, err = _run(["analyze", str(path), "--exclude", "ghost"], capsys)

    assert code == 2
    assert out == ""
    assert "unknown control: 'ghost'" in err


def test_analyze_disabled_exclude_is_an_error(tmp_path, capsys):
    feed = _feed()
    feed["controls"][0]["enabled"] = False
    path = _write(tmp_path, "f.json", feed)

    code, _out, err = _run(["analyze", str(path), "--exclude", "c1"], capsys)

    assert code == 2
    assert "control is disabled: 'c1'" in err


def test_analyze_exhaustive_solve_runs_to_completion(tmp_path, capsys):
    path = _write(tmp_path, "f.json", _feed())

    code, out, _err = _run(["solve", str(path), "--exhaustive", "--json"], capsys)

    assert code == 0
    assert json.loads(out)["optimal"] is True


def test_solve_sign_with_missing_key_file(tmp_path, capsys):
    path = _write(tmp_path, "f.json", _feed())
    missing = tmp_path / "nope.pem"

    code, out, err = _run(["solve", str(path), "--sign-key", str(missing), "--json"], capsys)

    assert code == 2
    assert out == ""
    assert "cannot sign plan" in err
    assert "nope.pem" in err


def test_solve_sign_rejects_a_non_ed25519_key(tmp_path, capsys):
    path = _write(tmp_path, "f.json", _feed())
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    key_path = tmp_path / "rsa.pem"
    key_path.write_bytes(pem)

    code, out, err = _run(["solve", str(path), "--sign-key", str(key_path), "--json"], capsys)

    assert code == 2
    assert out == ""
    assert "cannot sign plan" in err
    assert "ed25519" in err


def test_verify_missing_plan_file(tmp_path, capsys):
    feed = _write(tmp_path, "f.json", _feed())
    missing = tmp_path / "plan.json"

    code, out, err = _run(["verify", str(feed), str(missing)], capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_IO]" in err
    assert "cannot read" in err


def test_verify_rejects_a_directory_as_plan(tmp_path, capsys):
    feed = _write(tmp_path, "f.json", _feed())
    plan_dir = tmp_path / "plan_dir"
    plan_dir.mkdir()

    code, out, err = _run(["verify", str(feed), str(plan_dir)], capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_FILE]" in err


def test_verify_invalid_plan_json(tmp_path, capsys):
    feed = _write(tmp_path, "f.json", _feed())
    plan = tmp_path / "plan.json"
    plan.write_text("{", encoding="utf-8")

    code, out, err = _run(["verify", str(feed), str(plan)], capsys)

    assert code == 2
    assert out == ""
    assert "[PLAN_JSON]" in err


def test_verify_unsigned_plan_with_pubkey_exits_2(tmp_path, capsys):
    feed = _write(tmp_path, "f.json", _feed())
    plan = tmp_path / "plan.json"
    code, out, _err = _run(["solve", str(feed), "--json", "-o", str(plan)], capsys)
    assert code == 0
    assert out
    keys = tmp_path / "keys"
    assert _run(["keygen", "--out", str(keys)], capsys)[0] == 0

    code, _out, err = _run(
        ["verify", str(feed), str(plan), "--pubkey", str(keys / "cutproof.pub")], capsys
    )

    assert code == 2
    assert err == ""


def test_report_without_a_plan_path_is_an_error(capsys):
    code, out, err = _run(["report"], capsys)

    assert code == 2
    assert out == ""
    assert "give plan.json" in err


def test_report_with_three_paths_is_an_error(tmp_path, capsys):
    code, _out, err = _run(["report", "a.json", "b.json", "c.json"], capsys)

    assert code == 2
    assert "give plan.json" in err


def test_report_text_format(tmp_path, capsys):
    feed = _write(tmp_path, "f.json", _feed())
    plan = tmp_path / "plan.json"
    assert _run(["solve", str(feed), "--json", "-o", str(plan)], capsys)[0] == 0

    code, out, _err = _run(["report", str(plan), "--format", "text"], capsys)

    assert code == 0
    assert "CUTPROOF" in out


def _plan_old():
    return {
        "accepted": [{"path": ["u1", "s1"], "risk": 0.2}],
        "blind": [{"path": ["u2", "s1"]}],
        "selected": [{"id": "c1"}],
        "total_cost": 5,
    }


def _plan_new():
    return {
        "accepted": [{"path": ["u1", "s1"], "risk": 0.9}, {"path": ["u3", "s1"], "risk": 0.1}],
        "blind": [],
        "selected": [{"id": "c1"}, {"id": "c2"}],
        "total_cost": 9,
    }


def _plan_files(tmp_path):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps(_plan_old()), encoding="utf-8")
    b.write_text(json.dumps(_plan_new()), encoding="utf-8")
    return a, b


def test_diff_plans_text_json_and_markdown(tmp_path, capsys):
    a, b = _plan_files(tmp_path)

    code, out, _err = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "CUTPROOF" in out
    assert "cost change" in out
    assert "resolved" in out

    code, out, _err = _run(["diff", str(a), str(b), "--format", "json"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert payload["cost_change"] == 4.0
    assert payload["cuts_added"] == ["c2"]
    assert payload["by_type"]["new"] == {"s1": 1}
    assert payload["changed"][0]["delta"] == 0.7

    code, out, _err = _run(["diff", str(a), str(b), "--format", "md"], capsys)
    assert code == 0
    assert "| new | s1 |" in out
    assert "| resolved | s1 |" in out
    assert "| changed | s1 |" in out


def test_diff_threshold_hides_small_changes(tmp_path, capsys):
    a, b = _plan_files(tmp_path)

    code, out, _err = _run(
        ["diff", str(a), str(b), "--format", "json", "--risk-delta", "1.0"], capsys
    )

    assert code == 0
    assert json.loads(out)["changed"] == []


def test_diff_non_numeric_values_are_reported_as_unknown(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(
        json.dumps({"accepted": [{"path": ["u1"], "risk": "n/a"}], "total_cost": "n/a"}),
        encoding="utf-8",
    )
    b.write_text(
        json.dumps({"accepted": [{"path": ["u1"], "risk": "n/a"}], "total_cost": "n/a"}),
        encoding="utf-8",
    )

    code, out, _err = _run(["diff", str(a), str(b), "--format", "json"], capsys)

    assert code == 0
    payload = json.loads(out)
    assert payload["cost_change"] is None
    assert payload["changed"] == []

    code, out, _err = _run(["diff", str(a), str(b)], capsys)
    assert code == 0
    assert "cost change  : unknown" in out


def test_diff_blind_replaces_risk_and_fails_on_regression(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(
        json.dumps({"accepted": [{"path": ["u1", "s1"], "risk": 0.5}]}),
        encoding="utf-8",
    )
    b.write_text(json.dumps({"blind": [{"path": ["u1", "s1"]}]}), encoding="utf-8")

    code, out, _err = _run(["diff", str(a), str(b), "--format", "json"], capsys)
    assert code == 0
    assert json.loads(out)["changed"][0]["to"] == "blind"

    code, _out, _err = _run(["diff", str(a), str(b), "--fail-on", "regression"], capsys)
    assert code == 1


def test_diff_fail_on_new(tmp_path, capsys):
    a, b = _plan_files(tmp_path)

    code, _out, _err = _run(["diff", str(a), str(b), "--fail-on", "new"], capsys)

    assert code == 1


def test_diff_markdown_with_no_changes(tmp_path, capsys):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"selected": []}), encoding="utf-8")
    b.write_text(json.dumps({"selected": []}), encoding="utf-8")

    code, out, _err = _run(["diff", str(a), str(b), "--format", "md"], capsys)

    assert code == 0
    assert "| (none) |" in out


def test_inventory_diff_text_lists_cost_and_route_changes(tmp_path, capsys):
    old = _feed(cost=5)
    new = _feed(cost=7, extra_accounts=("u2",))
    new["shares"][0]["allowed_accounts"] = ["u1", "u2"]
    new["controls"].append({"id": "c2", "type": "disable_account", "account": "u2", "cost": 3})
    old_path = _write(tmp_path, "old.json", old)
    new_path = _write(tmp_path, "new.json", new)

    code, out, _err = _run(["diff", str(old_path), str(new_path)], capsys)

    assert code == 0
    assert "controls added   : 1 c2" in out
    assert "~ c1: 5 -> 7" in out
    assert "routes opened" in out
    assert "  + " in out
    assert "cost delta" in out


def test_inventory_diff_markdown(tmp_path, capsys):
    old_path = _write(tmp_path, "old.json", _feed(cost=5))
    new_path = _write(tmp_path, "new.json", _feed(cost=7))

    code, out, _err = _run(["diff", str(old_path), str(new_path), "--format", "md"], capsys)

    assert code == 0
    assert "diff (inventories)" in out
    assert "c1" in out


def test_validate_json_reports_semantic_errors(tmp_path, capsys):
    feed = _feed()
    feed["accounts"] = [{"id": "u1", "name": "u1"}, {"id": "u1", "name": "again"}]
    path = _write(tmp_path, "f.json", feed)

    code, out, _err = _run(["validate", str(path), "--json"], capsys)

    assert code == 1
    payload = json.loads(out)
    assert payload["valid"] is False
    assert len(payload["errors"]) == 1
    assert "more than once" in payload["errors"][0]["message"]
