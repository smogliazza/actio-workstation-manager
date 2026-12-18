# Third-party software and notices

Workstation Manager is licensed under the [MIT License](../LICENSE). That license covers this repository only;
third-party software keeps its own terms. Checked 2026-12-17 from installed package metadata.

## Runtime dependencies (installed with the package)

| Package | License | Notes |
|---|---|---|
| pydantic, pydantic-core | MIT | |
| PyYAML | MIT | |
| annotated-types | MIT | pulled in by pydantic |
| typing-inspection | MIT | pulled in by pydantic |
| typing-extensions | PSF-2.0 | pulled in by pydantic |

Nothing from these packages is copied into this repository; they are installed separately.

## Development-only dependencies (not distributed)

pytest (MIT), ruff (MIT), mypy (MIT), jsonschema (MIT), types-PyYAML (Apache-2.0), build (MIT).

## Bundled assets

None. The web page (`src/workstation_manager/data/gui.html`) uses no external fonts, icons, images, scripts or
stylesheets. There are no bundled binaries.

## Software the catalog can install

The catalog (`src/workstation_manager/data/catalog.yaml`) contains **references** (package names and Flatpak ids), not
the software itself. Installed software comes from the user's configured APT sources or from Flathub, under its own
license, which the user accepts by installing it. Some entries are proprietary or unofficial builds, for example:

- `postman` (`com.getpostman.Postman`): proprietary.
- `vscode` (`com.visualstudio.code`): Microsoft's proprietary build, packaged on Flathub by the community, not by Microsoft.

Per-entry license and provenance fields are planned for catalog schema v2 (0.2.0). Until then, contributors must not
add recipes or assets copied from other projects without checking their license.
