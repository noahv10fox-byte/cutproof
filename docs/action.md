# Using cutproof as a GitHub Action

cutproof ships a composite action (`action.yml`) that installs cutproof, runs
`solve` on an inventory, and uploads the resulting SARIF to GitHub code
scanning.

The action installs cutproof from the wheel of a GitHub release. If that wheel
is not there, it installs from the source at the tag of the same version. It
does not need a checkout of the cutproof repository. The install log says which
of the two paths it used, and the step fails when both fail.

## Workflow example

```yaml
name: cutproof
on:
  push:
    branches: [main]
  pull_request:

permissions:
  security-events: write
  contents: read

jobs:
  analyze:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run cutproof
        uses: noahv10fox-byte/cutproof@v0.24.0
        with:
          feed: inventory.json
          version: "0.24.0"
          fail-on: blind
```

`v0.14.0` and later accept `fail-on`. Use the newest release tag for your
workflow.

## Inputs

- `feed` (required): path to the cutproof feed JSON. Default
  `examples/inventory.json`.
- `version` (optional): cutproof version to install. Default `latest` (the
  latest GitHub release).
- `fail-on` (optional): exit policy of `solve`. Default empty, which is the
  `solve` default, `blind`.
  - `blind`: the step exits 1 when blind paths remain. A blind path has an
    edge that no available control can cut.
  - `never`: the step exits 0 when the analysis completed, even with blind
    paths. A capped, depth-limited or timed-out enumeration still exits 1.
  - `low`, `medium`, `high` or `critical`: the step exits 1 only when the SARIF
    has a result of that severity or higher. A SARIF `error` counts as `high`,
    a `warning` as `medium` and a `note` as `low`. On the realistic example
    network (`examples/realistic-network.json`), `high` exits 1 because of the
    two blind paths, and `critical` exits 0 on that same run.
- `fail-on-regression` (optional): `true` makes the step exit 1 when the cut
  cost or the number of blind paths is worse than the plan in `baseline`.
  Default `false`.
- `baseline` (optional): path to a previous plan JSON for the regression
  check. `fail-on-regression: true` needs this input.

## Regression check

The action writes the plan of this run to `cutproof.plan.json`. Save that file
and pass it as `baseline` in the next run:

```yaml
      - name: Run cutproof against the saved baseline
        uses: noahv10fox-byte/cutproof@v0.24.0
        with:
          feed: inventory.json
          fail-on: never
          fail-on-regression: "true"
          baseline: baseline/plan.json
```

The two compared numbers are:

- `total_cost`: the cost of the selected cut.
- `paths.blind`: the number of paths that no control can cut.

A plan with a higher cost, or with more blind paths, exits 1 and prints the
old and new values on stderr. A plan that is the same or better exits 0.

## What it does

1. Sets up Python 3.11.
2. Resolves the version (or uses `latest`).
3. Installs the wheel from the matching GitHub release.
4. Runs `cutproof solve <feed> --format sarif -o cutproof.sarif
   --plan-out cutproof.plan.json`.
5. Uploads `cutproof.sarif` to GitHub code scanning via
   `github/codeql-action/upload-sarif`.

The SARIF contains one result per blind path, one per accepted-risk path, and
one when path enumeration was incomplete.
