import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli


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
        "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 5}],
    }
    p = os.path.join(tmp, "f.json")
    with open(p, "w") as f:
        json.dump(feed, f)
    return p


def _run_inprocess(argv):
    old = sys.argv
    sys.argv = ["cutproof"] + argv
    try:
        cli.main()
    except SystemExit as e:
        return e.code
    finally:
        sys.argv = old


def test_inprocess_analyze():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        code = _run_inprocess(["analyze", feed])
        assert code in (0, None)


def test_inprocess_solve_text():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        code = _run_inprocess(["solve", feed])
        assert code in (0, 1, None)


def test_inprocess_solve_json():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        code = _run_inprocess(["solve", feed, "--format", "json"])
        assert code in (0, 1, None)


def test_inprocess_controls():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        code = _run_inprocess(["controls", feed])
        assert code in (0, None)


def test_inprocess_keygen():
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "k")
        code = _run_inprocess(["keygen", "--out", d])
        assert code in (0, None)


def test_inprocess_diff():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        a = os.path.join(tmp, "a.json")
        b = os.path.join(tmp, "b.json")
        _run_inprocess(["solve", feed, "--format", "json"])
        # generate files via direct call not possible; use subprocess once
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", feed, "--format", "json"],
            stdout=open(a, "w"),  # noqa: SIM115
            check=False,
        )
        subprocess.run(
            [sys.executable, "cutproof.py", "solve", feed, "--format", "json"],
            stdout=open(b, "w"),  # noqa: SIM115
            check=False,
        )
        code = _run_inprocess(["diff", a, b])
        assert code in (0, None)


def test_inprocess_version():
    code = _run_inprocess(["--version"])
    assert code in (0, None)
