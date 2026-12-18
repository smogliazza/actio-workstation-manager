# 0030. Claude commits and pushes checkpoint branches; the owner merges

- Status: Accepted (owner decision, 2026-12-18); amends 0020
- Date: 2026-12-18

## Context
Under 0020 the owner committed and pushed every checkpoint by hand. For 0.2.0 the owner asked Claude to finish all
remaining checkpoints, commit and push them, and hand over one test guide at the end.

## Decision
Claude commits each checkpoint to its own branch (conventional commit messages) and pushes the branch to `origin`.
Checkpoint branches are stacked: each starts from the previous one. Claude does not merge, rebase published
branches, force-push, tag or change `main`; the owner opens or reviews the pull requests and merges. Claude still
never claims a test ran unless it did.

## Consequences
The owner reviews pushed branches instead of a working tree. Each report names the branches and commits pushed.
