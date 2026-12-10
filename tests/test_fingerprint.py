from __future__ import annotations

from cutproof.feed import default_starts, default_targets
from cutproof.solver import solve_feed


def _run(example_feed, **kwargs):
    return solve_feed(
        example_feed,
        default_starts(example_feed),
        default_targets(example_feed),
        **kwargs,
    )


def test_fingerprint_is_stable(example_feed):
    first = _run(example_feed)
    second = _run(example_feed)
    assert first.fingerprint == second.fingerprint
    assert len(first.fingerprint) == 64


def test_fingerprint_changes_with_cost(example_feed):
    first = _run(example_feed)
    example_feed.controls[0].cost += 1
    second = _run(example_feed)
    assert first.fingerprint != second.fingerprint


def test_fingerprint_changes_with_scope(example_feed):
    first = _run(example_feed)
    second = _run(example_feed, max_paths=1999)
    assert first.fingerprint != second.fingerprint


def test_fingerprint_changes_with_constraints(example_feed):
    first = _run(example_feed)
    second = _run(example_feed, exclude=["c-laps-file01"])
    assert first.fingerprint != second.fingerprint
