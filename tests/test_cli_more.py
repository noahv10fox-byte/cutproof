import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli


def _tmp():
    return tempfile.mkdtemp()


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f)


def _feed(path):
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
    _write(path, feed)
    return path


def _run(argv):
    old = sys.argv
    sys.argv = ["cutproof"] + argv
    try:
        return cli.main()
    except SystemExit as e:
        return e.code
    finally:
        sys.argv = old


def _solve(feed, out):
    subprocess.run(
        [sys.executable, "cutproof.py", "solve", feed, "--metric", "risk", "--format", "json"],
        stdout=open(out, "w"),  # noqa: SIM115
        check=False,
    )


def test_diff_text_mode():
    tmp = _tmp()
    try:
        f = _feed(os.path.join(tmp, "f.json"))
        a = os.path.join(tmp, "a.json")
        b = os.path.join(tmp, "b.json")
        _solve(f, a)
        _solve(f, b)
        rc = _run(["diff", a, b])
        assert rc == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diff_fail_on_regression_new():
    tmp = _tmp()
    try:
        f1 = os.path.join(tmp, "f1.json")
        f2 = os.path.join(tmp, "f2.json")
        _write(
            f1,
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
                "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 100}},
            },
        )
        _write(
            f2,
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
        )
        a = os.path.join(tmp, "a.json")
        b = os.path.join(tmp, "b.json")
        _solve(f1, a)
        _solve(f2, b)
        rc = _run(["diff", a, b, "--fail-on", "regression"])
        assert rc == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_solve_json_stdout():
    tmp = _tmp()
    try:
        f = _feed(os.path.join(tmp, "f.json"))
        rc = _run(["solve", f, "--json"])
        assert rc in (0, 1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_analyze_json():
    tmp = _tmp()
    try:
        f = _feed(os.path.join(tmp, "f.json"))
        rc = _run(["analyze", f, "--json"])
        assert rc == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_verify_json():
    tmp = _tmp()
    try:
        f = _feed(os.path.join(tmp, "f.json"))
        plan = os.path.join(tmp, "plan.json")
        _solve(f, plan)
        rc = _run(["verify", f, plan, "--json"])
        assert rc in (0, 1, 2, 3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_keygen_file_path():
    tmp = _tmp()
    try:
        out = os.path.join(tmp, "mykey.pem")
        rc = _run(["keygen", "--out", out])
        assert rc == 0
        assert os.path.exists(out)
        assert os.path.exists(os.path.join(tmp, "mykey.pub"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
