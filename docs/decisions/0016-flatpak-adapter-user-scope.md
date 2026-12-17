# 0016. Flatpak adapter, user scope, Flathub configured by the user

- Status: Accepted; amended by [0022](0022-flatpak-experimental.md)
- Date: 2026-12-17

## Context
Several priority tools (VS Code, DBeaver, Postman, Bruno) are not in the Ubuntu archive.

## Decision
Add a Flatpak adapter that installs per user from a Flathub remote the user configured. Adding remotes stays a user action.

## Consequences
Flatpak runtimes are not listed in plans because Flatpak has no dry run.
