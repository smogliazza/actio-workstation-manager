"""Catalog loading and resolution of a profile into a concrete selection."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError, model_validator

from .document import ID_PATTERN, Id, Model, Profile, Text, load_data
from .errors import Finding, WorkstationError
from .system import Platform

_PACKAGE = {
    "apt": r"^[a-z0-9][a-z0-9+.-]*[a-z0-9+.]$",  # a trailing "-" would mean "remove" to apt-get
    "flatpak": r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$",
}
BUNDLED = Path(__file__).parent / "data" / "catalog.yaml"


CATALOG_VERSION = 2  # format written by the bundled catalog; files in format 1 still load (decision 0028)


class Support(Model):
    distribution: Id
    releases: list[str]


# What each install method implies; a v2 entry must declare the same values, a v1 entry gets them.
METHOD_FACTS: dict[str, dict[str, str]] = {
    "apt": {
        "source": "ubuntu-archive",
        "privileges": "root",
        "removal": "keeps-configuration",
        "verification": "dpkg-status",
    },
    "flatpak": {
        "source": "flathub",
        "privileges": "user",
        "removal": "keeps-runtimes-and-data",
        "verification": "flatpak-list",
    },
}


class Install(Model):
    method: Literal["apt", "flatpak"]
    package: str
    source: Literal["ubuntu-archive", "flathub"]  # where the software comes from
    privileges: Literal["root", "user"]  # root: installed through sudo, package scripts run as root
    removal: Literal["keeps-configuration", "keeps-runtimes-and-data"]  # what `workstation remove` leaves behind
    verification: Literal["dpkg-status", "flatpak-list"]  # how an install is confirmed afterwards

    @model_validator(mode="after")
    def _matches_method(self) -> Install:
        facts = METHOD_FACTS[self.method]
        if wrong := [k for k, v in facts.items() if getattr(self, k) != v]:
            raise ValueError(f"{self.method} entries must declare {', '.join(f'{k}: {facts[k]}' for k in wrong)}")
        return self


class Component(Model):
    id: Id
    name: Text
    category: Id
    platforms: Annotated[list[Support], Field(min_length=1)]
    install: Annotated[list[Install], Field(min_length=1)]
    dependencies: list[Id] = []
    conflicts: list[Id] = []
    # SPDX expression or "LicenseRef-proprietary". Required for proprietary and Flatpak entries; archive packages
    # without it are described by the package's Debian copyright file (owner decision, 0.2.0 plan question 2).
    license: Annotated[Text, Field(max_length=128)] | None = None
    proprietary: bool = False
    homepage: Annotated[str, Field(pattern=r"^https://[^\s]+$", max_length=256)] | None = None

    @model_validator(mode="after")
    def _license_where_required(self) -> Component:
        if self.license is None and (self.proprietary or any(i.method == "flatpak" for i in self.install)):
            raise ValueError("license is required for proprietary and Flatpak entries")
        return self

    def supports(self, platform: Platform) -> bool:
        return any(s.distribution == platform.distribution and platform.release in s.releases for s in self.platforms)

    def license_text(self) -> str:
        if self.license:
            return self.license
        apt = [i.package for i in self.install if i.method == "apt"]
        return f"see /usr/share/doc/{apt[0]}/copyright" if apt else "unknown"


class Stack(Model):
    id: Id
    version: int
    name: Text
    required: list[Id] = []
    recommended: list[Id] = []
    optional: list[Id] = []


class CatalogFile(Model):
    """Catalog format 2, the one the bundled catalog uses and catalog-v2.schema.json describes."""

    schema_version: Literal[2]
    components: list[Component] = []
    stacks: list[Stack] = []


class _InstallV1(Model):
    method: Literal["apt", "flatpak"]
    package: str


class _ComponentV1(Model):
    id: Id
    name: Text
    category: Id
    platforms: Annotated[list[Support], Field(min_length=1)]
    install: Annotated[list[_InstallV1], Field(min_length=1)]
    dependencies: list[Id] = []
    conflicts: list[Id] = []


class _CatalogFileV1(Model):
    schema_version: Literal[1]
    components: list[_ComponentV1] = []
    stacks: list[Stack] = []


def _parse_catalog(raw: bytes) -> CatalogFile:
    data = load_data(raw)
    version = data.get("schema_version") if isinstance(data, dict) else None
    if version != 1:
        return CatalogFile.model_validate(data)
    old = _CatalogFileV1.model_validate(data)
    components = []
    for c in old.components:
        fields = c.model_dump()
        fields["install"] = [Install.model_validate({**i, **METHOD_FACTS[i["method"]]}) for i in fields["install"]]
        fields["platforms"] = c.platforms
        if any(i.method == "flatpak" for i in fields["install"]):
            fields["license"] = "unknown"  # format 1 had no license field
        components.append(Component(**fields))
    return CatalogFile(schema_version=2, components=components, stacks=list(old.stacks))


def catalog_schema() -> dict[str, Any]:
    """JSON Schema of catalog format 2, as published in schemas/catalog-v2.schema.json."""
    schema = CatalogFile.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/smogliazza/actio-workstation-manager/schemas/catalog-v2.schema.json",
        "title": "Workstation Manager catalog, format 2",
        **schema,
    }


@dataclass
class Catalog:
    components: dict[str, Component] = field(default_factory=dict)
    stacks: dict[str, Stack] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)  # component id -> file, for custom entries
    fingerprint: str = ""  # digest of every loaded catalog file, in load order


def load_catalog(extra_dirs: list[Path] | None = None) -> Catalog:
    catalog = Catalog()
    files = [BUNDLED]
    for directory in extra_dirs or []:
        files += sorted(directory.glob("*.yaml"))
    owners: dict[tuple[str, str], str] = {}  # (method, package) -> component id
    digest = hashlib.sha256()
    for path in files:
        try:
            raw = path.read_bytes()
            digest.update(hashlib.sha256(raw).digest())
            parsed = _parse_catalog(raw)
        except (OSError, ValidationError, WorkstationError) as exc:
            raise WorkstationError("catalog_invalid", f"{path}: {exc}") from exc
        for component in parsed.components:
            if component.id in catalog.components:
                raise WorkstationError("catalog_invalid", f"duplicate component {component.id} in {path}")
            for install in component.install:
                if not re.fullmatch(_PACKAGE[install.method], install.package):
                    raise WorkstationError("catalog_invalid", f"unsafe package name in {component.id}")
                # Ownership is recorded per package, so one package must belong to exactly one component.
                key = (install.method, install.package)
                if (owner := owners.setdefault(key, component.id)) != component.id:
                    raise WorkstationError(
                        "catalog_invalid",
                        f"{component.id} in {path} declares {install.method} package {install.package}, "
                        f"already declared by {owner}",
                    )
            catalog.components[component.id] = component
            if path != BUNDLED:
                catalog.sources[component.id] = str(path)
        for stack in parsed.stacks:
            if stack.id in catalog.stacks or not re.fullmatch(ID_PATTERN, stack.id):
                raise WorkstationError("catalog_invalid", f"duplicate or invalid stack {stack.id} in {path}")
            catalog.stacks[stack.id] = stack
    _check_references(catalog)
    catalog.fingerprint = digest.hexdigest()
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
        findings.append(
            Finding(
                "platform_incompatible",
                f"profile does not target {platform.distribution} {platform.release} {platform.architecture}",
            )
        )

    wanted: dict[str, list[str]] = {}
    methods: dict[str, str] = {}
    excluded: set[str] = set()
    for ref in profile.stacks:
        stack = catalog.stacks.get(ref.id)
        if stack is None:
            findings.append(Finding("component_unknown", f"unknown stack: {ref.id}"))
            continue
        if stack.version != ref.version:
            findings.append(
                Finding(
                    "stack_changed",
                    f"stack {ref.id}: profile has v{ref.version}, catalog has v{stack.version}",
                    "warning",
                )
            )
        for cid in sorted(set(ref.include) & set(ref.exclude)):
            findings.append(Finding("conflict", f"{cid} is both included and excluded in stack {ref.id}"))
        for cid in ref.exclude:
            if cid in stack.required:
                findings.append(Finding("conflict", f"{cid} is required by stack {ref.id} and cannot be excluded"))
            elif cid not in stack.recommended:
                where = "optional, so it is only installed if included" if cid in stack.optional else "not a member"
                findings.append(
                    Finding(
                        "exclude_ineffective", f"excluding {cid} from stack {ref.id} has no effect: {where}", "warning"
                    )
                )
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
            findings.append(
                Finding("platform_incompatible", f"{cid} is not listed for {platform.distribution} {platform.release}")
            )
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
