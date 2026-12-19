"""Health checks of the tools Workstation Manager relies on, and the diagnostic report."""

from __future__ import annotations

import contextlib
import getpass
import json
import platform as python_platform
import re
import socket
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .. import __version__
from ..catalog import resolve
from ..domain import EXPERIMENTAL, Finding
from ..errors import EXIT_EXECUTION, WorkstationError
from ..files import atomic_write
from ..store import now
from .context import Context
from .profiles import get_profile


def methods_in_use(ctx: Context) -> set[str]:
    """Install methods the saved profiles use on this platform; profiles that no longer resolve are skipped."""
    used: set[str] = set()
    for name in ctx.store.profile_names():
        with contextlib.suppress(WorkstationError):
            used |= {str(i.install.method) for i in resolve(get_profile(ctx, name), ctx.catalog, ctx.platform).items}
    return used


def doctor(ctx: Context) -> list[Finding]:
    findings = []
    for tool in ("apt-get", "apt-cache", "dpkg-query", "sudo"):
        if ctx.runner.run([tool, "--version"]).code != 0:
            findings.append(Finding("tool_missing", f"{tool} is not usable"))
    if audit := ctx.runner.run(["dpkg", "--audit"]).out.strip():
        findings.append(Finding("dpkg_audit", audit))
    used = methods_in_use(ctx)
    for method, adapter in ctx.adapters.items():
        if method in EXPERIMENTAL and method not in used:
            continue  # decision 0035: an experimental method nobody uses is not a problem worth a warning
        if reason := adapter.unavailable_reason():
            label = adapter.capabilities.label
            suffix = f" ({label} support is experimental)" if method in EXPERIMENTAL else ""
            findings.append(Finding(method, f"{reason}{suffix}", "warning"))
    findings += [Finding(p.code, p.message, "warning") for p in ctx.catalog.problems]
    if not any(c.supports(ctx.platform) for c in ctx.catalog.components.values()):
        findings.append(
            Finding(
                "platform_untested",
                f"no catalog entry lists {ctx.platform.distribution} {ctx.platform.release}",
                remedy="Workstation Manager 1.0 supports Ubuntu 26.04 amd64; on this system every plan is blocked",
            )
        )
    return findings


# -- diagnostic report ----------------------------------------------------------------------------------------------

LOG_FILES = 2  # most recent run logs included
LOG_LINES = 60  # lines from the end of each log
RUNS = 10

# Patterns removed from the report, after the exact home directory, user name and host name: (pattern, replacement).
_REDACT = [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", "<private-key>"),
    (r"(://)[^/\s:@]+:[^/\s@]+@", r"\1<credentials>@"),
    (r"\b(gh[pousr]_|github_pat_|sk-|xox[abprs]-|AKIA)[A-Za-z0-9_-]{8,}", "<token>"),
    (r"(?i)\b(password|passwd|secret|token|api[_-]?key)(\s*[=:]\s*)[^\s\"',]+", r"\1\2<secret>"),
    (r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<email>"),
    (r"/home/[^/\s\"']+", "<home>"),
]


def redact(text: str, identities: dict[str, str]) -> str:
    """Remove personal data and secrets from text. Heuristic: the report tells the reader to review it."""
    for label, value in sorted(identities.items(), key=lambda kv: -len(kv[1])):
        if len(value) >= 3:
            text = re.sub(rf"(?<![\w.-]){re.escape(value)}(?![\w-])", f"<{label}>", text)
    for pattern, replacement in _REDACT:
        text = re.sub(pattern, replacement, text, flags=re.DOTALL)
    return text


def _identities() -> dict[str, str]:
    found = {"home": str(Path.home()), "host": socket.gethostname()}
    with contextlib.suppress(Exception):
        found["user"] = getpass.getuser()
    return {k: v for k, v in found.items() if v and v != "/"}


def _first_line(ctx: Context, argv: list[str]) -> str:
    result = ctx.runner.run(argv)
    lines = result.out.strip().splitlines()
    return lines[0] if result.code == 0 and lines else f"unavailable (exit {result.code})"


def _log_tails(ctx: Context) -> list[dict[str, Any]]:
    logs = sorted((ctx.home / "logs").glob("*.log")) if (ctx.home / "logs").is_dir() else []
    tails = []
    for path in logs[-LOG_FILES:]:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            lines = [f"unreadable: {exc.strerror}"]
        tails.append({"file": path.name, "lines": len(lines), "tail": lines[-LOG_LINES:]})
    return tails


def report(ctx: Context, findings: list[Finding], identities: dict[str, str] | None = None) -> str:
    """Diagnostic report as JSON text, with personal data and secrets removed. Read-only."""
    custom = [s for s in set(ctx.catalog.sources.values()) if s != "bundled"]
    data = {
        "report": "workstation-manager diagnostics",
        "note": "Personal data and secrets were removed automatically; review the file before sharing it.",
        "generated": now(),
        "version": __version__,
        "python": python_platform.python_version(),
        "platform": asdict(ctx.platform),
        "tools": {
            "apt": _first_line(ctx, ["apt-get", "--version"]),
            "dpkg": _first_line(ctx, ["dpkg-query", "--version"]),
            "sudo": _first_line(ctx, ["sudo", "--version"]),
            "flatpak": _first_line(ctx, ["flatpak", "--version"]),
            "mise": _first_line(ctx, ["mise", "--version"]),
        },
        "findings": [asdict(f) for f in findings],
        "state": {
            "database_version": ctx.store.version(),
            "profiles": len(ctx.store.profile_names()),
            "settings": len(ctx.store.settings()),  # counts only: setting values never go into the report
        },
        "catalog": {
            "fingerprint": ctx.catalog.fingerprint,
            "components": len(ctx.catalog.components),
            "stacks": len(ctx.catalog.stacks),
            "custom_files": len(custom),
        },
        "recent_runs": ctx.store.history(RUNS),
        "logs": _log_tails(ctx),
    }
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return redact(text, _identities() if identities is None else identities)


def write_report(ctx: Context, path: Path, findings: list[Finding], force: bool = False) -> None:
    try:
        atomic_write(path, report(ctx, findings), force)
    except FileExistsError as exc:
        raise WorkstationError("file_exists", f"{path} exists; use --force to overwrite") from exc
    except OSError as exc:
        raise WorkstationError("report_failed", f"cannot write {path}: {exc.strerror or exc}", EXIT_EXECUTION) from exc
