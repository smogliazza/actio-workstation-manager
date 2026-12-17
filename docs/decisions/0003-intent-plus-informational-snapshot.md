# 0003. Profiles record intent plus an optional informational snapshot

- Status: Accepted
- Date: 2026-12-16

## Context
A full lockfile pins exact versions that rarely exist on another machine or release.

## Decision
A profile records the user's intent. An optional `resolution` section records what the source machine had, for comparison only. It never supplies package names, commands or dependencies.

## Consequences
Portable across machines; not bit-for-bit reproducible.
