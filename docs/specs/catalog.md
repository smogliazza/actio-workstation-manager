# Catalog specification

Status: format 1 implemented in 0.1.0, format 2 in 0.2.0, format 3 in 0.3.0, remote sources in 0.5.0, unless [current status](../project/current-status.md) says otherwise

The catalog is the only source of package names and install behaviour. Profiles refer to it by id.

```yaml
schema_version: 3
components:
  - id: git
    name: Git
    category: utilities
    platforms: [{distribution: ubuntu, releases: ["26.04"]}]
    install:
      - method: apt
        package: git
        source: ubuntu-archive        # where the software comes from: ubuntu-archive | flathub | upstream-via-mise
        privileges: root              # root (through sudo; package scripts run as root) | user
        removal: keeps-configuration  # what `remove` leaves: keeps-configuration | keeps-runtimes-and-data
                                      #   | removes-runtime
        verification: dpkg-status     # how an install is confirmed: dpkg-status | flatpak-list | mise-list
    dependencies: []          # component ids
    conflicts: []
    # license: MIT            # SPDX expression or LicenseRef-proprietary
    # proprietary: false
    # homepage: https://...
    configuration:            # format 3, optional (decision 0031)
      module: git-config      # code that applies the values: git-config | login-shell | default-editor | docker-access
      parameters:
        - name: default_branch
          type: string        # string | boolean | string-map
          scope: user         # user | system; must match the module
          sensitivity: public # public | personal | secret; at least the module's
          description: Name of the first branch in new repositories
          default: main       # suggestion for editors; only values a profile sets are applied
          # values: [main, trunk]   # optional allowed values, strings only
stacks:
  - {id: cli-essentials, version: 1, name: CLI essentials, required: [git], recommended: [jq], optional: [htop]}
```

Format 3 is described by [`schemas/catalog-v3.schema.json`](../../schemas/catalog-v3.schema.json), generated from the
models and checked by the tests. It adds `configuration` to format 2, which still loads (without `configuration`);
[`catalog-v2.schema.json`](../../schemas/catalog-v2.schema.json) is kept unchanged for reference. Format 1 files (no `source`, `privileges`, `removal`, `verification`, `license`)
still load: the method's values are filled in, and Flatpak entries get `license: unknown`
([0028](../decisions/0028-catalog-schema-v2-provenance.md)).

## Rules
- Load order: the bundled catalog, local catalog folders (`~/.local/share/workstation-manager/catalog/`, then
  `--catalog`), then remote sources by name ([guide](../guides/catalog-sources.md)). A problem in a local file stops
  loading; a remote source with a problem is left out and reported (`catalog_source_invalid`).
- ids: `^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$`, unique across loaded catalogs; duplicates are an error.
- A `(method, package)` pair belongs to exactly one component across all loaded catalogs, because ownership is
  recorded per package. A custom catalog therefore cannot redefine a bundled package (for example to list another
  release); that needs a change to the bundled catalog.
- APT package names: `^[a-z0-9][a-z0-9+.-]+$` and must not end in `-`, because `apt-get install name-` removes the package.
- A release is listed only after it has been tested.
- No script, command or hook fields. No third-party repository definitions in the MVP.
- Dependencies declare component relationships; APT resolves package-level dependencies.
- Flatpak packages are application ids. Flatpak is experimental ([0022](../decisions/0022-flatpak-experimental.md)).
- `source`, `privileges`, `removal` and `verification` must match the install method (apt: ubuntu-archive, root,
  keeps-configuration, dpkg-status; flatpak: flathub, user, keeps-runtimes-and-data, flatpak-list; mise:
  upstream-via-mise, user, removes-runtime, mise-list).
- mise entries (format 3, experimental, [0034](../decisions/0034-mise-adapter.md)) name a tool of mise's registry
  (`^[a-z][a-z0-9-]{0,30}$`, for example `node`). A component may list a mise install after its APT one; profiles
  choose it with `method: mise`. The bundled catalog offers mise for `nodejs` (node), `python3` (python) and
  `golang` (go), and the `mise` program itself as an APT component (`mise`), which is unavailable if the archive
  does not carry it.
- `license` is required for proprietary entries (`proprietary: true`) and Flatpak entries, and for every new bundled
  entry. Archive entries that predate format 2 may omit it; `workstation catalog <id>` then points to the package's
  Debian copyright file.
- A remote source added without `--allow-root` may not have its APT installs or `login-shell` settings planned
  (decision 0041). `workstation check-catalog` lists which components need the grant.
- `configuration` names a module written in Python. A module accepts a fixed set of parameters with a type, a scope,
  a minimum sensitivity and a value format (configuration.py); a declaration must match it. A catalog cannot add a
  module, a parameter, a command, a file or a configuration key. Value formats are named in code, never regular
  expressions from the catalog. Git alias values that start with `!` (shell commands) are rejected.

| Module | Parameters |
|---|---|
| `git-config` | `user_name` (personal), `user_email` (personal, e-mail), `default_branch` (Git branch name), `aliases` (map of alias name to Git command) |
| `login-shell` | `login_shell` (boolean, system scope; at most one component of a profile may set it to true) |
| `default-editor` | `default_editor` (boolean, user scope; at most one per profile): Git `core.editor` and the `SELECTED_EDITOR` line of `~/.selected_editor` (0.6.0, decision 0046). The component must install `vim`, `neovim` or `nano` |
| `docker-access` | `docker_group` (boolean, system scope): the user's membership of the `docker` group, which is equivalent to root; applies at the next login (1.1, decision 0051). The component must install `docker.io`; a root module, so community catalogs need the root grant |

Modules as built (0.3.0-c): `git-config` runs `git config --global --get / --replace-all / --unset-all KEY [VALUE]`
for `user.name`, `user.email`, `init.defaultBranch` and `alias.NAME`; `login-shell` reads the user's entry with
`getent passwd`, and sets the shell with `sudo -- /usr/sbin/usermod --shell PATH USER`, only if PATH is listed in
`/etc/shells`. The path comes from code by APT package (bash, zsh, fish), so a `login-shell` component must install
one of those. The bundled catalog declares parameters for `git`, `zsh` and `fish`.
- Loads the bundled `data/catalog.yaml` and local directories only.
