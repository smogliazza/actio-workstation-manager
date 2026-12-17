# Initial decisions

Date: 2026-12-16. **PROPOSED** unless marked REQUIRED (set by the owner).

| ID | Status | Decision | Alternative | Consequence |
|---|---|---|---|---|
| 001 | REQUIRED | Import/export of YAML profiles is in the MVP | After MVP | Format, stacks and constraints move to Phase 1 |
| 002 | PROPOSED | Document models separate from domain and database | Serialize DB models | Some mapping code; stable public format |
| 003 | PROPOSED | Intent plus optional informational snapshot | Full lockfile | Portable across machines; not bit-reproducible |
| 004 | PROPOSED | No separate Recipe entity yet | Separate files | Split when a second method needs it |
| 005 | PROPOSED | Profiles reference catalog ids only | Embedded definitions | Missing components block; no code import |
| 006 | PROPOSED | Constraints on upstream versions; no downgrades | Exact pins | Fewer false failures across releases |
| 007 | PROPOSED | Unknown fields rejected; integer schema version | Ignore unknown | Typos surface; additions bump version |
| 008 | PROPOSED | APT only, via sudo for execution | polkit helper now | Small surface; revisit for GUI |
| 009 | PROPOSED | No FastAPI until needed; prefer stdio IPC for GUI | Local HTTP API | No listening port |
| 010 | PROPOSED | JSON follows YAML | JSON in MVP | Owner can pull it forward cheaply |
| 011 | PROPOSED | Apache-2.0 | MIT, GPL-3.0 | Permissive with patent grant; keep notices, mark changed files. LICENSE added on approval |

## Validation status
Checked in documentation on 2026-12-16: Ubuntu 26.04 ships Python 3.14, APT 3.1 and sudo-rs; apt-get suffix, `--no-remove` and `--simulate` behaviour (Debian manpage).
Not yet tested on 26.04: package availability, simulation output parsing, sudo-rs invocation, non-interactive APT through sudo.

## Implementation decisions (2026-12-17)
| ID | Decision | Reason |
|---|---|---|
| 012 | Build all milestones without phase gates | Owner instruction |
| 013 | argparse instead of Typer and Rich | Two runtime dependencies, both packaged by Ubuntu |
| 014 | GUI is a standard-library loopback page, not FastAPI + Vue + Tauri (replaces 009 for now) | No build toolchain or new dependencies; cannot apply changes |
| 015 | JSON included now (replaces 010) | Same models |
| 016 | Add a Flatpak adapter, user scope, Flathub must already be configured | Several priority tools are not in the Ubuntu archive; adding remotes stays a user action |
| 017 | Single bundled catalog file | Simpler than one file per component |

ADR 002-008 are implemented as proposed; the owner has not reviewed them individually. ADR 011 is pending.
The "Validation status" section above is historical; current results are in CURRENT_STATUS.md.
