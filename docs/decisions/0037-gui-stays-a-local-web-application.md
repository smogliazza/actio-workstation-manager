# 0037. The GUI stays a local web application served by Workstation Manager

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The 1.0 brief lists Vue 3 + TypeScript + Tauri for the desktop UI "after the UI/API contract is stable", and also
says not to adopt a tool merely because it appeared in an earlier proposal, and not to build a second UI
architecture without a migration plan. The roadmap made 0.4.0 the decision point. The interim GUI
([0014](0014-stdlib-loopback-web-gui.md)) is a standard-library loopback server with one page and no build step. The
comparison is in [GUI technology](../design/gui-technology.md).

## Decision
The product GUI for 1.0 is the local web application: the Python standard-library server on 127.0.0.1, with a token
per run and the Host check, serving pages that ship inside the Python package, written in plain JavaScript without a
build step or third-party front-end dependencies. Tauri and Vue are not adopted for 1.0. `workstation gui` opens the
default browser. A desktop launcher and icon are part of packaging (0.8.0).

Reasons: one language and one package to maintain and audit; the GUI cannot drift from the CLI because both call the
same `Service` in one process; the attack surface stays a loopback socket instead of a Rust binary plus a Python
sidecar plus an IPC bridge; packaging stays one wheel (pipx) instead of a signed desktop artifact per architecture;
Tauri would not solve elevation, which still needs sudo or polkit either way.

Revisit after 1.0 if a need appears that a browser cannot meet (tray icon, native notifications, an offline
installer for non-technical users). The versioned API of [0038](0038-versioned-local-gui-api.md) is the migration
path: a native shell could call the same API.

## Consequences
No Node.js toolchain in the build or CI (Node is used only by the test browser that Playwright installs). The page
must stay small and readable without a framework; views are split into plain modules when it grows. Browser support:
current Chromium and Firefox.
