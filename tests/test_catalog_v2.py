"""Catalog formats 2 and 3 (docs/decisions/0028, 0031); format 1 and 2 files keep loading."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from workstation_manager.catalog import BUNDLED, catalog_schema, load_catalog
from workstation_manager.errors import WorkstationError

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "schemas" / "catalog-v3.schema.json"
REGENERATE = (
    'python -c "import json, pathlib; from workstation_manager.catalog import catalog_schema; '
    "pathlib.Path('schemas/catalog-v3.schema.json').write_text(json.dumps(catalog_schema(), indent=2, "
    "sort_keys=True) + '\\n')\""
)

# Archive entries that predate catalog format 2 and rely on the Debian copyright file. New entries must declare a
# license (owner decision for the 0.2.0 plan): do not add ids here.
UNLICENSED_LEGACY = {
    "git", "curl", "wget", "jq", "tree", "htop", "unzip", "zip", "rsync", "tmux", "ripgrep", "fd-find", "flatpak",
    "build-essential", "cmake", "gdb", "vim", "neovim", "python3", "python3-venv", "python3-pip", "pipx", "nodejs",
    "npm", "default-jdk", "php-cli", "composer", "golang", "rustc", "sqlite3", "postgresql", "mariadb-server",
    "mysql-server", "docker", "docker-compose", "ffmpeg", "vlc", "gimp", "inkscape", "blender", "audacity", "ardour",
    "obs-studio", "kicad", "arduino", "openocd", "gcc-arm-none-eabi", "minicom",
}  # fmt: skip

APT = (
    "{method: apt, package: %s, source: ubuntu-archive, privileges: root, removal: keeps-configuration, "
    "verification: dpkg-status}"
)
FLATPAK = (
    "{method: flatpak, package: %s, source: flathub, privileges: user, removal: keeps-runtimes-and-data, "
    "verification: flatpak-list}"
)
CROSS_FIELD = {"license is required", "privileges: root"}  # rules the loader enforces and JSON Schema cannot


def entry(cid: str, install: str, extra: str = "") -> str:
    return (
        f"- id: {cid}\n  name: {cid}\n  category: tools\n"
        f"  platforms: [{{distribution: ubuntu, releases: ['26.04']}}]\n  install: [{install}]\n{extra}"
    )


def custom(tmp_path: Path, text: str) -> Path:
    directory = tmp_path / "catalog"
    directory.mkdir(exist_ok=True)
    (directory / "custom.yaml").write_text(text)
    return directory


def test_published_schema_is_generated_from_the_models():
    assert json.loads(PUBLISHED.read_text()) == catalog_schema(), f"regenerate it with: {REGENERATE}"


def test_bundled_catalog_is_format_3_and_matches_the_schema():
    data = yaml.safe_load(BUNDLED.read_text())
    assert data["schema_version"] == 3
    jsonschema.Draft202012Validator.check_schema(catalog_schema())
    jsonschema.validate(data, catalog_schema())


def test_new_bundled_entries_declare_a_license():
    catalog = load_catalog()
    unlicensed = {c.id for c in catalog.components.values() if c.license is None}
    assert unlicensed <= UNLICENSED_LEGACY, f"declare a license for: {sorted(unlicensed - UNLICENSED_LEGACY)}"
    for c in catalog.components.values():
        if c.license is None:
            assert c.license_text().startswith("see /usr/share/doc/") and not c.proprietary


def test_proprietary_entries_are_marked():
    catalog = load_catalog()
    # As Flathub declares them (appstream metadata, checked 2026-12-18).
    assert {c.id for c in catalog.components.values() if c.proprietary} == {"vscode", "postman", "bruno"}


def test_format_1_custom_catalog_still_loads(tmp_path):
    text = "schema_version: 1\ncomponents:\n" + entry("mytool", "{method: apt, package: mytool}")
    text += entry("myapp", "{method: flatpak, package: org.example.MyApp}")
    catalog = load_catalog([custom(tmp_path, text)])
    tool, app = catalog.components["mytool"], catalog.components["myapp"]
    assert tool.install[0].source == "ubuntu-archive" and tool.install[0].privileges == "root"
    assert app.install[0].removal == "keeps-runtimes-and-data" and app.license == "unknown"
    assert catalog.sources["mytool"].endswith("custom.yaml")


def test_format_2_custom_catalog_loads(tmp_path):
    text = "schema_version: 2\ncomponents:\n" + entry("myapp", FLATPAK % "org.example.MyApp", "  license: MIT\n")
    assert load_catalog([custom(tmp_path, text)]).components["myapp"].license == "MIT"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (entry("myapp", FLATPAK % "org.example.MyApp"), "license is required"),
        (entry("mytool", APT % "mytool", "  proprietary: true\n"), "license is required"),
        (entry("mytool", (APT % "mytool").replace("privileges: root", "privileges: user")), "privileges: root"),
        (entry("mytool", "{method: apt, package: mytool}"), "source"),
        (entry("mytool", APT % "mytool", "  homepage: http://example.com\n"), "homepage"),
        (entry("mytool", APT % "mytool", "  run: rm -rf /\n"), "run"),
    ],
)
def test_invalid_format_2_entries_are_rejected(tmp_path, body, message):
    with pytest.raises(WorkstationError, match=message) as caught:
        load_catalog([custom(tmp_path, "schema_version: 2\ncomponents:\n" + body)])
    assert caught.value.code == "catalog_invalid"
    if message not in CROSS_FIELD:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(yaml.safe_load("schema_version: 2\ncomponents:\n" + body), catalog_schema())


def test_format_1_files_cannot_use_format_2_fields(tmp_path):
    body = entry("mytool", APT % "mytool")
    with pytest.raises(WorkstationError, match="catalog_invalid|Extra inputs"):
        load_catalog([custom(tmp_path, "schema_version: 1\ncomponents:\n" + body)])


def test_unknown_catalog_version_is_rejected(tmp_path):
    with pytest.raises(WorkstationError) as caught:
        load_catalog([custom(tmp_path, "schema_version: 4\ncomponents: []\n")])
    assert caught.value.code == "catalog_invalid"
