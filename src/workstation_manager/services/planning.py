"""Import preview, export with resolution, planning and plan recheck."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

from .. import document as doc
from ..adapters import Unreachable
from ..catalog import Selection, export_parameters, reasons, resolve, root_needs
from ..domain import EXPERIMENTAL, Change, Finding, Operation, Plan, Request, has_errors
from ..errors import EXIT_BLOCKED, WorkstationError
from . import removal, settings
from .context import Context
from .inspection import Snapshot, ownership
from .profiles import get_profile


def preview(ctx: Context, profile: doc.Profile, snap: Snapshot | None = None) -> tuple[Selection, list[dict[str, str]]]:
    """Everything an import checks, without changing anything."""
    snap = snap or Snapshot(ctx)
    selection = resolve(profile, ctx.catalog, ctx.platform)
    selection.findings += untrusted_root(ctx, [i.component.id for i in selection.items])
    states = snap.states(selection.items)
    snapshot = {c.id: c.installed_version for c in profile.resolution.components} if profile.resolution else {}
    rows = []
    why = reasons(profile, ctx.catalog)
    for item in selection.items:
        cid, method, package = item.component.id, item.install.method, item.install.package
        state = states[method, package]
        if state.note:
            selection.findings.append(Finding("package_note", f"{cid}: {state.note}", "warning"))
        if state.status == "installed":
            if not snap.satisfies(state.version, item.constraints):
                selection.findings.append(
                    Finding("version_mismatch", f"{cid} {state.version} does not satisfy the profile", "warning")
                )
        elif reason := snap.unavailable(method):
            selection.findings.append(Finding("adapter_unavailable", f"{cid}: {reason}", "warning"))
        else:
            try:
                candidate = snap.best(method, package, item.constraints)
            except Unreachable as exc:
                selection.findings.append(
                    Finding("source_unreachable", f"{cid}: cannot check availability: {exc}", "warning")
                )
                candidate = ""
            if candidate is None:
                selection.findings.append(Finding("dependency_missing", f"{cid}: {package} is not available"))
            elif not snap.satisfies(candidate, item.constraints):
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
                "source": ctx.source(cid),
                "reason": "; ".join(why.get(cid, [])),
            }
        )
    for method in sorted({i.install.method for i in selection.items}):
        if not ctx.adapters[method].capabilities.package_lists:
            continue
        if warning := ctx.adapters[method].freshness_warning():
            selection.findings.append(Finding("package_lists_stale", warning, "warning"))
    if experimental := sorted({str(i.install.method) for i in selection.items} & EXPERIMENTAL):
        labels = " and ".join(ctx.adapters[m].capabilities.label for m in experimental)
        selection.findings.append(
            Finding("experimental", f"{labels} support is experimental: not yet verified on a real system", "warning")
        )
    return selection, rows


def untrusted_root(ctx: Context, components: list[str]) -> list[Finding]:
    """Components from a catalog source without the root grant that would run something as root (decision 0041).
    Their dependencies from the bundled or local catalogs are trusted on their own."""
    findings = []
    for cid in sorted(set(components) & ctx.catalog.user_only):
        if needs := root_needs(ctx.catalog.components[cid]):
            findings.append(
                Finding(
                    "catalog_not_trusted_for_root",
                    f"{cid} from catalog source {ctx.source(cid).removeprefix('remote:')} needs root "
                    f"({', '.join(needs)}); that source was added without --allow-root",
                )
            )
    return findings


def export_document(ctx: Context, name: str, resolution: bool = True) -> doc.Profile:
    return export_with_omissions(ctx, name, resolution)[0]


def export_with_omissions(
    ctx: Context, name: str, resolution: bool = True, include_personal: bool = False
) -> tuple[doc.Profile, list[str]]:
    """The document to export and the `component.parameter` values left out of it (decision 0033)."""
    profile = get_profile(ctx, name)
    data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
    data.pop("resolution", None)
    kept, omitted = export_parameters(profile, ctx.catalog, include_personal)
    for item in data.get("components", []):
        item.pop("parameters", None)
        if values := kept.get(item["id"]):
            item["parameters"] = values
    if resolution:
        items = resolve(profile, ctx.catalog, ctx.platform).items
        states = Snapshot(ctx).states(items)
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
    return doc.parse_profile(json.dumps(data).encode(), "json"), omitted


def build_plan(ctx: Context, name: str, snap: Snapshot | None = None, prune: bool = False) -> Plan:
    snap = snap or Snapshot(ctx)
    profile = get_profile(ctx, name)
    selection, _ = preview(ctx, profile, snap)
    recommends = profile.preferences.install_recommends
    findings = list(selection.findings)
    if has_errors(findings):
        return Plan(name, recommends, findings=findings)
    operations: list[Operation] = []
    satisfied: list[Operation] = []
    deferred: list[str] = []
    states = snap.states(selection.items)
    for item in selection.items:
        method, package = item.install.method, item.install.package
        cid, state, source = item.component.id, states[method, package], ctx.source(item.component.id)
        if state.status == "installed" and snap.satisfies(state.version, item.constraints):
            satisfied.append(Operation("keep", method, package, state.version, cid, source))
            continue
        if reason := snap.unavailable(method):
            deferred.append(f"{cid}: {reason}")
            continue
        try:
            version = snap.best(method, package, item.constraints)
        except Unreachable as exc:
            deferred.append(f"{cid}: cannot reach the {method} source: {exc}")
            continue
        if version is None:  # preview already covers missing packages
            findings.append(Finding("dependency_missing", f"{cid}: {package} is not available"))
            continue
        if not snap.satisfies(version, item.constraints):
            findings.append(Finding("version_unavailable", f"{cid}: {version} does not satisfy the profile"))
            continue
        action = "install" if state.status == "missing" else "upgrade"
        if state.status == "partial":
            findings.append(Finding("partial_install", f"{package} is half-configured; fix it with dpkg first"))
        operations.append(Operation(action, method, package, version, cid, source))
    changes: list[Change] = []
    if not has_errors(findings):
        for kind, adapter in ctx.adapters.items():
            requests = [Request(o.package, o.version) for o in operations if o.method == kind]
            if not requests:
                continue
            changes += adapter.simulate(requests, recommends)
            if not adapter.capabilities.exact_simulation:
                label = adapter.capabilities.label
                findings.append(
                    Finding(
                        "simulation_approximate",
                        f"{label} cannot simulate: runtimes and other packages it pulls in are not listed",
                        "warning",
                    )
                )
    owned = ownership(ctx.store)
    adopt = [o for o in satisfied if (o.method, o.package) not in owned]
    wanted, notes = settings.desired(ctx, selection)
    findings += notes
    installing = {o.component for o in operations}
    setting_changes, setting_adopt, setting_deferred, setting_digest = settings.plan(ctx, wanted, installing)
    deferred += setting_deferred
    for change in changes:
        if change.action == "remove":
            label = ctx.adapters[change.method].capabilities.label
            findings.append(Finding("would_remove", f"{label} would remove {change.package}"))
    removals: list[Operation] = []
    restores: list[str] = []
    prunable = removal.candidates(ctx, selection)
    if prunable and not prune:
        findings.append(
            Finding(
                "prunable",
                f"no longer requested, installed or changed by Workstation Manager: {', '.join(prunable)}",
                "warning",
                f"workstation plan {name} --prune",
            )
        )
    elif prunable:
        owned = ownership(ctx.store)
        together = frozenset(prunable)
        for cid in prunable:
            try:
                package_changes = removal.removal(ctx, cid, together)
            except WorkstationError as exc:
                findings.append(Finding("not_removable", f"{cid}: {exc.message}"))
                continue
            if settings.restorations(ctx, cid):
                restores.append(cid)
            record = next((r for r in owned.values() if r.component == cid), None)
            if package_changes and record is not None:
                removals.append(
                    Operation("remove", record.method, record.package, record.version, cid, ctx.source(cid))
                )
                changes += [
                    c for c in package_changes if (c.method, c.package) not in {(x.method, x.package) for x in changes}
                ]
    body = {
        "profile": doc.dump_profile(profile, "json"),
        "operations": [asdict(o) for o in operations],
        "changes": [asdict(c) for c in changes],
        "satisfied": [asdict(o) for o in satisfied],
        "deferred": deferred,
        "settings": setting_digest,
        "removals": [asdict(o) for o in removals],
        "restores": restores,
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    privileged = [
        a.capabilities.label
        for kind, a in ctx.adapters.items()
        if a.capabilities.privileged and any(c.method == kind for c in changes)
    ]
    privileged += [
        f"{m.label} settings"
        for m in ctx.modules.values()
        if m.privileged and any(c.module == m.name for c in setting_changes)
    ]
    plan = Plan(
        name,
        recommends,
        operations,
        changes,
        satisfied,
        adopt,
        deferred,
        findings,
        digest,
        privileged,
        setting_changes,
        setting_adopt,
        prune,
        removals,
        restores,
    )
    if not plan.blocked:
        saved: dict[str, Any] = {"digest": plan.digest, "catalog": ctx.catalog.fingerprint, "prune": prune}
        ctx.store.save_plan(plan.plan_id, name, saved)
    return plan


def load_plan(ctx: Context, plan_id: str, snap: Snapshot | None = None) -> Plan:
    """Rebuild a saved plan and refuse it if anything changed since it was shown."""
    saved = ctx.store.plan(plan_id)
    if saved is None:
        raise WorkstationError("plan_unknown", f"no plan {plan_id!r}; run 'workstation plan' first")
    profile, body = saved
    if body.get("catalog", ctx.catalog.fingerprint) != ctx.catalog.fingerprint:
        raise WorkstationError(
            "catalog_changed",
            "the catalog differs from the one this plan was made with (a catalog file changed, or --catalog "
            "options differ); run 'workstation plan' again with the catalog you want",
            EXIT_BLOCKED,
        )
    plan = build_plan(ctx, profile, snap, bool(body.get("prune", False)))
    if plan.blocked or plan.digest != body["digest"]:
        raise WorkstationError("plan_stale", "the system or profile changed; create a new plan", EXIT_BLOCKED)
    return plan
