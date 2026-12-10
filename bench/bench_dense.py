import os
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof.feed import parse_feed
from cutproof.solver import solve_feed


def make_dense(n):
    # n "units": each unit gives 1 account, 1 host, 1 share, 1 group => 4 nodes
    # Cross-links: each account reaches 3 hosts, each host has 2 local admins, each share allowed to group and 1 extra account.
    # Nested groups create cycles in membership? No, cycles are rejected by feed validation. Use a DAG of groups.
    accounts = [{"id": f"a{i}", "name": f"a{i}"} for i in range(n)]
    groups = []
    for i in range(n):
        members = [f"a{i}", f"a{(i + 1) % n}"]
        # nested group to previous (DAG by index, no cycle)
        if i > 0:
            members.append(f"g{i - 1}")
        groups.append({"id": f"g{i}", "name": f"g{i}", "members": members})
    hosts = []
    for i in range(n):
        reachable = [f"a{i}", f"a{(i + 1) % n}", f"a{(i + 2) % n}"]
        admins = [f"a{(i + 1) % n}", f"a{(i + 3) % n}"]
        hosts.append(
            {
                "id": f"h{i}",
                "name": f"H{i}",
                "reachable_accounts": reachable,
                "local_admin_accounts": admins,
            }
        )
    shares = []
    for i in range(n):
        shares.append(
            {
                "id": f"s{i}",
                "path": f"//H{i}/s{i}",
                "host": f"h{i}",
                "allowed_groups": [f"g{i}"],
                "allowed_accounts": [f"a{(i + 2) % n}"],
                "sensitive": True,
            }
        )
    controls = []
    for i in range(n):
        controls.append(
            {"id": f"c-dis-{i}", "type": "disable_account", "account": f"a{i}", "cost": 10}
        )
        if i % 2 == 0:
            controls.append(
                {"id": f"c-seg-{i}", "type": "segment_host", "host": f"h{i}", "cost": 8}
            )
    # cap controls to 500
    controls = controls[:500]
    return {
        "accounts": accounts,
        "hosts": hosts,
        "groups": groups,
        "shares": shares,
        "controls": controls,
    }


def run_one(n):
    data = make_dense(n)
    feed = parse_feed(data, "bench")
    tracemalloc.start()
    t0 = time.perf_counter()
    run = solve_feed(feed)
    dt = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return dt, peak / (1024 * 1024), len(run.paths.paths), run.scope_complete


if __name__ == "__main__":
    for n in (25, 125, 250):  # 100, 500, 1000 nodes
        dt, mem, paths, complete = run_one(n)
        print(
            f"units={n:4d} nodes~{4 * n:5d} paths={paths:8d} time={dt:.4f}s peak_mem={mem:.2f}MB complete={complete}"
        )
