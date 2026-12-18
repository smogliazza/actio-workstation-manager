# Roadmap

Release train from 0.1.0 to 1.0 ([0019](../decisions/0019-milestone-gates.md)). Each milestone has an exit gate and
starts after the owner approves its plan. Details, acceptance criteria and risks: [implementation plan](implementation-plan.md).

| Version | Focus | Status |
|---|---|---|
| 0.1.0 | First implementation: profiles, APT/Flatpak, plan/apply, capture, drift, CLI, web page | RELEASED 2026-12-17 |
| 0.1.1 | Stabilization: defects, license metadata, packaging, CI, tests, docs | CODE COMPLETE; Ubuntu 26.04 VM checks passed 2026-12-18; awaiting CI confirmation and the `v0.1.1` tag |
| 0.2.0 | Engine and catalog contracts: service split, typed domain, adapter contracts, profile and DB migrations, catalog v2 | CODE COMPLETE; VM checks passed 2026-12-18; awaiting CI on the pull request, merge and the `v0.2.0` tag |
| 0.3.0 | Runtime and configuration management: typed parameters (format v2), mise, Git/shell config | PLANNED |
| 0.4.0 | GUI foundation: Tauri/Vue decision, UI ↔ service contract, composer and plan review | PLANNED |
| 0.5.0 | Community catalogs: remote Git catalogs, trust model, provenance | PLANNED |
| 0.6.0 | Migration and drift: capture review, selective import, profile diff, remediation plans | PLANNED |
| 0.7.0 | Platform validation: Ubuntu and Ubuntu Studio 26.04 matrix | PLANNED |
| 0.8.0 | Beta hardening: usability, accessibility, packaging, security review | PLANNED |
| 0.9.0 | Release candidate: feature freeze, install/upgrade/uninstall and migration tests | PLANNED |
| 1.0.0 | Stable: all 16 acceptance criteria of the 1.0 brief | PLANNED |

Supported scope for 1.0: Ubuntu 26.04 LTS amd64 (Ubuntu Studio tested as a flavor), APT adapter. Flatpak is
experimental until verified ([0022](../decisions/0022-flatpak-experimental.md)).
Out of scope: Windows/macOS, fleet management, cloud sync, personal-data backup, a hosted marketplace.
