# Catalog sources: using and publishing community catalogs

Status: implemented in 0.5.0 (decisions [0040](../decisions/0040-remote-catalog-sources-pinned-git.md),
[0041](../decisions/0041-catalog-trust-shadowing-and-root.md), [0042](../decisions/0042-catalog-validation-command.md))

A catalog source is a Git repository with catalog files, added by you and pinned to one commit. Catalogs contain no
commands: components name packages from the Ubuntu archive, Flathub or mise's registry, and settings that built-in
modules apply. What a source can do is choose which of those you are offered, under which name.

## Using a source

```bash
workstation source add NAME URL --commit FULL_COMMIT_ID [--path catalog] [--allow-root]
workstation source list
workstation source update NAME --commit OTHER_COMMIT_ID [--allow-root | --revoke-root]
workstation source remove NAME
```

- **URL**: `https://host/path` (no user name or password in it) or an absolute path to a local repository or mirror.
- **Commit**: the full 40-character id. Branches and tags are refused, and nothing updates by itself. Look at the
  repository at that commit before adding it.
- **Path**: the folder with the `*.yaml` files, directly inside it (default `catalog`).
- Adding or updating lists the components, what changes (update), and what would run as root, then asks.

### What is checked
- Git runs only while adding or updating, without your Git configuration, without hooks, over https or local paths
  only. Nothing is checked out: the files are read from the commit.
- At most 50 files of 256 KiB, catalog format 3 rules ([catalog spec](../specs/catalog.md)), and no clash with
  anything already loaded: a source cannot redefine a component, stack or package of the bundled catalog, your local
  catalogs or a source added earlier (sources load by name).
- The files are copied into the state folder with their SHA-256 recorded in the database. Every start checks them; a
  changed, missing or extra file disables the source with a `catalog_source_invalid` warning (`source list`,
  `doctor`, the GUI catalog). Re-add or update the source to repair it.
- Loading needs no network: plans work offline.

### Root
Without `--allow-root`, plans refuse any component of that source that installs an APT package or changes the login
shell (`catalog_not_trusted_for_root`), and apply checks again. Flatpak and mise installs and Git settings run as
you and are allowed. Dependencies on bundled components are allowed: those are trusted on their own.

`--allow-root` means trusting the author's choice of archive packages under these names. Every plan still lists each
package, and says which catalog source it comes from, before you apply it.

Changing the grant or the commit invalidates saved plans; plan again.

## Publishing a catalog
1. Create a repository with a `catalog/` folder (another folder works; users pass `--path`). See
   [`examples/catalog-source/`](../../examples/catalog-source/).
2. Write format 3 components and stacks ([catalog spec](../specs/catalog.md)). Use ids that will not clash with the
   bundled catalog; a prefix helps (`acme-tool`). List a release only after testing on it. Give every entry a
   `license`.
3. Validate, locally and in CI:
   ```bash
   workstation check-catalog catalog/
   workstation --json check-catalog catalog/   # for scripts: ok, problems, components, stacks, root
   ```
   It exits 0 when the files load after the bundled catalog, 2 otherwise, and lists what needs `--allow-root`. It
   does not know your users' other sources, so prefixed ids are still the best protection against clashes.
4. Tell users the URL, the folder and the commit to pin. Publish new commits for changes; users move with
   `source update`, which shows them what changed.
