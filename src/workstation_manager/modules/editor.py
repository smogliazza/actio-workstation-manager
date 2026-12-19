"""Default editor module (decision 0046): Git's `core.editor` and `~/.selected_editor`.

`~/.selected_editor` is the file Debian's `select-editor` writes and `sensible-editor` reads by sourcing it as a shell
script, so the module only ever writes one line, `SELECTED_EDITOR="PATH"`, with PATH from code (`EDITORS`) or a
previous value that passes the same strict pattern. Other lines in the file are kept as they are; a SELECTED_EDITOR
line it cannot parse is left alone and the write fails with a clear message.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from ..catalog import Component
from ..configuration import EDITORS
from ..document import ParameterValue
from ..domain import SettingState
from ..system import Runner
from .git import GitConfigModule

GIT_KEY = "core.editor"
FILE_KEY = "selected-editor"
_LINE = re.compile(r"^\s*SELECTED_EDITOR=")
_VALUE = re.compile(r'^\s*SELECTED_EDITOR="?(/[A-Za-z0-9/._+-]+)"?\s*$')
_SAFE = re.compile(r"^/[A-Za-z0-9/._+-]+$")
UNRECOGNIZED = "(unrecognized line)"
HEADER = "# Set by Workstation Manager (default-editor); sensible-editor reads it"


class DefaultEditorModule:
    name = "default-editor"
    label = "Default editor"
    privileged = False
    can_unset = True

    def __init__(self, runner: Runner, home: Path | None = None) -> None:
        self.git = GitConfigModule(runner)
        self.file = (home or Path.home()) / ".selected_editor"

    def _program(self, component: Component) -> str | None:
        return next((EDITORS[i.package] for i in component.install if i.method == "apt" and i.package in EDITORS), None)

    def settings(self, component: Component, parameter: str, value: ParameterValue) -> list[tuple[str, str]]:
        if parameter != "default_editor" or not isinstance(value, bool):
            raise ValueError(f"default-editor has no parameter {parameter}")
        program = self._program(component)
        if program is None:
            raise ValueError(f"{component.id} is not a known editor")
        return [(GIT_KEY, program), (FILE_KEY, program)] if value else []

    def _read_file(self) -> SettingState:
        try:
            lines = self.file.read_text().splitlines()
        except FileNotFoundError:
            return SettingState(True, None)
        except (OSError, UnicodeDecodeError):
            return SettingState(False)
        found = [line for line in lines if _LINE.match(line)]
        if not found:
            return SettingState(True, None)
        match = _VALUE.match(found[-1])  # the last assignment wins when the file is sourced
        return SettingState(True, match.group(1) if match and len(found) == 1 else UNRECOGNIZED)

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        states: dict[str, SettingState] = {}
        for key in keys:
            states[key] = self.git.read([key])[key] if key == GIT_KEY else self._read_file()
        return states

    def _write_file(self, value: str | None) -> tuple[int, str]:
        if value is not None and not _SAFE.fullmatch(value):
            return 1, "refusing to write an editor path with unexpected characters"
        try:
            lines = self.file.read_text().splitlines() if self.file.exists() else []
        except (OSError, UnicodeDecodeError) as exc:
            return 1, f"cannot read {self.file.name}: {exc}"
        assignments = [line for line in lines if _LINE.match(line)]
        if len(assignments) > 1 or (assignments and not _VALUE.match(assignments[0])):
            return (
                1,
                f"{self.file.name} has a SELECTED_EDITOR line Workstation Manager does not understand; left unchanged",
            )
        kept = [line for line in lines if not _LINE.match(line)]
        if value is None and kept in ([], [HEADER]):
            try:  # the file held only what Workstation Manager wrote: restoring "unset" means no file
                self.file.unlink(missing_ok=True)
            except OSError as exc:
                return 1, f"cannot remove {self.file.name}: {exc.strerror}"
            return 0, ""
        if value is not None:
            if not lines:
                kept.append(HEADER)
            kept.append(f'SELECTED_EDITOR="{value}"')
        temporary = ""
        try:
            fd, temporary = tempfile.mkstemp(dir=self.file.parent, prefix=".selected_editor.")
            with os.fdopen(fd, "w") as handle:
                handle.write("".join(f"{line}\n" for line in kept))
            os.chmod(temporary, self.file.stat().st_mode & 0o777 if self.file.exists() else 0o644)
            os.replace(temporary, self.file)
        except OSError as exc:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            return 1, f"cannot write {self.file.name}: {exc.strerror}"
        return 0, ""

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        if key == GIT_KEY:
            return self.git.write(key, value)
        if key == FILE_KEY:
            return self._write_file(value)
        return 1, f"default-editor has no setting {key}"

    def observe(self, component: Component) -> dict[str, ParameterValue]:
        program = self._program(component)
        states = self.read([GIT_KEY, FILE_KEY])
        chosen = any(s.known and s.value == program for s in states.values())
        return {"default_editor": True} if program and chosen else {}
