# 0042. A validation command for catalog authors

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
Catalog contributors need to know whether their files load before anyone adds their repository, with the same rules
the program applies, and in CI.

## Decision
`workstation check-catalog PATH...` validates catalog files or directories against the bundled catalog: format and
schema, package-name patterns, references, cycles, shadowing, and which installs need the root grant. It prints one
line per problem (or JSON with `--json`), exits 0 when everything loads and 2 otherwise, never touches the state
folder, and needs no network. Contributor documentation explains how to publish a catalog repository and how users
pin it.

## Consequences
The rules live in one place (`catalog.py`); the command is a thin use of the loader, so it cannot drift from what
`source add` accepts.
