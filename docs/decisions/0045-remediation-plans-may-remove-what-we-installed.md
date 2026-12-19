# 0045. Remediation: drift remedies, and plans that may remove what Workstation Manager installed

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
`diff` reports drift (missing, inconsistent, partial, version mismatch, no longer requested, settings changed) but
says nothing about fixing it. `plan` already reinstalls what is missing and resets drifted settings; removing a
component the profile no longer asks for needs one `workstation remove` per component, outside any plan.

## Decision
- Every drift finding carries a **remedy**: `plan` (what the next plan will fix), `remove <id>` (no longer requested),
  `dpkg` (half-configured packages: the exact `sudo dpkg --configure -a` advice, never run by us), or `review`
  (version mismatch that no candidate satisfies). Shown by `diff`, `--json` and the GUI plan view.
- `workstation plan NAME --prune` adds **removals** of components that Workstation Manager installed
  (`installed-by-us`) and the profile no longer requests, with the same safety as `remove`: preexisting software is
  never removed, the package tool's simulation must remove nothing else (otherwise the plan is blocked), and settings
  Workstation Manager changed for that component are restored. Removals appear in the plan, its digest and its
  confirmation like installs; apply runs installs first, then removals.
- Without `--prune` plans stay additive, as before. The GUI does not apply (0039), so it only shows `--prune` plans.

## Consequences
"Make this machine match the profile" is one reviewed plan. Removal stays opt-in per plan and limited to what this
program installed.
