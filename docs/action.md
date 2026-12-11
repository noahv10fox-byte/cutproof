# Using cutproof as a GitHub Action

cutproof ships a composite action (`action.yml`) that installs cutproof, runs
`solve` on an inventory, and uploads the resulting SARIF to GitHub code
scanning.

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
        uses: noahv10fox-byte/cutproof@v0.11.0
        with:
          feed: examples/inventory.json
```

## Inputs

- `feed` (required): path to the cutproof feed JSON. Default
  `examples/inventory.json`.
- `fail-on-regression` (optional): fail the step if a regression is found.
  Default `false`.

## What it does

1. Sets up Python 3.11.
2. Installs cutproof (`pip install .`).
3. Runs `cutproof solve <feed> --format sarif -o cutproof.sarif`.
4. Uploads `cutproof.sarif` to GitHub code scanning via
   `github/codeql-action/upload-sarif`.

The SARIF contains one result per blind path, one per accepted-risk path, and
one when path enumeration was incomplete.
```

Save as docs/action.md. Ensure it is linked? The user didn't explicitly require linking from README, but nice. The task says "más un ejemplo en docs/action.md con el workflow completo." Done. Could link from README for discoverability; not required. I'll leave as is to avoid scope creep, but maybe add a line in README like limits. The user didn't ask. Keep minimal.

Now version bump to 0.11.0.<|end|><|start|> assistant to=str_replace<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="path">
cutproof/pyproject.toml