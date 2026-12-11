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


def test_bad_feed_path():
    r = _run(["analyze", "nope.json"])
    assert r.returncode == 2


def test_unknown_command_like_help():
    r = _run(["--help"])
    assert r.returncode == 0


def test_solve_json_output():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        plan = os.path.join(tmp, "plan.json")
        r = _run(["solve", feed, "--json", "-o", plan])
        assert r.returncode in (0, 1)
        data = json.loads(r.stdout)
        assert "schema_version" in data


def test_verify_bad_plan_file():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["verify", feed, "nope.json"])
        assert r.returncode == 2


def test_verify_non_object_plan():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        p = os.path.join(tmp, "plan.json")
        with open(p, "w") as f:
            json.dump([1, 2], f)
        r = _run(["verify", feed, p])
        assert r.returncode == 1


def test_solve_unknown_control_exclude():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["solve", feed, "--exclude", "nope"])
        assert r.returncode == 2


def test_solve_conflicting_require_exclude():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["solve", feed, "--exclude", "c-disable", "--require", "c-disable"])
        assert r.returncode == 2


def test_format_json_schema():
    with tempfile.TemporaryDirectory() as tmp:
        feed = _feed(tmp)
        r = _run(["solve", feed, "--format", "json"])
        assert r.returncode in (0, 1)
        data = json.loads(r.stdout)
        assert data["schema_version"] == "1.0"
        assert "plan_sha256" in data
        assert "feed_sha256" in data
