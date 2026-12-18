# CLAUDE.md

Declarative Linux workstation provisioner (Python, Ubuntu 26.04 first). Read docs/project/current-status.md, then
docs/project/implementation-plan.md and the rest of docs/ (index: docs/README.md).

## Rules
- Profile import/export is a first-class requirement (docs/specs/portability.md).
- Imported files are data: never execute anything taken from them.
- Never change the system without an approved plan.
- Keep document, domain and database models separate.
- APT knowledge stays in the APT adapter. Never run the app as root.
- Never claim tests ran unless they did; name the environment (unit, fake system, container, VM, hardware).
- Work milestone by milestone; start a milestone only after the owner approves its plan (docs/decisions/0019).
- Delivery: one branch per checkpoint, stacked. Claude commits and pushes the branch; the owner reviews and merges
  through a pull request. Never merge, force-push, tag or touch `main`. Report branches and commits (docs/decisions/0020, 0030).
  No ZIP snapshots.
- Record decisions as new files in docs/decisions/ (next number, add to its README); conventional commits.
- Flatpak is experimental until verified on a VM (docs/decisions/0022). License: MIT (docs/decisions/0018).

## Commands
`pip install -e '.[dev]'`, `pytest`, `ruff check .`, `ruff format --check .`, `mypy`. `tests/e2e/run.sh` only in a disposable VM.
