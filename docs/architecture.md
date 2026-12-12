# Architecture / Arquitectura

cutproof has one job: find the cheapest set of controls that closes every
attack path in the enumerated scope, and let a third party check the result
without trusting the solver.

## Flow / Flujo

```mermaid
flowchart TD
    A["Inventory feed (JSON)<br/>accounts, hosts, groups, shares, controls"] --> V["validate<br/>schema check, limits"]
    V --> G["build_instance<br/>graph, simple paths, control index"]
    G --> S["solve<br/>branch and bound over set cover"]
    S --> P["Plan (JSON)<br/>selected, cost, dual certificate"]
    S --> R1["report<br/>text / markdown / html (light, dark)"]
    S --> R2["SARIF 2.1.0<br/>blind paths, accepted risk, incomplete scope"]
    P --> C["verify<br/>rebuilds the instance, no solver import"]
    C --> OK{"ok?"}
    OK -->|yes| D["certificate accepted"]
    OK -->|no| E["problems list, exit 3"]
    P --> DF["diff<br/>text / json / markdown, --out"]
    DF --> BASE["baseline plan<br/>fail-on-regression"]
```

The important edge is `verify`: it does not import `solver.py`. It rebuilds the
graph and the path set from the feed, then recomputes coverage, cost and the
bound from first principles.

## What the certificate guarantees / Qué garantiza el certificado

- **Coverage.** Every enumerated cuttable path is cut by a selected control, or
  its risk is explicitly accepted with a value taken from the feed.
- **Exact cost.** The claimed total is exactly the sum of the selected control
  costs plus the accepted risk, using exact rational arithmetic.
- **Integrity.** The plan carries `schema_version`, the feed SHA-256 and the
  plan SHA-256. A changed feed or an edited plan fails verification.
- **Optimality, when claimed.** The dual certificate must be feasible: each
  path value `y` is non-negative, and the sum of `y` over the paths a control
  hits never exceeds that control's cost. When the bound is not tight,
  `verify` runs its own branch and bound to confirm that no cheaper cut exists.
- **Dependencies and required controls.** A selected control pays its whole
  dependency closure, once, and every required control is selected.
- **Authenticity, when `--pubkey` is given.** An ed25519 signature over the
  plan hash is checked.

## What it does not guarantee / Qué no garantiza

- **A global minimum over all possible paths.** The cut is optimal only over
  the paths the caps let cutproof enumerate. When enumeration is capped,
  depth-limited or timed out, the plan says `scope_incomplete` and the result
  is a best cut, not a global one.
- **That blind paths are safe.** A blind path is a path with an edge that no
  available control can cut. cutproof reports it and never hides it.
- **Correct risk inputs.** Probabilities and impacts are estimates from the
  feed. The reported interval reflects input uncertainty, not model error.
- **Confidentiality.** Verification reads the feed and the plan; it does not
  prove that the feed is complete or that the inventory is up to date.
- **Speed.** No run is promised to finish in a fixed time on a dense graph.
  The caps and the search budget bound the work; the plan reports when a bound
  stopped it.

## Modules / Módulos

| Module | Role |
|---|---|
| `feed.py` | Parse and limit-check the inventory. |
| `graph.py` | Build edges from accounts, hosts, groups and shares. |
| `paths.py` | Enumerate simple paths with caps and a dominance filter. |
| `controls.py` | Map each control to the edges it removes. |
| `instance.py` | Combine feed, paths and controls into a solver instance. |
| `solver.py` | Exact branch and bound with a dual bound per node. |
| `certify.py` | Independent verification of a saved plan. |
| `report.py` | Text, Markdown, HTML and inventory-diff renderers. |
| `validator.py` | Runtime JSON Schema check with zero dependencies. |
| `cli.py` | `solve`, `verify`, `report`, `diff`, `keygen`, `controls`. |
