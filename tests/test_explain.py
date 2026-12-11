import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cutproof import cli


def _run(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_explain_realistic_opens_route_for_cost4(tmp_path, capsys):
    root = Path(__file__).resolve().parents[1]
    feed = root / "examples" / "realistic-network.json"
    code, out, err = _run(
        ["solve", str(feed), "--targets", "finance-share", "--explain"],
        capsys,
    )
    assert code == 0
    assert err == ""
    # cost-4 control is c-remove-backup-membership
    assert "c-remove-backup-membership (cost 4)" in out
    # removing it reopens at least one route
    # find the line for cost 4 control
    lines = out.splitlines()
    idx = next(i for i, l in enumerate(lines) if "c-remove-backup-membership (cost 4)" in l)
    assert (
        "reopens 1 route" in lines[idx]
        or "reopens 2 route" in lines[idx]
        or "reopens 3 route" in lines[idx]
    )
    # and it lists a route
    assert "backup-svc -> server-admins -> finance-share" in out
