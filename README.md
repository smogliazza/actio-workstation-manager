# Workstation Manager (working name)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Declarative Linux workstation provisioning with portable profiles. Version 0.2.0 (alpha), for **Ubuntu 26.04** (amd64).
See [docs/project/current-status.md](docs/project/current-status.md) for what is verified and what is not.

## Install
From a clone of this repository (not yet tested on a clean machine):

    sudo apt install pipx
    pipx install .

Or run from the source tree using distribution packages:

    sudo apt install python3-pydantic python3-yaml
    PYTHONPATH=src python3 -m workstation_manager doctor

Run it as your user. It asks for sudo only to execute APT operations.

## Use
    workstation catalog
    workstation profile create dev --stack cli-essentials --component python3-venv
    workstation plan dev               # read-only
    workstation apply <plan-id>        # shows the plan again and asks
    workstation diff dev               # drift, read-only
    workstation remove jq              # only what Workstation Manager installed
    workstation history                # runs and what each changed
    workstation doctor --report r.json # diagnostics to share; personal data removed, review it first

## Move a configuration to another machine
    workstation profile export dev -o dev.yaml      # or dev.json
    workstation profile inspect dev.yaml            # on the other machine
    workstation profile import dev.yaml             # saves it; changes nothing
    workstation plan dev

Your Git name and e-mail stay out of the file unless you add `--include-personal`.

## Configuration (profile format 2)
A profile can also set Git options and your login shell
([example](examples/developer-configuration.yaml)):

```yaml
components:
  - id: git
    parameters: {default_branch: main, aliases: {st: status}}
  - id: zsh
    parameters: {login_shell: true}       # changed with sudo usermod
```

The plan shows each setting with its current and new value. `workstation remove zsh` puts your previous login
shell back first; `workstation remove git` restores Git settings and keeps Git if it was there before. A setting you
changed yourself since is left alone.

## Capture an existing machine
    workstation inspect --all
    workstation capture laptop                      # you choose what is included

## Web interface
    workstation gui

Open the printed link. It listens on loopback only and cannot apply changes.

## Language runtimes with mise (experimental)
```yaml
components:
  - id: mise                                     # the mise program, from the Ubuntu archive
  - {id: nodejs, method: mise, version: ">=22,<23"}
```

The plan picks the newest Node.js 22 release; mise installs it for your user only (no sudo) and records it in
`~/.config/mise/config.toml`. Ubuntu 26.04's archive does not carry mise, so on 26.04 these runtimes
are deferred; mise stays experimental (decision 0035).

## Flatpak applications (experimental)
Flatpak support was exercised once on an Ubuntu 26.04 VM but remains outside the supported feature matrix.
Plans cannot list the runtimes Flatpak pulls in. VS Code, Postman and Bruno are proprietary software as Flathub packages them.
VS Code, DBeaver, Postman and Bruno are Flatpaks. Apply once to install Flatpak, add the remote
(`workstation doctor` prints the command), then plan again.

## Custom catalog
Put `*.yaml` files in `~/.local/share/workstation-manager/catalog/` or pass `--catalog DIR`. See [docs/specs/catalog.md](docs/specs/catalog.md).

## Documentation
Start at [docs/README.md](docs/README.md): status and roadmap, design, the profile and catalog formats, and
[decision records](docs/decisions/README.md).

## Development
    pip install -e '.[dev]' && pytest && ruff check . && ruff format --check . && mypy

`tests/e2e/run.sh` installs packages; use a disposable VM. See [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md).

## License
[MIT](LICENSE) © 2026 Santiago Efrain Mogliazza Pereira. Third-party software keeps its own terms:
see [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
