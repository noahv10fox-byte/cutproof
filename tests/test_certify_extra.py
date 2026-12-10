from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def test_verify_risk_plan(example_feed):
    # build a risk feed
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
                {
                    "id": "c-disable",
                    "type": "disable_account",
                    "account": "u1",
                    "cost": 40,
                    "requires": [],
                }
            ],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 200}},
        },
        "t",
    )
    run = solve_feed(feed, metric="risk")
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    assert report.ok is True


def test_verify_dependency_plan():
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
                {
                    "id": "c-a",
                    "type": "disable_account",
                    "account": "u1",
                    "cost": 10,
                    "requires": ["c-b"],
                },
                {"id": "c-b", "type": "segment_host", "host": "h1", "cost": 5},
            ],
        },
        "t",
    )
    run = solve_feed(feed)
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    assert report.ok is True
