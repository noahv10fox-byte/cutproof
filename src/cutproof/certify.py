"""Independent verification of a saved cut plan."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .controls import build_control_index
from .feed import Feed, default_starts, default_targets
from .fingerprint import instance_fingerprint
from .graph import build_graph
from .paths import Path, enumerate_paths
from .solver import solve_feed


@dataclass
class VerifyReport:
    ok: bool
    cut_valid: bool
    cost_matches: bool
    paths_match: bool
    optimal_claimed: bool
    optimal_confirmed: bool
    recomputed_cost: int
    checked_paths: int
    fingerprint_match: bool | None = None
    surviving_closable: list[Path] = field(default_factory=list)
    residual: list[Path] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    recomputed_optimum: int | None = None


def verify_plan(
    feed: Feed, plan: Any, *, allow_unconfirmed: bool = False
) -> VerifyReport:
    """Re-derive everything from the feed and compare it with the plan.

    A plan is a claim: "these controls cut every cuttable path for this cost,
    and that cost is optimal for this feed". This function checks that claim
    from scratch, including required/excluded controls and the feed fingerprint.
    """
    problems: list[str] = []
    warnings: list[str] = []
    report = VerifyReport(
        ok=False,
        cut_valid=False,
        cost_matches=False,
        paths_match=True,
        optimal_claimed=False,
        optimal_confirmed=False,
        recomputed_cost=0,
        checked_paths=0,
        fingerprint_match=None,
    )

    if not isinstance(plan, dict):
        report.problems.append("plan must be a JSON object")
        return report

    settings = plan.get("settings")
    if not isinstance(settings, dict):
        report.problems.append("plan has no settings object")
        return report

    starts = settings.get("starts") or default_starts(feed)
    targets = settings.get("targets") or default_targets(feed)
    if not isinstance(starts, list) or not all(isinstance(s, str) for s in starts):
        report.problems.append("settings.starts must be a list of node ids")
        return report
    if not isinstance(targets, list) or not all(isinstance(t, str) for t in targets):
        report.problems.append("settings.targets must be a list of node ids")
        return report

    max_paths = _positive_int(settings.get("max_paths"), 2000, "max_paths", problems)
    max_depth = _positive_int(settings.get("max_depth"), 12, "max_depth", problems)
    budget_nodes = _positive_int(
        settings.get("budget_nodes"), 200_000, "budget_nodes", problems
    )
    time_limit = settings.get("time_limit", 10.0)
    if (
        not isinstance(time_limit, (int, float))
        or isinstance(time_limit, bool)
        or time_limit <= 0
    ):
        problems.append("settings.time_limit must be a positive number")
        time_limit = 10.0

    exclude = _id_list(settings.get("exclude", []), "exclude", problems)
    require = _id_list(settings.get("require", []), "require", problems)

    raw_selected = plan.get("selected", [])
    if not isinstance(raw_selected, list):
        problems.append("plan.selected must be a list")
        return report
    selected_ids: list[str] = []
    for entry in raw_selected:
        if isinstance(entry, str):
            selected_ids.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("id"), str):
            selected_ids.append(entry["id"])
        else:
            problems.append(f"plan.selected entry is not a control id: {entry!r}")

    if len(set(selected_ids)) != len(selected_ids):
        problems.append("plan selects the same control more than once")
    selected_ids = list(dict.fromkeys(selected_ids))

    by_id = {control.id: control for control in feed.controls}
    selected = []
    for control_id in selected_ids:
        control = by_id.get(control_id)
        if control is None:
            problems.append(f"selected control {control_id!r} does not exist")
        elif not control.enabled:
            problems.append(f"selected control {control_id!r} is disabled")
        else:
            selected.append(control)

    for control_id in require:
        if control_id not in selected_ids:
            problems.append(f"required control {control_id!r} is not selected")
    for control_id in exclude:
        if control_id in selected_ids:
            problems.append(f"plan selects excluded control {control_id!r}")

    graph = build_graph(feed)
    try:
        pathset = enumerate_paths(
            graph, starts, targets, max_paths=max_paths, max_depth=max_depth
        )
    except ValueError as exc:
        problems.append(str(exc))
        return report
    report.checked_paths = len(pathset.paths)

    catalog = tuple(
        control
        for control in feed.controls
        if control.enabled and control.id not in set(exclude)
    )
    index = build_control_index(graph, catalog)

    expected_fingerprint = instance_fingerprint(graph, index, catalog, settings)
    claimed_fingerprint = plan.get("fingerprint")
    if isinstance(claimed_fingerprint, str):
        report.fingerprint_match = claimed_fingerprint == expected_fingerprint
        if not report.fingerprint_match:
            problems.append(
                "feed or scope changed since the plan was generated "
                "(fingerprint mismatch)"
            )
    else:
        warnings.append("plan has no fingerprint; feed drift cannot be checked")

    removed: set[str] = set()
    for control in selected:
        removed.update(index.by_control.get(control.id, ()))

    for path in pathset.paths:
        if not any(edge_id not in removed for edge_id in path.edges):
            continue
        uncuttable = [
            edge_id for edge_id in path.edges if not index.by_edge.get(edge_id)
        ]
        if uncuttable:
            report.residual.append(path)
        else:
            report.surviving_closable.append(path)

    report.cut_valid = not report.surviving_closable
    if report.surviving_closable:
        problems.append(
            f"{len(report.surviving_closable)} cuttable path(s) survive the selected controls"
        )

    report.recomputed_cost = sum(control.cost for control in selected)
    claimed_cost = plan.get("total_cost")
    if isinstance(claimed_cost, bool) or not isinstance(claimed_cost, int):
        problems.append("plan.total_cost is missing or not an integer")
    else:
        report.cost_matches = claimed_cost == report.recomputed_cost
        if not report.cost_matches:
            problems.append(
                f"plan claims cost {claimed_cost}, selected controls cost {report.recomputed_cost}"
            )

    plan_paths = plan.get("paths")
    claimed_total = None
    if isinstance(plan_paths, dict):
        claimed_total = plan_paths.get("total")
        claimed_blind = plan_paths.get("blind")
        if isinstance(claimed_blind, int) and claimed_blind != len(report.residual):
            warnings.append(
                f"plan lists {claimed_blind} blind path(s); the feed has {len(report.residual)}"
            )
    if isinstance(claimed_total, int) and claimed_total != len(pathset.paths):
        report.paths_match = False
        problems.append(
            f"plan was built over {claimed_total} path(s); the feed now yields {len(pathset.paths)}"
        )

    report.optimal_claimed = bool(plan.get("optimal"))
    if report.optimal_claimed:
        if not (report.cut_valid and report.cost_matches and report.paths_match):
            report.optimal_confirmed = False
        else:
            try:
                rerun = solve_feed(
                    feed,
                    starts,
                    targets,
                    max_paths=max_paths,
                    max_depth=max_depth,
                    budget_nodes=budget_nodes,
                    time_limit=float(time_limit),
                    exclude=exclude,
                    require=require,
                )
            except ValueError as exc:
                problems.append(f"could not re-solve with the plan settings: {exc}")
                rerun = None
            if rerun is not None:
                report.recomputed_optimum = rerun.total_cost
                if rerun.result.optimal and rerun.total_cost == report.recomputed_cost:
                    report.optimal_confirmed = True
                elif (
                    rerun.result.optimal
                    and rerun.total_cost < report.recomputed_cost
                ):
                    problems.append(
                        "plan is not optimal: a cheaper cut costs "
                        f"{rerun.total_cost}"
                    )
                elif rerun.result.optimal:
                    problems.append(
                        "re-solve optimum is higher than the plan cost; the path scope differs"
                    )
                elif allow_unconfirmed:
                    warnings.append(
                        "optimality could not be confirmed within the search budget"
                    )
                else:
                    problems.append(
                        "optimality could not be confirmed within the search budget"
                    )

    if plan.get("scope_complete") is True:
        if report.residual:
            problems.append(
                f"plan claims a complete scope but {len(report.residual)} path(s) cannot be cut"
            )
        if pathset.truncated or pathset.depth_limited:
            problems.append(
                "plan claims a complete scope but the path enumeration is capped or depth-limited"
            )

    report.problems = problems
    report.warnings = warnings
    report.ok = (
        not problems
        and report.cut_valid
        and report.cost_matches
        and report.paths_match
        and report.fingerprint_match is not False
    )
    return report


def _positive_int(value: Any, default: int, name: str, problems: list[str]) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        problems.append(f"settings.{name} must be a positive integer")
        return default
    return value


def _id_list(value: Any, name: str, problems: list[str]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        problems.append(f"settings.{name} must be a list of control ids")
        return []
    return list(dict.fromkeys(value))
