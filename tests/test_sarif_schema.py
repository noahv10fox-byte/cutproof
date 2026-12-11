import json
import os
import sys
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets, load_feed
from cutproof.report import plan_payload, sarif_from_run, sarif_from_verify
from cutproof.solver import solve_feed

SCHEMA_URL = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json"


def _load_schema():
    try:
        with urllib.request.urlopen(SCHEMA_URL, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError, TimeoutError) as exc:
        pytest.skip(f"no network or schema unavailable: {exc}")


def _feed_path():
    return os.path.join(os.path.dirname(__file__), "..", "examples", "inventory.json")


def test_sarif_validates_against_official_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = _load_schema()
    feed = load_feed(_feed_path())
    run = solve_feed(
        feed,
        default_starts(feed),
        default_targets(feed),
        max_paths=100,
        max_depth=8,
        time_limit=5.0,
    )
    doc = sarif_from_run(run)
    jsonschema.validate(instance=doc, schema=schema)

    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    doc2 = sarif_from_verify(report, "plan.json", feed.path)
    jsonschema.validate(instance=doc2, schema=schema)
