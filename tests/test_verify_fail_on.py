"""`verify --fail-on LEVEL`: the threshold decides, not the general verdict."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutproof import cli
from cutproof.fingerprint import document_hash

LEVELS = ("low", "medium", "high", "critical")

FEED = {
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
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 5}],
}


def _setup(tmp_path, capsys) -> tuple[Path, Path]:
    feed = tmp_path / "feed.json"
    feed.write_text(json.dumps(FEED), encoding="utf-8")
    plan = tmp_path / "plan.json"
    assert cli.main(["solve", str(feed), "-o", str(plan)]) == 0
    capsys.readouterr()
    return feed, plan


def _rehash(data: dict) -> dict:
    data.pop("plan_sha256", None)
    data.pop("signature", None)
    data["plan_sha256"] = document_hash(data)
    return data


def _broken_plan(tmp_path, capsys) -> tuple[Path, Path]:
    """A plan that fails verification: a finding of severity high."""
    feed, plan = _setup(tmp_path, capsys)
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["total_cost"] = "0"
    plan.write_text(json.dumps(data), encoding="utf-8")
    return feed, plan


def _warning_plan(tmp_path, capsys) -> tuple[Path, Path]:
    """A plan with a warning only: a finding of severity low."""
    feed, plan = _setup(tmp_path, capsys)
    data = json.loads(plan.read_text(encoding="utf-8"))
    data.pop("fingerprint", None)
    plan.write_text(json.dumps(_rehash(data)), encoding="utf-8")
    return feed, plan


def _verify(feed: Path, plan: Path, *extra: str, capsys) -> int:
    code = cli.main(["verify", str(feed), str(plan), *extra])
    capsys.readouterr()
    return code


@pytest.mark.parametrize(
    ("level", "expected"),
    [("low", 1), ("medium", 1), ("high", 1), ("critical", 0)],
)
def test_a_problem_fails_from_low_to_high(level, expected, tmp_path, capsys):
    feed, plan = _broken_plan(tmp_path, capsys)

    assert _verify(feed, plan, "--fail-on", level, capsys=capsys) == expected


@pytest.mark.parametrize(
    ("level", "expected"),
    [("low", 1), ("medium", 0), ("high", 0), ("critical", 0)],
)
def test_a_warning_fails_only_at_low(level, expected, tmp_path, capsys):
    feed, plan = _warning_plan(tmp_path, capsys)

    assert _verify(feed, plan, "--fail-on", level, capsys=capsys) == expected


def _signed_plan(tmp_path, capsys) -> tuple[Path, Path, Path]:
    """A plan with no finding at all: signed, so it has no warning either."""
    feed = tmp_path / "feed.json"
    feed.write_text(json.dumps(FEED), encoding="utf-8")
    keys = tmp_path / "keys"
    assert cli.main(["keygen", "--out", str(keys)]) == 0
    capsys.readouterr()
    plan = tmp_path / "plan.json"
    assert (
        cli.main(["solve", str(feed), "--sign-key", str(keys / "cutproof.key"), "-o", str(plan)])
        == 0
    )
    capsys.readouterr()
    return feed, plan, keys / "cutproof.pub"


@pytest.mark.parametrize("level", LEVELS)
def test_a_clean_plan_exits_zero_at_every_level(level, tmp_path, capsys):
    feed, plan, pub = _signed_plan(tmp_path, capsys)

    assert _verify(feed, plan, "--pubkey", str(pub), "--fail-on", level, capsys=capsys) == 0


def test_an_unsigned_plan_has_the_low_signature_finding(tmp_path, capsys):
    feed, plan = _setup(tmp_path, capsys)

    assert _verify(feed, plan, "--fail-on", "low", capsys=capsys) == 1
    assert _verify(feed, plan, "--fail-on", "medium", capsys=capsys) == 0


def test_the_default_is_unchanged(tmp_path, capsys):
    feed, plan = _broken_plan(tmp_path, capsys)
    assert _verify(feed, plan, capsys=capsys) == 1

    feed, plan = _warning_plan(tmp_path, capsys)
    assert _verify(feed, plan, capsys=capsys) == 0


def test_the_level_comes_from_the_finding_not_the_plan(tmp_path, capsys):
    feed, plan = _broken_plan(tmp_path, capsys)
    assert _verify(feed, plan, "--fail-on", "high", capsys=capsys) == 1
    assert _verify(feed, plan, "--fail-on", "critical", capsys=capsys) == 0


def test_an_unknown_level_is_a_usage_error(tmp_path, capsys):
    feed, plan = _setup(tmp_path, capsys)
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["verify", str(feed), str(plan), "--fail-on", "extreme"])

    assert excinfo.value.code == 2
