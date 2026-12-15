# cutproof

**The cheapest set of changes that closes every attack path in the enumerated scope. With a proof.**

[![CI](https://github.com/noahv10fox-byte/cutproof/actions/workflows/ci.yml/badge.svg)](https://github.com/noahv10fox-byte/cutproof/actions/workflows/ci.yml)
![Coverage](https://img.shields.io/badge/coverage-95%25-brightgreen)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Runtime dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

## Qué garantiza y qué no / What it guarantees and what it does not

**Garantiza / It guarantees**

- Que el corte elegido cubre **todos los caminos enumerados** con ese feed, ese alcance y esos topes. / The selected cut covers every enumerated path for that feed, scope and caps.
- Que el coste (o coste + riesgo aceptado) es mínimo **dentro de ese conjunto de caminos** cuando el plan termina con `optimal: true`, y emite una cota dual que un tercero puede comprobar. Si el presupuesto de búsqueda se agota, el plan dice `NOT PROVEN` y muestra la cota. / The cost (or cost + accepted risk) is minimal within that path set when the plan ends with `optimal: true`, with a dual bound a third party can check. If the search budget runs out, the plan says `NOT PROVEN` and reports the bound.
- Que los controles obligatorios y sus dependencias están seleccionados y pagados una sola vez. / Required controls and their dependencies are selected and paid once.
- Que el JSON lleva versión de esquema, hash del feed y hash del plan. / The JSON carries a schema version, feed hash and plan hash.

**No garantiza / It does not guarantee**

- **Completitud de la red.** Si `--max-paths` corta, si `--max-depth` corta, o si vence `--time-limit`, el plan es `scope_incomplete`. El resultado es óptimo **solo para los caminos vistos**, y el informe no lo llama "mínimo". / **Network completeness.** If a cap or the time limit stops enumeration, the plan is `scope_incomplete`; the result is optimal only for the paths that were seen, and the report does not call it a minimum.
- **Que el feed sea verdad.** cutproof no descubre la red. Si el feed omite una relación, el modelo la omite. / That the feed is true. cutproof does not discover the network; a missing relationship is a missing path.
- **Que un camino ciego se pueda cerrar.** Un camino con una arista sin control es un *blind spot*; se informa y nunca se cuenta como resuelto. / That a blind path can be closed. A path with an edge no control removes is a blind spot; it is reported and never counted as solved.
- **Que el riesgo esté calibrado.** La probabilidad y el impacto vienen del feed. cutproof calcula, no valida esas estimaciones. / That risk is calibrated. Probability and impact come from the feed; cutproof calculates, it does not validate those estimates.
- **Una prueba criptográfica de autoría.** Los hashes detectan cambios accidentales o ediciones simples; no son una firma. / A cryptographic proof of authorship. Hashes detect accidental or simple edits; they are not a signature.

---

`cutproof` reads an authorized posture feed, enumerates the paths from your entry identities to your crown jewels, and chooses the controls that close the paths at the lowest total cost. It solves the minimum-cost cut exactly over that enumerated set, then emits a certificate a reviewer can check.

A naive greedy remediation plan can be more expensive than the optimum, and it cannot tell you that it is optimal. `cutproof` can.

```text
$ python cutproof.py solve examples/posture.json --allow-residual
CUTPROOF — minimum-cost cut
==============================================================================
feed        : examples\posture.json
paths       : 10 total, 9 cuttable, 1 blind
enumeration : complete
controls    : 13 enabled, 0 excluded, 0 disabled
metric      : cost
status      : OPTIMAL (proven by dual bound)
cost        : 16
lower bound : 16
search      : 1 node(s), 0.000 s
scope       : incomplete
```

`scope: incomplete` is honest: one path has no available control and cannot be cut. The tool reports it instead of hiding it:

```text
Blind spots (report these, they cannot be cut with this catalog)
------------------------------------------------------------------------------
  u-svc-backup -> s-backups
    no control for: can_access_share:u-svc-backup->s-backups
```

`--allow-residual` makes the exit code ignore known blind spots. Without it, an incomplete scope exits `1`. A capped or timed-out enumeration always exits `1`, even with `--allow-residual`.

`--require-optimal` (solve) exits `1` unless the certificate is proven optimal (`optimal: true`). `--fail-on-verify` (verify) exits `1` on any problem or warning, for strict CI gates.

---

## Greedy is not enough: a small number

Take three paths and two controls:

| Control | Closes | Cost |
| --- | --- | ---: |
| `narrow` | paths 1 and 2 | 2 |
| `broad` | paths 1, 2 and 3 | 5 |

A naive greedy picks the best cost per newly covered path. `narrow` covers 2 paths for 2 (ratio 1); `broad` covers 3 for 5 (ratio 1.67). Greedy buys `narrow`, then must buy `broad` for path 3:

```text
greedy: narrow + broad = 7
cutproof: broad        = 5
saved:                  2  (29%)
```

The exact solver sees the whole instance, not one step at a time. `tests/test_greedy_gap.py` checks these numbers.

---

## Scope and safety

* This is **posture modeling**, not exploitation. It reads JSON, builds a graph, and computes.
* No network access, no authentication, no credential use, no payloads, no traffic.
* Every edge comes from the feed. The tool never assumes that "all domain users can reach all servers".
* Use it only on environments you are authorized to assess. Real posture feeds are sensitive: keep them out of git (the `.gitignore` excludes generated plans).
* The output is a remediation plan and a mathematical certificate, not an attack tool.

---

## Install

From a source checkout, nothing to install:

```bash
python cutproof.py solve examples/posture.json
```

As a command on your PATH (zero runtime dependencies):

```bash
pipx install .
# or
pip install .
cutproof --help
```

Requires Python 3.9+.

---

## Quickstart

```bash
# 1. What paths exist, and which controls could cut them?
cutproof analyze examples/posture.json

# 2. The exact cut for one sensitive share (complete scope, exits 0)
cutproof solve examples/posture.json --targets s-finance

# 3. The full example (one deliberate blind spot)
cutproof solve examples/posture.json --allow-residual

# 4. Show which control cuts each path
cutproof solve examples/posture.json --allow-residual --witness

# 5. "We will not do LAPS this quarter." Solve without it.
cutproof solve examples/posture.json --exclude c-laps-file01 --allow-residual

# 6. "The vendor already disables Maria's account." Keep it and optimise the rest.
cutproof solve examples/posture.json --require c-disable-maria --allow-residual

# 7. Minimise control cost plus accepted expected loss.
cutproof solve examples/risk.json --metric risk

# 8. Save the plan and prove it from scratch
cutproof solve examples/posture.json --allow-residual -o plan.json
cutproof verify examples/posture.json plan.json

# 9. Machine-readable analysis or plan
cutproof analyze examples/posture.json --json > inventory.json
cutproof solve examples/posture.json --json > plan.json

# 10. What does each control remove?
cutproof controls examples/posture.json
```

### Real use: SARIF and a severity gate / Uso real: SARIF y un umbral

SARIF 2.1.0 is the machine format that GitHub code scanning reads. Each finding
carries a level: a blind path is `error`, an accepted risk is `warning`.

```bash
# The SARIF document, the same one the Action uploads
cutproof solve examples/realistic-network.json --format sarif -o cutproof.sarif
# exit 1: two blind paths, both level "error"

# Gate the step on a level: only a result at that level or higher fails it
cutproof solve examples/realistic-network.json --format sarif --fail-on high; echo $?
# 1  (two errors)
cutproof solve examples/realistic-network.json --format sarif --fail-on critical; echo $?
# 0  (no result is critical)
```

One result of that file, with the path that has no control:

```json
{
  "ruleId": "cutproof/blind-path",
  "level": "error",
  "message": {
    "text": "Blind path (no control): helpdesk -> helpdesk-admins -> hr-share; uncuttable edges: can_access_share:helpdesk-admins->hr-share"
  },
  "properties": {
    "path": ["helpdesk", "helpdesk-admins", "hr-share"],
    "uncuttable": ["can_access_share:helpdesk-admins->hr-share"]
  }
}
```

`--fail-on` also gates a saved plan, through `verify`:

```bash
cutproof solve examples/posture.json --allow-residual -o plan.json
cutproof verify examples/posture.json plan.json --fail-on low; echo $?
# 1  the plan has no signature: the warning "sin firma: solo integridad" is low
cutproof verify examples/posture.json plan.json --fail-on high; echo $?
# 0  no problem, only that warning
```

And a saved plan can be the reference for the next run, so a worse result fails
the build:

```bash
cutproof solve feed.json --plan-out baseline.plan.json
cutproof solve feed.json --baseline baseline.plan.json --format sarif -o cutproof.sarif
# exit 1, and on stderr:
# cutproof: regression against baseline baseline.plan.json: blind paths 0 -> 1
```

### Validate an inventory

The schema is `schema/inventory.schema.json`. The command reports the exact
field path and the reason:

```bash
cutproof validate examples/realistic-network.json
# valid: examples/realistic-network.json

cutproof validate examples/posture.json --json
```

A schema-valid inventory is also checked for semantic errors (dangling ids,
unknown control types, and so on). Exit codes: `0` valid, `1` invalid, `2` bad
JSON or unreadable file.

### Realistic example and case study

`examples/realistic-network.json` is a 14-node network: a web entry, a VPN
entry, a backup service account, a domain controller, and two sensitive shares.
It has cuttable paths and paths with no solution (blind spots).

```bash
# One share with a complete, proven cut (cost 32)
cutproof solve examples/realistic-network.json --targets finance-share

# All targets: a cut plus two blind paths (exit 1)
cutproof solve examples/realistic-network.json

# A single-file HTML report with no external dependencies
cutproof solve examples/realistic-network.json --targets finance-share -o plan.json
cutproof report plan.json --format html -o report.html
```

See [`docs/case-study.md`](docs/case-study.md) for the full problem, the exact
output, the SARIF result and what the numbers mean.

See [`docs/limits.md`](docs/limits.md) for what cutproof does not model.

The same analysis as a library:

```python
from cutproof import load_feed, default_starts, default_targets, solve_feed

feed = load_feed("examples/posture.json")
run = solve_feed(
    feed,
    default_starts(feed),
    default_targets(feed),
    require=["c-disable-maria"],
    exclude=["c-segment-file01"],
)
print(run.total_cost, run.lower_bound, run.result.proof)
for path, control_id in run.witness:
    print(control_id, "covers", " -> ".join(path.nodes))
```

---

## The model

### Nodes and edges

Four node kinds: `account`, `host`, `group`, `share`. Six edge types, all derived from feed fields:

| Edge | From → to | Feed field |
| --- | --- | --- |
| `member_of` | account → group | `groups[].members` |
| `nested_group` | group → group | `groups[].members` |
| `can_reach_host` | account → host | `hosts[].reachable_accounts` |
| `local_admin_on` | account → host | `hosts[].local_admin_accounts` |
| `can_access_share` | account or group → share | `shares[].allowed_accounts` / `allowed_groups` |
| `admin_access_share` | account → share | derived: local admin of the share's host |

`admin_access_share` keeps `provenance`: it exists only because a specific `local_admin_on` edge exists. Remove the base edge and the derived edge disappears. That is why rotating a local admin password closes the share paths it created.

### Paths and incomplete scope

A path is a **simple** path: no repeated nodes, at least one edge, ending at the first target it reaches. Enumeration has hard caps:

* `--max-paths` (default 2000, hard maximum 20 000)
* `--max-depth` (default 12, hard maximum 64)
* `--time-limit` (default 10 s; the same budget covers enumeration and search)

When a cap or the clock stops enumeration, the plan marks `truncated`, `depth_limited` or `timed_out`, sets `scope_incomplete: true`, and the text report says **"best cut (incomplete path scope)"**. It never calls that result a minimum over the network. The solver is still exact over the paths it saw; it does not claim the paths it did not see.

The hard path limit is deliberate. A graph with 100 000 paths is rejected before it can consume unbounded memory. A slow enumeration that reaches the time limit returns a clear `TIMEOUT` status instead of hanging.

### Controls and dependencies

A control is a remediation unit with an integer cost. It removes a specific set of edges, including derived edges. A control that matches no current edge is allowed but does nothing.

| Type | Parameters | Removes |
| --- | --- | --- |
| `disable_account` | `account` | every outgoing edge of the account |
| `remove_membership` | `account`, `group` | the `member_of` edge |
| `remove_nested_group` | `member`, `parent` | the `nested_group` edge |
| `remove_reach` | `account`, `host` | the `can_reach_host` edge |
| `segment_host` | `host` | reach **and** local-admin use of the host |
| `remove_local_admin` | `account`, `host` | one `local_admin_on` assignment and its derived share access |
| `rotate_local_admin` | `host` | every reused local-admin login to the host and its derived share access |
| `remove_share_access` | `principal`, `share` | one ACL edge (principal may be an account or a group) |

A control may declare `requires: ["other-control"]`. Selecting it selects the whole transitive dependency closure, and every control is paid once. Cycles are allowed and closed. If a dependency is disabled or excluded, the dependent control is unavailable and the solve fails with a clear error. `--require` expands to the closure too.

```json
{
  "id": "c-disable-contractor",
  "type": "disable_account",
  "account": "u-contractor",
  "cost": 40,
  "requires": ["c-rotate-vpn"]
}
```

If every edge of a path can be removed by some enabled control, the path is **cuttable**. If at least one edge has no control, the path is a **blind spot**: no combination of controls can close it. Blind spots are reported separately and never counted as solved.

### Risk as expected loss

`--metric cost` (default) requires every cuttable path to be closed and minimises control cost. `--metric risk` adds a synthetic option to leave a path open and pay its expected loss:

```text
risk(path) = start_probability[start]
          × product(edge_probability[edge type])
          × impact[target]
```

The objective becomes:

```text
minimise  sum(control cost) + sum(risk of accepted paths)
```

The solver is the same weighted hitting-set solver. Risk values are exact rationals; cutproof scales them by a common denominator and keeps integer arithmetic internally. A control that costs less than the risk it removes is selected; otherwise the plan accepts the risk and reports it. Blind paths are still reported; they are not silently "accepted".

Risk inputs live at the top level of the feed:

```json
"risk": {
  "start_probability": {"u-contractor": 0.5},
  "edge_probability": {"can_access_share": 1.0},
  "impact": {"s-payroll": 200}
}
```

Every start used by a path needs a `start_probability`; every target needs an `impact`. A missing edge-type probability means 1.0. The example in `examples/risk.json` has one path with risk 100 and a control for 40.

---

## Exactness: how the proof works

Let `C(p)` be the controls that cut at least one edge of path `p`, and `cost(c)` the cost of control `c` (scaled risk for accepted paths). Choosing a cut is this integer program:

```text
min   Σ cost(c) · x[c]
s.t.  Σ x[c] over c ∈ C(p)  ≥  1     for every cuttable path p
      x[c] ≤ x[d]                    for every dependency c requires d
      x[c] ∈ {0, 1}
```

Its linear-programming dual is:

```text
max   Σ y[p]
s.t.  Σ y[p] over p hit by c  ≤  cost(c)     for every control c
      y[p] ≥ 0
```

Every feasible dual solution is a **lower bound** on any cut, including a dependency-constrained cut (dependencies only remove feasible solutions). The solver builds a bound by raising `y[p]` for an uncovered path until one control that hits it becomes tight. It tries several deterministic path orders and keeps the best bound. If the incumbent cut costs the same as this bound, the cut is optimal.

All costs and dual values are exact rationals or scaled integers, so equality is real equality, not a floating-point coincidence.

### The algorithm

1. Enumerate paths and build one bitmask per control (the set of paths it hits).
2. For plain instances: force a control when a path has one candidate; drop dominated controls; build a greedy incumbent; branch and bound with the dual bound.
3. For instances with dependencies: branch on dependency-closed selections; selecting a control adds its whole closure and pays only new controls. The dual bound is still valid.
4. For risk: add one synthetic control per path with cost equal to the path risk; it covers only that path.
5. Emit one witness control per covered path, accepted-risk rows, and the dual certificate.

Random tests compare the solver against brute force over subsets, including random dependency DAGs. The certificate verifier has its own search and never imports the solver.

### When it cannot prove optimality

The problem is NP-hard. The search has `--budget-nodes` (default 200,000) and `--time-limit` (default 10 s). If both are exhausted before the bound meets the incumbent, the status is:

```text
status : NOT PROVEN (search budget exhausted)
```

The chosen controls are still a valid cut, and the lower bound still tells you how far the result can be from optimal. Increase the budget or narrow the scope.

---

## Constraints: exclude, require and depend

Real remediation has constraints. `cutproof` optimises under them and proves optimality **under the same constraints**.

```bash
# LAPS is not available this quarter.
cutproof solve posture.json --exclude c-laps-file01

# These controls are already decided; optimise everything else.
cutproof solve posture.json --require c-disable-maria --require c-remove-admin-membership
```

* `--exclude ID` removes a control from the catalog. It cannot appear in the solution.
* `--require ID` keeps a control in the solution. Its cost is paid up front, the paths it covers are removed, and the rest is solved exactly. Its `requires` closure is included.
* A control cannot be both required and excluded; this exits `2`.
* A remaining control that requires an excluded control makes the instance invalid; this exits `2`.
* Costs and lower bounds include required controls.
* The plan records both lists under `settings`, so `verify` rebuilds the same rules.

---

## Verifying a plan, without trusting the solver

A plan is a claim. `verify` re-derives everything from the feed with `certify.py`, which **does not import the solver**:

```bash
cutproof solve examples/posture.json --allow-residual -o plan.json
cutproof verify examples/posture.json plan.json
```

```text
CUTPROOF — plan verification
==============================================================================
plan        : plan.json
paths       : 10 checked, 1 residual
result      : PASS
schema      : matches
feed hash   : matches
plan hash   : matches
cut         : valid
cost        : 16 (matches plan)
path set    : matches plan
optimality  : confirmed (dual bound) (optimum: 16)
```

It checks:

1. **Schema**: `schema_version` is `"1.0"` and `format` is `2`.
2. **Feed hash**: SHA-256 of the canonical feed JSON matches `feed_sha256`.
3. **Plan hash**: SHA-256 of the plan body (without `plan_sha256`) matches; an edited plan fails.
4. **Scope**: the path count and caps match; a complete-scope claim over a capped or timed-out enumeration fails.
5. Selected controls exist, are enabled, respect `require` / `exclude`, and all their `requires` are selected.
6. **Every cuttable path is cut or its risk is accepted.** Surviving paths are printed as counterexamples.
7. **Cost** equals selected controls plus accepted risk, exactly.
8. **Dual certificate**: every load respects its control cost; `lower_bound = required_cost + forced_cost + sum(y)`.
9. If the dual bound is not tight, an **independent branch and bound** inside `certify.py` confirms no cheaper cut. It has its own time and node budget; if it cannot finish, verification fails unless `--allow-unconfirmed` is used.

The verifier needs no third-party packages and no solver import. Its instance builder (`instance.py`) is shared for path, dependency and risk semantics, but the search code is separate.

The plan includes `feed_sha256`, `plan_sha256` and `schema_version`. Hashes are integrity checks, not signatures: anyone can recompute them after an edit. Use a signed release if you need authorship.

`verify` reads the plan as a manifest before it starts. An empty file, an empty
object, a duplicate key, text that is not JSON (YAML, for example), a missing
`schema_version` and a `schema_version` of another major exit `2` with
`[PLAN_MANIFEST]` or `[PLAN_JSON]` and a message that says what to do. /
`verify` lee el plan como manifiesto antes de empezar: fichero vacío, objeto
vacío, clave duplicada, texto que no es JSON, `schema_version` ausente o de otro
major salen con `2` y un mensaje que dice qué hacer.

### `--fail-on LEVEL`

By default the verdict decides: `0` when the plan verifies, `1` when it does
not. `--fail-on` replaces that with a severity threshold:

| Finding | Severity |
| --- | --- |
| a verification problem, for example a plan that claims a cost it does not have | `high` |
| a verification warning, for example `sin firma: solo integridad` | `low` |

So `--fail-on high` exits `1` only for a problem. No finding is `critical` today,
so `--fail-on critical` never triggers on its own. An unsigned plan always
carries the low warning `sin firma: solo integridad`, so `--fail-on low` fails
for it; sign the plan to clear it. `--fail-on` and `--fail-on-verify` do not
combine: when `--fail-on` is given, only its threshold decides. / Con
`--fail-on` solo decide el umbral. Un plan sin firma siempre tiene el aviso
`sin firma: solo integridad`, que es `low`.

```bash
cutproof verify examples/posture.json plan.json --fail-on high
```

The exit codes of every command are listed in [Exit codes](#exit-codes--códigos-de-salida).

---

## JSON plan

`--json` and `-o FILE` emit the same object:

```json
{
  "tool": "cutproof",
  "format": 2,
  "schema_version": "1.0",
  "fingerprint": "e59dd1e5c84c9af9e8412f17e014c5020c70ba7f5d4534e009a19203b9c0145d",
  "feed_sha256": "8c29c163e37e2b7184091d8e775947ff01468cbc9e159cb1436a97d6c97b892e",
  "settings": {
    "starts": ["u-admin", "u-juan", "u-maria", "u-svc-backup"],
    "targets": ["g-domain-admins", "g-server-admins", "s-backups", "s-finance"],
    "max_paths": 2000, "max_depth": 12,
    "budget_nodes": 200000, "time_limit": 10.0,
    "exclude": [], "require": [], "metric": "cost"
  },
  "status": "optimal",
  "optimal": true,
  "proof": "bound",
  "total_cost": 16,
  "lower_bound": "16",
  "scope_incomplete": false,
  "scope_complete": false,
  "paths": {"total": 10, "cuttable": 9, "blind": 1,
            "truncated": false, "depth_limited": false,
            "timed_out": false, "accepted": 0},
  "selected": [{"id": "c-laps-file01", "type": "rotate_local_admin",
                "cost": 2, "requires": [],
                "removes_edges": 8, "covers_paths": 4}],
  "accepted": [],
  "accepted_risk": "0",
  "required": [],
  "certificate": {
    "lower_bound": "16",
    "required_cost": 0,
    "forced_cost": 2,
    "solver_lower_bound": "16",
    "dual_paths": [
      {"path": ["u-admin", "s-backups"], "edges": ["admin_access_share:u-admin->s-backups"], "y": "1"}
    ],
    "dual_paths_total": 5,
    "dual_loads": [
      {"control": "c-remove-admin-membership", "kind": "control", "load": "6", "cost": 6}
    ]
  },
  "witness": [
    {"path": ["u-juan", "s-backups"],
     "edges": ["admin_access_share:u-juan->s-backups"],
     "covered_by": "c-laps-file01"}
  ],
  "blind_spots": [{"path": ["u-svc-backup", "s-backups"],
                   "uncuttable": ["can_access_share:u-svc-backup->s-backups"]}],
  "plan_sha256": "…"
}
```

`dual_paths` is complete in the real plan, not sampled: a verifier needs every `y[p]` to check the bound. The snippet above abbreviates the dual path and witness arrays for readability; `dual_paths_total` records the real count. Witness and blind-spot arrays are capped in the JSON for size and carry total counts. `analyze --json` returns the graph/path inventory plus each control's `requires`, `removes_edges` and `covers_paths`.

---

## Feed format

The feed extends the familiar posture shape with `controls` and optional `risk`:

```json
{
  "accounts": [{"id": "u-juan", "name": "juan"}],
  "hosts": [{
    "id": "h-file01",
    "name": "FILE01",
    "reachable_accounts": ["u-juan", "u-maria"],
    "local_admin_accounts": ["u-juan", "u-maria"]
  }],
  "groups": [{"id": "g-users", "name": "USERS", "members": ["u-maria", "g-helpdesk"]}],
  "shares": [{
    "id": "s-finance",
    "path": "\\\\FILE01\\finance",
    "host": "h-file01",
    "allowed_accounts": ["u-maria"],
    "allowed_groups": ["g-users"],
    "permissions": "read_write",
    "sensitive": true
  }],
  "controls": [
    {"id": "c-laps-file01", "type": "rotate_local_admin", "host": "h-file01", "cost": 2},
    {"id": "c-share-finance", "type": "remove_share_access",
     "principal": "u-maria", "share": "s-finance", "cost": 1,
     "requires": ["c-laps-file01"]}
  ],
  "risk": {
    "start_probability": {"u-juan": 0.2},
    "impact": {"s-finance": 100000}
  }
}
```

Everything is validated before analysis: duplicate JSON keys, NaN/Infinity, duplicate ids, dangling references, wrong node kinds, missing control parameters, non-integer costs, non-regular feed files, symlinks, oversized files, too many controls and caps outside their hard limits all fail with a `[FEED_*]` error and exit code `2`.

Default scope:

* **Starts:** every account.
* **Targets:** high-privilege groups (`is_high_privilege`), sensitive shares (`sensitive`) and any node tagged `crown_jewel`.
* `starts` / `targets` can also be declared at the top level of the feed, or overridden with `--starts` / `--targets`.

The example in `examples/posture.json` is fictional and contains one deliberate blind spot. `examples/risk.json` is fictional and shows expected-loss acceptance.

---

## Limits / Límites

Hard caps and what happens when you reach them:

| Limit | Value | What happens at the limit |
| --- | ---: | --- |
| Simple paths per run | 2000 by default, 20 000 hard | `scope_incomplete`; the cut is optimal only for the paths seen |
| Path depth | 12 by default, 64 hard | `depth_limited`; the same warning and exit `1` |
| Time for enumeration and search | 10 s by default | `timed_out`; exit `1`, even with `--allow-residual` |
| Search nodes | 200 000 by default | status `NOT PROVEN`; the cut is valid, the bound is not tight |
| Controls per feed | 500 | the parser rejects the feed, exit `2` |
| Entities per feed | 250 000 | the parser rejects the feed, exit `2` |
| Feed file size | 16 MB | the parser rejects the feed, exit `2` |
| Plan file size for `verify` | 8 MB | exit `2` before reading it |
| Control cost | one integer | no currency, no split between effort and downtime |
| Edge probability | one value per edge type | no per-edge override |
| Completeness | over the enumeration only | a missing feed edge is a missing path |
| Authorship | SHA-256 hashes | not a signature; use `--pubkey` for that |

* **Simple paths only.** Cycles are not attack paths in this model.
* **Completeness is over the enumeration.** A dense graph can hit a cap; the plan says so and refuses to claim a complete scope.
* **At most 500 controls**, and they remove whole edges. Controls that only reduce risk without removing access (for example, adding logging) are not modeled as cuts.
* **Edge probabilities are per edge type.** The current feed shape does not carry per-edge probability overrides. This is a coarse model; do not present it as a calibrated loss estimate.
* **Integer control costs.** Costs are relative effort, not currency; use whatever unit your team budgets in.
* **One control catalog per feed.** What-if work is done with `--exclude`, `--require`, or by saving a plan and treating it as the next baseline.
* **Useless controls.** A control that removes no edge in the current graph is reported in `useless_controls` (JSON) and in the text output, so you can drop it from the catalog.
* **Redundant controls.** A control whose removed edges are already covered by another control of equal or lower cost is reported in `redundant_controls` (JSON) and in the text output, so you can keep only the cheaper one.
* **Invalid controls.** A control with an unknown type, a negative cost, or a parameter that points at a node that does not exist is reported in `invalid_controls` (JSON) and in the text output, so the catalog can be cleaned up.
* **Isolated nodes.** A node declared in the inventory but with no incident edge is reported in `isolated_nodes` (JSON) and in the text output, so the inventory can be cleaned up.
* **Choke points.** Nodes and edges that sit on the most enumerated paths are reported in `node_choke_points` and `edge_choke_points` (JSON) and in the text output, with their path counts, so the relationships and identities that carry the most routes can be prioritised first.
* **Hashes are integrity checks.** They are not signatures and do not prove who produced a plan.

---

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m pytest --cov=cutproof --cov-fail-under=93
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

The suite includes:

* Two 300-case Hypothesis properties: random small abstract instances (including dependency DAGs) and random small posture feeds, both compared with brute force.
* An optional `pytest -m slow` comparison with an ILP solver (`pip install -e ".[ilp]"`); it is skipped when PuLP is absent.
* Hostile-feed tests: duplicate keys, NaN/Infinity, mixed types, directories, symlinks and the hard path cap.
* A deterministic timeout test for enumeration and a `TIMEOUT` report test.
* Certificate tests for schema, feed hash, plan hash, dependencies, accepted risk and an independent-search confirmation when the dual bound is not tight.
* A test that `certify.py` has no import of the solver.
* The greedy comparison from the section above.

CI runs `ruff check`, `ruff format --check`, `mypy`, and pytest with a 93% coverage floor on Python 3.9, 3.11 and 3.13. A separate `security` job runs `bandit` on `src/cutproof` and `pip-audit` on the installed dependencies. See [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Dependabot opens weekly pull requests for both `pip` and `github-actions`.

Layout:

```text
src/cutproof/
├── models.py      Edge, Path, Control
├── feed.py        load, validate, risk model, hashes
├── graph.py       edge construction and provenance
├── controls.py    control catalog and expansion
├── paths.py       bounded simple-path enumeration with timeout
├── instance.py    shared instance builder (no solver)
├── solver.py      dependencies, risk, dual bound, branch and bound
├── fingerprint.py stable hashes for instances and plans
├── certify.py     independent verification (no solver import)
├── report.py      text and JSON output
└── cli.py         subcommands and exit codes
```

See [AGENTS.md](AGENTS.md) for the short command list, [SECURITY.md](SECURITY.md) for the threat model, and [CHANGELOG.md](CHANGELOG.md) for release history.

---

## License

MIT. See [LICENSE](LICENSE).

## Risk interval (Monte Carlo) / Intervalo de riesgo (Monte Carlo)

The risk interval runs 10,000 samples per accepted finding. Probability is drawn
from a truncated normal around the feed value; impact from a uniform band around
the feed value. The report gives p5, p50 and p95 of total cost. The default
seed is 42; use `--seed` for a different draw and `--samples` to change the count.
Two runs with the same seed print the same numbers.

El intervalo de riesgo ejecuta 10.000 muestras por hallazgo aceptado. La
probabilidad se toma de una normal truncada alrededor del valor del feed; el
impacto, de una banda uniforme. El informe da p5, p50 y p95 del coste total.
La semilla por defecto es 42; use `--seed` y `--samples`.


## Coverage gaps (justified) / Huecos de cobertura (justificados)

- `src/cutproof/__main__.py`: entry point, only runs as a script (pragma no cover).
- Defensive `except` branches in the CLI and verifier that require a broken
  filesystem or a missing optional dependency; exercised manually, not in CI.
- Platform-specific code paths (symlink handling on Windows) skipped on
  non-POSIX systems.


## Performance / Rendimiento

Measured on: Intel64 Family 6 Model 151, AMD64, Python 3.10.11, Windows.

| Nodes (approx.) | Paths | Time (s) | Peak memory (MB) |
|---|---|---:|---:|
| 30 | 10 | 0.001 | 0.06 |
| 300 | 100 | 0.031 | 0.30 |
| 999 | 333 | 0.315 | 0.92 |

All runs stay well under 5 seconds for 1000 nodes; no bottleneck fix was needed.

## Diff / Diferencial

Compare two plan JSON files:

```bash
python cutproof.py diff plan_a.json plan_b.json
python cutproof.py diff plan_a.json plan_b.json --format json --fail-on new
```

`--fail-on new` exits with code 1 when a new finding appears.

## Key generation / Generación de claves

```bash
python cutproof.py keygen --out keys/
python cutproof.py solve feed.json --sign-key keys/cutproof.key -o plan.json
python cutproof.py verify feed.json plan.json --pubkey keys/cutproof.pub
```

The private key file is created with mode 600 when the OS supports it.


## Diff with threshold and by-type / Diferencial con umbral y por tipo

```bash
python cutproof.py diff plan_a.json plan_b.json --risk-delta 5 --fail-on regression
python cutproof.py diff plan_a.json plan_b.json --format json
```

- `--risk-delta N`: a risk change only counts when |delta| > N.
- `--fail-on regression`: fails when findings worsen, not only when new ones appear.
- The report shows counts by finding type (target) for new and resolved findings.
- `--format markdown` (alias `md`) prints a table you can paste into a pull
  request or a ticket. `--out FILE` writes the diff to a file instead of stdout,
  for any format.

```bash
python cutproof.py diff old.json new.json --format markdown --out diff.md
```

## Dense benchmark / Banco denso

Measured on: Intel64 Family 6 Model 151, AMD64, Windows, Python 3.10.11. Graphs are dense (cross-reach, nested groups, local admins). Enumeration is capped at 2000 paths by default; `scope_complete` reports whether the whole space was covered.

| Units | Nodes (approx.) | Paths | Time (s) | Peak memory (MB) | Complete |
|---:|---:|---:|---:|---:|:---|
| 25 | 100 | 515 | 0.018 | 0.63 | no |
| 50 | 200 | 1140 | 0.053 | 1.27 | no |
| 75 | 300 | 1765 | 0.106 | 1.81 | no |
| 125 | 500 | 2000 (cap) | 0.195 | 2.72 | no |
| 250 | 1000 | 2000 (cap) | 0.510 | 4.29 | no |

The bottleneck is path enumeration, not the solver. Dense graphs explode the number of simple paths; the caps keep it bounded and report `scope_incomplete`. Time stays under 5 s; growth is roughly linear in the capped range.

## Large inventories / Inventarios grandes

`bench/bench_large.py` builds synthetic inventories with 1k, 10k and 50k nodes. The full table is in [`bench/RESULTS.md`](bench/RESULTS.md).

| Nodes | Controls | Paths | Time (s) | Peak memory (MB) |
|---:|---:|---:|---:|---:|
| 1,000 | 25 | 200 | 0.02 | 0.6 |
| 10,000 | 250 | 2,000 | 1.65 | 6.1 |
| 50,000 | 250 | 2,000 | 1.71 | 8.8 |

Accounts make up most of these inventories; hosts, shares and controls stay fixed. Between 10k and 50k nodes the time and the memory barely change, because the path cap and the control count set the work, not the node count. To stress the solver, add controls and paths, not nodes.

## Using cutproof in client CI / Uso en la CI del cliente

```yaml
- name: cutproof diff
  run: |
    python cutproof.py solve posture_before.json --metric risk --format json > before.json
    python cutproof.py solve posture_after.json --metric risk --format json > after.json
    python cutproof.py diff before.json after.json --fail-on regression --risk-delta 5
```

## Limits / Límites

- The cut is optimal only over the enumerated paths. A capped, depth-limited or
  timed-out enumeration is a best cut, never a global minimum.
- Risk inputs are estimates; the interval reflects input uncertainty, not model
  error. Blind (uncuttable) paths are reported, never silently accepted.
- Verification confirms integrity, not authenticity, unless `--pubkey` is given.
- Target size: inventories up to about 50k nodes and 500 controls, with the
  default 2000-path cap. cutproof does not pursue larger sizes: it does not
  target 250k+ node inventories, feeds over 16 MB, or a complete enumeration
  of dense graphs. The parser rejects the hard limits (500 controls, 250k
  entities, 16 MB) and the caps keep every other run bounded. No run is
  promised to finish inside a fixed time on a dense graph. / Tamaño objetivo:
  inventarios de hasta unos 50k nodos y 500 controles, con el tope de 2000
  caminos. No se persiguen tamaños mayores (250k+ nodos, feeds de más de
  16 MB, enumeración completa de grafos densos); el parser rechaza los límites
  duros y los topes acotan el resto.

Threats, guarantees and the parts cutproof leaves to you are in
[docs/security-model.md](docs/security-model.md): manipulated inventory, forged
plan and compromised key. / Amenazas, garantías y lo que queda en tu lado están
en [docs/security-model.md](docs/security-model.md).

## GitHub integration (SARIF)

cutproof can emit SARIF 2.1.0 for GitHub code scanning:

```bash
cutproof solve feed.json --format sarif -o cutproof.sarif
```

The output uses schema version 2.1.0 (one rule per finding type: blind path, accepted risk, incomplete scope, verify failure/warning) and points at the inventory file.

A ready-to-use composite action is provided in `action.yml`. Copy this file to
`.github/workflows/cutproof.yml` and change `feed`:

```yaml
name: cutproof

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read
  security-events: write   # the action uploads the SARIF itself

jobs:
  attack-paths:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Analyze the attack paths
        uses: noahv10fox-byte/cutproof@v0.26.0
        with:
          feed: security/feed.json
          version: "0.26.0"
          fail-on: high          # a blind path (level error) fails the step

      - name: Keep the plan for the next run
        uses: actions/upload-artifact@v4
        with:
          name: cutproof-plan
          path: cutproof.plan.json
          if-no-files-found: error
```

The action installs cutproof from the release wheel (or from the tag when the
wheel is missing), runs `solve --format sarif --plan-out cutproof.plan.json`,
and uploads the result with `github/codeql-action/upload-sarif`. No checkout of
this repository is needed. The findings appear under **Security > Code
scanning**, one rule per finding type.

To fail on a regression against a plan you accepted before, store that plan in
the repository and add a second step with the same action:

```yaml
      - name: Fail when the cut costs more or more paths are blind
        uses: noahv10fox-byte/cutproof@v0.26.0
        with:
          feed: security/feed.json
          baseline: security/baseline.plan.json
          fail-on-regression: "true"
```

Five inputs, all optional except `feed`:

| Input | Default | Meaning |
| --- | --- | --- |
| `feed` | `examples/inventory.json` | Path to the cutproof feed JSON. Required. |
| `version` | `latest` | cutproof version to install from its GitHub release. |
| `fail-on` | `""` (the solve default, `blind`) | `blind` or `never`: the exit policy of `solve`. `low`, `medium`, `high` or `critical`: the step exits 1 only when the SARIF has a result of that severity or higher. `error` counts as high, `warning` as medium and `note` as low. |
| `fail-on-regression` | `false` | `true` makes the step exit 1 when the cost or the blind-path count is worse than `baseline`. |
| `baseline` | `""` | Previous plan JSON for the regression check. |

## Finding rules / Reglas de hallazgo

Every finding cutproof can report has a rule id, the same id that appears in
the SARIF output. There are five:

```bash
cutproof rules                  # one line per rule, sorted by id
cutproof rules --format json    # id, name, severity, applies_to, summary
cutproof rules --format markdown > docs/rules.md   # regenerate the doc
```

`explain` gives the full sheet of one rule: why it fires, how to fix it, and two
feeds, one that fires the rule and one that does not.

```bash
cutproof explain --rule cutproof/blind-path
cutproof explain --rule cutproof/blind-path --json
```

`solve --fail-on low|medium|high|critical` uses the same levels on its own
SARIF: the run exits `1` only when a result reaches the level. `blind` and
`never` stay as they were. / `solve` acepta los mismos cuatro niveles sobre su
SARIF.

An unknown id exits `2` and prints the known ids. The catalogue is generated
from `src/cutproof/rules.py`; the full page is [docs/rules.md](docs/rules.md)
and a test fails when the page and the command disagree. cutproof reads
inventories, not source code, so `applies_to` names the entity kinds (path,
control, host, plan) and not programming languages. / Cada hallazgo tiene su
regla y las cinco están en [docs/rules.md](docs/rules.md).

## Baseline y regresiones / Baseline and regressions

A plan you accept today can be the reference for the next run.

```bash
# Save the plan you accept, next to any other output
cutproof solve feed.json --plan-out baseline.plan.json

# Next run: fail when the cut costs more or the blind paths grow
cutproof solve feed.json --baseline baseline.plan.json -o plan.json
# exit 1: regression, with the old and the new value on stderr
```

* `--plan-out FILE` writes the plan JSON even when another format is the main
  output. Use it with `--format sarif`: you get the SARIF for code scanning and
  the plan for the next comparison.
* `--baseline FILE` compares the new plan with an earlier plan. A regression is
  a higher `total_cost` or more `paths.blind`. The exit code is `1` when either
  value is worse, and `0` when it is equal or better.
* A baseline that is not a plan, or that does not exist, exits `2`.
* In the GitHub Action, set `fail-on-regression: "true"` and `baseline` to the
  saved plan. Without `baseline` the step exits `2`.

```yaml
      - uses: noahv10fox-byte/cutproof@v0.26.0
        with:
          feed: path/to/feed.json
          baseline: cutproof.plan.json
          fail-on-regression: "true"
```

## HTML report / Informe HTML

```bash
cutproof solve feed.json -o plan.json
cutproof report plan.json --format html -o report.html
cutproof report plan.json --format html --theme dark -o report-dark.html
```

The HTML is a single file with no external dependencies. It shows status, total cost, lower bound, selected cuts, and the verify command. `--theme light` (default) keeps the light page; `--theme dark` uses the dark palette.

## Exit codes / Códigos de salida

| Code | Meaning | Example |
| ---: | --- | --- |
| `0` | the command finished and the result is as claimed | `cutproof solve examples/inventory.json --json` (complete scope, no blind path) |
| `1` | a worse result: a blind path, a failed verification, a worse baseline | `cutproof solve examples/realistic-network.json` (a cut plus two blind paths) |
| `2` | bad input or bad arguments: bad feed, bad plan manifest, unknown rule id | `cutproof explain --rule cutproof/nope` |

`3` is a separate code for one case only: `verify --pubkey` with a signature
that does not match the plan. A missing signature with `--pubkey` exits `2`. /
`3` solo aparece con `verify --pubkey` y una firma que no coincide.

## How to read a plan / Cómo leer un plan

A plan JSON is the audit trail of one solve. The most useful fields are:

- `total_cost`: the minimum cost found.
- `selected`: the controls to deploy, with their cost and the paths each closes.
- `blind`: attack paths that no enabled control closes (residual risk).
- `accepted`: paths left open on purpose, with their accepted risk.
- `forced`: controls forced by reduction rules.
- `lower_bound` and `total_cost`: when they match, the result is proven optimal.

Example: with `examples/inventory.json`, the plan has `total_cost: 45`, two
selected controls (`revoke-alice` cost 5 and `disable-svc` cost 40) and no
blind path. If you remove every control, the same path becomes `blind` and
`total_cost` is 0.

## Publish a version / Publicar una versión

1. Update `version` in `pyproject.toml` and add a `CHANGELOG.md` entry.
2. Commit and push to `main`.
3. Create and push a tag `vX.Y.Z`. The `Release` workflow builds the wheel
   and sdist and attaches them to the GitHub release.

## Suggested GitHub topics / Temas sugeridos para GitHub

`attack-path`, `attack-graph`, `security`, `hardening`, `sarif`, `certificate`, `graph`, `python`, `cli`, `devsecops`


<!-- self-test trigger -->
