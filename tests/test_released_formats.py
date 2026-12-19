"""What every released version wrote, opened by this one (0.8.0 release candidate).

tests/fixtures/released/<version>/ was produced by the code of that version itself (make.sh, on WSL with Ubuntu
24.04, hence the 24.04 target): its database, dumped to SQL, and the profiles it exported. A new release adds a
line to make.sh and regenerates; these tests then cover it automatically.
"""

from __future__ import annotations

import sqlite3
import stat
from pathlib import Path

import pytest
from conftest import UBUNTU

from workstation_manager import document as doc
from workstation_manager.service import Service
from workstation_manager.store import SCHEMA_VERSION

RELEASED = Path(__file__).parent / "fixtures" / "released"
VERSIONS = sorted((p.name for p in RELEASED.iterdir() if p.is_dir()), key=lambda v: tuple(map(int, v.split("."))))
WITH_SETTINGS = [v for v in VERSIONS if (RELEASED / v / "config.yaml").exists()]
DEV = ["python3-venv"]


def test_every_release_has_fixtures():
    assert VERSIONS[:6] == ["0.1.1", "0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.6.0"]


def opened(version: str, tmp_path: Path, system) -> Service:
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    db = sqlite3.connect(home / "state.db")
    db.executescript((RELEASED / version / "state.sql").read_text())
    db.close()
    service = Service(home, system, UBUNTU)
    service.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return service


def version_of(path: Path) -> int:
    db = sqlite3.connect(path)
    try:
        return int(db.execute("PRAGMA user_version").fetchone()[0])
    finally:
        db.close()


@pytest.mark.parametrize("version", VERSIONS)
def test_state_of_every_release_opens_and_keeps_its_profiles(version, tmp_path, system):
    written = int((RELEASED / version / "state.sql").read_text().split("=")[1].split(";")[0])
    service = opened(version, tmp_path, system)
    assert version_of(service.store.path) == SCHEMA_VERSION
    backups = list(service.store.home.glob("state.db.bak-*"))
    if written < SCHEMA_VERSION:
        assert [b.name for b in backups] == [f"state.db.bak-v{written}"]
        assert stat.S_IMODE(backups[0].stat().st_mode) == 0o600
    else:
        assert backups == []
    expected = ["config", "dev"] if version in WITH_SETTINGS else ["dev"]
    assert service.store.profile_names() == expected
    dev = service.export_document("dev", resolution=False)
    assert [c.id for c in dev.components] == DEV and [s.id for s in dev.stacks] == ["cli-essentials"]
    if version in WITH_SETTINGS:
        config = service.export_document("config", resolution=False)
        parameters = {c.id: c.parameters for c in config.components}
        assert parameters["git"] == {"default_branch": "trunk", "aliases": {"st": "status --short"}}
        assert parameters["zsh"] == {"login_shell": True}
    # Still usable: a plan is computed (blocked here only because the profiles target 24.04).
    system.available.update({"python3": "3.14.0-1", "python3-venv": "3.14.0-1"})
    plan = service.build_plan("dev")
    assert {f.code for f in plan.findings if f.severity == "error"} <= {"platform_incompatible"}


@pytest.mark.parametrize("version", VERSIONS)
def test_exports_of_every_release_import_with_the_same_intent(version, service):
    for path in [p for p in (RELEASED / version / "dev.yaml", RELEASED / version / "config.yaml") if p.exists()]:
        old = doc.parse_profile(path.read_bytes())
        assert old.schema_version == doc.SCHEMA_VERSION  # migrated in memory, the file untouched
        name = service.save_profile(old, replace=True)
        again = service.export_document(name, resolution=False)
        assert service.compare(old, again) == [], path
        reparsed = doc.parse_profile(doc.dump_profile(again).encode())
        assert service.compare(again, reparsed) == [], path


@pytest.mark.parametrize("version", VERSIONS)
def test_catalog_of_every_release_still_loads(version, tmp_path):
    from workstation_manager.catalog import _parse_catalog, load_catalog

    raw = (RELEASED / version / "catalog.yaml").read_bytes()
    old = _parse_catalog(raw)
    current = load_catalog()
    assert {c.id for c in old.components} <= set(current.components)
    # As a custom catalog in its own format: rename each component so it does not shadow the bundled one.
    import yaml

    data = yaml.safe_load(raw)
    data["components"] = [
        {**c, "id": f"{c['id']}-old", "install": [{**i, "package": f"{i['package']}-old"} for i in c["install"]]}
        if "install" in c
        else {**c, "id": f"{c['id']}-old", "package": f"{c['package']}-old"}
        for c in data["components"]
        if c["id"] == "jq"
    ]
    data["stacks"] = []
    folder = tmp_path / "custom"
    folder.mkdir()
    (folder / "old.yaml").write_text(yaml.safe_dump(data))
    assert "jq-old" in load_catalog([folder]).components
