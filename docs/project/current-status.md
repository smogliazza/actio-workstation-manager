# Current status

**Version 0.1.0**, working towards **0.1.1 (stabilization)**. Updated 2026-12-17.
The [implementation plan](implementation-plan.md) was approved by the owner on 2026-12-17.

| Checkpoint | Scope | State |
|---|---|---|
| 0.1.1-a | License metadata, packaging, documentation reorganization, decision records | Done in branch `chore/0.1.1a-docs-license`, **awaiting owner review** |
| 0.1.1-b | Correctness fixes B1–B11 with regression tests | Done in branch `fix/0.1.1b-correctness` (stacked on a), **awaiting owner review** |
| 0.1.1-c | CI hardening, missing tests, release bump | Not started |

## Implemented
Profile format v1 (YAML, JSON), strict import, export, APT adapter, Flatpak adapter (experimental), 52 components and
10 stacks, planning with recheck and stale-plan rejection, apply, remove (only what Workstation Manager installed),
capture, drift, doctor, history, custom local catalogs, loopback web interface (cannot apply).
MIT license, holder Santiago Efrain Mogliazza Pereira, declared in package metadata.

## Verified
2026-12-17, on WSL2 Ubuntu 24.04 with Python 3.14.11 in a uv venv (not the target platform):
- After 0.1.1-b: `pytest` 70 passed; `ruff check .` clean; `mypy` (strict, src) clean; coverage 81 % (CLI 56 %).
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
- Installing most of the 52 components; `pipx install`; the GitHub Actions workflow; arm64.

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
Owner reviews and merges 0.1.1-a and 0.1.1-b; then checkpoint 0.1.1-c (CI, missing tests, release bump to 0.1.1).
