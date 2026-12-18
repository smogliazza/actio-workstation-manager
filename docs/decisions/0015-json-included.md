# 0015. JSON profiles included now

- Status: Accepted
- Date: 2026-12-17

## Context
JSON uses the same models as YAML and costs little.

## Decision
Support JSON as an interchange format in 0.1.0 (replaces 0010).

## Consequences
Same schema and strictness; duplicate JSON keys are rejected.
