# 0040. Remote catalog sources are Git repositories pinned to a commit

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The 1.0 brief asks for local and remote Git catalogs with validation, a trust model and provenance (acceptance
criterion 10: untrusted catalog content cannot silently execute privileged arbitrary code). Until 0.4.0 only the
bundled catalog and local directories load. A remote catalog is the first input that decides what gets installed and
comes from someone the user may not know.

## Decision
- A source is added explicitly: `workstation source add NAME URL --commit SHA [--path DIR] [--allow-root]`. The
  commit is a full 40-character SHA-1: there are no branches, tags or "latest", and nothing updates by itself.
- URLs are `https://` (and `file://` or a local path, for offline mirrors and tests). Git runs with an argument list,
  `GIT_TERMINAL_PROMPT=0`, no system or global Git configuration, hooks disabled, other protocols refused. The
  repository is fetched into a bare cache (`git init --bare`, `git fetch --depth 1 URL SHA`); files are read with
  `git cat-file` at the pinned commit, so nothing is checked out: no hooks, filters, submodules or LFS run.
- The source's catalog files are the `*.yaml` directly in `--path` (default `catalog`), format 3 only, at most 50
  files of 256 KiB. They must load together with every other catalog under the usual rules before the source is
  added.
- When a source is added or updated, its files are copied into the state folder
  (`catalogs/<name>/<commit>/`, mode 0600) and their SHA-256 digests stored in the database (migration 4). Every load
  checks the digests: a missing or changed file disables that source with a finding (`catalog_source_invalid`), it
  never loads altered content. Loading needs no network, so planning works offline.
- `workstation source update NAME --commit SHA` fetches the new commit, shows what changes (components added,
  removed or changed, new root installs) and asks before switching. `source remove` forgets the source and its files.
- Signed commits are not required in 0.5.0: the commit pin plus the digests make the content fixed and reviewable;
  signature checking needs a key distribution story and is reconsidered with 0.8.0's security review.

## Consequences
A catalog author cannot change what a user installs without the user accepting a new commit. Users who want
updates must run `source update`. A repository that rewrites history does not affect users already pinned (their
cached copy keeps working); re-fetching a commit that disappeared fails and says so.
