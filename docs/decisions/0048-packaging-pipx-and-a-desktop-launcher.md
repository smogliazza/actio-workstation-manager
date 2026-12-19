# 0048. Packaging for 1.0: pipx, plus a desktop launcher for the GUI

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The release train asks for "packaging (pipx and the chosen desktop path)". The GUI is a local web application
(0037) started by `workstation gui`. Native packages (deb, snap, Flatpak) need signing, repositories and a
maintenance story that 1.0 does not need, and a Flatpak or snap sandbox would prevent the app from driving APT.

## Decision
- The supported installation for 1.0 is **pipx** (`pipx install workstation-manager` from a wheel or the
  repository); the README leads with it. `python3 -m workstation_manager` keeps working from a checkout.
- The "desktop path" is a **launcher**: `workstation desktop install` writes
  `~/.local/share/applications/workstation-manager.desktop` (mode 0600, written atomically) that runs
  `workstation gui` in a terminal (so the link and Ctrl+C are visible) through the absolute path of the current
  executable; an existing file it did not write is left alone; `workstation desktop remove` deletes it. Nothing is written outside the
  user's home, nothing runs as root.
- deb, snap and Flatpak packages are reconsidered after 1.0.

## Consequences
Users get a menu entry for the GUI without a new packaging toolchain. The launcher must be reinstalled if the
executable moves (the command says so).
