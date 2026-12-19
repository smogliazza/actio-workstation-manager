"""Login shell module: the current user's login shell, changed with `sudo usermod --shell` (0.3.0 plan, question 2).

The shell path comes from code (`configuration.LOGIN_SHELLS`, keyed by the component's APT package), never from a
catalog or profile, and must be listed in /etc/shells when it is set. A login shell cannot be unset.
"""

from __future__ import annotations

from pathlib import Path

from ..catalog import Component
from ..configuration import LOGIN_SHELLS
from ..document import ParameterValue
from ..domain import SettingState
from ..system import Runner

KEY = "login-shell"


class LoginShellModule:
    name = "login-shell"
    label = "Login shell"
    privileged = True
    can_unset = False

    def __init__(self, runner: Runner, shells: Path = Path("/etc/shells")) -> None:
        self.runner = runner
        self.shells = shells

    def settings(self, component: Component, parameter: str, value: ParameterValue) -> list[tuple[str, str]]:
        if parameter != "login_shell" or not isinstance(value, bool):
            raise ValueError(f"login-shell has no parameter {parameter}")
        if not value:
            return []
        packages = [i.package for i in component.install if i.method == "apt" and i.package in LOGIN_SHELLS]
        if not packages:
            raise ValueError(f"{component.id} is not a known login shell")
        return [(KEY, LOGIN_SHELLS[packages[0]])]

    def _user(self) -> str | None:
        result = self.runner.run(["id", "-un"])
        name = result.out.strip()
        return name if result.code == 0 and name else None

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        user = self._user()
        result = self.runner.run(["getent", "passwd", user]) if user else None
        fields = result.out.strip().split(":") if result is not None and result.code == 0 else []
        state = SettingState(True, fields[6]) if len(fields) == 7 else SettingState(False)
        return {key: state for key in keys}

    def observe(self, component: Component) -> dict[str, ParameterValue]:
        try:
            wanted = self.settings(component, "login_shell", True)
        except ValueError:
            return {}
        state = self.read([KEY])[KEY]
        # Only "this is my login shell" is worth capturing; false means "leave it alone", which is the default.
        return {"login_shell": True} if state.known and state.value == wanted[0][1] else {}

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        if key != KEY or value is None:
            return 1, "a login shell cannot be unset"
        try:
            listed = {line.strip() for line in self.shells.read_text().splitlines()}
        except OSError as exc:
            return 1, f"cannot read {self.shells}: {exc.strerror}"
        if value not in listed:
            return 1, f"{value} is not listed in {self.shells}"
        user = self._user()
        if user is None:
            return 1, "cannot tell the current user name"
        result = self.runner.run(["sudo", "--", "/usr/sbin/usermod", "--shell", value, user])
        return result.code, "" if result.code == 0 else f"usermod exited with {result.code}"
