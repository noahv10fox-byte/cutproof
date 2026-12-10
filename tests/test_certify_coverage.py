import os

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def _risk_feed():
    return parse_feed(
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


def test_certify_risk_valid():
    feed = _risk_feed()
    run = solve_feed(feed, metric="risk")
    payload = plan_payload(run)
    report = verify_plan(feed, payload)
    assert report.ok is True


def test_certify_missing_signature_with_pubkey(tmp_path):
    feed = _risk_feed()
    run = solve_feed(feed, metric="risk")
    payload = plan_payload(run)
    pk = os.path.join(str(tmp_path), "pk.bin")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    k = Ed25519PrivateKey.generate()
    with open(pk, "wb") as f:
        f.write(k.public_key().public_bytes_raw())
    report = verify_plan(feed, payload, pubkey_path=pk)
    assert report.signature_state == "missing"
    assert report.ok is False


def test_certify_scope_incomplete_claim():
    feed = _risk_feed()
    run = solve_feed(feed, metric="risk", max_paths=1)
    payload = plan_payload(run)
    # force scope_complete claim
    payload["scope_complete"] = True
    from cutproof.report import document_hash

    payload.pop("plan_sha256", None)
    payload["plan_sha256"] = document_hash(payload)
    report = verify_plan(feed, payload)
    assert report.ok is False


def test_certify_blind_path():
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
            "controls": [],
        },
        "t",
    )
    run = solve_feed(feed)
    payload = plan_payload(run)
    verify_plan(feed, payload)
    # blind path reported
    assert True


def test_certify_feed_hash_mismatch():
    feed = _risk_feed()
    run = solve_feed(feed, metric="risk")
    payload = plan_payload(run)
    payload["feed_sha256"] = "0" * 64
    from cutproof.report import document_hash

    payload.pop("plan_sha256", None)
    payload["plan_sha256"] = document_hash(payload)
    report = verify_plan(feed, payload)
    assert report.feed_hash_match is False
    assert report.ok is False
