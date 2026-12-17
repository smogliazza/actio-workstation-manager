"""Catalog loading and resolution of a profile into a concrete selection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from .document import ID_PATTERN, Id, Model, Profile, Text, load_data
from .errors import Finding, WorkstationError
from .system import Platform

_PACKAGE = {
    "apt": r"^[a-z0-9][a-z0-9+.-]*[a-z0-9+.]$",  # a trailing "-" would mean "remove" to apt-get
    "flatpak": r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$",
}
BUNDLED = Path(__file__).parent / "data" / "catalog.yaml"


class Support(Model):
    distribution: Id
    releases: list[str]


class Install(Model):
    method: Literal["apt", "flatpak"]
    package: str


class Component(Model):
    id: Id
    name: Text
    category: Id
    platforms: Annotated[list[Support], Field(min_length=1)]
    install: Annotated[list[Install], Field(min_length=1)]
    dependencies: list[Id] = []
    conflicts: list[Id] = []

    def supports(self, platform: Platform) -> bool:
        return any(
            s.distribution == platform.distribution and platform.release in s.releases for s in self.platforms
        )


class Stack(Model):
    id: Id
    version: int
    name: Text
    required: list[Id] = []
    recommended: list[Id] = []
    optional: list[Id] = []


class CatalogFile(Model):
    schema_version: Literal[1]
    components: list[Component] = []
    stacks: list[Stack] = []


@dataclass
class Catalog:
    components: dict[str, Component] = field(default_factory=dict)
    stacks: dict[str, Stack] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)  # component id -> file, for custom entries


def load_catalog(extra_dirs: list[Path] | None = None) -> Catalog:
    catalog = Catalog()
    files = [BUNDLED]
    for directory in extra_dirs or []:
        files += sorted(directory.glob("*.yaml"))
    for path in files:
        try:
            parsed = CatalogFile.model_validate(load_data(path.read_bytes()))
        except (OSError, ValidationError, WorkstationError) as exc:
            raise WorkstationError("catalog_invalid", f"{path}: {exc}") from exc
        for component in parsed.components:
            if component.id in catalog.components:
                raise WorkstationError("catalog_invalid", f"duplicate component {component.id} in {path}")
            for install in component.install:
                if not re.fullmatch(_PACKAGE[install.method], install.package):
                    raise WorkstationError("catalog_invalid", f"unsafe package name in {component.id}")
            catalog.components[component.id] = component
            if path != BUNDLED:
                catalog.sources[component.id] = str(path)
        for stack in parsed.stacks:
            if stack.id in catalog.stacks or not re.fullmatch(ID_PATTERN, stack.id):
                raise WorkstationError("catalog_invalid", f"duplicate or invalid stack {stack.id} in {path}")
            catalog.stacks[stack.id] = stack
    _check_references(catalog)
    return catalog


def _check_references(catalog: Catalog) -> None:
    known = set(catalog.components)
    for c in catalog.components.values():
        if unknown := set(c.dependencies + c.conflicts) - known:
            raise WorkstationError("catalog_invalid", f"{c.id} references unknown {sorted(unknown)}")
    for s in catalog.stacks.values():
        if unknown := set(s.required + s.recommended + s.optional) - known:
            raise WorkstationError("catalog_invalid", f"stack {s.id} references unknown {sorted(unknown)}")
    ordered(catalog, known)


def ordered(catalog: Catalog, ids: set[str]) -> list[str]:
    """Dependency-first order of ids and everything they require."""
    result: list[str] = []
    done: set[str] = set()

    def visit(cid: str, trail: tuple[str, ...]) -> None:
        if cid in trail:
            raise WorkstationError("dependency_cycle", " -> ".join((*trail, cid)))
        if cid in done:
            return
        for dependency in catalog.components[cid].dependencies:
            visit(dependency, (*trail, cid))
        done.add(cid)
        result.append(cid)

    for cid in sorted(ids):
        visit(cid, ())
    return result


@dataclass(frozen=True)
class Selected:
    component: Component
    install: Install
    constraints: tuple[str, ...]


@dataclass
class Selection:
    items: list[Selected]
    findings: list[Finding]


def resolve(profile: Profile, catalog: Catalog, platform: Platform) -> Selection:
    findings: list[Finding] = []
    target = profile.target
    if platform.architecture not in target.architectures or not any(
        d.id == platform.distribution and platform.release in d.releases for d in target.distributions
    ):
        findings.append(Finding(
            "platform_incompatible",
            f"profile does not target {platform.distribution} {platform.release} {platform.architecture}",
        ))

    wanted: dict[str, list[str]] = {}
    methods: dict[str, str] = {}
    excluded: set[str] = set()
    for ref in profile.stacks:
        stack = catalog.stacks.get(ref.id)
        if stack is None:
            findings.append(Finding("component_unknown", f"unknown stack: {ref.id}"))
            continue
        if stack.version != ref.version:
            findings.append(Finding(
                "stack_changed", f"stack {ref.id}: profile has v{ref.version}, catalog has v{stack.version}", "warning"
            ))
        for cid in ref.exclude:
            if cid in stack.required:
                findings.append(Finding("conflict", f"{cid} is required by stack {ref.id} and cannot be excluded"))
        for cid in ref.include:
            if cid not in stack.optional:
                findings.append(Finding("component_unknown", f"{cid} is not optional in stack {ref.id}"))
        excluded |= set(ref.exclude) - set(stack.required)
        members = stack.required + [c for c in stack.recommended if c not in ref.exclude]
        members += [c for c in ref.include if c in stack.optional]
        for cid in members:
            wanted.setdefault(cid, [])

    for item in profile.components:
        if item.id not in catalog.components:
            findings.append(Finding("component_unknown", f"unknown component: {item.id}"))
            continue
        constraints = wanted.setdefault(item.id, [])
        if item.version != "any":
            constraints.append(item.version)
        if item.method:
            methods[item.id] = item.method

    items: list[Selected] = []
    closure = ordered(catalog, set(wanted))
    for cid in closure:
        component = catalog.components[cid]
        if cid in excluded and cid not in wanted:
            findings.append(Finding("conflict", f"{cid} is excluded but another selection depends on it"))
        for other in component.conflicts:
            if other in closure and cid < other:
                findings.append(Finding("conflict", f"{cid} conflicts with {other}"))
        if not component.supports(platform):
            findings.append(Finding(
                "platform_incompatible", f"{cid} is not listed for {platform.distribution} {platform.release}"
            ))
        method = methods.get(cid)
        install = next((i for i in component.install if method in (None, i.method)), None)
        if install is None:
            findings.append(Finding("method_unsupported", f"{cid} has no {method} install method"))
            continue
        constraints = wanted.get(cid, [])
        if install.method == "flatpak" and constraints:
            findings.append(Finding("version_unavailable", f"{cid}: version constraints are not supported for Flatpak"))
        items.append(Selected(component, install, tuple(constraints)))
    return Selection(items, findings)
