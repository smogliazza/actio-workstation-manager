"""APT adapter. Inspection is unprivileged; only install and remove use sudo."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import IO

from ..errors import EXIT_BLOCKED, WorkstationError
from ..system import Runner
from . import Capabilities, Change, PackageState, Request

_INST = re.compile(r"^Inst (\S+) (?:\[([^\]]*)\] )?\((\S+)")
_REMV = re.compile(r"^(?:Remv|Purg) (\S+)(?: \[([^\]]*)\])?")
_ELEVATE = ["sudo", "--", "/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "/usr/bin/apt-get"]
_OPTIONS = ["-y", "-o", "DPkg::Lock::Timeout=60"]
# Never prompt about a configuration file the administrator changed: keep the local file when the package also
# changed it (the package's version is left as *.dpkg-dist), take the default otherwise (decision 0029, B14).
_CONFFILES = ["-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
LISTS = Path("/var/lib/apt/lists")
STALE_DAYS = 7


def parse_simulation(output: str) -> list[Change]:
    changes = []
    for line in output.splitlines():
        if match := _INST.match(line):
            name, old, new = match.groups()
            changes.append(Change("upgrade" if old else "install", name, new, "apt"))
        elif match := _REMV.match(line):
            changes.append(Change("remove", match[1], match[2] or "", "apt"))
    return changes


class AptAdapter:
    method = "apt"
    capabilities = Capabilities(
        label="APT", exact_simulation=True, version_pinning=True, privileged=True, package_lists=True, capture=True
    )

    def __init__(self, runner: Runner, lists_dir: Path = LISTS) -> None:
        self.runner = runner
        self.lists_dir = lists_dir

    def unavailable_reason(self) -> str | None:
        return None

    def versions(self, package: str) -> list[str] | None:
        return None  # no version choice: candidate() is the only installable version

    def freshness_warning(self) -> str | None:
        try:
            newest = max(
                (e.stat().st_mtime for e in self.lists_dir.iterdir() if e.is_file() and e.name != "lock"),
                default=None,
            )
        except OSError:
            return None
        if newest is None:
            return "APT has no package lists; run 'sudo apt update', then plan again"
        days = int((time.time() - newest) // 86400)
        if days < STALE_DAYS:
            return None
        return f"APT package lists are {days} days old; run 'sudo apt update', then plan again"

    def inspect(self, packages: list[str]) -> dict[str, PackageState]:
        states = {p: PackageState("missing") for p in packages}
        if not packages:
            return states
        fmt = "${Package}\t${db:Status-Abbrev}\t${Version}\n"
        # dpkg-query exits non-zero when any name is unknown but still reports the others.
        out = self.runner.run(["dpkg-query", "-W", f"-f={fmt}", *packages]).out
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) != 3 or parts[0] not in states:
                continue
            name, status, version = parts
            current = status[1:2]
            if current == "i":
                states[name] = PackageState("installed", version)
            elif current in ("W", "t"):  # configured; only trigger processing is outstanding
                states[name] = PackageState("installed", version, "dpkg triggers are pending")
            elif current in ("U", "F", "H"):
                states[name] = PackageState("partial", version)
        return states

    def candidate(self, package: str) -> str | None:
        return self.candidates([package])[package]

    def candidates(self, packages: list[str]) -> dict[str, str | None]:
        """Candidates of several packages with one `apt-cache policy` call (it prints one block per known package,
        headed by the exact name and a colon; unknown names print nothing)."""
        found: dict[str, str | None] = dict.fromkeys(packages)
        current: str | None = None
        for line in self.runner.run(["apt-cache", "policy", *packages]).out.splitlines():
            if line and not line[0].isspace():
                name = line[:-1] if line.endswith(":") else None
                current = name if name in found else None  # exact match only (not git-all, not git:i386)
                continue
            key, _, value = line.strip().partition(": ")
            if current is not None and key == "Candidate" and found[current] is None and value != "(none)":
                found[current] = value
        return found

    def _targets(self, requests: list[Request]) -> list[str]:
        return [f"{r.package}={r.version}" for r in requests]

    def _recommends(self, recommends: bool) -> str:
        return "--install-recommends" if recommends else "--no-install-recommends"

    def _simulate(self, args: list[str]) -> list[Change]:
        result = self.runner.run(["apt-get", "--simulate", *args])
        changes = parse_simulation(result.out)
        if result.code != 0:
            raise WorkstationError("apt_blocked", result.out.strip()[-1500:], EXIT_BLOCKED)
        return changes

    def simulate(self, requests: list[Request], recommends: bool) -> list[Change]:
        args = ["install", "--no-remove", self._recommends(recommends), *self._targets(requests)]
        return self._simulate(args)

    def install(self, requests: list[Request], recommends: bool, log: IO[str]) -> int:
        argv = [*_ELEVATE, "install", *_OPTIONS, *_CONFFILES, "--no-remove", self._recommends(recommends)]
        return self.runner.stream([*argv, *self._targets(requests)], log)

    def simulate_remove(self, package: str) -> list[Change]:
        return self._simulate(["remove", package])

    def remove(self, package: str, log: IO[str]) -> int:
        return self.runner.stream([*_ELEVATE, "remove", *_OPTIONS, package], log)

    def manual_packages(self) -> list[str]:
        result = self.runner.run(["apt-mark", "showmanual"])
        return result.out.split() if result.code == 0 else []
