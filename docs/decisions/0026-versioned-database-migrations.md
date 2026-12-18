# 0026. Versioned SQLite migrations

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
The store uses `CREATE TABLE IF NOT EXISTS` only. Per-operation history needs new tables, and stored profiles are format-v1 documents that must move with future formats. Users already have 0.1.x databases.

## Decision
Track the schema in `PRAGMA user_version`. Migrations are ordered steps, each in its own transaction. Before migrating, copy the database to `state.db.bak-v<old>`. A database newer than the application is refused with a clear error, never modified. A migration step may migrate stored profiles through the profile migration framework (0027).

## Consequences
Upgrades keep user data and are reversible by restoring the backup. Every migration needs a test that starts from a database made by an older release.
