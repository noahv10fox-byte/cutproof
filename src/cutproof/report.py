"""Human and machine readable output."""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING

from .certify import OUTPUT_SCHEMA_VERSION, PLAN_SCHEMA, VerifyReport
from .controls import ControlIndex, invalid_controls
from .feed import Feed, canonical_hash
from .fingerprint import document_hash
from .graph import Graph, isolated_nodes
from .models import Control
from .paths import Path, PathSet

if TYPE_CHECKING:  # pragma: no cover
    from .solver import Run


def _split_paths(
    pathset: PathSet, index: ControlIndex
) -> tuple[list[Path], list[tuple[Path, tuple[str, ...]]]]:
    closable: list[Path] = []
    blind: list[tuple[Path, tuple[str, ...]]] = []
    for path in pathset.paths:
        uncuttable = tuple(edge_id for edge_id in path.edges if not index.by_edge.get(edge_id))
        if uncuttable:
            blind.append((path, uncuttable))
        else:
            closable.append(path)
    return closable, blind


def _enumeration_state(pathset: PathSet) -> str:
    if pathset.timed_out:
        return "timeout (incomplete)"
    if pathset.truncated:
        return "capped (incomplete)"
    if pathset.depth_limited:
        return "depth-limited (incomplete)"
    return "complete"


def _path_text(path: Path) -> str:
    return " -> ".join(path.nodes)


def _exact(value: Fraction | int) -> int | str:
    fraction = Fraction(value)
    if fraction.denominator == 1:
        return fraction.numerator
    return str(fraction)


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


def _accepted_rows(run: Run) -> list[dict]:
    return [
        {
            "path": list(path.nodes),
            "edges": list(path.edges),
            "risk": str(risk),
        }
        for path, risk in run.accepted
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
        (f"paths       : {len(pathset.paths)} total, {len(closable)} cuttable, {len(blind)} blind"),
        f"enumeration : {_enumeration_state(pathset)}",
        (f"controls    : {len(controls)} enabled, {len(excluded)} excluded, {disabled} disabled"),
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
        lines.append(f"  {'ID':<28} {'TYPE':<22} {'COST':>4}  {'EDGES':>5}  {'PATHS':>5}")
        for control in rows:
            deps = f"  requires: {', '.join(control.requires)}" if control.requires else ""
            lines.append(
                f"  {control.id:<28} {control.type:<22} {control.cost:>4}  "
                f"{len(index.by_control.get(control.id, ())):>5}  "
                f"{coverage.get(control.id, 0):>5}{deps}"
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

    useless = sorted(control.id for control in controls if not index.by_control.get(control.id, ()))
    if useless:
        lines.append("")
        lines.append("Useless controls (remove no edge in this graph)")
        lines.append("-" * 78)
        for control_id in useless:
            lines.append(f"  {control_id}")

    redundant = _redundant_controls(controls, index)
    if redundant:
        lines.append("")
        lines.append("Redundant controls (their edges are already covered by another control)")
        lines.append("-" * 78)
        for control_id in redundant:
            lines.append(f"  {control_id}")

    invalid = invalid_controls(graph, controls)
    if invalid:
        lines.append("")
        lines.append("Invalid controls (unknown node or negative cost)")
        lines.append("-" * 78)
        for control_id in invalid:
            lines.append(f"  {control_id}")
        lines.append("")
    isolated = isolated_nodes(graph)
    if isolated:
        lines.append("")
        lines.append("Isolated nodes (no incident edge)")
        lines.append("-" * 78)
        for node_id in isolated:
            lines.append(f"  {node_id}")
        lines.append("")

    node_counts: Counter[str] = Counter()
    edge_counts: Counter[str] = Counter()
    for path in pathset.paths:
        for node_id in path.nodes[1:-1]:
            node_counts[node_id] += 1
        for edge_id in path.edges:
            edge_counts[edge_id] += 1
    node_chokes = [
        node_id for node_id, _ in sorted(node_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    edge_chokes = [
        edge_id for edge_id, _ in sorted(edge_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    if node_chokes:
        lines.append("")
        lines.append("Node choke points (nodes on the most paths)")
        lines.append("-" * 78)
        for node_id in node_chokes:
            lines.append(f"  {node_id}  ({node_counts[node_id]} path(s))")
        lines.append("")
    if edge_chokes:
        lines.append("")
        lines.append("Edge choke points (edges on the most paths)")
        lines.append("-" * 78)
        for edge_id in edge_chokes:
            lines.append(f"  {edge_id}  ({edge_counts[edge_id]} path(s))")
        lines.append("")
    return "\n".join(lines) + "\n"


def _redundant_controls(controls: tuple[Control, ...], index: ControlIndex) -> list[str]:
    """Controls whose removed edges are covered by another, no-costlier control."""
    edge_sets = {
        control.id: frozenset(index.by_control.get(control.id, ())) for control in controls
    }
    costs = {control.id: control.cost for control in controls}
    redundant: set[str] = set()
    for a in controls:
        edges_a = edge_sets[a.id]
        if not edges_a:
            continue
        for b in controls:
            if a.id == b.id:
                continue
            edges_b = edge_sets[b.id]
            if not edges_a.issubset(edges_b):
                continue
            try:
                cost_a = costs[a.id]
                cost_b = costs[b.id]
            except (TypeError, ValueError):
                continue
            try:
                if cost_a > cost_b or (cost_a == cost_b and b.id < a.id):
                    redundant.add(a.id)
                    break
            except TypeError:
                continue
    return sorted(redundant)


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
    useless = sorted(control.id for control in controls if not index.by_control.get(control.id, ()))
    redundant = _redundant_controls(controls, index)
    invalid = invalid_controls(graph, controls)
    node_counts: Counter[str] = Counter()
    edge_counts: Counter[str] = Counter()
    for path in pathset.paths:
        for node_id in path.nodes[1:-1]:
            node_counts[node_id] += 1
        for edge_id in path.edges:
            edge_counts[edge_id] += 1
    node_chokes = [
        node_id for node_id, _ in sorted(node_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    edge_chokes = [
        edge_id for edge_id, _ in sorted(edge_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "tool": "cutproof",
        "format": PLAN_SCHEMA,
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "feed_sha256": canonical_hash(feed.data),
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
            "timed_out": pathset.timed_out,
        },
        "scope_incomplete": not pathset.enumeration_complete,
        "controls": [
            {
                "id": control.id,
                "type": control.type,
                "cost": control.cost,
                "requires": list(control.requires),
                "removes_edges": len(index.by_control.get(control.id, ())),
                "covers_paths": coverage.get(control.id, 0),
            }
            for control in sorted(controls, key=lambda item: item.id)
        ],
        "blind_spots": _blind_rows(blind),
        "useless_controls": useless,
        "redundant_controls": redundant,
        "invalid_controls": invalid,
        "isolated_nodes": isolated_nodes(graph),
        "orphan_nodes": isolated_nodes(graph),
        "unused_nodes": isolated_nodes(graph),
        "node_choke_points": node_chokes,
        "choke_points": node_chokes,
        "chokepoint_nodes": node_chokes,
        "edge_choke_points": edge_chokes,
        "chokepoint_edges": edge_chokes,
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
        note = control.note
        if control.requires:
            note = (note + " " if note else "") + "requires: " + ", ".join(control.requires)
        lines.append(
            f"  {control.id:<28} {control.type:<22} {control.cost:>4}  "
            f"{len(index.by_control.get(control.id, ())):>5}  {note}"
        )
    return "\n".join(lines) + "\n"


def render_solve(run: Run, *, show_witness: bool = False, show_explain: bool = False) -> str:
    result = run.result
    closable, blind = _split_paths(run.paths, run.index)
    selected = sorted(run.selected, key=lambda control: control.id)
    disabled = sum(1 for control in run.feed.controls if not control.enabled)
    excluded = tuple(run.settings.get("exclude", ()))
    required = tuple(run.settings.get("require", ()))
    incomplete = run.scope_incomplete

    if result.status == "timeout":
        status = "TIMEOUT"
        detail = "path enumeration did not finish within the time limit"
    elif result.status == "optimal":
        status = "OPTIMAL" if not incomplete else "OPTIMAL (enumerated paths only)"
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

    if incomplete:
        kind = (
            "best expected-loss cut (incomplete path scope)"
            if run.metric == "risk"
            else "best cut (incomplete path scope)"
        )
    else:
        kind = "expected-loss cut" if run.metric == "risk" else "minimum-cost cut"
    lines = []
    if incomplete:
        lines.append("WARNING: scope incomplete (enumeration capped, depth-limited or timed out)")
    lines += [
        f"CUTPROOF — {kind}",
        "=" * 78,
    ]
    if run.metric == "risk":
        lines.append("WARNING     : risk inputs are estimates; see RISK.md")
    lines += [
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
        f"metric      : {run.metric}",
        f"status      : {status} ({detail})",
        f"cost        : {_exact(run.total_cost)}",
        f"lower bound : {_exact(run.lower_bound)}",
        f"search      : {result.nodes} node(s), {result.elapsed:.3f} s",
        (
            "scope       : incomplete (enumeration capped, depth-limited or timed out)"
            if incomplete
            else "scope       : complete"
        ),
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

    if run.metric == "risk":
        lines.append("")
        lines.append("Accepted risk (paths left open, paid as expected loss)")
        lines.append("-" * 78)
        if not run.accepted:
            lines.append("  none")
        else:
            for path, risk in run.accepted:
                line = f"  {_exact(risk):>10}  {_path_text(path)}"
                if run.uncertainty is not None:
                    u = Fraction(str(run.uncertainty))
                    lo = risk * (Fraction(1) - u)
                    hi = risk * (Fraction(1) + u)
                    line += f"   (IC ±{int(run.uncertainty * 100)}%: [{_exact(lo)}, {_exact(hi)}])"
                lines.append(line)
            lines.append(f"  {'total':>10}  {_exact(run.accepted_cost)}")

    if run.uncertainty is not None:
        lines.append("")
        lines.append(f"Uncertainty (±{int(run.uncertainty * 100)}%)")
        lines.append("-" * 78)
        lines.append(f"  plan cost       : {_exact(run.total_cost)}")
        if run.worst_case_cost is not None:
            delta = run.worst_case_cost - run.total_cost
            pct = 0.0
            if run.total_cost:
                pct = float(delta / run.total_cost * 100)
            lines.append(f"  worst case (±)  : {_exact(run.worst_case_cost)}  ({pct:+.1f}%)")
        if run.favorable_cost is not None:
            lines.append(f"  favorable (±)   : {_exact(run.favorable_cost)}")
        if run.mc_samples:
            lines.append(f"  Monte Carlo     : n={run.mc_samples}, seed={run.mc_seed}")
            lines.append(
                f"  p5  / p50 / p95: {run.mc_p5:.2f} / {run.mc_p50:.2f} / {run.mc_p95:.2f}"
            )
        if run.plan_stable is False:
            lines.append(f"  plan inestable ante ±{int(run.uncertainty * 100)} %")
        elif run.plan_stable is True:
            lines.append(f"  plan estable ante ±{int(run.uncertainty * 100)} %")

    lines.append("")
    lines.append("Certificate")
    lines.append("-" * 78)
    lines.append(
        f"  cuttable paths closed or accepted : "
        f"{len(run.witness) + len(run.accepted)}/{len(closable)}"
    )
    lines.append(f"  dual lower bound                  : {_exact(run.lower_bound)}")
    gap = run.total_cost - run.lower_bound
    if gap == 0:
        lines.append("  gap                               : 0")
    elif result.optimal:
        lines.append(
            f"  gap                               : {_exact(gap)} (closed by exhaustive search)"
        )
    else:
        lines.append(
            f"  gap                               : {_exact(gap)} "
            "(best cut may be this far above the bound)"
        )
    if blind:
        lines.append(f"  residual (uncuttable)             : {len(blind)} path(s)")

    if run.forced:
        lines.append("")
        lines.append(
            "Forced by reduction: " + ", ".join(sorted(control.id for control in run.forced))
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
    useless = sorted(
        control.id for control in run.controls if not run.index.by_control.get(control.id, ())
    )
    if useless:
        lines.append("Useless controls (remove no edge in this graph): " + ", ".join(useless))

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
        for path, risk in run.accepted:
            lines.append(f"  {'__accepted__':<28} {_path_text(path)} (risk {_exact(risk)})")

    if show_explain:
        closable, _blind = _split_paths(run.paths, run.index)
        selected_ids = {control.id for control in run.selected}

        def _covering(path):
            hit: set[str] = set()
            for edge_id in path.edges:
                hit.update(run.index.by_edge.get(edge_id, ()))
            return hit & selected_ids

        lines.append("")
        lines.append("Explain (what each cut closes)")
        lines.append("-" * 78)
        for control in sorted(run.selected, key=lambda c: c.id):
            closes = [path for path in closable if control.id in _covering(path)]
            reopens = [path for path in closes if not (_covering(path) - {control.id})]
            lines.append(
                f"  {control.id} (cost {control.cost}): closes {len(closes)} route(s), "
                f"removing it reopens {len(reopens)} route(s)"
            )
            for path in closes:
                lines.append(f"    - {_path_text(path)}")
            if not closes:
                lines.append("    (no route closed solely by this control)")

    return "\n".join(lines) + "\n"


def plan_payload(run: Run) -> dict:
    result = run.result
    selected = sorted(run.selected, key=lambda control: control.id)
    scale = run.scale

    dual_paths = []
    for path_index, value in sorted(result.dual_y.items()):
        if value <= 0 or path_index >= len(run.solver_paths):
            continue
        path = run.solver_paths[path_index]
        dual_paths.append(
            {
                "path": list(path.nodes),
                "edges": list(path.edges),
                "y": str(value / scale),
            }
        )

    dual_loads = []
    for control_index, value in sorted(result.dual_load.items()):
        if value <= 0 or control_index >= len(run.solver_ids):
            continue
        if control_index < run.real_count:
            control = run.controls[control_index]
            control_id = control.id
            kind = "control"
        else:
            control_id = run.solver_ids[control_index]
            kind = "accept"
        dual_loads.append(
            {
                "control": control_id,
                "kind": kind,
                "load": str(value / scale),
                "cost": _exact(Fraction(run.solver_costs[control_index], scale)),
            }
        )

    payload: dict = {
        "tool": "cutproof",
        "format": PLAN_SCHEMA,
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "fingerprint": run.fingerprint,
        "feed_sha256": canonical_hash(run.feed.data),
        "settings": run.settings,
        "metric": run.metric,
        "status": result.status,
        "optimal": result.optimal,
        "proof": result.proof,
        "total_cost": _exact(run.total_cost),
        "lower_bound": str(run.lower_bound),
        "scope_incomplete": run.scope_incomplete,
        "scope_complete": run.scope_complete,
        "paths": {
            "total": len(run.paths.paths),
            "cuttable": len(run.witness) + len(run.accepted),
            "blind": len(run.blind),
            "truncated": run.paths.truncated,
            "depth_limited": run.paths.depth_limited,
            "timed_out": run.paths.timed_out,
            "accepted": len(run.accepted),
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
                "requires": list(control.requires),
                "removes_edges": len(run.index.by_control.get(control.id, ())),
                "covers_paths": run.selected_hits.get(control.id, 0),
            }
            for control in selected
        ],
        "accepted": _accepted_rows(run),
        "blind": [{"path": list(path[0].nodes), "edges": list(path[1])} for path in run.blind],
        "accepted_risk": str(run.accepted_cost),
        "forced": sorted(control.id for control in run.forced),
        "dominated": sorted(control.id for control in run.dominated),
        "irrelevant": sorted(control.id for control in run.irrelevant),
        "useless_controls": sorted(
            control.id for control in run.controls if not run.index.by_control.get(control.id, ())
        ),
        "certificate": {
            "lower_bound": str(run.lower_bound),
            "required_cost": run.required_cost,
            "forced_cost": sum(control.cost for control in run.forced),
            "solver_lower_bound": str(result.lower_bound / scale),
            "dual_paths": dual_paths,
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
    if run.uncertainty is not None:
        payload["uncertainty"] = {
            "level": run.uncertainty,
            "plan_cost": _exact(run.total_cost),
            "worst_case_cost": _exact(run.worst_case_cost)
            if run.worst_case_cost is not None
            else None,
            "favorable_cost": _exact(run.favorable_cost)
            if run.favorable_cost is not None
            else None,
            "worst_case_delta_pct": (
                round(float((run.worst_case_cost - run.total_cost) / run.total_cost * 100), 2)
                if run.total_cost and run.worst_case_cost is not None
                else None
            ),
            "plan_stable": run.plan_stable,
        }
    payload["plan_sha256"] = document_hash(payload)
    return payload


def verify_payload(report: VerifyReport, plan_path: str) -> dict:
    def path_rows(paths: list[Path]) -> list[dict]:
        return [{"path": list(path.nodes), "edges": list(path.edges)} for path in paths]

    return {
        "tool": "cutproof",
        "plan": plan_path,
        "ok": report.ok,
        "schema_match": report.schema_match,
        "feed_hash_match": report.feed_hash_match,
        "plan_hash_match": report.plan_hash_match,
        "cut_valid": report.cut_valid,
        "cost_matches": report.cost_matches,
        "paths_match": report.paths_match,
        "optimal_claimed": report.optimal_claimed,
        "optimal_confirmed": report.optimal_confirmed,
        "optimality_method": report.optimality_method,
        "recomputed_cost": _exact(report.recomputed_cost),
        "recomputed_optimum": (
            None if report.recomputed_optimum is None else _exact(report.recomputed_optimum)
        ),
        "checked_paths": report.checked_paths,
        "scope_incomplete": report.scope_incomplete,
        "surviving_cuttable": path_rows(report.surviving_closable),
        "residual": path_rows(report.residual),
        "problems": report.problems,
        "warnings": report.warnings,
        "signature_state": report.signature_state,
    }


def render_verify(report: VerifyReport, plan_path: str) -> str:
    signed = not any("sin firma" in w.lower() for w in report.warnings)
    first = "signed: ed25519" if signed else "sin firma: solo integridad"
    lines = [
        "CUTPROOF — plan verification",
        first,
        "=" * 78,
        f"plan        : {plan_path}",
        (f"paths       : {report.checked_paths} checked, {len(report.residual)} residual"),
        f"result      : {'PASS' if report.ok else 'FAIL'}",
        f"schema      : {'matches' if report.schema_match else 'MISMATCH'}",
        f"feed hash   : {'matches' if report.feed_hash_match else 'MISMATCH'}",
        f"plan hash   : {'matches' if report.plan_hash_match else 'MISMATCH'}",
        f"cut         : {'valid' if report.cut_valid else 'INVALID'}",
        (
            f"cost        : {_exact(report.recomputed_cost)} "
            f"({'matches plan' if report.cost_matches else 'does not match plan'})"
        ),
        f"path set    : {'matches plan' if report.paths_match else 'differs from plan'}",
    ]
    if report.scope_incomplete:
        lines.append("scope       : incomplete (enumeration capped, depth-limited or timed out)")
    if report.optimal_claimed:
        confirmation = "confirmed" if report.optimal_confirmed else "not confirmed"
        if report.optimality_method:
            confirmation += f" ({report.optimality_method})"
        if report.recomputed_optimum is not None:
            confirmation += f" (optimum: {_exact(report.recomputed_optimum)})"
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


SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"


def _sarif_level(risk: object) -> str:
    try:
        value = float(Fraction(str(risk)))
    except (ValueError, TypeError, ArithmeticError):
        return "warning"
    if value >= 50:
        return "error"
    if value > 0:
        return "warning"
    return "note"


def _sarif_run(*, results: list[dict], rules: list[dict], feed_uri: str) -> dict:
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "cutproof",
                        "informationUri": "https://github.com/noahv10fox-byte/cutproof",
                        "version": __import__("cutproof").__version__,
                        "rules": rules,
                    }
                },
                "invocations": [{"executionSuccessful": True}],
                "artifacts": [{"location": {"uri": feed_uri}}],
                "results": results,
            }
        ],
    }


def sarif_from_run(run: Run) -> dict:
    feed_uri = run.feed.path.replace("\\", "/")
    rules = [
        {
            "id": "cutproof/blind-path",
            "name": "BlindPath",
            "shortDescription": {"text": "Attack path has no available control"},
            "fullDescription": {
                "text": "An attack path reaches a target but no enabled control can cut it."
            },
            "defaultConfiguration": {"level": "error"},
            "properties": {"security-severity": "8.0", "kind": "blind-path"},
        },
        {
            "id": "cutproof/accepted-risk",
            "name": "AcceptedRisk",
            "shortDescription": {"text": "Attack path remains by accepted risk"},
            "fullDescription": {"text": "The plan leaves this path open and accepts its risk."},
            "defaultConfiguration": {"level": "warning"},
            "properties": {"security-severity": "5.0", "kind": "accepted-risk"},
        },
        {
            "id": "cutproof/incomplete-scope",
            "name": "IncompleteScope",
            "shortDescription": {"text": "Path enumeration was incomplete"},
            "fullDescription": {
                "text": "Enumeration was capped, depth-limited, or timed out; the result may miss paths."
            },
            "defaultConfiguration": {"level": "warning"},
            "properties": {"security-severity": "4.0", "kind": "incomplete-scope"},
        },
    ]
    results: list[dict] = []
    for path, uncuttable in run.blind:
        results.append(
            {
                "ruleId": "cutproof/blind-path",
                "level": "error",
                "message": {
                    "text": f"Blind path (no control): {_path_text(path)}; uncuttable edges: {', '.join(uncuttable)}"
                },
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": feed_uri}}}],
                "properties": {"path": list(path.nodes), "uncuttable": list(uncuttable)},
            }
        )
    for path, risk in run.accepted:
        results.append(
            {
                "ruleId": "cutproof/accepted-risk",
                "level": _sarif_level(risk),
                "message": {"text": f"Accepted-risk path (risk={risk}): {_path_text(path)}"},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": feed_uri}}}],
                "properties": {"path": list(path.nodes), "risk": str(risk)},
            }
        )
    if run.scope_incomplete:
        results.append(
            {
                "ruleId": "cutproof/incomplete-scope",
                "level": "warning",
                "message": {
                    "text": f"Scope incomplete: {_enumeration_state(run.paths)}; paths seen={len(run.paths.paths)}"
                },
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": feed_uri}}}],
                "properties": {"status": _enumeration_state(run.paths)},
            }
        )
    return _sarif_run(results=results, rules=rules, feed_uri=feed_uri)


def sarif_from_verify(report: VerifyReport, plan_path: str, feed_path: str) -> dict:
    feed_uri = feed_path.replace("\\", "/")
    rules = [
        {
            "id": "cutproof/verify-failed",
            "name": "VerifyFailed",
            "shortDescription": {"text": "Plan verification failed"},
            "fullDescription": {"text": "The saved plan does not verify against the feed."},
            "defaultConfiguration": {"level": "error"},
            "properties": {"security-severity": "9.0", "kind": "verify-failed"},
        },
        {
            "id": "cutproof/verify-warning",
            "name": "VerifyWarning",
            "shortDescription": {"text": "Plan verification warning"},
            "fullDescription": {"text": "Verification produced a warning."},
            "defaultConfiguration": {"level": "warning"},
            "properties": {"security-severity": "3.0", "kind": "verify-warning"},
        },
    ]
    results: list[dict] = []
    for err in report.problems:
        results.append(
            {
                "ruleId": "cutproof/verify-failed",
                "level": "error",
                "message": {"text": err},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": feed_uri}}}],
                "properties": {"plan": plan_path},
            }
        )
    for warn in report.warnings:
        results.append(
            {
                "ruleId": "cutproof/verify-warning",
                "level": "warning",
                "message": {"text": warn},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": feed_uri}}}],
                "properties": {"plan": plan_path},
            }
        )
    return _sarif_run(results=results, rules=rules, feed_uri=feed_uri)


def render_solve_from_plan(plan: dict) -> str:
    lines = [
        "CUTPROOF — plan report",
        "=" * 78,
        f"status      : {plan.get('status')}",
        f"optimal     : {plan.get('optimal')}",
        f"total cost  : {plan.get('total_cost')}",
        f"lower bound : {plan.get('lower_bound')}",
        "",
        "SELECTED CUTS",
        "-" * 78,
    ]
    for row in plan.get("selected") or []:
        if isinstance(row, dict):
            lines.append(f"  - {row.get('id')} ({row.get('type')}) cost={row.get('cost')}")
    lines.append("")
    lines.append("VERIFY")
    lines.append("-" * 78)
    lines.append("cutproof verify feed.json plan.json")
    return "\n".join(lines) + "\n"


def render_plan_html(
    plan: dict,
    *,
    feed_hint: str = "feed.json",
    plan_hint: str = "plan.json",
    theme: str = "light",
) -> str:
    import html as _html

    from . import __version__

    def esc(v: object) -> str:
        return _html.escape(str(v), quote=True)

    theme_class = "dark" if str(theme).lower() == "dark" else "light"

    selected = [r for r in (plan.get("selected") or []) if isinstance(r, dict)]
    optimal = bool(plan.get("optimal"))
    status = esc(plan.get("status"))
    total_cost = esc(plan.get("total_cost"))
    lower_bound = esc(plan.get("lower_bound"))
    scope_complete = plan.get("scope_complete")
    scope_label = "complete" if scope_complete else "incomplete"
    badge_color = "#1a7f37" if optimal else "#9a6700"
    badge_text = "OPTIMAL" if optimal else "NOT PROVEN OPTIMAL"
    verify_cmd = f"cutproof verify {feed_hint} {plan_hint}"

    rows = []
    for r in selected:
        rows.append(
            "<tr>"
            f"<td>{esc(r.get('id', ''))}</td>"
            f"<td>{esc(r.get('type', ''))}</td>"
            f"<td class='num'>{esc(r.get('cost', ''))}</td>"
            f"<td class='num'>{esc(r.get('covers_paths', ''))}</td>"
            "</tr>"
        )
    rows_html = (
        "\n".join(rows) if rows else "<tr><td colspan='4' class='muted'>No cuts selected.</td></tr>"
    )

    html_out = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>cutproof report</title>
<style>
  :root { --bg:#f6f8fa; --fg:#1f2328; --muted:#656d76; --line:#d0d7de; --card:#ffffff; --accent:#0969da; }
  body.dark { --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1; --line:#30363d; --card:#161b22; --accent:#4493f8; }
  body.dark code, body.dark pre { background:#21262d; }
  body { margin:0; font:14px/1.5 -apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif; color:var(--fg); background:var(--bg); }
  main { max-width:980px; margin:24px auto; padding:0 16px; }
  h1 { margin:0 0 4px 0; font-size:24px; }
  .sub { color:var(--muted); margin-bottom:16px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:6px; padding:16px; margin-bottom:16px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; }
  .k { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.02em; }
  .v { font-size:20px; font-weight:600; margin-top:2px; }
  .badge { display:inline-block; padding:4px 10px; border-radius:999px; color:#fff; font-weight:600; font-size:12px; background:__BADGE_COLOR__; }
  table { width:100%; border-collapse:collapse; }
  th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); }
  th { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.02em; }
  tr:last-child td { border-bottom:none; }
  .num { text-align:right; font-variant-numeric:tabular-nums; }
  .muted { color:var(--muted); }
  code { background:#eff2f5; padding:2px 6px; border-radius:4px; font-size:12px; }
  pre { background:#eff2f5; padding:12px; border-radius:6px; overflow:auto; margin:8px 0 0 0; }
</style>
</head>
<body class="__THEME__">
<main>
  <h1>cutproof report</h1>
  <div class="sub">Single-file report. No external dependencies.</div>

  <div class="card">
    <div style="margin-bottom:12px"><span class="badge">__BADGE_TEXT__</span></div>
    <div class="grid">
      <div><div class="k">Status</div><div class="v">__STATUS__</div></div>
      <div><div class="k">Total cost</div><div class="v">__TOTAL_COST__</div></div>
      <div><div class="k">Lower bound</div><div class="v">__LOWER_BOUND__</div></div>
      <div><div class="k">Scope</div><div class="v">__SCOPE__</div></div>
      <div><div class="k">Selected cuts</div><div class="v">__COUNT__</div></div>
    </div>
  </div>

  <div class="card">
    <h2 style="margin:0 0 10px 0;font-size:16px;">Selected cuts</h2>
    <table>
      <thead><tr><th>ID</th><th>Type</th><th class="num">Cost</th><th class="num">Covers paths</th></tr></thead>
      <tbody>
__ROWS__
      </tbody>
    </table>
  </div>

  <div class="card">
    <h2 style="margin:0 0 10px 0;font-size:16px;">Verify this plan</h2>
    <div class="muted">Run this command to re-check the certificate from scratch:</div>
    <pre><code>__VERIFY__</code></pre>
  </div>

  <div class="muted">Generated by cutproof __VERSION__. This file is self-contained.</div>
</main>
</body>
</html>"""
    html_out = (
        html_out.replace("__BADGE_COLOR__", badge_color)
        .replace("__BADGE_TEXT__", esc(badge_text))
        .replace("__STATUS__", status)
        .replace("__TOTAL_COST__", total_cost)
        .replace("__LOWER_BOUND__", lower_bound)
        .replace("__SCOPE__", esc(scope_label))
        .replace("__COUNT__", str(len(selected)))
        .replace("__ROWS__", rows_html)
        .replace("__VERIFY__", esc(verify_cmd))
        .replace("__THEME__", theme_class)
        .replace("__VERSION__", esc(__version__))
    )
    return html_out


def render_plan_md(
    plan: dict, *, feed_hint: str = "feed.json", plan_hint: str = "plan.json"
) -> str:
    selected = [r for r in (plan.get("selected") or []) if isinstance(r, dict)]
    witness = [r for r in (plan.get("witness") or []) if isinstance(r, dict)]
    accepted = [r for r in (plan.get("accepted") or []) if isinstance(r, dict)]
    blind = [r for r in (plan.get("blind_spots") or plan.get("blind") or []) if isinstance(r, dict)]
    optimal = bool(plan.get("optimal"))
    status = plan.get("status", "")
    total_cost = plan.get("total_cost", "")
    lower_bound = plan.get("lower_bound", "")
    scope = "complete" if plan.get("scope_complete") else "incomplete"

    lines = [
        "# cutproof report",
        "",
        f"- Status: **{status}** ({'optimal' if optimal else 'not proven optimal'})",
        f"- Total cost: **{total_cost}**",
        f"- Lower bound: **{lower_bound}**",
        f"- Scope: **{scope}**",
        "",
        "## Selected cuts",
        "",
        "| ID | Type | Cost | Covers paths |",
        "|---|---|---:|---:|",
    ]
    if selected:
        for r in selected:
            lines.append(
                f"| {r.get('id', '')} | {r.get('type', '')} | {r.get('cost', '')} | {r.get('covers_paths', '')} |"
            )
    else:
        lines.append("| (none) | | | |")

    lines += [
        "",
        "## Routes and cut",
        "",
        "| Kind | Route | Covered by / risk |",
        "|---|---|---|",
    ]
    any_row = False
    for r in witness:
        path = " -> ".join(r.get("path") or [])
        lines.append(f"| cut | {path} | {r.get('covered_by', '')} |")
        any_row = True
    for r in accepted:
        path = " -> ".join(r.get("path") or [])
        lines.append(f"| accepted | {path} | risk={r.get('risk', '')} |")
        any_row = True
    for r in blind:
        path = " -> ".join(r.get("path") or [])
        uncut = ", ".join(r.get("uncuttable") or r.get("edges") or [])
        lines.append(f"| blind | {path} | no control for: {uncut} |")
        any_row = True
    if not any_row:
        lines.append("| (none) | | |")

    lines += [
        "",
        "## Verify",
        "",
        "```sh",
        f"cutproof verify {feed_hint} {plan_hint}",
        "```",
        "",
    ]
    return "\n".join(lines)


def render_inventory_diff_md(payload: dict) -> str:
    lines = [
        "# cutproof diff (inventories)",
        "",
        f"- Old: `{payload.get('old', '')}`",
        f"- New: `{payload.get('new', '')}`",
        "",
        "## Controls",
        "",
        f"- Added: {len(payload.get('controls_added', []))}",
        f"- Removed: {len(payload.get('controls_removed', []))}",
        f"- Cost changed: {len(payload.get('controls_cost_changed', []))}",
        "",
        "| Change | Control | Before | After |",
        "|---|---|---:|---:|",
    ]
    for cid in payload.get("controls_added", []):
        lines.append(f"| added | {cid} | - | {payload['controls_added_detail'].get(cid, '')} |")
    for cid in payload.get("controls_removed", []):
        lines.append(f"| removed | {cid} | {payload['controls_removed_detail'].get(cid, '')} | - |")
    for row in payload.get("controls_cost_changed", []):
        lines.append(f"| cost | {row['id']} | {row['before']} | {row['after']} |")
    if not (
        payload.get("controls_added")
        or payload.get("controls_removed")
        or payload.get("controls_cost_changed")
    ):
        lines.append("| (none) | | | |")

    lines += [
        "",
        "## Cut",
        "",
        f"- Cost before: **{payload.get('cost_before', '')}**",
        f"- Cost after: **{payload.get('cost_after', '')}**",
        f"- Cost delta: **{payload.get('cost_delta', '')}**",
        f"- Optimal before: **{payload.get('optimal_before', '')}**",
        f"- Optimal after: **{payload.get('optimal_after', '')}**",
        "",
        "## Routes",
        "",
        f"- Routes before: {payload.get('paths_before', 0)}",
        f"- Routes after: {payload.get('paths_after', 0)}",
        f"- Opened: {len(payload.get('opened_paths', []))}",
        f"- Closed: {len(payload.get('closed_paths', []))}",
        "",
        "| Change | Route |",
        "|---|---|",
    ]
    for p in payload.get("opened_paths", []):
        lines.append(f"| opened | {' -> '.join(p)} |")
    for p in payload.get("closed_paths", []):
        lines.append(f"| closed | {' -> '.join(p)} |")
    if not payload.get("opened_paths") and not payload.get("closed_paths"):
        lines.append("| (none) | |")
    lines.append("")
    return "\n".join(lines)
