# 0008. APT through sudo for execution

- Status: Accepted; amended by [0016](0016-flatpak-adapter-user-scope.md)
- Date: 2026-12-16

## Context
A polkit helper is a larger privileged surface than needed for a CLI.

## Decision
The application runs as the user. Only the APT execute and remove steps elevate, through `sudo` with an argument list.

## Consequences
Small privileged surface. Revisit a narrower helper together with the desktop GUI (0.4.0).
