import json
import sys
from html.parser import HTMLParser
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


def test_html_report_loads_nothing_external(tmp_path, capsys):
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
    assert cli.main(["report", str(plan_path), "--format", "html", "-o", str(out_path)]) == 0
    html = out_path.read_text(encoding="utf-8")

    class Collector(HTMLParser):
        def __init__(self):
            super().__init__()
            self.external: list[str] = []
            self.styles = 0
            self.scripts = 0
            self.stylesheets = 0

        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if tag == "style":
                self.styles += 1
            if tag == "script":
                self.scripts += 1
                if values.get("src"):
                    self.external.append(values["src"])
            if tag == "link" and "stylesheet" in (values.get("rel") or ""):
                self.stylesheets += 1
                if values.get("href"):
                    self.external.append(values["href"])
            for key in ("src", "href"):
                value = values.get(key)
                if value and value.startswith(("http://", "https://", "//")):
                    self.external.append(value)

    collector = Collector()
    collector.feed(html)
    assert collector.external == []
    assert collector.styles >= 1
    assert collector.scripts == 0
    assert collector.stylesheets == 0
