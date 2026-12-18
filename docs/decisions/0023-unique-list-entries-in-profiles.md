# 0023. Profile parser rejects duplicate list entries

- Status: Accepted; implementation planned for 0.1.1
- Date: 2026-12-17

## Context
The published profile v1 JSON Schema requires unique `architectures`, `include`, `exclude` and `depends_on` entries, but the parser accepted duplicates, so the two validators disagreed.

## Decision
The parser enforces the uniqueness the published schema already states. This is a bug fix within format v1, not a format change, and needs no schema version bump.

## Consequences
A file with duplicated entries, which the published schema already rejected, now fails with `schema_invalid` and a clear message. A parity test keeps parser and schema aligned.
