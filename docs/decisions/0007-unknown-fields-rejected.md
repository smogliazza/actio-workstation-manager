# 0007. Unknown fields are rejected; integer schema version

- Status: Accepted
- Date: 2026-12-16

## Context
Ignoring unknown fields hides typos and silently drops intent.

## Decision
Every level of the document rejects unknown fields. `schema_version` is an integer checked before full validation.

## Consequences
Any added field requires a new schema version and a migration.
