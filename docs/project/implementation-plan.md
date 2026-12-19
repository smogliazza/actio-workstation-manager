# Implementation plan: 0.1.0 → 1.0

Status (2026-12-18):
- **0.1.1**: approved 2026-12-17 (answers in the [audit](audits/2026-12-17-1.0-continuation-audit.md) §8); released
  2026-12-18 (tag `v0.1.1` on `a14ff98`).
- **0.2.0**: released 2026-12-18 (pull requests #3–#5); [exit gate](verification/0.2.0-exit-gate.md) passed on CI
  and the Ubuntu 26.04 VM. Plan and decisions 0024–0029 approved 2026-12-18.
- **0.3.0**: released 2026-12-19 (pull requests #7–#12, tag `v0.3.0` on `c35c626`); [exit gate](verification/0.3.0-exit-gate.md)
  passed on CI and the VM, mise skipped (not in the 26.04 archive, decision 0035). The doctor fix `a46bbc0`
  came after the merge and ships with 0.4.0. Question 5 of its plan was answered under decision 0036 (see 0.4.0).
- **0.4.0**: released 2026-12-19 (pull requests #13, #14; tag `v0.4.0` on `c334dea`); CI passed on the pull
  request and `main`, including the new GUI job. Plan accepted under decision 0036.
- **0.5.0**: released 2026-12-19 (pull request #15; tag `v0.5.0` on `9e6c4f7`); CI passed on the pull request and
  `main`. Plan accepted under decision 0036.
- **0.6.0**: plan below, accepted by Claude under decision 0036, 2026-12-19.

## Next milestone: 0.7.0 — Beta hardening (ACCEPTED, delegated; code complete)

One branch, `feat/0.7.0-beta-hardening`, one pull request (decision 0047). Exit gate: CI green; real-system checks go
to the [1.0 quality gate](verification/1.0-quality-gate.md).

| Area | Work |
|---|---|
| Security review | Review the GUI server, file permissions, subprocess calls, imported data and catalog sources; fix what it finds; record the review in `docs/security/review-0.7.0.md` |
| Performance | One `apt-cache policy` call for all packages of a plan instead of one per package |
| Packaging | pipx as the supported installation; `workstation desktop install/remove` writes a menu launcher for the GUI (decision 0048) |
| Accessibility | GUI: skip link, landmarks, labelled controls, table captions; a browser test checks every control has an accessible name |
| Usability and docs | Getting-started guide, troubleshooting, CLI help examples |

## Completed: 0.6.0 — Migration and drift

Goal: moving a workstation's intent to another machine works and can be checked (acceptance criterion 3: export →
second clean VM → apply → re-export, intent preserved), and drift can be fixed with one reviewed plan.

### What exists and what is missing
| Area | Today | 0.6.0 |
|---|---|---|
| Capture | Installed components picked by number; no settings, no stacks, nothing shown before saving | Proposal with stacks and settings, preview, confirmation (0043) |
| Import | All or nothing; one unusable component blocks it | Compatibility classes; `--only`, `--exclude`, `--without-settings`, `--drop-incompatible` (0044) |
| Compare | None | `profile compare A B` on intent (0044) |
| Drift | Findings only | Remedy per finding; `plan --prune` removes what we installed and is no longer requested (0045) |
| Configuration | Git, login shell, runtimes | Default editor (0046); dotfiles after 1.0 |

### Contracts that must not change
- Profile format 2 and catalog format 3 (no new fields; the nano entry and editor parameters are catalog data).
- Plans without `--prune` are additive, as in 0.5.0. Preexisting software is never removed.
- Exports omit personal and secret values unless asked, as before; capture never captures secrets.
- CLI commands and `--json` keys are only added.

### Decisions (accepted under 0036)
| Record | Decision |
|---|---|
| [0043](../decisions/0043-capture-proposes-the-user-reviews.md) | Capture proposes components, stacks and settings (personal only with `--with-personal`, secrets never); preview and confirmation |
| [0044](../decisions/0044-selective-import-compatibility-and-compare.md) | Compatibility classes, selective import, `profile compare` on intent |
| [0045](../decisions/0045-remediation-plans-may-remove-what-we-installed.md) | Remedies for drift; `plan --prune` with the safety of `remove` |
| [0046](../decisions/0046-default-editor-module-dotfiles-after-1.0.md) | `default-editor` module (Git `core.editor`, `~/.selected_editor`); dotfiles and editor files after 1.0 |

### Checkpoints
| Checkpoint | Branch | Content |
|---|---|---|
| **0.6.0-a** Plan | `docs/0.6.0-plan` | This plan, decisions 0043–0046, 0.5.0 recorded as released |
| **0.6.0-b** Capture | `feat/0.6.0b-capture-review` | Module `observe`, stack proposals, settings capture, preview and confirmation in the CLI, `--dry-run --json`, API and GUI review |
| **0.6.0-c** Import | `feat/0.6.0c-selective-import` | Compatibility classes, selective import options, `profile compare`, API `compare`, GUI import choices and comparison |
| **0.6.0-d** Remediation | `feat/0.6.0d-remediation` | Remedies in drift findings, `plan --prune` (removals in plans, executed after installs, settings restored), GUI display |
| **0.6.0-e** Editor | `feat/0.6.0e-default-editor` | `default-editor` module, nano entry, parameters on vim, neovim and nano, recorded fixtures |
| **0.6.0-f** Release | `feat/0.6.0f-release` | `tests/e2e/roundtrip.sh` for criterion 3 on two VMs, e2e steps for prune and editor, docs, CHANGELOG, version 0.6.0, checklist |

### Exit gate for 0.6.0
- CI (four jobs), with unit and fake-system tests for each decision.
- VM (required, because plans can now remove software and a module writes a file): `tests/e2e/run.sh` with prune and
  default-editor steps, and criterion 3 across two clean VMs with `tests/e2e/roundtrip.sh` (export on the first,
  import, apply and re-export on the second, `profile compare` reports no difference).

### Answers that would have been questions (0036)
1. **Should `plan` remove things by default when a profile drops them?** No: `--prune` per plan (0045). Silent removal
   is the most damaging mistake a provisioner can make; the plan still shows each removal before apply.
2. **Should capture include personal values?** Only with `--with-personal` (0043), keeping the mark that keeps them
   out of exports. Secrets are never read into a profile.
3. **Dotfiles and editor settings (moved here in 0.4.0)?** The default editor, as a typed setting, is in 0.6.0;
   general files are after 1.0 (0046): they need merging, ownership and secret handling that 1.0 does not need.
4. **A second VM for criterion 3?** Yes, the owner creates a second Multipass instance (`wm-test2`) for the gate;
   the roundtrip script runs one step on each.

### Risks
| Risk | Mitigation |
|---|---|
| `--prune` removes something the user still uses | Only `installed-by-us`; simulation must remove nothing else; listed in the plan; opt-in per plan |
| Capture records a personal value in a shared profile | Opt-in flag; personal mark kept; exports omit personal values unless asked |
| `~/.selected_editor` holds the user's own content | Changed only when it has just the one line; otherwise reported, not changed |
| Compare reports noise (dates, snapshots) | Intent only; snapshots and metadata dates ignored; tested on export round trips |

## Completed: 0.5.0 — Community catalogs

Goal: users can add catalogs published by others in Git repositories, safely: fixed content they can review,
verified on every load, unable to shadow what they already trust, and unable to cause a root operation unless the
user grants it to that source. Catalog authors get a validation command and documentation. Acceptance criterion 10.

### Contracts that must not change
- Catalog formats 1–3 and their meaning; bundled and local catalogs behave as in 0.4.0 (local stays trusted).
- Planning, apply and remove need no network beyond what the package mechanisms need; a remote source's cached copy
  is enough.
- The GUI cannot change trust: it lists sources only (0041). CLI commands and `--json` keys are only added.

### Decisions (accepted under 0036)
| Record | Decision |
|---|---|
| [0040](../decisions/0040-remote-catalog-sources-pinned-git.md) | Remote sources are Git repositories pinned to a full commit, fetched into a bare cache without checkout, files copied and verified by SHA-256 on every load; explicit `source update` |
| [0041](../decisions/0041-catalog-trust-shadowing-and-root.md) | Fixed load order, no shadowing, root installs and root settings only from sources added with `--allow-root`, provenance in every output |
| [0042](../decisions/0042-catalog-validation-command.md) | `workstation check-catalog PATH...` for authors and CI |

### Checkpoints
| Checkpoint | Branch | Content |
|---|---|---|
| **0.5.0-a** Plan | `docs/0.5.0-plan` | This plan, decisions 0040–0042 |
| **0.5.0-b** Sources | `feat/0.5.0b-catalog-sources` | Git fetch without checkout, database migration 4 (sources and file digests), verified cache, loading with per-source problems, `source add/list/update/remove` with summary, diff and confirmation |
| **0.5.0-c** Trust | `feat/0.5.0c-catalog-trust` | Load order and shadowing for remote sources, root grant enforced in planning and execution (`catalog_not_trusted_for_root`), provenance `remote:<name>@<commit>` in previews and plans |
| **0.5.0-d** Tools | `feat/0.5.0d-catalog-tools` | `check-catalog` (text and JSON), `doctor` reports disabled sources, API `sources` action and provenance in the GUI catalog |
| **0.5.0-e** Release | `feat/0.5.0e-release` | Contributor guide and CONTRIBUTING.md, an example catalog in `examples/catalog-source/`, security model, CHANGELOG, version 0.5.0, exit-gate checklist |

### Exit gate for 0.5.0
- CI (four jobs). Tests with real Git against local repositories: add, load offline, tampered cache refused,
  update with diff, shadowing refused, no root operation from a source without the grant (planner and executor).
- Owner, optional: add the example catalog from GitHub on the VM (online), plan with and without `--allow-root`.

### Answers that would have been questions (0036)
1. **Signatures or checksums?** Commit pin plus SHA-256 of each file (0040); signed commits later, with a key story.
2. **Can a remote catalog install APT packages?** Only with `--allow-root` for that source (0041); without it, user
   scope only. This keeps the default safe without forbidding useful community catalogs.
3. **Where does the configuration live?** In the state database (sources, pins, digests) and the state folder
   (copied files); no new configuration file format.
4. **GUI management of sources?** Not in 0.5.0: adding a source and granting root are trust decisions made in the
   terminal, like applying.

### Risks
| Risk | Mitigation |
|---|---|
| Git runs code from the repository | Bare fetch, no checkout; hooks off, no global/system config, only https/file protocols |
| Cache tampered with locally | Digests in the database checked on every load; a mismatch disables the source |
| A catalog shadows a trusted component | Fixed load order, duplicates refused |
| Users never update pinned sources | `source list` shows the pin date; documented update flow |

## Completed: 0.4.0 — GUI product foundation

Goal: a GUI that covers what the brief asks of it (acceptance criterion 9, section 5.8) on top of the same services
as the CLI, behind a versioned and tested contract: catalog browsing with dependency explanation, profile
composition and editing (including typed parameters), import/export, plan review, runs with progress and logs,
history, drift and diagnostics.

### Contracts that must not change
- CLI commands, options, exit codes and `--json` keys (keys may be added). Profile formats 1–2, catalog formats 1–3.
- The GUI cannot change the system: no apply or remove through the API (0039). Loopback only, per-run token, Host
  check, CSP, no HTML built from data.
- A 0.3.0 state database is migrated in place after a backup (migration 3 adds the log file of each run).

### Decisions (accepted under 0036)
| Record | Decision |
|---|---|
| [0037](../decisions/0037-gui-stays-a-local-web-application.md) | The product GUI stays a local web application served by Workstation Manager; no Tauri/Vue for 1.0 ([comparison](../design/gui-technology.md)) |
| [0038](../decisions/0038-versioned-local-gui-api.md) | `POST /api/v1/<action>` with strict request/response models in `api.py`, generated `schemas/gui-api-v1.schema.json` |
| [0039](../decisions/0039-gui-reviews-and-reports-the-terminal-applies.md) | The GUI reviews plans and shows runs, logs and live progress; applying stays in the terminal until 0.8.0 |

### Checkpoints
| Checkpoint | Branch | Content |
|---|---|---|
| **0.4.0-a** Plan | `docs/0.4.0-plan` | This plan, decisions 0036–0039, GUI comparison |
| **0.4.0-b** API contract | `feat/0.4.0b-api-contract` | `api.py` models and dispatcher, `/api/v1`, generated schema checked in CI, contract tests for every action; new read actions: catalog with component details and dependency explanation, profile get (masked) and save from an edited document, profile delete, doctor |
| **0.4.0-c** GUI views | `feat/0.4.0c-gui-views` | Catalog browser (search, details, why a component is pulled in), profile editor (stacks, optional members, components, method, version, typed parameters with sensitivity marks), plan review (grouped changes, settings, root notice, copyable command); UI tests with Playwright in Chromium, run in CI |
| **0.4.0-d** Runs and diagnostics | `feat/0.4.0d-runs-diagnostics` | Migration 3 (log file per run), runs view with operations, log viewer and live progress, drift view, diagnostics view (doctor findings, report download) |
| **0.4.0-e** Release | `feat/0.4.0e-release` | `workstation gui` opens the browser (`--no-browser`), docs (architecture, security model, README), CHANGELOG, version 0.4.0, exit-gate checklist |

### Exit gate for 0.4.0
- CI on Python 3.13 and 3.14 (lint, types, tests, coverage ≥ 90 %), the package build, the GUI API schema in sync,
  and the UI tests in headless Chromium.
- Tests: every API action has a contract test; the page never sends a request outside `/api/v1`; no action applies
  or removes; canary values do not appear in API answers except where 0033 allows.
- Owner (optional, no system change): open the GUI from WSL or the VM through a port forward, follow the checklist,
  report anything confusing. No VM e2e is needed: 0.4.0 does not change how the system is modified.

### Answers that would have been questions (0036)
1. **Tauri/Vue or the web GUI?** Web GUI (0037): one language, one package, no second architecture; the brief asks to
   validate value and maintenance cost, and Tauri adds a toolchain without solving elevation.
2. **Apply from the GUI?** Not in 0.4.0 (0039). Criterion 9 asks to display execution results, which the runs view
   does; a browser-driven sudo is a security decision that deserves its own milestone slot.
3. **0.3.0 question 5 (scope of configuration against the brief):** the brief's 5.5 lists examples; Git identity,
   aliases, shell selection and runtimes are done. Editor extensions/settings and dotfiles move to the configuration
   work of 0.6.0, where capture review and remediation also touch user files.
4. **UI test tool:** Playwright for Python driving Chromium: same language as the rest of the tests, no Node
   project in the repository.

### Risks
| Risk | Mitigation |
|---|---|
| The single page grows unreadable | Views split into separate plain-JS files served from the package; no framework |
| UI tests are flaky in CI | Waits on explicit page states, a fake system behind a real server, one browser |
| A GUI feature leaks a secret | Profile get reuses the masked view; canary test extended to API answers |
| Logs exposed by path traversal | Logs are opened only by run id, file name taken from the database and checked to stay inside the logs folder |

## Completed: 0.3.0 — Runtime and configuration management

Goal: let a profile carry configuration, not only software, safely and portably. After 0.3.0 a profile can set the
Git identity, default branch and aliases, choose the login shell and pin language runtimes through mise; plans show
those changes, apply makes them, `diff` reports drift, `remove` restores what was there before, and personal or
secret values never leak.

Source of the scope: the audit (§3 rows 5.5, 7 and 9) and the release train below. The 1.0 brief itself is not
stored in the repository; the owner should check the scope against it (question 5).

### Contracts that must not change
- CLI commands, options, exit codes and the keys of every `--json` output (keys may be **added**). Web API keys.
- Profile format v1 keeps importing (migrated in memory to v2, same meaning). Catalog formats 1 and 2 keep loading.
- A 0.2.0 state database is migrated in place after a backup (0026).
- APT and Flatpak behaviour; no new privileged operation except the one in question 2.

### Decisions (accepted with this plan)
| Record | Decision |
|---|---|
| [0031](../decisions/0031-typed-component-parameters.md) | The catalog declares typed parameters (type, values, default, scope, sensitivity); profiles only supply values; each parameter is applied by a configuration module written in Python. Profile format v2, catalog format 3 |
| [0032](../decisions/0032-configuration-ownership-and-restore.md) | Settings have ownership like packages: preexisting values are adopted, previous values are stored and restored on `remove` only if nobody changed them since |
| [0033](../decisions/0033-sensitive-parameter-handling.md) | `secret` values never leave the machine's settings; `personal` values (Git name, e-mail) are left out of exports unless `--include-personal` |
| [0034](../decisions/0034-mise-adapter.md) | mise install method in user scope, mise itself from the Ubuntu archive only, experimental until verified on the VM |

### Example (profile format v2)
```yaml
schema_version: 2
kind: profile
metadata: {name: backend}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: git
  parameters:
    default_branch: main
    aliases: {st: status, co: checkout}
    user_name: Ada Lovelace      # personal: exported only with --include-personal
- id: zsh
  parameters: {login_shell: true}
- id: node
  method: mise
  version: '>=22,<23'
```

### Checkpoints

| Checkpoint | Branch (proposed) | Content | Behaviour change |
|---|---|---|---|
| **0.3.0-a** Formats | `feat/0.3.0a-parameters-format` | Profile format v2 (non-empty `parameters`, `method: mise`), migration step v1→v2 and its tests, published `profile-v2.schema.json` generated from the models; catalog format 3 with parameter declarations, generated schema; validation findings `parameter_unknown`, `parameter_invalid`, `parameter_conflict` (two login shells); export writes v2 and applies the sensitivity rules (0033); stored profiles migrated by a DB step | Exports are v2; `--include-personal` option; plans report `configuration_pending` until b |
| **0.3.0-b** Configuration engine | `feat/0.3.0b-config-engine` | Configuration module contract (inspect current value, plan, apply, verify, restore) with shared contract tests like 0025; DB migration 2: settings ownership with previous values (0032); planner, apply, `remove`, `diff`, `history` and the report handle settings; plans list setting changes (`<secret>` / `<personal>` masked) | Plans and history show settings |
| **0.3.0-c** First modules | `feat/0.3.0c-git-shell` | Git module: `user.name`, `user.email`, `init.defaultBranch`, `alias.*` in the user's global config, through `git config --global` argv only; login-shell module (question 2), only shells listed in `/etc/shells` and installed through the catalog; catalog adds `zsh` and `fish` with `login_shell`, `git` gets its parameters | New capabilities |
| **0.3.0-d** mise | `feat/0.3.0d-mise` | `mise` component (if in the 26.04 archive, question 3) and mise adapter (0034) with capabilities and contract tests on outputs recorded on the VM; catalog adds `node`, `python`, `go` runtimes with a `mise` install entry; version constraints mapped to mise versions; experimental flag | New install method (experimental) |
| **0.3.0-e** Safety and release | `feat/0.3.0e-release` | Secret and personal-data canaries across export, plan text and JSON, logs, history, report and web API; e2e extended (Git settings set, drift, restore; login shell; mise runtime if available); upgrade script from 0.2.0; docs (portability spec v2, catalog spec v3, security model), CHANGELOG, version 0.3.0 | — |

Each checkpoint is one stacked branch pushed by Claude (0030). The owner reviews and tests the whole milestone at the
end, as for 0.2.0.

### Exit gate for 0.3.0
- CI and locally on Python 3.13 and 3.14: `pytest`, `ruff check`, `ruff format --check`, `mypy`; coverage ≥ 90 %;
  generated profile v2 and catalog v3 schemas in sync.
- Tests: every v1 fixture and example imports and plans the same as in 0.2.0; settings contract tests for each module;
  canary tests (0033); restore never overwrites a value changed by someone else.
- **Owner, Ubuntu 26.04 VM:** `tests/e2e/run.sh` passes with the configuration steps; `upgrade.sh` from 0.2.0 passes;
  mise e2e passes (otherwise mise stays experimental and the gate notes it); a profile exported with
  `--include-personal` and without it re-imports as expected.

### Questions for the owner
1. **Personal data in exports** (0033): leave Git name and e-mail out of exports unless `--include-personal`
   (recommended: a shared profile should not carry the author's identity by accident), or always export them?
2. **Changing the login shell**: `chsh -s` as the user (no root, but it asks for the user's password through PAM and
   needs a terminal), or `sudo usermod --shell` (same password prompt as APT, declared as a privileged operation)?
   Recommended: `sudo usermod`, because it reuses the sudo flow already tested on the VM and works the same from the
   GUI later.
3. **Where mise comes from**: only from the Ubuntu 26.04 archive (recommended; to be checked on the VM with
   `apt-cache policy mise`), with the mise adapter unavailable if it is not there; or also from mise's own APT
   repository, which means adding a third-party repository before the 0.5.0 trust model exists (not recommended).
4. **mise status**: experimental until the VM e2e passes, as Flatpak (recommended), or supported from 0.3.0?
5. **Scope check**: does this match what the 1.0 brief asks for under typed configuration and runtimes? Anything from
   the brief to add (an editor setting, dotfiles) or to move to a later milestone?

### Risks
| Risk | Mitigation |
|---|---|
| A setting change damages the user's configuration | Only declared keys, argv only, previous value stored, restore checks the value is still ours |
| Personal data leaks through a new path (plan, log, web) | One masking function used by every output; canary tests on every output path |
| mise is missing from the 26.04 archive or its JSON output changes | Checked on the VM first (question 3); outputs recorded as fixtures; experimental flag |
| Format v2 breaks existing users | Migration from v1 tested on every fixture and example; 0.2.0 reading a v2 file fails cleanly with `unsupported_schema_version` |
| Login-shell change locks the user out | Only shells in `/etc/shells` and installed; plan states the change; restore available |
| Milestone too large for one review | Five checkpoints; d (mise) can move to 0.3.1 if question 3 finds no archive package |

## Completed: 0.2.0 — Engine and catalog contracts

Goal: give the code the internal contracts that 0.3.0 (configuration, mise) and later adapters need, without
changing what users see. After 0.2.0 the engine has typed domain objects, use cases in separate modules, a
capability-based adapter contract with a shared test suite, versioned database migrations, a profile-migration
framework, catalog schema v2 with provenance, and per-operation history.

### Contracts that must not change
- CLI commands, options, exit codes and the keys of every `--json` output (keys may be **added**, never renamed or
  removed). The web API keys the page uses.
- Profile format v1 and its published JSON Schema. Catalog files in format v1 keep loading.
- An existing 0.1.x state database keeps working: it is migrated in place, after a backup.

### Decisions (accepted with this plan)
| Record | Decision |
|---|---|
| [0024](../decisions/0024-domain-layer-and-use-case-modules.md) | Typed domain layer (frozen dataclasses) and one module per use case behind the existing `Service` façade |
| [0025](../decisions/0025-capability-based-adapter-contract.md) | Adapters declare capabilities; a shared contract test suite runs against every adapter |
| [0026](../decisions/0026-versioned-database-migrations.md) | SQLite migrations with `PRAGMA user_version`, backup before migrating, refuse newer databases |
| [0027](../decisions/0027-profile-migration-framework.md) | In-memory, chained profile migrations on plain data, before validation; files are never rewritten |
| [0028](../decisions/0028-catalog-schema-v2-provenance.md) | Catalog schema v2 with source, provenance, license, privileges and removal fields; v1 still loads |
| [0029](../decisions/0029-apt-conffile-policy.md) | Non-interactive APT keeps locally modified configuration files (`--force-confdef --force-confold`) |

### Checkpoints

| Checkpoint | Branch (proposed) | Content | Behaviour change |
|---|---|---|---|
| **0.2.0-a** Persistence | `feat/0.2.0a-db-migrations` | Migration runner (`user_version`, ordered steps, one transaction per step, backup `state.db.bak-v<N>` before migrating, refuse a newer database with a clear error); migration 1: `operations` table (run id, component, method, package, action, versions before/after, outcome) and run ids in `history`; hook that migrates stored profiles through 0027 when a format changes (no-op for v1); `history` shows per-operation detail | DB file gains tables; `history` text shows more; `--json history` keys only added |
| **0.2.0-b** Domain and use cases | `refactor/0.2.0b-domain-services` | `domain.py` with frozen dataclasses (desired item, observed state, ownership record, operation, plan, operation result, finding); `services/` with `planning`, `execution`, `inspection`, `drift`, `diagnostics`; `Service` stays as a thin façade so CLI and web are untouched; one inspection snapshot per use case (fixes B15: no repeated `apt-cache`/`dpkg-query` calls) | None intended; existing tests must pass unchanged apart from imports |
| **0.2.0-c** Adapter contracts | `feat/0.2.0c-adapter-contract` | Capability flags (exact vs approximate simulation, version pinning, capture source, freshness, scope); the planner reads capabilities instead of special-casing Flatpak; plans say when transitive changes are unknown; shared contract tests parametrized over APT and Flatpak using outputs recorded on the 26.04 VM; APT conffile policy (B14, 0029) | Plans gain an "approximate" note for Flatpak; conffile prompts no longer possible |
| **0.2.0-d** Formats | `feat/0.2.0d-formats` | Profile migration registry (0027) tested with a test-only synthetic older version; catalog schema v2 (0028), loader for v1 and v2, bundled catalog converted to v2; JSON Schema for catalog v2 generated from the models and checked in CI; `workstation catalog <id>` shows provenance | Catalog output shows more fields |
| **0.2.0-e** Diagnostics and release | `feat/0.2.0e-diagnostics` | *If approved (question 1):* `workstation doctor --report FILE`: platform, versions, findings, recent runs and operations, tails of the last logs, redacted (home paths, user and host names, e-mail addresses, tokens), mode 0600, atomic, secret-canary test. Docs, CHANGELOG, version 0.2.0 | New option |

Each checkpoint is a separate branch and pull request, stacked on the previous one, with its own report.

### Exit gate for 0.2.0
- Locally and in CI on Python 3.13 and 3.14: `pytest`, `ruff check`, `ruff format --check`, `mypy`; coverage ≥ 90 %.
- Contract tests pass for APT and Flatpak; migration tests cover a 0.1.1 database fixture → current and refusal of a
  newer database; a catalog v1 file still loads; the generated catalog schema is in sync.
- **Owner, Ubuntu 26.04 VM:** `tests/e2e/run.sh` passes; upgrade path: install the 0.1.1 wheel with pipx, create and
  apply a profile, upgrade to the 0.2.0 wheel, then `plan`, `diff` and `history` still work and the backup file
  exists; the conffile scenario (modify a conffile, upgrade the package through a plan) keeps the local file.

### Questions for the owner
1. **Diagnostics report** (checkpoint e): include `workstation doctor --report FILE` in 0.2.0? Recommended: yes, it
   reuses the per-operation history from checkpoint a and is needed for 1.0 criterion 12 (secret canary on
   diagnostics). Alternative: move it to 0.6.0 and close 0.2.0 after checkpoint d.
2. **License data in catalog v2**: make `license` required for every entry now, or required only for new entries and
   Flatpak/proprietary ones, with archive packages marked "see the Debian copyright file"? Recommended: the second;
   checking 52 copyright files by hand adds little for archive packages, while proprietary entries are what users
   need to see.
3. **Conffile policy** (0029): keep the administrator's modified configuration files on upgrade (recommended), or
   take the package maintainer's version?

### Risks
| Risk | Mitigation |
|---|---|
| The refactor changes behaviour silently | Checkpoint b changes no tests except imports; e2e on the VM after b |
| A migration corrupts a user's database | Backup file before every migration; one transaction per step; migration tests from a real 0.1.1 database |
| Contract tests only see recorded outputs | Fixtures come from the 26.04 VM; the VM e2e remains part of the gate |
| Catalog v2 grows the bundled file and review effort | Only fields with a clear consumer; provenance derived where possible (archive component) |
| Milestone too large for one review | Five checkpoints, each reviewable alone; e can move out (question 1) |

## Completed: 0.1.1 — Stabilization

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
