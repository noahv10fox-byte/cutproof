from cutproof.feed import parse_feed
from cutproof.solver import solve_feed


def _base_feed():
    # Control costs 40. Risk is start_prob * impact.
    # At 0.5 prob, impact 100 => risk 50 > 40 (buy control).
    # At 0.2 prob, impact 100 => risk 20 < 40 (accept risk).
    return {
        "accounts": [{"id": "u1", "name": "u1"}],
        "hosts": [{"id": "h1", "name": "H1"}],
        "groups": [],
        "shares": [
            {
                "id": "s1",
                "path": "H1-share",
                "host": "h1",
                "allowed_accounts": ["u1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {
                "id": "c-disable",
                "type": "disable_account",
                "account": "u1",
                "cost": 40,
            }
        ],
        "risk": {"start_probability": {"u1": 0.35}, "impact": {"s1": 100}},
    }


def test_uncertainty_reports_worst_and_favorable():
    feed = parse_feed(_base_feed(), "t")
    run = solve_feed(feed, metric="risk", uncertainty=0.10)
    assert run.uncertainty == 0.10
    assert run.worst_case_cost is not None
    assert run.favorable_cost is not None
    # worst case should be >= favorable case
    assert run.worst_case_cost >= run.favorable_cost


def test_uncertainty_detects_unstable_plan():
    # At 0.35 risk = 35 < 40 => accept risk. At +25% prob becomes 0.4375 risk=43.75 > 40 => buy control.
    feed = parse_feed(_base_feed(), "t")
    run = solve_feed(feed, metric="risk", uncertainty=0.25)
    assert run.plan_stable is False


from cutproof.report import plan_payload, render_solve


def test_uncertainty_renders_and_payload():
    feed = parse_feed(_base_feed(), "t")
    run = solve_feed(feed, metric="risk", uncertainty=0.10)
    text = render_solve(run)
    assert "Uncertainty (±10%)" in text
    assert "worst case" in text
    assert "IC ±10%" in text
    assert "plan inestable" in text or "plan estable" in text
    payload = plan_payload(run)
    assert payload["uncertainty"]["level"] == 0.10
    assert payload["uncertainty"]["plan_stable"] in (True, False)


def test_uncertainty_requires_risk_metric():
    feed = parse_feed(_base_feed(), "t")
    try:
        solve_feed(feed, metric="cost", uncertainty=0.10)
    except ValueError as e:
        assert "risk" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_uncertainty_invalid_range():
    feed = parse_feed(_base_feed(), "t")
    for u in (0.0, 1.0, 1.5, -0.1):
        try:
            solve_feed(feed, metric="risk", uncertainty=u)
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")


def test_scope_warning_first_line_render():
    # build a truncated run via max_paths=1 on a 2-path feed
    feed = parse_feed(
        {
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
        },
        "t",
    )
    run = solve_feed(feed, max_paths=1)
    text = render_solve(run)
    assert (
        text.splitlines()[0]
        == "WARNING: scope incomplete (enumeration capped, depth-limited or timed out)"
    )


def test_uncertainty_stable_plan():
    feed = parse_feed(
        {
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
                {"id": "c-disable", "type": "disable_account", "account": "u1", "cost": 40}
            ],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 200}},
        },
        "t",
    )
    run = solve_feed(feed, metric="risk", uncertainty=0.10)
    text = render_solve(run)
    assert "plan estable" in text
    assert run.plan_stable is True


def test_mc_reproducible_same_seed():
    feed = parse_feed(
        {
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
                {"id": "c-disable", "type": "disable_account", "account": "u1", "cost": 40}
            ],
            "risk": {"start_probability": {"u1": 0.35}, "impact": {"s1": 100}},
        },
        "t",
    )
    r1 = solve_feed(feed, metric="risk", uncertainty=0.10, seed=7)
    r2 = solve_feed(feed, metric="risk", uncertainty=0.10, seed=7)
    assert r1.mc_p5 == r2.mc_p5
    assert r1.mc_p50 == r2.mc_p50
    assert r1.mc_p95 == r2.mc_p95
