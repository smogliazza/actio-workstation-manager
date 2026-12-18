# Catalog specification

Status: format 1 implemented in 0.1.0, format 2 in 0.2.0, unless [current status](../project/current-status.md) says otherwise

The catalog is the only source of package names and install behaviour. Profiles refer to it by id.

```yaml
schema_version: 2
components:
  - id: git
    name: Git
    category: utilities
    platforms: [{distribution: ubuntu, releases: ["26.04"]}]
    install:
      - method: apt
        package: git
        source: ubuntu-archive        # where the software comes from: ubuntu-archive | flathub
        privileges: root              # root (through sudo; package scripts run as root) | user
        removal: keeps-configuration  # what `remove` leaves: keeps-configuration | keeps-runtimes-and-data
        verification: dpkg-status     # how an install is confirmed: dpkg-status | flatpak-list
    dependencies: []          # component ids
    conflicts: []
    # license: MIT            # SPDX expression or LicenseRef-proprietary
    # proprietary: false
    # homepage: https://...
stacks:
  - {id: cli-essentials, version: 1, name: CLI essentials, required: [git], recommended: [jq], optional: [htop]}
```

Format 2 is described by [`schemas/catalog-v2.schema.json`](../../schemas/catalog-v2.schema.json), generated from the
models and checked by the tests. Format 1 files (no `source`, `privileges`, `removal`, `verification`, `license`)
still load: the method's values are filled in, and Flatpak entries get `license: unknown`
([0028](../decisions/0028-catalog-schema-v2-provenance.md)).

## Rules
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
  keeps-configuration, dpkg-status; flatpak: flathub, user, keeps-runtimes-and-data, flatpak-list).
- `license` is required for proprietary entries (`proprietary: true`) and Flatpak entries, and for every new bundled
  entry. Archive entries that predate format 2 may omit it; `workstation catalog <id>` then points to the package's
  Debian copyright file.
- Component parameters are not supported yet.
- Loads the bundled `data/catalog.yaml` and local directories only.
