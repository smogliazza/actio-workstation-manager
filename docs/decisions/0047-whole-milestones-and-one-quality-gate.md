# 0047. Whole milestones on one branch; real-system checks in one 1.0 quality gate

- Status: Accepted (owner, 2026-12-19)
- Date: 2026-12-19

## Context
After merging 0.6.0 the owner said: skip tests until 1.0, check quality there and fix everything at once; go faster;
deliver entire steps; they merge only finished milestones, no sub-steps. Until then each milestone was delivered as
stacked checkpoint branches (0020, 0030) and each exit gate asked for VM runs. The 0.6.0 VM checks were not run.

## Decision
- **Delivery:** one branch per milestone (`feat/<version>-<topic>`), as many commits as needed, one pull request.
  No checkpoint branches. This replaces the stacked-branch rule of 0020 and 0030; the rest of 0030 stands (Claude
  commits and pushes, the owner merges; never merge, tag, force-push or touch `main`).
- **Checks:** every milestone keeps its automated tests and CI green. Checks that need a real system (VM end-to-end,
  the two-VM round trip, online catalog sources, the platform matrix, recorded fixtures) are not run per milestone;
  they accumulate in [the 1.0 quality gate](../project/verification/1.0-quality-gate.md), run once, and everything
  they find is fixed before 1.0. Documents keep saying what was and was not verified.
- **Roadmap:** the old 0.7.0 (platform validation) was only VM work, so it moves into the 1.0 quality gate. The
  remaining milestones become 0.7.0 beta hardening and 0.8.0 release candidate, then the 1.0 quality gate and 1.0.

## Consequences
Faster delivery, at the price of finding real-system problems late and in one batch. Exit gates of 0.6.0 to 0.8.0
are "CI green on the pull request"; 1.0 cannot be released until the quality gate passes.
