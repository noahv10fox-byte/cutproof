from __future__ import annotations

import ast
import copy
from pathlib import Path

from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets, parse_feed
from cutproof.fingerprint import document_hash
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def _payload(example_feed):
    run = solve_feed(example_feed, default_starts(example_feed), default_targets(example_feed))
    return plan_payload(run)


def _resign(payload):
    payload.pop("plan_sha256", None)
    payload["plan_sha256"] = document_hash(payload)
    return payload


def test_plan_carries_schema_feed_and_plan_hashes(example_feed):
    payload = _payload(example_feed)
    assert payload["schema_version"] == "1.0"
    assert len(payload["feed_sha256"]) == 64
    assert len(payload["plan_sha256"]) == 64
    assert verify_plan(example_feed, payload).ok is True


def test_edited_plan_hash_is_detected(example_feed):
    payload = _payload(example_feed)
    payload["total_cost"] += 1
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert report.plan_hash_match is False
    assert any("plan SHA-256" in problem for problem in report.problems)


def test_missing_schema_and_hashes_are_rejected(example_feed):
    payload = _payload(example_feed)
    for field in ("schema_version", "feed_sha256", "plan_sha256"):
        edited = copy.deepcopy(payload)
        edited.pop(field)
        if field != "plan_sha256":
            _resign(edited)
        report = verify_plan(example_feed, edited)
        assert report.ok is False


def test_changed_feed_hash_is_detected(example_feed):
    payload = _payload(example_feed)
    data = copy.deepcopy(example_feed.data)
    data["controls"][0]["cost"] += 1
    changed = parse_feed(data)
    report = verify_plan(changed, payload)
    assert report.ok is False
    assert report.feed_hash_match is False
    assert any("feed SHA-256" in problem for problem in report.problems)


def test_certificate_verifier_has_no_solver_import():
    source = Path(__file__).resolve().parents[1] / "src" / "cutproof" / "certify.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    forbidden = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "solver" or module.endswith(".solver") or module == "cutproof.solver":
                forbidden.append(module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "cutproof.solver" or alias.name.endswith(".solver"):
                    forbidden.append(alias.name)
    assert forbidden == []


def test_verifier_rejects_dependency_without_prerequisite(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        require=["c-laps-file01"],
    )
    payload = plan_payload(run)
    # Remove one selected control and resign; the cut may survive, but the
    # dependency check is independent of the cut check.
    payload["selected"] = payload["selected"][1:]
    payload["total_cost"] = sum(entry["cost"] for entry in payload["selected"])
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False


def test_manipulated_forced_cost_is_rejected(example_feed):
    payload = _payload(example_feed)
    payload["certificate"]["forced_cost"] = 0
    _resign(payload)
    report = verify_plan(example_feed, payload)
    assert report.ok is False
    assert any("forced_cost" in problem or "forced cost" in problem for problem in report.problems)


def test_plan_scope_warning_is_explicit(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        max_paths=5,
    )
    report = verify_plan(example_feed, plan_payload(run))
    assert report.ok is True
    assert any("scope is incomplete" in warning for warning in report.warnings)
