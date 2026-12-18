# 0021. Documentation layout and one file per decision

- Status: Accepted
- Date: 2026-12-17

## Context
Project-management, design and community documents were mixed in the repository root, and all decisions lived in a single table.

## Decision
Root keeps only what tools and conventions expect there: README, LICENSE, CHANGELOG, CLAUDE.md, VERSION. GitHub community files live in `.github/`. Everything else lives under `docs/` in `design/`, `specs/`, `decisions/` and `project/`, with lowercase kebab-case names. Decisions are recorded one per file as `docs/decisions/NNNN-title.md` (context, decision, consequences) and indexed in `docs/decisions/README.md`. Superseded decisions are kept and marked, never deleted.

## Consequences
Links had to be updated once. New decisions get the next number.
