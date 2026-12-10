import os
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.feed import parse_feed
from cutproof.solver import solve_feed


def make_feed(n):
    accounts = [{"id": f"a{i}", "name": f"a{i}"} for i in range(n)]
    hosts = [{"id": f"h{i}", "name": f"H{i}"} for i in range(n)]
    groups = []
    shares = []
    for i in range(n):
        shares.append(
            {
                "id": f"s{i}",
                "path": f"H{i}/s{i}",
                "host": f"h{i}",
                "allowed_accounts": [f"a{i}"],
                "sensitive": True,
            }
        )
    controls = [
        {"id": f"c{i}", "type": "disable_account", "account": f"a{i}", "cost": 1} for i in range(n)
    ]
    return {
        "accounts": accounts,
        "hosts": hosts,
        "groups": groups,
        "shares": shares,
        "controls": controls,
    }


def run_one(n):
    feed = parse_feed(make_feed(n), "bench")
    tracemalloc.start()
    t0 = time.perf_counter()
    run = solve_feed(feed)
    dt = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return dt, peak / (1024 * 1024), len(run.paths.paths)


if __name__ == "__main__":
    for n in (10, 100, 333):
        dt, mem, paths = run_one(n)
        print(
            f"triples={n:4d} (nodes~{3 * n:5d})  paths={paths:8d}  time={dt:.4f}s  peak_mem={mem:.2f}MB"
        )
