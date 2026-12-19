"""Git configuration module: the user's global Git settings (~/.gitconfig) through `git config --global`.

Only keys derived here from declared parameters are touched, always as argument lists. Values are never written to
logs: commands run captured (`Runner.run`), not streamed.
"""

from __future__ import annotations

from ..catalog import Component
from ..document import ParameterValue
from ..domain import SettingState
from ..system import Runner

_KEYS = {"user_name": "user.name", "user_email": "user.email", "default_branch": "init.defaultBranch"}
_GIT = ["git", "config", "--global"]


class GitConfigModule:
    name = "git-config"
    label = "Git"
    privileged = False
    can_unset = True

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def settings(self, component: Component, parameter: str, value: ParameterValue) -> list[tuple[str, str]]:
        if parameter == "aliases" and isinstance(value, dict):
            return [(f"alias.{name}", command) for name, command in sorted(value.items())]
        if parameter in _KEYS and isinstance(value, str):
            return [(_KEYS[parameter], value)]
        raise ValueError(f"git-config has no parameter {parameter}")

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        states: dict[str, SettingState] = {}
        for key in keys:
            # Exit 0: set (the last value wins, as for Git itself); 1: not set. Anything else, including git
            # missing (127), means the value cannot be read.
            result = self.runner.run([*_GIT, "--get", key])
            if result.code == 0:
                states[key] = SettingState(True, result.out.removesuffix("\n"))
            elif result.code == 1:
                states[key] = SettingState(True, None)
            else:
                states[key] = SettingState(False)
        return states

    def observe(self, component: Component) -> dict[str, ParameterValue]:
        found: dict[str, ParameterValue] = {}
        states = self.read(list(_KEYS.values()))
        for parameter, key in _KEYS.items():
            value = states[key].value
            if states[key].known and value is not None:
                found[parameter] = value
        # Exit 0 with "alias.NAME VALUE" lines; 1 when none is set. A multi-valued alias keeps its last value, as Git.
        result = self.runner.run([*_GIT, "--get-regexp", r"^alias\."])
        if result.code == 0:
            aliases: dict[str, str] = {}
            for line in result.out.splitlines():
                key, _, value = line.partition(" ")
                if key.startswith("alias.") and len(key) > len("alias."):
                    aliases[key.removeprefix("alias.")] = value
            if aliases:
                found["aliases"] = aliases
        return found

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        if value is None:
            result = self.runner.run([*_GIT, "--unset-all", key])
            code = 0 if result.code == 5 else result.code  # 5: the key was not set, which is the goal
        else:
            result = self.runner.run([*_GIT, "--replace-all", key, value])
            code = result.code
        return code, "" if code == 0 else f"git config exited with {result.code}"
