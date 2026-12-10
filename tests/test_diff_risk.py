import json
import os
import shutil
import subprocess
import sys
import tempfile


def _run(args):
    return subprocess.run(
        [sys.executable, "cutproof.py", *args], capture_output=True, text=True, check=False
    )


def _tmp():
    return tempfile.mkdtemp()


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f)


def _solve(feed, out, risk=None):
    args = [sys.executable, "cutproof.py", "solve", feed, "--format", "json"]
    if risk is not None:
        args = [
            sys.executable,
            "cutproof.py",
            "solve",
            feed,
            "--metric",
            "risk",
            "--format",
            "json",
        ]
    with open(out, "w") as f:
        subprocess.run(args, stdout=f, check=False)


def test_diff_risk_delta_small_no_fail():
    tmp = _tmp()
    try:
        # same structure, slightly different impact -> small delta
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
        worse["risk"]["impact"]["s1"] = 101  # delta +0.5 on accepted risk (prob 0.5*impact)
        fa = os.path.join(tmp, "a.json")
        fb = os.path.join(tmp, "b.json")
        pa = os.path.join(tmp, "pa.json")
        pb = os.path.join(tmp, "pb.json")
        _write(fa, base)
        _write(fb, worse)
        _solve(fa, pa, risk=True)
        _solve(fb, pb, risk=True)
        r = _run(
            ["diff", pa, pb, "--risk-delta", "5", "--fail-on", "regression", "--format", "json"]
        )
        assert r.returncode == 0, r.stdout + r.stderr
        data = json.loads(r.stdout)
        # change is filtered out by threshold
        assert data["changed"] == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diff_risk_delta_large_fails():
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
        worse["risk"]["impact"]["s1"] = 200  # big delta
        fa = os.path.join(tmp, "a.json")
        fb = os.path.join(tmp, "b.json")
        pa = os.path.join(tmp, "pa.json")
        pb = os.path.join(tmp, "pb.json")
        _write(fa, base)
        _write(fb, worse)
        _solve(fa, pa, risk=True)
        _solve(fb, pb, risk=True)
        r = _run(
            ["diff", pa, pb, "--risk-delta", "1", "--fail-on", "regression", "--format", "json"]
        )
        assert r.returncode == 1
        data = json.loads(r.stdout)
        assert len(data["changed"]) == 1
        assert data["changed"][0]["delta"] > 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diff_risk_improves_no_fail():
    tmp = _tmp()
    try:
        worse = {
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
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 200}},
        }
        better = json.loads(json.dumps(worse))
        better["risk"]["impact"]["s1"] = 100
        fa = os.path.join(tmp, "a.json")
        fb = os.path.join(tmp, "b.json")
        pa = os.path.join(tmp, "pa.json")
        pb = os.path.join(tmp, "pb.json")
        _write(fa, worse)
        _write(fb, better)
        _solve(fa, pa, risk=True)
        _solve(fb, pb, risk=True)
        r = _run(
            ["diff", pa, pb, "--risk-delta", "1", "--fail-on", "regression", "--format", "json"]
        )
        assert r.returncode == 0
        data = json.loads(r.stdout)
        assert len(data["changed"]) == 1
        assert data["changed"][0]["delta"] < 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
