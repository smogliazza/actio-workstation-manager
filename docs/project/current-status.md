# Current status

**Version 1.1.0** is ready on `feat/1.1-archive-stacks`: 60 components and 7 stacks from the Ubuntu 26.04 archive,
checked against the archive's package list, and Docker without sudo (decision 0051). Its VM steps wait for the
[1.x quality gate](verification/1.x-quality-gate.md) at the end of 1.3. 1.0.0 was merged in pull request #19.
Updated 2026-12-19.

| Checkpoint | Scope | State |
|---|---|---|
| 0.1.1-a | License metadata, packaging, documentation reorganization, decision records | Committed by the owner (`chore/0.1.1a-docs-license`) |
| 0.1.1-b | Correctness fixes B1–B11 with regression tests | Committed by the owner (`fix/0.1.1b-correctness`) |
| 0.1.1-c | CI hardening, missing tests, version 0.1.1 | Merged (pull requests #1, #2) |
| VM fixes | e2e script that really installs; Flatpak "Can't find ref" detection | Committed by the owner (`c6d0998`, `9367c2e`) |
| Exit gate | CI on GitHub; Ubuntu 26.04 VM | **Passed** 2026-12-18; tag `v0.1.1` on `a14ff98` |
| 0.2.0-a | Versioned database migrations with backup; per-operation history | Merged (pull request #3) |
| 0.2.0-b | Typed domain layer, use-case modules, one observation per use case (B15) | Merged (pull request #4) |
| 0.2.0-c | Adapter capabilities and contract tests; APT conffile policy (B14) | Merged (pull request #4) |
| 0.2.0-d | Profile migration framework; catalog format 2 with provenance and license | Merged (pull request #4) |
| 0.2.0-e | Diagnostic report, upgrade script, version 0.2.0 | Merged (pull requests #4, #5) |
| 0.2.0 exit gate | CI on the pull request; e2e, upgrade and fixtures on the VM | **Passed** 2026-12-18: CI on GitHub (pull request and `main`), VM e2e, upgrade, fixtures, report |
| 0.3.0-a | Profile format 2, catalog format 3, parameter validation, export sensitivity | Merged (pull request #8) |
| 0.3.0-b | Configuration engine: plan, apply, restore, drift of settings; DB migration 2 | Merged (pull request #9) |
| 0.3.0-c | Git and login-shell modules; zsh, fish; git parameters | Merged (pull request #10) |
| 0.3.0-d | mise adapter (experimental), version choice within constraints | Merged (pull request #11); mise outputs synthetic, `mise` in the 26.04 archive not checked |
| 0.3.0-e | Privacy canaries, e2e/upgrade/fixture scripts for configuration and mise, version 0.3.0 | Merged (pull request #12) |
| 0.3.0 exit gate | CI on the pull request; e2e, upgrade and fixtures on the VM | **Passed** 2026-12-19: CI on `c35c626`, VM e2e, upgrade, fixtures; mise skipped |
| post-0.3.0 | Decision 0035; doctor warns only about methods in use | Merged (pull request #13) |
| 0.4.0-a | Plan, decisions 0036–0039, GUI comparison | Merged (pull request #13) |
| 0.4.0-b | Versioned GUI API v1, models and schema, new read actions | Merged (pull request #14) |
| 0.4.0-c | GUI catalog, profile editor, plan review; Playwright tests in CI | Merged (pull request #14) |
| 0.4.0-d | Runs with live logs, diagnostics view, DB migration 3 | Merged (pull request #14) |
| 0.4.0-e | `gui` opens the browser, docs, version 0.4.0, checklist | Merged (pull request #14) |
| 0.4.0 exit gate | CI on the pull request (four jobs, GUI in Chromium new) | **Passed** 2026-12-19 on the pull request and `main` |
| 0.5.0-a | Plan, decisions 0040–0042 | Merged (pull request #15) |
| 0.5.0-b | Remote sources: Git fetch without checkout, migration 4, verified copies, `source add/list/update/remove` | Merged (pull request #15) |
| 0.5.0-c | Root grant enforced in planning and apply, grant in the catalog fingerprint, provenance in plans | Merged (pull request #15) |
| 0.5.0-d | `check-catalog`, doctor reports disabled sources, API `sources` action, sources and refused root parts in the GUI catalog | Merged (pull request #15) |
| 0.5.0-e | Catalog sources guide, example source (checked in CI), security model, CHANGELOG, version 0.5.0 | Merged (pull request #15) |
| 0.5.0 exit gate | CI on the pull request; optional online check on the VM | **Passed** 2026-12-19 (CI on the pull request and `main`); VM check not run |
| 0.6.0-a | Plan, decisions 0043–0046 | Merged (pull request #16) |
| 0.6.0-b | Capture proposal: stacks, settings through module `observe`, `--with-personal`, `--no-stacks`, `--dry-run`; API `capture_proposal`; GUI review | Merged (pull request #16) |
| 0.6.0-c | Compatibility classes, selective import options, `profile compare`, API `compare`, GUI import choices and comparison | Merged (pull request #16) |
| 0.6.0-d | Drift remedies, `plan --prune` (removals and restores in plans), apply confirms any change, GUI | Merged (pull request #16) |
| 0.6.0-e | `default-editor` module (Git `core.editor`, `~/.selected_editor`), nano entry, parameters on vim, neovim, nano; tests run with a private HOME | Merged (pull request #16) |
| 0.6.0-f | `roundtrip.sh` (criterion 3 on two VMs), e2e steps for capture, prune and default editor, fixture recordings, docs, CHANGELOG, version 0.6.0 | Merged (pull request #16) |
| 0.6.0 exit gate | CI; VM end-to-end; criterion 3 on two VMs | Merged on CI; VM checks moved to the [1.0 quality gate](verification/1.0-quality-gate.md) (decision 0047) |
| 0.7.0 | Beta hardening: security review (no high or critical findings), APT query batching, desktop launcher, pipx docs, accessibility, guides, version 0.7.0 | Merged (pull request #17) |
| 0.8.0 | Release candidate: feature freeze (0049), migration tests from every release, pipx lifecycle in CI, known issues, acceptance map, version 0.8.0 | Merged (pull request #18); CI fix for pipx on the runner |
| 1.0 quality gate | `quality-gate.sh` (every automatic real-system check, two VMs), `sources-online.sh`, step-by-step guide | Runs 1 and 2 on Ubuntu 26.04.1 VMs: every automatic check passes, round trip included; GUI loads, report clean; fixes for the WSL browser, missing key, dropped connections (`feat/1.0-quality-gate`) |
| 1.0.0 | Sign-off (0050), version 1.0.0, acceptance map closed, known issues accepted | Merged (pull request #19) |
| 1.1.0 | Archive stacks (60 components, 7 stacks, 5 widened), package-list check, `docker-access` module, e2e steps | Pushed: `feat/1.1-archive-stacks`; VM steps in the 1.x quality gate |

## Implemented
Profile format v2 (YAML, JSON; v1 still imports) with typed component parameters, strict import, export
(personal values only with `--include-personal`, secrets never), Git and login-shell configuration with ownership,
restore and drift, APT adapter, Flatpak and mise adapters (experimental), 55 components and
10 stacks, planning with recheck and stale-plan rejection, apply, remove (only what Workstation Manager installed),
capture, drift, doctor, history, custom local catalogs. GUI (local web application, decision 0037) on a versioned
API (0038): catalog browser with dependency explanation, profile composer and editor with typed settings, preview,
plan review with the apply command, import/export, capture, runs with live logs, diagnostics; it cannot apply (0039).
MIT license, holder Santiago Efrain Mogliazza Pereira, declared in package metadata.

## Verified
2026-12-19, 0.3.0 exit gate, by the owner, on the same VM, branch `feat/0.3.0e-release` at `637518f`:
- `tests/e2e/run.sh`: **E2E PASSED**. Git settings (`user.name`, `init.defaultBranch`, an alias) and zsh as login
  shell applied through `git config` and sudo-rs `usermod`; empty second plan; `setting_mismatch` reported; the Git
  name exported only with `--include-personal`, both files re-import; removing zsh put `/bin/bash` back before
  removing the package; removing git restored (unset) the three Git settings and kept Git. mise step skipped.
- `tests/e2e/upgrade.sh` from 0.2.0: **UPGRADE PASSED**. Database 1 → 2 with backup, old plan refused
  (`catalog_changed`), empty plan, no drift, removal, 0.2.0 refuses a format 2 export with
  `unsupported_schema_version`, report version 0.3.0 without user or host name.
- `tests/e2e/record-fixtures.sh`: Git exit codes (1 unset, 5 for `--unset-all` of a missing key), getent and
  /etc/shells formats as the modules assumed; zsh 5.9 (main) and fish 4.2.1 (universe) in the archive; **mise is not
  in the 26.04 archive**.

2026-12-18, 0.2.0 exit gate, by the owner, on the Multipass VM (Ubuntu 26.04.1 LTS, apt 3.2.2, dpkg 1.23.7,
sudo-rs 0.2.13, Flatpak 1.16.6):
- `tests/e2e/run.sh` on branch `feat/0.2.0e-diagnostics`: **E2E PASSED**. sudo-rs prompted; ripgrep and zip were
  installed through `apply` with the new `--force-confdef --force-confold` options (APT accepted them); history shows
  per-operation rows (7 adoptions, 2 installs, 1 removal with versions).
- `tests/e2e/record-fixtures.sh`: outputs now in `tests/fixtures/vm-ubuntu-26.04/` and used by the contract tests.
  They confirmed the parsing assumptions (dpkg-query exit 1 with unknown names, empty `apt-cache policy` for an unknown
  package, `Inst`/`Conf`/`Remv` lines, Flatpak `Can't find ref`), and showed that `apt-mark showmanual` excludes
  packages preinstalled as dependencies (jq), so they are not capture candidates.
- `workstation doctor --report` from the pipx-installed 0.2.0: no personal data found by the owner or on review;
  the store written by 0.1.1 the day before was migrated (database version 1); old runs have no operation rows.
- Licenses of the four Flathub entries checked against Flathub's appstream metadata: VS Code, Postman and Bruno
  `LicenseRef-proprietary`, DBeaver Community `Apache-2.0` (the catalog said MIT for Bruno; corrected).
- `tests/e2e/upgrade.sh`: **UPGRADE PASSED**. 0.1.1 (commit `bfb5b5f`) applied a profile (ripgrep); 0.2.0 then
  migrated the database with a `state.db.bak-v0` backup, refused the 0.1.1 plan with `catalog_changed`, planned
  nothing, reported no drift, removed ripgrep (ownership recorded by 0.1.1) with a history operation row, and wrote a
  report without the user or host name. (The first run had stopped early: all its candidates were installed; fixed
  in `ef095ad`.)

2026-12-18, 0.2.0 checkpoints c–e, on WSL2 Ubuntu 24.04 with uv venvs (unit and fake system, not the target
platform): `pytest` 161 passed and 1 skipped on Python 3.13.18 and 3.14.11; `ruff check .`, `ruff format --check .`,
`mypy` clean; `actionlint` and `shellcheck` clean. The secret-canary test fails when redaction is disabled. Without
changing the system: 0.1.1 built from commit `bfb5b5f` wrote a database that 0.2.0 migrated (version 1, backup
`state.db.bak-v0`), and a report from it contained neither the user nor the host name. Not run on the VM yet:
`run.sh`, `upgrade.sh`, `record-fixtures.sh`.

2026-12-18, 0.2.0-b, on WSL2 Ubuntu 24.04 with uv venvs (unit and fake system, not the target platform):
`pytest` 114 passed on Python 3.13.18 and 3.14.11, the 107 earlier tests unchanged; `ruff check .`,
`ruff format --check .`, `mypy` clean; coverage 96 %. JSON output of preview, plan (including plan ids), apply
errors, diff, inspect, export, history and removal compared between `main` (0.2.0-a) and the branch in seven
fake-system scenarios: identical. The call-count tests fail on `main` and pass on the branch. The wheel contains
`domain.py` and `services/`, and its CLI runs. Not run on the VM yet.

2026-12-18, 0.2.0-a, on WSL2 Ubuntu 24.04 with uv venvs (unit and fake system, not the target platform):
`pytest` 107 passed on Python 3.13.18 and 3.14.11; `ruff check .`, `ruff format --check .` and `mypy` clean; line
coverage 96 % (store 98 %). Migration tests start from a database written by the 0.1.1 code
(`tests/fixtures/state-0.1.1.sql`). Not yet run on the VM: the upgrade from an installed 0.1.1.

2026-12-18, by the owner, on a Multipass VM (Hyper-V) with Ubuntu 26.04 amd64 server image, Python 3.14.4, APT 3.x,
flatpak 1.16.6:
- `python3 -m build` and `pipx install` of the 0.1.1 wheel; `workstation --version` = 0.1.1; `doctor` clean apart
  from the Flatpak warning.
- Real APT install through `sudo`: the plan for `flatpak` listed the same 44 packages `apt-get` then installed
  (simulation parsing on APT 3.x), and post-install verification passed.
- Flatpak end to end (still experimental): deferred until Flatpak is installed, then until the user Flathub remote
  exists (correct hint), install of Bruno (`com.usebruno.Bruno` v4.3.0), `remove bruno`. With DNS and HTTP(S)
  blocked, the plan deferred Bruno with `source_unreachable` instead of blocking.
- First e2e run: export, import into an empty store, empty second plan, adoption with confirmation, diff, history,
  and refusal to remove a preexisting component (`jq`). It installed nothing, because the image already ships every
  package the old script used; the script was rewritten.
- e2e re-run with the rewritten script: **E2E PASSED**. With cached credentials dropped (`sudo -k`), the sudo-rs
  password prompt appeared during `apply`; `ripgrep` and `fd-find` were planned, installed and recorded as ours; the
  dpkg database was unchanged before apply; the second plan installed and adopted nothing; no drift; export and
  import into an empty store; removal of preexisting `jq` refused; removal of `ripgrep` succeeded and `diff`
  reported it missing; history shows both operations as `success`.

2026-12-17, on WSL2 Ubuntu 24.04 with Python 3.14.11 in a uv venv (not the target platform):
- After 0.1.1-c: `pytest` 98 passed on Python 3.13.18 and 3.14.11; `ruff check .`, `ruff format --check .` and
  `mypy` (strict, src) clean; line coverage 95 % (CLI 98 %).
- CI workflow: passes `actionlint`; the package job's steps were reproduced locally (build, `twine check --strict`,
  examples valid against the JSON Schema, wheel installed in a clean venv reports the right version and validates
  the examples). The workflow itself has **not** run on GitHub yet.
- `python -m build` (after 0.1.1-a): sdist and wheel build; wheel declares `License-Expression: MIT`; the extracted
  sdist installs and its tests pass.
- Installed CLI, read-only, against real dpkg/APT 2.7 (custom catalog listing 24.04): plan with real
  `apt-get --simulate`, custom-catalog labels and adoption list in the plan, `catalog_changed` when applying without
  the plan's `--catalog`, confirmation refused leaves nothing recorded, busy/privileged GUI port gives
  `port_unavailable`; doctor. Nothing was installed.

Reported by 0.1.0, not re-run since:
- End to end in an Ubuntu 26.04 chroot with sudo-rs: plan, apply, empty second plan, export, import, remove, drift.
- Web interface in Chromium: compose, plan, export, preview, tabs.

## Not verified
- The 0.4.0 GUI in Firefox (tested in headless Chromium only) and by a person; the GUI over an SSH port forward;
  the 0.3.0 → 0.4.0 database upgrade on the VM (unit-tested).
- mise on a real system (stays experimental, decision 0035): it cannot be installed from the 26.04 archive, so the adapter only ran against synthetic
  outputs. fish as login shell (zsh was tested). A login shell taking effect in a new session.
- A real 26.04 desktop or Ubuntu Studio; a second machine.
- Flathub ids other than Bruno (VS Code, DBeaver, Postman).
- Installing most of the 52 components; the GitHub Actions workflow on GitHub; arm64.

## Known issues
- `flatpak remote-info` does not print licenses, so `record-fixtures.sh` cannot check them; they were checked on
  flathub.org instead.
- 0.2.0-d: the planned database hook for migrating stored profiles is not needed: stored profiles are parsed by the
  same code as files, so they migrate on read (tested).
- Fixed in 0.1.1-b: B1–B11 of the [audit](audits/2026-12-17-1.0-continuation-audit.md) §4.
- Found on the VM and fixed: flatpak 1.16 says `Can't find ref …` for a missing app, which B6 did not
  recognise, so a missing app would have been deferred as "unreachable" instead of reported; the old e2e script
  passed without installing anything (no `pipefail`, no assertions).
- Flatpak prints repeated `lseek error in child setup` during installs on the VM; the install succeeds. Cosmetic,
  to investigate.
- `remove` of a Flatpak app leaves the shared runtimes it pulled in (flatpak's normal behaviour); reclaim space
  with `flatpak uninstall --user --unused`.
- Fixed in 0.2.0-b: B15 repeated subprocess calls (one observation per use case). Still open: `inspect` runs
  `flatpak list` twice (state and capture candidates). It is a local, fast command; kept to leave adapters stateless.
- Fixed in 0.2.0-c: B14 dpkg conffile policy (not yet exercised on a VM).
- A custom catalog cannot redefine a bundled package (consequence of the B1 fix); extending a bundled entry to
  another release requires a change to the bundled catalog.
- Flatpak (experimental) runtimes are not listed in plans. Constraints compare upstream versions; only the APT
  candidate is considered; no downgrades. Secret detection in name/description is heuristic.

## Not implemented
Configuration modules beyond Git and the login shell, remote Git catalogs, Docker/Snap/release-binary adapters, Tauri/Vue desktop, other distributions.

## Platform facts
Ubuntu 26.04 ships Python 3.14, APT 3.1 and sudo-rs by default. Observed on 26.04.1 (2026-12-18): apt 3.2.2,
dpkg 1.23.7, sudo-rs 0.2.13, Python 3.14.4, Flatpak 1.16.6.

## Next
- Owner: merge the 1.1.0 pull request when CI is green; tag `v1.0.0` on `30008bd` if not done yet.
- 1.2.0: third-party APT repositories with pinned signing keys (Docker CE, mise, VS Code, kubectl, Helm, Terraform,
  Microsoft .NET), decided in its own record first.
- 1.3.0: language versions with mise and per-user CLIs (pipx, npm), then the 1.x quality gate.
