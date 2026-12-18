"""Flatpak adapter (experimental): per-user installs from an already configured Flathub remote.

Not yet verified against real Flatpak; see docs/decisions/0022-flatpak-experimental.md.
"""

from __future__ import annotations

from typing import IO

from ..system import Runner
from . import Capabilities, Change, PackageState, Request, Unreachable

REMOTE = "flathub"
SETUP = "flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo"
# Phrases flatpak prints (LC_ALL=C) when a ref does not exist, as opposed to when the remote cannot be reached.
# "can't find ref" is what flatpak 1.16 prints on Ubuntu 26.04 (verified on a VM, 2026-12-18); the others cover
# older releases. Anything else, such as "Unable to load summary ... Could not resolve hostname", is Unreachable.
_NOT_FOUND = ("can't find ref", "no such ref", "nothing matches", "not found")


class FlatpakAdapter:
    method = "flatpak"
    # No dry run (runtimes are not listed) and no pinning: installs the remote's current version.
    capabilities = Capabilities(
        label="Flatpak",
        exact_simulation=False,
        version_pinning=False,
        privileged=False,
        package_lists=False,
        capture=True,
    )

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def _remotes(self, scope: str) -> list[str] | None:
        result = self.runner.run(["flatpak", "remotes", scope, "--columns=name"])
        return result.out.split() if result.code == 0 else None

    def unavailable_reason(self) -> str | None:
        if self.runner.run(["flatpak", "--version"]).code != 0:
            return "Flatpak is not installed yet; apply, then plan again"
        user = self._remotes("--user")
        if user is not None and REMOTE in user:
            return None
        if REMOTE in (self._remotes("--system") or []):
            return f"Flathub is configured system-wide, but applications are installed per user; run: {SETUP}"
        return f"the Flathub remote is not configured for your user; run: {SETUP}"

    def versions(self, package: str) -> list[str] | None:
        return None  # no version choice: candidate() is the only installable version

    def freshness_warning(self) -> str | None:
        return None

    def _installed(self) -> dict[str, str]:
        # Both scopes: an application already installed system-wide counts as present (and is never ours).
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
        return {p: PackageState("installed", apps[p]) if p in apps else PackageState("missing") for p in packages}

    def candidate(self, package: str) -> str | None:
        result = self.runner.run(["flatpak", "remote-info", "--user", REMOTE, package])
        if result.code == 0:
            return ""
        if any(phrase in result.out.lower() for phrase in _NOT_FOUND):
            return None
        raise Unreachable(result.out.strip().splitlines()[-1] if result.out.strip() else f"exit {result.code}")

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
