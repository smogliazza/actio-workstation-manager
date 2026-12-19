"""Local state in SQLite. This layout is internal and independent of the profile format."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .errors import EXIT_EXECUTION, WorkstationError

# Each migration takes the database from version N-1 to N (PRAGMA user_version) inside one transaction.
# Append new steps; never edit a released one (docs/decisions/0026). A step may migrate stored profiles through
# the profile migration framework (docs/decisions/0027) when the profile format changes.
_BASELINE = """
CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY, document TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS managed(component TEXT, method TEXT, package TEXT, ownership TEXT, version TEXT,
  updated TEXT, PRIMARY KEY(method, package));
CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, profile TEXT NOT NULL, body TEXT NOT NULL, created TEXT);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT, outcome TEXT);
"""

_OPERATIONS = """
CREATE TABLE operations(id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES history(id), component TEXT NOT NULL,
  method TEXT NOT NULL, package TEXT NOT NULL, action TEXT NOT NULL, version_before TEXT NOT NULL,
  version_after TEXT NOT NULL, outcome TEXT NOT NULL);
CREATE INDEX operations_run ON operations(run);
"""


def _migration_1(db: sqlite3.Connection) -> None:
    """0.1.x layout (user_version 0, or a new empty file) plus per-operation history."""
    for statement in (_BASELINE + _OPERATIONS).split(";"):
        if statement.strip():
            db.execute(statement)


def _migration_2(db: sqlite3.Connection) -> None:
    """0.3.0: ownership of settings (decision 0032). Values themselves are not stored, only a fingerprint; the
    previous value is kept for restore, except for secret settings."""
    db.execute(
        "CREATE TABLE settings(module TEXT NOT NULL, key TEXT NOT NULL, component TEXT NOT NULL, "
        "ownership TEXT NOT NULL, value_hash TEXT NOT NULL, previous TEXT, previous_known INTEGER NOT NULL, "
        "sensitivity TEXT NOT NULL, updated TEXT NOT NULL, PRIMARY KEY(module, key))"
    )


def _migration_3(db: sqlite3.Connection) -> None:
    """0.4.0: the log file of each run (its name in the logs folder), so the GUI can show a run's log (0039)."""
    db.execute("ALTER TABLE history ADD COLUMN log TEXT")


def _migration_4(db: sqlite3.Connection) -> None:
    """0.5.0: remote catalog sources (decision 0040): the pinned commit, the root grant, and the SHA-256 of each
    catalog file as copied into the state folder."""
    db.execute(
        "CREATE TABLE catalog_sources(name TEXT PRIMARY KEY, url TEXT NOT NULL, commit_id TEXT NOT NULL, "
        "path TEXT NOT NULL, allow_root INTEGER NOT NULL, files TEXT NOT NULL, added TEXT NOT NULL, "
        "updated TEXT NOT NULL)"
    )


MIGRATIONS: list[Callable[[sqlite3.Connection], None]] = [_migration_1, _migration_2, _migration_3, _migration_4]
SCHEMA_VERSION = len(MIGRATIONS)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def default_home() -> Path:
    if override := os.environ.get("WORKSTATION_HOME"):
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "workstation-manager"


def _private(path: Path) -> None:
    """Profiles and history hold personal values: a data directory or database left readable by others (an older
    version, a copy, a umask) is made private again. Only paths the user owns, never through a symbolic link."""
    status = path.lstat()
    if status.st_uid == os.getuid() and not path.is_symlink() and status.st_mode & 0o077:
        path.chmod(status.st_mode & 0o700)


class Store:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.path = home / "state.db"
        try:
            home.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.close(os.open(self.path, os.O_CREAT, 0o600))
            for path in (home, self.path):
                _private(path)
            self._migrate()
        except (OSError, sqlite3.Error) as exc:
            raise WorkstationError(
                "store_unavailable",
                f"cannot use the data directory {home}: {exc}. Check its permissions or set WORKSTATION_HOME.",
                EXIT_EXECUTION,
            ) from exc

    def _migrate(self) -> None:
        db = sqlite3.connect(self.path, isolation_level=None)
        version = 0
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise WorkstationError(
                    "store_too_new",
                    f"{self.path} was written by a newer Workstation Manager (database version {version}, this "
                    f"version supports {SCHEMA_VERSION}). Nothing was changed. Upgrade Workstation Manager, or "
                    "restore a backup (state.db.bak-v*) made before the upgrade.",
                    EXIT_EXECUTION,
                )
            if version == SCHEMA_VERSION:
                return
            if db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
                self._backup(db, version)
            while version < SCHEMA_VERSION:
                db.execute("BEGIN IMMEDIATE")  # serializes concurrent starts; re-read the version under the lock
                try:
                    version = db.execute("PRAGMA user_version").fetchone()[0]
                    if version < SCHEMA_VERSION:
                        MIGRATIONS[version](db)
                        version += 1
                        db.execute(f"PRAGMA user_version = {version}")
                    db.execute("COMMIT")
                except BaseException:
                    db.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            raise WorkstationError(
                "store_migration_failed",
                f"cannot upgrade {self.path} from database version {version}: {exc}. The database was left at "
                f"version {version}; a copy made before the upgrade is in {self.home} (state.db.bak-v*).",
                EXIT_EXECUTION,
            ) from exc
        finally:
            db.close()

    def _backup(self, db: sqlite3.Connection, version: int) -> None:
        """Consistent copy of the database before migrating it, written atomically with mode 0600."""
        target = self.home / f"state.db.bak-v{version}"
        partial = target.with_name(target.name + ".partial")
        os.close(os.open(partial, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600))
        copy = sqlite3.connect(partial)
        try:
            db.backup(copy)
        finally:
            copy.close()
        os.replace(partial, target)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self._db() as db:
            return db.execute(sql, args).fetchall()

    def _write(self, sql: str, *args: Any) -> None:
        with self._db() as db:
            db.execute(sql, args)

    def version(self) -> int:
        """Database schema version (PRAGMA user_version)."""
        return int(self._rows("PRAGMA user_version")[0][0])

    def save_profile(self, name: str, document: str) -> None:
        self._write("INSERT OR REPLACE INTO profiles VALUES(?,?,?)", name, document, now())

    def profile(self, name: str) -> str | None:
        rows = self._rows("SELECT document FROM profiles WHERE name=?", name)
        return str(rows[0][0]) if rows else None

    def profile_names(self) -> list[str]:
        return [str(r[0]) for r in self._rows("SELECT name FROM profiles ORDER BY name")]

    def delete_profile(self, name: str) -> None:
        self._write("DELETE FROM profiles WHERE name=?", name)

    def catalog_sources(self) -> list[dict[str, Any]]:
        """Remote catalog sources by name; `files` maps each catalog file name to its SHA-256."""
        keys = ("name", "url", "commit", "path", "allow_root", "files", "added", "updated")
        rows = self._rows(
            "SELECT name, url, commit_id, path, allow_root, files, added, updated FROM catalog_sources ORDER BY name"
        )
        return [{**dict(zip(keys, r, strict=True)), "allow_root": bool(r[4]), "files": json.loads(r[5])} for r in rows]

    def save_catalog_source(
        self, name: str, url: str, commit: str, path: str, allow_root: bool, files: dict[str, str]
    ) -> None:
        stamp = now()
        self._write(
            "INSERT INTO catalog_sources(name, url, commit_id, path, allow_root, files, added, updated) "
            "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET url=excluded.url, commit_id=excluded.commit_id, "
            "path=excluded.path, allow_root=excluded.allow_root, files=excluded.files, updated=excluded.updated",
            name,
            url,
            commit,
            path,
            int(allow_root),
            json.dumps(files, sort_keys=True),
            stamp,
            stamp,
        )

    def forget_catalog_source(self, name: str) -> None:
        self._write("DELETE FROM catalog_sources WHERE name=?", name)

    def managed(self) -> dict[tuple[str, str], dict[str, str]]:
        rows = self._rows("SELECT component, method, package, ownership, version FROM managed")
        keys = ("component", "method", "package", "ownership", "version")
        return {(r[1], r[2]): dict(zip(keys, r, strict=True)) for r in rows}

    def record(self, component: str, method: str, package: str, ownership: str, version: str) -> None:
        old = self.managed().get((method, package))
        if old and old["ownership"] == "installed_by_us":
            ownership = "installed_by_us"
        self._write(
            "INSERT OR REPLACE INTO managed VALUES(?,?,?,?,?,?)", component, method, package, ownership, version, now()
        )

    def forget(self, method: str, package: str) -> None:
        self._write("DELETE FROM managed WHERE method=? AND package=?", method, package)

    def settings(self) -> list[tuple[Any, ...]]:
        """Rows (module, key, component, ownership, value_hash, previous, previous_known, sensitivity)."""
        return self._rows(
            "SELECT module, key, component, ownership, value_hash, previous, previous_known, sensitivity "
            "FROM settings ORDER BY module, key"
        )

    def record_setting(
        self,
        module: str,
        key: str,
        component: str,
        ownership: str,
        value_hash: str,
        previous: str | None,
        previous_known: bool,
        sensitivity: str,
    ) -> None:
        """Record a setting; once set by us it stays ours and keeps the first previous value, until forgotten."""
        old = [r for r in self.settings() if (r[0], r[1]) == (module, key)]
        if old and old[0][3] == "set_by_us":
            ownership, previous, previous_known = "set_by_us", old[0][5], bool(old[0][6])
        self._write(
            "INSERT OR REPLACE INTO settings VALUES(?,?,?,?,?,?,?,?,?)",
            module,
            key,
            component,
            ownership,
            value_hash,
            previous,
            int(previous_known),
            sensitivity,
            now(),
        )

    def forget_setting(self, module: str, key: str) -> None:
        self._write("DELETE FROM settings WHERE module=? AND key=?", module, key)

    def save_plan(self, plan_id: str, profile: str, body: dict[str, Any]) -> None:
        self._write("INSERT OR REPLACE INTO plans VALUES(?,?,?,?)", plan_id, profile, json.dumps(body), now())

    def plan(self, plan_id: str) -> tuple[str, dict[str, Any]] | None:
        rows = self._rows("SELECT profile, body FROM plans WHERE id=?", plan_id)
        return (str(rows[0][0]), json.loads(rows[0][1])) if rows else None

    def log(self, action: str, detail: str, outcome: str) -> int:
        """Record a run that has finished; returns its run id."""
        with self._db() as db:
            cursor = db.execute(
                "INSERT INTO history(at, action, detail, outcome) VALUES(?,?,?,?)", (now(), action, detail, outcome)
            )
            return int(cursor.lastrowid or 0)

    def start_run(self, action: str, detail: str) -> int:
        """Record a run as started; a run left "running" was interrupted before it could finish."""
        return self.log(action, detail, "running")

    def set_run_log(self, run: int, name: str) -> None:
        self._write("UPDATE history SET log=? WHERE id=?", name, run)

    def run_log(self, run: int) -> str | None:
        rows = self._rows("SELECT log FROM history WHERE id=?", run)
        return str(rows[0][0]) if rows and rows[0][0] else None

    def finish_run(self, run: int, outcome: str) -> None:
        self._write("UPDATE history SET outcome=? WHERE id=?", outcome, run)

    def record_operation(
        self, run: int, component: str, method: str, package: str, action: str, before: str, after: str, outcome: str
    ) -> None:
        self._write(
            "INSERT INTO operations(run, component, method, package, action, version_before, version_after, outcome)"
            " VALUES(?,?,?,?,?,?,?,?)",
            run,
            component,
            method,
            package,
            action,
            before,
            after,
            outcome,
        )

    def history(self, limit: int = 20, run: int | None = None) -> list[dict[str, Any]]:
        """Most recent runs first (or only `run`), each with its operations in the order they were recorded."""
        if run is None:
            runs = self._rows("SELECT id, at, action, detail, outcome FROM history ORDER BY id DESC LIMIT ?", limit)
        else:
            runs = self._rows("SELECT id, at, action, detail, outcome FROM history WHERE id=?", run)
        ops: dict[int, list[dict[str, str]]] = {}
        keys = ("component", "method", "package", "action", "version_before", "version_after", "outcome")
        if runs:
            marks = ",".join("?" * len(runs))
            for row in self._rows(
                f"SELECT run, {', '.join(keys)} FROM operations WHERE run IN ({marks}) ORDER BY id",
                *[r[0] for r in runs],
            ):
                ops.setdefault(row[0], []).append(dict(zip(keys, row[1:], strict=True)))
        return [
            {"run": r[0], "at": r[1], "action": r[2], "detail": r[3], "outcome": r[4], "operations": ops.get(r[0], [])}
            for r in runs
        ]
