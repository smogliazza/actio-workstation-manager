# 0036. The owner delegates planning decisions from 0.4.0 on

- Status: Accepted (owner, 2026-12-19)
- Date: 2026-12-19

## Context
[0019](0019-milestone-gates.md) starts a milestone only after the owner approves its plan, and the plans so far ended
with questions for the owner. After 0.3.0 the owner asked Claude to take more independence: decide what best serves
the project's goal, build the whole milestone, and stop only for the final pull request or when manual tests are
needed.

## Decision
From 0.4.0, Claude writes the milestone plan and its decision records, marks them accepted under this delegation,
and builds every checkpoint without waiting for approval. The questions a plan would have asked are answered in the
plan, with the reasoning, so the owner can overturn any of them when reviewing the pull request. Unchanged: the
owner reviews and merges every pull request and tags releases (0030); Claude never touches `main`; exit gates still
need the tests they name, and Claude asks the owner for manual or VM tests when they are needed; nothing changes a
real system outside a disposable VM.

## Consequences
Faster milestones; review moves to the end. A decision the owner rejects at review costs rework on the stacked
branches, so plans keep decisions reversible and record their trade-offs.
