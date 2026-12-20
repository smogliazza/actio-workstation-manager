# GUI technology: local web application vs. Tauri + Vue

Written for [decision 0037](../decisions/0037-gui-stays-a-local-web-application.md), 2026-12-19. Nothing here was
prototyped in Tauri; the Tauri column is based on its documented architecture (a Rust core with a system WebView,
front-end assets bundled, a Python back end run as a "sidecar" process).

| Concern | Local web application (chosen) | Tauri 2 + Vue 3 + TypeScript |
|---|---|---|
| Languages and toolchains to maintain | Python only; HTML/CSS/JS without a build | Python + Rust + Node/TypeScript; Cargo and npm lockfiles |
| How the GUI reaches the services | Same process: HTTP handler calls `Service` | Rust ↔ Python sidecar over stdio or HTTP, plus WebView ↔ Rust IPC |
| Can the GUI drift from the CLI? | No: one `Service`, one version | Possible: two processes, two release artifacts to keep in step |
| Attack surface | Loopback socket, per-run token, Host check, CSP, `textContent` only | WebView IPC allow-list, sidecar process, plus whatever HTTP/stdio bridge it uses |
| Third-party dependencies | None added (pydantic already used) | Tauri crates, npm packages for Vue and tooling: supply-chain review per release |
| Packaging | Part of the wheel; `pipx install` gives CLI and GUI; headless install is the same package | A .deb/AppImage per architecture, signed; the Python package still needed for the sidecar and the CLI |
| Elevation (sudo, polkit) | Not solved by either: terminal; a polkit helper is reconsidered after 1.0 | Same problem; Tauri has no built-in privilege model |
| Desktop integration | A `.desktop` launcher that runs the GUI in a terminal (0.7.0, decision 0048); no tray | Native window, tray, notifications |
| Accessibility | Browser's accessibility tree, standard controls | WebKitGTK's accessibility, standard controls |
| Testing | pytest for the API; Playwright drives the real page in Chromium | Playwright/WebDriver for the WebView (tauri-driver), Rust and Python tests |
| Works over SSH / on a server | Yes, with a port forward | No (needs a desktop session) |

What would change the decision: a requirement a browser cannot meet (tray, notifications, a graphical installer for
users without a terminal) and a maintainer able to own a Rust code base. The versioned API
([0038](../decisions/0038-versioned-local-gui-api.md)) keeps that path open: a native shell would be another client of
the same API.
