# Worked example: minimum cut with a verifiable certificate

This example walks through a complete cutproof run on the small inventory shipped
in `examples/inventory.json`. Every output below is the real output of the
commands on this repository.

## 1. The inventory

`examples/inventory.json` describes two accounts (`alice`, `svc-backup`), one
host (`filesrv`), one sensitive share (`payroll`) and two controls:

```json
{
  "accounts": [
    {"id": "alice", "name": "Alice"},
    {"id": "svc-backup", "name": "Backup service"}
  ],
  "hosts": [
    {"id": "filesrv", "name": "File server",
     "reachable_accounts": ["alice", "svc-backup"],
     "local_admin_accounts": ["svc-backup"]}
  ],
  "groups": [],
  "shares": [
    {"id": "payroll", "path": "//filesrv/payroll", "host": "filesrv",
     "allowed_accounts": ["alice"], "sensitive": true,
     "sensitivity": "critical"}
  ],
  "controls": [
    {"id": "revoke-alice", "type": "remove_share_access",
     "principal": "alice", "share": "payroll", "cost": 5},
    {"id": "disable-svc", "type": "disable_account",
     "account": "svc-backup", "cost": 40}
  ]
}
```

There are two attack paths from the accounts to the payroll share:

- `alice -> payroll` (cost 5 to close with `revoke-alice`)
- `svc-backup -> payroll` (cost 40 to close with `disable-svc`)

## 2. Solve

```text
$ cutproof solve examples/inventory.json --witness
```

```text
CUTPROOF â€” minimum-cost cut
==============================================================================
feed        : examples\inventory.json
paths       : 2 total, 2 cuttable, 0 blind
enumeration : complete
controls    : 2 enabled, 0 excluded, 0 disabled
metric      : cost
status      : OPTIMAL (proven by dual bound)
cost        : 45
lower bound : 45
search      : 0 node(s), 0.000 s
scope       : complete

Selected controls
------------------------------------------------------------------------------
  ID                           TYPE                   COST  PATHS
  disable-svc                  disable_account          40      1
  revoke-alice                 remove_share_access       5      1

Certificate
------------------------------------------------------------------------------
  cuttable paths closed or accepted : 2/2
  dual lower bound                  : 45
  gap                               : 0

Forced by reduction: disable-svc, revoke-alice

Witnesses (one covering control per path)
------------------------------------------------------------------------------
  disable-svc                  svc-backup -> payroll
  revoke-alice                 alice -> payroll

```

What the numbers mean:

- `paths: 2 total, 2 cuttable, 0 blind` — two attack paths were enumerated and
  both can be closed by at least one control. No blind paths.
- `status: OPTIMAL (proven by dual bound)` — the solver proved that no cheaper
  cut exists. The dual (lower) bound equals the primal (upper) bound.
- `cost: 45` — the minimum total cost of controls that closes every cuttable
  path. `lower bound: 45` is the proof that 45 is the optimum.
- `Selected controls` — the two controls that form the cut. `disable-svc`
  (cost 40) closes the `svc-backup -> payroll` path; `revoke-alice` (cost 5)
  closes the `alice -> payroll` path. Each covers 1 path.
- `Forced by reduction` — both controls are forced (no cheaper alternative).
- `Witnesses` — one covering control per path, so a human can check the cut
  path by path.
- `gap: 0` — the certificate has zero optimality gap.

## 3. Certificate (signed)

Generate a signing key and solve with it:

```text
$ cutproof keygen --out tmpwork
private key: tmpwork\cutproof.key
public key : tmpwork\cutproof.pub

$ cutproof solve examples/inventory.json --sign-key tmpwork/cutproof.key -o plan.json
```

The file `plan.json` is the certificate. It contains, among others:

- `tool`, `format`, `schema_version` (all `2`): identifies the certificate
  format.
- `feed_sha256`: SHA-256 of the inventory, so the certificate is bound to this
  exact input.
- `plan_sha256`: SHA-256 of the plan body, so any edit to the certificate
  breaks the hash.
- `signature`: an Ed25519 signature over `plan_sha256`, verifiable with the
  public key.
- `total_cost: 45`, `lower_bound: 45`, `optimal: true`: the claim and its
  proof.
- `selected`: the list of controls with their cost and covered paths.
- `paths`: `total: 2, cuttable: 2, blind: 0`.
- `certificate.lower_bound`, `forced_cost`, `solver_lower_bound`: the dual
  proof components.

## 4. Verify

```text
$ cutproof verify examples/inventory.json plan.json --pubkey tmpwork/cutproof.pub
```

```text
CUTPROOF â€” plan verification
signed: ed25519
==============================================================================
plan        : tmpwork/plan.json
paths       : 2 checked, 0 residual
result      : PASS
schema      : matches
feed hash   : matches
plan hash   : matches
cut         : valid
cost        : 45 (matches plan)
path set    : matches plan
optimality  : confirmed (dual bound) (optimum: 45)

```

What each line checks:

- `schema: matches` — the certificate has the expected shape and version.
- `feed hash: matches` — the inventory has not changed since the certificate
  was issued.
- `plan hash: matches` — the certificate body has not been edited.
- `cut: valid` — every cuttable path is closed by at least one selected
  control; no cuttable path survives.
- `cost: 45 (matches plan)` — the recomputed cost of the selected controls
  equals the claimed cost.
- `path set: matches plan` — the paths cutproof now enumerates from the
  inventory are exactly the paths the certificate was built over.
- `optimality: confirmed (dual bound) (optimum: 45)` — the lower bound
  proves 45 is the optimum, not just a feasible cut.

`result: PASS` means every check above passed. With `--pubkey`, the Ed25519
signature is also verified; without it, verification still checks integrity
(hashes, cut, cost, paths) but not authenticity.

## 5. What a failure looks like

If the certificate is edited, `verify` fails with a specific message. Five
examples (see `tests/test_cert_tampering.py`):

| Tampering | verify result | Key message |
|---|---|---|
| Change a selected control | FAIL | `cut: INVALID`, "1 cuttable path(s) survive" |
| Remove a path from the certificate | FAIL | `path set: differs from plan`, "plan was built over 1 path(s); the feed now yields 2" |
| Change the total cost | FAIL | `cost: 45 (does not match plan)`, "plan claims cost 40, recomputed 45" |
| Change the signature | FAIL | "ed25519 signature does not verify" |
| Change the format version | FAIL | `schema: MISMATCH`, "plan must carry schema_version 2 and format 2" |

In all five cases `result: FAIL` and the exit code is non-zero, so a CI step
can gate on it.

## 6. Optimality: exact vs heuristic

cutproof solves the minimum cut exactly (branch-and-bound with a dual lower
bound). The greedy heuristic below is the initial incumbent the solver
computes before search; running it alone (budget of one search node) gives a
fast but possibly suboptimal answer.

| Graph | Accounts | Hosts | Shares | Controls | Paths | Exact cost | Heuristic cost | Gap | Exact time | Heuristic time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| small (inventory) | 2 | 1 | 1 | 2 | 2 | 45 | 45 | 0.0% | 0.0000 s | 0.0000 s |
| medium (synthetic) | 4 | 2 | 1 | 10 | 2 | 16 | 19 | 18.8% | 0.0000 s | 0.0000 s |

The heuristic is not optimal in the medium case: it returns cost 19 against the
exact optimum 16, an 18.8% gap. The exact solver closes that gap in the same
time on this size. On larger or denser feeds the exact search may take longer;
the gap is the price of stopping early.
