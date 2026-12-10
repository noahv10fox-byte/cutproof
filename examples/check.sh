#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python cutproof.py solve examples/inventory.json > /tmp/cp_solve.txt
diff -u examples/expected_solve.txt /tmp/cp_solve.txt
python cutproof.py solve examples/inventory.json --format json > /tmp/cp_solve.json
diff -u examples/expected_solve.json /tmp/cp_solve.json
echo "OK: outputs match"
