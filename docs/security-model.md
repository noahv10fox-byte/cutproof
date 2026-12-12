# Security model / Modelo de seguridad

This page states the threats cutproof assumes, what the certificate proves and
what it leaves to you.

## Threat model / Modelo de amenazas

### 1. A manipulated inventory / inventario manipulado

The feed is untrusted input. It may come from a CMDB export, a script or a
person who wants a cheaper plan.

What cutproof does:

- Parses JSON with duplicate keys and `NaN`/`Infinity` rejected
  (`FEED_JSON_DUPLICATE`, `FEED_JSON_CONSTANT`).
- Rejects non-regular files and symlinks, files over 16 MB, more than 250 000
  entities and more than 500 controls.
- Checks every reference: unknown ids, wrong node kinds, duplicate ids, control
  parameters of the wrong kind, dependencies that point nowhere or to the
  control itself.
- Hashes the feed (`feed_sha256`) into the plan, so a different feed cannot be
  paired with the plan.
- Reports blind paths and an incomplete scope instead of hiding them.

What it does not do: it cannot know if the inventory is *true*. A feed that
omits a host produces a plan that is complete for that feed. Compare the feed
hash and the inventory source, not only the plan.

### 2. A forged plan / plan forjado

An attacker may edit a plan to show a cheaper cut, remove a control, lower an
accepted risk or add a control that was never selected.

What cutproof does on `verify`:

- Checks `schema_version`, the feed hash and the plan hash. Any edit without a
  recomputed hash fails.
- Rebuilds the graph, the paths and the control index from the feed without
  importing the solver.
- Recomputes the coverage: every enumerated cuttable path must be cut or
  explicitly accepted.
- Recomputes the cost from the feed control costs plus the accepted risk, and
  rejects a plan whose selected rows list a different cost.
- Rejects a plan that selects the same control twice, a control that does not
  exist, a disabled or excluded control, or a control with a missing
  dependency.
- Confirms optimality from the dual certificate, or runs its own branch and
  bound when the bound is not tight.

What it does not do: `verify` trusts the feed you give it. Run it against the
same feed hash that the plan names.

### 3. A compromised signing key / clave comprometida

`--sign-key` and `--pubkey` add ed25519 authenticity: the signature covers the
plan hash.

What it does: with a trusted public key, a plan edited by someone without the
private key fails.

What it does not do:

- A stolen private key can sign any plan. Revoke the key and re-sign.
- The signature covers the plan hash, not the feed content. A signature is not
  a statement that the inventory is complete.
- Without `--pubkey`, verification proves integrity (nothing changed by
  accident), not authenticity (who wrote it). The report says `sin firma: solo
  integridad`.

### 4. Resource exhaustion / agotamiento de recursos

A hostile or broken inventory must not hang the tool or eat all memory.

What cutproof does: hard caps on file size, entity count, control count, path
count, depth and search nodes, plus a wall-clock limit. When a cap stops the
work, the plan says `scope_incomplete` and the result is a best cut, not a
proven global optimum.

## What the certificate guarantees / Qué garantiza el certificado

| Claim | Checked by |
|---|---|
| Every enumerated cuttable path is cut or accepted | `verify`, from the rebuilt path set |
| Cost = sum of selected controls + accepted risk, exactly | `verify`, with rational arithmetic |
| Selected controls exist, are enabled and have their dependencies | `verify` |
| The bound is a valid lower bound | `verify`, dual feasibility per control |
| The cut is optimal, when the plan says so | `verify`, tight dual or its own search |
| Feed and plan were not changed | SHA-256 of both, plus optional ed25519 |

## What it does not guarantee / Qué no garantiza

- **Completeness of the inventory.** No plan is better than its feed.
- **A global optimum over paths the caps did not enumerate.** The scope flags
  say when this applies.
- **Safety of a blind path.** A blind path is uncuttable with the available
  controls; cutproof reports it and never treats it as closed.
- **Correct risk estimates.** Probabilities and impacts are inputs. The interval
  shows input uncertainty, not model error.
- **Availability of a leaked private key.** Key revocation is an operational
  task, not a tool feature.
- **Confidentiality of the feed.** Verification reads the feed in the clear.

## Operational checklist / Lista operativa

1. Store the feed hash and the plan hash with the plan.
2. Run `cutproof verify feed.json plan.json` in CI with the same feed file.
3. Use `--pubkey` when the plan travels between teams.
4. Keep the private key offline; rotate it when a person with access leaves.
5. Read `blind`, `scope_incomplete` and the warnings before you call a cut done.
