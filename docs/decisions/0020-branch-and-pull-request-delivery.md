# 0020. Delivery through local branches and pull requests; ZIP snapshots deprecated

- Status: Accepted (owner decision); amended by 0030 (Claude commits and pushes checkpoint branches)
- Date: 2026-12-17

## Context
ZIP snapshots were a workaround for working in Claude Chat without repository access. Development now uses Claude Code on the owner's machine.

## Decision
Claude makes changes in a named local branch and never commits or pushes. The owner reviews, commits, pushes, opens a pull request and merges to `main`. Milestone ZIP snapshots are no longer produced.

## Consequences
History lives in Git from the first change. Each checkpoint report names its branch.
