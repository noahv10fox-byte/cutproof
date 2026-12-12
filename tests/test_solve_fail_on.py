"""`solve --fail-on LEVEL`: the SARIF severity decides the exit code."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutproof import cli

BLIND = {
    "accounts": [{"id": "u1"}],
    "hosts": [{"id": "h1"}],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        }
    ],
}

CUT = {
    **BLIND,
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 5}],
}

ACCEPTED_RISK = {
    **CUT,
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 100}],
    "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 20}},
}


def _feed(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _solve(feed: Path, *extra: str, capsys) -> int:
    code = cli.main(["solve", str(feed), "--format", "json", *extra])
    capsys.readouterr()
    return code


@pytest.mark.parametrize(("level", "expected"), [("high", 1), ("critical", 0)])
def test_a_blind_path_is_high(level, expected, tmp_path, capsys):
    feed = _feed(tmp_path, BLIND)

    assert _solve(feed, "--fail-on", level, capsys=capsys) == expected


@pytest.mark.parametrize(
    ("level", "expected"),
    [("low", 1), ("medium", 1), ("high", 0), ("critical", 0)],
)
def test_an_accepted_risk_is_medium(level, expected, tmp_path, capsys):
    feed = _feed(tmp_path, ACCEPTED_RISK)

    assert _solve(feed, "--metric", "risk", "--fail-on", level, capsys=capsys) == expected


@pytest.mark.parametrize("level", ["low", "medium", "high", "critical"])
def test_a_clean_cut_passes_at_every_level(level, tmp_path, capsys):
    feed = _feed(tmp_path, CUT)

    assert _solve(feed, "--fail-on", level, capsys=capsys) == 0


def test_an_incomplete_scope_is_medium(tmp_path, capsys):
    feed = _feed(
        tmp_path,
        {
            **CUT,
            "shares": CUT["shares"] + [{**CUT["shares"][0], "id": "s2", "path": "H1/s2"}],
        },
    )

    assert _solve(feed, "--max-paths", "1", "--fail-on", "medium", capsys=capsys) == 1
    assert _solve(feed, "--max-paths", "1", "--fail-on", "high", capsys=capsys) == 0


def test_the_default_policy_is_unchanged(tmp_path, capsys):
    feed = _feed(tmp_path, BLIND)

    assert _solve(feed, capsys=capsys) == 1
    assert _solve(feed, "--fail-on", "blind", capsys=capsys) == 1
    assert _solve(feed, "--fail-on", "never", capsys=capsys) == 0


def test_an_unknown_level_is_a_usage_error(tmp_path, capsys):
    feed = _feed(tmp_path, BLIND)

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["solve", str(feed), "--fail-on", "extreme"])

    assert excinfo.value.code == 2
