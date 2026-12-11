"""`solve --fail-on`: blind paths decide the exit code, or they do not."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli

REALISTIC = Path(__file__).resolve().parents[1] / "examples" / "realistic-network.json"


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_blind_paths_exit_1_by_default(tmp_path, capsys):
    plan = tmp_path / "plan.json"

    code, _out, _err = _run(["solve", str(REALISTIC), "--json", "-o", str(plan)], capsys)

    assert code == 1
    assert plan.exists()


def test_fail_on_blind_keeps_exit_1(tmp_path, capsys):
    plan = tmp_path / "plan.json"

    code, out, _err = _run(
        ["solve", str(REALISTIC), "--json", "--fail-on", "blind", "-o", str(plan)], capsys
    )

    assert code == 1
    assert '"scope_complete": false' in out.lower()


def test_fail_on_never_exits_0_with_blind_paths(tmp_path, capsys):
    plan = tmp_path / "plan.json"

    code, out, _err = _run(
        ["solve", str(REALISTIC), "--json", "--fail-on", "never", "-o", str(plan)], capsys
    )

    assert code == 0
    assert '"scope_complete": false' in out.lower()
    assert plan.exists()


def test_fail_on_never_still_fails_a_capped_analysis(tmp_path, capsys):
    # A capped enumeration is not a completed analysis, so the exit code stays 1.
    plan = tmp_path / "plan.json"

    code, _out, _err = _run(
        ["solve", str(REALISTIC), "--fail-on", "never", "--max-paths", "1", "-o", str(plan)],
        capsys,
    )

    assert code == 1


def test_fail_on_never_exits_0_without_blind_paths(minimal_feed, tmp_path, capsys):
    import json

    path = tmp_path / "feed.json"
    path.write_text(json.dumps(minimal_feed), encoding="utf-8")

    code, _out, _err = _run(["solve", str(path), "--fail-on", "never"], capsys)

    assert code == 0


def test_fail_on_rejects_unknown_values(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["solve", str(REALISTIC), "--fail-on", "sometimes"])

    assert excinfo.value.code == 2
