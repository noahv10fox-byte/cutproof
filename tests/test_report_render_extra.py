"""Text, Markdown and HTML report branches that the short tests do not reach."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutproof import cli
from cutproof.report import render_inventory_diff_md, render_plan_html, render_plan_md

PLAN = {
    "status": "optimal",
    "optimal": True,
    "total_cost": 16,
    "lower_bound": "16",
    "scope_complete": True,
    "selected": [
        {"id": "c-laps-file01", "type": "rotate_local_admin", "cost": 2, "covers_paths": 4},
        {
            "id": "c-remove-admin-membership",
            "type": "remove_membership",
            "cost": 6,
            "covers_paths": 2,
        },
    ],
    "witness": [
        {
            "path": ["u-juan", "s-backups"],
            "edges": ["admin_access_share:u-juan->s-backups"],
            "covered_by": "c-laps-file01",
        }
    ],
    "accepted": [{"path": ["u-maria", "s-finance"], "edges": ["e1"], "risk": "12"}],
    "blind_spots": [{"path": ["u-svc-backup", "s-backups"], "edges": ["e2"], "uncuttable": ["e2"]}],
}


def test_render_plan_md_lists_accepted_and_blind_rows():
    md = render_plan_md(PLAN)

    assert "| accepted | u-maria -> s-finance | risk=12 |" in md
    assert "| blind | u-svc-backup -> s-backups | no control for: e2 |" in md


def test_render_plan_md_falls_back_to_the_blind_key():
    plan = {key: value for key, value in PLAN.items() if key != "blind_spots"}
    plan["blind"] = [{"path": ["a", "b"], "edges": ["e3", "e4"]}]
    md = render_plan_md(plan)

    assert "| blind | a -> b | no control for: e3, e4 |" in md


def test_render_inventory_diff_md_shows_added_removed_and_routes(tmp_path, capsys):
    base = {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [{"id": "h1", "name": "h1"}],
        "groups": [{"id": "g1", "name": "g1", "is_high_privilege": True, "members": ["a1"]}],
        "shares": [
            {
                "id": "s1",
                "path": "h1/s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "allowed_groups": ["g1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c1", "type": "remove_membership", "account": "a1", "group": "g1", "cost": 1},
            {
                "id": "c2",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s1",
                "cost": 1,
            },
        ],
    }
    new = json.loads(json.dumps(base))
    new["controls"] = [
        {"id": "c2", "type": "remove_share_access", "principal": "a1", "share": "s1", "cost": 5},
        {"id": "c3", "type": "remove_share_access", "principal": "g1", "share": "s1", "cost": 2},
    ]
    new["groups"][0]["members"] = []

    old_path = tmp_path / "old.json"
    new_path = tmp_path / "new.json"
    old_path.write_text(json.dumps(base), encoding="utf-8")
    new_path.write_text(json.dumps(new), encoding="utf-8")

    code = cli.main(["diff", str(old_path), str(new_path), "--format", "md"])
    out = capsys.readouterr().out

    assert code == 0
    assert "| added | c3 | - | 2 |" in out
    assert "| removed | c1 | 1 | - |" in out
    assert "| cost | c2 | 1 | 5 |" in out
    assert "| closed | a1 -> g1 |" in out


def test_inventory_diff_text_lists_closed_routes(tmp_path, capsys):
    base = {
        "accounts": [{"id": "a1", "name": "a1"}],
        "hosts": [{"id": "h1", "name": "h1"}],
        "groups": [{"id": "g1", "name": "g1", "is_high_privilege": True, "members": ["a1"]}],
        "shares": [
            {
                "id": "s1",
                "path": "h1/s1",
                "host": "h1",
                "allowed_accounts": ["a1"],
                "allowed_groups": ["g1"],
                "sensitive": True,
            }
        ],
        "controls": [
            {"id": "c1", "type": "remove_membership", "account": "a1", "group": "g1", "cost": 1},
            {
                "id": "c2",
                "type": "remove_share_access",
                "principal": "a1",
                "share": "s1",
                "cost": 1,
            },
        ],
    }
    new = json.loads(json.dumps(base))
    new["groups"][0]["members"] = []

    old_path = tmp_path / "old.json"
    new_path = tmp_path / "new.json"
    old_path.write_text(json.dumps(base), encoding="utf-8")
    new_path.write_text(json.dumps(new), encoding="utf-8")

    assert cli.main(["diff", str(old_path), str(new_path)]) == 0
    out = capsys.readouterr().out

    assert "routes closed  : 1" in out
    assert "  - a1 -> g1" in out


def test_render_inventory_diff_md_without_changes():
    md = render_inventory_diff_md(
        {
            "old": "a.json",
            "new": "b.json",
            "controls_added": [],
            "controls_removed": [],
            "controls_cost_changed": [],
            "opened_paths": [],
            "closed_paths": [],
        }
    )

    assert "| (none) | | | |" in md
    assert "| (none) | |" in md


def test_render_solve_prints_required_and_excluded_controls(capsys):
    code = cli.main(
        [
            "solve",
            str(ROOT / "examples" / "posture.json"),
            "--allow-residual",
            "--require",
            "c-disable-maria",
            "--exclude",
            "c-laps-file01",
        ]
    )
    out = capsys.readouterr().out

    assert code == 0
    assert "required    : c-disable-maria" in out
    assert "excluded    : c-laps-file01" in out


def test_explain_shows_a_required_control_that_closes_no_route(capsys):
    code = cli.main(
        [
            "solve",
            str(ROOT / "examples" / "posture.json"),
            "--allow-residual",
            "--require",
            "c-remove-helpdesk-nesting",
            "--explain",
        ]
    )
    out = capsys.readouterr().out

    assert code == 0
    assert "c-remove-helpdesk-nesting" in out
    assert "(no route closed solely by this control)" in out


def test_light_theme_matches_the_0_16_0_output():
    golden = (Path(__file__).parent / "data" / "report_light_0.16.0.html").read_text(
        encoding="utf-8"
    )
    from cutproof import __version__

    html = render_plan_html(PLAN, feed_hint="feed.json", plan_hint="plan.json")
    normalised = html.replace(
        f"Generated by cutproof {__version__}", "Generated by cutproof 0.16.0"
    )

    assert normalised == golden


def test_dark_theme_keeps_the_content_and_switches_the_palette():
    html = render_plan_html(PLAN, theme="dark")

    assert '<body class="dark">' in html
    assert '<body class="light">' not in html
    assert "body.dark { --bg:#0d1117" in html
    assert "c-laps-file01" in html
    assert "Total cost" in html
    assert "16" in html
