# Security review, 0.7.0 (2026-12-19)

A code review by Claude of the surfaces listed in the [security model](../design/security-model.md), done for beta
hardening. Environment: source reading plus unit and fake-system tests on WSL2; nothing was tested on a real
Ubuntu 26.04 system (that belongs to the [1.0 quality gate](../project/verification/1.0-quality-gate.md)).

## Reviewed and found sound
| Surface | What was checked |
|---|---|
| Imported files | YAML through a `SafeLoader` subclass, aliases and anchors refused, duplicate keys refused, size and depth limits, strict pydantic models; nothing from a document is executed (CLAUDE.md rule) |
| Commands | Every subprocess gets an argument list (no shell); `sudo --` with absolute paths; APT package names cannot start with `-` or end with `-` (catalog pattern); Git values are positional (checked: values starting with `-` are stored literally) |
| Catalog sources | Pinned commits, SHA-256 checked on every load, file count and size limits, no checkout, root grant required for privileged modules (0.5.0 tests) |
| Local GUI | Loopback only, token per run compared in constant time, Host header checked (DNS rebinding), fixed file list for static assets, body size limit, strict CSP, no action that changes the system |
| Files we write | Data directory 0700, database and logs 0600, exports created exclusively without following links, atomic replace for `~/.selected_editor` |
| Secrets | Secret parameters never stored, exported or captured; personal values masked in outputs and exported only on request (canary tests) |

## Findings and fixes
| # | Severity | Finding | Fix |
|---|---|---|---|
| S1 | Low | An unexpected exception in a GUI request printed a traceback to the terminal and dropped the connection | Answered with `500 internal_error` and no details; test added |
| S2 | Low | A data directory or database that already existed with group or world access kept it (copies, older setups, a loose umask), exposing personal profile values to other local users | The store makes them private again (only paths the user owns, never through a link); test added |
| S3 | Low | A failed write of `~/.selected_editor` could leave a temporary file in the home folder | The temporary file is removed; test added |
| S4 | Info | Responses lacked `Referrer-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` | Added (`no-referrer`, `same-origin`) |
| S5 | Info | The GUI server handles one request at a time, so a local process could hold it for up to 30 s (the socket timeout) | Accepted: only local processes of any user can connect, they gain nothing, and threads would complicate the store's single-writer model |

No High or Critical findings. The 0.8.0 release candidate repeats this review for anything added in between.
