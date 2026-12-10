import json
import subprocess
import sys


def test_scope_incomplete_warns_first_line_and_exit_1(tmp_path):
    # Two disjoint paths to same target => max_paths=1 forces truncation.
    feed = {
        "accounts": [{"id": "u1", "name": "u1"}, {"id": "u2", "name": "u2"}],
        "hosts": [{"id": "h0", "name": "H0"}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "S1",
                "host": "h0",
                "allowed_accounts": ["u1", "u2"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c1", "type": "disable_account", "account": "u1", "cost": 1},
            {"id": "c2", "type": "disable_account", "account": "u2", "cost": 1},
        ],
    }
    p = tmp_path / "feed.json"
    p.write_text(json.dumps(feed), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "cutproof.py", "solve", str(p), "--max-paths", "1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 1
    first = r.stdout.splitlines()[0]
    assert "WARNING: scope incomplete" in first
    assert "scope_incomplete" not in first.lower() or "WARNING" in first
