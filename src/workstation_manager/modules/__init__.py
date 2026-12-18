"""Configuration modules: code that reads and changes one kind of setting (docs/decisions/0031, 0032).

The engine talks to modules only through `ConfigModule`. A module turns a validated parameter value into settings
(its own keys and string values), reads their current values and writes new ones. It never writes values to logs or
output: the engine logs masked values itself, because logs end up in diagnostic reports. Real modules arrive in
checkpoint 0.3.0-c; tests use a fake one.
"""

from __future__ import annotations

import hashlib
from typing import Protocol

from ..catalog import Component
from ..document import ParameterValue
from ..domain import SettingState

UNSET = "(unset)"
UNKNOWN = "(read after install)"


class ConfigModule(Protocol):
    name: str  # as named by catalog entries, for example "git-config"
    label: str  # shown to users
    privileged: bool  # writes run as root (through sudo)

    def settings(self, component: Component, parameter: str, value: ParameterValue) -> list[tuple[str, str]]:
        """Keys and values that express one parameter value; an empty list means nothing to set."""
        ...

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        """Current values; `known=False` when they cannot be read yet (for example, the program is missing)."""
        ...

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        """Set `key` to `value`, or unset it when `value` is None. Returns an exit code and a message without values."""
        ...


def fingerprint(value: str | None) -> str:
    return "unset" if value is None else hashlib.sha256(value.encode()).hexdigest()


def shown(value: str | None, sensitivity: str) -> str:
    """A value as users may see it in plans, history and logs (decision 0033)."""
    if value is None:
        return UNSET
    if sensitivity == "secret":
        return "<secret>"
    if sensitivity == "personal":
        return "<personal>"
    return value
