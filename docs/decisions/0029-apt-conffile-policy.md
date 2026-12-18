# 0029. APT keeps locally modified configuration files

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
Upgrades run with `DEBIAN_FRONTEND=noninteractive` but no dpkg conffile policy. A package whose configuration file was edited locally could prompt on the terminal or pick an unexpected default (audit finding B14).

## Decision
Install and upgrade with `-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold`: keep the locally modified file when the package also changed it; take the default when the file was not modified.

## Consequences
No prompts during unattended upgrades and no silent loss of local configuration. The maintainer's new version is left as `*.dpkg-dist` for the user to merge.
