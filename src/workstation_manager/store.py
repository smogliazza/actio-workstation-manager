"""Local state in SQLite. This layout is internal and independent of the profile format."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .errors import EXIT_EXECUTION, WorkstationError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY, document TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS managed(component TEXT, method TEXT, package TEXT, ownership TEXT, version TEXT,
  updated TEXT, PRIMARY KEY(method, package));
CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, profile TEXT NOT NULL, body TEXT NOT NULL, created TEXT);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT, outcome TEXT);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def default_home() -> Path:
    if override := os.environ.get("WORKSTATION_HOME"):
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "workstation-manager"


class Store:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.path = home / "state.db"
        try:
            home.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.close(os.open(self.path, os.O_CREAT, 0o600))
            with self._db() as db:
                db.executescript(_SCHEMA)
        except (OSError, sqlite3.Error) as exc:
            raise WorkstationError(
                "store_unavailable",
                f"cannot use the data directory {home}: {exc}. Check its permissions or set WORKSTATION_HOME.",
                EXIT_EXECUTION,
            ) from exc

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

    def save_profile(self, name: str, document: str) -> None:
        self._write("INSERT OR REPLACE INTO profiles VALUES(?,?,?)", name, document, now())

    def profile(self, name: str) -> str | None:
        rows = self._rows("SELECT document FROM profiles WHERE name=?", name)
        return str(rows[0][0]) if rows else None

    def profile_names(self) -> list[str]:
        return [str(r[0]) for r in self._rows("SELECT name FROM profiles ORDER BY name")]

    def delete_profile(self, name: str) -> None:
        self._write("DELETE FROM profiles WHERE name=?", name)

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

    def save_plan(self, plan_id: str, profile: str, body: dict[str, Any]) -> None:
        self._write("INSERT OR REPLACE INTO plans VALUES(?,?,?,?)", plan_id, profile, json.dumps(body), now())

    def plan(self, plan_id: str) -> tuple[str, dict[str, Any]] | None:
        rows = self._rows("SELECT profile, body FROM plans WHERE id=?", plan_id)
        return (str(rows[0][0]), json.loads(rows[0][1])) if rows else None

    def log(self, action: str, detail: str, outcome: str) -> None:
        self._write("INSERT INTO history(at, action, detail, outcome) VALUES(?,?,?,?)", now(), action, detail, outcome)

    def history(self, limit: int = 20) -> list[dict[str, str]]:
        rows = self._rows("SELECT at, action, detail, outcome FROM history ORDER BY id DESC LIMIT ?", limit)
        return [dict(zip(("at", "action", "detail", "outcome"), r, strict=True)) for r in rows]
