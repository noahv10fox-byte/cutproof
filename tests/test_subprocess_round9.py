import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
SCRIPT = os.path.join(ROOT, "cutproof.py")


def run(args, **kw):
    return subprocess.run(
        [PY, SCRIPT] + args, capture_output=True, text=True, cwd=ROOT, check=False, **kw
    )


def test_missing_file():
    r = run(["solve", "does_not_exist.json"])
    assert r.returncode == 2


def test_malformed_json():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "bad.json")
    with open(p, "w") as f:
        f.write("{not json")
    r = run(["solve", p])
    assert r.returncode == 2


def test_unknown_format():
    # solve accepts only json/text/sarif; argparse rejects unknown
    d = tempfile.mkdtemp()
    p = os.path.join(d, "f.json")
    with open(p, "w") as f:
        json.dump(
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
                "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 5}],
            },
            f,
        )
    r = run(["solve", p, "--format", "xml"])
    assert r.returncode != 0


def test_invalid_sign_key():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "f.json")
    with open(p, "w") as f:
        json.dump(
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
                "controls": [{"id": "c", "type": "disable_account", "account": "u1", "cost": 5}],
            },
            f,
        )
    badkey = os.path.join(d, "bad.key")
    with open(badkey, "wb") as f:
        f.write(b"not a key")
    r = run(["solve", p, "--sign-key", badkey])
    assert r.returncode == 2


def test_cryptography_absent_simulated():
    # run a tiny script that removes cryptography from sys.modules and imports cli
    code = (
        "import sys; sys.path.insert(0, 'src'); "
        "sys.modules['cryptography'] = None; "
        "sys.modules['cryptography.hazmat'] = None; "
        "sys.modules['cryptography.hazmat.primitives'] = None; "
        "sys.modules['cryptography.hazmat.primitives.asymmetric'] = None; "
        "sys.modules['cryptography.hazmat.primitives.asymmetric.ed25519'] = None; "
        "import io; "
        "from cutproof import cli; "
        "import tempfile, os, json; "
        "d=tempfile.mkdtemp(); "
        "p=os.path.join(d,'f.json'); "
        "json.dump({'accounts':[{'id':'u1','name':'u1'}],'hosts':[{'id':'h1','name':'H1'}],'groups':[],'shares':[{'id':'s1','path':'H1/s1','host':'h1','allowed_accounts':['u1'],'sensitive':True}],'controls':[{'id':'c','type':'disable_account','account':'u1','cost':5}]}, open(p,'w')); "
        "kd=os.path.join(d,'k'); "
        "cli.main(['keygen','--out',kd]); "
    )
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True, cwd=ROOT, check=False)
    # keygen should fail (exit via SystemExit) because crypto absent -> return 2 printed
    assert "cryptography not installed" in (r.stdout + r.stderr) or r.returncode != 0
