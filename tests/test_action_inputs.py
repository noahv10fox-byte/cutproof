"""Every input of `action.yml` must be in the README table, and the other way."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INPUT_LINE = re.compile(r"^  ([a-z][a-z0-9-]*):\s*$")


def action_inputs() -> set[str]:
    text = (ROOT / "action.yml").read_text(encoding="utf-8").replace("\r\n", "\n")
    names: set[str] = set()
    in_inputs = False
    for line in text.split("\n"):
        if line.startswith("inputs:"):
            in_inputs = True
            continue
        if in_inputs and line and not line.startswith(" "):
            break
        match = INPUT_LINE.match(line)
        if in_inputs and match:
            names.add(match.group(1))
    return names


def readme_inputs() -> set[str]:
    text = (ROOT / "README.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    names: set[str] = set()
    in_table = False
    for line in text.split("\n"):
        if line.startswith("| Input | Default | Meaning |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            first = cells[0].strip("`")
            if first in ("Input", "---") or first.startswith("---"):
                continue
            if first:
                names.add(first)
    return names


def test_the_two_lists_are_not_empty():
    assert action_inputs()
    assert readme_inputs()


def test_every_action_input_is_documented_in_the_readme():
    missing = action_inputs() - readme_inputs()

    assert not missing, f"inputs without a README row: {sorted(missing)}"


def test_every_readme_row_is_a_real_action_input():
    extra = readme_inputs() - action_inputs()

    assert not extra, f"README rows that action.yml does not declare: {sorted(extra)}"
