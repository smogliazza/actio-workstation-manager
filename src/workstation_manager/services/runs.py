"""Runs for the GUI: one run with its operations, and its log (decision 0039). Read-only."""

from __future__ import annotations

import re
from typing import Any

from ..errors import WorkstationError
from .context import Context
from .execution import busy

# Names logfile() gives: <timestamp>-<action>-<run>.log. Anything else in the database is not opened.
LOG_NAME = re.compile(r"^[0-9T+\-]+-(apply|remove)-[0-9]+\.log$")
MAX_READ = 256 * 1024  # bytes read from the end of a log


def run(ctx: Context, run_id: int) -> dict[str, Any]:
    found = ctx.store.history(run=run_id)
    if not found:
        raise WorkstationError("run_unknown", f"no run {run_id}")
    return found[0]


def log_tail(ctx: Context, run_id: int, lines: int) -> tuple[list[str] | None, bool]:
    """The last `lines` lines of a run's log, and whether earlier lines were left out. None: the run has no log
    (it changed nothing, or was recorded before 0.4.0, or the file was deleted)."""
    run(ctx, run_id)
    name = ctx.store.run_log(run_id)
    logs = (ctx.home / "logs").resolve()
    if name is None or not LOG_NAME.fullmatch(name):
        return None, False
    path = (logs / name).resolve()
    if path.parent != logs or not path.is_file():
        return None, False
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        handle.seek(max(0, size - MAX_READ))
        text = handle.read().decode("utf-8", errors="replace")
    found = text.splitlines()
    if size > MAX_READ:
        found = found[1:]  # the first line was probably cut
    return found[-lines:], size > MAX_READ or len(found) > lines


def in_progress(ctx: Context) -> bool:
    return busy(ctx)
