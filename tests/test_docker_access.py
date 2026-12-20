"""docker-access module (decision 0051): membership of the docker group, through the real engine and fake system."""

from __future__ import annotations

import pytest

from workstation_manager import document as doc
from workstation_manager.catalog import load_catalog
from workstation_manager.domain import SettingState
from workstation_manager.errors import WorkstationError
from workstation_manager.modules.docker import KEY, MEMBER, DockerAccessModule
from workstation_manager.service import Service
from workstation_manager.system import Platform, Result

UBUNTU = Platform("ubuntu", "26.04", "amd64")


class Groups:
    """Answers id, getent group docker, usermod --append --groups and gpasswd --delete; the rest goes to `fallback`."""

    def __init__(self, fallback=None) -> None:
        self.fallback = fallback
        self.group: list[str] | None = None  # None: no docker group (Docker not installed)
        self.calls: list[list[str]] = []

    def run(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        if argv == ["id", "-un"]:
            return Result(0, "tester\n")
        if argv == ["getent", "group", "docker"]:
            return Result(2, "") if self.group is None else Result(0, f"docker:x:988:{','.join(self.group)}\n")
        if argv[:3] == ["sudo", "--", "/usr/sbin/usermod"]:
            if self.group is None:
                return Result(6, "usermod: group 'docker' does not exist")
            self.group.append(argv[-1])
            return Result(0, "")
        if argv[:3] == ["sudo", "--", "/usr/bin/gpasswd"]:
            self.group = [m for m in self.group or [] if m != argv[4]]
            return Result(0, "")
        return self.fallback.run(argv) if self.fallback is not None else Result(0, "")

    def stream(self, argv, log):
        return self.fallback.stream(argv, log)


def test_parameter_maps_to_membership_and_false_means_leave_alone():
    module, docker = DockerAccessModule(Groups()), load_catalog().components["docker"]
    assert module.settings(docker, "docker_group", True) == [(KEY, MEMBER)]
    assert module.settings(docker, "docker_group", False) == []
    with pytest.raises(ValueError):
        module.settings(docker, "docker_group", "yes")


def test_read_tells_member_not_member_and_no_group():
    groups = Groups()
    module = DockerAccessModule(groups)
    assert module.read([KEY]) == {KEY: SettingState(False)}
    groups.group = ["alice"]
    assert module.read([KEY]) == {KEY: SettingState(True, None)}
    groups.group = ["alice", "tester"]
    assert module.read([KEY]) == {KEY: SettingState(True, MEMBER)}
    assert module.observe(load_catalog().components["docker"]) == {"docker_group": True}


def test_write_uses_fixed_commands_with_the_current_user():
    groups = Groups()
    groups.group = []
    module = DockerAccessModule(groups)
    assert module.write(KEY, MEMBER) == (0, "")
    assert groups.calls[-1] == ["sudo", "--", "/usr/sbin/usermod", "--append", "--groups", "docker", "tester"]
    assert module.write(KEY, None) == (0, "")
    assert groups.calls[-1] == ["sudo", "--", "/usr/bin/gpasswd", "--delete", "tester", "docker"]
    assert module.write(KEY, "admin")[0] == 1 and module.write("other", MEMBER)[0] == 1


def test_docker_access_is_a_root_module_and_needs_the_docker_package(tmp_path):
    from workstation_manager.catalog import ROOT_MODULES

    assert "docker-access" in ROOT_MODULES
    directory = tmp_path / "catalog"
    directory.mkdir()
    (directory / "x.yaml").write_text(
        "schema_version: 3\nkind: catalog\ncomponents:\n- id: notdocker\n  name: Not Docker\n  category: devops\n"
        "  license: MIT\n  platforms: [{distribution: ubuntu, releases: ['26.04']}]\n"
        "  install: [{method: apt, package: podman, source: ubuntu-archive, privileges: root, "
        "removal: keeps-configuration, verification: dpkg-status}]\n"
        "  configuration:\n    module: docker-access\n    parameters:\n"
        "    - {name: docker_group, type: boolean, scope: system, sensitivity: public, description: x}\n"
    )
    with pytest.raises(WorkstationError, match="must install one of docker.io"):
        load_catalog([directory])


@pytest.fixture
def svc(tmp_path, system) -> tuple[Service, Groups]:
    groups = Groups(system)
    system.available.update({"docker.io": "28.2.2-0ubuntu1"})
    created = Service(tmp_path / "home", groups, UBUNTU)
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return created, groups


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


def test_install_docker_join_the_group_then_remove_and_leave_it(svc, system):
    service, groups = svc
    original = system.stream

    def install(argv, log):
        code = original(argv, log)
        if "docker.io" in system.installed and groups.group is None:
            groups.group = []  # the package creates the group
        return code

    system.stream = install
    save(service, "- id: docker\n  parameters: {docker_group: true}\n")
    plan = service.build_plan("dev")
    assert [o.package for o in plan.operations] == ["docker.io"]
    assert [(s.key, s.before, s.after) for s in plan.settings] == [(KEY, "(read after install)", MEMBER)]
    assert "Docker access settings" in plan.privileged
    service.apply(plan.plan_id)
    assert groups.group == ["tester"]
    assert service.build_plan("dev").settings == [] and service.diff("dev") == []

    assert service.restorations("docker") == ["docker-group (docker-access) will be unset, as before"]
    service.remove("docker")
    assert groups.group == [] and "docker.io" not in system.installed


def test_without_the_parameter_membership_is_left_alone(svc, system):
    service, groups = svc
    groups.group = ["tester"]
    system.installed["docker.io"] = "28.2.2-0ubuntu1"
    save(service, "- id: docker\n")
    assert service.build_plan("dev").settings == []
    assert not [c for c in groups.calls if c[:1] == ["sudo"]]
