"""`solve --baseline`: a worse cut cost or more blind paths exits 1."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _write(path, feed):
    path.write_text(json.dumps(feed), encoding="utf-8")
    return path


def _solve(feed, plan, capsys, *extra):
    code = cli.main(["solve", str(feed), "--json", "-o", str(plan), *extra])
    captured = capsys.readouterr()
    return code, captured.err


def _baseline(tmp_path, minimal_feed, capsys):
    feed = _write(tmp_path / "baseline.json", minimal_feed)
    plan = tmp_path / "baseline-plan.json"
    code, _err = _solve(feed, plan, capsys, "--fail-on", "never")
    assert code == 0
    assert plan.exists()
    return plan


def test_worse_cut_cost_exits_1(tmp_path, minimal_feed, capsys):
    plan = _baseline(tmp_path, minimal_feed, capsys)
    expensive = json.loads(json.dumps(minimal_feed))
    expensive["controls"][0]["cost"] = 5
    feed = _write(tmp_path / "expensive.json", expensive)

    code, err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(plan), "--fail-on", "never"
    )

    assert code == 1
    assert "regression" in err
    assert "cut cost 1 -> 5" in err


def test_same_plan_exits_0(tmp_path, minimal_feed, capsys):
    plan = _baseline(tmp_path, minimal_feed, capsys)
    feed = _write(tmp_path / "same.json", minimal_feed)

    code, _err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(plan), "--fail-on", "never"
    )

    assert code == 0


def test_more_blind_paths_exits_1_even_with_a_cheaper_cut(tmp_path, minimal_feed, capsys):
    plan = _baseline(tmp_path, minimal_feed, capsys)
    blind = json.loads(json.dumps(minimal_feed))
    blind["controls"] = []
    feed = _write(tmp_path / "blind.json", blind)

    code, err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(plan), "--fail-on", "never"
    )

    assert code == 1
    assert "blind paths" in err


def test_baseline_that_is_not_a_plan_exits_2(tmp_path, minimal_feed, capsys):
    feed = _write(tmp_path / "feed.json", minimal_feed)
    not_a_plan = _write(tmp_path / "not-a-plan.json", {"accounts": []})

    code, _err = _solve(feed, tmp_path / "new.json", capsys, "--baseline", str(not_a_plan))

    assert code == 2


def test_missing_baseline_file_exits_2(tmp_path, minimal_feed, capsys):
    feed = _write(tmp_path / "feed.json", minimal_feed)

    code, _err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(tmp_path / "missing.json")
    )

    assert code == 2


def test_baseline_with_a_non_numeric_cost_skips_the_cost_check(tmp_path, minimal_feed, capsys):
    feed = _write(tmp_path / "feed.json", minimal_feed)
    baseline_path = tmp_path / "odd-cost.json"
    baseline_path.write_text(
        json.dumps({"total_cost": {"not": "a number"}, "paths": {"blind": 2}}), encoding="utf-8"
    )

    code, err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(baseline_path), "--fail-on", "never"
    )

    assert code == 0
    assert "regression" not in err


def test_baseline_blind_count_falls_back_to_the_blind_spot_rows(tmp_path, minimal_feed, capsys):
    feed = _write(tmp_path / "feed.json", minimal_feed)
    one_row = tmp_path / "one-row.json"
    one_row.write_text(
        json.dumps(
            {
                "total_cost": 1,
                "blind_spots": [{"path": [], "uncuttable": []}, {"path": [], "uncuttable": []}],
            }
        ),
        encoding="utf-8",
    )
    no_rows = tmp_path / "no-rows.json"
    no_rows.write_text(json.dumps({"total_cost": 1, "blind_spots": []}), encoding="utf-8")

    same, same_err = _solve(
        feed, tmp_path / "new.json", capsys, "--baseline", str(one_row), "--fail-on", "never"
    )
    worse, worse_err = _solve(
        feed, tmp_path / "new2.json", capsys, "--baseline", str(no_rows), "--fail-on", "never"
    )

    assert same == 0
    assert "regression" not in same_err
    assert worse == 1
    assert "blind paths" in worse_err
