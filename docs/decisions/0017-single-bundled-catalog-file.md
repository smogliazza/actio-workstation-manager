# 0017. Single bundled catalog file

- Status: Accepted
- Date: 2026-12-17

## Context
One file per component adds structure without benefit at 52 components.

## Decision
Ship one `data/catalog.yaml`.

## Consequences
Revisit when the catalog grows or gains per-entry provenance (0.2.0).
