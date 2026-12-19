# Example catalog source

A catalog repository needs only YAML files in one folder (here `catalog/`). Users add it pinned to a commit:

```bash
workstation source add example https://github.com/smogliazza/actio-workstation-manager \
  --path examples/catalog-source/catalog --commit <full commit id>
```

`figlet` installs from the Ubuntu archive and therefore needs `--allow-root`; `flatseal` (a Flatpak, experimental)
does not. See [the guide](../../docs/guides/catalog-sources.md).
