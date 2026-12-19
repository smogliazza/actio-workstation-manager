"""Dependencies shared by every use case."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..adapters import Adapter
from ..catalog import Catalog
from ..modules import ConfigModule
from ..store import Store
from ..system import Platform, Runner


@dataclass
class Context:
    home: Path
    store: Store
    runner: Runner
    platform: Platform
    catalog: Catalog
    adapters: dict[str, Adapter]
    modules: dict[str, ConfigModule] = field(default_factory=dict)  # configuration modules by name
    catalog_dirs: list[Path] = field(default_factory=list)  # local catalog directories, in load order

    def source(self, component: str) -> str:
        """Where a component comes from: "bundled", a local catalog file, or "remote:<name>@<commit>"."""
        return self.catalog.sources.get(component, "bundled")
