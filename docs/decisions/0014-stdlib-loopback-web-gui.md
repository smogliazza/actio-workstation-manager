# 0014. Interim GUI is a standard-library loopback web page

- Status: Accepted (interim bridge until the 0.4.0 UI decision)
- Date: 2026-12-17

## Context
FastAPI + Vue + Tauri requires a build toolchain and new dependencies before the UI/service contract is stable.

## Decision
Serve a single static page from `http.server` on 127.0.0.1, with a Host check, a per-run token, a restrictive CSP, and no endpoint that changes the system.

## Consequences
No new dependencies. No apply from the GUI. No second UI architecture is built before the 0.4.0 decision.
