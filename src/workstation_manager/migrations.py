"""Profile format migrations, in memory (docs/decisions/0027).

Each step is a pure function on plain data that takes a document from schema version N to N+1. Documents are
migrated after the version gate and before validation; the user's file is never rewritten. A step must return a
new mapping whose `schema_version` is N+1. Register a step when a new format version is introduced, with tests
that start from real documents of the older version.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from .errors import WorkstationError

Document = dict[str, Any]
Step = Callable[[Document], Document]


def _v1_to_v2(data: Document) -> Document:
    """Format 2 allows component parameters and the mise method (decision 0031); a v1 document means the same.

    Format 1 required empty parameters and allowed only apt and flatpak, so those rules are kept for v1 input.
    """
    for item in data.get("components") or []:
        if isinstance(item, dict):
            if item.get("parameters"):
                raise WorkstationError("schema_invalid", "parameters need schema_version 2")
            if item.get("method") not in (None, "apt", "flatpak"):
                raise WorkstationError("schema_invalid", f"method {item.get('method')!r} needs schema_version 2")
    return {**data, "schema_version": 2}


# version N -> step that produces version N+1.
PROFILE_STEPS: dict[int, Step] = {1: _v1_to_v2}


def migrate_profile(data: Document, current: int, steps: dict[int, Step] | None = None) -> tuple[Document, list[int]]:
    """Return the document at version `current` and the versions it was migrated from (empty when unchanged)."""
    steps = PROFILE_STEPS if steps is None else steps
    version = data["schema_version"]
    if version > current:
        raise WorkstationError("unsupported_schema_version", f"schema version {version}: upgrade Workstation Manager")
    applied: list[int] = []
    document = data
    while version < current:
        step = steps.get(version)
        if step is None:
            raise WorkstationError(
                "unsupported_schema_version", f"schema version {version}: no migration exists to version {current}"
            )
        document = step(copy.deepcopy(document))
        if document.get("schema_version") != version + 1:
            raise AssertionError(f"profile migration from version {version} did not produce version {version + 1}")
        applied.append(version)
        version += 1
    return document, applied
