"""What removing components would do, for `remove` and for pruning plans (decision 0045).

Only what Workstation Manager installed is ever removed, and only when the package tool would remove nothing else
(other than packages removed in the same step). Settings Workstation Manager changed are restored with the component.
"""

from __future__ import annotations

from ..catalog import Selection, ordered
from ..domain import INSTALLED_BY_US, SET_BY_US, Change
from ..errors import EXIT_BLOCKED, WorkstationError
from . import settings
from .context import Context
from .inspection import ownership


def removal(ctx: Context, component: str, together: frozenset[str] = frozenset()) -> list[Change]:
    """Package changes removing a component would make; refuses anything Workstation Manager did not install.

    `together` names other components removed in the same step: they may depend on this one, and the package tool
    may remove their packages too. A component whose package was preexisting but whose settings Workstation Manager
    changed can still be "removed": its settings are restored and the package stays (an empty list).
    """
    owned = ownership(ctx.store)
    record = next((r for r in owned.values() if r.component == component), None)
    if record is None or record.ownership != INSTALLED_BY_US:
        if settings.restorations(ctx, component):
            return []
        raise WorkstationError("not_removable", f"{component} was not installed by Workstation Manager")
    dependents = [
        r.component
        for r in owned.values()
        if r.component != component
        and r.component not in together
        and r.component in ctx.catalog.components
        and component in ordered(ctx.catalog, {r.component})
    ]
    if dependents:
        raise WorkstationError("not_removable", f"required by {', '.join(dependents)}", EXIT_BLOCKED)
    also = {r.package for r in owned.values() if r.component in together}
    changes = ctx.adapters[record.method].simulate_remove(record.package)
    if extra := [c.package for c in changes if c.package != record.package and c.package not in also]:
        raise WorkstationError("not_removable", f"would also change: {', '.join(extra)}", EXIT_BLOCKED)
    return changes


def candidates(ctx: Context, selection: Selection) -> list[str]:
    """Components the profile no longer asks for that Workstation Manager installed, or whose settings it changed;
    those that depend on others first, so they can be removed in this order."""
    wanted = {(str(s.install.method), s.install.package) for s in selection.items}
    selected = {s.component.id for s in selection.items}
    owned = ownership(ctx.store)
    found = {r.component for key, r in owned.items() if key not in wanted and r.ownership == INSTALLED_BY_US}
    found |= {
        r.component for r in settings.records(ctx).values() if r.ownership == SET_BY_US and r.component not in selected
    }
    return in_removal_order(ctx, found)


def in_removal_order(ctx: Context, components: set[str]) -> list[str]:
    """Those that depend on others first, otherwise by name; components no longer in the catalog last, by name."""
    remaining = components & set(ctx.catalog.components)
    needs = {c: set(ordered(ctx.catalog, {c})) - {c} for c in remaining}
    result: list[str] = []
    while remaining:
        # Components no remaining component depends on can go now.
        free = sorted(c for c in remaining if not any(c in needs[o] for o in remaining if o != c))
        result += free
        remaining -= set(free)
    return result + sorted(components - set(ctx.catalog.components))
