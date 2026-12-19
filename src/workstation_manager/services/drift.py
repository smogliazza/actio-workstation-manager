"""Comparing the machine with a profile (capture is in capture.py)."""

from __future__ import annotations

from dataclasses import replace

from ..adapters import Unreachable
from ..catalog import resolve
from ..domain import INSTALLED_BY_US, Finding
from . import settings
from .context import Context
from .inspection import Snapshot, ownership
from .profiles import get_profile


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
        plan = f"workstation plan {name}"
        if state.status == "missing":
            code = "inconsistent" if key in owned else "missing"
            findings.append(Finding(code, f"{cid} is not installed", remedy=plan))
        elif state.status == "partial":
            fix = "sudo dpkg --configure -a, then plan again"  # Workstation Manager never runs it itself
            findings.append(Finding("partial", f"{cid} is half-configured", remedy=fix))
        elif not snap.satisfies(state.version, item.constraints):
            try:
                best = snap.best(str(item.install.method), item.install.package, item.constraints)
            except Unreachable:
                best = None
            fixable = best is not None and snap.satisfies(best, item.constraints)
            fix = plan if fixable else "review the version constraint: no available version satisfies it"
            findings.append(
                Finding("version_mismatch", f"{cid}: {state.version} does not satisfy the profile", remedy=fix)
            )
    wanted = {(str(s.install.method), s.install.package) for s in selection.items}
    for key, record in owned.items():
        if key not in wanted and record.ownership == INSTALLED_BY_US:
            findings.append(
                Finding(
                    "no_longer_requested",
                    f"{record.component} was installed by us",
                    "warning",
                    f"workstation remove {record.component}, or workstation plan {name} --prune",
                )
            )
    return findings + [
        f if f.remedy else replace(f, remedy=f"workstation plan {name}") for f in settings.drift(ctx, selection)
    ]
