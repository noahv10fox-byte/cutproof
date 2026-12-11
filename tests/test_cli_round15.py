import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _write_feed(tmp_path):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}],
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
        "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    p = tmp_path / "f.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    return p


def _write_gap_feed(tmp_path):
    # small feed where budget_nodes=1 still yields optimal after local search
    # so use a case where we can force non-optimal by giving a tiny budget via CLI? no,
    # but we can construct: solve with --budget-nodes 1 on a case that local search
    # cannot close. Easier: use a plan file and require-optimal on a crafted non-optimal plan.
    feed = {
        "accounts": [{"id": f"a{i}", "name": f"a{i}"} for i in range(4)],
        "hosts": [
            {
                "id": "h0",
                "name": "H0",
                "reachable_accounts": ["a2"],
                "local_admin_accounts": ["a1"],
            },
            {
                "id": "h1",
                "name": "H1",
                "reachable_accounts": ["a1", "a2"],
                "local_admin_accounts": ["a0"],
            },
        ],
        "groups": [],
        "shares": [
            {
                "id": "s0",
                "path": "//h0/s0",
                "host": "h1",
                "allowed_accounts": ["a0"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "dis0", "type": "disable_account", "account": "a0", "cost": 16},
            {"id": "dis1", "type": "disable_account", "account": "a1", "cost": 16},
            {"id": "dis2", "type": "disable_account", "account": "a2", "cost": 24},
            {"id": "dis3", "type": "disable_account", "account": "a3", "cost": 13},
            {"id": "seg0", "type": "segment_host", "host": "h0", "cost": 30},
            {"id": "seg1", "type": "segment_host", "host": "h1", "cost": 6},
            {
                "id": "rev0_0",
                "type": "remove_share_access",
                "principal": "a0",
                "share": "s0",
                "cost": 13,
            },
            {
                "id": "rev0_1",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s0",
                "cost": 9,
            },
            {
                "id": "rev0_2",
                "type": "remove_share_access",
                "principal": "a2",
                "share": "s0",
                "cost": 10,
            },
            {
                "id": "rev0_3",
                "type": "remove_share_access",
                "principal": "a3",
                "share": "s0",
                "cost": 3,
            },
        ],
    }
    p = tmp_path / "gap.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    return p


def test_require_optimal_passes_on_optimal(tmp_path, capsys):
    feed = _write_feed(tmp_path)
    code, out, _ = _run(["solve", str(feed), "--json", "--require-optimal"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert payload["optimal"] is True


def test_fail_on_verify_fails_on_tampered_plan(tmp_path, capsys):
    feed = _write_feed(tmp_path)
    plan_path = tmp_path / "plan.json"
    code, _out, _ = _run(["solve", str(feed), "--json", "-o", str(plan_path)], capsys)
    assert code == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    # tamper: change a cost so cost_matches fails
    plan["selected"][0]["cost"] = 999
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    code2, out2, _ = _run(
        ["verify", str(feed), str(plan_path), "--json", "--fail-on-verify"], capsys
    )
    payload = json.loads(out2)
    assert code2 == 1
    assert payload["ok"] is False


def test_fail_on_verify_passes_on_good_plan(tmp_path, capsys):
    feed = _write_feed(tmp_path)
    plan_path = tmp_path / "plan.json"
    _run(["solve", str(feed), "--json", "-o", str(plan_path)], capsys)
    code, out, _ = _run(["verify", str(feed), str(plan_path), "--json", "--fail-on-verify"], capsys)
    payload = json.loads(out)
    # may have "sin firma" warning -> fail-on-verify would exit 1
    # so this test asserts the strict behavior honestly
    if payload["warnings"]:
        assert code == 1
    else:
        assert code == 0
        assert payload["ok"] is True


def test_diff_shows_cuts_and_cost_change(tmp_path, capsys):
    feed_a = {
        "accounts": [{"id": "u1", "name": "u1"}],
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
            {"id": "c1", "type": "disable_account", "account": "u1", "cost": 5},
            {
                "id": "c2",
                "type": "remove_share_access",
                "principal": "u1",
                "share": "s1",
                "cost": 50,
            },
        ],
    }
    feed_b = {
        "accounts": [{"id": "u1", "name": "u1"}],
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
            {"id": "c1", "type": "disable_account", "account": "u1", "cost": 50},
            {
                "id": "c2",
                "type": "remove_share_access",
                "principal": "u1",
                "share": "s1",
                "cost": 5,
            },
        ],
    }
    pa = tmp_path / "a.json"
    pb = tmp_path / "b.json"
    pa.write_text(json.dumps(feed_a), encoding="utf-8")
    pb.write_text(json.dumps(feed_b), encoding="utf-8")
    plan_a = tmp_path / "pa.json"
    plan_b = tmp_path / "pb.json"
    _run(["solve", str(pa), "--json", "-o", str(plan_a)], capsys)
    _run(["solve", str(pb), "--json", "-o", str(plan_b)], capsys)
    code, out, _ = _run(["diff", str(plan_a), str(plan_b), "--format", "json"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert "cuts_added" in payload
    assert "cuts_removed" in payload
    assert "cost_change" in payload
    # c1 was selected in a (cheaper), c2 in b (cheaper) -> swap
    assert "c2" in payload["cuts_added"]
    assert "c1" in payload["cuts_removed"]
    assert payload["cost_change"] == 0.0
