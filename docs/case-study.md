# Case study: cutting a realistic network

## The problem

A mid-size company has two ways into the network: a web portal and a VPN
gateway. Behind them sit an application server, a file server and a domain
controller. Two shares are sensitive: finance and HR. The security team has a
catalog of possible remediations, each with a cost in engineer hours. They want
the cheapest set of remediations that closes every attack path to the sensitive
shares, and they want a proof that no cheaper set exists.

The inventory is `examples/realistic-network.json`: 14 nodes (5 accounts, 2
groups, 5 hosts, 2 shares) and 13 controls. Some paths can be cut. The path
`helpdesk-admins -> hr-share` has no control at all, so paths through that group
cannot be cut. The model reports these as blind spots instead of hiding them.

## The inventory

```json
{
  "accounts": [
    {"id": "web-svc", "name": "Web Portal Service", "type": "service_account"},
    {"id": "vpn-user", "name": "Remote VPN User", "type": "domain_user"},
    {"id": "backup-svc", "name": "Backup Service", "type": "service_account"},
    {"id": "helpdesk", "name": "Helpdesk Operator", "type": "domain_user"},
    {"id": "svc-legacy", "name": "Legacy Sync Service", "type": "service_account"}
  ],
  "groups": [
    {"id": "helpdesk-admins", "name": "Helpdesk Admins", "members": ["helpdesk", "svc-legacy"]},
    {"id": "server-admins", "name": "Server Admins", "members": ["backup-svc"]}
  ],
  "hosts": [
    {"id": "web-portal", "name": "WEB01", "reachable_accounts": ["web-svc"], "local_admin_accounts": ["web-svc"]},
    {"id": "vpn-gw", "name": "VPN01", "reachable_accounts": ["vpn-user"]},
    {"id": "app-01", "name": "APP01", "reachable_accounts": ["web-svc", "vpn-user", "backup-svc"], "local_admin_accounts": ["backup-svc"]},
    {"id": "file-01", "name": "FILE01", "reachable_accounts": ["backup-svc", "helpdesk"], "local_admin_accounts": []},
    {"id": "dc-01", "name": "DC01", "reachable_accounts": ["backup-svc"], "local_admin_accounts": ["backup-svc"]}
  ],
  "shares": [
    {"id": "finance-share", "host": "file-01", "sensitive": true,
     "allowed_accounts": ["web-svc", "vpn-user", "backup-svc"],
     "allowed_groups": ["server-admins"]},
    {"id": "hr-share", "host": "file-01", "sensitive": true,
     "allowed_accounts": ["helpdesk"], "allowed_groups": ["helpdesk-admins"]}
  ],
  "controls": [
    {"id": "c-revoke-web-finance", "type": "remove_share_access", "principal": "web-svc", "share": "finance-share", "cost": 5},
    {"id": "c-revoke-vpn-finance", "type": "remove_share_access", "principal": "vpn-user", "share": "finance-share", "cost": 3},
    {"id": "c-revoke-backup-finance", "type": "remove_share_access", "principal": "backup-svc", "share": "finance-share", "cost": 20},
    {"id": "c-revoke-group-finance", "type": "remove_share_access", "principal": "server-admins", "share": "finance-share", "cost": 10},
    {"id": "c-remove-backup-membership", "type": "remove_membership", "account": "backup-svc", "group": "server-admins", "cost": 4},
    {"id": "c-revoke-helpdesk-hr", "type": "remove_share_access", "principal": "helpdesk", "share": "hr-share", "cost": 7}
  ]
}
```

(The real file also has the disable-account and segmentation controls. They are
included above in shortened form and are shown by `cutproof analyze`.)

## The command

```text
$ cutproof solve examples/realistic-network.json --targets finance-share
```

```text
CUTPROOF — minimum-cost cut
==============================================================================
feed        : examples\realistic-network.json
paths       : 4 total, 4 cuttable, 0 blind
enumeration : complete
controls    : 13 enabled, 0 excluded, 0 disabled
metric      : cost
status      : OPTIMAL (proven by dual bound)
cost        : 32
lower bound : 32
search      : 1 node(s), 0.000 s
scope       : complete

Selected controls
------------------------------------------------------------------------------
  ID                           TYPE                   COST  PATHS
  c-remove-backup-membership   remove_membership         4      1
  c-revoke-backup-finance      remove_share_access      20      1
  c-revoke-vpn-finance         remove_share_access       3      1
  c-revoke-web-finance         remove_share_access       5      1

Certificate
------------------------------------------------------------------------------
  cuttable paths closed or accepted : 4/4
  dual lower bound                  : 32
  gap                               : 0

Forced by reduction: c-revoke-vpn-finance, c-revoke-web-finance
Dominated controls removed: c-disable-vpn-user, c-disable-web-svc, c-revoke-group-finance
```

## All targets: a cut plus two blind spots

```text
$ cutproof solve examples/realistic-network.json
```

```text
CUTPROOF — minimum-cost cut
==============================================================================
feed        : examples\realistic-network.json
paths       : 7 total, 5 cuttable, 2 blind
enumeration : complete
controls    : 13 enabled, 0 excluded, 0 disabled
metric      : cost
status      : OPTIMAL (proven by dual bound)
cost        : 39
lower bound : 39
search      : 1 node(s), 0.000 s
scope       : complete

Selected controls
------------------------------------------------------------------------------
  ID                           TYPE                   COST  PATHS
  c-remove-backup-membership   remove_membership         4      1
  c-revoke-backup-finance      remove_share_access      20      1
  c-revoke-helpdesk-hr         remove_share_access       7      1
  c-revoke-vpn-finance         remove_share_access       3      1
  c-revoke-web-finance         remove_share_access       5      1

Certificate
------------------------------------------------------------------------------
  cuttable paths closed or accepted : 5/5
  dual lower bound                  : 39
  gap                               : 0
  residual (uncuttable)             : 2 path(s)

Forced by reduction: c-revoke-helpdesk-hr, c-revoke-vpn-finance, c-revoke-web-finance
Dominated controls removed: c-disable-helpdesk, c-disable-vpn-user, c-disable-web-svc, c-revoke-group-finance

Blind spots (report these, they cannot be cut with this catalog)
------------------------------------------------------------------------------
  helpdesk -> helpdesk-admins -> hr-share
    no control for: can_access_share:helpdesk-admins->hr-share
  svc-legacy -> helpdesk-admins -> hr-share
    no control for: member_of:svc-legacy->helpdesk-admins, can_access_share:helpdesk-admins->hr-share
```

The exit code is `1` because two blind paths remain. `--allow-residual` makes
the exit code `0` when every cuttable path is closed and the two blind paths are
known. Blind paths are not a solver failure: they mean the control catalog cannot
close them. The fix is a new control (for example, remove the group ACL on
`hr-share`).

## SARIF output

```text
$ cutproof solve examples/realistic-network.json --format sarif -o cutproof.sarif
```

`cutproof.sarif` is SARIF 2.1.0. Its `results` array has one entry per blind
path:

```json
{
  "ruleId": "cutproof/blind-path",
  "level": "error",
  "message": {
    "text": "Blind path (no control): helpdesk -> helpdesk-admins -> hr-share; uncuttable edges: can_access_share:helpdesk-admins->hr-share"
  },
  "locations": [
    {"physicalLocation": {"artifactLocation": {"uri": "examples/realistic-network.json"}}}
  ],
  "properties": {
    "path": ["helpdesk", "helpdesk-admins", "hr-share"],
    "uncuttable": ["can_access_share:helpdesk-admins->hr-share"]
  }
}
```

A second result covers `svc-legacy -> helpdesk-admins -> hr-share`. These
results show up in the GitHub Security tab when the SARIF file is uploaded.

## What the result means

For the finance share, the minimum cut is 32: revoke web (5), revoke VPN (3),
revoke the backup account ACL (20), and remove the backup account from
`server-admins` (4). The last control is the subtle one. The backup account
reaches finance twice: once directly and once through the `server-admins` group.
Revoking only the three account ACLs costs 28 but leaves the group path open.
Disabling the two entry accounts and the backup account costs 48. Segmenting the
file server costs 40 and closes nothing, because segmentation removes reachability
and local-admin edges, not share ACLs. So a human who picks "the obvious"
remediations either overpays or leaves a path open. The solver proves that 32 is
the cheapest complete cut (`lower bound: 32`, `gap: 0`).

The HTML report shows the same plan in one file:

```text
$ cutproof solve examples/realistic-network.json --targets finance-share -o plan.json
$ cutproof report plan.json --format html -o report.html
```

Open `report.html` in a browser. It has no external dependencies.
