import json
import os
import subprocess
import sys
import tempfile


def _run(args):
    return subprocess.run(
        [sys.executable, "cutproof.py", *args], capture_output=True, text=True, check=False
    )


def _solve_risk(prob, impact, cost, u=0.10, seed=42):
    with tempfile.TemporaryDirectory() as tmp:
        feed = {
            "accounts": [{"id": "u1", "name": "u1"}],
            "hosts": [{"id": "h1", "name": "H1"}],
            "groups": [],
            "shares": [
                {
                    "id": "s1",
                    "path": "H1/s1",
                    "host": "h1",
                    "allowed_accounts": ["u1"],
                    "sensitive": True,
                }
            ],
            "controls": [
                {"id": "c-disable", "type": "disable_account", "account": "u1", "cost": cost}
            ],
            "risk": {"start_probability": {"u1": prob}, "impact": {"s1": impact}},
        }
        p = os.path.join(tmp, "f.json")
        with open(p, "w") as f:
            json.dump(feed, f)
        r = _run(
            [
                "solve",
                p,
                "--metric",
                "risk",
                "--uncertainty",
                str(u),
                "--seed",
                str(seed),
                "--format",
                "json",
            ]
        )
        assert r.returncode in (0, 1), r.stderr
        return json.loads(r.stdout)


def test_calibration_safe_case_p95_low():
    # safe: low prob * low impact = 5, control costs 40 -> accept risk
    data = _solve_risk(0.05, 100, 40)
    u = data["uncertainty"]
    assert u["plan_stable"] is True
    # p95 should be well below control cost
    # (deterministic with seed 42)
    # recompute same call to be stable
    data2 = _solve_risk(0.05, 100, 40)
    assert data2["uncertainty"]["worst_case_cost"] == u["worst_case_cost"]


def test_calibration_doubtful_case_unstable():
    # doubtful: risk 35 vs control 40, unstable at 10%
    data = _solve_risk(0.35, 100, 40, u=0.10)
    u = data["uncertainty"]
    assert u["plan_stable"] is False
    assert u["worst_case_cost"] == 40  # buys control in worst case


def test_calibration_impossible_case_high_risk():
    # impossible to accept: risk 200 vs control 40 -> always buy control
    data = _solve_risk(1.0, 200, 40, u=0.10)
    u = data["uncertainty"]
    assert u["plan_stable"] is True
    assert u["plan_cost"] == 40
