"""Saved profiles: read, save under a name, create from catalog ids."""

from __future__ import annotations

import json
from typing import Any

from .. import document as doc
from ..errors import WorkstationError
from .context import Context


def get_profile(ctx: Context, name: str) -> doc.Profile:
    stored = ctx.store.profile(name)
    if stored is None:
        raise WorkstationError("profile_unknown", f"no saved profile named {name!r}")
    return doc.parse_profile(stored.encode(), "json")


def shown_profile(ctx: Context, name: str) -> doc.Profile:
    """A saved profile for display: secret parameter values are replaced by "<secret>" (decision 0033)."""
    profile = get_profile(ctx, name)
    data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
    for item in data.get("components", []):
        component = ctx.catalog.components.get(item["id"])
        configuration = component.configuration if component else None
        for key in item.get("parameters", {}):
            spec = configuration.parameter(key) if configuration else None
            if spec is not None and spec.sensitivity == "secret":
                item["parameters"][key] = MASKED
    return doc.parse_profile(json.dumps(data).encode(), "json")


MASKED = "<secret>"


def keep_masked_secrets(ctx: Context, profile: doc.Profile) -> doc.Profile:
    """An edited profile whose secret values are still "<secret>" (as shown_profile gave them) gets the stored values
    back, so editing a profile in the GUI never replaces a secret with its mask. A mask with no stored value to
    restore is rejected."""
    data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
    stored_doc = ctx.store.profile(profile.metadata.name)
    stored = doc.parse_profile(stored_doc.encode(), "json") if stored_doc else None
    previous = {item.id: item.parameters for item in stored.components} if stored else {}
    changed = False
    for item in data.get("components", []):
        for key, value in item.get("parameters", {}).items():
            if value != MASKED:
                continue
            original = previous.get(item["id"], {}).get(key)
            if original is None:
                raise WorkstationError("parameter_invalid", f"{item['id']}.{key}: enter a value instead of {MASKED}")
            item["parameters"][key] = original
            changed = True
    return doc.parse_profile(json.dumps(data).encode(), "json") if changed else profile


def save_profile(ctx: Context, profile: doc.Profile, name: str | None = None, replace: bool = False) -> str:
    final = name or profile.metadata.name
    # Validate a --name override with the same rules as the document itself.
    data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
    data["metadata"] = {**data["metadata"], "name": final}
    stored = doc.parse_profile(json.dumps(data).encode(), "json")
    if ctx.store.profile(final) is not None and not replace:
        raise WorkstationError("profile_exists", f"{final!r} exists; use --name or --replace")
    ctx.store.save_profile(final, doc.dump_profile(stored, "json"))
    return final


def create_profile(
    ctx: Context,
    name: str,
    stacks: list[str],
    components: list[str],
    include: list[str] | None = None,
    replace: bool = False,
    methods: dict[str, str] | None = None,
) -> str:
    """Save a profile from catalog ids. `methods` names a non-default install method per component."""
    catalog = ctx.catalog
    unknown = [s for s in stacks if s not in catalog.stacks]
    unknown += [c for c in components if c not in catalog.components]
    if unknown:
        raise WorkstationError("component_unknown", f"not in the catalog: {', '.join(unknown)}")
    include = include or []
    optional = {o for s in stacks for o in catalog.stacks[s].optional}
    if stray := [i for i in include if i not in optional]:
        raise WorkstationError("component_unknown", f"not optional in these stacks: {', '.join(stray)}")
    data: dict[str, Any] = {
        "schema_version": doc.SCHEMA_VERSION,
        "kind": "profile",
        "metadata": {"name": name},
        "target": {
            "distributions": [{"id": ctx.platform.distribution, "releases": [ctx.platform.release]}],
            "architectures": [ctx.platform.architecture],
        },
        "stacks": [
            {
                "id": s,
                "version": catalog.stacks[s].version,
                "include": [i for i in include if i in catalog.stacks[s].optional],
            }
            for s in stacks
        ],
        "components": [
            {"id": c, "method": m}
            if (m := (methods or {}).get(c)) and m != catalog.components[c].install[0].method
            else {"id": c}
            for c in components
        ],  # fmt: skip
    }
    return save_profile(ctx, doc.parse_profile(json.dumps(data).encode(), "json"), replace=replace)
