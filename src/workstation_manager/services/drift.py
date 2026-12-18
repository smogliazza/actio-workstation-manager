"""Comparing the machine with a profile, and capturing a profile from the machine."""

from __future__ import annotations

from ..catalog import resolve
from ..domain import INSTALLED_BY_US, Finding
from ..errors import WorkstationError
from . import settings
from .context import Context
from .inspection import Snapshot, machine, ownership
from .profiles import create_profile, get_profile


def diff(ctx: Context, name: str) -> list[Finding]:
    profile = get_profile(ctx, name)
    selection = resolve(profile, ctx.catalog, ctx.platform)
    findings = [f for f in selection.findings if f.severity == "error"]
    snap = Snapshot(ctx)
    states = snap.states(selection.items)
    owned = ownership(ctx.store)
    for item in selection.items:
        key = (str(item.install.method), item.install.package)
        cid, state = item.component.id, states[key]
        if state.status == "missing":
            code = "inconsistent" if key in owned else "missing"
            findings.append(Finding(code, f"{cid} is not installed"))
        elif state.status == "partial":
            findings.append(Finding("partial", f"{cid} is half-configured"))
        elif not snap.satisfies(state.version, item.constraints):
            findings.append(Finding("version_mismatch", f"{cid}: {state.version} does not satisfy the profile"))
    wanted = {(str(s.install.method), s.install.package) for s in selection.items}
    for key, record in owned.items():
        if key not in wanted and record.ownership == INSTALLED_BY_US:
            findings.append(Finding("no_longer_requested", f"{record.component} was installed by us", "warning"))
    return findings + settings.drift(ctx, selection)


def capture(ctx: Context, name: str, include: list[str], replace: bool = False) -> str:
    """Save a profile from an explicit selection of installed components."""
    found = [c for c in machine(ctx)["components"] if c["status"] == "installed"]
    present = {c["component"] for c in found}
    # The method it is installed with; the catalog's first method when several are present.
    methods: dict[str, str] = {}
    for c in found:
        default = ctx.catalog.components[c["component"]].install[0].method
        if c["method"] == default or c["component"] not in methods:
            methods[c["component"]] = c["method"]
    if not include:
        raise WorkstationError("nothing_selected", "select at least one component")
    if absent := [c for c in include if c not in present]:
        raise WorkstationError("component_unknown", f"not installed or not in catalog: {', '.join(absent)}")
    return create_profile(ctx, name, [], include, replace=replace, methods=methods)
