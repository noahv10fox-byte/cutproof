import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def test_html_report_has_summary_and_cuts_and_no_cdn(tmp_path, capsys):
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1/s1",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [{"id": "cut-1", "type": "disable_account", "account": "u1", "cost": 7}],
    }
    feed_path = tmp_path / "f.json"
    feed_path.write_text(json.dumps(feed), encoding="utf-8")
    plan_path = tmp_path / "plan.json"
    cli.main(["solve", str(feed_path), "--json", "-o", str(plan_path)])
    out_path = tmp_path / "report.html"
    code = cli.main(["report", str(plan_path), "--format", "html", "-o", str(out_path)])
    assert code == 0
    html = out_path.read_text(encoding="utf-8")
    assert "cutproof report" in html
    assert "Total cost" in html
    assert "cut-1" in html
    assert "OPTIMAL" in html
    assert "http://" not in html
    assert "https://" not in html
    assert "cdn" not in html.lower()
