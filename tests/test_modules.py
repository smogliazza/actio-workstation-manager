"""The Git and login-shell configuration modules, against scripted command outputs.

The outputs follow git config(1), getent(1) and usermod(8); they are replaced by outputs recorded on the Ubuntu
26.04 VM in checkpoint 0.3.0-e. Every module also passes the contract test in test_settings.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from workstation_manager import document as doc
from workstation_manager.catalog import load_catalog
from workstation_manager.domain import SettingState
from workstation_manager.modules.git import GitConfigModule
from workstation_manager.modules.shell import KEY, LoginShellModule
from workstation_manager.service import Service
from workstation_manager.system import Platform, Result

UBUNTU = Platform("ubuntu", "26.04", "amd64")
CATALOG = load_catalog()
CANARY = "canary-91be@example.org"


class World:
    """Answers git config, id, getent and sudo usermod; anything else goes to `fallback` (the fake system)."""

    def __init__(self, fallback=None) -> None:
        self.fallback = fallback
        self.git: dict[str, str] = {}
        self.git_installed = True
        self.shell = "/bin/bash"
        self.calls: list[list[str]] = []
        self.usermod_code = 0

    def run(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        if argv[:3] == ["git", "config", "--global"]:
            if not self.git_installed:
                return Result(127, "command not found: git")
            option, key, *value = argv[3:]
            if option == "--get":
                return Result(0, self.git[key] + "\n") if key in self.git else Result(1, "")
            if option == "--replace-all":
                self.git[key] = value[0]
                return Result(0, "")
            if option == "--unset-all":
                return Result(0, "") if self.git.pop(key, None) is not None else Result(5, "")
        if argv == ["id", "-un"]:
            return Result(0, "tester\n")
        if argv == ["getent", "passwd", "tester"]:
            return Result(0, f"tester:x:1000:1000:Tester,,,:/home/tester:{self.shell}\n")
        if argv[:4] == ["sudo", "--", "/usr/sbin/usermod", "--shell"] and len(argv) == 6:
            if self.usermod_code == 0:
                self.shell = argv[4]  # the path after --shell
            return Result(self.usermod_code, "" if self.usermod_code == 0 else "usermod: failed")
        if self.fallback is not None:
            return self.fallback.run(argv)
        return Result(0, "")

    def stream(self, argv, log):
        return self.fallback.stream(argv, log)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def shells(tmp_path) -> Path:
    path = tmp_path / "shells"
    path.write_text("# /etc/shells: valid login shells\n/bin/sh\n/bin/bash\n/usr/bin/bash\n/usr/bin/zsh\n")
    return path


# -- git-config


def test_git_parameters_map_to_git_keys(world):
    git, component = GitConfigModule(world), CATALOG.components["git"]
    assert git.settings(component, "user_email", CANARY) == [("user.email", CANARY)]
    assert git.settings(component, "default_branch", "main") == [("init.defaultBranch", "main")]
    assert git.settings(component, "aliases", {"st": "status", "co": "checkout"}) == [
        ("alias.co", "checkout"),
        ("alias.st", "status"),
    ]
    with pytest.raises(ValueError):
        git.settings(component, "core_editor", "vim")


def test_git_read_tells_set_unset_and_unreadable(world):
    git = GitConfigModule(world)
    world.git["init.defaultBranch"] = "master"
    assert git.read(["init.defaultBranch", "user.email"]) == {
        "init.defaultBranch": SettingState(True, "master"),
        "user.email": SettingState(True, None),
    }
    world.git_installed = False
    assert git.read(["user.email"]) == {"user.email": SettingState(False)}


def test_git_write_uses_argument_lists_and_never_returns_values(world):
    git = GitConfigModule(world)
    assert git.write("alias.lg", "log --oneline --graph") == (0, "")
    assert world.calls[-1] == ["git", "config", "--global", "--replace-all", "alias.lg", "log --oneline --graph"]
    assert git.write("alias.lg", None) == (0, "")
    assert git.write("alias.lg", None) == (0, "")  # unsetting what is not set (exit 5) is fine
    world.git_installed = False
    code, message = git.write("user.email", CANARY)
    assert code == 127 and CANARY not in message


# -- login-shell


def test_login_shell_path_comes_from_code_not_from_data(world, shells):
    module = LoginShellModule(world, shells)
    assert module.settings(CATALOG.components["zsh"], "login_shell", True) == [(KEY, "/usr/bin/zsh")]
    assert module.settings(CATALOG.components["fish"], "login_shell", True) == [(KEY, "/usr/bin/fish")]
    assert module.settings(CATALOG.components["zsh"], "login_shell", False) == []
    with pytest.raises(ValueError):
        module.settings(CATALOG.components["git"], "login_shell", True)


def test_login_shell_read_parses_the_passwd_entry(world, shells):
    module = LoginShellModule(world, shells)
    assert module.read([KEY]) == {KEY: SettingState(True, "/bin/bash")}
    world.shell = ""
    assert module.read([KEY])[KEY] == SettingState(True, "")


def test_login_shell_write_uses_sudo_usermod_for_listed_shells_only(world, shells):
    module = LoginShellModule(world, shells)
    assert module.privileged and not module.can_unset
    assert module.write(KEY, "/usr/bin/fish") == (1, f"/usr/bin/fish is not listed in {shells}")
    assert module.write(KEY, None)[0] == 1
    assert world.shell == "/bin/bash" and not any(c[0] == "sudo" for c in world.calls)
    assert module.write(KEY, "/usr/bin/zsh") == (0, "")
    assert world.calls[-1] == ["sudo", "--", "/usr/sbin/usermod", "--shell", "/usr/bin/zsh", "tester"]
    assert world.shell == "/usr/bin/zsh"
    world.usermod_code = 1
    assert module.write(KEY, "/bin/bash") == (1, "usermod exited with 1")


def test_login_shell_components_must_install_a_known_shell(tmp_path):
    from workstation_manager.errors import WorkstationError

    directory = tmp_path / "catalog"
    directory.mkdir()
    (directory / "custom.yaml").write_text(
        "schema_version: 3\ncomponents:\n- id: myshell\n  name: m\n  category: tools\n  license: MIT\n"
        "  platforms: [{distribution: ubuntu, releases: ['26.04']}]\n"
        "  install: [{method: apt, package: myshell, source: ubuntu-archive, privileges: root, "
        "removal: keeps-configuration, verification: dpkg-status}]\n"
        "  configuration:\n    module: login-shell\n    parameters:\n"
        "    - {name: login_shell, type: boolean, scope: system, sensitivity: public, description: x}\n"
    )
    with pytest.raises(WorkstationError, match="must install one of bash, fish, zsh"):
        load_catalog([directory])


# -- through the engine, with the real modules


@pytest.fixture
def svc(tmp_path, system, shells) -> tuple[Service, World]:
    world = World(system)
    system.available.update({"zsh": "5.9-8", "fish": "4.0-1"})
    created = Service(tmp_path / "home", world, UBUNTU)
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    created.modules["login-shell"].shells = shells  # type: ignore[attr-defined]
    return created, world


def save(service: Service, components: str) -> None:
    service.save_profile(
        doc.parse_profile(
            (
                "schema_version: 2\nkind: profile\nmetadata: {name: dev}\n"
                "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
                f"components:\n{components}"
            ).encode()
        ),
        replace=True,
    )


PROFILE = f"""- id: git
  parameters: {{user_email: {CANARY}, default_branch: main, aliases: {{st: status}}}}
- id: zsh
  parameters: {{login_shell: true}}
"""


def test_profile_with_git_settings_and_zsh_as_login_shell(svc, system):
    service, world = svc
    system.installed["git"] = "1:2.53.0-1"
    world.git["init.defaultBranch"] = "master"
    save(service, PROFILE)
    plan = service.build_plan("dev")
    assert [o.package for o in plan.operations] == ["zsh"]
    assert {(s.key, s.before, s.after) for s in plan.settings} == {
        ("user.email", "(unset)", "<personal>"),
        ("init.defaultBranch", "master", "main"),
        ("alias.st", "(unset)", "status"),
        (KEY, "/bin/bash", "/usr/bin/zsh"),
    }
    assert plan.privileged == ["APT", "Login shell settings"]
    service.apply(plan.plan_id)
    assert world.git == {"user.email": CANARY, "init.defaultBranch": "main", "alias.st": "status"}
    assert world.shell == "/usr/bin/zsh"
    assert service.build_plan("dev").settings == [] and service.diff("dev") == []
    logs = "".join(p.read_text() for p in (service.home / "logs").glob("*.log"))
    assert "configure login-shell login-shell: /bin/bash -> /usr/bin/zsh" in logs and CANARY not in logs

    # Removing zsh puts the login shell back before the package goes, then git's settings stay (git is preexisting).
    assert service.restorations("zsh") == ["login-shell (login-shell) will be set back to /bin/bash"]
    service.remove("zsh")
    assert world.shell == "/bin/bash" and "zsh" not in system.installed
    usermods = [c for c in world.calls if c[:3] == ["sudo", "--", "/usr/sbin/usermod"]]
    assert [c[4] for c in usermods] == ["/usr/bin/zsh", "/bin/bash"]
    service.remove("git")  # restores git settings only; the package was there before
    assert world.git == {"init.defaultBranch": "master"} and system.installed["git"] == "1:2.53.0-1"


def test_git_settings_wait_for_git_when_the_plan_installs_it(svc, system):
    service, world = svc
    world.git_installed = False
    save(service, "- id: git\n  parameters: {default_branch: main}\n")
    plan = service.build_plan("dev")
    assert [o.package for o in plan.operations] == ["git"]
    assert [(s.key, s.before) for s in plan.settings] == [("init.defaultBranch", "(read after install)")]
    original = system.stream

    def install(argv, log):
        code = original(argv, log)
        world.git_installed = True
        return code

    system.stream = install
    service.apply(plan.plan_id)
    assert world.git == {"init.defaultBranch": "main"}
    assert [r[3] for r in service.store.settings()] == ["set_by_us"]


def test_two_login_shells_block_the_plan(svc):
    service, _ = svc
    save(service, "- {id: zsh, parameters: {login_shell: true}}\n- {id: fish, parameters: {login_shell: true}}\n")
    plan = service.build_plan("dev")
    assert plan.blocked and "parameter_conflict" in [f.code for f in plan.findings]


def test_bundled_example_with_configuration_plans(svc, system):
    service, world = svc
    system.installed.update({"git": "1:2.53.0-1", "curl": "8.18.0-1"})
    service.save_profile(doc.read_profile(Path(__file__).parents[1] / "examples" / "developer-configuration.yaml"))
    plan = service.build_plan("Developer configuration")
    assert not plan.blocked
    assert {s.key for s in plan.settings} == {"init.defaultBranch", "alias.st", "alias.co", "alias.lg", KEY}
    assert world.git == {}  # planning changes nothing
