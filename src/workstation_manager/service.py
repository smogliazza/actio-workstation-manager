"""Application use cases, shared by the CLI and the web interface."""

from __future__ import annotations

import fcntl
import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import document as doc
from .adapters import Adapter, Change, PackageState, Request, Unreachable
from .adapters.apt import AptAdapter
from .adapters.flatpak import FlatpakAdapter
from .catalog import Catalog, Selected, Selection, load_catalog, ordered, resolve
from .errors import EXIT_BLOCKED, EXIT_EXECUTION, Finding, WorkstationError, has_errors
from .store import Store, default_home, now
from .system import Platform, Runner, SystemRunner, detect_platform, satisfies


@dataclass(frozen=True)
class Operation:
    action: str
    method: str
    package: str
    version: str
    component: str
    source: str = "bundled"  # catalog file of a custom component


@dataclass
class Plan:
    profile: str
    recommends: bool
    operations: list[Operation] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)  # includes transitive dependencies
    satisfied: list[Operation] = field(default_factory=list)
    adopt: list[Operation] = field(default_factory=list)  # satisfied, not yet recorded: apply records them
    deferred: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    digest: str = ""

    @property
    def plan_id(self) -> str:
        return self.digest[:12]

    @property
    def blocked(self) -> bool:
        return has_errors(self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "plan_id": self.plan_id, "blocked": self.blocked}


EXPERIMENTAL = {"flatpak"}  # install methods outside the supported feature matrix (docs/decisions/0022)


class Service:
    def __init__(
        self,
        home: Path | None = None,
        runner: Runner | None = None,
        platform: Platform | None = None,
        catalog_dirs: list[Path] | None = None,
    ) -> None:
        self.home = home or default_home()
        self.store = Store(self.home)
        self.runner = runner or SystemRunner()
        self.platform = platform or detect_platform(self.runner)
        custom = self.home / "catalog"
        self.catalog: Catalog = load_catalog(([custom] if custom.is_dir() else []) + (catalog_dirs or []))
        adapters: list[Adapter] = [AptAdapter(self.runner), FlatpakAdapter(self.runner)]
        self.adapters = {a.method: a for a in adapters}

    # -- profiles ---------------------------------------------------------

    def get_profile(self, name: str) -> doc.Profile:
        stored = self.store.profile(name)
        if stored is None:
            raise WorkstationError("profile_unknown", f"no saved profile named {name!r}")
        return doc.parse_profile(stored.encode(), "json")

    def save_profile(self, profile: doc.Profile, name: str | None = None, replace: bool = False) -> str:
        final = name or profile.metadata.name
        # Validate a --name override with the same rules as the document itself.
        data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
        data["metadata"] = {**data["metadata"], "name": final}
        stored = doc.parse_profile(json.dumps(data).encode(), "json")
        if self.store.profile(final) is not None and not replace:
            raise WorkstationError("profile_exists", f"{final!r} exists; use --name or --replace")
        self.store.save_profile(final, doc.dump_profile(stored, "json"))
        return final

    def create_profile(
        self,
        name: str,
        stacks: list[str],
        components: list[str],
        include: list[str] | None = None,
        replace: bool = False,
    ) -> str:
        unknown = [s for s in stacks if s not in self.catalog.stacks]
        unknown += [c for c in components if c not in self.catalog.components]
        if unknown:
            raise WorkstationError("component_unknown", f"not in the catalog: {', '.join(unknown)}")
        include = include or []
        optional = {o for s in stacks for o in self.catalog.stacks[s].optional}
        if stray := [i for i in include if i not in optional]:
            raise WorkstationError("component_unknown", f"not optional in these stacks: {', '.join(stray)}")
        data: dict[str, Any] = {
            "schema_version": 1,
            "kind": "profile",
            "metadata": {"name": name},
            "target": {
                "distributions": [{"id": self.platform.distribution, "releases": [self.platform.release]}],
                "architectures": [self.platform.architecture],
            },
            "stacks": [
                {
                    "id": s,
                    "version": self.catalog.stacks[s].version,
                    "include": [i for i in include if i in self.catalog.stacks[s].optional],
                }
                for s in stacks
            ],
            "components": [{"id": c} for c in components],
        }
        return self.save_profile(doc.parse_profile(json.dumps(data).encode(), "json"), replace=replace)

    def _states(self, items: list[Selected]) -> dict[tuple[str, str], PackageState]:
        states: dict[tuple[str, str], PackageState] = {}
        for method, adapter in self.adapters.items():
            packages = [s.install.package for s in items if s.install.method == method]
            for package, state in adapter.inspect(packages).items():
                states[method, package] = state
        return states

    def preview(self, profile: doc.Profile) -> tuple[Selection, list[dict[str, str]]]:
        """Everything an import checks, without changing anything."""
        selection = resolve(profile, self.catalog, self.platform)
        states = self._states(selection.items)
        snapshot = {c.id: c.installed_version for c in profile.resolution.components} if profile.resolution else {}
        rows = []
        for item in selection.items:
            cid, method, package = item.component.id, item.install.method, item.install.package
            state = states[method, package]
            adapter = self.adapters[method]
            if state.note:
                selection.findings.append(Finding("package_note", f"{cid}: {state.note}", "warning"))
            if state.status == "installed":
                if not all(satisfies(self.runner, state.version, c) for c in item.constraints):
                    selection.findings.append(
                        Finding("version_mismatch", f"{cid} {state.version} does not satisfy the profile", "warning")
                    )
            elif reason := adapter.unavailable_reason():
                selection.findings.append(Finding("adapter_unavailable", f"{cid}: {reason}", "warning"))
            else:
                try:
                    candidate = adapter.candidate(package)
                except Unreachable as exc:
                    selection.findings.append(
                        Finding("source_unreachable", f"{cid}: cannot check availability: {exc}", "warning")
                    )
                    candidate = ""
                if candidate is None:
                    selection.findings.append(Finding("dependency_missing", f"{cid}: {package} is not available"))
                elif not all(satisfies(self.runner, candidate, c) for c in item.constraints):
                    selection.findings.append(
                        Finding("version_unavailable", f"{cid}: candidate {candidate} does not satisfy the profile")
                    )
            if cid in snapshot and state.status == "installed" and snapshot[cid] != state.version:
                selection.findings.append(
                    Finding("snapshot_differs", f"{cid}: source had {snapshot[cid]}, here {state.version}", "warning")
                )
            rows.append(
                {
                    "component": cid,
                    "method": method,
                    "package": package,
                    "status": state.status,
                    "installed": state.version,
                    "source": self.catalog.sources.get(cid, "bundled"),
                }
            )
        for method in sorted({i.install.method for i in selection.items}):
            if warning := self.adapters[method].freshness_warning():
                selection.findings.append(Finding("package_lists_stale", warning, "warning"))
        if any(i.install.method in EXPERIMENTAL for i in selection.items):
            selection.findings.append(
                Finding(
                    "experimental", "Flatpak support is experimental: not yet verified against real Flatpak", "warning"
                )
            )
        return selection, rows

    def export_document(self, name: str, resolution: bool = True) -> doc.Profile:
        profile = self.get_profile(name)
        data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
        data.pop("resolution", None)
        if resolution:
            items = resolve(profile, self.catalog, self.platform).items
            states = self._states(items)
            found = [
                {
                    "id": s.component.id,
                    "installed_version": states[s.install.method, s.install.package].version,
                    "depends_on": list(s.component.dependencies),
                }
                for s in items
                if states[s.install.method, s.install.package].status == "installed"
            ]
            if found:
                data["resolution"] = {"components": found}
        return doc.parse_profile(json.dumps(data).encode(), "json")

    # -- planning and execution ------------------------------------------

    def build_plan(self, name: str) -> Plan:
        profile = self.get_profile(name)
        selection, _ = self.preview(profile)
        recommends = profile.preferences.install_recommends
        plan = Plan(name, recommends, findings=list(selection.findings))
        if plan.blocked:
            return plan
        states = self._states(selection.items)
        for item in selection.items:
            method, package = item.install.method, item.install.package
            cid, state, adapter = item.component.id, states[method, package], self.adapters[method]
            source = self.catalog.sources.get(cid, "bundled")
            meets = state.status == "installed" and all(
                satisfies(self.runner, state.version, c) for c in item.constraints
            )
            if meets:
                plan.satisfied.append(Operation("keep", method, package, state.version, cid, source))
                continue
            if reason := adapter.unavailable_reason():
                plan.deferred.append(f"{cid}: {reason}")
                continue
            try:
                version = adapter.candidate(package)
            except Unreachable as exc:
                plan.deferred.append(f"{cid}: cannot reach the {method} source: {exc}")
                continue
            if version is None:  # preview already covers missing packages
                plan.findings.append(Finding("dependency_missing", f"{cid}: {package} is not available"))
                continue
            if not all(satisfies(self.runner, version, c) for c in item.constraints):
                plan.findings.append(Finding("version_unavailable", f"{cid}: {version} does not satisfy the profile"))
                continue
            action = "install" if state.status == "missing" else "upgrade"
            if state.status == "partial":
                message = f"{package} is half-configured; fix it with dpkg first"
                plan.findings.append(Finding("partial_install", message))
            plan.operations.append(Operation(action, method, package, version, cid, source))
        if not plan.blocked:
            for kind, adapter in self.adapters.items():
                requests = [Request(o.package, o.version) for o in plan.operations if o.method == kind]
                if requests:
                    plan.changes += adapter.simulate(requests, recommends)
        managed = self.store.managed()
        plan.adopt = [o for o in plan.satisfied if (o.method, o.package) not in managed]
        for change in plan.changes:
            if change.action == "remove":
                plan.findings.append(Finding("would_remove", f"APT would remove {change.package}"))
        body = {
            "profile": doc.dump_profile(profile, "json"),
            "operations": [asdict(o) for o in plan.operations],
            "changes": [asdict(c) for c in plan.changes],
            "satisfied": [asdict(o) for o in plan.satisfied],
            "deferred": plan.deferred,
        }
        plan.digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if not plan.blocked:
            self.store.save_plan(plan.plan_id, name, {"digest": plan.digest, "catalog": self.catalog.fingerprint})
        return plan

    def load_plan(self, plan_id: str) -> Plan:
        """Rebuild a saved plan and refuse it if anything changed since it was shown."""
        saved = self.store.plan(plan_id)
        if saved is None:
            raise WorkstationError("plan_unknown", f"no plan {plan_id!r}; run 'workstation plan' first")
        profile, body = saved
        if body.get("catalog", self.catalog.fingerprint) != self.catalog.fingerprint:
            raise WorkstationError(
                "catalog_changed",
                "the catalog differs from the one this plan was made with (a catalog file changed, or --catalog "
                "options differ); run 'workstation plan' again with the catalog you want",
                EXIT_BLOCKED,
            )
        plan = self.build_plan(profile)
        if plan.blocked or plan.digest != body["digest"]:
            raise WorkstationError("plan_stale", "the system or profile changed; create a new plan", EXIT_BLOCKED)
        return plan

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with (self.home / "lock").open("w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkstationError("busy", "another run is in progress", EXIT_BLOCKED) from exc
            yield

    @contextmanager
    def _logfile(self, action: str) -> Iterator[Any]:
        logs = self.home / "logs"
        logs.mkdir(mode=0o700, exist_ok=True)
        path = logs / f"{now().replace(':', '')}-{action}.log"
        with path.open("a", encoding="utf-8") as handle:
            path.chmod(0o600)
            yield handle

    def apply(self, plan_id: str) -> Plan:
        """Execute a plan the caller has already shown to the user and had approved."""
        with self._locked():
            plan = self.load_plan(plan_id)
            run = self.store.start_run("apply", plan_id)
            try:
                self._apply(plan, plan_id, run)
            except BaseException:
                self.store.finish_run(run, "failed")
                raise
            self.store.finish_run(run, "success")
        return plan

    def _apply(self, plan: Plan, plan_id: str, run: int) -> None:
        adopt = {(o.method, o.package) for o in plan.adopt}
        for op in plan.satisfied:
            self.store.record(op.component, op.method, op.package, "preexisting", op.version)
            if (op.method, op.package) in adopt:
                self.store.record_operation(
                    run, op.component, op.method, op.package, "adopt", op.version, op.version, "success"
                )
        pending = list(plan.operations)
        with self._logfile("apply") as log:
            for method, adapter in self.adapters.items():
                ops = [o for o in pending if o.method == method]
                if not ops:
                    continue
                before = adapter.inspect([o.package for o in ops])
                code = adapter.install([Request(o.package, o.version) for o in ops], plan.recommends, log)
                after = adapter.inspect([o.package for o in ops])
                for op in ops:
                    pending.remove(op)
                    state = after[op.package]
                    installed = state.status == "installed"
                    if installed:
                        owner = "installed_by_us" if op.action == "install" else "preexisting"
                        self.store.record(op.component, method, op.package, owner, state.version)
                    self.store.record_operation(
                        run,
                        op.component,
                        method,
                        op.package,
                        op.action,
                        before[op.package].version,
                        state.version,
                        "success" if installed else "failed",
                    )
                failed = [o.package for o in ops if after[o.package].status != "installed"]
                if code != 0 or failed:
                    for op in pending:  # later install methods never ran
                        self.store.record_operation(
                            run, op.component, op.method, op.package, op.action, "", "", "not_run"
                        )
                    audit = self.runner.run(["dpkg", "--audit"]).out.strip()
                    raise WorkstationError(
                        "execution_failed",
                        f"{method} exited with {code}; not installed: {', '.join(failed) or 'none'}. "
                        f"Nothing was rolled back. Log: {log.name}" + (f"\n{audit}" if audit else ""),
                        EXIT_EXECUTION,
                    )

    # -- removal ----------------------------------------------------------

    def removal(self, component: str) -> list[Change]:
        row = next((r for r in self.store.managed().values() if r["component"] == component), None)
        if row is None or row["ownership"] != "installed_by_us":
            raise WorkstationError("not_removable", f"{component} was not installed by Workstation Manager")
        dependents = [
            r["component"]
            for r in self.store.managed().values()
            if r["component"] != component
            and r["component"] in self.catalog.components
            and component in ordered(self.catalog, {r["component"]})
        ]
        if dependents:
            raise WorkstationError("not_removable", f"required by {', '.join(dependents)}", EXIT_BLOCKED)
        changes = self.adapters[row["method"]].simulate_remove(row["package"])
        if extra := [c.package for c in changes if c.package != row["package"]]:
            raise WorkstationError("not_removable", f"would also change: {', '.join(extra)}", EXIT_BLOCKED)
        return changes

    def remove(self, component: str) -> None:
        with self._locked():
            if not self.removal(component):
                raise WorkstationError("not_removable", f"{component} is not installed")
            row = next(r for r in self.store.managed().values() if r["component"] == component)
            adapter, package = self.adapters[row["method"]], row["package"]
            run = self.store.start_run("remove", component)
            outcome, after = "failed", row["version"]
            try:
                with self._logfile("remove") as log:
                    code = adapter.remove(package, log)
                state = adapter.inspect([package])[package]
                after = state.version if state.status != "missing" else ""
                if code == 0 and state.status == "missing":
                    outcome = "success"
                    self.store.forget(row["method"], package)
            finally:
                self.store.record_operation(
                    run, component, row["method"], package, "remove", row["version"], after, outcome
                )
                self.store.finish_run(run, outcome)
            if outcome != "success":
                raise WorkstationError("execution_failed", f"could not remove {component}", EXIT_EXECUTION)

    # -- inspection, capture and drift ------------------------------------

    def inspect(self) -> dict[str, Any]:
        """Classify what is on this machine. Read-only."""
        items = [Selected(c, i, ()) for c in self.catalog.components.values() for i in c.install]
        states = self._states(items)
        managed = self.store.managed()
        components = []
        for item in items:
            key = (item.install.method, item.install.package)
            state = states[key]
            if state.status == "missing":
                continue
            row = managed.get(key)
            components.append(
                {
                    "component": item.component.id,
                    "status": state.status,
                    "version": state.version,
                    "ownership": row["ownership"] if row else "unmanaged",
                }
            )
        known = {(str(i.install.method), i.install.package) for i in items}
        unrecognized = [
            f"{method}:{package}"
            for method, adapter in self.adapters.items()
            for package in adapter.manual_packages()
            if (method, package) not in known
        ]
        return {
            "platform": asdict(self.platform),
            "components": sorted(components, key=lambda c: c["component"]),
            "unrecognized": sorted(unrecognized),
        }

    def capture(self, name: str, include: list[str], replace: bool = False) -> str:
        """Save a profile from an explicit selection of installed components."""
        present = {c["component"] for c in self.inspect()["components"] if c["status"] == "installed"}
        if not include:
            raise WorkstationError("nothing_selected", "select at least one component")
        if absent := [c for c in include if c not in present]:
            raise WorkstationError("component_unknown", f"not installed or not in catalog: {', '.join(absent)}")
        return self.create_profile(name, [], include, replace=replace)

    def diff(self, name: str) -> list[Finding]:
        profile = self.get_profile(name)
        selection = resolve(profile, self.catalog, self.platform)
        findings = [f for f in selection.findings if f.severity == "error"]
        states = self._states(selection.items)
        managed = self.store.managed()
        for item in selection.items:
            key = (item.install.method, item.install.package)
            cid, state = item.component.id, states[key]
            if state.status == "missing":
                code = "inconsistent" if key in managed else "missing"
                findings.append(Finding(code, f"{cid} is not installed"))
            elif state.status == "partial":
                findings.append(Finding("partial", f"{cid} is half-configured"))
            elif not all(satisfies(self.runner, state.version, c) for c in item.constraints):
                findings.append(Finding("version_mismatch", f"{cid}: {state.version} does not satisfy the profile"))
        wanted = {(str(s.install.method), s.install.package) for s in selection.items}
        for owned, row in managed.items():
            if owned not in wanted and row["ownership"] == "installed_by_us":
                findings.append(Finding("no_longer_requested", f"{row['component']} was installed by us", "warning"))
        return findings

    def doctor(self) -> list[Finding]:
        findings = []
        for tool in ("apt-get", "apt-cache", "dpkg-query", "sudo"):
            if self.runner.run([tool, "--version"]).code != 0:
                findings.append(Finding("tool_missing", f"{tool} is not usable"))
        if audit := self.runner.run(["dpkg", "--audit"]).out.strip():
            findings.append(Finding("dpkg_audit", audit))
        if reason := self.adapters["flatpak"].unavailable_reason():
            findings.append(Finding("flatpak", f"{reason} (Flatpak support is experimental)", "warning"))
        if not any(c.supports(self.platform) for c in self.catalog.components.values()):
            findings.append(Finding("platform_untested", "no catalog entry lists this distribution release"))
        return findings
