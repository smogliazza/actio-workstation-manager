# 0041. Catalog trust, shadowing and root installs

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
Catalogs contain no commands: components name packages from sources the operating system already trusts (the Ubuntu
archive, Flathub, mise's registry) and settings handled by built-in modules. The risk of a hostile catalog is
therefore not arbitrary code, but steering the user: naming a harmful or surprising package under a friendly name,
redefining a well-known component, or turning a user-scope install into one that runs package scripts as root.

## Decision
- **Order and shadowing.** Catalogs load in a fixed order: bundled, local directories, remote sources by name. No
  catalog may redefine a component id, stack id or install package already defined by an earlier one; the load is
  refused for local directories (as before) and the remote source is disabled with a finding.
- **Root needs a grant per source.** A remote source added without `--allow-root` may only define installs and
  settings that run as the user (Flatpak, mise, Git settings). A component from such a source that would install
  through APT or change the login shell makes the plan fail with `catalog_not_trusted_for_root`, naming the source.
  `--allow-root` is asked for when adding or updating a source, and the summary lists every root install the source
  defines. Local directories keep their trust: they are the user's own files.
- **Provenance everywhere.** Every component from a non-bundled catalog carries its source (`local:<file>` or
  `remote:<name>@<short commit>`); previews, plans, the GUI catalog and `catalog show` display it, and plans list
  root installs per source.
- The GUI and its API can list sources but cannot add, update or remove them, nor grant root (as 0039).

## Consequences
A remote catalog without the root grant cannot cause any root operation, which tests check through the planner and
the executor. Granting root to a source means trusting its author's choice of archive packages; the plan still shows
every package before apply.
