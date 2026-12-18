"""Adapter contract. An adapter is the only code that knows one install mechanism."""

from __future__ import annotations

from typing import IO, Protocol

from ..domain import Change, PackageState, Request

__all__ = ["Adapter", "Change", "PackageState", "Request", "Unreachable"]


class Unreachable(Exception):
    """The mechanism's source could not be queried (for example, no network). Not the same as "not available"."""


class Adapter(Protocol):
    method: str

    def inspect(self, packages: list[str]) -> dict[str, PackageState]: ...

    def unavailable_reason(self) -> str | None:
        """Why the mechanism cannot be used yet, or None."""
        ...

    def candidate(self, package: str) -> str | None:
        """Installable version, "" if unversioned, None if not available. Raises Unreachable."""
        ...

    def freshness_warning(self) -> str | None:
        """Why package information may be outdated, or None."""
        ...

    def simulate(self, requests: list[Request], recommends: bool) -> list[Change]: ...

    def install(self, requests: list[Request], recommends: bool, log: IO[str]) -> int: ...

    def simulate_remove(self, package: str) -> list[Change]: ...

    def remove(self, package: str, log: IO[str]) -> int: ...

    def manual_packages(self) -> list[str]:
        """Packages the user asked for explicitly, as capture candidates."""
        ...
