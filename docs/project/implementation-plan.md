# Implementation plan: 0.1.0 → 1.0

Status: **APPROVED by the owner on 2026-12-17** (answers in the [audit](audits/2026-12-17-1.0-continuation-audit.md) §8).
0.1.1 checkpoints **a** (branch `chore/0.1.1a-docs-license`) and **b** (branch `fix/0.1.1b-correctness`, stacked on a)
are committed by the owner; checkpoint **c** (branch `ci/0.1.1c-ci-tests-release`) is done and awaits review.
What remains for 0.1.1 is the owner's exit gate below.
Inputs: the [1.0 continuation audit](audits/2026-12-17-1.0-continuation-audit.md) (finding ids B1–B15) and the 1.0 Development Prompt (§11 release train, §12 acceptance criteria).

Principles: small milestones, each with an exit gate; preserve working behaviour; no format, CLI or license change
without approval; every claim of "verified" names the environment (unit, fake system, chroot/container, VM, hardware).

## Next milestone: 0.1.1 — Stabilization

Goal: fix measured defects, make the license and packaging metadata correct, make CI meaningful, and bring the
documents back in line with the code. **No new features, no profile-format change, no CLI change.**

### Work items

| # | Item | Findings | Files (expected) | Acceptance |
|---|---|---|---|---|
| 1 ✅ | License metadata: `license = "MIT"` (SPDX) and `license-files` in pyproject, classifiers, project URLs; README "License" section; CONTRIBUTING states contributions are under MIT (inbound = outbound, no CLA); `THIRD_PARTY.md` listing runtime/dev dependency licenses and catalog provenance caveats; decision 0018 (MIT, supersedes 0011); copyright holder Santiago Efrain Mogliazza Pereira | Audit §3 | pyproject.toml, LICENSE, README.md, .github/CONTRIBUTING.md, docs/THIRD_PARTY.md, docs/decisions/ | Wheel METADATA shows `License-Expression: MIT`; docs consistent |
| 2 ✅ | Reject catalogs where two components declare the same `(method, package)` | B1 | catalog.py, tests | Loading such a catalog fails with `catalog_invalid`; test added |
| 3 ✅ | Export without hard links: fall back to `O_CREAT\|O_EXCL` placeholder + `os.replace`, `fsync` file and directory | B2 | document.py, tests | Export works with `os.link` raising `EPERM`; no-overwrite still enforced; test added |
| 4 ✅ | Clean errors instead of tracebacks: busy port, unusable home, SQLite errors | B3 | cli.py, web.py, store.py | CLI exits with a stable error code and message; tests added |
| 5 ✅ | Resolution findings for include/exclude of non-members and include∩exclude overlap (warning for unknown exclude, error for overlap) | B4 | catalog.py, tests | Findings emitted; tests added |
| 6 ✅ | Show catalog source for non-bundled components in `plan` and `apply` output | B5 | service.py (Operation), cli.py, gui.html | Custom components are labelled with their file in plan output |
| 7 ✅ | Flatpak correctness without new features (Flatpak stays **experimental**, [0022](../decisions/0022-flatpak-experimental.md); label it as such in plan output): distinguish "remote unreachable" (warning/deferred) from "app not found"; detect a system-scope Flathub remote and explain; document user scope explicitly | B6 | adapters/flatpak.py, service.py, docs | Unit tests with fake outputs; **real verification is an owner VM task** |
| 8 ✅ | Record the catalog fingerprint in the saved plan; report `catalog_changed` instead of `plan_stale` | B7 | service.py, store.py | Test: plan with `--catalog`, apply without → `catalog_changed` |
| 9 ✅ | Stale APT lists warning (age of `/var/lib/apt/lists`, threshold 7 days), as specified | B8 | adapters/apt.py, service.py | Warning in preview/plan; test with fake mtime |
| 10 ✅ | Make adoption visible: plan lists components that will be recorded as `preexisting`; `apply` asks for confirmation when it adopts, even with no operations | B9 | service.py, cli.py | Test; plan output shows "will adopt" |
| 11 ✅ | Treat dpkg `W`/`t` as installed with a warning, not partial | B10 | adapters/apt.py, tests | Test with fake dpkg output |
| 12 ✅ | Model ↔ schema parity: uniqueness constraints in models (decided: [0023](../decisions/0023-unique-list-entries-in-profiles.md)); a test that runs every hostile fixture against both the parser and the JSON Schema | B11 | document.py, tests | Parity test passes |
| 13 ✅ | Packaging: include tests, schemas, examples and docs in the sdist; single-source the version (setuptools reads `__version__`; a test keeps `VERSION` equal); smoke test that the installed wheel finds its data files | B12, B13 | pyproject.toml, MANIFEST.in, `__init__.py`, tests | sdist runs `pytest`; `workstation --version` matches VERSION |
| 14 ✅ | CI: matrix Python 3.13 + 3.14; `ruff format --check` (after one formatting commit); `python -m build`; install the built wheel in a clean venv and run `workstation --version` and `profile validate examples/*`; validate examples and the bundled catalog against schemas; pin actions by SHA; `permissions: contents: read` | Audit §3 | .github/workflows/ci.yml | Workflow green on GitHub (**owner observes the first run**) |
| 15 ✅ | Missing tests: CLI (argument parsing, exit codes, confirm/abort, `--json` errors), `dependency_cycle`, `conflict`, Flatpak adapter parsing, web `handle()` actions, DB canary (secret in history/plan rows never exported) | Audit §5.6 | tests/ | Coverage ≥ 85 % overall, CLI ≥ 70 % |
| 16 ✅ | Documentation truth pass and reorganization ([0021](../decisions/0021-documentation-layout.md)): docs under `docs/`, community files in `.github/`, one decision per file, current status, roadmap (release train), architecture "As built", security model, 0012 superseded by 0019, delivery workflow 0020 | Audit §5.7 | docs | Owner review |

Dpkg conffile policy (B14) and subprocess caching (B15) are deferred to 0.2.0: they change execution behaviour and need a VM to verify.

### Order and sizing

Three review checkpoints, each a coherent branch the owner reviews, commits and merges through a pull request ([0020](../decisions/0020-branch-and-pull-request-delivery.md)):

1. **0.1.1-a "metadata and docs"**: items 1, 13, 16 (no behaviour change). ✅ branch `chore/0.1.1a-docs-license`.
2. **0.1.1-b "correctness fixes"**: items 2–12 with their tests. ✅ branch `fix/0.1.1b-correctness`.
3. **0.1.1-c "CI and tests"**: items 14, 15, then the release bump (VERSION, CHANGELOG). ✅ branch `ci/0.1.1c-ci-tests-release`.

### Exit gate for 0.1.1

- `pytest`, `ruff check`, `ruff format --check`, `mypy` pass locally (reported with exact commands).
- GitHub Actions green on the matrix (owner confirms).
- **Owner, on a disposable Ubuntu 26.04 amd64 VM:** `tests/e2e/run.sh` passes; Flatpak flow tried once
  (install `flatpak`, add Flathub, plan + apply one app, remove it) and the result recorded in the current status as
  verified or as a known issue; `pipx install` of the built wheel works.
- No open High findings; remaining Low findings listed in [current status](current-status.md).

## Release train to 1.0

Each milestone starts only after the previous exit gate passes. Scope inside a milestone is re-planned at its start.

| Version | Focus | Main work | Depends on | Exit gate |
|---|---|---|---|---|
| **0.1.1** | Stabilize | See above | — | See above |
| **0.2.0** | Engine and catalog contracts | Split `service.py` into planner / executor / inspection / drift / diagnostics services behind the same façade (CLI and GUI unchanged); typed domain objects (desired state, actual state, ownership record, operation result); capability-based adapter contract + shared contract test suite; profile-format migration framework (in-memory, tested, file never rewritten); SQLite `user_version` migrations incl. stored-profile migration; per-operation history; catalog schema v2 with source, provenance, permissions, verification, uninstall and license fields (v1 still loads); JSON Schema generated from models or parity-tested; dpkg conffile policy; per-run inspection cache | 0.1.1 | Migration tests (DB v0→v1, catalog v1→v2); contract tests pass for APT and Flatpak fakes; e2e still green on 26.04 VM |
| **0.3.0** | Runtime and config management | Typed component parameters (scope, ownership, sensitivity, validation, apply, verify, restore) → profile format **v2** with tested v1→v2 migration; mise adapter for multi-version runtimes; Git identity/aliases and shell selection as first configuration modules; secret-safe settings (sensitive values never exported) | 0.2.0 | mise verified on VM; secret canary covers parameters; v1 profiles still import |
| **0.4.0** | GUI foundation | Decide Tauri + Vue vs. keeping a hardened local web UI, with a written comparison (maintenance, packaging, IPC surface, polkit/elevation story); define the UI ↔ service contract (stdio or local API, ADR-009); visual composer, profile editing, import/export, plan review, progress and logs | 0.2.0 (0.3.0 for config editing) | GUI and CLI share services; UI tests; decision recorded |
| **0.5.0** | Community catalogs | Remote Git catalogs (pinned commit, signature or checksum, explicit trust per source), provenance display, duplicate/shadowing rules, catalog validation CLI, contributor docs | 0.2.0 catalog v2 | Untrusted catalog cannot gain privileged execution (tests); loading verified offline and online |
| **0.6.0** | Migration and drift | Capture review workflow, selective import, profile diff, compatibility checks, safe remediation plans | 0.3.0 | Acceptance criterion 3 (export → second clean VM → apply → re-export, intent preserved) passes |
| **0.7.0** | Platform validation | Ubuntu 26.04 + Ubuntu Studio 26.04 test matrix (VM), documented; Debian only if separately validated | 0.6.0 | Matrix results recorded per adapter |
| **0.8.0** | Beta hardening | Usability, accessibility, packaging (pipx and the chosen desktop path), performance, security review, docs | 0.7.0 | No open High/Critical issues |
| **0.9.0** | Release candidate | Feature freeze; clean install / upgrade / uninstall tests; migration tests from every released format | 0.8.0 | Known issues only |
| **1.0.0** | Stable | All 16 acceptance criteria of the brief pass | 0.9.0 | Owner sign-off |

## Test strategy (all milestones)

| Layer | Where it runs | What it proves |
|---|---|---|
| Unit + fake system (`FakeSystem`) | CI, locally | Logic, findings, ownership, stale plans, idempotency |
| Adapter contract tests | CI | Every adapter honours the same inspect/plan/execute/verify semantics |
| Hostile-input fixtures | CI | Parser and schema reject the same documents |
| Package smoke test | CI | Built wheel installs and finds its data |
| Disposable VM e2e (`tests/e2e/run.sh`, extended) | Owner, Ubuntu 26.04 VM | Real APT/sudo-rs/Flatpak behaviour |
| Real hardware | Owner, optional | Ubuntu Studio desktop use |

The report for each milestone states which layers actually ran.

## Risks

| Risk | Mitigation |
|---|---|
| APT 3.1 / sudo-rs behaviour on 26.04 differs from what unit tests assume | VM e2e is part of every exit gate; parser tests use captured 26.04 output once available |
| Flatpak cannot be verified in CI | Keep it out of the supported matrix until verified on a VM (audit Q5) |
| Profile format v2 breaks existing users | Migration framework in 0.2.0, before any v2 field exists |
| `service.py` refactor regresses behaviour | Done in 0.2.0 behind the current façade, with the existing tests as a safety net and new contract tests first |
| GUI technology choice consumes the project | Decision gate at 0.4.0 with a written comparison; current page stays as the bridge |
| Remote catalogs open a supply-chain path | Catalog data is never code; pinned commits; explicit per-source trust; no new execution methods from remote catalogs |
| Usage limits / context loss between sessions | [Current status](current-status.md) and this plan are updated at every checkpoint |
