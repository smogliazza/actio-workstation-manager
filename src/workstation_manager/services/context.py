"""Dependencies shared by every use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..adapters import Adapter
from ..catalog import Catalog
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

    def source(self, component: str) -> str:
        """Catalog file that defines a custom component, or "bundled"."""
        return self.catalog.sources.get(component, "bundled")
