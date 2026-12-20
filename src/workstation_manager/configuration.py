"""Configuration modules and the parameters they accept (docs/decisions/0031, 0033).

A module is code that knows how to read and change one kind of setting. The catalog names the module a component
uses and declares its parameters, but it can only declare parameters the module below accepts, with the same type
and scope and at least the same sensitivity. Profiles only supply values, which are checked here. Nothing in a
catalog or profile can add a command, a file or a configuration key.

Applying them is the job of `modules/` (git.py, shell.py, editor.py, docker.py) and `services/settings.py`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

ParameterType = Literal["string", "boolean", "string-map"]
Scope = Literal["user", "system"]
Sensitivity = Literal["public", "personal", "secret"]
Format = Literal["line", "email", "git-ref", "git-alias-name", "git-alias"]

SENSITIVITY_ORDER: dict[str, int] = {"public": 0, "personal": 1, "secret": 2}
MAX_STRING = 256
MAX_MAP_ENTRIES = 100


def _line(text: str) -> bool:
    return 0 < len(text) <= MAX_STRING and not any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") for ch in text)


# Named formats instead of patterns from data, so a catalog cannot supply a regular expression.
_FORMATS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$"),
    # A subset of `git check-ref-format --branch`: no "..", no leading "-" or ".", no trailing "/", "." or ".lock".
    "git-ref": re.compile(r"^(?![-./])(?!.*\.\.)(?!.*//)(?!.*@\{)[A-Za-z0-9._/-]{1,100}(?<![./])(?<!\.lock)$"),
    "git-alias-name": re.compile(r"^[a-z][a-z0-9-]{0,30}$"),
}


def format_ok(fmt: str, value: str) -> bool:
    if not _line(value):
        return False
    if fmt == "git-alias":
        # A Git alias that starts with "!" runs a shell command: an imported file must never supply one.
        return not value.lstrip().startswith("!")
    pattern = _FORMATS.get(fmt)
    return pattern is None or bool(pattern.fullmatch(value))


@dataclass(frozen=True)
class Accepts:
    """One parameter a module accepts."""

    type: ParameterType
    scope: Scope
    sensitivity: Sensitivity
    format: Format = "line"  # for strings; for maps, the format of the values
    key_format: Format = "line"  # for maps
    exclusive: bool = False  # boolean that at most one component of a selection may set to true


MODULES: dict[str, dict[str, Accepts]] = {
    # Global Git configuration of the user (~/.gitconfig), through `git config --global` (checkpoint c).
    "git-config": {
        "user_name": Accepts("string", "user", "personal"),
        "user_email": Accepts("string", "user", "personal", format="email"),
        "default_branch": Accepts("string", "user", "public", format="git-ref"),
        "aliases": Accepts("string-map", "user", "public", format="git-alias", key_format="git-alias-name"),
    },
    # The user's login shell, through `sudo usermod --shell` (checkpoint c, owner decision on question 2).
    "login-shell": {
        "login_shell": Accepts("boolean", "system", "public", exclusive=True),
    },
    # Membership of the docker group, which lets the user run Docker without sudo (decision 0051). Root-equivalent.
    "docker-access": {
        "docker_group": Accepts("boolean", "system", "public"),
    },
    # The user's default editor: Git's core.editor and ~/.selected_editor (decision 0046).
    "default-editor": {
        "default_editor": Accepts("boolean", "user", "public", exclusive=True),
    },
}

# Login shells the login-shell module can set: APT package -> path, as the package installs it and adds it to
# /etc/shells. A component using the module must install one of these packages.
LOGIN_SHELLS: dict[str, str] = {"bash": "/usr/bin/bash", "zsh": "/usr/bin/zsh", "fish": "/usr/bin/fish"}

# Editors the default-editor module can select: APT package -> program, as the package installs it. A component
# using the module must install one of these packages.
EDITORS: dict[str, str] = {"vim": "/usr/bin/vim.basic", "neovim": "/usr/bin/nvim", "nano": "/usr/bin/nano"}

# Packages that create the docker group; a component using docker-access must install one of them.
DOCKER_PACKAGES = frozenset({"docker.io"})

Value = str | bool | dict[str, str]


def check_value(accepts: Accepts, value: Value, values: list[str] | None = None) -> str | None:
    """Return why `value` is not acceptable, or None. `values` is the catalog's list of allowed values, if any."""
    if accepts.type == "boolean":
        return None if isinstance(value, bool) else "expected true or false"
    if accepts.type == "string":
        if not isinstance(value, str):
            return "expected a string"
        if values and value not in values:
            return f"expected one of {', '.join(values)}"
        return None if format_ok(accepts.format, value) else f"not a valid {accepts.format} value"
    if not isinstance(value, dict):
        return "expected a mapping of strings"
    if len(value) > MAX_MAP_ENTRIES:
        return f"more than {MAX_MAP_ENTRIES} entries"
    for key, item in value.items():
        if not format_ok(accepts.key_format, key):
            return f"{key!r} is not a valid {accepts.key_format} name"
        if not isinstance(item, str) or not format_ok(accepts.format, item):
            return f"{key}: not a valid {accepts.format} value"
    return None
