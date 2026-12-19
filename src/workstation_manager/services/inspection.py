"""Observing the machine: the per-use-case snapshot, recorded ownership, and the `inspect` use case."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from typing import Any

from ..adapters import Unreachable
from ..catalog import Selected
from ..domain import OwnershipRecord, PackageState
from ..store import Store
from ..system import satisfies
from .context import Context

Key = tuple[str, str]  # (install method, package)


class Snapshot:
    """What one use case has observed of this machine.

    Each package state, candidate version, mechanism check and version comparison is queried once and reused
    (audit finding B15). A snapshot lives for a single use case; after changing the system, observe again with
    `refresh`.
    """

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx
        self._states: dict[Key, PackageState] = {}
        self._candidates: dict[Key, str | None | Unreachable] = {}
        self._unavailable: dict[str, str | None] = {}
        self._comparisons: dict[tuple[str, str], bool] = {}
        self._versions: dict[Key, list[str] | None | Unreachable] = {}

    def states(self, items: Iterable[Selected]) -> dict[Key, PackageState]:
        wanted = [(str(i.install.method), i.install.package) for i in items]
        for method, adapter in self._ctx.adapters.items():
            packages = list(dict.fromkeys(p for m, p in wanted if m == method and (m, p) not in self._states))
            if packages:
                for package, state in adapter.inspect(packages).items():
                    self._states[method, package] = state
        return {key: self._states[key] for key in wanted}

    def state(self, method: str, package: str) -> PackageState:
        """A package already observed by `states`."""
        return self._states[method, package]

    def refresh(self, method: str, packages: list[str]) -> dict[str, PackageState]:
        """Observe packages again, after the system was changed."""
        observed = self._ctx.adapters[method].inspect(packages)
        for package, state in observed.items():
            self._states[method, package] = state
        return observed

    def candidate(self, method: str, package: str) -> str | None:
        """Installable version, "" if unversioned, None if not available. Raises Unreachable."""
        key = (method, package)
        if key not in self._candidates:
            adapter = self._ctx.adapters[method]
            batch = getattr(adapter, "candidates", None)
            try:
                if batch is None:
                    self._candidates[key] = adapter.candidate(package)
                else:
                    # One query for this package and every other one of the mechanism observed in this run.
                    seen = [p for m, p in self._states if m == method and (m, p) not in self._candidates]
                    wanted = list(dict.fromkeys([package, *seen]))
                    for name, version in batch(wanted).items():
                        self._candidates[method, name] = version
            except Unreachable as exc:
                self._candidates[key] = exc
        found = self._candidates[key]
        if isinstance(found, Unreachable):
            raise found
        return found

    def choose(self, method: str, package: str, constraints: Iterable[str]) -> str | None:
        """For mechanisms with version choice: the newest version within the constraints, or None. Raises
        Unreachable. Versions are compared with dpkg, newest first, so few comparisons are needed."""
        key = (method, package)
        if key not in self._versions:
            try:
                self._versions[key] = self._ctx.adapters[method].versions(package)
            except Unreachable as exc:
                self._versions[key] = exc
        found = self._versions[key]
        if isinstance(found, Unreachable):
            raise found
        constraints = tuple(constraints)
        return next((v for v in reversed(found or []) if self.satisfies(v, constraints)), None)

    def best(self, method: str, package: str, constraints: Iterable[str]) -> str | None:
        """The version a plan would install: within the constraints where the mechanism offers a choice (or its
        newest version, which then fails the constraints), otherwise the mechanism's candidate. Raises Unreachable."""
        if not self._ctx.adapters[method].capabilities.version_choice:
            return self.candidate(method, package)
        return self.choose(method, package, constraints) or self.choose(method, package, ())

    def unavailable(self, method: str) -> str | None:
        """Why the mechanism cannot be used yet, or None."""
        if method not in self._unavailable:
            self._unavailable[method] = self._ctx.adapters[method].unavailable_reason()
        return self._unavailable[method]

    def satisfies(self, version: str, constraints: Iterable[str]) -> bool:
        for constraint in constraints:
            key = (version, constraint)
            if key not in self._comparisons:
                self._comparisons[key] = satisfies(self._ctx.runner, version, constraint)
            if not self._comparisons[key]:
                return False
        return True


def ownership(store: Store) -> dict[Key, OwnershipRecord]:
    """Recorded ownership, as domain records (the store keeps database rows)."""
    return {key: OwnershipRecord(**row) for key, row in store.managed().items()}


def machine(ctx: Context) -> dict[str, Any]:
    """Classify what is on this machine. Read-only."""
    items = [Selected(c, i, ()) for c in ctx.catalog.components.values() for i in c.install]
    states = Snapshot(ctx).states(items)
    owned = ownership(ctx.store)
    components = []
    for item in items:
        key = (str(item.install.method), item.install.package)
        state = states[key]
        if state.status == "missing":
            continue
        record = owned.get(key)
        components.append(
            {
                "component": item.component.id,
                "method": str(item.install.method),
                "status": state.status,
                "version": state.version,
                "ownership": record.ownership if record else "unmanaged",
            }
        )
    known = {(str(i.install.method), i.install.package) for i in items}
    unrecognized = [
        f"{method}:{package}"
        for method, adapter in ctx.adapters.items()
        if adapter.capabilities.capture
        for package in adapter.manual_packages()
        if (method, package) not in known
    ]
    return {
        "platform": asdict(ctx.platform),
        "components": sorted(components, key=lambda c: c["component"]),
        "unrecognized": sorted(unrecognized),
    }
