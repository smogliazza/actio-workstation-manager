# 0044. Selective import, compatibility report and profile comparison

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
Importing a profile is all or nothing: one component this machine cannot use (not listed for the release, a method
that is unavailable, an id this catalog does not know) blocks it, and there is no way to see how two profiles differ
in intent, which criterion 3 needs ("intent preserved").

## Decision
- **Compatibility report** (`profile inspect FILE`, the import preview and the GUI): one line per component with a
  class: `ok`, `not_listed` (release or architecture), `method_unavailable`, `unknown` (not in the loaded catalogs),
  `version_unsatisfiable`, plus settings this build cannot apply. It is read only.
- **Selective import**: `profile import FILE [--only ID]... [--exclude ID]... [--without-settings]
  [--drop-incompatible]`. Stacks can be named as well as components. What was left out is printed with its reason,
  and the resolution snapshot keeps only the components imported. Unknown ids are never mapped to other ids. The GUI
  import view gets the same choices.
- **Profile comparison**: `workstation profile compare A B` (each a saved profile name or a file). It compares intent,
  not machines: target, preferences, stacks (with included and excluded members), components (method, version
  constraint), and parameters, masking personal and secret values (it says "differs" without values). Resolution
  snapshots and metadata dates are ignored. Exit 0 when the intent is the same, 3 when it differs; `--json`.
- An API `compare` action and a GUI comparison on the Import/Export view use the same code.

## Consequences
A profile from another machine can be imported partly, with the reason for each part left out. Criterion 3 becomes
a command: export on machine A, import and apply on machine B, re-export, `profile compare` the two files.
