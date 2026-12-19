# 0046. Default editor as a typed setting; general dotfiles and editor files after 1.0

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The brief's typed configuration examples include the editor; 0.3.0 moved editor settings and dotfiles to 0.6.0
(implementation plan, 0.4.0 answer 3). Managing arbitrary user files (dotfiles, editor `settings.json`, extension
lists) is a different class of change: merging with what the user wrote, file ownership, backups, secrets inside files.

## Decision
- A **`default-editor` module** with one boolean parameter, `default_editor` (user scope, public), declared by the
  editor components (vim, neovim, and a new nano entry). True sets Git's `core.editor` (through `git config
  --global`) and `~/.selected_editor` (the file Debian's `select-editor` writes and `sensible-editor` reads, one
  `SELECTED_EDITOR="path"` line) to the editor's program. The file is replaced atomically only when it contains
  nothing else; otherwise the setting is reported as not changed. At most one component of a profile may set it.
- **General dotfiles, editor settings files and extensions are not part of 1.0.** They are listed as post-1.0 work
  in the roadmap; any future design must keep "imported files are data" and typed values.

## Consequences
The editor example is covered with the same guarantees as Git settings (fingerprints, restore, masking). No module
writes arbitrary file content.
