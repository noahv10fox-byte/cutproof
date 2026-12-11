import json
from pathlib import Path

from cutproof.cli import main

ROOT = Path(__file__).resolve().parents[1]
FEED = ROOT / "examples" / "realistic-network.json"


def _load() -> dict:
    return json.loads(FEED.read_text(encoding="utf-8"))


def test_realistic_example_shape():
    data = _load()
    nodes = sum(len(data[key]) for key in ("accounts", "groups", "hosts", "shares"))
    assert 12 <= nodes <= 15
    assert len(data["hosts"]) == 5
    assert len(data["groups"]) == 2
    assert len(data["shares"]) == 2
    assert any(share.get("sensitive") for share in data["shares"])


def test_finance_cut_is_optimal_and_cheap(capsys, tmp_path):
    plan = tmp_path / "finance-plan.json"
    code = main(["solve", str(FEED), "--targets", "finance-share", "--json", "-o", str(plan)])
    assert code == 0
    payload = json.loads(plan.read_text(encoding="utf-8"))
    assert payload["optimal"] is True
    assert payload["total_cost"] == 32
    assert payload["paths"]["total"] == 4
    assert payload["paths"]["blind"] == 0
    selected = {row["id"] for row in payload["selected"]}
    assert selected == {
        "c-revoke-web-finance",
        "c-revoke-vpn-finance",
        "c-revoke-backup-finance",
        "c-remove-backup-membership",
    }


def test_full_solve_reports_blind_paths(capsys, tmp_path):
    plan = tmp_path / "all-plan.json"
    code = main(["solve", str(FEED), "--json", "-o", str(plan)])
    # Incomplete scope: one share has no control for its group path.
    assert code == 1
    payload = json.loads(plan.read_text(encoding="utf-8"))
    assert payload["paths"]["blind"] == 2
    assert payload["scope_complete"] is False
    assert payload["optimal"] is True


def test_report_html_for_realistic_example(tmp_path, capsys):
    plan = tmp_path / "plan.json"
    main(["solve", str(FEED), "--targets", "finance-share", "--json", "-o", str(plan)])
    out = tmp_path / "report.html"
    code = main(["report", str(plan), "--format", "html", "-o", str(out)])
    assert code == 0
    html = out.read_text(encoding="utf-8")
    assert "cutproof report" in html
    assert "c-revoke-web-finance" in html
    assert "Total cost" in html
    assert "http://" not in html
    assert "https://" not in html
    assert "cdn" not in html.lower()
