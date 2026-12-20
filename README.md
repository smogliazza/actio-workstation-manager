# Workstation Manager (working name)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Declarative Linux workstation provisioning with portable profiles. Version 1.1.0, for **Ubuntu 26.04** (amd64).
See [docs/project/current-status.md](docs/project/current-status.md) for what is verified and what is not.

## Supported scope
| | Supported | Experimental (usable, outside the 1.0 promise) | Not supported |
|---|---|---|---|
| Systems | Ubuntu 26.04 amd64 | | Ubuntu Studio 26.04 (not verified for 1.0), other releases, Debian, other distributions, Windows, macOS |
| Software sources | APT (Ubuntu archive) | Flatpak (Flathub, user scope), mise runtimes | Snap, PPAs, arbitrary scripts |
| Settings | Git (identity, default branch, aliases), login shell, default editor, Docker without sudo (docker group) | | Dotfiles in general |
| Interfaces | CLI, local web GUI, desktop launcher | | Remote or multi-user access |
| Catalogs | Bundled, local folders, Git sources pinned to a commit | | Unpinned or unverified sources |

Bundled stacks (`workstation catalog`): CLI essentials, Python, Python data science, JavaScript and TypeScript, Java and
Kotlin, .NET, C and C++, Go, Rust, PHP, Ruby and Rails, databases, DevOps and containers, embedded, multimedia, music
production and API tools. Frameworks such as React, Django, Spring or Laravel are project dependencies: the stacks
install the language, its package manager and build tools, and the project installs the framework.

Limitations: [known issues](docs/project/known-issues.md). Security: [security model](docs/design/security-model.md),
[policy](.github/SECURITY.md). Scope decision: [0049](docs/decisions/0049-feature-freeze-and-1.0-scope.md).

## Install
The supported installation is [pipx](https://pipx.pypa.io) ([decision 0048](docs/decisions/0048-packaging-pipx-and-a-desktop-launcher.md)),
from a clone of this repository or a wheel built from it:

    sudo apt install pipx git
    git clone https://github.com/smogliazza/actio-workstation-manager.git
    pipx install ./actio-workstation-manager
    pipx ensurepath                    # once, then open a new terminal
    workstation doctor
    workstation desktop install        # optional: "Workstation Manager" in the application menu opens the GUI

Upgrade with `git -C actio-workstation-manager pull && pipx install --force ./actio-workstation-manager`; profiles,
state and history stay in `~/.local/share/workstation-manager`. Uninstall with `workstation desktop remove` and
`pipx uninstall workstation-manager` (the data folder is kept; delete it yourself if you want it gone). New here?
Start with the [getting-started guide](docs/guides/getting-started.md).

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
    workstation plan dev --prune       # also remove what dev no longer asks for (only what we installed)
    workstation history                # runs and what each changed
    workstation doctor --report r.json # diagnostics to share; personal data removed, review it first

## Move a configuration to another machine
    workstation profile export dev -o dev.yaml      # or dev.json
    workstation profile inspect dev.yaml            # on the other machine
    workstation profile import dev.yaml             # saves it; changes nothing (--exclude, --drop-incompatible…)
    workstation profile compare dev dev.yaml        # same intent? (exit 0) or the differences (exit 3)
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

Editors (vim, neovim, nano) take `default_editor: true`, which sets Git's `core.editor` and the editor
`sensible-editor` uses (`~/.selected_editor`, other lines kept). The plan shows each setting with its current and new value. `workstation remove zsh` puts your previous login
shell back first; `workstation remove git` restores Git settings and keeps Git if it was there before. A setting you
changed yourself since is left alone.

## Capture an existing machine
    workstation inspect --all
    workstation capture laptop                      # you choose, review the proposal, then save

## Graphical interface
    workstation gui                 # opens your browser; --no-browser only prints the link
    workstation desktop install     # an application menu entry that runs it in a terminal

A local web page served by Workstation Manager itself, on 127.0.0.1 only, with a key in the link that changes every
time. It does what the CLI does except changing the system:

- **Catalog**: search components, see how each is installed (and what runs as root), its license, dependencies,
  what needs it, its stacks and settings.
- **Profiles**: compose and edit profiles (stacks and their optional members, components, install method, version
  constraints, settings such as the Git name or the login shell), preview why each component would be installed.
- **Plan**: review what would change and copy the `workstation apply …` command to run in a terminal (sudo asks for
  your password there); check drift.
- **Import / Export**, **Environment** (capture a profile from this machine), **Runs** (each apply and remove with
  its log, followed live while it runs), **Diagnostics** (health checks, report for support).

Over SSH, forward the port: `ssh -L 8765:127.0.0.1:8765 host`, then `workstation gui --no-browser` on the host.
Why it is a web page and not a desktop app: [decision 0037](docs/decisions/0037-gui-stays-a-local-web-application.md).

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

## Community catalogs
Add a catalog published in a Git repository, pinned to a commit:
```bash
workstation source add NAME https://host/repo --commit FULL_COMMIT_ID [--path catalog] [--allow-root]
```
Its files are checked on every start; it cannot redefine what is already loaded, and without `--allow-root` its APT
packages and login-shell settings are refused. Authors validate their files with `workstation check-catalog DIR`.
See [the guide](docs/guides/catalog-sources.md).

## Documentation
Start at [docs/README.md](docs/README.md): status and roadmap, design, the profile and catalog formats, and
[decision records](docs/decisions/README.md).

## Development
    pip install -e '.[dev]' && pytest && ruff check . && ruff format --check . && mypy

`tests/e2e/run.sh` installs packages; use a disposable VM. See [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md).

## License
[MIT](LICENSE) © 2026 Santiago Efrain Mogliazza Pereira. Third-party software keeps its own terms:
see [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
