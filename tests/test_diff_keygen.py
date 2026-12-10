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
    d = tempfile.mkdtemp()
    return d


def test_diff_no_changes():
    tmp = _tmp()
    try:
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
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
        }
        p = os.path.join(tmp, "f.json")
        with open(p, "w") as f:
            json.dump(feed, f)
        a = os.path.join(tmp, "a.json")
        b = os.path.join(tmp, "b.json")
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", p, "--format", "json"],
            stdout=open(a, "w"),  # noqa: SIM115,
            check=True,
        )
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", p, "--format", "json"],
            stdout=open(b, "w"),  # noqa: SIM115,
            check=True,
        )
        r = _run(["diff", a, b, "--format", "json"])
        assert r.returncode == 0
        data = json.loads(r.stdout)
        assert data["new"] == []
        assert data["resolved"] == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diff_fail_on_new():
    tmp = _tmp()
    try:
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
            "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 1}],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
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
            "controls": [],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
        }
        fa = os.path.join(tmp, "fa.json")
        fb = os.path.join(tmp, "fb.json")
        with open(fa, "w") as f:
            json.dump(feed_a, f)
        with open(fb, "w") as f:
            json.dump(feed_b, f)
        pa = os.path.join(tmp, "pa.json")
        pb = os.path.join(tmp, "pb.json")
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", fa, "--format", "json"],
            stdout=open(pa, "w"),  # noqa: SIM115,
            check=True,
        )
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", fb, "--format", "json"],
            stdout=open(pb, "w"),  # noqa: SIM115,
            check=False,
        )
        r = _run(["diff", pa, pb, "--fail-on", "new"])
        assert r.returncode == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_keygen_roundtrip():
    tmp = _tmp()
    try:
        d = os.path.join(tmp, "keys")
        r = _run(["keygen", "--out", d])
        assert r.returncode == 0
        priv = os.path.join(d, "cutproof.key")
        pub = os.path.join(d, "cutproof.pub")
        assert os.path.exists(priv)
        assert os.path.exists(pub)
        if os.name != "nt":
            mode = os.stat(priv).st_mode & 0o777
            assert mode == 0o600, mode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
