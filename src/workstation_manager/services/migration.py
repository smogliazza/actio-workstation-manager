"""Moving profiles between machines (decision 0044): compatibility report, selective import, intent comparison.

All three read profiles and the catalog (and, for compatibility, what this machine offers); none changes the system.
Unknown ids are reported, never mapped to other ids.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .. import configuration as config
from .. import document as doc
from ..adapters import Unreachable
from ..catalog import Stack, ordered, reasons, resolve
from ..errors import WorkstationError
from .context import Context
from .inspection import Snapshot

# Classes that keep a component from being installed here; the others are fine or only about settings.
INCOMPATIBLE = ("unknown", "not_listed", "method_unavailable", "package_unavailable", "version_unsatisfiable")
SETTINGS = ("settings_unsupported", "settings_invalid")


@dataclass
class Compatibility:
    component: str  # a component id, or "stack:<id>" for an unknown stack
    kind: str  # ok | deferred | unchecked | one of INCOMPATIBLE | one of SETTINGS
    detail: str
    reason: str  # why it is in the selection ("selected", "stack x (required)", "needed by y")


def _members(stack: Stack, ref: doc.StackRef) -> list[str]:
    return (
        stack.required
        + [c for c in stack.recommended if c not in ref.exclude]
        + [c for c in ref.include if c in stack.optional]
    )


def report(ctx: Context, profile: doc.Profile, snap: Snapshot | None = None) -> list[Compatibility]:
    """One row per component the profile would install here, with what keeps it from working, if anything."""
    snap = snap or Snapshot(ctx)
    catalog = ctx.catalog
    why = {cid: "; ".join(r) for cid, r in reasons(profile, catalog).items()}
    rows: list[Compatibility] = []
    asked: set[str] = set()
    for ref in profile.stacks:
        stack = catalog.stacks.get(ref.id)
        if stack is None:
            rows.append(Compatibility(f"stack:{ref.id}", "unknown", "not in the loaded catalogs", "selected"))
            continue
        asked |= set(_members(stack, ref))
    asked |= {item.id for item in profile.components}
    for cid in sorted(asked - set(catalog.components)):
        rows.append(Compatibility(cid, "unknown", "not in the loaded catalogs", why.get(cid, "selected")))
    known = asked & set(catalog.components)
    selection = resolve(profile, catalog, ctx.platform)
    items = {item.component.id: item for item in selection.items}
    states = snap.states(selection.items)
    methods = {item.id: item.method for item in profile.components if item.method}
    for cid in ordered(catalog, known):
        component = catalog.components[cid]
        item = items.get(cid)
        kind, detail = "ok", ""
        if not component.supports(ctx.platform):
            kind, detail = "not_listed", f"not listed for {ctx.platform.distribution} {ctx.platform.release}"
        elif item is None:
            kind, detail = "method_unavailable", f"has no {methods.get(cid)} install method"
        else:
            method, package = str(item.install.method), item.install.package
            state = states[method, package]
            if state.status == "installed" and snap.satisfies(state.version, item.constraints):
                detail = f"installed {state.version}"
            elif reason := snap.unavailable(method):
                kind, detail = "deferred", reason
            else:
                try:
                    candidate = snap.best(method, package, item.constraints)
                except Unreachable as exc:
                    kind, detail = "unchecked", f"cannot check availability: {exc}"
                else:
                    if candidate is None:
                        kind, detail = "package_unavailable", f"{method} package {package} is not available"
                    elif not snap.satisfies(candidate, item.constraints):
                        kind, detail = "version_unsatisfiable", f"candidate {candidate} does not satisfy the profile"
        if kind in ("ok", "deferred"):
            kind, detail = _settings(ctx, profile, cid) or (kind, detail)
        rows.append(Compatibility(cid, kind, detail, why.get(cid, "")))
    return rows


def _settings(ctx: Context, profile: doc.Profile, cid: str) -> tuple[str, str] | None:
    item = next((i for i in profile.components if i.id == cid and i.parameters), None)
    if item is None:
        return None
    configuration = ctx.catalog.components[cid].configuration
    if configuration is None:
        return "settings_invalid", f"has no parameters ({', '.join(item.parameters)})"
    if configuration.module not in ctx.modules:
        return "settings_unsupported", f"this version cannot apply {configuration.module} settings"
    for name, value in item.parameters.items():
        spec = configuration.parameter(name)
        if spec is None:
            return "settings_invalid", f"has no parameter {name}"
        if why := config.check_value(config.MODULES[configuration.module][name], value, spec.values):
            return "settings_invalid", f"{name}: {why}"
    return None


# -- selective import


def _closure(ctx: Context, data: dict[str, Any]) -> set[str]:
    profile = doc.Profile.model_validate(data)
    known: set[str] = set()
    for ref in profile.stacks:
        if stack := ctx.catalog.stacks.get(ref.id):
            known |= set(_members(stack, ref)) & set(ctx.catalog.components)
    known |= {i.id for i in profile.components if i.id in ctx.catalog.components}
    return set(ordered(ctx.catalog, known))


def _leave_out(
    ctx: Context, data: dict[str, Any], target: str, why: str, left: list[tuple[str, str]], auto: bool
) -> None:
    """Remove a stack or component from the profile data; a stack member is excluded from its stack. A required
    member cannot be excluded: by hand that is an error, automatically its stack is replaced by its other members."""
    if any(ref["id"] == target for ref in data["stacks"]):
        data["stacks"] = [ref for ref in data["stacks"] if ref["id"] != target]
        left.append((f"stack {target}", why))
        return
    found = any(c["id"] == target for c in data["components"])
    data["components"] = [c for c in data["components"] if c["id"] != target]
    for ref in list(data["stacks"]):
        stack = ctx.catalog.stacks.get(ref["id"])
        if stack is None or target not in _members(stack, doc.StackRef.model_validate(ref)):
            continue
        found = True
        if target in stack.required:
            if not auto:
                raise WorkstationError(
                    "bad_request",
                    f"{target} is required by stack {ref['id']}: leave out the stack instead (--exclude {ref['id']})",
                )
            data["stacks"].remove(ref)
            others = [c for c in _members(stack, doc.StackRef.model_validate(ref)) if c != target]
            listed = {c["id"] for c in data["components"]}
            data["components"] += [{"id": c} for c in others if c not in listed]
            left.append((f"stack {ref['id']}", f"needs {target}; its other members are listed instead"))
        elif target in stack.recommended:
            ref["exclude"] = sorted({*ref.get("exclude", []), target})
        else:
            ref["include"] = [c for c in ref.get("include", []) if c != target]
    if not found and not auto:
        raise WorkstationError("bad_request", f"not in this profile: {target}")
    left.append((target, why))


def select(
    ctx: Context,
    profile: doc.Profile,
    only: list[str] | None = None,
    exclude: list[str] | None = None,
    without_settings: bool = False,
    drop_incompatible: bool = False,
) -> tuple[doc.Profile, list[tuple[str, str]]]:
    """The part of `profile` to import, and what was left out with the reason."""
    data: dict[str, Any] = json.loads(doc.dump_profile(profile, "json"))
    data.setdefault("stacks", [])
    data.setdefault("components", [])
    left: list[tuple[str, str]] = []
    if only:
        wanted = set(only)
        present = {r["id"] for r in data["stacks"]} | {c["id"] for c in data["components"]}
        members = {
            m: ref["id"]
            for ref in data["stacks"]
            if (stack := ctx.catalog.stacks.get(ref["id"]))
            for m in _members(stack, doc.StackRef.model_validate(ref))
        }
        if missing := sorted(wanted - present - set(members)):
            raise WorkstationError("bad_request", f"not in this profile: {', '.join(missing)}")
        kept_stacks = [r for r in data["stacks"] if r["id"] in wanted]
        kept = [c for c in data["components"] if c["id"] in wanted]
        listed = {c["id"] for c in kept}
        kept += [{"id": m} for m in sorted(wanted) if m in members and m not in listed and members[m] not in wanted]
        for ref in data["stacks"]:
            if ref not in kept_stacks:
                left.append((f"stack {ref['id']}", "not chosen"))
        left += [(c["id"], "not chosen") for c in data["components"] if c["id"] not in wanted]
        data["stacks"], data["components"] = kept_stacks, kept
    for target in exclude or []:
        _leave_out(ctx, data, target, "excluded", left, auto=False)
    if without_settings:
        for c in data["components"]:
            if c.pop("parameters", None):
                left.append((f"{c['id']} settings", "left out (--without-settings)"))
    if drop_incompatible:
        for _ in range(20):  # each round removes at least one component; catalogs are far smaller than this bound
            rows = report(ctx, doc.Profile.model_validate(data))
            bad = [r for r in rows if r.kind in INCOMPATIBLE]
            for row in rows:
                if row.kind in SETTINGS:
                    for c in data["components"]:
                        if c["id"] == row.component and c.pop("parameters", None):
                            left.append((f"{c['id']} settings", row.detail))
            if not bad:
                break
            row = bad[0]
            target = row.component.removeprefix("stack:")
            asked = {r["id"] for r in data["stacks"]} | {c["id"] for c in data["components"]}
            if target in asked or row.component.startswith("stack:") or "stack " in row.reason:
                _leave_out(ctx, data, target, f"{row.kind}: {row.detail}", left, auto=True)
            else:  # a dependency: leave out what needs it
                for requester in sorted(asked):
                    if requester in ctx.catalog.components and target in ordered(ctx.catalog, {requester}):
                        _leave_out(ctx, data, requester, f"needs {target} ({row.kind})", left, auto=True)
    if data.get("resolution"):
        keep = _closure(ctx, data)
        data["resolution"]["components"] = [c for c in data["resolution"]["components"] if c["id"] in keep]
    return doc.Profile.model_validate(data), left


# -- comparison


@dataclass
class Difference:
    where: str  # "target", "preferences", "stack x", "component y", "component y parameter z"
    left: str
    right: str


def _shown(value: Any, sensitive: bool) -> str:
    if value is None:
        return "(absent)"
    if sensitive:
        return "(set)"
    return json.dumps(value, sort_keys=True) if isinstance(value, dict | list | bool) else str(value)


def compare(ctx: Context, left: doc.Profile, right: doc.Profile) -> list[Difference]:
    """Differences in intent. Metadata and resolution snapshots are ignored; personal and secret values (and values
    of parameters this catalog does not declare) are compared but never shown."""
    out: list[Difference] = []
    catalog = ctx.catalog

    def target(p: doc.Profile) -> str:
        dists = sorted(f"{d.id} {r}" for d in p.target.distributions for r in d.releases)
        return f"{', '.join(dists)} / {', '.join(sorted(p.target.architectures))}"

    if target(left) != target(right):
        out.append(Difference("target", target(left), target(right)))
    if left.preferences != right.preferences:
        out.append(Difference("preferences", _shown(left.preferences.model_dump(), False),
                              _shown(right.preferences.model_dump(), False)))  # fmt: skip
    stacks_l, stacks_r = {s.id: s for s in left.stacks}, {s.id: s for s in right.stacks}
    for sid in sorted(set(stacks_l) | set(stacks_r)):
        a, b = stacks_l.get(sid), stacks_r.get(sid)
        if a is None or b is None:
            out.append(Difference(f"stack {sid}", "present" if a else "(absent)", "present" if b else "(absent)"))
            continue
        for field in ("version", "include", "exclude"):
            va, vb = getattr(a, field), getattr(b, field)
            if (sorted(va) if isinstance(va, list) else va) != (sorted(vb) if isinstance(vb, list) else vb):
                out.append(Difference(f"stack {sid} {field}", _shown(va, False), _shown(vb, False)))
    comps_l, comps_r = {c.id: c for c in left.components}, {c.id: c for c in right.components}
    for cid in sorted(set(comps_l) | set(comps_r)):
        ca, cb = comps_l.get(cid), comps_r.get(cid)
        if ca is None or cb is None:
            out.append(Difference(f"component {cid}", "present" if ca else "(absent)", "present" if cb else "(absent)"))
            continue
        component = catalog.components.get(cid)
        default = str(component.install[0].method) if component else None
        if (ca.method or default) != (cb.method or default):
            out.append(Difference(f"component {cid} method", ca.method or f"{default} (default)",
                                  cb.method or f"{default} (default)"))  # fmt: skip
        if ca.version != cb.version:
            out.append(Difference(f"component {cid} version", ca.version, cb.version))
        configuration = component.configuration if component else None
        for name in sorted(set(ca.parameters) | set(cb.parameters)):
            va, vb = ca.parameters.get(name), cb.parameters.get(name)
            if va == vb:
                continue
            spec = configuration.parameter(name) if configuration else None
            sensitive = spec is None or spec.sensitivity != "public"
            out.append(Difference(f"component {cid} parameter {name}", _shown(va, sensitive), _shown(vb, sensitive)))
    return out
