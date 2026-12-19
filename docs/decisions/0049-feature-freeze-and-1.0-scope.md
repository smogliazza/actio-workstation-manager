# 0049. Feature freeze for 1.0 and the supported scope

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The release train makes the release candidate a feature freeze ("known issues only"). Brief criteria 7 and 8 ask that
Flatpak and a multi-version runtime manager be either verified end to end or clearly left out of the 1.0 promise.
Both have been exercised only partially: Flatpak once on a VM (0022), mise not at all on 26.04, whose archive does
not carry it (0035).

## Decision
- **Freeze:** from 0.8.0 on, no new commands, actions, catalog formats, profile formats or modules before 1.0. Allowed:
  fixes, documentation, tests, catalog data corrections, and what the 1.0 quality gate finds.
- **Supported 1.0 scope:** Ubuntu 26.04 amd64 (Ubuntu Studio 26.04 if its quality-gate rows pass); APT; the
  git-config, login-shell and default-editor modules; local and remote catalogs; CLI and local GUI; pipx install.
- **Outside the 1.0 promise:** Flatpak and mise stay *experimental*: usable, documented as such, not covered by the
  1.0 guarantees. Either is promoted only if its end-to-end steps pass on the quality-gate VMs, by a new decision.
  Debian and other releases are not supported (catalog entries do not list them).
- The brief's 16 criteria are tracked in [the 1.0 acceptance map](../project/verification/1.0-acceptance.md).

## Consequences
Criteria 7 and 8 are met by exclusion unless the gate promotes Flatpak or mise. 1.0 work is stabilization only.
