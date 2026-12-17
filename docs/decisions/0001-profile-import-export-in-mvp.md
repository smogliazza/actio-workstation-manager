# 0001. Profile import/export is part of the MVP

- Status: Accepted (required by the owner)
- Date: 2026-12-16

## Context
Portability was originally planned after the MVP. Without it, a profile cannot be moved to another machine, which is the product's core promise.

## Decision
YAML profile import and export are first-class MVP requirements. Format, stacks and version constraints were moved into the first phase.

## Consequences
The profile format had to be designed and frozen early (see [portability spec](../specs/portability.md)).
