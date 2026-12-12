"""cutproof command line."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from fractions import Fraction
from pathlib import Path

from . import __version__
from .certify import OUTPUT_SCHEMA_VERSION, verify_plan
from .controls import build_control_index
from .feed import (
    Feed,
    FeedError,
    default_starts,
    default_targets,
    load_feed,
    loads_feed,
    parse_feed,
)
from .graph import build_graph
from .paths import enumerate_paths
from .report import (
    analyze_payload,
    plan_payload,
    render_analyze,
    render_controls,
    render_solve,
    render_verify,
    sarif_from_run,
    sarif_from_verify,
    verify_payload,
)
from .rules import (
    SEVERITY_RANK,
    catalogue_payload,
    explain_payload,
    find_rule,
    render_catalogue,
    render_explain,
    render_markdown,
    rule_ids,
    sarif_findings_at_or_above,
    verify_findings_at_or_above,
)

MAX_PLAN_BYTES = 8 * 1024 * 1024


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cutproof",
        description=(
            "Exact minimum-cost attack-path cuts: enumerate paths, choose controls, "
            "prove the result."
        ),
    )
    parser.add_argument("--version", action="version", version=f"cutproof {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="Path and control inventory")
    analyze.add_argument("feed", help="posture + controls JSON")
    _add_path_options(analyze)
    _add_exclude_option(analyze)
    analyze.add_argument("--json", action="store_true", help="Print JSON")

    validate = sub.add_parser("validate", help="Validate an inventory against its JSON Schema")
    validate.add_argument("feed", help="posture + controls JSON")
    validate.add_argument("--json", action="store_true", help="Print errors as JSON")

    solve = sub.add_parser("solve", help="Minimum-cost cut with a certificate")
    solve.add_argument("feed", help="posture + controls JSON")
    _add_path_options(solve)
    _add_exclude_option(solve)
    solve.add_argument(
        "--require",
        action="append",
        default=[],
        metavar="ID",
        help="Keep this control in the solution even if it is not the cheapest (repeatable)",
    )
    solve.add_argument("--budget-nodes", type=int, default=200_000)
    solve.add_argument("--time-limit", type=float, default=10.0)
    solve.add_argument(
        "--exhaustive",
        action="store_true",
        help="Enumerate up to the hard path cap without a time limit",
    )
    solve.add_argument(
        "--metric",
        choices=("cost", "risk"),
        default="cost",
        help="Minimise control cost, or control cost plus accepted expected path risk",
    )
    solve.add_argument(
        "--uncertainty",
        type=float,
        default=None,
        help="Recompute plan with ±U risk perturbation (e.g. 0.10 or 0.25). Requires --metric risk.",
    )
    solve.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for the Monte Carlo risk interval (default 42).",
    )
    solve.add_argument(
        "--samples",
        type=int,
        default=10000,
        help="Monte Carlo sample count for the risk interval (default 10000).",
    )
    solve.add_argument("--json", action="store_true", help="Print the plan as JSON")
    solve.add_argument(
        "--format", choices=("json", "text", "sarif"), default="text", help="Output format"
    )
    solve.add_argument(
        "--witness",
        action="store_true",
        help="Print the control that covers each path",
    )
    solve.add_argument(
        "--explain",
        action="store_true",
        help="Explain what each selected control closes and what reopens if removed",
    )
    solve.add_argument("-o", "--output", metavar="FILE", help="Write the plan JSON to FILE")
    solve.add_argument(
        "--sign-key",
        metavar="FILE",
        help="Sign the plan with this ed25519 private key (PEM or raw 32 bytes)",
    )
    solve.add_argument(
        "--allow-residual",
        action="store_true",
        help="Exit 0 when the cut is optimal but blind paths remain (not a capped scope)",
    )
    solve.add_argument(
        "--require-optimal",
        action="store_true",
        help="Exit 1 unless the certificate is proven optimal (optimal: true)",
    )
    solve.add_argument(
        "--fail-on",
        choices=("blind", "never", "low", "medium", "high", "critical"),
        default="blind",
        metavar="LEVEL",
        help=(
            "Exit policy: 'blind' (default) exits 1 when blind paths remain; "
            "'never' exits 0 when the analysis completed, even with blind paths; "
            "low/medium/high/critical exit 1 only when the SARIF has a result of "
            "that severity or higher (error=high, warning=medium, note=low)"
        ),
    )
    solve.add_argument(
        "--baseline",
        metavar="FILE",
        help=(
            "Previous plan JSON; exit 1 when the cut cost or the blind-path count "
            "is worse than in that plan"
        ),
    )
    solve.add_argument(
        "--plan-out",
        metavar="FILE",
        help="Also write the plan JSON to FILE (useful with --baseline)",
    )

    verify = sub.add_parser("verify", help="Recheck a saved plan from scratch")
    verify.add_argument("feed", help="posture + controls JSON")
    verify.add_argument("plan", help="plan JSON produced by solve -o")
    verify.add_argument("--json", action="store_true")
    verify.add_argument("--format", choices=("text", "json", "sarif"), default="text")
    verify.add_argument(
        "--allow-unconfirmed",
        action="store_true",
        help="Do not fail when optimality cannot be re-confirmed within the budget",
    )
    verify.add_argument(
        "--no-budget",
        action="store_true",
        help="Remove the node budget from independent verification",
    )
    verify.add_argument(
        "--pubkey",
        metavar="FILE",
        help="Optional ed25519 public key to verify a signed plan",
    )
    verify.add_argument(
        "--fail-on-verify",
        action="store_true",
        help="Exit 1 if verification has any problem or warning (strict CI mode)",
    )
    verify.add_argument(
        "--fail-on",
        choices=("low", "medium", "high", "critical"),
        default=None,
        metavar="LEVEL",
        help=(
            "Exit 1 only when a finding has this severity or a higher one; "
            "without it, a failed verification exits 1"
        ),
    )

    report = sub.add_parser("report", help="Render a saved plan as a report")
    report.add_argument("paths", nargs="*", help="plan.json, or feed.json plan.json")
    report.add_argument("--feed", metavar="FILE", help="Optional feed JSON for the verify command")
    report.add_argument("--format", choices=("text", "html", "json", "md"), default="html")
    report.add_argument(
        "--theme",
        choices=("light", "dark"),
        default="light",
        help="Colour theme for the HTML report (default: light)",
    )
    report.add_argument("-o", "--output", metavar="FILE", help="Write the report to FILE")

    keygen = sub.add_parser("keygen", help="Generate an ed25519 key pair")
    keygen.add_argument("--out", required=True, help="Output directory or base path")
    keygen.add_argument("--name", default="cutproof", help="Key file base name")

    diff = sub.add_parser("diff", help="Compare two inventories or two plan JSON files")
    diff.add_argument("plan_a", help="first inventory or plan JSON")
    diff.add_argument("plan_b", help="second inventory or plan JSON")
    diff.add_argument(
        "--format",
        choices=("text", "json", "md", "markdown"),
        default="text",
        help="Output format (md and markdown are the same)",
    )
    diff.add_argument("--out", metavar="FILE", help="Write the diff to FILE instead of stdout")
    diff.add_argument(
        "--fail-on",
        choices=("new", "regression"),
        default=None,
        help="Exit non-zero on new or worsened findings",
    )
    diff.add_argument(
        "--risk-delta",
        type=float,
        default=0.0,
        help="Only count risk change when |delta| > N",
    )

    controls = sub.add_parser("controls", help="List controls and what they remove")
    controls.add_argument("feed", help="posture + controls JSON")

    rules = sub.add_parser("rules", help="List the finding rules cutproof can report")
    rules.add_argument("--format", choices=("text", "json", "markdown"), default="text")

    explain = sub.add_parser("explain", help="Show one finding rule: reason, fix and two examples")
    explain.add_argument("--rule", required=True, metavar="ID", help="rule id to describe")
    explain.add_argument("--json", action="store_true", help="Print the same sheet as JSON")

    return parser


def _add_path_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--starts",
        action="append",
        default=[],
        metavar="ID",
        help="Start node (repeatable)",
    )
    parser.add_argument(
        "--targets",
        action="append",
        default=[],
        metavar="ID",
        help="Target node (repeatable)",
    )
    parser.add_argument("--max-paths", type=int, default=2000)
    parser.add_argument("--max-depth", type=int, default=12)


def _add_exclude_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="ID",
        help="Remove this control from the available catalog (repeatable)",
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "analyze":
            return _cmd_analyze(args)
        if args.command == "validate":
            return _cmd_validate(args)
        if args.command == "solve":
            return _cmd_solve(args)
        if args.command == "verify":
            return _cmd_verify(args)
        if args.command == "keygen":
            return _cmd_keygen(args)
        if args.command == "diff":
            return _cmd_diff(args)
        if args.command == "report":
            return _cmd_report(args)
        if args.command == "controls":
            return _cmd_controls(args)
        if args.command == "rules":
            return _cmd_rules(args)
        if args.command == "explain":
            return _cmd_explain(args)
    except FeedError as exc:
        print(f"cutproof: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:  # pragma: no cover
        print(f"cutproof: {exc}", file=sys.stderr)
        return 2

    parser.error("unknown command")  # pragma: no cover
    return 2


def _resolve_scope(feed: Feed, args: argparse.Namespace) -> tuple[list[str], list[str]]:
    starts = args.starts or feed.starts or default_starts(feed)
    targets = args.targets or feed.targets or default_targets(feed)
    if not starts:
        raise ValueError("no starts: pass --starts or add accounts to the feed")
    if not targets:
        raise ValueError(
            "no targets: pass --targets or mark high-privilege groups/sensitive shares"
        )
    return starts, targets


def _catalog(feed: Feed, exclude: list[str]) -> tuple:
    excluded = set(dict.fromkeys(exclude))
    known = {control.id: control for control in feed.controls}
    for control_id in excluded:
        control = known.get(control_id)
        if control is None:
            raise ValueError(f"unknown control: {control_id!r}")
        if not control.enabled:
            raise ValueError(f"control is disabled: {control_id!r}")
    return tuple(
        control for control in feed.controls if control.enabled and control.id not in excluded
    )


def _plan_cost(plan: dict) -> Fraction | None:
    try:
        return Fraction(str(plan.get("total_cost")))
    except (TypeError, ValueError, ArithmeticError):
        return None


def _plan_blind(plan: dict) -> int | None:
    paths = plan.get("paths")
    if isinstance(paths, dict) and isinstance(paths.get("blind"), int):
        return paths["blind"]
    total = plan.get("blind_spots_total")
    if isinstance(total, int):
        return total
    spots = plan.get("blind_spots")
    if isinstance(spots, list):
        return len(spots)
    return None


def _regressions(baseline: dict, plan: dict) -> list[str]:
    reasons: list[str] = []
    before = _plan_cost(baseline)
    after = _plan_cost(plan)
    if before is not None and after is not None and after > before:
        reasons.append(f"cut cost {before} -> {after}")
    blind_before = _plan_blind(baseline)
    blind_after = _plan_blind(plan)
    if blind_before is not None and blind_after is not None and blind_after > blind_before:
        reasons.append(f"blind paths {blind_before} -> {blind_after}")
    return reasons


def _cmd_validate(args: argparse.Namespace) -> int:
    from .validator import validate_inventory

    try:
        text = Path(args.feed).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cutproof: cannot read {args.feed}: {exc}", file=sys.stderr)
        return 2
    data = loads_feed(text, args.feed)

    errors = validate_inventory(data)
    if not errors:
        try:
            parse_feed(data, args.feed)
        except FeedError as exc:
            message = str(exc).strip()
            path = "<feed>"
            if message.startswith("["):
                _head, _, rest = message.partition("]")
                body = rest.strip()
                path = body.split(":", 1)[0].strip() or "<feed>"
                message = body.split(":", 1)[1].strip() if ":" in body else body
            errors.append({"path": path, "message": message})

    if errors:
        if getattr(args, "json", False):
            json.dump({"valid": False, "errors": errors}, sys.stdout, indent=2)
            sys.stdout.write("\n")
        else:
            print(f"cutproof: invalid inventory: {args.feed}", file=sys.stderr)
            for error in errors:
                print(f"  {error['path']}: {error['message']}", file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        json.dump({"valid": True, "errors": []}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"valid: {args.feed}")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    feed = load_feed(args.feed)
    starts, targets = _resolve_scope(feed, args)
    graph = build_graph(feed)
    pathset = enumerate_paths(
        graph, starts, targets, max_paths=args.max_paths, max_depth=args.max_depth
    )
    excluded = tuple(dict.fromkeys(args.exclude))
    controls = _catalog(feed, list(excluded))
    index = build_control_index(graph, controls)
    settings = {
        "starts": sorted(starts),
        "targets": sorted(targets),
        "max_paths": args.max_paths,
        "max_depth": args.max_depth,
        "exclude": sorted(excluded),
    }
    if args.json:
        json.dump(
            analyze_payload(feed, graph, pathset, controls, index, settings),
            sys.stdout,
            indent=2,
            ensure_ascii=False,
        )
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_analyze(feed, graph, pathset, controls, index, excluded=excluded))
    return 0


def _cmd_solve(args: argparse.Namespace) -> int:
    from .solver import solve_feed

    feed = load_feed(args.feed)
    starts, targets = _resolve_scope(feed, args)
    max_paths = args.max_paths
    time_limit = args.time_limit
    if getattr(args, "exhaustive", False):
        from .paths import MAX_PATHS_LIMIT

        max_paths = MAX_PATHS_LIMIT
        time_limit = None
    run = solve_feed(
        feed,
        starts,
        targets,
        max_paths=max_paths,
        max_depth=args.max_depth,
        budget_nodes=args.budget_nodes,
        time_limit=time_limit,
        exclude=args.exclude,
        require=args.require,
        metric=args.metric,
        uncertainty=args.uncertainty,
        seed=args.seed,
        samples=args.samples,
    )
    payload = plan_payload(run)

    sign_key = getattr(args, "sign_key", None)
    if sign_key:
        try:
            import base64

            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError:
            print(
                "cutproof: signing requires the optional dependency 'cryptography' (pip install cutproof[sign])",
                file=sys.stderr,
            )
            return 2

        try:
            with open(sign_key, "rb") as handle:
                key_bytes = handle.read()
            if len(key_bytes) == 32:
                private_key: Ed25519PrivateKey = Ed25519PrivateKey.from_private_bytes(key_bytes)
            else:
                from cryptography.hazmat.primitives.serialization import load_pem_private_key

                loaded = load_pem_private_key(key_bytes, password=None)
                if not isinstance(loaded, Ed25519PrivateKey):
                    raise ValueError("sign key must be an ed25519 private key")
                private_key = loaded
            # Sign the plan hash (the plan hash covers the body without plan_sha256/signature).
            message = payload["plan_sha256"].encode("ascii")
            signature = private_key.sign(message)
            payload["signature"] = base64.b64encode(signature).decode()
        except (ValueError, OSError) as exc:
            print(f"cutproof: cannot sign plan: {exc}", file=sys.stderr)
            return 2

    plan_out = getattr(args, "plan_out", None)
    if plan_out:
        Path(plan_out).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    baseline_path = getattr(args, "baseline", None)
    regressions: list[str] = []
    if baseline_path:
        try:
            baseline = loads_feed(Path(baseline_path).read_text(encoding="utf-8"), baseline_path)
        except (FeedError, OSError) as exc:
            print(f"cutproof: cannot read baseline {baseline_path}: {exc}", file=sys.stderr)
            return 2
        if not isinstance(baseline, dict) or "total_cost" not in baseline:
            print(f"cutproof: baseline is not a plan JSON: {baseline_path}", file=sys.stderr)
            return 2
        regressions = _regressions(baseline, payload)

    fmt = getattr(args, "format", "text")
    if args.json:
        fmt = "json"
    if fmt == "sarif":
        content = json.dumps(sarif_from_run(run), indent=2, ensure_ascii=False) + "\n"
    else:
        content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    if fmt == "sarif":
        json.dump(sarif_from_run(run), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    elif fmt == "json":
        json.dump(payload, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(
            render_solve(
                run, show_witness=args.witness, show_explain=getattr(args, "explain", False)
            )
        )
    fail_on = getattr(args, "fail_on", "blind")
    if fail_on in SEVERITY_RANK:
        sarif = sarif_from_run(run)
        findings = sarif["runs"][0]["results"]
        return 1 if sarif_findings_at_or_above(findings, fail_on) else 0
    if run.scope_incomplete:
        return 1
    if getattr(args, "require_optimal", False) and not run.result.optimal:
        return 1
    if regressions:
        print(
            f"cutproof: regression against baseline {baseline_path}: " + "; ".join(regressions),
            file=sys.stderr,
        )
        return 1
    if fail_on == "never":
        return 0
    if args.allow_residual:
        return 0 if run.result.optimal else 1
    return 0 if run.scope_complete else 1


def _cmd_verify(args: argparse.Namespace) -> int:
    feed = load_feed(args.feed)
    plan_file = Path(args.plan)
    try:
        stat_result = os.lstat(plan_file)
    except OSError as exc:
        print(f"cutproof: [PLAN_IO] cannot read {plan_file}: {exc}", file=sys.stderr)
        return 2
    if not stat.S_ISREG(stat_result.st_mode):
        print("cutproof: [PLAN_FILE] plan is not a regular file", file=sys.stderr)
        return 2
    size = stat_result.st_size
    if size > MAX_PLAN_BYTES:
        print(
            f"cutproof: plan is {size} bytes; the limit is {MAX_PLAN_BYTES}",
            file=sys.stderr,
        )
        return 2
    text = plan_file.read_text(encoding="utf-8")
    if not text.strip():
        print(
            f"cutproof: [PLAN_MANIFEST] {args.plan} is empty; "
            "write the plan with `cutproof solve -o plan.json`",
            file=sys.stderr,
        )
        return 2
    try:
        plan = loads_feed(text, args.plan)
    except FeedError as exc:
        print(f"cutproof: [PLAN_JSON] {exc}", file=sys.stderr)
        return 2
    manifest_error = plan_manifest_error(plan)
    if manifest_error:
        print(f"cutproof: [PLAN_MANIFEST] {manifest_error}", file=sys.stderr)
        return 2

    budget = None if args.no_budget else 200_000
    report = verify_plan(
        feed,
        plan,
        allow_unconfirmed=args.allow_unconfirmed,
        budget_nodes=budget,
        pubkey_path=getattr(args, "pubkey", None),
    )
    fmt = getattr(args, "format", "text")
    if args.json:
        fmt = "json"
    if fmt == "sarif":
        json.dump(
            sarif_from_verify(report, args.plan, args.feed),
            sys.stdout,
            indent=2,
            ensure_ascii=False,
        )
        sys.stdout.write("\n")
    elif fmt == "json":
        json.dump(verify_payload(report, args.plan), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_verify(report, args.plan))
    pubkey = getattr(args, "pubkey", None)
    if pubkey:
        if report.signature_state == "missing":
            return 2
        if report.signature_state == "invalid":
            return 3
    threshold = getattr(args, "fail_on", None)
    if threshold:
        if verify_findings_at_or_above(bool(report.problems), bool(report.warnings), threshold):
            return 1
        return 0
    if getattr(args, "fail_on_verify", False) and (report.problems or report.warnings):
        return 1
    return 0 if report.ok else 1


def plan_manifest_error(plan: object) -> str | None:
    """Why this plan cannot be read as a manifest, or None.

    Runs before verify so a broken or foreign manifest exits 2 with a message
    that says what to do, not with a half-empty verification report.
    """
    if not isinstance(plan, dict):
        return f"plan must be a JSON object, got {type(plan).__name__}"
    if not plan:
        return "plan is empty; write it with `cutproof solve -o plan.json`"
    version = plan.get("schema_version")
    if version is None:
        return "plan has no schema_version; write it with `cutproof solve -o plan.json`"
    if not isinstance(version, str) or version.count(".") != 1:
        return f"plan schema_version {version!r} is not a MAJOR.MINOR string"
    major, minor = version.split(".")
    wanted = OUTPUT_SCHEMA_VERSION.split(".")
    if major != wanted[0]:
        return (
            f"plan schema_version {version} is major {major}; "
            f"this cutproof reads major {wanted[0]} "
            f"({OUTPUT_SCHEMA_VERSION}). Write the plan again with `cutproof solve`."
        )
    if not minor.isdigit():
        return f"plan schema_version {version!r} is not a MAJOR.MINOR string"
    return None


def _cmd_rules(args: argparse.Namespace) -> int:
    fmt = getattr(args, "format", "text")
    if fmt == "json":
        json.dump(catalogue_payload(), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    if fmt == "markdown":
        sys.stdout.write(render_markdown())
        return 0
    sys.stdout.write(render_catalogue())
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    rule = find_rule(args.rule)
    if rule is None:
        print(
            f"cutproof: [RULE_ID] unknown rule {args.rule!r}; known rules: {', '.join(rule_ids())}",
            file=sys.stderr,
        )
        return 2
    if args.json:
        json.dump(explain_payload(rule), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    sys.stdout.write(render_explain(rule))
    return 0


def _cmd_keygen(args: argparse.Namespace) -> int:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    except ImportError:  # pragma: no cover
        print("cryptography not installed", file=sys.stderr)
        return 2
    import os
    from pathlib import Path as _P

    out = _P(args.out)
    if out.is_dir() or str(out).endswith(os.sep) or not out.suffix:
        out.mkdir(parents=True, exist_ok=True)
        priv_path = out / f"{args.name}.key"
        pub_path = out / f"{args.name}.pub"
    else:
        priv_path = out
        pub_path = out.with_suffix(".pub")

    key = Ed25519PrivateKey.generate()
    priv_bytes = key.private_bytes_raw()
    pub_bytes = key.public_key().public_bytes_raw()

    priv_path.write_bytes(priv_bytes)
    pub_path.write_bytes(pub_bytes)
    try:
        os.chmod(priv_path, 0o600)
        os.chmod(pub_path, 0o644)
    except OSError:  # pragma: no cover
        pass

    print(f"private key: {priv_path}")
    print(f"public key : {pub_path}")
    print("use: solve --sign-key", priv_path, "  /  verify --pubkey", pub_path)
    return 0


def _is_inventory(data: object) -> bool:
    return isinstance(data, dict) and ("accounts" in data or "controls" in data)


def _write_output(text: str, out: str | None) -> None:
    """Write the rendered diff to FILE when given, else to stdout."""
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _inventory_diff(
    old_path: str,
    new_path: str,
    old_data: dict,
    new_data: dict,
    fmt: str,
    out: str | None = None,
) -> int:
    from .feed import parse_feed
    from .solver import solve_feed

    old_feed = parse_feed(old_data, old_path)
    new_feed = parse_feed(new_data, new_path)

    old_controls = {c["id"]: c for c in (old_data.get("controls") or []) if isinstance(c, dict)}
    new_controls = {c["id"]: c for c in (new_data.get("controls") or []) if isinstance(c, dict)}
    added = sorted(set(new_controls) - set(old_controls))
    removed = sorted(set(old_controls) - set(new_controls))
    cost_changed = []
    for cid in sorted(set(old_controls) & set(new_controls)):
        if old_controls[cid].get("cost") != new_controls[cid].get("cost"):
            cost_changed.append(
                {
                    "id": cid,
                    "before": old_controls[cid].get("cost"),
                    "after": new_controls[cid].get("cost"),
                }
            )

    added_detail = {cid: new_controls[cid].get("cost") for cid in added}
    removed_detail = {cid: old_controls[cid].get("cost") for cid in removed}

    # solve both
    try:
        old_run = solve_feed(old_feed, metric="cost")
        new_run = solve_feed(new_feed, metric="cost")
    except (OSError, ValueError) as exc:  # pragma: no cover
        print(f"cutproof: {exc}", file=sys.stderr)
        return 2

    def path_keys(run):
        return {tuple(p.nodes) for p in run.paths.paths}

    old_keys = path_keys(old_run)
    new_keys = path_keys(new_run)
    opened = sorted(new_keys - old_keys)
    closed = sorted(old_keys - new_keys)

    def cost_val(run):
        try:
            return float(run.total_cost)
        except (TypeError, ValueError):
            return run.total_cost

    cost_before = cost_val(old_run)
    cost_after = cost_val(new_run)
    try:
        cost_delta = cost_after - cost_before
    except TypeError:
        cost_delta = None

    payload = {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "old": old_path,
        "new": new_path,
        "controls_added": added,
        "controls_removed": removed,
        "controls_cost_changed": cost_changed,
        "controls_added_detail": added_detail,
        "controls_removed_detail": removed_detail,
        "cost_before": cost_before,
        "cost_after": cost_after,
        "cost_delta": cost_delta,
        "optimal_before": old_run.result.optimal,
        "optimal_after": new_run.result.optimal,
        "paths_before": len(old_run.paths.paths),
        "paths_after": len(new_run.paths.paths),
        "opened_paths": [list(p) for p in opened],
        "closed_paths": [list(p) for p in closed],
        "cuts_before": sorted(c.id for c in old_run.selected),
        "cuts_after": sorted(c.id for c in new_run.selected),
    }

    if fmt == "json":
        import json as _j

        text = _j.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    elif fmt in ("md", "markdown"):
        from .report import render_inventory_diff_md

        text = render_inventory_diff_md(payload)
    else:
        lines = [
            "CUTPROOF — diff (inventories)",
            "=" * 78,
            f"old      : {old_path}",
            f"new      : {new_path}",
            f"controls added   : {len(added)} " + ", ".join(added),
            f"controls removed : {len(removed)} " + ", ".join(removed),
            f"controls cost changed : {len(cost_changed)}",
        ]
        for row in cost_changed:
            lines.append(f"  ~ {row['id']}: {row['before']} -> {row['after']}")
        lines.append(f"cost before : {cost_before}")
        lines.append(f"cost after  : {cost_after}")
        if cost_delta is not None:
            lines.append(f"cost delta  : {cost_delta:+.6g}")
        lines.append(f"optimal before : {old_run.result.optimal}")
        lines.append(f"optimal after  : {new_run.result.optimal}")
        lines.append(f"routes before  : {len(old_run.paths.paths)}")
        lines.append(f"routes after   : {len(new_run.paths.paths)}")
        lines.append(f"routes opened  : {len(opened)}")
        for p in opened[:10]:
            lines.append("  + " + " -> ".join(p))
        lines.append(f"routes closed  : {len(closed)}")
        for p in closed[:10]:
            lines.append("  - " + " -> ".join(p))
        lines.append("cuts before : " + ", ".join(payload["cuts_before"]))
        lines.append("cuts after  : " + ", ".join(payload["cuts_after"]))
        text = "\n".join(lines) + "\n"
    _write_output(text, out)
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    import json as _json

    a = _json.loads(Path(args.plan_a).read_text(encoding="utf-8"))
    b = _json.loads(Path(args.plan_b).read_text(encoding="utf-8"))
    threshold = float(getattr(args, "risk_delta", 0.0) or 0.0)

    if _is_inventory(a) and _is_inventory(b):
        return _inventory_diff(
            args.plan_a,
            args.plan_b,
            a,
            b,
            getattr(args, "format", "text"),
            getattr(args, "out", None),
        )

    def findings(plan):
        out = {}
        for row in plan.get("accepted", []) or []:
            key = tuple(row.get("path", []))
            target = key[-1] if key else ""
            out[key] = {"risk": row.get("risk"), "kind": "accepted", "target": target}
        for row in plan.get("blind", []) or []:
            key = tuple(row.get("path", []))
            target = key[-1] if key else ""
            out[key] = {"risk": "blind", "kind": "blind", "target": target}
        return out

    def by_type(items):
        counts: dict[str, int] = {}
        for item in items:
            t = item.get("target", "")
            counts[t] = counts.get(t, 0) + 1
        return dict(sorted(counts.items()))

    fa = findings(a)
    fb = findings(b)

    sa = {
        str(row.get("id"))
        for row in (a.get("selected") or [])
        if isinstance(row, dict) and row.get("id") is not None
    }
    sb = {
        str(row.get("id"))
        for row in (b.get("selected") or [])
        if isinstance(row, dict) and row.get("id") is not None
    }
    cuts_added = sorted(sb - sa)
    cuts_removed = sorted(sa - sb)
    cost_a = a.get("total_cost")
    cost_b = b.get("total_cost")
    try:
        from fractions import Fraction

        cost_change = float(Fraction(str(cost_b)) - Fraction(str(cost_a)))
    except (TypeError, ValueError, ZeroDivisionError, ArithmeticError):
        cost_change = None

    new_keys = sorted(k for k in fb if k not in fa)
    resolved_keys = sorted(k for k in fa if k not in fb)
    changed = []
    worsened = []
    for k in sorted(fa.keys()):
        if k not in fb:
            continue
        o = fa[k]["risk"]
        n = fb[k]["risk"]
        if o == n:
            continue
        try:
            from fractions import Fraction

            delta = float(Fraction(str(n)) - Fraction(str(o)))
        except (TypeError, ValueError, ZeroDivisionError, ArithmeticError):
            delta = None
        if delta is not None and abs(delta) <= threshold:
            continue
        row = {
            "path": list(k),
            "from": o,
            "to": n,
            "target": fa[k]["target"],
            "kind": fa[k]["kind"],
        }
        if delta is not None:
            row["delta"] = round(delta, 6)
        changed.append(row)
        if (
            delta is not None
            and delta > 0
            or delta is None
            and str(n) == "blind"
            and str(o) != "blind"
        ):
            worsened.append(row)

    new_rows = [
        {"path": list(k), "target": fb[k]["target"], "kind": fb[k]["kind"], "risk": fb[k]["risk"]}
        for k in new_keys
    ]
    resolved_rows = [
        {"path": list(k), "target": fa[k]["target"], "kind": fa[k]["kind"], "risk": fa[k]["risk"]}
        for k in resolved_keys
    ]

    by_type_payload: dict[str, dict[str, int]] = {
        "new": by_type(new_rows),
        "resolved": by_type(resolved_rows),
    }
    payload: dict[str, object] = {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "new": new_rows,
        "resolved": resolved_rows,
        "changed": changed,
        "by_type": by_type_payload,
        "risk_delta_threshold": threshold,
        "cuts_added": cuts_added,
        "cuts_removed": cuts_removed,
        "cost_change": cost_change,
        "total_cost_a": cost_a,
        "total_cost_b": cost_b,
    }

    fmt = getattr(args, "format", "text")
    lines: list[str] = []
    if fmt == "json":
        import json as _j

        text = _j.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    elif fmt in ("md", "markdown"):
        lines = [
            "# cutproof diff (plans)",
            "",
            f"- New: {len(new_rows)}",
            f"- Resolved: {len(resolved_rows)}",
            f"- Changed: {len(changed)} (threshold {threshold})",
            f"- Cost change: {cost_change if cost_change is not None else 'unknown'} (a={cost_a} b={cost_b})",
            "",
            "## Routes",
            "",
            "| Change | Target | Route | Detail |",
            "|---|---|---|---|",
        ]
        for row in new_rows:
            lines.append(
                f"| new | {row['target']} | {' -> '.join(row['path'])} | risk={row['risk']} |"
            )
        for row in resolved_rows:
            lines.append(
                f"| resolved | {row['target']} | {' -> '.join(row['path'])} | risk={row['risk']} |"
            )
        for row in changed:
            d = row.get("delta")
            suf = f" ({d:+.2f})" if isinstance(d, (int, float)) else ""
            lines.append(
                f"| changed | {row['target']} | {' -> '.join(row['path'])} | {row['from']} -> {row['to']}{suf} |"
            )
        if not (new_rows or resolved_rows or changed):
            lines.append("| (none) | | | |")
        added_text = ", ".join(str(x) for x in cuts_added) or "none"
        removed_text = ", ".join(str(x) for x in cuts_removed) or "none"
        lines += [
            "",
            "## Cuts",
            "",
            f"- Added: {added_text}",
            f"- Removed: {removed_text}",
            "",
        ]
        text = "\n".join(lines) + "\n"
    else:
        lines = [
            "CUTPROOF — diff",
            "=" * 78,
            f"new      : {len(new_rows)}",
        ]
        for row in new_rows:
            lines.append(f"  + [{row['target']}] " + " -> ".join(row["path"]))
        lines.append(f"resolved : {len(resolved_rows)}")
        for row in resolved_rows:
            lines.append(f"  - [{row['target']}] " + " -> ".join(row["path"]))
        lines.append(f"changed  : {len(changed)} (threshold {threshold})")
        for row in changed:
            d = row.get("delta")
            suf = f" ({d:+.2f})" if isinstance(d, (int, float)) else ""
            lines.append(
                f"  ~ [{row['target']}] {' -> '.join(row['path'])}: {row['from']} -> {row['to']}{suf}"
            )
        lines.append(
            "by type (new):      "
            + (", ".join(f"{k}={v}" for k, v in by_type_payload["new"].items()) or "none")
        )
        lines.append(
            "by type (resolved): "
            + (", ".join(f"{k}={v}" for k, v in by_type_payload["resolved"].items()) or "none")
        )
        lines.append(f"cuts added   : {len(cuts_added)} " + ", ".join(str(x) for x in cuts_added))
        lines.append(
            f"cuts removed : {len(cuts_removed)} " + ", ".join(str(x) for x in cuts_removed)
        )
        if cost_change is not None:
            lines.append(f"cost change  : {cost_change:+.6g} (a={cost_a} b={cost_b})")
        else:
            lines.append(f"cost change  : unknown (a={cost_a} b={cost_b})")
        text = "\n".join(lines) + "\n"

    _write_output(text, getattr(args, "out", None))

    fail_on = getattr(args, "fail_on", None)
    if fail_on == "new" and new_rows:
        return 1
    if fail_on == "regression" and (new_rows or worsened):
        return 1
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    # Accept: report plan.json  OR  report feed.json plan.json  (second form gives feed name)
    paths = list(getattr(args, "paths", []) or [])
    if len(paths) == 1:
        plan_path = Path(paths[0])
        feed_hint = getattr(args, "feed", None) or "feed.json"
    elif len(paths) == 2:
        feed_hint = paths[0]
        plan_path = Path(paths[1])
    else:
        print("cutproof report: give plan.json (or feed.json plan.json)", file=sys.stderr)
        return 2
    try:
        plan = loads_feed(plan_path.read_text(encoding="utf-8"), str(plan_path))
    except (FeedError, OSError) as exc:
        print(f"cutproof: cannot read plan: {exc}", file=sys.stderr)
        return 2
    from .report import render_plan_html, render_solve_from_plan

    fmt = getattr(args, "format", "html")
    if fmt == "json":
        content = json.dumps(plan, indent=2, ensure_ascii=False) + "\n"
    elif fmt == "html":
        content = render_plan_html(
            plan,
            feed_hint=feed_hint,
            plan_hint=str(plan_path),
            theme=getattr(args, "theme", "light"),
        )
    elif fmt == "md":
        from .report import render_plan_md

        content = render_plan_md(plan, feed_hint=feed_hint, plan_hint=str(plan_path))
    else:
        content = render_solve_from_plan(plan)
    out = getattr(args, "output", None)
    if out:
        Path(out).write_text(content, encoding="utf-8")
    else:
        sys.stdout.write(content)
    return 0


def _cmd_controls(args: argparse.Namespace) -> int:
    feed = load_feed(args.feed)
    graph = build_graph(feed)
    controls = tuple(control for control in feed.controls if control.enabled)
    index = build_control_index(graph, controls)
    sys.stdout.write(render_controls(controls, index))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
