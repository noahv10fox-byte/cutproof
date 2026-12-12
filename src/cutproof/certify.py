"""Independent verification of a saved cut plan.

This module never imports the solver. It re-builds the instance with
``instance.build_instance`` (feed, graph, paths, dependencies, risk scaling)
and checks the plan's claims from first principles:

* schema version, feed SHA-256 and plan SHA-256,
* selected controls, required controls and dependencies,
* every cuttable path is cut or its risk is accepted,
* the cost is exactly the selected controls plus accepted risk,
* the dual certificate is feasible and its value matches the bound,
* if the plan claims optimality and the bound is not tight, an independent
  branch and bound confirms that no cheaper cut exists.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Sequence

from .feed import Feed, canonical_hash
from .fingerprint import document_hash
from .instance import CutInstance, build_instance
from .models import Control
from .paths import Path

PLAN_SCHEMA = 2
OUTPUT_SCHEMA_VERSION = "1.0"


def _popcount(value: int) -> int:
    try:
        return value.bit_count()
    except AttributeError:  # pragma: no cover - Python 3.9
        return bin(value).count("1")


@dataclass
class VerifyReport:
    ok: bool
    cut_valid: bool
    cost_matches: bool
    paths_match: bool
    optimal_claimed: bool
    optimal_confirmed: bool
    recomputed_cost: Fraction
    checked_paths: int
    fingerprint_match: bool | None = None
    schema_match: bool = False
    feed_hash_match: bool = False
    plan_hash_match: bool = False
    optimality_method: str = ""
    scope_incomplete: bool = False
    surviving_closable: list[Path] = field(default_factory=list)
    residual: list[Path] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    recomputed_optimum: Fraction | None = None
    signature_state: str = "unsigned"  # unsigned | ok | invalid | missing


def verify_plan(
    feed: Feed,
    plan: Any,
    *,
    allow_unconfirmed: bool = False,
    budget_nodes: int | None = None,
    pubkey_path: str | None = None,
) -> VerifyReport:
    problems: list[str] = []
    warnings: list[str] = []
    report = VerifyReport(
        ok=False,
        cut_valid=False,
        cost_matches=False,
        paths_match=True,
        optimal_claimed=False,
        optimal_confirmed=False,
        recomputed_cost=Fraction(0),
        checked_paths=0,
    )

    if not isinstance(plan, dict):
        report.problems.append("plan must be a JSON object")
        return report

    # --- integrity: schema, feed hash, plan hash -------------------------
    schema = plan.get("schema_version")
    report.schema_match = schema == OUTPUT_SCHEMA_VERSION and plan.get("format") == PLAN_SCHEMA
    if not report.schema_match:
        problems.append(f"plan must carry schema_version {PLAN_SCHEMA} and format {PLAN_SCHEMA}")

    expected_feed_hash = canonical_hash(feed.data)
    claimed_feed_hash = plan.get("feed_sha256")
    report.feed_hash_match = isinstance(claimed_feed_hash, str) and (
        claimed_feed_hash == expected_feed_hash
    )
    if not report.feed_hash_match:
        problems.append("feed SHA-256 does not match the plan (feed changed or was not hashed)")

    claimed_plan_hash = plan.get("plan_sha256")
    without_hash = copy.deepcopy(plan)
    without_hash.pop("plan_sha256", None)
    without_hash.pop("signature", None)
    expected_plan_hash = document_hash(without_hash)
    report.plan_hash_match = isinstance(claimed_plan_hash, str) and (
        claimed_plan_hash == expected_plan_hash
    )
    if not report.plan_hash_match:
        problems.append("plan SHA-256 does not match the plan body (plan was edited)")

    settings = plan.get("settings")
    if not isinstance(settings, dict):
        problems.append("plan has no settings object")
        return _finish(report, problems, warnings)

    metric = settings.get("metric", plan.get("metric", "cost"))
    if metric not in ("cost", "risk"):
        problems.append("settings.metric must be 'cost' or 'risk'")
        return _finish(report, problems, warnings)
    if plan.get("metric", metric) != metric:
        problems.append("plan.metric and settings.metric disagree")

    starts = settings.get("starts")
    targets = settings.get("targets")
    if starts is not None and (
        not isinstance(starts, list) or not all(isinstance(item, str) for item in starts)
    ):
        problems.append("settings.starts must be a list of node ids")
        return _finish(report, problems, warnings)
    if targets is not None and (
        not isinstance(targets, list) or not all(isinstance(item, str) for item in targets)
    ):
        problems.append("settings.targets must be a list of node ids")
        return _finish(report, problems, warnings)

    max_paths = _positive_int(settings.get("max_paths"), 2000, "max_paths", problems)
    max_depth = _positive_int(settings.get("max_depth"), 12, "max_depth", problems)
    if budget_nodes is None:
        budget_nodes = 10_000_000
    budget_nodes = _positive_int(
        settings.get("budget_nodes"), budget_nodes, "budget_nodes", problems
    )
    time_limit = settings.get("time_limit", 10.0)
    if time_limit is None:
        pass
    elif (
        not isinstance(time_limit, (int, float)) or isinstance(time_limit, bool) or time_limit <= 0
    ):
        problems.append("settings.time_limit must be a positive number")
        time_limit = 10.0
    exclude = _id_list(settings.get("exclude", []), "exclude", problems)
    require = _id_list(settings.get("require", []), "require", problems)

    try:
        instance = build_instance(
            feed,
            starts,
            targets,
            max_paths=max_paths,
            max_depth=max_depth,
            budget_nodes=budget_nodes,
            time_limit=(None if time_limit is None else float(time_limit)),
            exclude=exclude,
            require=require,
            metric=metric,
        )
    except ValueError as exc:
        problems.append(f"cannot rebuild the instance: {exc}")
        return _finish(report, problems, warnings)

    report.checked_paths = len(instance.paths.paths)
    report.scope_incomplete = instance.scope_incomplete
    claimed_fingerprint = plan.get("fingerprint")
    if claimed_fingerprint is None:
        report.fingerprint_match = None
        warnings.append("plan has no fingerprint; instance drift cannot be checked")
    else:
        report.fingerprint_match = claimed_fingerprint == instance.fingerprint
        if not report.fingerprint_match:
            problems.append("instance fingerprint does not match the rebuilt instance")

    selected_ids, selected = _parse_selected(plan, feed, instance, problems)
    _check_required(instance, selected_ids, problems)
    _check_dependencies(instance, selected_ids, problems)
    accepted = _parse_accepted(plan, instance, problems)

    # --- feasibility and exact cost --------------------------------------
    covered = set()
    selected_covers: dict[str, set[int]] = {control.id: set() for control in selected}
    for path_index, path in enumerate(instance.solver_paths):
        for control in selected:
            if any(control.id in instance.index.by_edge.get(edge_id, ()) for edge_id in path.edges):
                selected_covers[control.id].add(path_index)
                covered.add(path_index)
                break

    accepted_indices: set[int] = set()
    recomputed: Fraction = sum((Fraction(control.cost) for control in selected), Fraction(0))
    for path_index, risk in accepted.items():
        path = instance.solver_paths[path_index]
        if path_index in covered:
            problems.append(f"path {_path_text(path)} is both cut and marked as accepted risk")
            continue
        accepted_indices.add(path_index)
        recomputed += risk

    surviving: list[Path] = []
    for path_index, path in enumerate(instance.solver_paths):
        if path_index not in covered and path_index not in accepted_indices:
            surviving.append(path)

    report.surviving_closable = surviving
    report.residual = [path for path, _ in instance.blind]
    report.cut_valid = not surviving
    if surviving:
        problems.append(f"{len(surviving)} cuttable path(s) survive: neither cut nor accepted")

    claimed_cost = _fraction_value(plan.get("total_cost"), "plan.total_cost", problems)
    if claimed_cost is not None:
        report.cost_matches = claimed_cost == recomputed
        if not report.cost_matches:
            problems.append(f"plan claims cost {claimed_cost}, recomputed {recomputed}")
    report.recomputed_cost = recomputed

    claimed_paths = plan.get("paths")
    if isinstance(claimed_paths, dict):
        claimed_total = claimed_paths.get("total")
        if isinstance(claimed_total, int) and claimed_total != len(instance.paths.paths):
            report.paths_match = False
            problems.append(
                f"plan was built over {claimed_total} path(s); the feed now yields "
                f"{len(instance.paths.paths)}"
            )
        claimed_blind = claimed_paths.get("blind")
        if isinstance(claimed_blind, int) and claimed_blind != len(instance.blind):
            warnings.append(
                f"plan lists {claimed_blind} blind path(s); the feed has {len(instance.blind)}"
            )
    else:
        problems.append("plan.paths is missing or not an object")

    if plan.get("scope_complete") is True:
        if instance.blind:
            problems.append("plan claims a complete scope but blind paths remain")
        if instance.scope_incomplete:
            problems.append(
                "plan claims a complete scope but enumeration is capped, depth-limited or timed out"
            )
    if plan.get("scope_incomplete") is False and instance.scope_incomplete:
        problems.append("plan claims a complete enumeration, but this feed does not have one")
    if plan.get("scope_incomplete") is True:
        warnings.append("plan scope is incomplete: optimality is only over the enumerated paths")

    report.optimal_claimed = bool(plan.get("optimal"))
    if report.optimal_claimed:
        if not report.cut_valid or not report.cost_matches or not report.paths_match:
            report.optimal_confirmed = False
        else:
            _confirm_optimality(
                plan,
                instance,
                accepted,
                recomputed,
                selected,
                report,
                problems,
                warnings,
                budget_nodes=budget_nodes,
                time_limit=(10**9 if time_limit is None else float(time_limit)),
                allow_unconfirmed=allow_unconfirmed,
            )

    # --- signature (optional) ---------------------------------------------
    if pubkey_path:
        try:
            import base64

            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError:
            problems.append(
                "signature verification requires optional dependency 'cryptography' "
                "(pip install cutproof[sign])"
            )
            return _finish(report, problems, warnings)
        try:
            with open(pubkey_path, "rb") as handle:
                key_bytes = handle.read()
            if len(key_bytes) == 32:
                pubkey: Ed25519PublicKey = Ed25519PublicKey.from_public_bytes(key_bytes)
            else:
                # Try PEM.
                from cryptography.hazmat.primitives.serialization import load_pem_public_key

                loaded = load_pem_public_key(key_bytes)
                if not isinstance(loaded, Ed25519PublicKey):
                    raise ValueError("public key must be ed25519")
                pubkey = loaded
            sig_b64 = plan.get("signature") if isinstance(plan, dict) else None
            if not isinstance(sig_b64, str):
                problems.append("plan has no signature but --pubkey was given")
                report.signature_state = "missing"
            else:
                claimed_plan_hash = plan.get("plan_sha256")
                if not isinstance(claimed_plan_hash, str):
                    problems.append("plan has no plan_sha256 to verify signature")
                    report.signature_state = "invalid"
                else:
                    try:
                        pubkey.verify(
                            base64.b64decode(sig_b64),
                            claimed_plan_hash.encode("ascii"),
                        )
                        report.signature_state = "ok"
                    except Exception:  # noqa: BLE001
                        problems.append("ed25519 signature does not verify")
                        report.signature_state = "invalid"
        except (ValueError, OSError) as exc:
            problems.append(f"cannot load public key: {exc}")
    else:
        warnings.insert(0, "sin firma: solo integridad")
        report.signature_state = "unsigned"

    return _finish(report, problems, warnings)


def _finish(report: VerifyReport, problems: list[str], warnings: list[str]) -> VerifyReport:
    report.problems = problems
    report.warnings = warnings
    report.ok = (
        not problems
        and report.cut_valid
        and report.cost_matches
        and report.paths_match
        and report.schema_match
        and report.feed_hash_match
        and report.plan_hash_match
        and report.fingerprint_match is not False
    )
    return report


def _parse_selected(
    plan: dict, feed: Feed, instance: CutInstance, problems: list[str]
) -> tuple[set[str], list[Control]]:
    raw = plan.get("selected", [])
    if not isinstance(raw, list):
        problems.append("plan.selected must be a list")
        return set(), []
    ids: list[str] = []
    rows: dict[str, dict] = {}
    for entry in raw:
        if isinstance(entry, str):
            ids.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("id"), str):
            ids.append(entry["id"])
            rows.setdefault(entry["id"], entry)
        else:
            problems.append(f"plan.selected entry is not a control id: {entry!r}")
    if len(set(ids)) != len(ids):
        problems.append("plan selects the same control more than once")
    ids = list(dict.fromkeys(ids))
    by_id = {control.id: control for control in feed.controls}
    catalog_ids = {control.id for control in instance.catalog}
    selected: list[Control] = []
    excluded = set(instance.settings.get("exclude", ()))
    for control_id in ids:
        control = by_id.get(control_id)
        if control is None:
            problems.append(f"selected control {control_id!r} does not exist")
        elif control_id in excluded:
            problems.append(f"plan selects excluded control {control_id!r}")
        elif control_id not in catalog_ids:
            problems.append(f"selected control {control_id!r} is disabled")
        else:
            claimed_cost = rows.get(control_id, {}).get("cost")
            if claimed_cost is not None and claimed_cost != control.cost:
                problems.append(
                    f"selected control {control_id!r} lists cost {claimed_cost}, "
                    f"the feed says {control.cost}"
                )
            selected.append(control)
    return set(ids), selected


def _check_required(instance: CutInstance, selected_ids: set[str], problems: list[str]) -> None:
    for control in instance.required:
        if control.id not in selected_ids:
            problems.append(f"required control {control.id!r} is not selected")


def _check_dependencies(instance: CutInstance, selected_ids: set[str], problems: list[str]) -> None:
    by_id = {control.id: control for control in instance.catalog}
    for control_id in selected_ids:
        control = by_id.get(control_id)
        if control is None:
            continue
        for dependency in control.requires:
            if dependency not in selected_ids:
                problems.append(
                    f"selected control {control.id!r} requires {dependency!r}, "
                    "which is not selected"
                )


def _parse_accepted(plan: dict, instance: CutInstance, problems: list[str]) -> dict[int, Fraction]:
    raw = plan.get("accepted", [])
    if not isinstance(raw, list):
        problems.append("plan.accepted must be a list")
        return {}
    if instance.metric != "risk" and raw:
        problems.append("plan accepts path risk but its metric is not 'risk'")
        return {}
    index = {path.edges: pos for pos, path in enumerate(instance.solver_paths)}
    accepted: dict[int, Fraction] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            problems.append(f"plan.accepted entry is not an object: {entry!r}")
            continue
        edges = entry.get("edges")
        if not isinstance(edges, list) or not all(isinstance(edge, str) for edge in edges):
            problems.append("plan.accepted entry needs an edges list")
            continue
        path_index = index.get(tuple(edges))
        if path_index is None:
            problems.append(f"accepted path is not in the enumerated set: {edges!r}")
            continue
        if path_index in accepted:
            problems.append(f"accepted path is listed twice: {edges!r}")
            continue
        claimed_risk = _fraction_value(entry.get("risk"), "accepted.risk", problems)
        actual_risk = instance.path_risk.get(path_index)
        if actual_risk is None:
            problems.append(f"accepted path has no risk value: {edges!r}")
            continue
        if claimed_risk is not None and claimed_risk != actual_risk:
            problems.append(f"accepted risk {claimed_risk} does not match feed risk {actual_risk}")
            continue
        accepted[path_index] = actual_risk
    return accepted


def _confirm_optimality(
    plan: dict,
    instance: CutInstance,
    accepted: dict[int, Fraction],
    recomputed: Fraction,
    selected: Sequence[Control],
    report: VerifyReport,
    problems: list[str],
    warnings: list[str],
    *,
    budget_nodes: int,
    time_limit: float,
    allow_unconfirmed: bool,
) -> None:
    certificate = plan.get("certificate")
    if isinstance(certificate, dict) and _check_dual(certificate, instance, problems):
        lower = _fraction_value(certificate.get("lower_bound"), "lower_bound", problems)
        if lower is not None and lower == recomputed:
            report.optimal_confirmed = True
            report.optimality_method = "dual bound"
            report.recomputed_optimum = lower
            return

    optimum = _independent_minimum(
        instance,
        budget_nodes=budget_nodes,
        time_limit=time_limit,
    )
    if optimum is None:
        message = "optimality could not be independently confirmed within the budget"
        if allow_unconfirmed:
            warnings.append(message)
        else:
            problems.append(message)
        return
    report.recomputed_optimum = Fraction(instance.required_cost) + Fraction(optimum, instance.scale)
    if optimum < recomputed * instance.scale:
        problems.append(
            f"plan is not optimal: an independent search found a cheaper cut at "
            f"{report.recomputed_optimum}"
        )
    elif optimum > recomputed * instance.scale:
        problems.append(
            "plan cost is below the independently verified optimum; the cut or "
            "accepted-risk set is inconsistent"
        )
    else:
        report.optimal_confirmed = True
        report.optimality_method = "independent search"


def _forced_cost(instance: CutInstance) -> Fraction:
    """Recompute the cost of controls forced by single-candidate paths.

    Dependency mode never forces controls, so it returns zero there.
    """
    if instance.metric == "risk" or any(instance.requirements) or instance.pre_selected:
        return Fraction(0)
    n = len(instance.solver_ids)
    costs = instance.solver_costs
    masks = instance.solver_masks
    path_count = len(instance.solver_paths)
    universe = (1 << path_count) - 1
    pre_covered = 0
    for index in instance.pre_selected:
        pre_covered |= masks[index]
    remaining = universe & ~pre_covered
    active = {
        index
        for index in range(n)
        if masks[index] & remaining and index not in instance.pre_selected
    }
    total_forced = Fraction(0)
    while True:
        changed = False
        for control in list(active):
            if not (masks[control] & remaining):
                active.remove(control)
                changed = True
        ordered = sorted(active)
        for candidate in ordered:
            if candidate not in active:
                continue
            candidate_mask = masks[candidate] & remaining
            if not candidate_mask:
                continue
            for other in ordered:
                if other == candidate or other not in active:
                    continue
                other_mask = masks[other] & remaining
                if candidate_mask | other_mask == other_mask and costs[other] <= costs[candidate]:
                    active.remove(candidate)
                    changed = True
                    break
            if candidate not in active:
                break
        forced = None
        for path in range(path_count):
            if not (remaining & (1 << path)):
                continue
            candidates = [control for control in active if masks[control] & (1 << path)]
            if len(candidates) == 1:
                forced = candidates[0]
                break
        if forced is not None:
            remaining &= ~masks[forced]
            active.discard(forced)
            total_forced += Fraction(costs[forced], instance.scale)
            changed = True
            continue
        if not changed:
            break
    return total_forced


def _check_dual(certificate: dict, instance: CutInstance, problems: list[str]) -> bool:
    raw_paths = certificate.get("dual_paths")
    if not isinstance(raw_paths, list):
        problems.append("certificate.dual_paths must be a list")
        return False
    index = {path.edges: pos for pos, path in enumerate(instance.solver_paths)}
    y: dict[int, Fraction] = {}
    for entry in raw_paths:
        if not isinstance(entry, dict) or not isinstance(entry.get("edges"), list):
            problems.append("certificate.dual_paths entry is malformed")
            return False
        path_index = index.get(tuple(entry["edges"]))
        if path_index is None:
            problems.append("certificate.dual_paths references an unknown path")
            return False
        value = _fraction_value(entry.get("y"), "dual.y", problems)
        if value is None or value < 0:
            problems.append("certificate.dual_paths has a negative or invalid y")
            return False
        y[path_index] = y.get(path_index, Fraction(0)) + value

    loads = [Fraction(0)] * len(instance.solver_ids)
    for path_index, value in y.items():
        bit = 1 << path_index
        for control_index, mask in enumerate(instance.solver_masks):
            if mask & bit:
                loads[control_index] += value
    for control_index, load in enumerate(loads):
        if load > Fraction(instance.solver_costs[control_index], instance.scale):
            problems.append(
                f"dual load {load} exceeds cost for {instance.solver_ids[control_index]!r}"
            )
            return False

    total = sum(y.values(), Fraction(0))
    required = _fraction_value(
        certificate.get("required_cost"), "certificate.required_cost", problems
    )
    claimed_forced = _fraction_value(
        certificate.get("forced_cost", 0), "certificate.forced_cost", problems
    )
    solver_lower = _fraction_value(
        certificate.get("solver_lower_bound"), "certificate.solver_lower_bound", problems
    )
    lower = _fraction_value(certificate.get("lower_bound"), "certificate.lower_bound", problems)
    if required is None or claimed_forced is None or solver_lower is None or lower is None:
        return False
    if required != instance.required_cost:
        problems.append("certificate.required_cost does not match the feed")
        return False
    recomputed_forced = _forced_cost(instance)
    if claimed_forced != recomputed_forced:
        problems.append(
            "certificate.forced_cost does not match the reduced controls: "
            f"claimed {claimed_forced}, recomputed {recomputed_forced}"
        )
        return False
    if solver_lower != recomputed_forced + total:
        problems.append("certificate.solver_lower_bound does not match forced cost + sum(y)")
        return False
    if lower != required + solver_lower:
        problems.append("certificate.lower_bound is not required_cost + forced cost + sum(y)")
        return False
    return True


def _independent_minimum(
    instance: CutInstance, *, budget_nodes: int, time_limit: float
) -> int | None:
    """Exact search with no solver import. Returns scaled cost or None."""
    started = time.monotonic()
    ids = instance.solver_ids
    costs = instance.solver_costs
    masks = instance.solver_masks
    requirements = instance.requirements
    n = len(ids)
    universe = (1 << len(instance.solver_paths)) - 1
    closures: list[int] = []
    for control in range(n):
        seen = 0
        stack = [control]
        while stack:
            item = stack.pop()
            if seen >> item & 1:
                continue
            seen |= 1 << item
            stack.extend(requirements[item])
        closures.append(seen)

    selected0 = 0
    for control in instance.pre_selected:
        selected0 |= 1 << control
    remaining = universe
    for control in instance.pre_selected:
        remaining &= ~masks[control]

    def add(control: int, selected: int) -> tuple[int, int, int]:
        bits = closures[control] & ~selected
        cost = 0
        covered = 0
        while bits:
            bit = bits & -bits
            item = bit.bit_length() - 1
            bits ^= bit
            cost += costs[item]
            covered |= masks[item]
        return selected | (closures[control] & ~selected), cost, covered

    def greedy(rem: int) -> int:
        selected = selected0
        total = 0
        while rem:
            best: int | None = None
            best_key: tuple[Fraction, int, str] | None = None
            for control in range(n):
                if selected >> control & 1:
                    continue
                _, added, covered = add(control, selected)
                newly = _popcount(covered & rem)
                if not newly:
                    continue
                key = (Fraction(added, newly), added, ids[control])
                if best_key is None or key < best_key:
                    best_key = key
                    best = control
            if best is None:
                return 0
            selected, added, covered = add(best, selected)
            total += added
            rem &= ~covered
        return total

    best = greedy(remaining)
    if remaining == 0:
        return 0
    if best == 0:
        return None
    nodes = 0
    memo: dict[tuple[int, int], int] = {}

    def lower_bound(rem: int) -> int:
        bound = 0
        bits = rem
        while bits:
            bit = bits & -bits
            path = bit.bit_length() - 1
            bits ^= bit
            cheapest: int | None = None
            for control in range(n):
                if selected0 >> control & 1:
                    continue
                if masks[control] >> path & 1 and (cheapest is None or costs[control] < cheapest):
                    cheapest = costs[control]
            if cheapest is None:
                return 1 << 60
            bound = max(bound, cheapest)
        return bound

    def search(rem: int, selected: int, cost: int) -> None:
        nonlocal best, nodes
        nodes += 1
        if nodes > budget_nodes or time.monotonic() - started > time_limit:
            raise TimeoutError
        if rem == 0:
            best = min(best, cost)
            return
        if cost >= best or cost + lower_bound(rem) >= best:
            return
        key = (rem, selected)
        previous = memo.get(key)
        if previous is not None and previous <= cost:
            return
        memo[key] = cost
        pivot = -1
        count = 1 << 60
        bits = rem
        while bits:
            bit = bits & -bits
            path = bit.bit_length() - 1
            bits ^= bit
            candidates = [
                control
                for control in range(n)
                if masks[control] >> path & 1 and not (selected0 >> control & 1)
            ]
            if len(candidates) < count:
                count = len(candidates)
                pivot = path
        candidates = sorted(
            (
                control
                for control in range(n)
                if masks[control] >> pivot & 1 and not (selected0 >> control & 1)
            ),
            key=lambda control: (-_popcount(masks[control] & rem), costs[control], ids[control]),
        )
        for control in candidates:
            new_selected, added, covered = add(control, selected)
            if new_selected == selected:
                continue
            search(rem & ~covered, new_selected, cost + added)

    try:
        search(remaining, selected0, 0)
    except TimeoutError:
        return None
    return best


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


def _fraction_value(value: Any, where: str, problems: list[str]) -> Fraction | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        problems.append(f"{where} must be an exact integer or rational string")
        return None
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        problems.append(f"{where} is not a rational number")
        return None


def _path_text(path: Path) -> str:
    return " -> ".join(path.nodes)
