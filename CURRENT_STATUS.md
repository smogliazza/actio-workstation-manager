# Current status

**Version 0.1.0.** The owner asked on 2026-12-16 for the whole implementation at once, replacing phase-by-phase approval.

## Implemented
Profile format v1 (YAML, JSON), strict import, export, APT and Flatpak adapters, 52 components and 10 stacks,
planning, apply, remove, capture, drift, doctor, history, custom local catalogs, loopback web interface.

## Verified (2026-12-17)
- pytest: 39 passed. ruff and mypy --strict: clean.
- End to end in an Ubuntu 26.04 chroot with sudo-rs (passwordless): plan, apply, empty second plan,
  export, import into an empty store, remove, drift.
- Web interface driven in Chromium on the development host: compose, plan, export, preview, tabs.

## Not verified
- A real 26.04 desktop or Ubuntu Studio install; the sudo password prompt; a second physical machine.
- The Flatpak adapter against real Flatpak, and the four Flathub application ids.
- Installing most of the 52 components (package names were checked for a representative set).
- `pipx install .`; the CI workflow; arm64.

## Not implemented
Tauri/Vue desktop app, FastAPI, Snap/mise/Docker-image/Nix/Ansible adapters, third-party APT repositories,
service and desktop configuration, component parameters, remote Git catalogs, schema migrations, Debian and other distributions.

## Known limitations
- Flatpak runtimes are not listed in plans.
- Constraints compare upstream versions; only the APT candidate is considered; no downgrades.
- Secret detection in name/description is heuristic.

## Open
License approval (Apache-2.0 proposed). No LICENSE file yet, so others have no right to reuse the code.

## Next
Test on a real 26.04 machine or VM; verify Flatpak.
