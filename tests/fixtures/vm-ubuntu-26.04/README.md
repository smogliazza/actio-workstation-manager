# Recorded outputs: Ubuntu 26.04.1 LTS

Recorded by the owner with `tests/e2e/record-fixtures.sh` on a Multipass VM (Hyper-V, amd64), 2026-12-18, with
`LC_ALL=C`: apt 3.2.2, dpkg 1.23.7, sudo-rs 0.2.13, Flatpak 1.16.6. Each file is the command's stdout and stderr
followed by a last line `exit N`. Used by `tests/test_adapter_contract.py`. Data only; never executed.

Added 2026-12-19 (0.3.0 exit gate, same VM, branch `feat/0.3.0e-release` at `637518f`), used by
`tests/test_modules.py`: `git-*` (git 2.53.0, run with a temporary `HOME`), `id-un`, `getent-passwd` (the VM's test
account `tester`), `etc-shells` (before zsh was installed), `apt-cache-policy-zsh`, `-fish` and `-mise` (empty:
the 26.04 archive does not carry mise, so no mise output could be recorded). The earlier files were recorded again
and were unchanged.

Added 2026-12-19 (1.0 quality gate, run 2, a new VM `wm-gate1`, branch `feat/1.0-quality-gate` at `ec8cb13`):
`git-get-regexp-alias` and `-none` (capture reads aliases), `apt-cache-policy-vim`, `-neovim`, `-nano` and
`dpkg-l-nano` (default-editor module). The other recorded files were unchanged, apart from the VM user (`ubuntu`)
and image-dependent APT simulations, which were kept as first recorded.
