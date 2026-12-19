"""Process execution, platform detection and Debian version handling."""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Protocol

from .errors import WorkstationError


@dataclass(frozen=True)
class Result:
    code: int
    out: str


class Runner(Protocol):
    def run(self, argv: Sequence[str]) -> Result: ...

    def stream(self, argv: Sequence[str], log: IO[str]) -> int: ...


class SystemRunner:
    """Runs argument lists, never shell strings."""

    def run(self, argv: Sequence[str]) -> Result:
        env = {**os.environ, "LC_ALL": "C"}
        try:
            done = subprocess.run(list(argv), capture_output=True, text=True, errors="replace", env=env, check=False)
        except FileNotFoundError:
            return Result(127, f"command not found: {argv[0]}")
        return Result(done.returncode, done.stdout if done.returncode == 0 else done.stdout + done.stderr)

    def stream(self, argv: Sequence[str], log: IO[str]) -> int:
        log.write(f"$ {shlex.join(argv)}\n")
        log.flush()  # the GUI follows the log while a run is in progress
        try:
            process = subprocess.Popen(
                list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"
            )
        except FileNotFoundError:
            log.write("command not found\n")
            return 127
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        return process.wait()


@dataclass(frozen=True)
class Platform:
    distribution: str
    release: str
    architecture: str


def detect_platform(runner: Runner, os_release: Path = Path("/etc/os-release")) -> Platform:
    values: dict[str, str] = {}
    try:
        for line in os_release.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep:
                values[key] = value.strip().strip("\"'")
    except OSError as exc:
        raise WorkstationError("platform_unknown", f"cannot read {os_release}: {exc}") from exc
    arch = runner.run(["dpkg", "--print-architecture"])
    if arch.code != 0:
        raise WorkstationError("platform_unknown", "dpkg is required (Debian-based systems only)")
    return Platform(values.get("ID", "unknown"), values.get("VERSION_ID", "unknown"), arch.out.strip())


def upstream_version(version: str) -> str:
    """Strip the Debian epoch and revision."""
    version = version.split(":", 1)[-1]
    return version.rsplit("-", 1)[0] if "-" in version else version


_OPERATORS = {">=": "ge", "<=": "le", "=": "eq", ">": "gt", "<": "lt"}


def satisfies(runner: Runner, version: str, constraint: str) -> bool:
    if constraint == "any":
        return True
    upstream = upstream_version(version)
    for clause in constraint.split(","):
        symbol = clause[:2] if clause[:2] in _OPERATORS else clause[:1]
        wanted = clause[len(symbol) :]
        argv = ["dpkg", "--compare-versions", upstream, _OPERATORS[symbol], wanted]
        if runner.run(argv).code != 0:
            return False
    return True
