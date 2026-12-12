"""Verification of plans that the happy path never produces."""

from __future__ import annotations

import copy
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cutproof.certify import verify_plan
from cutproof.feed import parse_feed
from cutproof.fingerprint import document_hash
from cutproof.report import plan_payload
from cutproof.solver import solve_feed


def _feed(controls=None):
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
            "controls": controls
            if controls is not None
            else [
                {"id": "c1", "type": "disable_account", "account": "u1", "cost": 1},
            ],
        },
        "feed.json",
    )


def _blind_feed():
    return _feed(controls=[])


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
                {"id": "c-expensive", "type": "disable_account", "account": "u1", "cost": 500}
            ],
            "risk": {"start_probability": {"u1": 0.5}, "impact": {"s1": 200}},
        },
        "risk.json",
    )


def _search_feed():
    """Five paths, dual bound 8, integer optimum 12."""
    return parse_feed(
        {
            "accounts": [{"id": "a1"}, {"id": "a2"}],
            "hosts": [
                {
                    "id": "h1",
                    "reachable_accounts": ["a2"],
                    "local_admin_accounts": ["a1", "a2"],
                }
            ],
            "groups": [{"id": "g1", "members": ["a1", "a2"]}],
            "shares": [
                {
                    "id": "s1",
                    "host": "h1",
                    "allowed_accounts": ["a1"],
                    "allowed_groups": ["g1"],
                    "sensitive": True,
                }
            ],
            "controls": [
                {"id": "c1", "type": "disable_account", "account": "a1", "cost": 6},
                {"id": "c2", "type": "disable_account", "account": "a2", "cost": 6},
                {"id": "c3", "type": "segment_host", "host": "h1", "cost": 5},
                {
                    "id": "c4",
                    "type": "remove_membership",
                    "account": "a1",
                    "group": "g1",
                    "cost": 4,
                },
                {
                    "id": "c5",
                    "type": "remove_membership",
                    "account": "a2",
                    "group": "g1",
                    "cost": 2,
                },
                {
                    "id": "c6",
                    "type": "remove_share_access",
                    "principal": "g1",
                    "share": "s1",
                    "cost": 3,
                },
                {
                    "id": "c7",
                    "type": "remove_share_access",
                    "principal": "a1",
                    "share": "s1",
                    "cost": 5,
                },
                {
                    "id": "c8",
                    "type": "remove_share_access",
                    "principal": "a2",
                    "share": "s1",
                    "cost": 2,
                },
            ],
        }
    )


def _rehash(plan):
    plan.pop("plan_sha256", None)
    plan.pop("signature", None)
    plan["plan_sha256"] = document_hash(plan)
    return plan


def _problems(report):
    return "\n".join(report.problems)


def test_time_limit_none_is_accepted():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["settings"]["time_limit"] = None
    report = verify_plan(feed, _rehash(plan))
    assert report.ok is True, _problems(report)


def test_settings_defaults_accept_missing_numbers_and_id_lists():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    for key in ("max_paths", "max_depth", "budget_nodes", "exclude", "require"):
        plan["settings"][key] = None
    report = verify_plan(feed, _rehash(plan))
    assert report.ok is True, _problems(report)
    assert report.checked_paths == 1


def test_instance_rebuild_error_is_reported():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["settings"]["starts"] = ["ghost"]
    report = verify_plan(feed, _rehash(plan))
    assert "cannot rebuild the instance" in _problems(report)
    assert report.ok is False


def test_unparsable_total_cost_is_reported():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["total_cost"] = "not-a-number"
    report = verify_plan(feed, _rehash(plan))
    assert "plan.total_cost is not a rational number" in _problems(report)


def test_total_cost_of_the_wrong_type_is_reported():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["total_cost"] = {"value": 1}
    report = verify_plan(feed, _rehash(plan))
    assert "plan.total_cost must be an exact integer" in _problems(report)


def test_blind_count_mismatch_is_a_warning():
    feed = _blind_feed()
    plan = plan_payload(solve_feed(feed))
    plan["paths"]["blind"] = 0
    report = verify_plan(feed, _rehash(plan))
    assert any("blind path" in warning for warning in report.warnings)


def test_complete_scope_claim_with_blind_paths_is_rejected():
    feed = _blind_feed()
    plan = plan_payload(solve_feed(feed))
    plan["scope_complete"] = True
    report = verify_plan(feed, _rehash(plan))
    assert "plan claims a complete scope but blind paths remain" in _problems(report)


def test_total_path_count_mismatch_is_rejected():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["paths"]["total"] = 0
    report = verify_plan(feed, _rehash(plan))
    assert "plan was built over 0 path(s)" in _problems(report)


def test_selected_controls_as_plain_strings_are_accepted():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["selected"] = ["c1"]
    report = verify_plan(feed, _rehash(plan))
    assert report.ok is True, _problems(report)


def test_selected_disabled_control_is_rejected():
    feed = _feed(
        controls=[
            {"id": "c1", "type": "disable_account", "account": "u1", "cost": 1},
            {
                "id": "c-off",
                "type": "segment_host",
                "host": "h1",
                "cost": 1,
                "enabled": False,
            },
        ]
    )
    plan = plan_payload(solve_feed(feed))
    plan["selected"] = [{"id": "c-off"}]
    report = verify_plan(feed, _rehash(plan))
    assert "is disabled" in _problems(report)


def test_accepted_entry_must_be_an_object():
    feed = _risk_feed()
    plan = plan_payload(solve_feed(feed, metric="risk"))
    plan["accepted"] = ["nope"]
    report = verify_plan(feed, _rehash(plan))
    assert "plan.accepted entry is not an object" in _problems(report)


def test_accepted_entry_needs_an_edges_list():
    feed = _risk_feed()
    plan = plan_payload(solve_feed(feed, metric="risk"))
    plan["accepted"] = [{"edges": "nope"}]
    report = verify_plan(feed, _rehash(plan))
    assert "plan.accepted entry needs an edges list" in _problems(report)


def test_accepted_path_must_be_enumerated():
    feed = _risk_feed()
    plan = plan_payload(solve_feed(feed, metric="risk"))
    plan["accepted"] = [{"edges": ["ghost"], "risk": "1"}]
    report = verify_plan(feed, _rehash(plan))
    assert "accepted path is not in the enumerated set" in _problems(report)


def test_accepted_path_twice_is_rejected():
    feed = _risk_feed()
    plan = plan_payload(solve_feed(feed, metric="risk"))
    entry = copy.deepcopy(plan["accepted"][0])
    plan["accepted"] = [entry, copy.deepcopy(entry)]
    report = verify_plan(feed, _rehash(plan))
    assert "accepted path is listed twice" in _problems(report)


def test_accepted_risk_mismatch_is_rejected():
    feed = _risk_feed()
    plan = plan_payload(solve_feed(feed, metric="risk"))
    plan["accepted"][0]["risk"] = "1/7"
    report = verify_plan(feed, _rehash(plan))
    assert "does not match feed risk" in _problems(report)


def test_certificate_dual_paths_must_be_a_list():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["dual_paths"] = "nope"
    report = verify_plan(feed, _rehash(plan))
    assert "certificate.dual_paths must be a list" in _problems(report)


def test_certificate_dual_path_entry_must_be_an_object():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["dual_paths"] = ["nope"]
    report = verify_plan(feed, _rehash(plan))
    assert "entry is malformed" in _problems(report)


def test_certificate_dual_path_must_be_known():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["dual_paths"] = [{"edges": ["ghost"], "y": "1"}]
    report = verify_plan(feed, _rehash(plan))
    assert "references an unknown path" in _problems(report)


def test_certificate_negative_dual_is_rejected():
    feed = _feed()
    run = solve_feed(feed)
    plan = plan_payload(run)
    edges = list(run.solver_paths[0].edges)
    plan["certificate"]["dual_paths"] = [{"edges": edges, "y": "-1"}]
    report = verify_plan(feed, _rehash(plan))
    assert "negative or invalid y" in _problems(report)


def test_certificate_required_cost_must_match_the_feed():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["required_cost"] = "7"
    report = verify_plan(feed, _rehash(plan))
    assert "certificate.required_cost does not match" in _problems(report)


def test_certificate_forced_cost_must_match_the_reduction():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["forced_cost"] = "3"
    report = verify_plan(feed, _rehash(plan))
    assert "certificate.forced_cost does not match" in _problems(report)


def test_certificate_solver_lower_bound_must_add_up():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["solver_lower_bound"] = "9"
    report = verify_plan(feed, _rehash(plan))
    assert "solver_lower_bound does not match" in _problems(report)


def test_certificate_lower_bound_must_add_up():
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    plan["certificate"]["lower_bound"] = "9"
    report = verify_plan(feed, _rehash(plan))
    assert "certificate.lower_bound is not" in _problems(report)


def test_unconfirmed_optimality_is_a_problem_by_default():
    feed = _search_feed()
    plan = plan_payload(solve_feed(feed, max_paths=200))
    plan.pop("certificate", None)
    plan["settings"]["budget_nodes"] = 1
    report = verify_plan(feed, _rehash(plan))
    assert "optimality could not be independently confirmed" in _problems(report)
    assert report.optimal_confirmed is False


def test_unconfirmed_optimality_is_a_warning_when_allowed():
    feed = _search_feed()
    plan = plan_payload(solve_feed(feed, max_paths=200))
    plan.pop("certificate", None)
    plan["settings"]["budget_nodes"] = 1
    report = verify_plan(feed, _rehash(plan), allow_unconfirmed=True)
    assert any("could not be independently confirmed" in w for w in report.warnings)
    assert report.ok is True, _problems(report)


def test_pem_public_key_is_loaded(tmp_path):
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    path = tmp_path / "pk.pem"
    path.write_bytes(pem)
    report = verify_plan(feed, plan, pubkey_path=str(path))
    assert report.signature_state == "missing"
    assert "plan has no signature" in _problems(report)


def test_public_key_of_the_wrong_type_is_rejected(tmp_path):
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    path = tmp_path / "rsa.pem"
    path.write_bytes(pem)
    report = verify_plan(feed, plan, pubkey_path=str(path))
    assert "cannot load public key" in _problems(report)


def test_signature_without_a_plan_hash_is_invalid(tmp_path):
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    path = tmp_path / "pk.bin"
    path.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes_raw())
    plan["signature"] = "AAAA"
    plan.pop("plan_sha256", None)
    report = verify_plan(feed, plan, pubkey_path=str(path))
    assert report.signature_state == "invalid"
    assert "no plan_sha256" in _problems(report)


def test_missing_cryptography_is_reported(tmp_path, monkeypatch):
    feed = _feed()
    plan = plan_payload(solve_feed(feed))
    path = tmp_path / "pk.bin"
    path.write_bytes(b"0" * 32)
    monkeypatch.setitem(sys.modules, "cryptography.hazmat.primitives.asymmetric.ed25519", None)
    report = verify_plan(feed, plan, pubkey_path=str(path))
    assert "requires optional dependency 'cryptography'" in _problems(report)
    assert report.ok is False
