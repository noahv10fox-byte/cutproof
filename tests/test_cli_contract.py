"""What the CLI answers on bad input, odd input and every output format.

Every test reads the exit code and the text on stdout or stderr, so a wrong
message or a wrong code fails even when the command returns.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
PLAN_LIMIT = 8 * 1024 * 1024


def _run(argv, capsys):
    code = cli.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _feed_with_unknown_dependency() -> dict:
    return {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [{"id": "h1", "name": "h1"}],
        "groups": [],
        "shares": [{"id": "s1", "path": "//h1/s1", "host": "h1", "sensitive": True}],
        "controls": [
            {
                "id": "c1",
                "type": "disable_account",
                "account": "a1",
                "cost": 1,
                "requires": ["nope"],
            }
        ],
    }


def test_validate_reports_a_semantic_error_the_schema_accepts(tmp_path, capsys):
    feed = _write(tmp_path / "requires.json", _feed_with_unknown_dependency())

    code, out, err = _run(["validate", str(feed)], capsys)

    assert code == 1
    assert out == ""
    assert "invalid inventory" in err
    assert "control 'c1' requires unknown control 'nope'" in err


def test_validate_json_gives_the_field_path_of_a_schema_error(tmp_path, capsys):
    feed = _write(tmp_path / "bad-host.json", _feed_with_unknown_dependency())
    data = json.loads(feed.read_text(encoding="utf-8"))
    data["controls"][0]["requires"] = []
    data["shares"][0]["host"] = "ghost"
    feed = _write(feed, data)

    code, out, _err = _run(["validate", str(feed), "--json"], capsys)

    assert code == 1
    payload = json.loads(out)
    assert payload["valid"] is False
    assert payload["errors"] == [{"path": "shares[0].host", "message": "unknown id 'ghost'"}]


def test_verify_rejects_a_plan_over_the_size_limit(tmp_path, capsys):
    plan = tmp_path / "huge.json"
    plan.write_text("{" + '"x": "' + "a" * PLAN_LIMIT + '"}', encoding="utf-8")

    code, out, err = _run(["verify", str(EXAMPLES / "posture.json"), str(plan)], capsys)

    assert code == 2
    assert out == ""
    assert f"the limit is {PLAN_LIMIT}" in err
    assert "bytes" in err


def test_verify_rejects_a_plan_that_is_a_json_array(tmp_path, capsys):
    plan = tmp_path / "array.json"
    plan.write_text("[]", encoding="utf-8")

    code, _out, err = _run(["verify", str(EXAMPLES / "posture.json"), str(plan)], capsys)

    assert code == 2
    assert "[PLAN_MANIFEST] plan must be a JSON object, got list" in err


@pytest.mark.parametrize("version", ["1.0.0", "1.x"])
def test_verify_rejects_a_schema_version_that_is_not_major_dot_minor(tmp_path, capsys, version):
    plan = _write(tmp_path / "version.json", {"schema_version": version})

    code, _out, err = _run(["verify", str(EXAMPLES / "posture.json"), str(plan)], capsys)

    assert code == 2
    assert f"plan schema_version {version!r} is not a MAJOR.MINOR string" in err


def test_verify_names_the_major_it_reads_for_a_plan_from_another_major(tmp_path, capsys):
    plan = _write(tmp_path / "version2.json", {"schema_version": "2.0"})

    code, _out, err = _run(["verify", str(EXAMPLES / "posture.json"), str(plan)], capsys)

    assert code == 2
    assert "is major 2" in err
    assert "this cutproof reads major 1" in err


def test_baseline_reads_the_blind_count_from_blind_spots_total(tmp_path, capsys):
    baseline = _write(tmp_path / "baseline.json", {"total_cost": 999, "blind_spots_total": 0})

    code, _out, err = _run(
        [
            "solve",
            str(EXAMPLES / "posture.json"),
            "--allow-residual",
            "--baseline",
            str(baseline),
            "--fail-on",
            "never",
        ],
        capsys,
    )

    assert code == 1
    assert "blind paths 0 -> 1" in err


def test_baseline_without_blind_data_only_checks_the_cost(tmp_path, capsys):
    baseline = _write(tmp_path / "baseline.json", {"total_cost": 1})

    code, _out, err = _run(
        [
            "solve",
            str(EXAMPLES / "posture.json"),
            "--allow-residual",
            "--baseline",
            str(baseline),
            "--fail-on",
            "never",
        ],
        capsys,
    )

    assert code == 1
    assert "cut cost 1 -> 16" in err
    assert "blind paths" not in err


def test_sarif_fail_on_high_fails_and_critical_passes(capsys):
    high, out, _err = _run(
        [
            "solve",
            str(EXAMPLES / "realistic-network.json"),
            "--format",
            "sarif",
            "--fail-on",
            "high",
        ],
        capsys,
    )
    critical, _out2, _err2 = _run(
        [
            "solve",
            str(EXAMPLES / "realistic-network.json"),
            "--format",
            "sarif",
            "--fail-on",
            "critical",
        ],
        capsys,
    )

    assert high == 1
    assert critical == 0
    sarif = json.loads(out)
    assert sarif["version"] == "2.1.0"
    levels = [row["level"] for row in sarif["runs"][0]["results"]]
    assert levels == ["error", "error"]


def test_sarif_written_to_a_file_is_the_same_document_as_stdout(tmp_path, capsys):
    target = tmp_path / "cutproof.sarif"

    code, out, _err = _run(
        [
            "solve",
            str(EXAMPLES / "realistic-network.json"),
            "--format",
            "sarif",
            "-o",
            str(target),
        ],
        capsys,
    )

    assert code == 1
    assert json.loads(out) == json.loads(target.read_text(encoding="utf-8"))


def test_plan_out_writes_a_plan_while_sarif_goes_to_stdout(tmp_path, capsys):
    plan = tmp_path / "cutproof.plan.json"

    code, out, _err = _run(
        [
            "solve",
            str(EXAMPLES / "posture.json"),
            "--allow-residual",
            "--format",
            "sarif",
            "--plan-out",
            str(plan),
        ],
        capsys,
    )

    assert code == 0
    assert json.loads(out)["version"] == "2.1.0"
    saved = json.loads(plan.read_text(encoding="utf-8"))
    assert saved["schema_version"] == "1.0"
    assert saved["optimal"] is True


def test_a_pem_signing_key_produces_a_plan_that_verifies_with_its_pubkey(tmp_path, capsys):
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    private = tmp_path / "key.pem"
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public = tmp_path / "key.pub.pem"
    public.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    plan = tmp_path / "signed.json"

    code, _out, err = _run(
        [
            "solve",
            str(EXAMPLES / "posture.json"),
            "--allow-residual",
            "--sign-key",
            str(private),
            "-o",
            str(plan),
        ],
        capsys,
    )
    assert code == 0, err
    assert json.loads(plan.read_text(encoding="utf-8"))["signature"]

    checked, out, _err = _run(
        ["verify", str(EXAMPLES / "posture.json"), str(plan), "--pubkey", str(public)], capsys
    )

    assert checked == 0
    assert "signed: ed25519" in out
    assert "result      : PASS" in out
    assert "sin firma" not in out


def test_verify_fail_on_low_fails_only_for_the_unsigned_warning(tmp_path, capsys):
    plan = tmp_path / "plan.json"
    _run(
        ["solve", str(EXAMPLES / "posture.json"), "--allow-residual", "-o", str(plan)],
        capsys,
    )

    low, out, _err = _run(
        ["verify", str(EXAMPLES / "posture.json"), str(plan), "--fail-on", "low"], capsys
    )
    high, _out2, _err2 = _run(
        ["verify", str(EXAMPLES / "posture.json"), str(plan), "--fail-on", "high"], capsys
    )

    assert low == 1
    assert high == 0
    assert "sin firma: solo integridad" in out


def test_report_markdown_has_the_cut_table(tmp_path, capsys):
    plan = tmp_path / "plan.json"
    _run(
        ["solve", str(EXAMPLES / "posture.json"), "--allow-residual", "-o", str(plan)],
        capsys,
    )

    code, out, _err = _run(["report", str(plan), "--format", "md"], capsys)

    assert code == 0
    assert out.startswith("# cutproof report")
    assert "| ID | Type | Cost | Covers paths |" in out
    assert "c-laps-file01" in out


def test_rules_markdown_lists_every_rule(capsys):
    code, out, _err = _run(["rules", "--format", "markdown"], capsys)

    assert code == 0
    assert out.startswith("# Finding rules")
    for rule_id in (
        "cutproof/accepted-risk",
        "cutproof/blind-path",
        "cutproof/incomplete-scope",
        "cutproof/verify-failed",
        "cutproof/verify-warning",
    ):
        assert rule_id in out


def test_explain_unknown_rule_lists_the_known_ids(capsys):
    code, out, err = _run(["explain", "--rule", "cutproof/nope"], capsys)

    assert code == 2
    assert out == ""
    assert "unknown rule 'cutproof/nope'" in err
    for rule_id in (
        "cutproof/accepted-risk",
        "cutproof/blind-path",
        "cutproof/incomplete-scope",
        "cutproof/verify-failed",
        "cutproof/verify-warning",
    ):
        assert rule_id in err


def test_diff_fail_on_regression_reports_a_path_that_became_blind(tmp_path, capsys):
    before = tmp_path / "before.json"
    _run(
        [
            "solve",
            str(EXAMPLES / "posture.json"),
            "--allow-residual",
            "--fail-on",
            "never",
            "-o",
            str(before),
        ],
        capsys,
    )
    feed = json.loads((EXAMPLES / "posture.json").read_text(encoding="utf-8"))
    feed["controls"] = []
    blind_feed = _write(tmp_path / "blind.json", feed)
    after = tmp_path / "after.json"
    _run(["solve", str(blind_feed), "--fail-on", "never", "-o", str(after)], capsys)

    plain, _out, _err = _run(["diff", str(before), str(after)], capsys)
    gated, out, _err2 = _run(
        ["diff", str(before), str(after), "--format", "json", "--fail-on", "regression"], capsys
    )

    assert plain == 0
    assert gated == 1
    payload = json.loads(out)
    assert payload["new"]
    assert {row["kind"] for row in payload["new"]} == {"blind"}
    assert payload["schema_version"] == "1.0"


def test_analyze_reports_useless_controls(tmp_path, capsys):
    feed = _write(
        tmp_path / "useless.json",
        {
            "accounts": [{"id": "a1"}],
            "hosts": [{"id": "h1"}],
            "shares": [{"id": "s1", "path": "//h1/s1", "host": "h1", "sensitive": True}],
            "controls": [
                {"id": "cut_a1", "type": "disable_account", "account": "a1", "cost": 5},
                {"id": "noop", "type": "disable_account", "account": "ghost", "cost": 1},
            ],
        },
    )
    # ghost account makes noop invalid; use a valid but edge-free control instead
    data = json.loads(feed.read_text(encoding="utf-8"))
    data["controls"][1] = {"id": "noop", "type": "segment_host", "host": "h1", "cost": 1}
    feed = _write(feed, data)
    code, out, _err = _run(["analyze", str(feed), "--json"], capsys)
    assert code == 0
    payload = json.loads(out)
    assert payload["schema_version"] == "1.0"
    assert "noop" in payload["useless_controls"]
