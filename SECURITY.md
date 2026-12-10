# Security policy

## What cutproof is

cutproof is a defensive posture-analysis tool. It reads a JSON description of
authorized access relationships, enumerates simple attack paths, and computes a
minimum-cost set of remediation controls. It does not scan, authenticate,
exploit, or send traffic.

## Report a vulnerability

Do not open a public issue for a vulnerability that could affect users.
Contact the maintainers through the repository's private security advisory
feature, or email the address listed in the repository metadata. Include:

- the affected version,
- a minimal feed or plan that reproduces the issue,
- the expected and actual behavior,
- whether the issue is memory/CPU exhaustion, path escape, hash bypass, or a
  correctness error in the certificate.

## Threat model and limits

- The feed is **untrusted input**. Parsing rejects duplicate JSON keys,
  NaN/Infinity, mixed types, dangling references, non-regular files, symlinks,
  oversized files, too many controls, and path/depth caps outside hard limits.
- Path enumeration and the exact search have time and node budgets. They can
  return `scope_incomplete` or `NOT PROVEN`; they must not be treated as a
  complete assessment.
- A plan hash and feed hash detect simple edits. They are **not signatures**.
- Risk inputs are estimates supplied by the user. cutproof does not calibrate
  probabilities or impacts.
- Real posture feeds are sensitive. Do not commit them. Generated plans can
  reveal control gaps and path structure; keep them out of public repositories.
- The model is only as complete as the feed. A missing relationship is a
  missing path, and a blind path is reported, not solved.

## Supported versions

Security fixes are provided for the current release series. The package has no
runtime third-party dependencies; keep the Python runtime and development tools
up to date.
