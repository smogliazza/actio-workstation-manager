# 0034. mise adapter for language runtimes (experimental)

- Status: Accepted (owner approved the 0.3.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
Developers need several versions of Node.js, Python or Go; the archive offers one. mise installs runtimes per user,
downloads them from upstream and records them in `~/.config/mise/config.toml`.

## Decision
A `mise` install method in user scope: `mise use --global TOOL@VERSION` to install, `mise ls --global --json` to
inspect, `mise unuse --global` to remove. Capabilities: approximate simulation, version pinning, no root, network
required, no package lists. The `mise` program itself comes only from the Ubuntu archive (as the `mise` component);
no third-party APT repository is added. Tool names and versions come from the catalog and the profile's
constraint, are checked against a strict pattern and are never passed through a shell. mise is **experimental**
(like Flatpak, 0022) until its e2e passes on the Ubuntu 26.04 VM.

## Consequences
mise's own downloads and checksums are trusted as the user's choice; the plan says so. Runtimes installed by mise
before Workstation Manager are adopted as preexisting.
