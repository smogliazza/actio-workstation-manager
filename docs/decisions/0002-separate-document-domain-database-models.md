# 0002. Document, domain and database models are separate

- Status: Accepted
- Date: 2026-12-16

## Context
Serializing database rows as the public file format couples storage changes to a public contract.

## Decision
The public document models (versioned), the domain models and the database rows are kept separate. A database change must not change the file format.

## Consequences
Some mapping code. The 0.1.0 store still saves profiles as format-v1 JSON; a profile-format migration must therefore also migrate stored rows (planned for 0.2.0).
