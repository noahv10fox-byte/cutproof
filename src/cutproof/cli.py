"""cutproof command line."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

from . import __version__
from .certify import verify_plan
from .controls import build_control_index
from .feed import (
    Feed,
    FeedError,
    default_starts,
    default_targets,
    load_feed,
    loads_feed,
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
    verify_payload,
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
    solve.add_argument("--format", choices=("json", "text"), default="text", help="Output format")
    solve.add_argument(
        "--witness",
        action="store_true",
        help="Print the control that covers each path",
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

    verify = sub.add_parser("verify", help="Recheck a saved plan from scratch")
    verify.add_argument("feed", help="posture + controls JSON")
    verify.add_argument("plan", help="plan JSON produced by solve -o")
    verify.add_argument("--json", action="store_true")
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

    controls = sub.add_parser("controls", help="List controls and what they remove")
    controls.add_argument("feed", help="posture + controls JSON")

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
        if args.command == "solve":
            return _cmd_solve(args)
        if args.command == "verify":
            return _cmd_verify(args)
        if args.command == "controls":
            return _cmd_controls(args)
    except FeedError as exc:
        print(f"cutproof: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"cutproof: {exc}", file=sys.stderr)
        return 2

    parser.error("unknown command")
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

    if args.output:
        Path(args.output).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    if args.json or getattr(args, "format", "text") == "json":
        json.dump(payload, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_solve(run, show_witness=args.witness))

    if run.scope_incomplete:
        return 1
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
    try:
        plan = loads_feed(plan_file.read_text(encoding="utf-8"), args.plan)
    except FeedError as exc:
        print(f"cutproof: [PLAN_JSON] {exc}", file=sys.stderr)
        return 2

    budget = None if args.no_budget else 200_000
    report = verify_plan(
        feed,
        plan,
        allow_unconfirmed=args.allow_unconfirmed,
        budget_nodes=budget,
        pubkey_path=getattr(args, "pubkey", None),
    )
    if args.json:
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
        if report.signature_state == "ok":
            return 0 if report.ok else 1
    return 0 if report.ok else 1


def _cmd_controls(args: argparse.Namespace) -> int:
    feed = load_feed(args.feed)
    graph = build_graph(feed)
    controls = tuple(control for control in feed.controls if control.enabled)
    index = build_control_index(graph, controls)
    sys.stdout.write(render_controls(controls, index))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
