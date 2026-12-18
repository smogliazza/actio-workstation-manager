"""Adapter contract. An adapter is the only code that knows one install mechanism."""

from __future__ import annotations

from typing import IO, Protocol

from ..domain import Capabilities, Change, PackageState, Request

__all__ = ["Adapter", "Capabilities", "Change", "PackageState", "Request", "Unreachable"]


class Unreachable(Exception):
    """The mechanism's source could not be queried (for example, no network). Not the same as "not available"."""


class Adapter(Protocol):
    """Contract every install mechanism implements; tests/test_adapter_contract.py checks it for each adapter.

    Methods a mechanism cannot really perform still answer conservatively, and `capabilities` says so: for example
    an approximate `simulate` lists only the requested packages.
    """

    method: str
    capabilities: Capabilities

    def inspect(self, packages: list[str]) -> dict[str, PackageState]: ...

    def unavailable_reason(self) -> str | None:
        """Why the mechanism cannot be used yet, or None."""
        ...

    def candidate(self, package: str) -> str | None:
        """Installable version, "" if unversioned, None if not available. Raises Unreachable."""
        ...

    def versions(self, package: str) -> list[str] | None:
        """Installable versions, oldest first, or None if not available. Raises Unreachable.

        Only called when `capabilities.version_choice` is true; other adapters may return None.
        """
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
