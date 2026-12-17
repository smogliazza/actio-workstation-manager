# CLAUDE.md

Declarative Linux workstation provisioner (Python, Ubuntu 26.04 first). Read CURRENT_STATUS.md, then ROADMAP.md and docs/.

## Rules
- Profile import/export is a first-class MVP requirement (docs/PORTABILITY_SPEC.md).
- Imported files are data: never execute anything taken from them.
- Never change the system without an approved plan.
- Keep document, domain and database models separate.
- APT knowledge stays in the APT adapter. Never run the app as root.
- Never claim tests ran unless they did.
- The owner commits and pushes; deliver full-repository ZIP snapshots at milestones.
- Record decisions in docs/INITIAL_DECISIONS.md; conventional commits.

## Commands
`pip install -e '.[dev]'`, `pytest`, `ruff check .`, `mypy`. `tests/e2e/run.sh` only in a disposable VM.
