"""Desktop launcher for the GUI (decision 0048): a user-level .desktop entry, nothing outside the home folder."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .errors import WorkstationError
from .files import atomic_write

NAME = "workstation-manager.desktop"
MARK = "X-Workstation-Manager=launcher"


def launcher_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "applications" / NAME


def command() -> list[str]:
    """How to start this installation again: the `workstation` script when that is what runs, else this Python."""
    script = Path(sys.argv[0])
    if script.name == "workstation" and script.exists():
        return [str(script.resolve()), "gui"]
    return [sys.executable, "-m", "workstation_manager", "gui"]


def _quote(argument: str) -> str:
    """One argument of an Exec key (Desktop Entry Specification): quoted, with its reserved characters escaped."""
    if any(ord(c) < 32 for c in argument):
        raise WorkstationError("bad_request", "the program path contains control characters")
    escaped = "".join("\\" + c if c in '"`$\\' else c for c in argument).replace("%", "%%")
    return f'"{escaped}"'


def entry(argv: list[str]) -> str:
    return "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            "Name=Workstation Manager",
            "Comment=Plan and review your workstation setup",
            "Exec=" + " ".join(_quote(a) for a in argv),
            "Terminal=true",
            "Categories=System;Settings;",
            "Keywords=packages;provisioning;profile;",
            MARK,
            "",
        ]
    )


def _ours(path: Path) -> bool:
    try:
        return MARK in path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return False


def install() -> tuple[Path, list[str]]:
    path = launcher_path()
    if path.exists() and not _ours(path):
        raise WorkstationError(
            "file_exists", f"{path} exists and was not written by Workstation Manager; left unchanged"
        )
    argv = command()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, entry(argv), force=True)
    return path, argv


def remove() -> Path | None:
    path = launcher_path()
    if not path.exists():
        return None
    if not _ours(path):
        raise WorkstationError("file_exists", f"{path} was not written by Workstation Manager; left unchanged")
    path.unlink()
    return path
