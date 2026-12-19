# Configuration portability specification (format v2)

Status: format 1 implemented in 0.1.0, format 2 in 0.3.0 (parameters are checked, exported and applied through
configuration modules; the first modules arrive in 0.3.0-c), unless [current status](../project/current-status.md) says otherwise. Schema:
[`schemas/profile-v2.schema.json`](../../schemas/profile-v2.schema.json), generated from the models;
[`profile-v1.schema.json`](../../schemas/profile-v1.schema.json) describes format 1. Example: [`examples/backend-developer.yaml`](../../examples/backend-developer.yaml).

## 1. Document

| Key | Required | Meaning |
|---|---|---|
| `schema_version` | yes | Integer, currently 2; format 1 documents still import |
| `kind` | yes | `profile` |
| `metadata` | yes | name, optional description |
| `target` | yes | distributions + releases, architectures |
| `stacks` | no | id, definition version, include / exclude |
| `components` | no | id, version constraint, install method, parameters |
| `preferences` | no | Closed list; v1: `install_recommends` |
| `resolution` | no | Snapshot from the exporting machine |

At least one stack or component is required. `method` is `apt`, `flatpak` or `mise` (format 2, experimental);
Flatpak accepts only `any` as a version. With `mise`, the plan installs the newest stable release that satisfies
the constraints (for example `version: ">=22,<23"`), compared with `dpkg --compare-versions` like any constraint.

**Parameters** (format 2, [0031](../decisions/0031-typed-component-parameters.md)): a mapping of parameter name
(`^[a-z][a-z0-9_]{0,40}$`) to a value: a string (up to 256 characters), `true`/`false`, or a mapping of strings (up
to 100 entries). The catalog declares which parameters a component accepts, their type, allowed values and
sensitivity; a profile only supplies values. In format 1, `parameters` must be empty.

```yaml
components:
  - id: git
    parameters:
      default_branch: main
      aliases: {st: status, co: checkout}
```

**Intent and snapshot are separate.** Everything outside `resolution` is what the user wants. `resolution` records resolved components, versions and dependencies for comparison. It never supplies package names, commands or dependencies to the engine.

Dependencies and component definitions come from the local catalog. A profile cannot add them.

## 2. Component selection
- Effective set = stack required + recommended - `exclude` + `include` (optional members) + `components`, then dependency closure.
- Excluding a required member is an error. Excluding a component another selection depends on is an error.
- One component may have constraints from several places; all must hold.

## 3. Version constraints
`any`, or comma-separated clauses with `=`, `>=`, `<=`, `>`, `<`, for example `">=2.40,<3"`.
- Compared against the **upstream** part of the Debian version (epoch and Debian revision removed), so constraints stay meaningful across releases.
- Ordering uses `dpkg --compare-versions` (`>` and `<` map to `gt` and `lt`). No custom comparator, and no PEP 440.
- `resolution` stores full Debian versions.

## 4. YAML restrictions
Safe loading alone is not enough. The loader must:
- reject files over 256 KiB or not UTF-8;
- reject anchors, aliases, custom tags, duplicate keys and multiple documents;
- require strings to be strings. Unquoted `3.10` loads as the number 3.1 and `no` as false; reject them instead of coercing;
- reject unknown fields at every level.

## 5. Schema versioning
- The version is checked before full validation.
- Newer than supported: stop with `unsupported_schema_version` and advise upgrading.
- Older: explicit, tested migration in memory; the user's file is never rewritten. Format 1 → 2 changes nothing
  in meaning (format 1 had no parameters and no `mise`); format 1 rules still apply to format 1 input.
- Because unknown fields are rejected, **any** added field needs a new version.

## 6. Import pipeline

| Stage | Failure |
|---|---|
| 1 Read and parse | `parse_error`, `limit_exceeded` |
| 2 Version gate | `unsupported_schema_version` |
| 3 Schema validation | `schema_invalid` |
| 4 Platform compatibility | `platform_incompatible` |
| 5 Catalog resolution | `component_unknown`, `method_unsupported`, `parameter_unknown`, `parameter_invalid`, `parameter_conflict` |
| 6 Dependencies and versions | `dependency_missing`, `dependency_cycle`, `conflict`, `version_unavailable` |
| 7 Preview | |
| 8 Save to local store | name collision needs `--name` or `--replace` |

`profile validate` runs 1-3 and works on any machine. `profile inspect` runs 1-7 and changes nothing. `profile import` adds stage 8 and still changes nothing on the system.

Stages 4-6 report all findings together. A profile with errors there may be saved, but **cannot be planned**. There is no silent partial apply.

Errors also include `conflict` when one stack both includes and excludes the same component.

Warnings: stack definition version differs locally (`stack_changed`); installed version differs from the snapshot
(`snapshot_differs`); APT package lists are older than 7 days or missing (`package_lists_stale`); an `exclude` that
names an optional member or a non-member has no effect (`exclude_ineffective`); a package source could not be
queried (`source_unreachable`, the component is deferred rather than blocked); a package has pending dpkg triggers
(`package_note`); the profile uses an experimental install method (`experimental`); parameters are checked but not
not applied because this build has no module for them (`configuration_unavailable`).

Then `plan NAME` produces a plan and `apply PLAN_ID` executes it after confirmation.

**Compatibility report (0.6.0, decision 0044).** `profile inspect` and `profile import` also print, for every
component the profile would install here, a class: `ok`, `deferred` (its install mechanism is installed first by the
same plan), `unchecked` (the source could not be queried), `unknown` (stack or component not in the loaded catalogs),
`not_listed` (release or architecture), `method_unavailable`, `package_unavailable`, `version_unsatisfiable`,
`settings_unsupported` or `settings_invalid`, with the reason it is in the selection. `--json` adds `compatibility`.

**Selective import.** `profile import FILE` accepts `--only ID[,ID]` (stacks or components to keep; a stack member
named alone becomes a listed component), `--exclude ID[,ID]` (a stack, a component, or a stack member, which is
excluded from its stack; a required member cannot be excluded by hand: leave out its stack), `--without-settings`
and `--drop-incompatible` (leaves out everything in the incompatible classes, the components that depend on them,
and invalid or unsupported settings; a stack whose required member is left out is replaced by its other members).
What was left out is printed with its reason; the resolution snapshot keeps only the imported components. Unknown ids
are never mapped to other ids.

**Comparison.** `profile compare A B` compares two profiles (an existing file is read; any other argument is a saved
profile name) by intent: target, preferences, stacks (version, include, exclude), components (method, with the
catalog default filled in; version constraint) and parameters. Metadata and resolution snapshots are ignored.
Personal and secret values, and values of parameters the catalog does not declare, are compared but shown as
"(set)". Exit 0 when the intent is the same, 3 when it differs.

## 7. Export
- Built field by field from an allowlist, never by dumping database rows or the environment.
- Never includes host name, user name, paths, IDs, history, environment variables or credentials.
- Parameter values are exported by sensitivity ([0033](../decisions/0033-sensitive-parameter-handling.md)): `public`
  values are written; `personal` values (Git name and e-mail) only with `--include-personal`; `secret` values and
  parameters the local catalog does not declare never. The export lists what it left out, and whoever imports the
  file adds their own values. `profile show` replaces secret values with `<secret>`.
- Name and description are free text: scan for likely secrets and emails, show the text, and ask before writing. Detection is heuristic and cannot guarantee absence.
- Warn that the snapshot reveals installed versions; `--no-resolution` omits it.
- Re-read and validate the output before moving it into place atomically (mode 0600). Do not overwrite without `--force`.
- Stable key and list order, so files diff cleanly in Git.

## 8. CLI
```
workstation profile validate FILE
workstation profile inspect FILE
workstation profile import FILE [--name N] [--replace]
workstation profile export NAME -o FILE [--no-resolution] [--include-personal]
workstation plan NAME
workstation apply PLAN_ID
```

## 9. JSON, capture and drift
**JSON:** same document models and schema; reject duplicate keys.

**Capture:** inspect, classify, user selects, review, write a profile. Classes: installed by us, detected and in the catalog but unmanaged, unrecognized (listed, not exportable), system configuration (not captured until modelled). `apt-mark showmanual` is only a candidate source and includes base-system packages. Nothing is preselected except components already in managed state.
Since 0.6.0 (decision 0043) capture proposes before it saves: a stack replaces its members when all its required
members are selected (its unselected recommended members are excluded, selected optional ones included; `--no-stacks`
lists components instead), and the settings the selected components declare are read back through their modules
(`observe`) and checked like profile values. Personal values are kept only with `--with-personal` and keep their mark;
secret values are never captured; values a module rejects (for example Git aliases that run shell commands) are left
out with a note. The CLI prints the proposal (settings masked as in plans) and asks; `capture --dry-run [--json]`
shows it and saves nothing; the GUI Environment view has the same review.

**Drift:** `diff NAME` reuses the planner's comparison. Findings: missing, version_mismatch, partial, no_longer_requested (managed by us, absent from profile), inconsistent (state says installed, system disagrees), setting_mismatch (a setting differs from the profile; messages never show values). Unmanaged software and settings never set by us are not drift. Read-only, always.
Since 0.6.0 each finding carries a `remedy` (decision 0045): `workstation plan NAME` for what the next plan fixes,
`workstation remove ID, or workstation plan NAME --prune` for components no longer requested, the `dpkg --configure
-a` advice for half-configured packages (never run by Workstation Manager), or a review of the version constraint
when no available version satisfies it.

## 10. MVP acceptance criteria
1. Export, import into an empty store, export again: intent sections are identical.
2. A profile exported on one clean Ubuntu 26.04 VM plans and applies on another; a second plan is empty.
3. Each failure code above has a test.
4. Hostile fixtures (tags, aliases, duplicate keys, oversize, unknown fields, `git-` as an id) are rejected.
5. `validate`, `inspect`, `import`, `plan` run without root and leave the dpkg database unchanged.
6. A canary secret placed in the environment and database never appears in an export.
