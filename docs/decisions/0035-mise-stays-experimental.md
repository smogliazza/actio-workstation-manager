# 0035. mise stays experimental: the Ubuntu 26.04 archive does not carry it

- Status: Accepted (owner, 2026-12-19)
- Date: 2026-12-19

## Context
[0034](0034-mise-adapter.md) installs the `mise` program only from the Ubuntu archive. The 0.3.0 exit gate showed
that the 26.04 archive has no `mise` package (`apt-cache policy mise` is empty; recorded in
`tests/fixtures/vm-ubuntu-26.04/apt-cache-policy-mise.txt`). The adapter therefore never ran against a real mise;
its tests use synthetic outputs. Meanwhile `doctor` warned every user that mise was missing and suggested
`apt install mise`, which cannot work.

## Decision
- 0.3.0 ships the mise adapter and catalog entries unchanged, **experimental**. The rule of 0034 stands: no
  third-party repository or downloaded binary is used to install mise.
- `doctor` reports an experimental install method as unavailable only when a saved profile uses it. This applies to
  Flatpak too. Plans still report `adapter_unavailable` for a profile that asks for it.
- The hint for a missing mise says it comes only from the distribution's archive, which may not carry it.
- Another way to install mise (its own APT repository, a verified release binary) needs a new decision; it is not
  planned.

## Consequences
On 26.04, `method: mise` is deferred with a clear message; nothing else changes. mise stops being experimental only
after it passes the VM e2e on a release whose archive carries it, or after a new decision on how to install it.
