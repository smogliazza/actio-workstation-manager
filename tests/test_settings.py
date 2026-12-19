"""The configuration engine (docs/decisions/0031–0033): plan, apply, restore and drift of settings.

A fake module stands in for the real ones (checkpoint 0.3.0-c); the module contract tests at the end run against
every module, so the real ones get the same checks.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from workstation_manager import cli
from workstation_manager import document as doc
from workstation_manager.catalog import Component, load_catalog
from workstation_manager.domain import SettingState
from workstation_manager.errors import WorkstationError
from workstation_manager.modules import UNKNOWN, ConfigModule
from workstation_manager.service import Service
from workstation_manager.services import diagnostics
from workstation_manager.system import Platform

UBUNTU = Platform("ubuntu", "26.04", "amd64")
CANARY = "canary-5d1e@example.org"
APT = (
    "{method: apt, package: %s, source: ubuntu-archive, privileges: root, removal: keeps-configuration, "
    "verification: dpkg-status}"
)
GIT = """  configuration:
    module: git-config
    parameters:
    - {name: user_name, type: string, scope: user, sensitivity: personal, description: Name}
    - {name: user_email, type: string, scope: user, sensitivity: %s, description: E-mail}
    - {name: default_branch, type: string, scope: user, sensitivity: public, description: Branch}
    - {name: aliases, type: string-map, scope: user, sensitivity: public, description: Aliases}
"""


def entry(cid: str, extra: str) -> str:
    return (
        f"- id: {cid}\n  name: {cid}\n  category: tools\n  license: MIT\n"
        f"  platforms: [{{distribution: ubuntu, releases: ['26.04']}}]\n  install: [{APT % cid}]\n{extra}"
    )


class FakeModule:
    """Keeps settings in a dictionary. `readable` False behaves like a program that is not installed yet."""

    privileged = False

    def __init__(self, name: str, label: str = "Fake") -> None:
        self.name, self.label = name, label
        self.values: dict[str, str] = {}
        self.readable = True
        self.fail = False
        self.writes: list[tuple[str, str | None]] = []
        self.reads = 0

    def settings(self, component: Component, parameter: str, value) -> list[tuple[str, str]]:
        if parameter == "aliases":
            return [(f"alias.{k}", v) for k, v in sorted(value.items())]
        if parameter == "login_shell":
            return [("shell", f"/usr/bin/{component.id}")] if value else []
        keys = {"user_name": "user.name", "user_email": "user.email", "default_branch": "init.defaultBranch"}
        return [(keys[parameter], value)]

    def read(self, keys: list[str]) -> dict[str, SettingState]:
        self.reads += 1
        if not self.readable:
            return {k: SettingState(False) for k in keys}
        return {k: SettingState(True, self.values.get(k)) for k in keys}

    def observe(self, component: Component) -> dict:
        keys = {"user.name": "user_name", "user.email": "user_email", "init.defaultBranch": "default_branch"}
        return {keys[k]: v for k, v in self.values.items() if k in keys}

    def write(self, key: str, value: str | None) -> tuple[int, str]:
        self.writes.append((key, value))
        if self.fail:
            return 1, "simulated failure"
        if value is None:
            self.values.pop(key, None)
        else:
            self.values[key] = value
        return 0, ""


@pytest.fixture
def git() -> FakeModule:
    return FakeModule("git-config", "Git")


@pytest.fixture
def svc(tmp_path, system, git) -> Service:
    directory = tmp_path / "catalog"
    directory.mkdir()
    body = entry("devgit", GIT % "personal") + entry("devgit-secret", GIT % "secret")
    (directory / "custom.yaml").write_text("schema_version: 3\ncomponents:\n" + body)
    system.available.update({p: "1.0-1" for p in ("devgit", "devgit-secret")})
    created = Service(tmp_path / "home", system, UBUNTU, catalog_dirs=[directory])
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    created.modules["git-config"] = git
    return created


def save(svc: Service, components: str, name: str = "cfg") -> None:
    svc.save_profile(
        doc.parse_profile(
            (
                f"schema_version: 2\nkind: profile\nmetadata: {{name: {name}}}\n"
                "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
                f"components:\n{components}"
            ).encode()
        ),
        replace=True,
    )


def apply(svc: Service, name: str = "cfg"):
    plan = svc.build_plan(name)
    assert not plan.blocked, plan.findings
    svc.apply(plan.plan_id)
    return plan


def everything_written(svc: Service) -> str:
    """Plans, history, logs and the diagnostic report: places where values must not appear."""
    logs = "".join(p.read_text() for p in (svc.home / "logs").glob("*.log"))
    return json.dumps(svc.store.history()) + logs + diagnostics.report(svc.context, [])


PERSONAL = f"- {{id: devgit, parameters: {{user_email: {CANARY}, default_branch: main, aliases: {{st: status}}}}}}\n"


# -- plan


def test_plan_lists_setting_changes_with_masked_values(svc, git):
    git.values["init.defaultBranch"] = "master"
    save(svc, PERSONAL)
    plan = svc.build_plan("cfg")
    shown = {(s.key, s.before, s.after) for s in plan.settings}
    assert shown == {
        ("user.email", "(unset)", "<personal>"),
        ("init.defaultBranch", "master", "main"),
        ("alias.st", "(unset)", "status"),
    }
    assert CANARY not in json.dumps(plan.to_dict())


def test_values_already_set_are_adopted_not_changed(svc, git, system):
    system.installed["devgit"] = "1.0-1"
    git.values.update({"user.email": CANARY, "init.defaultBranch": "main", "alias.st": "status"})
    save(svc, PERSONAL)
    plan = apply(svc)
    assert plan.settings == [] and {s.key for s in plan.settings_adopt} == {
        "user.email",
        "init.defaultBranch",
        "alias.st",
    }
    assert git.writes == []
    assert {r[3] for r in svc.store.settings()} == {"preexisting"}
    again = svc.build_plan("cfg")
    assert again.settings == [] and again.settings_adopt == []


def test_unreadable_setting_is_read_again_after_its_component_is_installed(svc, git, system):
    git.readable = False  # like git config before git is installed
    save(svc, PERSONAL)
    plan = svc.build_plan("cfg")
    assert {s.before for s in plan.settings} == {UNKNOWN} and [o.package for o in plan.operations] == ["devgit"]
    original = system.stream

    def install_then_readable(argv, log):
        code = original(argv, log)
        git.readable = True
        return code

    system.stream = install_then_readable
    svc.apply(plan.plan_id)
    assert git.values["user.email"] == CANARY


def test_unreadable_setting_is_deferred_when_nothing_installs_its_component(svc, git, system):
    git.readable = False
    system.installed["devgit"] = "1.0-1"  # installed, yet the module cannot read: nothing installs it now
    save(svc, PERSONAL)
    plan = svc.build_plan("cfg")
    assert plan.settings == [] and any("cannot be read" in d for d in plan.deferred)


# -- apply


def test_apply_sets_values_after_the_package_and_records_previous_ones(svc, git, system):
    git.values["init.defaultBranch"] = "master"
    save(svc, PERSONAL)
    apply(svc)
    assert system.installed["devgit"] == "1.0-1"
    assert git.values == {"init.defaultBranch": "main", "user.email": CANARY, "alias.st": "status"}
    rows = {r[1]: r for r in svc.store.settings()}
    assert rows["init.defaultBranch"][3:] == ("set_by_us", rows["init.defaultBranch"][4], "master", 1, "public")
    assert rows["user.email"][5] is None and rows["user.email"][7] == "personal"  # was unset
    assert all(CANARY not in str(r) for r in svc.store.settings())  # only a fingerprint of the value
    second = svc.build_plan("cfg")
    assert second.settings == [] and second.settings_adopt == [] and second.operations == []


def test_history_logs_and_report_never_contain_personal_values(svc, git):
    save(svc, PERSONAL)
    apply(svc)
    history = svc.store.history()
    ops = {o["package"]: o for o in history[0]["operations"] if o["action"] == "configure"}
    assert ops["user.email"]["version_after"] == "<personal>" and ops["alias.st"]["version_after"] == "status"
    assert CANARY not in everything_written(svc)  # the report is built from history and log tails


def test_a_failed_write_stops_and_is_recorded(svc, git):
    git.fail = True
    save(svc, PERSONAL)
    plan = svc.build_plan("cfg")
    with pytest.raises(WorkstationError) as caught:
        svc.apply(plan.plan_id)
    assert caught.value.code == "execution_failed" and "rolled back" in caught.value.message
    outcomes = [o["outcome"] for o in svc.store.history()[0]["operations"] if o["action"] == "configure"]
    assert outcomes == ["failed", "not_run", "not_run"]
    assert svc.store.history()[0]["outcome"] == "failed" and svc.store.settings() == []


def test_a_setting_changed_after_planning_makes_the_plan_stale(svc, git, system):
    system.installed["devgit"] = "1.0-1"
    save(svc, PERSONAL)
    plan = svc.build_plan("cfg")
    git.values["init.defaultBranch"] = "trunk"
    with pytest.raises(WorkstationError) as caught:
        svc.apply(plan.plan_id)
    assert caught.value.code == "plan_stale" and git.writes == []


def test_privileged_modules_are_named_in_the_plan(svc, git, system, run, monkeypatch):
    git.privileged = True
    system.installed["devgit"] = "1.0-1"
    save(svc, PERSONAL)
    assert "Git settings" in svc.build_plan("cfg").privileged
    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)
    code, out, _ = run("plan", "cfg")
    assert code == 0 and "Git settings are changed as root (through sudo)." in out
    assert "set      git-config  user.email: (unset) -> <personal>" in out and CANARY not in out


# -- remove and restore


def test_remove_restores_previous_values_then_removes_the_package(svc, git, system):
    git.values["init.defaultBranch"] = "master"
    save(svc, PERSONAL)
    apply(svc)
    notes = svc.restorations("devgit")
    assert "init.defaultBranch (git-config) will be set back to master" in notes
    assert "user.email (git-config) will be unset, as before" in notes
    assert svc.remove("devgit") == []
    assert git.values == {"init.defaultBranch": "master"} and "devgit" not in system.installed
    assert svc.store.settings() == []
    actions = [o["action"] for o in svc.store.history()[0]["operations"]]
    assert actions == ["restore", "restore", "restore", "remove"]


def test_a_value_changed_by_someone_else_is_left_alone(svc, git):
    save(svc, PERSONAL)
    apply(svc)
    git.values["alias.st"] = "status --short"  # the user edited it since
    warnings = svc.remove("devgit")
    assert warnings == ["alias.st was changed since Workstation Manager set it; left as is"]
    assert git.values["alias.st"] == "status --short"
    outcomes = {o["package"]: o["outcome"] for o in svc.store.history()[0]["operations"]}
    assert outcomes["alias.st"] == "skipped"


def test_secret_previous_values_are_never_stored(svc, git):
    git.values["user.email"] = "old-" + CANARY
    save(svc, f"- {{id: devgit-secret, parameters: {{user_email: {CANARY}}}}}\n")
    plan = svc.build_plan("cfg")
    assert [(s.before, s.after) for s in plan.settings] == [("<secret>", "<secret>")]
    apply(svc)
    assert all(CANARY not in str(r) for r in svc.store.settings())
    assert svc.restorations("devgit-secret") == [
        "user.email (git-config) will be unset; its previous value was secret and was not kept"
    ]
    svc.remove("devgit-secret")
    assert "user.email" not in git.values
    assert CANARY not in everything_written(svc)


def test_settings_of_a_preexisting_package_can_be_restored_alone(svc, git, system, run, monkeypatch):
    system.installed["devgit"] = "1.0-1"  # preexisting: never removed
    git.values["init.defaultBranch"] = "master"
    save(svc, "- {id: devgit, parameters: {default_branch: main}}\n")
    apply(svc)
    assert svc.removal("devgit") == []
    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)
    code, out, _ = run("remove", "devgit", answer="yes")
    assert code == 0 and "restore init.defaultBranch (git-config) will be set back to master" in out
    assert "stays installed" in out and "Settings restored." in out
    assert git.values["init.defaultBranch"] == "master" and system.installed["devgit"] == "1.0-1"


def test_adopted_settings_are_never_restored(svc, git, system):
    system.installed["devgit"] = "1.0-1"
    git.values["init.defaultBranch"] = "main"
    save(svc, "- {id: devgit, parameters: {default_branch: main}}\n")
    apply(svc)
    with pytest.raises(WorkstationError) as caught:
        svc.removal("devgit")
    assert caught.value.code == "not_removable"


# -- drift


def test_drift_reports_changed_and_no_longer_requested_settings(svc, git):
    save(svc, PERSONAL)
    apply(svc)
    assert svc.diff("cfg") == []
    git.values["init.defaultBranch"] = "trunk"
    found = {f.code: f for f in svc.diff("cfg")}
    assert found["setting_mismatch"].message == "devgit: init.defaultBranch differs from the profile"
    save(svc, f"- {{id: devgit, parameters: {{user_email: {CANARY}}}}}\n")
    codes = [f.code for f in svc.diff("cfg")]
    assert codes.count("no_longer_requested") == 2  # init.defaultBranch and alias.st
    assert all(CANARY not in f.message for f in svc.diff("cfg"))


# -- the module contract, for every module


def editor_home() -> Path:
    import tempfile

    return Path(tempfile.mkdtemp(prefix="wm-editor-"))


def modules() -> list[tuple[str, ConfigModule, Component, str, object]]:
    from test_modules import World

    from workstation_manager.modules.editor import DefaultEditorModule
    from workstation_manager.modules.git import GitConfigModule
    from workstation_manager.modules.shell import LoginShellModule

    catalog = load_catalog()
    shells = Path(__file__).parent / "fixtures" / "etc-shells"
    return [
        ("fake", FakeModule("git-config"), catalog.components["git"], "default_branch", "main"),
        ("git-config", GitConfigModule(World()), catalog.components["git"], "aliases", {"st": "status"}),
        ("login-shell", LoginShellModule(World(), shells), catalog.components["zsh"], "login_shell", True),
        (
            "default-editor",
            DefaultEditorModule(World(), editor_home()),
            catalog.components["vim"],
            "default_editor",
            True,
        ),
    ]


@pytest.mark.parametrize(("label", "module", "component", "parameter", "value"), modules(), ids=lambda v: str(v))
def test_module_contract(label, module, component, parameter, value):
    settings = module.settings(component, parameter, value)
    assert settings and all(isinstance(k, str) and isinstance(v, str) for k, v in settings)
    keys = [k for k, _ in settings]
    assert set(module.read(keys)) == set(keys)
    for key, setting in settings:
        code, message = module.write(key, setting)
        assert code == 0 and setting not in message  # modules never echo values: logs reach reports
        assert module.read([key])[key] == SettingState(True, setting)
        if getattr(module, "can_unset", True):
            code, message = module.write(key, None)
            assert code == 0 and setting not in message
            assert module.read([key])[key] == SettingState(True, None)
