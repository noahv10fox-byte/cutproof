# Finding rules

This page is generated from `src/cutproof/rules.py`. Do not edit it by
hand: regenerate it with

```console
cutproof rules --format markdown > docs/rules.md
```

cutproof reads inventories, not source code, so `applies to` names the
entity kinds a rule can fire on.

| Rule | Severity | Applies to |
| --- | --- | --- |
| `cutproof/accepted-risk` | warning | path, risk |
| `cutproof/blind-path` | error | path, control, edge |
| `cutproof/incomplete-scope` | warning | path, enumeration |
| `cutproof/verify-failed` | error | plan, feed, certificate |
| `cutproof/verify-warning` | warning | plan, fingerprint, scope |

## `cutproof/accepted-risk`

- **Name:** AcceptedRisk
- **Severity:** warning
- **Applies to:** path, risk

The plan leaves an attack path open and accepts its expected risk.

### Why it fires

With --metric risk, the plan may pay the expected risk of a path instead of buying a control. The path stays open, so the cut is cheap but not closed.

### How to fix it

Lower the control cost, raise the impact of the target, or accept the risk on purpose. The report lists every accepted path with its risk, so the decision is visible.

### Example that triggers it

```bash
cutproof solve feed.json --metric risk --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 100
    }
  ],
  "risk": {
    "start_probability": {
      "u1": 0.5
    },
    "impact": {
      "s1": 20
    }
  }
}
```

### Example that does not trigger it

```bash
cutproof solve feed.json --metric risk --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ],
  "risk": {
    "start_probability": {
      "u1": 0.5
    },
    "impact": {
      "s1": 20
    }
  }
}
```

## `cutproof/blind-path`

- **Name:** BlindPath
- **Severity:** error
- **Applies to:** path, control, edge

An attack path reaches a target and no available control can cut it.

### Why it fires

Every edge of the path is outside the catalog of every enabled control, or the only controls on it are disabled or excluded. cutproof reports the path and the edges it cannot remove. It never hides a blind path.

### How to fix it

Add a control that removes one edge of the path, or remove the path from the scope. A blind path is a gap in the inventory, not a cheap cut.

### Example that triggers it

```bash
cutproof solve feed.json --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ]
}
```

### Example that does not trigger it

```bash
cutproof solve feed.json --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

## `cutproof/incomplete-scope`

- **Name:** IncompleteScope
- **Severity:** warning
- **Applies to:** path, enumeration

Path enumeration was capped, depth-limited or timed out.

### Why it fires

The path set is a sample of the graph, so the minimum is only over the paths that were seen. The plan then says optimal: false and keeps the scope flag.

### How to fix it

Raise --max-paths, --max-depth or --time-limit, or run --exhaustive, until the scope is complete. Re-read the certificate before you call the cut minimal.

### Example that triggers it

```bash
cutproof solve feed.json --max-paths 1 --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    },
    {
      "id": "s2",
      "path": "H1/s2",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

### Example that does not trigger it

```bash
cutproof solve feed.json --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    },
    {
      "id": "s2",
      "path": "H1/s2",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

## `cutproof/verify-failed`

- **Name:** VerifyFailed
- **Severity:** error
- **Applies to:** plan, feed, certificate

The saved plan does not verify against the feed.

### Why it fires

The plan body does not match its plan_sha256, the feed does not match feed_sha256, a cut path survives, the cost differs, or the dual certificate is not feasible. Any of these means the plan cannot be used as proof.

### How to fix it

Write the plan again with cutproof solve on the same feed, and check the feed_sha256. Do not edit a plan by hand: verify trusts the hash, not the editor.

### Example that triggers it

```bash
cutproof verify feed.json plan.json --format sarif
```

Then set total_cost to a smaller value, so the plan hash no longer matches.

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

### Example that does not trigger it

```bash
cutproof verify feed.json plan.json --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

## `cutproof/verify-warning`

- **Name:** VerifyWarning
- **Severity:** warning
- **Applies to:** plan, fingerprint, scope

Verification passed but cannot confirm every part of the plan.

### Why it fires

The plan has no fingerprint, optimality could not be re-confirmed within the node budget, or the scope was incomplete. The plan is not wrong; it is less proven than it claims.

### How to fix it

Write the plan with cutproof solve so it carries a fingerprint, re-run verify with --no-budget, and close the scope before you rely on optimality.

### Example that triggers it

```bash
cutproof verify feed.json plan.json --format sarif
```

Then delete the fingerprint object, so drift cannot be checked.

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```

### Example that does not trigger it

```bash
cutproof verify feed.json plan.json --format sarif
```

```json
{
  "accounts": [
    {
      "id": "u1"
    }
  ],
  "hosts": [
    {
      "id": "h1"
    }
  ],
  "shares": [
    {
      "id": "s1",
      "path": "H1/s1",
      "host": "h1",
      "allowed_accounts": [
        "u1"
      ],
      "sensitive": true
    }
  ],
  "controls": [
    {
      "id": "cut_u1",
      "type": "disable_account",
      "account": "u1",
      "cost": 5
    }
  ]
}
```
