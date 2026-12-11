import json
import os
import subprocess
import sys
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

FEED = os.path.join("examples", "inventory.json")


def _run(args):
    return subprocess.run(
        [sys.executable, "cutproof.py", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _make_signed_plan(tmp):
    key = Ed25519PrivateKey.generate()
    sk = os.path.join(tmp, "sk.bin")
    pk = os.path.join(tmp, "pk.bin")
    with open(sk, "wb") as f:
        f.write(key.private_bytes_raw())
    with open(pk, "wb") as f:
        f.write(key.public_key().public_bytes_raw())
    plan = os.path.join(tmp, "plan.json")
    r = _run(["solve", FEED, "--sign-key", sk, "-o", plan])
    assert r.returncode == 0, r.stderr
    return plan, pk


def _tamper(plan, mutator):
    with open(plan) as f:
        data = json.load(f)
    mutator(data)
    with open(plan, "w") as f:
        json.dump(data, f)


def test_tamper_cut_fails():
    with tempfile.TemporaryDirectory() as tmp:
        plan, pk = _make_signed_plan(tmp)
        _tamper(plan, lambda d: d["selected"][0].__setitem__("id", "revoke-alice"))
        r = _run(["verify", FEED, plan, "--pubkey", pk])
        assert r.returncode != 0, (r.returncode, r.stdout)
        out = r.stdout + r.stderr
        assert "INVALID" in out or "survive" in out, out


def test_tamper_remove_path_fails():
    with tempfile.TemporaryDirectory() as tmp:
        plan, pk = _make_signed_plan(tmp)
        _tamper(plan, lambda d: d["paths"].__setitem__("total", 1))
        r = _run(["verify", FEED, plan, "--pubkey", pk])
        assert r.returncode != 0, (r.returncode, r.stdout)
        out = r.stdout + r.stderr
        assert "differs from plan" in out or "built over" in out, out


def test_tamper_cost_fails():
    with tempfile.TemporaryDirectory() as tmp:
        plan, pk = _make_signed_plan(tmp)
        _tamper(plan, lambda d: d.__setitem__("total_cost", 40))
        r = _run(["verify", FEED, plan, "--pubkey", pk])
        assert r.returncode != 0, (r.returncode, r.stdout)
        out = r.stdout + r.stderr
        assert "does not match plan" in out, out


def test_tamper_signature_fails():
    with tempfile.TemporaryDirectory() as tmp:
        plan, pk = _make_signed_plan(tmp)
        _tamper(plan, lambda d: d.__setitem__("signature", "A" * len(d["signature"])))
        r = _run(["verify", FEED, plan, "--pubkey", pk])
        assert r.returncode != 0, (r.returncode, r.stdout)
        out = r.stdout + r.stderr
        assert "signature does not verify" in out, out


def test_tamper_format_version_fails():
    with tempfile.TemporaryDirectory() as tmp:
        plan, pk = _make_signed_plan(tmp)
        _tamper(
            plan, lambda d: (d.__setitem__("format", 999), d.__setitem__("schema_version", 999))
        )
        r = _run(["verify", FEED, plan, "--pubkey", pk])
        assert r.returncode != 0, (r.returncode, r.stdout)
        out = r.stdout + r.stderr
        assert "MISMATCH" in out or "schema_version" in out, out
