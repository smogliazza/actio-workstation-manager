# 0028. Catalog schema v2 with provenance

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
The 1.0 brief requires catalog entries to declare source, version behaviour, permissions, verification, removal and provenance. Format v1 has none of this, and users cannot see that some entries are proprietary.

## Decision
Catalog schema v2 adds, per install method: `source` (for example the Ubuntu archive component or Flathub), `privileges` (root or user), `removal` behaviour and `verification`; per component: `license` and `homepage`. The loader accepts v1 and v2; the bundled catalog moves to v2. The catalog JSON Schema is generated from the models and checked for freshness in CI. `license` is mandatory for new entries and for Flatpak or proprietary entries; existing Ubuntu archive entries may
reference the package's Debian copyright file instead (owner's answer to the 0.2.0 plan, question 2).

## Consequences
Plans and `catalog <id>` can show where software comes from and what it needs. Custom catalogs in v1 keep working.
