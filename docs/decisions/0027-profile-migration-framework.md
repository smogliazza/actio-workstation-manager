# 0027. In-memory profile migrations

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
The portability spec promises explicit, tested migrations from older formats, but the parser rejects every version other than 1. Format v2 arrives with typed parameters in 0.3.0, and 1.0 requires a tested migration from an older format.

## Decision
A registry of pure functions `v(N) → v(N+1)` on plain data. After the version gate and before validation, a document is migrated step by step to the current version; the user's file is never rewritten. Versions newer than supported are still refused. Until v2 exists, the framework is tested with a synthetic older version defined only in tests.

## Consequences
Format v2 can be introduced in 0.3.0 by adding one step and its tests. The same functions migrate profiles stored in the database (0026).
