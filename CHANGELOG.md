# Changelog

All notable changes are documented here. The format follows Keep a Changelog.

## Unreleased

## 0.29.0

### Added
- `analyze` now reports node and edge choke points (`node_choke_points`,
  `edge_choke_points` and aliases in JSON; text lists them with path counts),
  so the nodes and edges that sit on the most attack paths can be prioritised.
- `node_choke_points` and `edge_choke_points` helpers in `cutproof.graph`
  (and `cutproof.controls`), with aliases for common names.

## 0.28.0

### Added
- `analyze` now reports nodes with no incident edge (`isolated_nodes` in JSON;
  text lists them), so the inventory can be cleaned up. Aliases:
  `orphan_nodes`, `unused_nodes`.
- `isolated_nodes` helper in `cutproof.graph` (and `cutproof.controls`).

## 0.27.0

### Added
- `analyze` now reports controls that cannot be applied to the graph (`invalid_controls` in JSON; text lists them): unknown control type, negative cost, or a parameter that points at a node that does not exist.

## 0.26.0

### Added
- `analyze` now reports controls whose removed edges are already covered by
  another control of equal or lower cost (`redundant_controls` in JSON; text
  lists them), so the catalog can be trimmed to the cheaper option.

## 0.25.0

### Added
- `analyze` and `solve` now report controls that remove no edge (`useless_controls` in JSON; text lists them).
- `analyze` JSON now carries `schema_version`.

### Added
- `tests/test_cli_contract.py`: 18 cases that read the answer of the program,
  not only its exit. A semantic error that the schema accepts (`validate`), the
  plan-size and plan-manifest errors of `verify` (another major, a version with
  three parts, a non-numeric minor, a JSON array, more than 8 MB), a baseline
  that only carries `blind_spots_total`, a PEM signing key that verifies with
  its public key, `verify --fail-on low|high` on an unsigned plan, the Markdown
  report, the rule catalogue, the unknown-rule message and a `diff` that gates
  on a path that became blind.
- README: a table of the hard caps and what happens at each one, a section with
  real SARIF and `--fail-on` runs and their exit codes, and a copyable GitHub
  Actions workflow (plus the regression step). `docs/action.md` has the same
  workflow.

## 0.24.0

### Fixed
- The Action installs the wheel of the release and, when that download fails,
  falls back to the source at the tag of the same version. The log says which
  path ran, and the step fails when both fail. Before, a release without a
  wheel broke the step.
- `release.yml` publishes the release instead of leaving a draft. With
  `draft: true` the wheel and the sdist stayed on a draft with an `untagged-…`
  URL, so `/releases/download/vX/` never served them and `latest` stayed at the
  last release published by hand. The step now sets `tag_name`,
  `draft: false` and `make_latest: true`.

### Added
- `tests/test_action_yml.py` checks both install paths of the Action, that the
  tag comes from the `version` input, and that there is no bare `|| true`.

### Changed
- Version 0.24.0 in `pyproject.toml` and `__init__.py`. README and
  `docs/action.md` use `@v0.24.0`.

## 0.23.0

### Added
- `solve --fail-on` also takes `low`, `medium`, `high` and `critical`: the run
  exits `1` only when the SARIF has a result of that severity or higher
  (`error` = high, `warning` = medium, `note` = low). `blind` and `never` keep
  their meaning, and the default is still `blind`.
- The Action exposes that policy as the `fail-on` input and now accepts the four
  levels too. The default is empty, which means the `solve` default. The README
  has a table of the five inputs, and `tests/test_action_inputs.py` fails when
  the table and `action.yml` disagree.
- `action-e2e` adds two runs of `examples/realistic-network.json`: `fail-on:
  high` must fail the step (two blind paths, level `error`) and `fail-on:
  critical` must pass. A final step compares the real outcomes with the
  expected ones.
- `tests/test_solve_fail_on.py`: the four levels against a blind path, an
  accepted risk, an incomplete scope and a clean cut.

### Changed
- README and `docs/action.md` use `@v0.23.0`, and the `fail-on` row documents
  the two policies.
- Version 0.23.0 in `pyproject.toml` and `__init__.py`.

## 0.22.0

### Added
- `cutproof rules --format markdown` writes the catalogue as Markdown, and
  `docs/rules.md` is that output: a section per rule with id, severity, entity
  kinds, the reason, the fix and the two examples. `tests/test_rules_markdown.py`
  fails when the file and the command disagree and names the command to
  regenerate it.
- `cutproof verify --fail-on {low,medium,high,critical}`: exit `1` only when a
  finding reaches the threshold. A verification problem counts as `high`, a
  warning as `low`. Without the flag the verdict is unchanged.
- `tests/test_verify_fail_on.py`: the four thresholds against a problem, a
  warning, an unsigned plan and a signed plan with no finding.
- README: `explain --rule`, `rules --format json`, the plan manifest errors of
  `verify`, `--fail-on` and a table of exit codes with one example each.

### Changed
- The README said `schema_version` and `format` are both `2`. The plan carries
  `schema_version: "1.0"` and `format: 2`; the text now matches the code.
- Version 0.22.0 in `pyproject.toml` and `__init__.py`.

## 0.21.0

### Added
- `cutproof explain --rule ID`: one sheet per finding rule with the reason, the
  fix and two runnable cases, one feed that fires the rule and one that does
  not. `--json` gives the same content as data. An unknown id exits 2 with the
  list of known ids.
- `cutproof rules` and `cutproof rules --format json`: the full catalogue of the
  five finding rules, sorted by id, with id, name, severity, the entity kinds it
  applies to (`applies_to`; cutproof reads inventories, not source code) and a
  short description.
- `tests/test_rules_cli.py` checks both formats, the unknown-id error and the
  catalogue against the rule ids in the code and in a real SARIF run. A
  parametrized test runs the two examples of every rule and asserts that one
  fires and the other does not.
- `src/cutproof/rules.py` holds the catalogue, the sheets and their examples.

### Changed
- `verify` now reads the plan as a manifest before it checks it. An empty file,
  an empty object, a duplicate key, invalid YAML/JSON, a missing
  `schema_version` and a `schema_version` of another major exit 2 with
  `[PLAN_MANIFEST]` or `[PLAN_JSON]` and a message that says what to do.
  `tests/test_plan_manifest.py` has one test per case.
- Version 0.21.0 in `pyproject.toml` and `__init__.py`.

## 0.20.0

### Added
- `tests/test_fuzz_regressions.py`: Hypothesis fuzz of `parse_feed`, `load_feed`
  and the `solve`/`validate`/`verify` commands with arbitrary JSON and with a
  near-valid feed under random mutation. Bad input gives exit code 2 and a
  clean message, never a traceback. The file also keeps 31 fixed payloads as
  regression cases.
- `tests/test_verify_mutations.py`: property "a manipulated plan is never
  accepted". Remove a control, change a control cost, change the total cost,
  lower or raise an accepted risk, add a new or unknown control, duplicate a
  control, drop an accepted path. Each edit keeps the plan hash valid, so the
  rejection comes from a semantic check.
- `docs/security-model.md`: threats (manipulated inventory, forged plan,
  compromised key, resource exhaustion), what the certificate proves and what
  it leaves to the operator. Linked from the README.
- CI now runs pytest on `ubuntu-latest` and `windows-latest` for Python 3.11 and
  3.13, plus Python 3.9 on `ubuntu-22.04`.

### Changed
- `verify` now rejects a plan whose selected control lists a cost that differs
  from the feed. Before, only the total cost was compared. Found by the
  mutation property test.
- Version 0.20.0 in `pyproject.toml`, `__init__.py`, `docs/action.md` and the
  action e2e workflow.

## 0.19.0

### Added
- `cutproof diff --format markdown` (alias `md`) for both inventory diffs and
  plan diffs.
- `cutproof diff --out FILE` writes the diff to a file instead of stdout, for
  text, JSON and Markdown. `--fail-on` keeps working with `--out`.
- `tests/test_paths_edges.py`: `PathSet` length and flag combinations, a graph
  cycle, the hard cap and depth limit errors, a depth-limited chain, a truncated
  enumeration and the dominance filter.
- `tests/test_validator_edges.py`: every `_typename` branch, the `null` type, an
  external `$ref`, a `$ref` to a non-object, `properties`/`items` that are not
  objects, an unknown type keyword, and the schema fallback plus the
  `FileNotFoundError` path.
- `tests/test_html_contrast.py`: WCAG 2.x contrast for every text/background
  pair of the `light` and `dark` palettes, including the badge. All pairs pass
  4.5:1, so no colour changed.
- `docs/architecture.md`: Mermaid flow from feed to `solve`, `verify`,
  `report`/SARIF and `diff`, plus what the certificate guarantees and what it
  does not.

### Changed
- Coverage 94.8 % -> 95.5 % (branch coverage, measured on Windows). `paths.py`
  is 93 %, `validator.py` 98 %. The CI floor is now 93 %.
- Version 0.19.0 in `pyproject.toml`, `__init__.py`, `docs/action.md`, README and
  the action e2e workflow.

## 0.18.0

### Added
- `tests/test_solver_edges.py` and `tests/test_certify_gaps.py`: real cases for
  the weak spots of `solver.py` and `certify.py`. Empty graph, dependency cycle,
  a control that cannot require itself, a repeated or already-blocked control,
  zero-cost controls, a plan without paths, certificate tampering, accepted-risk
  entries that do not parse, a PEM key, a non-ed25519 key and a missing
  `cryptography` install.
- `tests/test_solve_properties.py`: Hypothesis properties over `solve`. No
  enumerated path survives the cut, the total cost is the sum of the chosen
  controls, the cost does not depend on the input order (plain and with
  dependencies), the result is deterministic, and the same seed gives the same
  Monte Carlo percentiles.
- `bench/bench_large.py` and `bench/RESULTS.md`: synthetic inventories of 1k,
  10k and 50k nodes with wall-clock time and `tracemalloc` peak memory.
- CI job `security`: `bandit` on `src/cutproof` and `pip-audit` on the installed
  dependencies. A `security` optional dependency group installs both.
- README: the target inventory size and the sizes that cutproof does not
  pursue.

### Changed
- Coverage 91.4 % -> 95.2 % (branch coverage, measured on Windows). Certify is
  97 %, solver 94 %. The CI floor is now 92 %.
- Removed the unused `clean` helper in the dependency solver path. It was never
  called.
- The seeded Monte Carlo generator carries a `# nosec B311` note: it is a
  simulation, not cryptography.
- Version 0.18.0 in `pyproject.toml`, `__init__.py`, `docs/action.md` and the
  action e2e workflow. Dependabot already covered `pip` and `github-actions`.

## 0.17.0

### Added
- Tests for the SARIF results that were never checked: blind paths, accepted
  risk (with its level), a capped enumeration, verify failures and warnings.
- Tests for `solve --format sarif` and `verify --format sarif` called in-process,
  for `--plan-out`, and for `verify --pubkey` with a valid and a broken
  signature.
- Tests for `--baseline` with a non-numeric cost and with a baseline that only
  carries `blind_spots` rows.
- Tests for accepted risk in verification: a valid accepted plan, a changed
  risk value, a path that is both cut and accepted, a complete-scope claim over
  a capped enumeration, and a plan that claims no optimality.
- Tests for the Markdown reports with accepted, blind, added, removed and closed
  rows.
- `tests/data/report_light_0.16.0.html`: saved light-theme output, compared byte
  for byte against the current renderer (only the version line is normalised).

### Changed
- Coverage 89.3 % -> 91.4 % (branch coverage, measured on Windows). The CI floor
  is now 91 %.
- The light HTML theme is unchanged from 0.16.0; a saved copy checks it.
- `action-e2e.yml` and `docs/action.md` use the `v0.17.0` action.
- Dependabot PR: `actions/setup-python` 4 -> 7, rebased on `main` and merged
  after its CI was green.

## 0.16.0

### Added
- `report --theme light|dark` for the HTML report. The default is `light`, and
  the output is the same as before when the option is omitted.
- The HTML report prints the cutproof version in the footer.
- Tests: the default theme is light, `--theme light` matches the default byte
  for byte, `--theme dark` sets the dark palette, and the page parses with the
  title and the version at the bottom.

### Fixed
- `action.yml` step "Resolve version": the inline Python that reads the latest
  release tag was missing a closing parenthesis, so the action failed whenever
  `version` stayed at its default (`latest`).

### Changed
- README: the action example uses `v0.16.0`, the coverage badge shows 89.5 %,
  and a new "Baseline y regresiones" section documents `--baseline`,
  `--plan-out` and `fail-on-regression`.
- `action-e2e.yml` and `docs/action.md` use the `v0.16.0` action.

## 0.15.0

### Added
- `solve --baseline FILE`: compares the new plan with a previous plan JSON and
  exits 1 when the cut cost or the number of blind paths is worse. The message
  gives the old and new values.
- `solve --plan-out FILE`: writes the plan JSON next to another output format
  (for example SARIF), so the plan can be the baseline of the next run.
- Action input `baseline`. Input `fail-on-regression` now works: it passes
  `--baseline` to `solve` and exits 1 on a worse cost or more blind paths.
- Tests for a worse cost, an unchanged plan, more blind paths, a missing
  baseline and a baseline that is not a plan.

### Changed
- `docs/action.md` uses the `v0.15.0` action and documents `fail-on`,
  `fail-on-regression` and `baseline`.
- `action-e2e.yml` runs the `v0.15.0` action.

## 0.14.0

### Added
- `solve --fail-on blind|never`: `blind` (default) keeps exit 1 when blind
  paths remain; `never` exits 0 when the analysis completed, even with blind
  paths. A capped, depth-limited or timed-out enumeration still exits 1.
- Action input `fail-on` (default `blind`), passed to `solve` as `--fail-on`.

### Changed
- `action-e2e.yml` runs the published action with `fail-on: never` on
  `examples/realistic-network.json`. The action uploads the SARIF itself, with
  no `continue-on-error`.

## 0.13.0

### Added
- CLI error-path tests: a feed file that does not exist, invalid JSON, a
  negative control cost, a duplicate node id and a control on an unknown node.
  Each case exits with code 2 and a clear message on stderr.
- `action-e2e.yml` workflow: runs the published action
  `noahv10fox-byte/cutproof@v0.12.0` on `examples/realistic-network.json` and
  uploads the SARIF to code scanning.

### Changed
- CI coverage floor raised from 85 % to 88 %. The suite measures about 89.5 %
  with branch coverage, with no `# pragma: no cover` additions.

## 0.12.0

### Added
- Action installs cutproof from the release wheel (version input, default
  `latest`), so it works in any repository without a checkout of cutproof.
- `schema_version: "1.0"` added to the JSON output of `solve`, `diff` and
  `report`.
- Nightly `bench.yml` workflow running the 5k-node perf test with a 5 s limit.

### Changed
- Perf test has a hard 30 s limit in CI and a 5 s regression limit in the
  nightly bench (`CUTPROOF_PERF_LIMIT=5`, baseline ~2.3 s).

## 0.11.0

### Added
- `cutproof solve --explain`: for each control in the optimal cut, lists the
  routes it closes and how many of them reopen if that control is removed.
  Tested on the realistic example, where removing the cost-4 control reopens a
  route.
- Performance test with a 5000-node / 20000-edge style inventory (500 accounts,
  500 hosts, 20000 reachability edges) that must solve in under 30 s.
- `action.yml` composite GitHub Action (install cutproof, run `solve`, upload
  SARIF to code scanning) and `docs/action.md` with a full workflow example.
  Test checks that `action.yml` is valid YAML with the required fields.

## 0.10.0

### Added
- `cutproof diff <old.json> <new.json>` now also compares two inventories:
  controls added, removed or changed in cost, and how the optimal cut and the
  enumerated routes change between them (cost before/after, routes opened or
  closed, cuts before/after).
- Markdown output (`--format md`) for `diff` and `report`, with tables of
  routes and cuts, ready to paste into a report.
- `docs/limits.md`: what cutproof does not model (inherited permissions, time,
  identity lifecycle, network, partial knowledge, single cost, adaptive
  attackers), linked from the README.

### Changed
- `diff` auto-detects whether its two arguments are inventories or saved plans
  and runs the matching comparison.

## 0.9.0

### Added
- `cutproof validate <file>`: checks an inventory against
  `schema/inventory.schema.json` and reports the exact field path and reason for
  each error (for example `controls[2].cost: expected integer, got string`).
  A schema-valid inventory is also checked for semantic errors (dangling ids).
- Bundled `schema/inventory.schema.json` (JSON Schema 2020-12) and a copy inside
  the package so the command works from an installed wheel.
- Realistic 14-node inventory `examples/realistic-network.json` with cuttable
  paths and blind paths, plus `docs/case-study.md`.
- `codeql.yml` workflow for Python and GitHub Actions.

### Changed
- `py.typed` and the schema are shipped as package data.
- HTML report test now checks that the file loads no external resources and
  keeps its CSS inline.
- `AGENTS.md` lists the new validation and test commands.

## 0.8.0

### Added
- Worked end-to-end example (`docs/worked-example.md`): small inventory, `solve`,
  signed certificate, `verify`, and the meaning of every number.
- Five certificate-tampering tests (`tests/test_cert_tampering.py`): changing a
  cut, removing a path, changing the cost, changing the signature, changing the
  format version. All five make `verify` fail with a clear message.
- Honest optimality table: greedy heuristic vs exact solver on small and medium
  graphs; the heuristic is 18.8 % above optimum on the medium case.
- SARIF validated against the official JSON Schema 2.1.0 (network skip).
- `self-test-action` workflow that runs the composite action on `examples/`.

### Fixed
- `solve --format sarif -o file` now writes SARIF (not the run JSON) to the
  file; the composite action (`action.yml`) installs from the local checkout
  instead of PyPI.
- Ruff format in `cli.py` and `test_sarif_schema.py`.

### Changed
- Coverage 86 % (measured). CI floor stays 85 %.

## 0.7.0

### Added
- SARIF 2.1.0 output: `solve --format sarif`, `verify --format sarif` (rules per finding type, level by risk, location = inventory file).
- `action.yml` composite action for GitHub code scanning.
- Dominance pruning in `enumerate_paths` (`dominance=True`), opt-in.
- Subprocess tests for missing file, malformed JSON, unknown format, invalid signing key, absent cryptography.

### Changed
- Coverage 86 % (measured). CI floor stays 85 %.
## 0.6.0

### Added

- `diff --risk-delta N` and `--fail-on regression`.
- `diff` reports finding counts by type (target) for new and resolved findings.
- Dense benchmark (`bench/bench_dense.py`) with real numbers in README.
- CI workflow example block in README.
- Examples: `feed_a.json`, `feed_b.json`, `plan_a.json`, `plan_b.json`, `diff_example.json`.
- More tests for CLI/render/verify/diff/error paths; coverage 87 %.

### Changed

- Coverage improved to 87 % (CI floor kept at 85 %; remaining gaps are defensive branches).

## 0.5.0

### Added

- `diff` command: compares two plan JSON files (new, resolved, changed risk) with `--format json` and `--fail-on new`.
- `keygen` command: generates ed25519 key pair and sets private key mode to 600 when supported.
- `examples/` with a real inventory, expected outputs and `check.sh`.
- `bench/bench.py` with measured performance table in README.
- `py.typed` marker and package data.
- Pre-commit config for ruff and mypy.

## 0.4.0

### Added

- `solve --format json` with stable schema (`schema_version`), validated by tests.
- Calibration regression tests for three known scenarios (safe, doubtful, impossible)
  with expected outcomes.
- README section listing justified coverage gaps.
- Mutation testing note on `_resolve_scope`/`_catalog` (manual, 0 survivors).

### Changed

- Coverage raised to 86 %; threshold held at 85 % (honest, not lowered).

## 0.3.0

### Added

- Monte Carlo risk interval: 10,000 samples per finding (truncated normal for
  probability, uniform for impact), reporting p5 / p50 / p95 of total cost.
  Fixed default seed (42) with `--seed` and `--samples` options; reproducible.
- `verify --pubkey` exit codes: 0 if valid, 2 if unsigned, 3 if signature
  mismatch.
- Coverage floor published in README (85 %) and enforced in CI.
- Hypothesis property tests for planner invariants.

### Changed

- Risk interval upgraded from symmetric ±N% sensitivity to Monte Carlo.

## 0.2.0

### Added

- `--require` and `--exclude` constraints, including optimality under them.
- Control dependencies through `requires`; selections are dependency-closed and
  each control is paid once.
- `--metric cost|risk`: expected path loss (`start probability × edge
  probabilities × target impact`) can be accepted as an alternative to buying a
  control. Rational risk values are scaled exactly for the integer solver.
- `analyze --json`, `solve --witness`, and a machine-readable plan with
  witnesses and a dual certificate.
- `scope_incomplete`, `truncated`, `depth_limited` and `timed_out` are explicit.
  A capped or timed-out enumeration is reported as a best cut, never as a
  minimum over the full graph.
- Enumeration timeout and hard path/depth limits.
- SHA-256 feed hash, canonical instance fingerprint and tamper-evident plan
  hash. Plans carry `schema_version: 2`.
- Independent verifier: `certify.py` rebuilds the instance and checks
  feasibility, dependencies, accepted risk, exact cost and the dual bound
  without importing the solver. If the bound is not tight, its own branch and
  bound confirms optimality.
- Hypothesis property tests (300 small random instances with brute-force
  comparison), an optional slow PuLP/ILP comparison, hostile-feed tests and a
  greedy-gap regression test.
- CI runs ruff check, ruff format check, mypy, and pytest with an 85% coverage
  floor on Python 3.9, 3.11 and 3.13.
- `AGENTS.md`, `SECURITY.md`, Dependabot, and a TestPyPI trusted-publishing
  workflow.
- `examples/risk.json` and a greedy comparison in the README.

### Changed

- The verifier no longer re-solves by calling the planner. It uses a shared
  instance builder and an independent search.
- Plan JSON is schema 2; dual path evidence is complete.
- Output on blind spots, incomplete scope and timeouts is explicit.
- Package version remains 0.2.0; the release tag is `v0.2.0`.

## 0.1.0

### Added

- Initial release: posture feed, graph construction, bounded simple-path
  enumeration, control catalog, exact minimum-cost hitting-set solver with
  branch and bound, dual lower bound, text/JSON reports, and plan verification.
- Example posture feed with one deliberate blind spot.
- Pytest suite and GitHub Actions CI for ruff and tests.
