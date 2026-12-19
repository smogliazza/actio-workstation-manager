# 0046. Default editor as a typed setting; general dotfiles and editor files after 1.0

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The brief's typed configuration examples include the editor; 0.3.0 moved editor settings and dotfiles to 0.6.0
(implementation plan, 0.4.0 answer 3). Managing arbitrary user files (dotfiles, editor `settings.json`, extension
lists) is a different class of change: merging with what the user wrote, file ownership, backups, secrets inside files.

## Decision
- A **`default-editor` module** with one boolean parameter, `default_editor` (user scope, public, at most one
  component of a profile may set it), declared by the editor components (vim, neovim, and a new nano entry). True
  sets Git's `core.editor` (through `git config --global`) and the `SELECTED_EDITOR` line of `~/.selected_editor`
  (the file Debian's `select-editor` writes and `sensible-editor` sources as a shell script) to the editor's program,
  which comes from code (`configuration.EDITORS`), never from a catalog or profile.
- The module writes only that one line, `SELECTED_EDITOR="PATH"`, with a path matching `^/[A-Za-z0-9/._+-]+$`
  (also when restoring a previous value), keeps every other line of the file, and replaces the file atomically with
  its mode kept. A `SELECTED_EDITOR` line it cannot parse, or more than one, is left alone and the setting fails with
  a clear message. Restoring an unset value removes the line.
- **General dotfiles, editor settings files and extensions are not part of 1.0.** They are listed as post-1.0 work
  in the roadmap; any future design must keep "imported files are data" and typed values.

## Consequences
The editor example is covered with the same guarantees as Git settings (fingerprints, restore, masking). No module
writes arbitrary file content.
