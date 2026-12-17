"""Flatpak adapter (per-user installs from an already configured Flathub remote)."""

from __future__ import annotations

from typing import IO

from ..system import Runner
from . import Change, PackageState, Request

REMOTE = "flathub"
SETUP = "flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo"


class FlatpakAdapter:
    method = "flatpak"

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def unavailable_reason(self) -> str | None:
        result = self.runner.run(["flatpak", "remotes", "--user", "--columns=name"])
        if result.code != 0:
            return "Flatpak is not installed yet; apply, then plan again"
        if REMOTE not in result.out.split():
            return f"the Flathub remote is not configured; run: {SETUP}"
        return None

    def _installed(self) -> dict[str, str]:
        result = self.runner.run(["flatpak", "list", "--app", "--columns=application,version"])
        if result.code != 0:
            return {}
        apps = {}
        for line in result.out.splitlines():
            name, _, version = line.partition("\t")
            apps[name.strip()] = version.strip()
        return apps

    def inspect(self, packages: list[str]) -> dict[str, PackageState]:
        apps = self._installed()
        return {
            p: PackageState("installed", apps[p]) if p in apps else PackageState("missing") for p in packages
        }

    def candidate(self, package: str) -> str | None:
        result = self.runner.run(["flatpak", "remote-info", "--user", REMOTE, package])
        return "" if result.code == 0 else None

    def simulate(self, requests: list[Request], recommends: bool) -> list[Change]:
        # Flatpak has no dry run: runtimes it pulls in are not listed.
        return [Change("install", r.package, "", "flatpak") for r in requests]

    def install(self, requests: list[Request], recommends: bool, log: IO[str]) -> int:
        argv = ["flatpak", "install", "--user", "--noninteractive", REMOTE]
        return self.runner.stream([*argv, *(r.package for r in requests)], log)

    def simulate_remove(self, package: str) -> list[Change]:
        return [Change("remove", package, "", "flatpak")]

    def remove(self, package: str, log: IO[str]) -> int:
        return self.runner.stream(["flatpak", "uninstall", "--user", "--noninteractive", package], log)

    def manual_packages(self) -> list[str]:
        return sorted(self._installed())
