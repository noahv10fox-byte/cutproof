import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli
from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload, render_solve, render_verify
from cutproof.solver import solve_feed


def _tmp():
    return tempfile.mkdtemp()


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f)


def _run(argv):
    old = sys.argv
    sys.argv = ["cutproof"] + argv
    try:
        return cli.main()
    except SystemExit as e:
        return e.code
    finally:
        sys.argv = old


def test_render_blind_and_accepted():
    feed = parse_feed(
        {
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
            "controls": [],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
        },
        "t",
    )
    run = solve_feed(feed, metric="risk")
    text = render_solve(run, show_witness=True)
    assert "Blind spots" in text or "blind" in text.lower()


def test_diff_text_with_changes():
    tmp = _tmp()
    try:
        base = {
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
            "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 1000}],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
        }
        worse = json.loads(json.dumps(base))
        worse["risk"]["impact"]["s1"] = 200
        fa = os.path.join(tmp, "a.json")
        fb = os.path.join(tmp, "b.json")
        _write(fa, base)
        _write(fb, worse)
        pa = os.path.join(tmp, "pa.json")
        pb = os.path.join(tmp, "pb.json")
        import subprocess

        subprocess.run(
            [sys.executable, "cutproof.py", "solve", fa, "--metric", "risk", "--format", "json"],
            stdout=open(pa, "w"),  # noqa: SIM115
            check=False,
        )
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", fb, "--metric", "risk", "--format", "json"],
            stdout=open(pb, "w"),  # noqa: SIM115
            check=False,
        )
        rc = _run(["diff", pa, pb])
        assert rc == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_verify_fail_text():
    tmp = _tmp()
    try:
        feed = parse_feed(
            {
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
            },
            "t",
        )
        run = solve_feed(feed)
        payload = plan_payload(run)
        payload["total_cost"] = 999
        report = verify_plan(feed, payload)
        text = render_verify(report, "p.json")
        assert "FAIL" in text
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
