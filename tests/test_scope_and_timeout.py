from __future__ import annotations

import pytest

from cutproof.certify import verify_plan
from cutproof.feed import default_starts, default_targets
from cutproof.graph import build_graph
from cutproof.paths import enumerate_paths
from cutproof.report import plan_payload, render_solve
from cutproof.solver import solve_feed


def test_capped_enumeration_is_not_called_minimum(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        max_paths=5,
    )
    assert run.scope_incomplete is True
    assert run.result.optimal is True
    text = render_solve(run)
    assert "minimum-cost cut" not in text
    assert "incomplete path scope" in text
    assert "enumerated paths only" in text
    plan = plan_payload(run)
    assert plan["scope_incomplete"] is True
    report = verify_plan(example_feed, plan)
    assert report.ok is True, report.problems
    assert any("incomplete" in warning for warning in report.warnings)


def test_depth_cap_is_incomplete(example_feed):
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        max_depth=1,
    )
    assert run.scope_incomplete is True
    assert "minimum-cost cut" not in render_solve(run)


def test_enumeration_timeout_is_explicit(example_feed, monkeypatch):
    import cutproof.paths as paths_module

    calls = {"count": 0}

    def fake_monotonic():
        calls["count"] += 1
        return 0.0 if calls["count"] == 1 else 100.0

    monkeypatch.setattr(paths_module.time, "monotonic", fake_monotonic)
    graph = build_graph(example_feed)
    pathset = enumerate_paths(
        graph,
        default_starts(example_feed),
        default_targets(example_feed),
        time_limit=1.0,
    )
    assert pathset.timed_out is True
    assert pathset.enumeration_complete is False


def test_solver_reports_timeout_when_enumeration_stops(example_feed, monkeypatch):
    import cutproof.instance as instance_module
    from cutproof.paths import PathSet

    def fake_enumerate(*args, **kwargs):
        return PathSet(paths=[], timed_out=True)

    monkeypatch.setattr(instance_module, "enumerate_paths", fake_enumerate)
    run = solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        time_limit=1.0,
    )
    assert run.result.status == "timeout"
    assert run.scope_incomplete is True
    assert "TIMEOUT" in render_solve(run)


def test_huge_path_cap_is_rejected_clearly(example_feed):
    graph = build_graph(example_feed)
    with pytest.raises(ValueError, match="max_paths must be <="):
        enumerate_paths(
            graph,
            default_starts(example_feed),
            default_targets(example_feed),
            max_paths=100_000,
        )
