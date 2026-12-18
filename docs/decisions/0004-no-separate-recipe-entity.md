# 0004. No separate Recipe entity yet

- Status: Accepted
- Date: 2026-12-16

## Context
Component and Recipe overlap while there is one install method per component.

## Decision
Install methods live inside the catalog component.

## Consequences
Split into a separate entity when a second mechanism needs it (likely with configuration modules in 0.3.0).
