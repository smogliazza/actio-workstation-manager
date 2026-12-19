# Changelog

## 0.7.0 - unreleased (exit gate: CI on the pull request, decision 0047)
- docs: decision 0047 (one branch and pull request per milestone; real-system checks gathered in one 1.0 quality
  gate, docs/project/verification/1.0-quality-gate.md), decision 0048 (pipx and a desktop launcher). The platform
  matrix moves into the 1.0 quality gate; 0.8.0 is the release candidate.
- fix(security): review recorded in docs/security/review-0.7.0.md, no high or critical findings. The GUI server
  answers unexpected errors with `internal_error` and no details, and sends `Referrer-Policy` and cross-origin
  isolation headers; a data directory or database readable by other users is made private again; a failed
  `~/.selected_editor` write leaves no temporary file.
- perf(apt): one `apt-cache policy` call for every package a run observes, instead of one call per package.
- feat(packaging): `workstation desktop install/remove` adds or removes an application menu entry that opens the GUI
  in a terminal; pipx documented as the supported installation, with upgrade and uninstall.
- feat(gui): accessibility pass: skip link, focus moves to the chosen section, errors announced as alerts, visible
  focus on every control, badge contrast of at least 4.5:1; a browser test checks every control has a name.
- docs: getting-started and troubleshooting guides; `workstation --help` ends with examples.

## 0.6.0 - 2026-12-19 (VM checks moved to the 1.0 quality gate)
- docs: migration and drift plan; decisions 0043 (capture proposes, the user reviews), 0044 (compatibility,
  selective import, profile compare), 0045 (drift remedies, `plan --prune`), 0046 (default editor; general dotfiles
  and editor files after 1.0).
- feat(capture): capture proposes a profile before saving it: installed components, a stack wherever all its
  required members are selected (`--no-stacks` to list components), and current settings read back through the
  configuration modules (new `observe` operation). Personal values only with `--with-personal`; secrets never;
  values a module rejects (shell aliases) are left out with a note. `--dry-run [--json]` saves nothing. API
  `capture_proposal`; the GUI Environment view reviews before saving.
- feat(import): compatibility class for every component a profile would install here (`ok`, `deferred`,
  `unchecked`, `unknown`, `not_listed`, `method_unavailable`, `package_unavailable`, `version_unsatisfiable`,
  `settings_unsupported`, `settings_invalid`) in `profile inspect/import`, `--json`, the API and the GUI.
- feat(import): `profile import --only/--exclude/--without-settings/--drop-incompatible`; what was left out is
  printed with its reason; the snapshot keeps only imported components. GUI import options.
- feat(profile): `profile compare A B` (files or saved names) compares intent; metadata and snapshots are ignored,
  personal and secret values shown as "(set)"; exit 0 same, 3 different. API `compare`; GUI comparison.
- feat(plan): drift findings carry a remedy; `plan --prune` removes what Workstation Manager installed and the
  profile no longer requests (with the rules of `remove`; packages pruned together may depend on each other) and
  restores the settings it changed for them. Without `--prune` such components are reported as `prunable`.
- feat(config): `default-editor` module: `default_editor: true` on vim, neovim or the new nano entry sets Git's
  `core.editor` and the `SELECTED_EDITOR` line of `~/.selected_editor` (other lines kept, unknown lines left alone).
- fix(apply): `apply` asks for confirmation whenever the plan changes or records anything; a plan with only setting
  changes used to apply without asking (0.3.0 to 0.5.0).
- test: `tests/e2e/roundtrip.sh` checks acceptance criterion 3 across two VMs; `run.sh` gains capture, prune and
  default-editor steps; record-fixtures records the new commands. Non-browser tests run with a private HOME.

## 0.5.0 - 2026-12-19
- docs: community catalogs plan; decisions 0040 (remote sources pinned to a Git commit, verified copies), 0041
  (load order, no shadowing, root only with a grant per source, provenance), 0042 (`check-catalog`).
- feat(catalog): `workstation source add/list/update/remove`. A source is a Git repository at a full commit id,
  fetched without your Git configuration, hooks or checkout, over https or a local path only; at most 50 files of
  256 KiB. Adding or updating shows the components, what changed and what runs as root, then asks.
- feat(store): database migration 4 records sources and the SHA-256 of their copied files (backup
  `state.db.bak-v3` first). Every start checks the copies; a changed, missing or extra file disables the source
  (`catalog_source_invalid`, shown by `source list`, `doctor` and the GUI). Loading needs no network.
- feat(catalog): sources load after the bundled and local catalogs, by name, and cannot redefine a component, stack
  or package already loaded.
- feat(plan): a component from a source added without `--allow-root` that installs an APT package or changes the
  login shell blocks the plan (`catalog_not_trusted_for_root`); apply checks again. The grant is part of the catalog
  fingerprint, so changing it invalidates saved plans. Plans say which catalog source each package comes from.
- feat(cli): `workstation check-catalog PATH...` validates catalog files for authors and CI (text or `--json`, exit
  0 or 2, no state folder, no network) and lists what needs the root grant.
- feat(api, gui): read-only `sources` action; components carry `root_refused`. The GUI catalog shows each
  component's source, warns when its root parts are refused, and lists the sources.
- docs: [catalog sources guide](docs/guides/catalog-sources.md) for users and authors, an example source in
  `examples/catalog-source/` (checked in CI), security model and catalog spec updated.

## 0.4.0 - 2026-12-19
- docs: GUI technology decision (0037: the GUI stays a local web application, no Tauri/Vue for 1.0, with a written
  comparison), owner delegation of milestone decisions (0036), versioned GUI API (0038), GUI applies nothing (0039).
- feat(api): local GUI API version 1 at `POST /api/v1/<action>`: strict request and response models (`api.py`),
  schema `schemas/gui-api-v1.schema.json` generated from them and checked in CI. New actions: `catalog` (install
  methods, license, parameters, dependencies, dependants, stack roles), `profiles`, `profile_get` (secrets masked),
  `profile_save` (masked secrets keep their stored value), `profile_delete`, `history`, `doctor`. Plans include the
  `apply_command`. Unknown actions answer 404. The unversioned `/api/<action>` and its `state` action are removed.
- feat(gui): the page is split into plain JavaScript modules served from the package (no build step, no framework);
  the Content-Security-Policy no longer allows inline scripts or styles. New Catalog view (search, categories,
  install methods and what runs as root, license, dependencies and dependants, stack roles, settings), Profiles view
  (compose and edit: stacks with recommended and optional members, components with method, version constraint and
  typed settings, personal/secret marks, preview with the reason for each component, save, delete), Plan view
  (packages, settings, already as wanted, deferred, root notice, the apply command with a copy button, drift).
  Saving or previewing a profile changes nothing on the machine.
- feat(gui): Runs view (replaces History): runs with each operation and their log; a run in progress is followed
  live (the page polls every two seconds); a run left "running" with nothing holding the lock is shown as
  interrupted. Diagnostics view: `doctor` findings and the redacted report as a download.
- feat(api): actions `run` (one run, its operations and the last lines of its log) and `report`; `history` says
  whether a run is in progress. A log is opened only by run id, from the name recorded in the database, and only
  inside the logs folder.
- feat(store): database migration 3 records the log file of each run (backup `state.db.bak-v2` first). Log files
  are named `<time>-<action>-<run>.log` and written line by line as the run goes.
- test(gui): Playwright drives the page in headless Chromium against a real server on the fake system
  (`tests/ui`, extra `ui-test`); CI job "GUI in Chromium" fails if the tests are skipped.
- feat(preview): each component says why it is installed (selected, stack member, or needed by another component):
  `reason` in `profile inspect --json` and in the GUI.
- feat(cli): `workstation gui` opens the default browser (`--no-browser` only prints the link) and warns that the
  link is a key for the session.
- test(e2e): `upgrade.sh` upgrades from 0.3.0 by default and skips the stale-plan step when the catalog did not
  change since the old release.
- chore: version 0.4.0.
- fix(plan): the `experimental` finding names the experimental methods in use (Flatpak, mise), not always Flatpak.
- fix(doctor): an experimental install method is reported as unavailable only when a saved profile uses it; mise
  stays experimental (decision 0035). Released after the 0.3.0 tag.

## 0.3.0 - unreleased (exit gate pending on the VM)
- feat(profile): profile format 2. Components may carry `parameters` (string, boolean or mapping of strings) and
  `method: mise`. Format 1 documents import unchanged in meaning (migrated in memory); exports are written in
  format 2, which 0.2.0 refuses with `unsupported_schema_version`. `schemas/profile-v2.schema.json` is generated from
  the models (decision 0031).
- feat(catalog): catalog format 3 adds `configuration`: the module (`git-config`, `login-shell`) and the parameters a
  component accepts, with type, scope, sensitivity, allowed values and default. Declarations must match what the
  module accepts; value formats are named in code. Formats 1 and 2 still load. `schemas/catalog-v3.schema.json`.
- feat(profile): parameter values are checked against the catalog: `parameter_unknown`, `parameter_invalid`
  (including Git aliases that would run a shell command), `parameter_conflict` (two login shells).
- feat(export): personal values (Git name and e-mail) are left out unless `--include-personal`; secret values and
  parameters the catalog does not declare are never exported; the CLI and the web page list what was left out.
  `profile show` masks secret values (decision 0033).
- feat(engine): configuration engine. Plans list setting changes (masked when personal or secret) after the package
  changes; apply sets them after the packages, adopts values already as wanted, and records ownership with the
  previous value (not for secrets); `remove` restores what Workstation Manager changed, unless someone changed it
  since, and can restore the settings of a preexisting package without removing it; `diff` reports
  `setting_mismatch` and `no_longer_requested`; history records configure/adopt/restore operations; the report
  counts settings. A setting changed after planning makes the plan stale (decision 0032).
- feat(store): database migration 2 adds settings ownership (a backup `state.db.bak-v1` is made first).
- `configuration_unavailable`: a component whose configuration module this build lacks.
- feat(modules): `git-config` (user.name, user.email, init.defaultBranch, alias.*, through `git config --global`)
  and `login-shell` (through `sudo usermod --shell`, only shells listed in /etc/shells). Neither writes values to
  logs.
- feat(adapters): mise install method (experimental, decision 0034): language runtimes per user through
  `mise use --global TOOL@VERSION` / `mise unuse --global`. The plan installs the newest stable release within the
  profile's constraints (`versions()` and capability `version_choice`); without mise, the runtime is deferred; an
  unreachable registry defers instead of failing. Capture records the method. The report lists the mise version.
- feat(catalog): `mise` component (APT); `nodejs`, `python3` and `golang` can be installed with mise (`method: mise`).
  55 components. Catalog format 2 files cannot use the mise method.
- feat(catalog): `git` declares its parameters; new components `zsh` (LicenseRef-Zsh) and `fish` (GPL-2.0-only),
  which can be the login shell. New example `examples/developer-configuration.yaml`.
- test: canary tests put a personal and a secret value through every output (CLI text and JSON, export with and
  without `--include-personal`, plan, apply and restore logs, history, drift, report, web API, state database).
- test(e2e): `run.sh` sets Git settings and zsh as login shell, checks drift, the personal-value export round trip
  and restore on `remove`; installs a Node.js runtime with mise when the archive carries mise. `upgrade.sh` upgrades
  from 0.2.0 (0.1.1 with `OLD_REF`/`OLD_VERSION`) and checks that 0.2.0 refuses a format 2 export.
  `record-fixtures.sh` records Git, getent, /etc/shells, zsh/fish/mise availability and mise outputs.
- test: Git, getent, /etc/shells and archive outputs recorded on Ubuntu 26.04 now back the module tests.
- fix(mise): the hint for a missing mise no longer suggests `apt install mise`; the 26.04 archive does not carry it.
  mise stays experimental (decision 0035).
- fix(doctor): an experimental install method (Flatpak, mise) is reported as unavailable only when a saved profile
  uses it.
- chore: version 0.3.0.

## 0.2.0 - 2026-12-18
- feat(store): the state database is versioned (`PRAGMA user_version`) and migrated step by step, one transaction
  per step; before migrating, a copy is saved as `state.db.bak-v<old version>` (mode 0600). A database written by a
  newer release is refused and left untouched (`store_too_new`); a failed step rolls back
  (`store_migration_failed`). 0.1.x databases are migrated in place (decision 0026).
- feat(history): each run records its operations (adopt, install, upgrade, remove) with versions before and after
  and the outcome; `workstation history` lists them under each run, and `--json history` adds `run` and
  `operations` keys. A run that is interrupted stays `running`; methods that never ran after a failure are
  `not_run`.
- refactor: typed domain layer (`domain.py`) and one module per use case under `services/`, behind the unchanged
  `Service` façade (decision 0024). `errors.Finding` and the adapter data types are re-exported from their old
  places. Plans, previews, exports, history and errors are byte-for-byte identical to 0.2.0-a in a comparison of
  seven fake-system scenarios.
- perf: each use case observes the system once (audit finding B15): package states, candidates, mechanism checks
  and version comparisons are queried once and reused. With the fake system, a four-component plan went from 11
  commands to 5, `apply` from 13 to 6, `diff` from 2 to 1; mechanisms with no package in the profile are not queried.
- feat(adapters): adapters declare capabilities (exact simulation, version pinning, privileged, package lists,
  capture) and the engine reads them instead of mechanism names (decision 0025). Plans with Flatpak installs warn
  `simulation_approximate` (runtimes are not listed); `--json plan` adds `privileged` (mechanisms whose changes run
  as root); the "runs maintainer scripts as root" line and `would_remove` messages use the mechanism's label.
- test(adapters): one contract suite runs against APT and Flatpak; `tests/e2e/record-fixtures.sh` records real
  outputs on a VM (read-only) so the suite can use them.
- fix(apt): installs and upgrades pass `--force-confdef --force-confold`: a configuration file changed locally is
  kept instead of prompting or being replaced; the package's version is left as `*.dpkg-dist` (B14, decision 0029).
- feat(profile): older profile formats are migrated in memory, step by step, before validation; files are never
  rewritten, and stored profiles go through the same steps when read (decision 0027). Format 1 is the first public
  format, so no step exists yet; the framework is tested with a test-only format 0.
- feat(catalog): catalog format 2 declares, per install method, `source`, `privileges`, `removal` and
  `verification`, and per component `license`, `proprietary` and `homepage` (decision 0028). The bundled catalog
  uses format 2; format 1 files still load. `schemas/catalog-v2.schema.json` is generated from the models; tests and
  CI check it. `workstation catalog <id>` shows these fields, the license (or the Debian copyright file) and the
  catalog file. VS Code, Postman and Bruno are marked proprietary, as their Flathub metadata declares
  (checked 2026-12-18); DBeaver Community is Apache-2.0.
- note: plans saved before upgrading are refused with `catalog_changed` (the bundled catalog changed); plan again.
- feat(doctor): `workstation doctor --report FILE [--force]` writes a JSON diagnostic report: version, platform,
  tool versions, findings, database version, catalog summary, the last 10 runs with their operations and the end
  of the last two logs. Home directory, user name, host name, e-mail addresses, tokens, credentials in URLs,
  `password=`-style values and private keys are removed; the file is written atomically with mode 0600 and never
  overwritten without `--force`. A secret-canary test guards it.
- refactor: atomic file writing moved to `files.py`, shared by export and the report.
- test(e2e): `tests/e2e/upgrade.sh` checks the upgrade from 0.1.1 on a VM.
- chore: version 0.2.0.
- test(adapters): contract tests use outputs recorded on the Ubuntu 26.04 VM (`tests/fixtures/vm-ubuntu-26.04/`).

## 0.1.1 - 2026-12-18
- docs: 1.0 continuation audit and implementation plan (`docs/project/`).
- docs: documentation moved under `docs/` (`design/`, `specs/`, `project/`, `decisions/`); community files moved to
  `.github/`; decisions split into one record per file, with new records 0018–0023.
- chore: MIT license metadata in `pyproject.toml`; copyright holder set to Santiago Efrain Mogliazza Pereira;
  `docs/THIRD_PARTY.md`; CONTRIBUTING states the inbound = outbound license policy.
- build: version read from `workstation_manager.__version__`; sdist now includes tests, docs, schemas and examples.
- docs: Flatpak marked experimental.
- fix(catalog): reject two components that declare the same package; ownership could be misattributed (B1).
- fix(export): export works on file systems without hard links, such as vfat USB sticks; data is fsynced (B2).
- fix(cli): busy GUI port, unusable data directory and other OS/SQLite errors give an error code, not a traceback (B3).
- fix(profile): a component both included and excluded in a stack is a `conflict`; ineffective excludes warn (B4).
- fix(plan): components from custom catalogs show their catalog file in plans, in the CLI and the web page (B5).
- fix(flatpak): an unreachable Flathub defers the component instead of reporting it missing; a system-wide Flathub
  remote is explained; plans and doctor label Flatpak as experimental (B6).
- fix(apply): a plan made with a different catalog fails with `catalog_changed` instead of `plan_stale` (B7).
- feat(plan): warn when APT package lists are older than 7 days, as the portability spec requires (B8).
- fix(apply): components adopted as preexisting are listed in the plan and need confirmation (B9).
- fix(apt): packages with pending dpkg triggers count as installed, with a warning, instead of blocking (B10).
- fix(profile): duplicate `architectures`, `include`, `exclude` and `depends_on` entries are rejected, as the
  published v1 schema already required; a parity test keeps parser and schema aligned (B11, decision 0023).
- ci: Python 3.13 and 3.14 matrix; `ruff format --check`; package job that builds, runs `twine check`, validates the
  examples against the JSON Schema, installs the wheel in a clean venv and runs it; actions pinned by commit SHA;
  read-only token permissions.
- style: code formatted once with `ruff format`.
- fix(flatpak): recognise flatpak 1.16's "Can't find ref" as a missing application, not an unreachable remote
  (found on an Ubuntu 26.04 VM).
- test(e2e): the script installs components that are not preinstalled, asserts every step, fails instead of passing
  when nothing is installed, and is executable.
- test: CLI, web API, adapters, process runner, platform detection, `dependency_cycle`, `conflict` and a database
  secret canary; 98 tests, 95 % line coverage.

## 0.1.0 - 2026-12-17
- First implementation: portable profiles, planning and execution, APT and Flatpak adapters,
  capture, drift, CLI and local web interface.

## 0.0.0 - 2026-12-16
- Specification, including configuration portability.
