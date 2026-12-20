# Roadmap

Release train from 0.1.0 to 1.0 ([0019](../decisions/0019-milestone-gates.md)). Each milestone has an exit gate and
starts after the owner approves its plan. Details, acceptance criteria and risks: [implementation plan](implementation-plan.md).

| Version | Focus | Status |
|---|---|---|
| 0.1.0 | First implementation: profiles, APT/Flatpak, plan/apply, capture, drift, CLI, web page | RELEASED 2026-12-17 |
| 0.1.1 | Stabilization: defects, license metadata, packaging, CI, tests, docs | RELEASED 2026-12-18 (tag `v0.1.1` on `a14ff98`) |
| 0.2.0 | Engine and catalog contracts: service split, typed domain, adapter contracts, profile and DB migrations, catalog v2 | RELEASED 2026-12-18 (tag `v0.2.0`) |
| 0.3.0 | Runtime and configuration management: typed parameters (format v2), mise, Git/shell config | RELEASED 2026-12-19 (tag `v0.3.0`; mise experimental, decision 0035) |
| 0.4.0 | GUI foundation: web GUI kept (0037), versioned API, composer, editor, plan review, runs and logs | RELEASED 2026-12-19 (tag `v0.4.0`) |
| 0.5.0 | Community catalogs: pinned Git sources, verification, trust and root grant, validation command | RELEASED 2026-12-19 (tag `v0.5.0`) |
| 0.6.0 | Migration and drift: capture review, selective import, profile compare, remediation plans, default editor | RELEASED 2026-12-19 (pull request #16; VM checks moved to the 1.0 quality gate, decision 0047) |
| 0.7.0 | Beta hardening: security review, performance, packaging (pipx, desktop launcher), accessibility, usability, guides | RELEASED 2026-12-19 (pull request #17) |
| 0.8.0 | Release candidate: feature freeze, install/upgrade/uninstall and migration tests from every released format | RELEASED 2026-12-19 (pull request #18) |
| 1.0 quality gate | Every real-system check at once: VM end-to-end, two-VM round trip, online sources, Ubuntu and Ubuntu Studio 26.04 matrix; fix all findings ([checklist](verification/1.0-quality-gate.md), decision 0047) | PASSED 2026-12-19 (two runs on Ubuntu 26.04.1 VMs) |
| 1.0.0 | Stable: all 16 acceptance criteria of the 1.0 brief | RELEASED 2026-12-19 (pull request #19; owner sign-off, 0050) |
| 1.1.0 | Stacks for the most-used languages from the Ubuntu archive; Docker without sudo ([0051](../decisions/0051-1.1-archive-stacks-and-docker-access.md)) | READY 2026-12-19 |
| 1.2.0 | Third-party APT repositories with pinned signing keys: Docker CE, mise, VS Code, kubectl, Helm, Terraform, Microsoft .NET | PLANNED |
| 1.3.0 | Language versions with mise (Node LTS, Python, Java, Go, Rust, Ruby, .NET); per-user CLIs with pipx and npm; [1.x quality gate](verification/1.x-quality-gate.md) | PLANNED |

Supported scope for 1.0: Ubuntu 26.04 LTS amd64 (Ubuntu Studio tested as a flavor), APT adapter. Flatpak is
experimental until verified ([0022](../decisions/0022-flatpak-experimental.md)).
Out of scope: Windows/macOS, fleet management, cloud sync, personal-data backup, a hosted marketplace.
After 1.0: general dotfiles, editor settings files and extensions ([0046](../decisions/0046-default-editor-module-dotfiles-after-1.0.md)); a manual accessibility pass; Ubuntu Studio; Flatpak or mise promoted only after their own VM runs ([0050](../decisions/0050-1.0-sign-off.md)).
