# 0043. Capture proposes a profile; the user reviews it before it is saved

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
`capture` saves the components the user picks from a numbered list. It ignores settings (Git identity and aliases,
the login shell) and stacks, so a captured profile carries less intent than one written by hand, and nothing is
shown before saving. The migration goal of 0.6.0 (acceptance criterion 3) starts from a captured or exported profile.

## Decision
- Capture builds a **proposal**: the installed catalog components (with their method and ownership), the stacks
  whose required members are all present (proposed instead of listing those members), and the current values of the
  settings the selected components declare, read through their configuration modules (a new `observe` operation;
  modules map keys back to parameter values, never the reverse guess).
- **Personal values** (for example `user.name`, `user.email`) are proposed only with `--with-personal`, and keep their
  personal mark, so exports still omit them. **Secret** parameters are never captured.
- The CLI shows the proposal as a preview (each component with its reason, settings masked as in plans) and asks;
  `--yes` is not offered. `capture --json --dry-run` prints the proposal document and saves nothing. The GUI
  Environment view shows the same proposal with checkboxes before saving.
- Unrecognized packages stay listed as not exportable; capture never invents catalog entries.

## Consequences
Captured profiles carry settings and stacks, so re-exporting after an apply elsewhere can match the original intent.
Modules gain one read-only operation; the catalog format does not change.
