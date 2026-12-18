# 0005. Profiles reference catalog ids only

- Status: Accepted
- Date: 2026-12-16

## Context
Embedding definitions in profiles would let an imported file supply package names or commands.

## Decision
Profiles reference components and stacks by catalog id. Definitions always come from the local catalog.

## Consequences
A profile that names an unknown component is blocked; no code or definition is ever imported.
