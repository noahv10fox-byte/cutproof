import json
import os
import subprocess
import sys
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def _make_feed(tmp):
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


def _run(args):
    return subprocess.run(
        [sys.executable, "cutproof.py", *args], capture_output=True, text=True, check=False
    )


def test_verify_exit_0_signed_valid():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _make_feed(tmp)
        key = Ed25519PrivateKey.generate()
        sk = os.path.join(tmp, "sk.bin")
        pk = os.path.join(tmp, "pk.bin")
        with open(sk, "wb") as f:
            f.write(key.private_bytes_raw())
        with open(pk, "wb") as f:
            f.write(key.public_key().public_bytes_raw())
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "--sign-key", sk, "-o", plan])
        assert r.returncode == 0, r.stderr
        r2 = _run(["verify", feed, plan, "--pubkey", pk])
        assert r2.returncode == 0, r2.stdout + r2.stderr


def test_verify_exit_2_unsigned():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _make_feed(tmp)
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "-o", plan])
        assert r.returncode == 0, r.stderr
        pk = os.path.join(tmp, "pk.bin")
        key = Ed25519PrivateKey.generate()
        with open(pk, "wb") as f:
            f.write(key.public_key().public_bytes_raw())
        r2 = _run(["verify", feed, plan, "--pubkey", pk])
        assert r2.returncode == 2, (r2.returncode, r2.stdout, r2.stderr)


def test_verify_exit_3_bad_signature():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _make_feed(tmp)
        key = Ed25519PrivateKey.generate()
        sk = os.path.join(tmp, "sk.bin")
        pk = os.path.join(tmp, "pk.bin")
        with open(sk, "wb") as f:
            f.write(key.private_bytes_raw())
        with open(pk, "wb") as f:
            f.write(key.public_key().public_bytes_raw())
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "--sign-key", sk, "-o", plan])
        assert r.returncode == 0, r.stderr
        # tamper signature
        with open(plan) as f:
            data = json.load(f)
        data["signature"] = "A" * len(data["signature"])
        with open(plan, "w") as f:
            json.dump(data, f)
        r2 = _run(["verify", feed, plan, "--pubkey", pk])
        assert r2.returncode == 3, (r2.returncode, r2.stdout, r2.stderr)
