# What cutproof does not model

cutproof is an exact solver for a *static* model of attack paths and controls.
It does not try to be a full identity or access platform. Read this before
trusting a plan for a real estate.

## Out of scope

- **Inherited and nested permissions.** cutproof treats each edge as an
  explicit assertion in the feed. If an account gets access through a group,
  a nested group, or an ACL that itself inherits, you must expand that into
  flat edges yourself. cutproof will not walk an ACL tree.

- **Time and change.** A feed is a snapshot. Temporary access, just-in-time
  elevation, expiring shares, and scheduled changes are not represented. Run
  cutproof again after the estate changes.

- **Authentication and identity lifecycle.** cutproof assumes accounts and
  hosts exist. It does not model password resets, MFA, federation, or
  account creation and deletion.

- **Network and lateral movement beyond the feed.** Only the relationships you
  assert (reachability, local admin, group membership, share access) are
  considered. Firewall rules, routing, and physical access are yours to encode
  as edges.

- **Partial or probabilistic knowledge.** Risk inputs are estimates you
  provide. cutproof does not learn probabilities from logs or telemetry.

- **Cost beyond the single number.** Each control has one integer cost.
  Effort, downtime, and political cost are not separate dimensions.

- **Multi-step or adaptive attackers.** Paths are simple (no repeated nodes)
  and enumerated up to a cap. An attacker who adapts mid-path or repeats
  nodes is not modelled.

## How to compensate

- Expand inherited access into explicit edges before feeding cutproof.
- Re-run cutproof after every meaningful change to the estate.
- Treat the plan as a lower bound on what to fix, not as a complete program.
