import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def _make_large(tmp_path):
    random.seed(42)
    n_acc = 500
    n_host = 500
    accounts = [{"id": f"a{i}", "name": f"a{i}"} for i in range(n_acc)]
    hosts = [
        {"id": f"h{i}", "name": f"h{i}", "reachable_accounts": [], "local_admin_accounts": []}
        for i in range(n_host)
    ]
    shares = []
    edges = 0
    for h in range(n_host):
        chosen = random.sample(range(n_acc), 40)
        hosts[h]["reachable_accounts"] = [f"a{i}" for i in chosen]
        shares.append(
            {
                "id": f"s{h}",
                "path": f"H{h}/s{h}",
                "host": f"h{h}",
                "allowed_accounts": [f"a{i}" for i in chosen],
                "sensitive": True,
            }
        )
        edges += len(chosen)
    controls = [
        {
            "id": f"dis{i}",
            "type": "disable_account",
            "account": f"a{i}",
            "cost": random.randint(1, 10),
        }
        for i in range(n_acc)
    ]
    feed = {
        "accounts": accounts,
        "hosts": hosts,
        "groups": [],
        "shares": shares,
        "controls": controls,
    }
    p = tmp_path / "large.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    assert edges >= 19000
    node_count = len(accounts) + len(hosts) + len(shares)
    assert node_count >= 1400
    return p


def test_large_inventory_solves_under_30s(tmp_path, capsys):
    feed = _make_large(tmp_path)
    start = time.perf_counter()
    code, _out, _err = _run(
        [
            "solve",
            str(feed),
            "--max-paths",
            "2000",
            "--max-depth",
            "12",
            "--time-limit",
            "10",
            "--json",
            "-o",
            str(tmp_path / "plan.json"),
        ],
        capsys,
    )
    elapsed = time.perf_counter() - start
    assert code in (0, 1)
    import os

    limit = float(os.environ.get("CUTPROOF_PERF_LIMIT", "30.0"))
    assert elapsed < limit, f"solve took {elapsed:.2f}s (limit {limit}s)"
