# Using cutproof as a GitHub Action

cutproof ships a composite action (`action.yml`) that installs cutproof, runs
`solve` on an inventory, and uploads the resulting SARIF to GitHub code
scanning.

The action installs cutproof from the wheel of a GitHub release. It does not
need a checkout of the cutproof repository.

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
        uses: noahv10fox-byte/cutproof@v0.12.0
        with:
          feed: inventory.json
          version: "0.12.0"
```

## Inputs

- `feed` (required): path to the cutproof feed JSON. Default
  `examples/inventory.json`.
- `version` (optional): cutproof version to install. Default `latest` (the
  latest GitHub release).
- `fail-on-regression` (optional): fail the step if a regression is found.
  Default `false`.

## What it does

1. Sets up Python 3.11.
2. Resolves the version (or uses `latest`).
3. Installs the wheel from the matching GitHub release.
4. Runs `cutproof solve <feed> --format sarif -o cutproof.sarif`.
5. Uploads `cutproof.sarif` to GitHub code scanning via
   `github/codeql-action/upload-sarif`.

The SARIF contains one result per blind path, one per accepted-risk path, and
one when path enumeration was incomplete.
