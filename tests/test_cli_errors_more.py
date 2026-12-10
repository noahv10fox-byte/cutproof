import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli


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


def test_bad_feed_path():
    rc = _run(["analyze", "nope.json"])
    assert rc == 2


def test_bad_exclude():
    tmp = _tmp()
    try:
        p = os.path.join(tmp, "f.json")
        _write(
            p,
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
                "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 1}],
            },
        )
        rc = _run(["solve", p, "--exclude", "nope"])
        assert rc == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_no_starts():
    tmp = _tmp()
    try:
        p = os.path.join(tmp, "f.json")
        _write(
            p,
            {
                "accounts": [],
                "hosts": [{"id": "h1", "name": "H1"}],
                "groups": [],
                "shares": [],
                "controls": [],
            },
        )
        rc = _run(["solve", p])
        assert rc == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_solve_with_sign_key():
    tmp = _tmp()
    try:
        p = os.path.join(tmp, "f.json")
        _write(
            p,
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
                "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 1}],
            },
        )
        # generate key
        kdir = os.path.join(tmp, "k")
        _run(["keygen", "--out", kdir])
        key = os.path.join(kdir, "cutproof.key")
        out = os.path.join(tmp, "plan.json")
        rc = _run(["solve", p, "--sign-key", key, "-o", out, "--format", "json"])
        assert rc in (0, 1)
        data = json.load(open(out))  # noqa: SIM115
        assert "signature" in data
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diff_bad_json():
    tmp = _tmp()
    try:
        a = os.path.join(tmp, "a.json")
        b = os.path.join(tmp, "b.json")
        with open(a, "w") as f:
            f.write("{")
        with open(b, "w") as f:
            f.write("{}")
        rc = _run(["diff", a, b])
        assert rc == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
