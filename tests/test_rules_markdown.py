"""`rules --format markdown` must be exactly `docs/rules.md`."""

from __future__ import annotations

from pathlib import Path

from cutproof import cli
from cutproof.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
REGENERATE = (
    "Regenerate it with: cd src && python -m cutproof rules --format markdown > ../docs/rules.md"
)


def _markdown(capsys) -> str:
    code = cli.main(["rules", "--format", "markdown"])
    out, err = capsys.readouterr()
    assert code == 0
    assert err == ""
    return out


def test_docs_rules_matches_the_command(capsys):
    out = _markdown(capsys)
    doc = (ROOT / "docs" / "rules.md").read_text(encoding="utf-8").replace("\r\n", "\n")

    assert doc == out, f"docs/rules.md is out of date. {REGENERATE}"


def test_markdown_has_one_section_per_rule(capsys):
    out = _markdown(capsys)

    assert out.startswith("# Finding rules\n")
    assert "| Rule | Severity | Applies to |" in out
    for rule in RULES:
        assert f"## `{rule.id}`" in out
        assert f"- **Severity:** {rule.severity}" in out
    assert out.count("### Why it fires") == len(RULES)
    assert out.count("### How to fix it") == len(RULES)
    assert out.count("### Example that triggers it") == len(RULES)
    assert out.count("### Example that does not trigger it") == len(RULES)
