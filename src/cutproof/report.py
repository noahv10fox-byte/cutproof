"""Human and machine readable output."""

from __future__ import annotations

from .certify import VerifyReport
from .controls import ControlIndex
from .feed import Feed
from .graph import Graph
from .models import Control
from .paths import Path, PathSet
from .solver import Run


def _split_paths(
    pathset: PathSet, index: ControlIndex
) -> tuple[list[Path], list[tuple[Path, tuple[str, ...]]]]:
    closable: list[Path] = []
    blind: list[tuple[Path, tuple[str, ...]]] = []
    for path in pathset.paths:
        uncuttable = tuple(
            edge_id for edge_id in path.edges if not index.by_edge.get(edge_id)
        )
        if uncuttable:
            blind.append((path, uncuttable))
        else:
            closable.append(path)
    return closable, blind


def _enumeration_state(pathset: PathSet) -> str:
    if pathset.truncated:
        return "capped (incomplete)"
    if pathset.depth_limited:
        return "depth-limited (incomplete)"
    return "complete"


def _path_text(path: Path) -> str:
    return " -> ".join(path.nodes)


def _control_coverage(
    closable: list[Path], controls: tuple[Control, ...], index: ControlIndex
) -> dict[str, int]:
    coverage = {control.id: 0 for control in controls}
    for path in closable:
        hit: set[str] = set()
        for edge_id in path.edges:
            hit.update(index.by_edge.get(edge_id, ()))
        for control_id in hit:
            if control_id in coverage:
                coverage[control_id] += 1
    return coverage


def _blind_rows(blind: list[tuple[Path, tuple[str, ...]]]) -> list[dict]:
    return [
        {
            "path": list(path.nodes),
            "edges": list(path.edges),
            "uncuttable": list(uncuttable),
        }
        for path, uncuttable in blind
    ]


def render_analyze(
    feed: Feed,
    graph: Graph,
    pathset: PathSet,
    controls: tuple[Control, ...],
    index: ControlIndex,
    *,
    excluded: tuple[str, ...] = (),
) -> str:
    closable, blind = _split_paths(pathset, index)
    coverage = _control_coverage(closable, controls, index)
    disabled = sum(1 for control in feed.controls if not control.enabled)

    lines = [
        "CUTPROOF — inventory",
        "=" * 78,
        f"feed        : {feed.path}",
        (
            f"graph       : {len(feed.accounts)} accounts, {len(feed.hosts)} hosts, "
            f"{len(feed.groups)} groups, {len(feed.shares)} shares / "
            f"{len(graph.edges)} edges"
        ),
        (
            f"paths       : {len(pathset.paths)} total, {len(closable)} cuttable, "
            f"{len(blind)} blind"
        ),
        f"enumeration : {_enumeration_state(pathset)}",
        (
            f"controls    : {len(controls)} enabled, {len(excluded)} excluded, "
            f"{disabled} disabled"
        ),
        "",
    ]
    if excluded:
        lines.append("Excluded: " + ", ".join(excluded))
        lines.append("")

    lines.append("Control coverage (cuttable paths)")
    lines.append("-" * 78)
    if not controls:
        lines.append("  (no controls available)")
    else:
        rows = sorted(
            controls,
            key=lambda control: (-coverage.get(control.id, 0), control.id),
        )
        lines.append(
            f"  {'ID':<28} {'TYPE':<22} {'COST':>4}  {'EDGES':>5}  {'PATHS':>5}"
        )
        for control in rows:
            lines.append(
                f"  {control.id:<28} {control.type:<22} {control.cost:>4}  "
                f"{len(index.by_control.get(control.id, ())):>5}  "
                f"{coverage.get(control.id, 0):>5}"
            )

    lines.append("")
    lines.append("Blind spots (no available control cuts every edge)")
    lines.append("-" * 78)
    if not blind:
        lines.append("  none")
    else:
        for path, uncuttable in blind[:10]:
            lines.append(f"  {_path_text(path)}")
            lines.append(f"    no control for: {', '.join(uncuttable)}")
        if len(blind) > 10:
            lines.append(f"  ... and {len(blind) - 10} more")

    return "\n".join(lines) + "\n"


def analyze_payload(
    feed: Feed,
    graph: Graph,
    pathset: PathSet,
    controls: tuple[Control, ...],
    index: ControlIndex,
    settings: dict,
) -> dict:
    closable, blind = _split_paths(pathset, index)
    coverage = _control_coverage(closable, controls, index)
    return {
        "tool": "cutproof",
        "format": 1,
        "settings": settings,
        "graph": {
            "accounts": len(feed.accounts),
            "hosts": len(feed.hosts),
            "groups": len(feed.groups),
            "shares": len(feed.shares),
            "edges": len(graph.edges),
        },
        "paths": {
            "total": len(pathset.paths),
            "cuttable": len(closable),
            "blind": len(blind),
            "truncated": pathset.truncated,
            "depth_limited": pathset.depth_limited,
        },
        "controls": [
            {
                "id": control.id,
                "type": control.type,
                "cost": control.cost,
                "removes_edges": len(index.by_control.get(control.id, ())),
                "covers_paths": coverage.get(control.id, 0),
            }
            for control in sorted(controls, key=lambda item: item.id)
        ],
        "blind_spots": _blind_rows(blind),
    }


def render_controls(controls: tuple[Control, ...], index: ControlIndex) -> str:
    lines = [
        "CUTPROOF — controls",
        "=" * 78,
        f"{len(controls)} enabled control(s)",
    ]
    if not controls:
        return "\n".join(lines) + "\n"
    lines.append("")
    lines.append(f"  {'ID':<28} {'TYPE':<22} {'COST':>4}  {'EDGES':>5}  NOTE")
    for control in sorted(controls, key=lambda item: item.id):
        lines.append(
            f"  {control.id:<28} {control.type:<22} {control.cost:>4}  "
            f"{len(index.by_control.get(control.id, ())):>5}  {control.note}"
        )
    return "\n".join(lines) + "\n"


def render_solve(run: Run, *, show_witness: bool = False) -> str:
    result = run.result
    closable, blind = _split_paths(run.paths, run.index)
    selected = sorted(run.selected, key=lambda control: control.id)
    disabled = sum(1 for control in run.feed.controls if not control.enabled)
    excluded = tuple(run.settings.get("exclude", ()))
    required = tuple(run.settings.get("require", ()))

    if result.status == "optimal":
        status = "OPTIMAL"
        if result.proof == "bound":
            detail = "proven by dual bound"
        else:
            detail = "proven by exhaustive search"
    elif result.status == "budget_exhausted":
        status = "NOT PROVEN"
        detail = "search budget exhausted"
    else:
        status = "INFEASIBLE"
        detail = "some cuttable paths have no control"

    lines = [
        "CUTPROOF — minimum-cost cut",
        "=" * 78,
        f"feed        : {run.feed.path}",
        (
            f"paths       : {len(run.paths.paths)} total, {len(closable)} cuttable, "
            f"{len(blind)} blind"
        ),
        f"enumeration : {_enumeration_state(run.paths)}",
        (
            f"controls    : {len(run.controls)} enabled, {len(excluded)} excluded, "
            f"{disabled} disabled"
        ),
        f"status      : {status} ({detail})",
        f"cost        : {run.total_cost}",
        f"lower bound : {run.lower_bound}",
        f"search      : {result.nodes} node(s), {result.elapsed:.3f} s",
        f"scope       : {'complete' if run.scope_complete else 'incomplete'}",
    ]
    if required:
        lines.append("required    : " + ", ".join(required))
    if excluded:
        lines.append("excluded    : " + ", ".join(excluded))
    lines.extend(["", "Selected controls", "-" * 78])

    if not selected:
        lines.append("  none")
    else:
        lines.append(f"  {'ID':<28} {'TYPE':<22} {'COST':>4}  {'PATHS':>5}")
        for control in selected:
            lines.append(
                f"  {control.id:<28} {control.type:<22} {control.cost:>4}  "
                f"{run.selected_hits.get(control.id, 0):>5}"
            )

    lines.append("")
    lines.append("Certificate")
    lines.append("-" * 78)
    lines.append(f"  cuttable paths closed      : {len(run.witness)}/{len(closable)}")
    lines.append(f"  dual lower bound           : {run.lower_bound}")
    gap = run.total_cost - run.lower_bound
    if gap == 0:
        lines.append("  gap                        : 0")
    elif result.optimal:
        lines.append(f"  gap                        : {gap} (closed by exhaustive search)")
    else:
        lines.append(
            f"  gap                        : {gap} (best cut may be this far above the bound)"
        )
    if blind:
        lines.append(f"  residual (uncuttable)      : {len(blind)} path(s)")

    if run.forced:
        lines.append("")
        lines.append(
            "Forced by reduction: "
            + ", ".join(sorted(control.id for control in run.forced))
        )
    if run.dominated:
        lines.append(
            "Dominated controls removed: "
            + ", ".join(sorted(control.id for control in run.dominated))
        )
    if run.irrelevant:
        lines.append(
            "Irrelevant controls removed: "
            + ", ".join(sorted(control.id for control in run.irrelevant))
        )

    if blind:
        lines.append("")
        lines.append("Blind spots (report these, they cannot be cut with this catalog)")
        lines.append("-" * 78)
        for path, uncuttable in blind[:10]:
            lines.append(f"  {_path_text(path)}")
            lines.append(f"    no control for: {', '.join(uncuttable)}")
        if len(blind) > 10:
            lines.append(f"  ... and {len(blind) - 10} more")

    if show_witness:
        lines.append("")
        lines.append("Witnesses (one covering control per path)")
        lines.append("-" * 78)
        for path, control_id in run.witness:
            lines.append(f"  {control_id:<28} {_path_text(path)}")

    return "\n".join(lines) + "\n"


def plan_payload(run: Run) -> dict:
    result = run.result
    selected = sorted(run.selected, key=lambda control: control.id)

    dual_paths = []
    for path_index, value in sorted(result.dual_y.items()):
        if value <= 0 or path_index >= len(run.solver_paths):
            continue
        path = run.solver_paths[path_index]
        dual_paths.append(
            {"path": list(path.nodes), "edges": list(path.edges), "y": str(value)}
        )

    dual_loads = []
    for control_index, value in sorted(result.dual_load.items()):
        if value <= 0 or control_index >= len(run.controls):
            continue
        control = run.controls[control_index]
        dual_loads.append(
            {"control": control.id, "load": str(value), "cost": control.cost}
        )

    return {
        "tool": "cutproof",
        "format": 1,
        "fingerprint": run.fingerprint,
        "settings": run.settings,
        "status": result.status,
        "optimal": result.optimal,
        "proof": result.proof,
        "total_cost": run.total_cost,
        "lower_bound": str(run.lower_bound),
        "scope_complete": run.scope_complete,
        "paths": {
            "total": len(run.paths.paths),
            "cuttable": len(run.witness),
            "blind": len(run.blind),
            "truncated": run.paths.truncated,
            "depth_limited": run.paths.depth_limited,
        },
        "search": {
            "nodes": result.nodes,
            "elapsed_seconds": round(result.elapsed, 4),
        },
        "required": sorted(control.id for control in run.required),
        "selected": [
            {
                "id": control.id,
                "type": control.type,
                "cost": control.cost,
                "removes_edges": len(run.index.by_control.get(control.id, ())),
                "covers_paths": run.selected_hits.get(control.id, 0),
            }
            for control in selected
        ],
        "forced": sorted(control.id for control in run.forced),
        "dominated": sorted(control.id for control in run.dominated),
        "irrelevant": sorted(control.id for control in run.irrelevant),
        "certificate": {
            "lower_bound": str(run.lower_bound),
            "required_cost": run.required_cost,
            "solver_lower_bound": str(result.lower_bound),
            "dual_paths": dual_paths[:100],
            "dual_paths_total": len(dual_paths),
            "dual_loads": dual_loads,
        },
        "witness": [
            {
                "path": list(path.nodes),
                "edges": list(path.edges),
                "covered_by": control_id,
            }
            for path, control_id in list(run.witness)[:200]
        ],
        "witness_total": len(run.witness),
        "blind_spots": [
            {
                "path": list(path.nodes),
                "edges": list(path.edges),
                "uncuttable": list(uncuttable),
            }
            for path, uncuttable in list(run.blind)[:50]
        ],
        "blind_spots_total": len(run.blind),
    }


def verify_payload(report: VerifyReport, plan_path: str) -> dict:
    def path_rows(paths: list[Path]) -> list[dict]:
        return [{"path": list(path.nodes), "edges": list(path.edges)} for path in paths]

    return {
        "tool": "cutproof",
        "plan": plan_path,
        "ok": report.ok,
        "cut_valid": report.cut_valid,
        "cost_matches": report.cost_matches,
        "paths_match": report.paths_match,
        "optimal_claimed": report.optimal_claimed,
        "optimal_confirmed": report.optimal_confirmed,
        "recomputed_cost": report.recomputed_cost,
        "recomputed_optimum": report.recomputed_optimum,
        "checked_paths": report.checked_paths,
        "surviving_cuttable": path_rows(report.surviving_closable),
        "residual": path_rows(report.residual),
        "problems": report.problems,
        "warnings": report.warnings,
    }


def render_verify(report: VerifyReport, plan_path: str) -> str:
    lines = [
        "CUTPROOF — plan verification",
        "=" * 78,
        f"plan        : {plan_path}",
        (
            f"paths       : {report.checked_paths} checked, "
            f"{len(report.residual)} residual"
        ),
        f"result      : {'PASS' if report.ok else 'FAIL'}",
        f"cut         : {'valid' if report.cut_valid else 'INVALID'}",
        (
            f"cost        : {report.recomputed_cost} "
            f"({'matches plan' if report.cost_matches else 'does not match plan'})"
        ),
        f"path set    : {'matches plan' if report.paths_match else 'differs from plan'}",
    ]
    if report.optimal_claimed:
        confirmation = "confirmed" if report.optimal_confirmed else "not confirmed"
        if report.recomputed_optimum is not None:
            confirmation += f" (re-solve: {report.recomputed_optimum})"
        lines.append(f"optimality  : {confirmation}")
    else:
        lines.append("optimality  : not claimed by the plan")

    if report.problems:
        lines.append("")
        lines.append("Problems")
        lines.append("-" * 78)
        for problem in report.problems:
            lines.append(f"  - {problem}")

    if report.warnings:
        lines.append("")
        lines.append("Warnings")
        lines.append("-" * 78)
        for warning in report.warnings:
            lines.append(f"  - {warning}")

    if report.surviving_closable:
        lines.append("")
        lines.append("Surviving cuttable paths (counterexamples)")
        lines.append("-" * 78)
        for path in report.surviving_closable[:5]:
            lines.append(f"  {_path_text(path)}")
        if len(report.surviving_closable) > 5:
            lines.append(f"  ... and {len(report.surviving_closable) - 5} more")

    return "\n".join(lines) + "\n"
