# 0009. No FastAPI until needed; prefer stdio IPC for a GUI

- Status: Superseded by [0014](0014-stdlib-loopback-web-gui.md) for now; revisit at 0.4.0
- Date: 2026-12-16

## Context
FastAPI + Tauri + a Python sidecar adds a listening local network service.

## Decision
Do not add FastAPI until required; prefer stdio IPC between a desktop shell and the core.

## Consequences
The interim GUI is a loopback page (0014). The final UI/service contract is decided at 0.4.0.
