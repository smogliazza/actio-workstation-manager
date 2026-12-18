"""Use cases, one module each (docs/decisions/0024). The CLI and web interface reach them through `service.Service`.

Each use case takes a `Context` (shared dependencies) and observes the system through one `inspection.Snapshot`,
so a package, candidate or version comparison is queried at most once per use case.
"""

from .context import Context

__all__ = ["Context"]
