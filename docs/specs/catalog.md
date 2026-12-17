# Catalog specification

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise

The catalog is the only source of package names and install behaviour. Profiles refer to it by id.

```yaml
schema_version: 1
components:
  - id: git
    name: Git
    category: utilities
    platforms: [{distribution: ubuntu, releases: ["26.04"]}]
    install: [{method: apt, package: git}]
    dependencies: []          # component ids
    conflicts: []
stacks:
  - {id: cli-essentials, version: 1, name: CLI essentials, required: [git], recommended: [jq], optional: [htop]}
```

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
- Component parameters are not supported in v1.
- Loads the bundled `data/catalog.yaml` and local directories only.
