# Architecture decision records

One file per decision: context, decision, consequences. Numbers are never reused; superseded records stay and are marked.
New decision: copy the format of the latest file, use the next number, and add it to this table.

| # | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-profile-import-export-in-mvp.md) | Profile import/export is part of the MVP | Accepted | 2026-12-16 |
| [0002](0002-separate-document-domain-database-models.md) | Document, domain and database models are separate | Accepted | 2026-12-16 |
| [0003](0003-intent-plus-informational-snapshot.md) | Profiles record intent plus an optional informational snapshot | Accepted | 2026-12-16 |
| [0004](0004-no-separate-recipe-entity.md) | No separate Recipe entity yet | Accepted | 2026-12-16 |
| [0005](0005-profiles-reference-catalog-ids-only.md) | Profiles reference catalog ids only | Accepted | 2026-12-16 |
| [0006](0006-constraints-on-upstream-versions.md) | Version constraints use upstream versions; no downgrades | Accepted | 2026-12-16 |
| [0007](0007-unknown-fields-rejected.md) | Unknown fields are rejected; integer schema version | Accepted | 2026-12-16 |
| [0008](0008-apt-via-sudo.md) | APT through sudo for execution | Accepted | 2026-12-16 |
| [0009](0009-no-fastapi-prefer-stdio-ipc.md) | No FastAPI until needed; prefer stdio IPC for a GUI | Superseded by [0014](0014-stdlib-loopback-web-gui.md) for now | 2026-12-16 |
| [0010](0010-json-follows-yaml.md) | JSON support follows YAML | Superseded by [0015](0015-json-included.md) | 2026-12-16 |
| [0011](0011-apache-2-license.md) | Apache-2.0 license | Rejected | 2026-12-16 |
| [0012](0012-build-without-phase-gates.md) | Build all milestones without phase gates | Superseded by [0019](0019-milestone-gates.md) | 2026-12-17 |
| [0013](0013-argparse-cli.md) | argparse instead of Typer and Rich | Accepted | 2026-12-17 |
| [0014](0014-stdlib-loopback-web-gui.md) | Interim GUI is a standard-library loopback web page | Accepted | 2026-12-17 |
| [0015](0015-json-included.md) | JSON profiles included now | Accepted | 2026-12-17 |
| [0016](0016-flatpak-adapter-user-scope.md) | Flatpak adapter, user scope, Flathub configured by the user | Accepted | 2026-12-17 |
| [0017](0017-single-bundled-catalog-file.md) | Single bundled catalog file | Accepted | 2026-12-17 |
| [0018](0018-mit-license.md) | MIT license | Accepted | 2026-12-17 |
| [0019](0019-milestone-gates.md) | Milestone gates on the road to 1.0 | Accepted | 2026-12-17 |
| [0020](0020-branch-and-pull-request-delivery.md) | Delivery through local branches and pull requests; ZIP snapshots deprecated | Accepted | 2026-12-17 |
| [0021](0021-documentation-layout.md) | Documentation layout and one file per decision | Accepted | 2026-12-17 |
| [0022](0022-flatpak-experimental.md) | Flatpak is experimental until verified end to end | Accepted | 2026-12-17 |
| [0023](0023-unique-list-entries-in-profiles.md) | Profile parser rejects duplicate list entries | Accepted | 2026-12-17 |
| [0024](0024-domain-layer-and-use-case-modules.md) | Typed domain layer and one module per use case | Accepted | 2026-12-18 |
| [0025](0025-capability-based-adapter-contract.md) | Capability-based adapter contract with shared contract tests | Accepted | 2026-12-18 |
| [0026](0026-versioned-database-migrations.md) | Versioned SQLite migrations | Accepted | 2026-12-18 |
| [0027](0027-profile-migration-framework.md) | In-memory profile migrations | Accepted | 2026-12-18 |
| [0028](0028-catalog-schema-v2-provenance.md) | Catalog schema v2 with provenance | Accepted | 2026-12-18 |
| [0029](0029-apt-conffile-policy.md) | APT keeps locally modified configuration files | Accepted | 2026-12-18 |
| [0030](0030-claude-commits-and-pushes-checkpoint-branches.md) | Claude commits and pushes checkpoint branches; the owner merges | Accepted | 2026-12-18 |
| [0031](0031-typed-component-parameters.md) | Typed component parameters declared by the catalog | Accepted | 2026-12-18 |
| [0032](0032-configuration-ownership-and-restore.md) | Configuration ownership and restore | Accepted | 2026-12-18 |
| [0033](0033-sensitive-parameter-handling.md) | Sensitive parameter values | Accepted | 2026-12-18 |
| [0034](0034-mise-adapter.md) | mise adapter for language runtimes (experimental) | Accepted | 2026-12-18 |
| [0035](0035-mise-stays-experimental.md) | mise stays experimental: not in the Ubuntu 26.04 archive | Accepted | 2026-12-19 |
| [0036](0036-owner-delegates-milestone-decisions.md) | The owner delegates planning decisions from 0.4.0 on | Accepted | 2026-12-19 |
| [0037](0037-gui-stays-a-local-web-application.md) | The GUI stays a local web application (no Tauri/Vue for 1.0) | Accepted (delegated) | 2026-12-19 |
| [0038](0038-versioned-local-gui-api.md) | Versioned local API between the GUI and the services | Accepted (delegated) | 2026-12-19 |
| [0039](0039-gui-reviews-and-reports-the-terminal-applies.md) | The GUI reviews plans and reports runs; applying stays in the terminal | Accepted (delegated) | 2026-12-19 |
| [0040](0040-remote-catalog-sources-pinned-git.md) | Remote catalog sources are Git repositories pinned to a commit | Accepted (delegated) | 2026-12-19 |
| [0041](0041-catalog-trust-shadowing-and-root.md) | Catalog trust, shadowing and root installs | Accepted (delegated) | 2026-12-19 |
| [0042](0042-catalog-validation-command.md) | A validation command for catalog authors | Accepted (delegated) | 2026-12-19 |
| [0043](0043-capture-proposes-the-user-reviews.md) | Capture proposes a profile; the user reviews it before it is saved | Accepted (delegated) | 2026-12-19 |
| [0044](0044-selective-import-compatibility-and-compare.md) | Selective import, compatibility report and profile comparison | Accepted (delegated) | 2026-12-19 |
| [0045](0045-remediation-plans-may-remove-what-we-installed.md) | Remediation: drift remedies, and plans that may remove what Workstation Manager installed | Accepted (delegated) | 2026-12-19 |
| [0046](0046-default-editor-module-dotfiles-after-1.0.md) | Default editor as a typed setting; general dotfiles and editor files after 1.0 | Accepted (delegated) | 2026-12-19 |
| [0047](0047-whole-milestones-and-one-quality-gate.md) | Whole milestones on one branch; real-system checks in one 1.0 quality gate | Accepted (owner) | 2026-12-19 |
| [0048](0048-packaging-pipx-and-a-desktop-launcher.md) | Packaging for 1.0: pipx, plus a desktop launcher for the GUI | Accepted (delegated) | 2026-12-19 |
| [0049](0049-feature-freeze-and-1.0-scope.md) | Feature freeze for 1.0 and the supported scope | Accepted (delegated) | 2026-12-19 |
| [0050](0050-1.0-sign-off.md) | 1.0 sign-off | Accepted (owner) | 2026-12-19 |
| [0051](0051-1.1-archive-stacks-and-docker-access.md) | 1.1: archive stacks and Docker access | Accepted (delegated) | 2026-12-19 |

Records 0001–0017 were migrated from the former single-table `docs/INITIAL_DECISIONS.md`.
0002–0008 were implemented as proposed in 0.1.0; the owner has not reviewed them individually.
