import json
import os
import subprocess
import sys
import tempfile


def _run(args):
    return subprocess.run(
        [sys.executable, "cutproof.py", *args], capture_output=True, text=True, check=False
    )


def _feed(tmp):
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
        "controls": [{"id": "c-disable", "type": "disable_account", "account": "u1", "cost": 40}],
    }
    p = os.path.join(tmp, "feed.json")
    with open(p, "w") as f:
        json.dump(feed, f)
    return p


def test_cli_analyze_json():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["analyze", feed, "--json"])
        assert r.returncode == 0


def test_cli_controls():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["controls", feed])
        assert r.returncode == 0


def test_cli_solve_exhaustive():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "--exhaustive", "-o", plan])
        assert r.returncode in (0, 1)


def test_cli_verify_json():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "-o", plan])
        assert r.returncode in (0, 1)
        r2 = _run(["verify", feed, plan, "--json"])
        assert r2.returncode in (0, 1)


def test_cli_solve_seed_samples():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        # add risk
        with open(feed) as f:
            d = json.load(f)
        d["risk"] = {"start_probability": {"u1": 0.35}, "impact": {"s1": 100}}
        with open(feed, "w") as f:
            json.dump(d, f)
        plan = os.path.join(tmp, "plan.json")
        r = _run(
            [
                "solve",
                feed,
                "--metric",
                "risk",
                "--uncertainty",
                "0.10",
                "--seed",
                "7",
                "--samples",
                "100",
                "-o",
                plan,
            ]
        )
        assert r.returncode in (0, 1)
