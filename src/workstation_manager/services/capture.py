"""Capture (decision 0043): propose a profile from this machine (components, stacks, settings), then save it once the
user has reviewed it. Proposing changes nothing."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .. import configuration as config
from .. import document as doc
from ..document import ParameterValue
from ..errors import WorkstationError
from ..modules import shown
from .context import Context
from .inspection import machine
from .profiles import save_profile


@dataclass
class Proposal:
    profile: doc.Profile
    components: list[dict[str, str]]  # component, method, ownership, stack (the stack that covers it, or "")
    settings: list[dict[str, str]]  # component, parameter, sensitivity, value (masked as in plans)
    notes: list[str] = field(default_factory=list)  # what was left out, and why


def _check(module: str, name: str, value: ParameterValue, values: list[str]) -> tuple[ParameterValue | None, str]:
    """The value as a profile may hold it, or None, with a note on what was dropped."""
    accepts = config.MODULES[module][name]
    if isinstance(value, dict):
        kept = {k: v for k, v in value.items() if config.check_value(accepts, {k: v}, values) is None}
        dropped = sorted(set(value) - set(kept))
        note = f"{len(dropped)} entr{'y' if len(dropped) == 1 else 'ies'} not accepted ({', '.join(dropped)})"
        return (kept or None), (note if dropped else "")
    why = config.check_value(accepts, value, values)
    return (None, why) if why else (value, "")


def propose(ctx: Context, name: str, include: list[str], with_personal: bool = False, stacks: bool = True) -> Proposal:
    if not include:
        raise WorkstationError("nothing_selected", "select at least one component")
    found = [c for c in machine(ctx)["components"] if c["status"] == "installed"]
    rows: dict[str, dict[str, str]] = {}
    for c in found:
        # The method it is installed with; the catalog's first method when several are present.
        default = ctx.catalog.components[c["component"]].install[0].method
        if c["component"] not in rows or c["method"] == default:
            rows[c["component"]] = {"component": c["component"], "method": c["method"], "ownership": c["ownership"]}
    if absent := [c for c in include if c not in rows]:
        raise WorkstationError("component_unknown", f"not installed or not in catalog: {', '.join(absent)}")
    selected = set(include)
    catalog = ctx.catalog

    stack_refs: list[dict[str, Any]] = []
    covered: dict[str, str] = {}
    if stacks:
        for stack in sorted(catalog.stacks.values(), key=lambda s: s.id):
            if not stack.required or not set(stack.required) <= selected:
                continue
            included = [o for o in stack.optional if o in selected]
            excluded = [r for r in stack.recommended if r not in selected]
            stack_refs.append({"id": stack.id, "version": stack.version, "include": included, "exclude": excluded})
            for cid in stack.required + [r for r in stack.recommended if r in selected] + included:
                covered.setdefault(cid, stack.id)

    notes: list[str] = []
    settings: list[dict[str, str]] = []
    parameters: dict[str, dict[str, ParameterValue]] = {}
    for cid in sorted(selected):
        component = catalog.components[cid]
        configuration = component.configuration
        module = ctx.modules.get(configuration.module) if configuration else None
        if configuration is None or module is None:
            continue
        observed = module.observe(component)
        for spec in configuration.parameters:
            if spec.name not in observed:
                continue
            label = f"{cid}.{spec.name}"
            if spec.sensitivity == "secret":
                notes.append(f"{label}: secret values are never captured")
                continue
            if spec.sensitivity == "personal" and not with_personal:
                notes.append(f"{label}: personal value left out (capture with --with-personal to keep it)")
                continue
            value, note = _check(configuration.module, spec.name, observed[spec.name], spec.values)
            if note:
                notes.append(f"{label}: {note}" + ("" if value is not None else "; left out"))
            if value is None:
                continue
            parameters.setdefault(cid, {})[spec.name] = value
            text = json.dumps(value, sort_keys=True) if isinstance(value, dict) else str(value).lower() if isinstance(
                value, bool) else value  # fmt: skip
            settings.append(
                {"component": cid, "parameter": spec.name, "sensitivity": spec.sensitivity,
                 "value": shown(text, spec.sensitivity)}
            )  # fmt: skip

    components: list[dict[str, Any]] = []
    for cid in sorted(selected):
        method = rows[cid]["method"]
        entry: dict[str, Any] = {"id": cid}
        if method != catalog.components[cid].install[0].method:
            entry["method"] = method
        if cid in parameters:
            entry["parameters"] = parameters[cid]
        if cid not in covered or len(entry) > 1:
            components.append(entry)
    data = {
        "schema_version": doc.SCHEMA_VERSION,
        "kind": "profile",
        "metadata": {"name": name},
        "target": {
            "distributions": [{"id": ctx.platform.distribution, "releases": [ctx.platform.release]}],
            "architectures": [ctx.platform.architecture],
        },
        "stacks": stack_refs,
        "components": components,
    }
    profile = doc.parse_profile(json.dumps(data).encode(), "json")
    shown_rows = [{**rows[cid], "stack": covered.get(cid, "")} for cid in sorted(selected)]
    return Proposal(profile, shown_rows, settings, notes)


def save(ctx: Context, proposal: Proposal, replace: bool = False) -> str:
    return save_profile(ctx, proposal.profile, replace=replace)
