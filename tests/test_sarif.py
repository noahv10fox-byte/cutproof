import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.certify import verify_plan
from cutproof.feed import load_feed
from cutproof.report import plan_payload, sarif_from_run, sarif_from_verify
from cutproof.solver import solve_feed


def _tmp():
    return tempfile.mkdtemp()


def _feed_path():
    return os.path.join(os.path.dirname(__file__), "..", "examples", "inventory.json")


def test_sarif_solve_shape():
    feed = load_feed(_feed_path())
    from cutproof import cli as _  # noqa

    # build run via solve_feed with default scope
    from cutproof.feed import default_starts, default_targets

    starts = default_starts(feed)
    targets = default_targets(feed)
    run = solve_feed(feed, starts, targets, max_paths=100, max_depth=8, time_limit=5.0)
    doc = sarif_from_run(run)
    assert doc["version"] == "2.1.0"
    assert doc["$schema"].endswith("sarif-2.1.0.json")
    run0 = doc["runs"][0]
    assert run0["tool"]["driver"]["name"] == "cutproof"
    assert isinstance(run0["tool"]["driver"]["rules"], list) and run0["tool"]["driver"]["rules"]
    for r in run0["results"]:
        assert "ruleId" in r and "message" in r and "locations" in r
        loc = r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        assert loc == feed.path.replace("\\", "/")


def test_sarif_verify_shape():
    feed = load_feed(_feed_path())
    from cutproof.feed import default_starts, default_targets

    starts = default_starts(feed)
    targets = default_targets(feed)
    run = solve_feed(feed, starts, targets, max_paths=100, max_depth=8, time_limit=5.0)
    payload = plan_payload(run)
    tmp = _tmp()
    plan_path = os.path.join(tmp, "plan.json")
    with open(plan_path, "w") as f:
        json.dump(payload, f)
    report = verify_plan(feed, payload)
    doc = sarif_from_verify(report, plan_path, feed.path)
    assert doc["version"] == "2.1.0"
    assert doc["runs"][0]["tool"]["driver"]["name"] == "cutproof"


def test_cli_sarif_flag():
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, "cutproof.py", "solve", _feed_path(), "--format", "sarif"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode in (0, 1)
    doc = json.loads(r.stdout)
    assert doc["version"] == "2.1.0"
