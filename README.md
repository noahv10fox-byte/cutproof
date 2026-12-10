# cutproof

**The cheapest set of changes that closes every attack path. With a proof.**

[![CI](https://github.com/noahv10fox-byte/cutproof/actions/workflows/ci.yml/badge.svg)](https://github.com/noahv10fox-byte/cutproof/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Runtime dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

`cutproof` reads an authorized posture feed, enumerates the paths from your entry identities to your crown jewels, and chooses the controls that close **all** of them at the lowest total cost. It does not rank edges by hand. It solves the minimum-cost cut exactly, then emits a certificate that a reviewer can check.

A greedy remediation plan can be more expensive than the optimum, and it cannot tell you that it is optimal. `cutproof` can. When the instance is hard, it says how far the result can be from optimal instead of pretending.

```text
$ python cutproof.py solve examples/posture.json --allow-residual
CUTPROOF — minimum-cost cut
==============================================================================
feed        : examples\posture.json
paths       : 10 total, 9 cuttable, 1 blind
enumeration : complete
controls    : 13 enabled, 0 excluded, 0 disabled
status      : OPTIMAL (proven by dual bound)
cost        : 16
lower bound : 16
search      : 1 node(s), 0.000 s
scope       : incomplete

Selected controls
------------------------------------------------------------------------------
  ID                           TYPE                   COST  PATHS
  c-laps-file01                rotate_local_admin        2      4
  c-remove-admin-membership    remove_membership         6      1
  c-remove-maria-membership    remove_membership         5      1
  c-remove-share-admin-backups remove_share_access       1      1
  c-remove-share-admin-finance remove_share_access       1      1
  c-remove-share-maria-finance remove_share_access       1      1

Certificate
------------------------------------------------------------------------------
  cuttable paths closed      : 9/9
  dual lower bound           : 16
  gap                        : 0
  residual (uncuttable)      : 1 path(s)
```

`scope: incomplete` is honest: one path has no available control and cannot be cut. The tool reports it instead of hiding it:

```text
Blind spots (report these, they cannot be cut with this catalog)
------------------------------------------------------------------------------
  u-svc-backup -> s-backups
    no control for: can_access_share:u-svc-backup->s-backups
```

`--allow-residual` makes the exit code ignore that known gap. Without it, an incomplete scope exits `1`, which is what a CI gate should see.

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

# 7. Save the plan and prove it from scratch
cutproof solve examples/posture.json --allow-residual -o plan.json
cutproof verify examples/posture.json plan.json

# 8. Machine-readable analysis or plan
cutproof analyze examples/posture.json --json > inventory.json
cutproof solve examples/posture.json --json > plan.json

# 9. What does each control remove?
cutproof controls examples/posture.json
```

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

Two deliberate choices:

* **Reachability is feed-driven.** An account reaches a host only if the feed says so. No blanket "everyone can reach everything".
* **Reaching a host is not owning its data.** Only local admin of a host grants its shares. A plain SMB user does not.

### Paths

A path is a **simple** path: no repeated nodes, at least one edge, ending at the first target it reaches. Enumeration has hard caps:

* `--max-paths` (default 2000, hard maximum 20 000)
* `--max-depth` (default 12, hard maximum 64)

When a cap is hit, the plan marks `truncated` / `depth_limited` and `scope_complete` becomes `false`. The solver is still exact over the paths it saw, but it does not claim the paths it did not see.

### Controls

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

`segment_host` removes `local_admin_on` too on purpose: an unreachable host cannot be used for lateral movement, even if the local admin account still exists.

If every edge of a path can be removed by some enabled control, the path is **cuttable**. If at least one edge has no control, the path is a **blind spot**: no combination of controls can close it. Blind spots are reported separately and never counted as solved.

---

## Exactness: how the proof works

Let `C(p)` be the controls that cut at least one edge of path `p`, and `cost(c)` the cost of control `c`. Choosing a cut is this integer program:

```text
min   Σ cost(c) · x[c]
s.t.  Σ x[c] over c ∈ C(p)  ≥  1     for every path p
      x[c] ∈ {0, 1}
```

Its linear-programming dual is:

```text
max   Σ y[p]
s.t.  Σ y[p] over p hit by c  ≤  cost(c)     for every control c
      y[p] ≥ 0
```

Every feasible dual solution is a **lower bound** on any cut. The solver builds one by raising `y[p]` for an uncovered path until one control that hits it becomes tight. It tries several deterministic path orders and keeps the best bound. If the incumbent cut costs the same as this bound, the cut is optimal — no enumeration of all subsets is needed.

All costs and dual values use exact `Fraction` arithmetic, so equality is real equality, not a floating-point coincidence.

### The algorithm

1. Enumerate paths and build one bitmask per control (the set of paths it hits).
2. **Force** a control when some path has exactly one candidate left; remove the paths it covers.
3. **Dominance**: drop control `b` when another control `a` covers a superset of `b`'s remaining paths at no higher cost (tie-broken by id).
4. **Greedy incumbent**: pick the control with the lowest cost per newly covered path, then drop redundant picks.
5. **Branch and bound**: branch on the path with the fewest candidates (MRV); prune a node when `cost so far + dual bound ≥ incumbent`. Memoize states by uncovered-path mask and best cost.
6. **Certificate**: emit one witness control per covered path and the dual loads/costs.

Reductions are safe: forced controls appear in every feasible solution; dropping a dominated control never removes the only optimal solution. Random tests compare the solver against brute force over subsets, and check that every dual load respects its control cost.

### When it cannot prove optimality

The problem is NP-hard. The search has `--budget-nodes` (default 200 000) and `--time-limit` (default 10 s). If both are exhausted before the bound meets the incumbent, the status is:

```text
status : NOT PROVEN (search budget exhausted)
```

The chosen controls are still a valid cut, and the lower bound still tells you how far the result can be from optimal. Increase the budget or narrow the scope (`--targets`, `--max-paths`) to finish the proof.

---

## Constraints: exclude and require

Real remediation has constraints. `cutproof` optimises under them and proves optimality **under the same constraints**.

```bash
# LAPS is not available this quarter.
cutproof solve posture.json --exclude c-laps-file01

# These controls are already decided; optimise everything else.
cutproof solve posture.json --require c-disable-maria --require c-remove-admin-membership
```

* `--exclude ID` removes a control from the catalog. It cannot appear in the solution.
* `--require ID` keeps a control in the solution. Its cost is paid up front, the paths it covers are removed, and the rest is solved exactly. Required controls are valid only if they exist and are enabled.
* A control cannot be both required and excluded; this exits `2`.
* Costs and lower bounds in the report include required controls.
* The plan records both lists under `settings`, so `verify` re-solves under the same rules.

---

## Verifying a plan

A plan is a claim. `verify` re-derives everything from the feed:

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
cut         : valid
cost        : 16 (matches plan)
path set    : matches plan
optimality  : confirmed (re-solve: 16)
```

It checks:

1. The selected controls exist, are enabled, cost what the plan says, and respect `require` / `exclude`.
2. Every cuttable path is hit; otherwise it prints concrete surviving paths.
3. The path set matches the plan (a changed feed makes the plan stale).
4. The **fingerprint** matches. The fingerprint is a SHA-256 of the edges, control costs and removals, scope and caps. If the feed changes, the certificate is no longer for that feed and verification fails.
5. If the plan claims optimality, a fresh solve under the same constraints must find the same cost.

Old plans without a fingerprint still verify, with a warning that feed drift cannot be checked. A plan larger than 8 MiB is rejected before parsing.

`--allow-unconfirmed` turns "optimality not confirmed within the budget" into a warning.

Exit codes:

| Code | Meaning |
| ---: | --- |
| `0` | verified / solved as claimed |
| `1` | verification failed, not proven, or the scope is incomplete |
| `2` | bad feed, bad arguments, missing file |

---

## JSON plan

`--json` and `-o FILE` emit the same object:

```json
{
  "tool": "cutproof",
  "format": 1,
  "fingerprint": "2075283dcb06b17f153953ceea9bae8c1cef4c9a2c046a878281aab7d6381fa4",
  "settings": {
    "starts": ["u-admin", "u-juan", "u-maria", "u-svc-backup"],
    "targets": ["g-domain-admins", "g-server-admins", "s-backups", "s-finance"],
    "max_paths": 2000, "max_depth": 12,
    "budget_nodes": 200000, "time_limit": 10.0,
    "exclude": [], "require": []
  },
  "status": "optimal",
  "optimal": true,
  "proof": "bound",
  "total_cost": 16,
  "lower_bound": "16",
  "scope_complete": false,
  "paths": {"total": 10, "cuttable": 9, "blind": 1,
            "truncated": false, "depth_limited": false},
  "selected": [{"id": "c-laps-file01", "type": "rotate_local_admin",
                "cost": 2, "removes_edges": 8, "covers_paths": 4}],
  "required": [],
  "certificate": {
    "lower_bound": "16",
    "required_cost": 0,
    "solver_lower_bound": "16",
    "dual_paths": [
      {"path": ["u-admin", "s-backups"], "y": "1"},
      {"path": ["u-admin", "g-domain-admins"], "y": "6"}
    ],
    "dual_loads": [
      {"control": "c-remove-admin-membership", "load": "6", "cost": 6}
    ]
  },
  "witness": [
    {"path": ["u-juan", "s-backups"],
     "edges": ["admin_access_share:u-juan->s-backups"],
     "covered_by": "c-laps-file01"}
  ],
  "blind_spots": [{"path": ["u-svc-backup", "s-backups"],
                   "uncuttable": ["can_access_share:u-svc-backup->s-backups"]}]
}
```

The witness list proves the cut; the dual list proves the bound. Together they are the certificate. `lower_bound` includes the required-control cost; `solver_lower_bound` is the dual part for the remaining paths. Field lists are capped in the JSON (100 dual paths, 200 witnesses, 50 blind spots) and the full counts are included.

`analyze --json` returns the same graph/path inventory plus each control's `removes_edges` and `covers_paths`.

---

## Feed format

The feed extends the familiar posture shape with a `controls` list:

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
     "principal": "u-maria", "share": "s-finance", "cost": 1}
  ]
}
```

Everything is validated before analysis: duplicate ids, dangling references, wrong node kinds, missing control parameters, negative costs, oversized files, too many controls and caps outside their hard limits all fail with a `[FEED_*]` error and exit code `2`.

Default scope:

* **Starts:** every account.
* **Targets:** high-privilege groups (`is_high_privilege`), sensitive shares (`sensitive`) and any node tagged `crown_jewel`.
* `starts` / `targets` can also be declared at the top level of the feed, or overridden with `--starts` / `--targets`.

The example in `examples/posture.json` is fictional and contains one deliberate blind spot.

---

## Limits

* **Simple paths only.** Cycles are not attack paths in this model.
* **Paths are enumerated, not symbolized.** A very dense graph can hit the path cap; the plan says so and refuses to claim a complete scope.
* **At most 500 controls**, and they remove whole edges. Controls that only reduce risk without removing access (for example, adding logging) are not modeled as cuts.
* **Integer, non-negative costs.** Costs are relative effort, not currency; use whatever unit your team budgets in.
* **Exactness is over the enumerated path set.** Truncation and depth limits are reported, never hidden.
* **One control catalog per feed.** What-if work is done with `--exclude`, `--require`, or by saving a plan and treating it as the next baseline.

---

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
```

73 tests, no network, no fixtures from a real environment:

* `tests/test_solver.py` cross-checks branch and bound against exhaustive subset search on random instances, and checks every dual certificate.
* `tests/test_certify.py` tampers with plans and feeds and asserts that verification fails.
* `tests/test_fingerprint.py` covers stability and drift.
* `tests/test_cli.py` covers exit codes, JSON, constraints and save/verify.

CI runs `ruff` and `pytest` on Python 3.9, 3.11 and 3.13. See [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

Layout:

```text
src/cutproof/
├── models.py      Edge, Path, Control
├── feed.py        load, validate, defaults
├── graph.py       edge construction and provenance
├── controls.py    control catalog and expansion
├── paths.py       bounded simple-path enumeration
├── solver.py      reductions, dual bound, branch and bound, constraints
├── fingerprint.py stable hash of the exact cut instance
├── certify.py     independent plan verification
├── report.py      text and JSON output
└── cli.py         subcommands and exit codes
```

---

## License

MIT. See [LICENSE](LICENSE).
