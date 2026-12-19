"""Façade over the use cases in `services/`, shared by the CLI and the web interface.

The method names and signatures are the interface the CLI, the web page and the tests rely on; the work happens in
one module per use case (docs/decisions/0024).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import document as doc
from .adapters import Adapter, Change
from .adapters.apt import AptAdapter
from .adapters.flatpak import FlatpakAdapter
from .adapters.mise import MiseAdapter
from .catalog import Catalog, Selection, load_catalog
from .domain import EXPERIMENTAL, Finding, Operation, Plan
from .modules import ConfigModule, all_modules
from .services import (
    Context,
    capture,
    diagnostics,
    drift,
    execution,
    inspection,
    migration,
    planning,
    profiles,
    removal,
    runs,
    settings,
    sources,
)
from .store import Store, default_home
from .system import Platform, Runner, SystemRunner, detect_platform

__all__ = ["EXPERIMENTAL", "Operation", "Plan", "Service"]


class Service:
    def __init__(
        self,
        home: Path | None = None,
        runner: Runner | None = None,
        platform: Platform | None = None,
        catalog_dirs: list[Path] | None = None,
    ) -> None:
        home = home or default_home()
        store = Store(home)
        runner = runner or SystemRunner()
        platform = platform or detect_platform(runner)
        custom = home / "catalog"
        local = ([custom] if custom.is_dir() else []) + (catalog_dirs or [])
        catalog = load_catalog(local, sources.recorded_in(store, home))
        adapters: list[Adapter] = [AptAdapter(runner), FlatpakAdapter(runner), MiseAdapter(runner)]
        modules = all_modules(runner)
        self.context = Context(home, store, runner, platform, catalog, {a.method: a for a in adapters}, modules, local)

    @property
    def home(self) -> Path:
        return self.context.home

    @property
    def store(self) -> Store:
        return self.context.store

    @property
    def runner(self) -> Runner:
        return self.context.runner

    @property
    def platform(self) -> Platform:
        return self.context.platform

    @property
    def catalog(self) -> Catalog:
        return self.context.catalog

    @property
    def adapters(self) -> dict[str, Adapter]:
        return self.context.adapters

    @property
    def modules(self) -> dict[str, ConfigModule]:
        return self.context.modules

    # -- profiles
    def get_profile(self, name: str) -> doc.Profile:
        return profiles.get_profile(self.context, name)

    def shown_profile(self, name: str) -> doc.Profile:
        return profiles.shown_profile(self.context, name)

    def keep_masked_secrets(self, profile: doc.Profile) -> doc.Profile:
        return profiles.keep_masked_secrets(self.context, profile)

    def save_profile(self, profile: doc.Profile, name: str | None = None, replace: bool = False) -> str:
        return profiles.save_profile(self.context, profile, name, replace)

    def create_profile(
        self,
        name: str,
        stacks: list[str],
        components: list[str],
        include: list[str] | None = None,
        replace: bool = False,
    ) -> str:
        return profiles.create_profile(self.context, name, stacks, components, include, replace)

    # -- import, export and planning
    def preview(self, profile: doc.Profile) -> tuple[Selection, list[dict[str, str]]]:
        return planning.preview(self.context, profile)

    def export_document(self, name: str, resolution: bool = True) -> doc.Profile:
        return planning.export_document(self.context, name, resolution)

    def export_with_omissions(
        self, name: str, resolution: bool = True, include_personal: bool = False
    ) -> tuple[doc.Profile, list[str]]:
        return planning.export_with_omissions(self.context, name, resolution, include_personal)

    def build_plan(self, name: str, prune: bool = False) -> Plan:
        return planning.build_plan(self.context, name, prune=prune)

    def load_plan(self, plan_id: str) -> Plan:
        return planning.load_plan(self.context, plan_id)

    # -- execution
    def apply(self, plan_id: str) -> Plan:
        """Execute a plan the caller has already shown to the user and had approved."""
        return execution.apply(self.context, plan_id)

    def removal(self, component: str) -> list[Change]:
        return removal.removal(self.context, component)

    def restorations(self, component: str) -> list[str]:
        """Settings `remove` would put back, as "key: note" lines (values masked)."""
        return [f"{r.key} ({r.module}) {note}" for r, note in settings.restorations(self.context, component)]

    def remove(self, component: str) -> list[str]:
        return execution.remove(self.context, component)

    # -- inspection, capture, drift and diagnostics
    def inspect(self) -> dict[str, Any]:
        return inspection.machine(self.context)

    def compatibility(self, profile: doc.Profile) -> list[migration.Compatibility]:
        return migration.report(self.context, profile)

    def select_profile(
        self,
        profile: doc.Profile,
        only: list[str] | None = None,
        exclude: list[str] | None = None,
        without_settings: bool = False,
        drop_incompatible: bool = False,
    ) -> tuple[doc.Profile, list[tuple[str, str]]]:
        return migration.select(self.context, profile, only, exclude, without_settings, drop_incompatible)

    def compare(self, left: doc.Profile, right: doc.Profile) -> list[migration.Difference]:
        return migration.compare(self.context, left, right)

    def capture_proposal(
        self, name: str, include: list[str], with_personal: bool = False, stacks: bool = True
    ) -> capture.Proposal:
        return capture.propose(self.context, name, include, with_personal, stacks)

    def save_proposal(self, proposal: capture.Proposal, replace: bool = False) -> str:
        return capture.save(self.context, proposal, replace)

    def capture(self, name: str, include: list[str], replace: bool = False, with_personal: bool = False) -> str:
        """Propose and save in one step, for callers that already showed the proposal (API, tests)."""
        return capture.save(self.context, capture.propose(self.context, name, include, with_personal), replace)

    def diff(self, name: str) -> list[Finding]:
        return drift.diff(self.context, name)

    def run(self, run_id: int) -> dict[str, Any]:
        return runs.run(self.context, run_id)

    def run_log(self, run_id: int, lines: int = 200) -> tuple[list[str] | None, bool]:
        return runs.log_tail(self.context, run_id, lines)

    def busy(self) -> bool:
        return runs.in_progress(self.context)

    def report(self, findings: list[Finding]) -> str:
        return diagnostics.report(self.context, findings)

    def catalog_sources(self) -> list[dict[str, Any]]:
        return self.store.catalog_sources()

    def prepare_source(
        self, name: str, url: str, commit: str, path: str = "catalog", allow_root: bool | None = None
    ) -> sources.Pending:
        return sources.prepare(self.context, name, url, commit, path, allow_root)

    def save_source(self, pending: sources.Pending) -> None:
        sources.save(self.context, pending)
        self.reload_catalog()

    def remove_source(self, name: str) -> None:
        sources.remove(self.context, name)
        self.reload_catalog()

    def reload_catalog(self) -> None:
        self.context.catalog = load_catalog(self.context.catalog_dirs, sources.recorded(self.context))

    def doctor(self) -> list[Finding]:
        return diagnostics.doctor(self.context)

    def write_report(self, path: Path, findings: list[Finding], force: bool = False) -> None:
        diagnostics.write_report(self.context, path, findings, force)
