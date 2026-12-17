# 0006. Version constraints use upstream versions; no downgrades

- Status: Accepted
- Date: 2026-12-16

## Context
Exact Debian versions differ between releases and machines and would make most profiles fail elsewhere.

## Decision
Constraints compare the upstream part of the Debian version using `dpkg --compare-versions`. Only the APT candidate is considered; the MVP never downgrades.

## Consequences
Fewer false failures across releases; a constraint the candidate cannot meet is reported as `version_unavailable`.
