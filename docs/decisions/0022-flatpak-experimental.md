# 0022. Flatpak is experimental until verified end to end

- Status: Accepted (owner decision)
- Date: 2026-12-17

## Context
The Flatpak adapter has never been run against real Flatpak, and its offline and system-remote handling has known gaps.

## Decision
Flatpak stays available but is labelled experimental in documentation and output. It is not part of the supported 1.0 feature matrix until it passes a real VM test; then the owner may promote it.

## Consequences
1.0 acceptance criterion 7 is met by exclusion until promotion.
