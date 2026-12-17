"""Adapter contract. An adapter is the only code that knows one install mechanism."""

from __future__ import annotations

from dataclasses import dataclass
from typing import IO, Protocol


@dataclass(frozen=True)
class PackageState:
    status: str  # "installed" | "missing" | "partial"
    version: str = ""


@dataclass(frozen=True)
class Change:
    action: str  # "install" | "upgrade" | "remove"
    package: str
    version: str
    method: str


@dataclass(frozen=True)
class Request:
    package: str
    version: str  # candidate to pin; "" when the mechanism cannot pin


class Adapter(Protocol):
    method: str

    def inspect(self, packages: list[str]) -> dict[str, PackageState]: ...

    def unavailable_reason(self) -> str | None:
        """Why the mechanism cannot be used yet, or None."""
        ...

    def candidate(self, package: str) -> str | None:
        """Installable version, "" if unversioned, None if not available."""
        ...

    def simulate(self, requests: list[Request], recommends: bool) -> list[Change]: ...

    def install(self, requests: list[Request], recommends: bool, log: IO[str]) -> int: ...

    def simulate_remove(self, package: str) -> list[Change]: ...

    def remove(self, package: str, log: IO[str]) -> int: ...

    def manual_packages(self) -> list[str]:
        """Packages the user asked for explicitly, as capture candidates."""
        ...
