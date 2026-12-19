"""Versioned state database (docs/decisions/0026) and per-operation history."""

from __future__ import annotations

import sqlite3
import stat
from pathlib import Path

import pytest

from workstation_manager import store as store_module
from workstation_manager.errors import WorkstationError
from workstation_manager.store import SCHEMA_VERSION, Store

FIXTURE = Path(__file__).parent / "fixtures" / "state-0.1.1.sql"


def user_version(path: Path) -> int:
    db = sqlite3.connect(path)
    try:
        return int(db.execute("PRAGMA user_version").fetchone()[0])
    finally:
        db.close()


def old_home(tmp_path: Path) -> Path:
    """A data directory holding the database 0.1.1 wrote (tests/fixtures/state-0.1.1.sql)."""
    home = tmp_path / "home"
    home.mkdir()
    db = sqlite3.connect(home / "state.db")
    db.executescript(FIXTURE.read_text())
    db.close()
    return home


def test_new_database_is_current_without_backup(tmp_path):
    s = Store(tmp_path / "home")
    assert user_version(s.path) == SCHEMA_VERSION
    assert not list(s.home.glob("state.db.bak-*"))
    assert s.history() == []


def test_0_1_1_database_is_migrated_and_keeps_its_data(tmp_path):
    home = old_home(tmp_path)
    s = Store(home)
    assert user_version(s.path) == SCHEMA_VERSION
    assert s.profile_names() == ["demo"] and "ripgrep" in (s.profile("demo") or "")
    owners = {k: v["ownership"] for k, v in s.managed().items()}
    assert owners == {("apt", "ripgrep"): "installed_by_us", ("apt", "jq"): "preexisting"}
    assert s.plan("b13ef7f116c0") == ("demo", {"profile": "demo", "operations": []})
    runs = s.history()
    assert [(r["action"], r["detail"], r["outcome"], r["operations"]) for r in runs] == [
        ("remove", "fd-find", "success", []),
        ("apply", "b13ef7f116c0", "success", []),
    ]
    assert s.settings() == []  # migration 2 (0.3.0) adds settings ownership
    backup = home / "state.db.bak-v0"
    assert user_version(backup) == 0 and stat.S_IMODE(backup.stat().st_mode) == 0o600
    db = sqlite3.connect(backup)
    assert db.execute("SELECT count(*) FROM managed").fetchone()[0] == 2
    db.close()
    assert not list(home.glob("*.partial"))


def test_opening_a_current_database_changes_nothing(tmp_path):
    home = old_home(tmp_path)
    Store(home)
    (home / "state.db.bak-v0").unlink()
    Store(home)
    assert not list(home.glob("state.db.bak-*"))


def test_newer_database_is_refused_untouched(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    db = sqlite3.connect(home / "state.db")
    db.executescript("CREATE TABLE future(x); PRAGMA user_version = 99;")
    db.close()
    before = (home / "state.db").read_bytes()
    with pytest.raises(WorkstationError, match="newer Workstation Manager") as caught:
        Store(home)
    assert caught.value.code == "store_too_new" and caught.value.exit_code == 1
    assert (home / "state.db").read_bytes() == before
    assert not list(home.glob("state.db.bak-*"))


def test_failed_migration_rolls_back_and_keeps_the_backup(tmp_path, monkeypatch):
    def broken(db: sqlite3.Connection) -> None:
        db.execute("CREATE TABLE half_done(x)")
        raise sqlite3.OperationalError("simulated failure")

    monkeypatch.setattr(store_module, "MIGRATIONS", [broken])
    monkeypatch.setattr(store_module, "SCHEMA_VERSION", 1)
    home = old_home(tmp_path)
    with pytest.raises(WorkstationError, match="simulated failure") as caught:
        Store(home)
    assert caught.value.code == "store_migration_failed"
    assert user_version(home / "state.db") == 0
    db = sqlite3.connect(home / "state.db")
    assert not db.execute("SELECT name FROM sqlite_master WHERE name='half_done'").fetchall()
    db.close()
    assert (home / "state.db.bak-v0").exists()


def test_operations_are_grouped_under_their_run(tmp_path):
    s = Store(tmp_path / "home")
    first = s.start_run("apply", "aaa")
    s.record_operation(first, "git", "apt", "git", "install", "", "1.0-1", "success")
    s.finish_run(first, "success")
    second = s.start_run("remove", "git")
    s.record_operation(second, "git", "apt", "git", "remove", "1.0-1", "", "success")
    interrupted = s.start_run("apply", "bbb")
    runs = s.history()
    assert [r["run"] for r in runs] == [interrupted, second, first]
    assert runs[0]["outcome"] == "running" and runs[0]["operations"] == []
    assert runs[1]["operations"][0]["version_before"] == "1.0-1"
    assert runs[2]["operations"] == [
        {
            "component": "git",
            "method": "apt",
            "package": "git",
            "action": "install",
            "version_before": "",
            "version_after": "1.0-1",
            "outcome": "success",
        }
    ]
    assert len(s.history(limit=1)) == 1


def test_apply_and_remove_record_each_operation(service, system):
    system.installed["curl"] = "0.9-1"
    service.create_profile("p", [], ["git", "curl"])
    service.apply(service.build_plan("p").plan_id)
    service.remove("git")
    remove, apply = service.store.history()
    assert (apply["action"], apply["outcome"]) == ("apply", "success")
    assert [
        (o["action"], o["package"], o["version_before"], o["version_after"], o["outcome"]) for o in apply["operations"]
    ] == [
        ("adopt", "curl", "0.9-1", "0.9-1", "success"),
        ("install", "git", "", "1.0-1", "success"),
    ]
    assert [(o["action"], o["version_before"], o["version_after"], o["outcome"]) for o in remove["operations"]] == [
        ("remove", "1.0-1", "", "success")
    ]
    service.apply(service.build_plan("p").plan_id)  # git again; curl was adopted before, so no new adopt
    assert [(o["action"], o["package"]) for o in service.store.history()[0]["operations"]] == [("install", "git")]


def test_failed_apply_records_failed_operations(service, system):
    service.create_profile("p", [], ["git"])
    plan = service.build_plan("p")
    system.fail = True
    with pytest.raises(WorkstationError):
        service.apply(plan.plan_id)
    run = service.store.history()[0]
    assert run["outcome"] == "failed"
    assert [(o["package"], o["outcome"]) for o in run["operations"]] == [("git", "failed")]


def test_failed_remove_records_the_failure(service, system):
    service.create_profile("p", [], ["git"])
    service.apply(service.build_plan("p").plan_id)
    system.fail = True
    with pytest.raises(WorkstationError, match="could not remove git"):
        service.remove("git")
    run = service.store.history()[0]
    assert run["outcome"] == "failed"
    assert [(o["action"], o["version_after"], o["outcome"]) for o in run["operations"]] == [
        ("remove", "1.0-1", "failed")
    ]
    assert ("apt", "git") in service.store.managed()


def test_0_2_0_database_gains_settings_and_keeps_its_data(tmp_path):
    """A database at version 1 (written by 0.2.0) is backed up and migrated to the settings layout."""
    home = old_home(tmp_path)
    Store(home)  # brings it to the current version
    db = sqlite3.connect(home / "state.db")
    db.executescript(
        "DROP TABLE settings; DROP TABLE catalog_sources; ALTER TABLE history DROP COLUMN log; PRAGMA user_version = 1;"
    )  # 0.2.0
    db.close()
    s = Store(home)
    assert user_version(s.path) == SCHEMA_VERSION and s.settings() == []
    assert s.profile_names() == ["demo"]
    assert user_version(home / "state.db.bak-v1") == 1
    s.record_setting("git-config", "init.defaultBranch", "git", "set_by_us", "h", "master", True, "public")
    assert s.settings() == [("git-config", "init.defaultBranch", "git", "set_by_us", "h", "master", 1, "public")]


def test_0_3_0_database_gains_run_logs_and_keeps_its_history(tmp_path):
    """A database at version 2 (written by 0.3.0) gets the log column; earlier runs have no log."""
    home = old_home(tmp_path)
    s = Store(home)
    old_run = s.log("apply", "abc", "success")
    db = sqlite3.connect(home / "state.db")
    db.executescript(
        "DROP TABLE catalog_sources; ALTER TABLE history DROP COLUMN log; PRAGMA user_version = 2;"
    )  # 0.3.0
    db.close()
    s = Store(home)
    assert user_version(s.path) == SCHEMA_VERSION and user_version(home / "state.db.bak-v2") == 2
    assert s.run_log(old_run) is None and s.history(run=old_run)[0]["detail"] == "abc"
    new_run = s.start_run("remove", "jq")
    s.set_run_log(new_run, "20261219T000000+0000-remove-2.log")
    assert s.run_log(new_run) == "20261219T000000+0000-remove-2.log"


def test_0_4_0_database_gains_catalog_sources(tmp_path):
    home = old_home(tmp_path)
    Store(home)
    db = sqlite3.connect(home / "state.db")
    db.executescript("DROP TABLE catalog_sources; PRAGMA user_version = 3;")  # as 0.4.0 left it
    db.close()
    s = Store(home)
    assert user_version(s.path) == SCHEMA_VERSION == 4 and user_version(home / "state.db.bak-v3") == 3
    assert s.catalog_sources() == []
    s.save_catalog_source("community", "https://example.org/c.git", "a" * 40, "catalog", False, {"x.yaml": "b" * 64})
    s.save_catalog_source("community", "https://example.org/c.git", "c" * 40, "catalog", True, {"y.yaml": "d" * 64})
    (row,) = s.catalog_sources()
    assert (row["commit"], row["allow_root"], row["files"]) == ("c" * 40, True, {"y.yaml": "d" * 64})
    assert row["added"] <= row["updated"]
    s.forget_catalog_source("community")
    assert s.catalog_sources() == []


def test_a_readable_data_directory_is_made_private(tmp_path):
    from workstation_manager.store import Store

    home = tmp_path / "wm"
    home.mkdir(mode=0o755)
    home.chmod(0o755)
    (home / "state.db").touch()
    (home / "state.db").chmod(0o644)
    Store(home)
    assert home.stat().st_mode & 0o777 == 0o700
    assert (home / "state.db").stat().st_mode & 0o777 == 0o600
