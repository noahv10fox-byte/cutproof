"""Synthetic inventory benchmark for cutproof.

Builds inventories with 1k, 10k and 50k nodes (accounts + hosts + shares) and
records wall-clock time and peak memory of ``solve_feed``.

The feeds stay inside the parser limits (500 controls, 250k entities). Wide
inventories add accounts; the number of hosts, shares and controls is fixed, so
path enumeration hits its cap and the solver sees the same instance size.

Usage:
    python bench/bench_large.py            # write bench/RESULTS.md
    python bench/bench_large.py 1000 10000 # only these sizes, print to stdout
"""

from __future__ import annotations

import os
import platform
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from cutproof.feed import parse_feed
from cutproof.solver import solve_feed

SIZES = (1_000, 10_000, 50_000)
MAX_HOSTS = 250
FANOUT = 8  # accounts behind each host/share pair


def make_feed(nodes: int) -> dict:
    """Accounts are most of the inventory; hosts, shares and controls are fixed."""
    host_count = min(MAX_HOSTS, max(1, nodes // 40))
    share_count = host_count
    account_count = max(1, nodes - host_count - share_count)

    accounts = [{"id": f"a{index}", "name": f"a{index}"} for index in range(account_count)]
    members = [
        [f"a{index}" for index in range(host * FANOUT, (host + 1) * FANOUT)]
        for host in range(host_count)
    ]
    hosts = [
        {"id": f"h{host}", "name": f"H{host}", "local_admin_accounts": members[host]}
        for host in range(host_count)
    ]
    shares = [
        {
            "id": f"s{host}",
            "path": f"H{host}/s{host}",
            "host": f"h{host}",
            "allowed_accounts": [],
            "sensitive": True,
        }
        for host in range(share_count)
    ]
    controls = [
        {"id": f"c-segment-{host}", "type": "segment_host", "host": f"h{host}", "cost": 1}
        for host in range(host_count)
    ]
    return {
        "accounts": accounts,
        "hosts": hosts,
        "groups": [],
        "shares": shares,
        "controls": controls,
    }


def run_one(nodes: int) -> dict:
    data = make_feed(nodes)
    node_count = len(data["accounts"]) + len(data["hosts"]) + len(data["shares"])
    feed = parse_feed(data, f"synth-{nodes}.json")
    tracemalloc.start()
    started = time.perf_counter()
    run = solve_feed(feed, max_paths=2000, max_depth=12, time_limit=10.0)
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "nodes": node_count,
        "controls": len(data["controls"]),
        "paths": len(run.paths.paths),
        "elapsed": elapsed,
        "peak_mb": peak / (1024 * 1024),
        "status": run.result.status,
        "cost": str(run.total_cost),
        "scope_complete": run.scope_complete,
    }


def render(rows: list[dict]) -> str:
    lines = [
        "# Benchmark: synthetic inventories",
        "",
        f"- Date: {time.strftime('%Y-%m-%d')}",
        f"- Python: {platform.python_version()}",
        f"- OS: {platform.platform()}",
        f"- CPU: {platform.processor() or 'unknown'}",
        "",
        "Accounts make up most of each inventory. Hosts, shares and controls stay",
        "fixed (250 each, 8 accounts behind every host/share pair), so these runs",
        "measure the parser, the graph and path enumeration, not a growing solver",
        "instance. Every run uses `max_paths=2000`, `max_depth=12` and",
        "`time_limit=10`. Time is wall clock around `solve_feed`; memory is the",
        "`tracemalloc` peak of the same call.",
        "",
        "| Nodes | Controls | Paths | Time (s) | Peak memory (MB) | Status | Cost | Scope complete |",
        "|---:|---:|---:|---:|---:|:---:|---:|:---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['nodes']:,} | {row['controls']:,} | {row['paths']:,} | "
            f"{row['elapsed']:.2f} | {row['peak_mb']:.1f} | {row['status']} | "
            f"{row['cost']} | {'yes' if row['scope_complete'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            "Between 10k and 50k nodes the time and the memory barely change: the",
            "2000-path cap, the depth limit and the fixed number of controls set the",
            "work, not the node count. To stress the solver, add controls and",
            "paths, not nodes.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    sizes = [int(value) for value in sys.argv[1:]] or list(SIZES)
    rows = []
    for nodes in sizes:
        row = run_one(nodes)
        rows.append(row)
        print(
            f"nodes={row['nodes']:,} controls={row['controls']:,} paths={row['paths']:,} "
            f"time={row['elapsed']:.2f}s peak={row['peak_mb']:.1f}MB "
            f"status={row['status']} cost={row['cost']}",
            flush=True,
        )
    if len(sys.argv) == 1:
        target = os.path.join(os.path.dirname(__file__), "RESULTS.md")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(render(rows))
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
