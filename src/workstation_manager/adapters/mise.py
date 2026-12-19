"""mise adapter (experimental, docs/decisions/0034): language runtimes per user, recorded in the global mise config.

`mise use --global TOOL@VERSION` installs a runtime and records it in ~/.config/mise/config.toml; `mise unuse
--global` removes it again. Tool names come from the catalog and versions from `mise ls-remote`; both are checked
against strict patterns before they reach a command line. The `mise` program itself is installed from the Ubuntu
archive (the `mise` component), never from a third-party repository.

The command outputs this adapter parses were not yet recorded on the Ubuntu 26.04 VM (checkpoint 0.3.0-e).
"""

from __future__ import annotations

import json
import re
from typing import IO, Any

from ..system import Runner
from . import Capabilities, Change, PackageState, Request, Unreachable

TOOL = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
VERSION = re.compile(r"^[0-9]+(\.[0-9]+){1,3}$")  # stable releases only: no "22", "3.14.0rc1" or "latest"
# mise comes only from the distribution's archive (decision 0034); Ubuntu 26.04's archive does not carry it.
SETUP = "it is installed only from the distribution's archive (the mise component), which may not carry it"


class MiseAdapter:
    method = "mise"
    capabilities = Capabilities(
        label="mise",
        exact_simulation=False,  # it does not say what it downloads
        version_pinning=True,
        privileged=False,
        package_lists=False,
        capture=True,
        version_choice=True,  # versions() lists releases; the planner picks the newest within the constraints
    )

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def unavailable_reason(self) -> str | None:
        if self.runner.run(["mise", "--version"]).code != 0:
            return f"mise is not installed; {SETUP}"
        return None

    def freshness_warning(self) -> str | None:
        return None

    def _global(self) -> dict[str, str]:
        """Tools in the global mise config that are installed, with their version."""
        result = self.runner.run(["mise", "ls", "--global", "--json"])
        if result.code != 0:
            return {}
        try:
            data: Any = json.loads(result.out)
        except ValueError:
            return {}
        tools: dict[str, str] = {}
        if not isinstance(data, dict):
            return tools
        for tool, entries in data.items():
            if not isinstance(tool, str) or not isinstance(entries, list):
                continue
            for entry in entries:
                if isinstance(entry, dict) and entry.get("installed") is True and isinstance(entry.get("version"), str):
                    tools[tool] = entry["version"]
                    break
        return tools

    def inspect(self, packages: list[str]) -> dict[str, PackageState]:
        if not packages:
            return {}
        tools = self._global()
        return {p: PackageState("installed", tools[p]) if p in tools else PackageState("missing") for p in packages}

    def versions(self, package: str) -> list[str] | None:
        """Stable versions, oldest first; None when mise knows no such tool. Raises Unreachable."""
        if not TOOL.fullmatch(package):
            return None
        result = self.runner.run(["mise", "ls-remote", package])
        if result.code != 0:
            text = result.out.strip()
            if "not found" in text.lower() or "unknown tool" in text.lower():
                return None
            raise Unreachable(text.splitlines()[-1] if text else f"exit {result.code}")
        found = [line.strip() for line in result.out.splitlines() if VERSION.fullmatch(line.strip())]
        return found or None

    def candidate(self, package: str) -> str | None:
        found = self.versions(package)
        return found[-1] if found else None

    def simulate(self, requests: list[Request], recommends: bool) -> list[Change]:
        return [Change("install", r.package, r.version, "mise") for r in requests]

    def _spec(self, request: Request) -> str:
        if not TOOL.fullmatch(request.package) or not VERSION.fullmatch(request.version):
            raise ValueError(f"unsafe mise request {request.package}@{request.version}")
        return f"{request.package}@{request.version}"

    def install(self, requests: list[Request], recommends: bool, log: IO[str]) -> int:
        specs = [self._spec(r) for r in requests]
        return self.runner.stream(["mise", "use", "--yes", "--global", *specs], log)

    def simulate_remove(self, package: str) -> list[Change]:
        return [Change("remove", package, "", "mise")]

    def remove(self, package: str, log: IO[str]) -> int:
        if not TOOL.fullmatch(package):
            raise ValueError(f"unsafe mise tool {package}")
        return self.runner.stream(["mise", "unuse", "--yes", "--global", package], log)

    def manual_packages(self) -> list[str]:
        return sorted(self._global())
