"""Docker access module (decision 0051): the current user's membership of the docker group.

Members of that group can run Docker without sudo, which is equivalent to root on this machine: the parameter is
off unless a profile turns it on, and plans say so. The group name and the commands come from code; the change takes
effect at the user's next login (or in a shell started with `newgrp docker`).
"""

from __future__ import annotations

from ..catalog import Component
from ..document import ParameterValue
from ..domain import SettingState
from ..system import Runner

KEY = "docker-group"
GROUP = "docker"
MEMBER = "member"


class DockerAccessModule:
    name = "docker-access"
    label = "Docker access"
    privileged = True
    can_unset = True

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def settings(self, component: Component, parameter: str, value: ParameterValue) -> list[tuple[str, str]]:
        if parameter != "docker_group" or not isinstance(value, bool):
            raise ValueError(f"docker-access has no parameter {parameter}")
        return [(KEY, MEMBER)] if value else []

    def _user(self) -> str | None:
        result = self.runner.run(["id", "-un"])
        name = result.out.strip()
        return name if result.code == 0 and name else None

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        user = self._user()
        result = self.runner.run(["getent", "group", GROUP])
        fields = result.out.strip().split(":") if result.code == 0 else []
        if user is None or len(fields) != 4:
            state = SettingState(False)  # no docker group yet: Docker is not installed
        else:
            members = [m for m in fields[3].split(",") if m]
            state = SettingState(True, MEMBER if user in members else None)
        return {key: state for key in keys}

    def observe(self, component: Component) -> dict[str, ParameterValue]:
        state = self.read([KEY])[KEY]
        return {"docker_group": True} if state.known and state.value == MEMBER else {}

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        if key != KEY or value not in (MEMBER, None):
            return 1, f"docker-access has no setting {key}"
        user = self._user()
        if user is None:
            return 1, "cannot tell the current user name"
        if value == MEMBER:
            argv = ["sudo", "--", "/usr/sbin/usermod", "--append", "--groups", GROUP, user]
        else:
            argv = ["sudo", "--", "/usr/bin/gpasswd", "--delete", user, GROUP]
        result = self.runner.run(argv)
        return result.code, "" if result.code == 0 else f"{argv[2].rsplit('/', 1)[-1]} exited with {result.code}"
