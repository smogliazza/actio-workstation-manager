# Current status

**Version 0.1.1** (code complete, not yet released: the exit gate is pending). Updated 2026-12-17.
The [implementation plan](implementation-plan.md) was approved by the owner on 2026-12-17.

| Checkpoint | Scope | State |
|---|---|---|
| 0.1.1-a | License metadata, packaging, documentation reorganization, decision records | Committed by the owner (`chore/0.1.1a-docs-license`) |
| 0.1.1-b | Correctness fixes B1–B11 with regression tests | Committed by the owner (`fix/0.1.1b-correctness`) |
| 0.1.1-c | CI hardening, missing tests, version 0.1.1 | Done in branch `ci/0.1.1c-ci-tests-release` (on top of b), **awaiting owner review** |
| Exit gate | CI run on GitHub, Ubuntu 26.04 VM checks | **Owner**: [checklist](verification/0.1.1-exit-gate.md) |

## Implemented
Profile format v1 (YAML, JSON), strict import, export, APT adapter, Flatpak adapter (experimental), 52 components and
10 stacks, planning with recheck and stale-plan rejection, apply, remove (only what Workstation Manager installed),
capture, drift, doctor, history, custom local catalogs, loopback web interface (cannot apply).
MIT license, holder Santiago Efrain Mogliazza Pereira, declared in package metadata.

## Verified
2026-12-17, on WSL2 Ubuntu 24.04 with Python 3.14.11 in a uv venv (not the target platform):
- After 0.1.1-c: `pytest` 98 passed on Python 3.13.18 and 3.14.11; `ruff check .`, `ruff format --check .` and
  `mypy` (strict, src) clean; line coverage 95 % (CLI 98 %).
- CI workflow: passes `actionlint`; the package job's steps were reproduced locally (build, `twine check --strict`,
  examples valid against the JSON Schema, wheel installed in a clean venv reports the right version and validates
  the examples). The workflow itself has **not** run on GitHub yet.
- `python -m build` (after 0.1.1-a): sdist and wheel build; wheel declares `License-Expression: MIT`; the extracted
  sdist installs and its tests pass.
- Installed CLI, read-only, against real dpkg/APT 2.7 (custom catalog listing 24.04): plan with real
  `apt-get --simulate`, custom-catalog labels and adoption list in the plan, `catalog_changed` when applying without
  the plan's `--catalog`, confirmation refused leaves nothing recorded, busy/privileged GUI port gives
  `port_unavailable`; doctor. Nothing was installed.

Reported by 0.1.0, not re-run since:
- End to end in an Ubuntu 26.04 chroot with sudo-rs: plan, apply, empty second plan, export, import, remove, drift.
- Web interface in Chromium: compose, plan, export, preview, tabs.

## Not verified
- Anything on Ubuntu 26.04 since 0.1.0 (APT 3.1, sudo-rs); `apply`/`remove` on a real system.
- A real 26.04 desktop or Ubuntu Studio; the sudo password prompt; a second machine.
- Flatpak against real Flatpak, and the four Flathub application ids.
- Installing most of the 52 components; `pipx install`; the GitHub Actions workflow on GitHub; arm64.

## Known issues
- Fixed in 0.1.1-b, pending owner review: B1–B11 of the [audit](audits/2026-12-17-1.0-continuation-audit.md) §4.
  The Flatpak changes (B6) are unit-tested with simulated output only; the phrases used to tell "app not found"
  from "Flathub unreachable" must be confirmed against real Flatpak.
- Deferred to 0.2.0: B14 dpkg conffile policy, B15 repeated subprocess calls.
- A custom catalog cannot redefine a bundled package (consequence of the B1 fix); extending a bundled entry to
  another release requires a change to the bundled catalog.
- Flatpak (experimental) runtimes are not listed in plans. Constraints compare upstream versions; only the APT
  candidate is considered; no downgrades. Secret detection in name/description is heuristic.

## Not implemented
Typed component configuration, profile and database migrations, remote Git catalogs, catalog provenance metadata,
diagnostic report export, mise/Docker/Snap/release-binary adapters, Tauri/Vue desktop, other distributions.

## Platform facts (checked in documentation on 2026-12-16, not tested)
Ubuntu 26.04 ships Python 3.14, APT 3.1 and sudo-rs by default.

## Next
Owner reviews branch `ci/0.1.1c-ci-tests-release`, merges the 0.1.1 work to `main` through a pull request, and runs
the [exit-gate checklist](verification/0.1.1-exit-gate.md). After the gate: plan 0.2.0 (engine and catalog contracts)
for owner approval.
