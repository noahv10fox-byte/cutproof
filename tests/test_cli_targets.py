import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from cutproof import cli


def _tmp():
    return tempfile.mkdtemp()


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f)


def _run(argv):
    old = sys.argv
    sys.argv = ["cutproof"] + argv
    try:
        return cli.main()
    except SystemExit as e:
        return e.code
    finally:
        sys.argv = old


def test_no_targets():
    tmp = _tmp()
    try:
        p = os.path.join(tmp, "f.json")
        _write(
            p,
            {
                "accounts": [{"id": "u1", "name": "u1"}],
                "hosts": [{"id": "h1", "name": "H1"}],
                "groups": [],
                "shares": [],
                "controls": [],
            },
        )
        rc = _run(["solve", p, "--targets"])
        assert rc == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
