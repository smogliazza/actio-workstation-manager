"""Catalog loading and resolution of a profile into a concrete selection."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError, model_validator

from . import configuration as config
from .document import ID_PATTERN, Id, Model, ParameterName, ParameterValue, Profile, Text, load_data
from .errors import Finding, WorkstationError
from .system import Platform

_PACKAGE = {
    "apt": r"^[a-z0-9][a-z0-9+.-]*[a-z0-9+.]$",  # a trailing "-" would mean "remove" to apt-get
    "flatpak": r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$",
    "mise": r"^[a-z][a-z0-9-]{0,30}$",  # a tool of mise's registry, for example node
}
BUNDLED = Path(__file__).parent / "data" / "catalog.yaml"


CATALOG_VERSION = 3  # format of the bundled catalog; formats 1 and 2 still load (decisions 0028, 0031)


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
    "mise": {  # decision 0034; mise downloads runtimes from their upstream projects
        "source": "upstream-via-mise",
        "privileges": "user",
        "removal": "removes-runtime",
        "verification": "mise-list",
    },
}


class Install(Model):
    method: Literal["apt", "flatpak", "mise"]
    package: str
    source: Literal["ubuntu-archive", "flathub", "upstream-via-mise"]  # where the software comes from
    privileges: Literal["root", "user"]  # root: installed through sudo, package scripts run as root
    # what `workstation remove` leaves behind
    removal: Literal["keeps-configuration", "keeps-runtimes-and-data", "removes-runtime"]
    verification: Literal["dpkg-status", "flatpak-list", "mise-list"]  # how an install is confirmed afterwards

    @model_validator(mode="after")
    def _matches_method(self) -> Install:
        facts = METHOD_FACTS[self.method]
        if wrong := [k for k, v in facts.items() if getattr(self, k) != v]:
            raise ValueError(f"{self.method} entries must declare {', '.join(f'{k}: {facts[k]}' for k in wrong)}")
        return self


class Parameter(Model):
    """A parameter a component accepts in profiles (decision 0031). It must match what its module accepts."""

    name: ParameterName
    type: config.ParameterType
    scope: config.Scope
    sensitivity: config.Sensitivity  # personal and secret values are left out of exports (decision 0033)
    description: Annotated[Text, Field(min_length=1, max_length=200)]
    values: Annotated[list[Annotated[Text, Field(max_length=config.MAX_STRING)]], Field(max_length=50)] = []
    default: ParameterValue | None = None  # suggestion for editors; only values a profile sets are applied


class Configuration(Model):
    module: Literal["git-config", "login-shell", "default-editor", "docker-access"]
    parameters: Annotated[list[Parameter], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def _matches_module(self) -> Configuration:
        accepted = config.MODULES[self.module]
        names = [p.name for p in self.parameters]
        if len(names) != len(set(names)):
            raise ValueError("duplicate parameter name")
        for p in self.parameters:
            accepts = accepted.get(p.name)
            if accepts is None:
                raise ValueError(f"module {self.module} has no parameter {p.name}")
            if (p.type, p.scope) != (accepts.type, accepts.scope):
                raise ValueError(f"{p.name}: module {self.module} expects type {accepts.type}, scope {accepts.scope}")
            if config.SENSITIVITY_ORDER[p.sensitivity] < config.SENSITIVITY_ORDER[accepts.sensitivity]:
                raise ValueError(f"{p.name}: sensitivity must be at least {accepts.sensitivity}")
            if p.values and p.type != "string":
                raise ValueError(f"{p.name}: values are only allowed for strings")
            for value in p.values:
                if why := config.check_value(accepts, value):
                    raise ValueError(f"{p.name}: value {value!r}: {why}")
            if p.default is not None and (why := config.check_value(accepts, p.default, p.values)):
                raise ValueError(f"{p.name}: default: {why}")
        return self

    def parameter(self, name: str) -> Parameter | None:
        return next((p for p in self.parameters if p.name == name), None)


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
    configuration: Configuration | None = None  # format 3

    @model_validator(mode="after")
    def _login_shell_package(self) -> Component:
        if self.configuration and self.configuration.module == "login-shell":
            if not any(i.method == "apt" and i.package in config.LOGIN_SHELLS for i in self.install):
                raise ValueError(f"login-shell components must install one of {', '.join(sorted(config.LOGIN_SHELLS))}")
        if self.configuration and self.configuration.module == "docker-access":
            if not any(i.method == "apt" and i.package in config.DOCKER_PACKAGES for i in self.install):
                raise ValueError(
                    f"docker-access components must install one of {', '.join(sorted(config.DOCKER_PACKAGES))}"
                )
        if self.configuration and self.configuration.module == "default-editor":
            if not any(i.method == "apt" and i.package in config.EDITORS for i in self.install):
                raise ValueError(f"default-editor components must install one of {', '.join(sorted(config.EDITORS))}")
        return self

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
    """Catalog format 3, the one the bundled catalog uses and catalog-v3.schema.json describes."""

    schema_version: Literal[3]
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
    if version == 2:
        # Format 3 only added `configuration`; a format 2 file may not use it.
        components = data.get("components")
        if isinstance(components, list) and any(isinstance(c, dict) and "configuration" in c for c in components):
            raise WorkstationError("catalog_invalid", "configuration needs catalog format 3")
        installs = [i for c in components or [] if isinstance(c, dict) for i in c.get("install") or []]
        if any(isinstance(i, dict) and i.get("method") == "mise" for i in installs):
            raise WorkstationError("catalog_invalid", "the mise method needs catalog format 3")
        return CatalogFile.model_validate({**data, "schema_version": 3})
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
    return CatalogFile(schema_version=3, components=components, stacks=list(old.stacks))


def catalog_schema() -> dict[str, Any]:
    """JSON Schema of catalog format 3, as published in schemas/catalog-v3.schema.json."""
    schema = CatalogFile.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/smogliazza/actio-workstation-manager/schemas/catalog-v3.schema.json",
        "title": "Workstation Manager catalog, format 3",
        **schema,
    }


# Configuration modules that change the system as root (the login shell, through sudo usermod).
ROOT_MODULES = frozenset({"login-shell", "docker-access"})
SOURCE_NAME = r"^[a-z][a-z0-9-]{0,30}$"


def root_needs(component: Component) -> list[str]:
    """What in a component runs as root: its root installs and settings (decision 0041)."""
    needs = [f"{i.method} package {i.package}" for i in component.install if i.privileges == "root"]
    if component.configuration and component.configuration.module in ROOT_MODULES:
        needs.append(f"{component.configuration.module} settings")
    return needs


@dataclass(frozen=True)
class RemoteSource:
    """A remote catalog source as recorded in local state (decision 0040)."""

    name: str
    commit: str
    allow_root: bool
    directory: Path  # the copied files: <state>/catalogs/<name>/<commit>
    files: dict[str, str]  # file name -> SHA-256 recorded when the source was added or updated

    @property
    def label(self) -> str:
        return f"remote:{self.name}@{self.commit[:7]}"


@dataclass
class Catalog:
    components: dict[str, Component] = field(default_factory=dict)
    stacks: dict[str, Stack] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)  # component id -> file or remote label, for non-bundled
    fingerprint: str = ""  # digest of every loaded catalog file, in load order
    user_only: set[str] = field(default_factory=set)  # components from remote sources without the root grant
    problems: list[Finding] = field(default_factory=list)  # remote sources that could not be loaded


def _add_file(
    catalog: Catalog, owners: dict[tuple[str, str], str], raw: bytes, where: str, source: str | None
) -> list[str]:
    """Add one catalog file; raises WorkstationError on any problem. Returns the component ids it added."""
    try:
        parsed = _parse_catalog(raw)
    except (ValidationError, WorkstationError) as exc:
        raise WorkstationError("catalog_invalid", f"{where}: {exc}") from exc
    added = []
    for component in parsed.components:
        if component.id in catalog.components:
            raise WorkstationError("catalog_invalid", f"duplicate component {component.id} in {where}")
        for install in component.install:
            if not re.fullmatch(_PACKAGE[install.method], install.package):
                raise WorkstationError("catalog_invalid", f"unsafe package name in {component.id}")
            # Ownership is recorded per package, so one package must belong to exactly one component.
            key = (install.method, install.package)
            if (owner := owners.setdefault(key, component.id)) != component.id:
                raise WorkstationError(
                    "catalog_invalid",
                    f"{component.id} in {where} declares {install.method} package {install.package}, "
                    f"already declared by {owner}",
                )
        catalog.components[component.id] = component
        added.append(component.id)
        if source is not None:
            catalog.sources[component.id] = source
    for stack in parsed.stacks:
        if stack.id in catalog.stacks or not re.fullmatch(ID_PATTERN, stack.id):
            raise WorkstationError("catalog_invalid", f"duplicate or invalid stack {stack.id} in {where}")
        catalog.stacks[stack.id] = stack
    return added


def read_source(source: RemoteSource) -> list[tuple[str, bytes]]:
    """The source's copied files, checked against the digests recorded in local state. Raises WorkstationError."""
    found = []
    for name, digest in sorted(source.files.items()):
        try:
            raw = (source.directory / name).read_bytes()
        except OSError as exc:
            raise WorkstationError("catalog_source_invalid", f"{name}: {exc.strerror}") from exc
        if hashlib.sha256(raw).hexdigest() != digest:
            raise WorkstationError("catalog_source_invalid", f"{name} changed since the source was added")
        found.append((name, raw))
    extra = (
        {p.name for p in source.directory.glob("*.yaml")} - set(source.files) if source.directory.is_dir() else set()
    )
    if extra:
        raise WorkstationError("catalog_source_invalid", f"unexpected files {sorted(extra)}")
    return found


def add_source(
    catalog: Catalog, owners: dict[tuple[str, str], str], source: RemoteSource, files: list[tuple[str, bytes]]
) -> None:
    """Add a remote source's files all or nothing; raises WorkstationError and leaves the catalog unchanged."""
    saved = (dict(catalog.components), dict(catalog.stacks), dict(catalog.sources), dict(owners))
    try:
        added: list[str] = []
        for name, raw in files:
            added += _add_file(catalog, owners, raw, f"{source.label}/{name}", source.label)
        _check_references(catalog)
    except WorkstationError:
        catalog.components, catalog.stacks, catalog.sources = saved[0], saved[1], saved[2]
        owners.clear()
        owners.update(saved[3])
        raise
    if not source.allow_root:
        catalog.user_only |= set(added)


def load_catalog(extra_dirs: list[Path] | None = None, remote: list[RemoteSource] | None = None) -> Catalog:
    """Bundled catalog, then local directories (any problem is an error), then remote sources by name (a source
    with a problem is left out and reported in `problems`, decision 0041)."""
    catalog = Catalog()
    files = [BUNDLED]
    for directory in extra_dirs or []:
        files += sorted(directory.glob("*.yaml"))
    owners: dict[tuple[str, str], str] = {}  # (method, package) -> component id
    digest = hashlib.sha256()
    for path in files:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise WorkstationError("catalog_invalid", f"{path}: {exc}") from exc
        digest.update(hashlib.sha256(raw).digest())
        _add_file(catalog, owners, raw, str(path), None if path == BUNDLED else str(path))
    _check_references(catalog)
    for source in sorted(remote or [], key=lambda s: s.name):
        try:
            add_source(catalog, owners, source, read_source(source))
        except WorkstationError as exc:
            catalog.problems.append(
                Finding("catalog_source_invalid", f"catalog source {source.name} is disabled: {exc.message}")
            )
            continue
        # The grant is part of the fingerprint: a plan made before it changed is refused (catalog_changed).
        digest.update(f"{source.name}\0{source.commit}\0{int(source.allow_root)}".encode())
        for name in sorted(source.files):
            digest.update(bytes.fromhex(source.files[name]))
    catalog.fingerprint = digest.hexdigest()
    return catalog


MAX_SOURCE_FILES = 50  # limits for a remote source, checked by check_catalog too (decision 0040)
MAX_SOURCE_FILE = 256 * 1024


@dataclass
class CheckResult:
    files: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    stacks: list[str] = field(default_factory=list)
    root: dict[str, list[str]] = field(default_factory=dict)  # needs the root grant (decision 0041)

    @property
    def ok(self) -> bool:
        return not self.problems


def check_catalog(paths: list[Path]) -> CheckResult:
    """Validate catalog files or folders (their *.yaml) as a remote source would be loaded after the bundled catalog
    (decision 0042). Collects every problem it can instead of stopping at the first; reads nothing else."""
    result = CheckResult()
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            found = sorted(path.glob("*.yaml"))
            if not found:
                result.problems.append(f"{path}: no *.yaml files")
            files += found
        elif path.is_file():
            files.append(path)
        else:
            result.problems.append(f"{path}: not found")
    if len(files) > MAX_SOURCE_FILES:
        result.problems.append(f"{len(files)} files: a catalog source may have at most {MAX_SOURCE_FILES}")
    catalog = load_catalog()
    bundled = set(catalog.components)
    owners: dict[tuple[str, str], str] = {
        (str(i.method), i.package): c.id for c in catalog.components.values() for i in c.install
    }
    for path in files:
        result.files.append(str(path))
        try:
            raw = path.read_bytes()
        except OSError as exc:
            result.problems.append(f"{path}: {exc.strerror}")
            continue
        if len(raw) > MAX_SOURCE_FILE:
            result.problems.append(f"{path}: larger than {MAX_SOURCE_FILE // 1024} KiB")
            continue
        before = (dict(catalog.components), dict(catalog.stacks), dict(owners))
        try:
            _add_file(catalog, owners, raw, str(path), str(path))
        except WorkstationError as exc:
            catalog.components, catalog.stacks = before[0], before[1]
            owners.clear()
            owners.update(before[2])
            result.problems.append(exc.message)
    try:
        _check_references(catalog)
    except WorkstationError as exc:
        result.problems.append(exc.message)
    result.components = sorted(set(catalog.components) - bundled)
    result.stacks = sorted(s for s, stack in catalog.stacks.items() if s not in load_catalog().stacks)
    result.root = {cid: needs for cid in result.components if (needs := root_needs(catalog.components[cid]))}
    return result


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
    parameters: dict[str, ParameterValue] = field(default_factory=dict)  # validated values from the profile


def check_parameters(profile: Profile, catalog: Catalog) -> list[Finding]:
    """Check every parameter value against the catalog's declaration and its module (decision 0031)."""
    findings: list[Finding] = []
    exclusive: dict[tuple[str, str], list[str]] = {}
    for item in profile.components:
        component = catalog.components.get(item.id)
        if component is None or not item.parameters:
            continue
        configuration = component.configuration
        for name, value in item.parameters.items():
            spec = configuration.parameter(name) if configuration else None
            if configuration is None or spec is None:
                findings.append(Finding("parameter_unknown", f"{item.id} has no parameter {name}"))
                continue
            accepts = config.MODULES[configuration.module][name]
            if why := config.check_value(accepts, value, spec.values):
                findings.append(Finding("parameter_invalid", f"{item.id}.{name}: {why}"))
            elif accepts.exclusive and value is True:
                exclusive.setdefault((configuration.module, name), []).append(item.id)
    for (_, name), owners in sorted(exclusive.items()):
        if len(owners) > 1:
            findings.append(Finding("parameter_conflict", f"only one component may set {name}: {', '.join(owners)}"))
    return findings


def export_parameters(
    profile: Profile, catalog: Catalog, include_personal: bool
) -> tuple[dict[str, dict[str, ParameterValue]], list[str]]:
    """Parameter values an export may carry, per component, and the `component.parameter` names left out.

    Secret values are never exported; personal ones only with `include_personal` (decision 0033). A parameter the
    catalog does not declare has no known sensitivity, so it is left out as well.
    """
    kept: dict[str, dict[str, ParameterValue]] = {}
    omitted: list[str] = []
    for item in profile.components:
        component = catalog.components.get(item.id)
        configuration = component.configuration if component else None
        for name, value in item.parameters.items():
            spec = configuration.parameter(name) if configuration else None
            allowed = spec is not None and (
                spec.sensitivity == "public" or (spec.sensitivity == "personal" and include_personal)
            )
            if allowed:
                kept.setdefault(item.id, {})[name] = value
            else:
                omitted.append(f"{item.id}.{name}")
    return kept, omitted


def reasons(profile: Profile, catalog: Catalog) -> dict[str, list[str]]:
    """Why each component would be installed: selected directly, a stack member, or needed by another component."""
    why: dict[str, list[str]] = {}
    for ref in profile.stacks:
        stack = catalog.stacks.get(ref.id)
        if stack is None:
            continue
        members = [(c, "required") for c in stack.required]
        members += [(c, "recommended") for c in stack.recommended if c not in ref.exclude]
        members += [(c, "included") for c in ref.include if c in stack.optional]
        for cid, role in members:
            why.setdefault(cid, []).append(f"stack {ref.id} ({role})")
    for item in profile.components:
        why.setdefault(item.id, []).append("selected")
    queue = list(why)
    while queue:
        cid = queue.pop(0)
        component = catalog.components.get(cid)
        for dep in component.dependencies if component else []:
            reason = f"needed by {cid}"
            if dep not in why:
                why[dep] = []
                queue.append(dep)
            if reason not in why[dep]:
                why[dep].append(reason)
    return why


@dataclass
class Selection:
    items: list[Selected]
    findings: list[Finding]


def resolve(profile: Profile, catalog: Catalog, platform: Platform) -> Selection:
    findings: list[Finding] = check_parameters(profile, catalog)
    parameters = {item.id: dict(item.parameters) for item in profile.components if item.parameters}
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
        items.append(Selected(component, install, tuple(constraints), parameters.get(cid, {})))
    return Selection(items, findings)
