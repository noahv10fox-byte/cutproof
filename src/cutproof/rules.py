"""Finding rules behind ``cutproof rules`` and ``cutproof explain``.

A rule is one ``ruleId`` that cutproof can put in a SARIF report. The sheet
gives the reason, the fix, one inventory that fires the rule and one that does
not. cutproof reads inventories, not source code, so ``applies_to`` names the
entity kinds instead of programming languages.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass

from .certify import OUTPUT_SCHEMA_VERSION

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}

# `verify` findings are either a problem or a warning; this is their severity.
VERIFY_FINDING_SEVERITY = {"problem": "high", "warning": "low"}

PLAN_EDITS = {
    "total_cost": "set total_cost to a smaller value, so the plan hash no longer matches",
    "drop_fingerprint": "delete the fingerprint object, so drift cannot be checked",
}


@dataclass(frozen=True)
class Example:
    """One runnable case: a feed, the solve flags and an optional plan edit."""

    command: str
    feed: dict
    solve_args: tuple[str, ...] = ()
    plan_edit: str | None = None


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    severity: str
    applies_to: tuple[str, ...]
    summary: str
    reason: str
    remediation: str
    trigger: Example
    clean: Example


_CUT_FEED = {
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

_UNCONTROLLED = {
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

_RISK_FEED = {
    **_CUT_FEED,
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 100}],
    "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 20}},
}

_TWO_PATHS = {
    "accounts": [{"id": "u1"}],
    "hosts": [{"id": "h1"}],
    "shares": [
        {
            "id": "s1",
            "path": "H1/s1",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        },
        {
            "id": "s2",
            "path": "H1/s2",
            "host": "h1",
            "allowed_accounts": ["u1"],
            "sensitive": True,
        },
    ],
    "controls": [{"id": "cut_u1", "type": "disable_account", "account": "u1", "cost": 5}],
}

RULES: tuple[Rule, ...] = (
    Rule(
        id="cutproof/accepted-risk",
        name="AcceptedRisk",
        severity="warning",
        applies_to=("path", "risk"),
        summary="The plan leaves an attack path open and accepts its expected risk.",
        reason=(
            "With --metric risk, the plan may pay the expected risk of a path instead "
            "of buying a control. The path stays open, so the cut is cheap but not "
            "closed."
        ),
        remediation=(
            "Lower the control cost, raise the impact of the target, or accept the risk "
            "on purpose. The report lists every accepted path with its risk, so the "
            "decision is visible."
        ),
        trigger=Example(
            command="cutproof solve feed.json --metric risk --format sarif",
            feed=_RISK_FEED,
            solve_args=("--metric", "risk"),
        ),
        clean=Example(
            command="cutproof solve feed.json --metric risk --format sarif",
            feed={**_RISK_FEED, "controls": _CUT_FEED["controls"]},
            solve_args=("--metric", "risk"),
        ),
    ),
    Rule(
        id="cutproof/blind-path",
        name="BlindPath",
        severity="error",
        applies_to=("path", "control", "edge"),
        summary="An attack path reaches a target and no available control can cut it.",
        reason=(
            "Every edge of the path is outside the catalog of every enabled control, or "
            "the only controls on it are disabled or excluded. cutproof reports the "
            "path and the edges it cannot remove. It never hides a blind path."
        ),
        remediation=(
            "Add a control that removes one edge of the path, or remove the path from "
            "the scope. A blind path is a gap in the inventory, not a cheap cut."
        ),
        trigger=Example(
            command="cutproof solve feed.json --format sarif",
            feed=_UNCONTROLLED,
        ),
        clean=Example(
            command="cutproof solve feed.json --format sarif",
            feed=_CUT_FEED,
        ),
    ),
    Rule(
        id="cutproof/incomplete-scope",
        name="IncompleteScope",
        severity="warning",
        applies_to=("path", "enumeration"),
        summary="Path enumeration was capped, depth-limited or timed out.",
        reason=(
            "The path set is a sample of the graph, so the minimum is only over the "
            "paths that were seen. The plan then says optimal: false and keeps the "
            "scope flag."
        ),
        remediation=(
            "Raise --max-paths, --max-depth or --time-limit, or run --exhaustive, until "
            "the scope is complete. Re-read the certificate before you call the cut "
            "minimal."
        ),
        trigger=Example(
            command="cutproof solve feed.json --max-paths 1 --format sarif",
            feed=_TWO_PATHS,
            solve_args=("--max-paths", "1"),
        ),
        clean=Example(
            command="cutproof solve feed.json --format sarif",
            feed=_TWO_PATHS,
        ),
    ),
    Rule(
        id="cutproof/verify-failed",
        name="VerifyFailed",
        severity="error",
        applies_to=("plan", "feed", "certificate"),
        summary="The saved plan does not verify against the feed.",
        reason=(
            "The plan body does not match its plan_sha256, the feed does not match "
            "feed_sha256, a cut path survives, the cost differs, or the dual "
            "certificate is not feasible. Any of these means the plan cannot be used "
            "as proof."
        ),
        remediation=(
            "Write the plan again with cutproof solve on the same feed, and check the "
            "feed_sha256. Do not edit a plan by hand: verify trusts the hash, not the "
            "editor."
        ),
        trigger=Example(
            command="cutproof verify feed.json plan.json --format sarif",
            feed=_CUT_FEED,
            plan_edit="total_cost",
        ),
        clean=Example(
            command="cutproof verify feed.json plan.json --format sarif",
            feed=_CUT_FEED,
        ),
    ),
    Rule(
        id="cutproof/verify-warning",
        name="VerifyWarning",
        severity="warning",
        applies_to=("plan", "fingerprint", "scope"),
        summary="Verification passed but cannot confirm every part of the plan.",
        reason=(
            "The plan has no fingerprint, optimality could not be re-confirmed within "
            "the node budget, or the scope was incomplete. The plan is not wrong; it "
            "is less proven than it claims."
        ),
        remediation=(
            "Write the plan with cutproof solve so it carries a fingerprint, re-run "
            "verify with --no-budget, and close the scope before you rely on "
            "optimality."
        ),
        trigger=Example(
            command="cutproof verify feed.json plan.json --format sarif",
            feed=_CUT_FEED,
            plan_edit="drop_fingerprint",
        ),
        clean=Example(
            command="cutproof verify feed.json plan.json --format sarif",
            feed=_CUT_FEED,
        ),
    ),
)

_BY_ID = {rule.id: rule for rule in RULES}


def find_rule(rule_id: str) -> Rule | None:
    """Return the rule with this id, or None."""
    return _BY_ID.get(rule_id)


def rule_ids() -> list[str]:
    """Every known rule id, sorted."""
    return sorted(_BY_ID)


def catalogue_payload() -> dict:
    """The full catalogue as data, sorted by id."""
    return {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "count": len(RULES),
        "rules": [
            {
                "id": rule.id,
                "name": rule.name,
                "severity": rule.severity,
                "applies_to": list(rule.applies_to),
                "summary": rule.summary,
            }
            for rule in sorted(RULES, key=lambda item: item.id)
        ],
    }


def _example_payload(example: Example) -> dict:
    return {
        "command": example.command,
        "feed": example.feed,
        "solve_args": list(example.solve_args),
        "plan_edit": example.plan_edit,
    }


def explain_payload(rule: Rule) -> dict:
    """One rule as data, with both examples."""
    return {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "id": rule.id,
        "name": rule.name,
        "severity": rule.severity,
        "applies_to": list(rule.applies_to),
        "summary": rule.summary,
        "reason": rule.reason,
        "remediation": rule.remediation,
        "triggers": _example_payload(rule.trigger),
        "does_not_trigger": _example_payload(rule.clean),
    }


def _example_lines(example: Example) -> list[str]:
    lines = [f"  command    : {example.command}"]
    if example.plan_edit is not None:
        lines.append(f"  plan edit  : {PLAN_EDITS[example.plan_edit]}")
    lines.append("  feed.json:")
    body = json.dumps(example.feed, indent=2, ensure_ascii=False).splitlines()
    lines.extend(f"    {line}" for line in body)
    return lines


def _wrap(text: str) -> list[str]:
    return textwrap.fill(text, width=74, initial_indent="  ", subsequent_indent="  ").splitlines()


def render_explain(rule: Rule) -> str:
    """The text sheet for one rule."""
    lines = [
        f"CUTPROOF — rule {rule.id}",
        "=" * 78,
        f"name       : {rule.name}",
        f"severity   : {rule.severity}",
        f"applies to : {', '.join(rule.applies_to)}",
        "",
        "WHAT IT MEANS",
        *_wrap(rule.summary),
        "",
        "WHY IT FIRES",
        *_wrap(rule.reason),
        "",
        "HOW TO FIX IT",
        *_wrap(rule.remediation),
        "",
        "EXAMPLE THAT TRIGGERS IT",
        *_example_lines(rule.trigger),
        "",
        "EXAMPLE THAT DOES NOT TRIGGER IT",
        *_example_lines(rule.clean),
    ]
    return "\n".join(lines) + "\n"


SARIF_LEVEL_SEVERITY = {"error": "high", "warning": "medium", "note": "low"}


def sarif_findings_at_or_above(results: list[dict], threshold: str) -> bool:
    """True when a SARIF result has this severity or a higher one."""
    rank = SEVERITY_RANK[threshold]
    for row in results:
        severity = SARIF_LEVEL_SEVERITY.get(str(row.get("level", "")))
        if severity is not None and SEVERITY_RANK[severity] >= rank:
            return True
    return False


def verify_findings_at_or_above(problems: bool, warnings: bool, threshold: str) -> bool:
    """True when a verify finding has this severity or a higher one."""
    rank = SEVERITY_RANK[threshold]
    if problems and SEVERITY_RANK[VERIFY_FINDING_SEVERITY["problem"]] >= rank:
        return True
    return bool(warnings and SEVERITY_RANK[VERIFY_FINDING_SEVERITY["warning"]] >= rank)


def _markdown_example(example: Example) -> list[str]:
    lines = ["```bash", example.command, "```", ""]
    if example.plan_edit is not None:
        lines.append(f"Then {PLAN_EDITS[example.plan_edit]}.")
        lines.append("")
    lines.extend(["```json", json.dumps(example.feed, indent=2, ensure_ascii=False), "```"])
    return lines


def render_markdown() -> str:
    """The catalogue as Markdown; ``docs/rules.md`` must match this text."""
    lines = [
        "# Finding rules",
        "",
        "This page is generated from `src/cutproof/rules.py`. Do not edit it by",
        "hand: regenerate it with",
        "",
        "```console",
        "cutproof rules --format markdown > docs/rules.md",
        "```",
        "",
        "cutproof reads inventories, not source code, so `applies to` names the",
        "entity kinds a rule can fire on.",
        "",
        "| Rule | Severity | Applies to |",
        "| --- | --- | --- |",
    ]
    for rule in sorted(RULES, key=lambda item: item.id):
        lines.append(f"| `{rule.id}` | {rule.severity} | {', '.join(rule.applies_to)} |")
    lines.append("")
    for rule in sorted(RULES, key=lambda item: item.id):
        lines.extend(
            [
                f"## `{rule.id}`",
                "",
                f"- **Name:** {rule.name}",
                f"- **Severity:** {rule.severity}",
                f"- **Applies to:** {', '.join(rule.applies_to)}",
                "",
                rule.summary,
                "",
                "### Why it fires",
                "",
                rule.reason,
                "",
                "### How to fix it",
                "",
                rule.remediation,
                "",
                "### Example that triggers it",
                "",
                *_markdown_example(rule.trigger),
                "",
                "### Example that does not trigger it",
                "",
                *_markdown_example(rule.clean),
                "",
            ]
        )
    return "\n".join(lines).rstrip("\n") + "\n"


def render_catalogue() -> str:
    """The catalogue as text, one rule per line, sorted by id."""
    lines = ["CUTPROOF — finding rules", "=" * 78]
    for rule in sorted(RULES, key=lambda item: item.id):
        lines.append(f"{rule.id:<26} {rule.severity:<8} {', '.join(rule.applies_to)}")
        lines.append(f"  {rule.summary}")
    return "\n".join(lines) + "\n"
