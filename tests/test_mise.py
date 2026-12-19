"""mise through the engine (docs/decisions/0034): version choice within constraints, experimental, per user.

mise outputs here are synthetic (see test_adapter_contract.py); checkpoint 0.3.0-e records them on the VM.
"""

from __future__ import annotations

import json

import pytest

from workstation_manager import document as doc
from workstation_manager.service import Service
from workstation_manager.system import Platform, Result

UBUNTU = Platform("ubuntu", "26.04", "amd64")
NODE = ["18.20.8", "20.19.5", "22.11.0", "22.12.0", "24.11.1", "25.2.0"]


class MiseWorld:
    """Scripted mise on top of the fake system."""

    def __init__(self, fallback) -> None:
        self.fallback = fallback
        self.installed_mise = True
        self.tools: dict[str, str] = {}
        self.remote = {"node": NODE, "go": ["1.24.9", "1.25.4"]}
        self.offline = False
        self.streamed: list[list[str]] = []

    def run(self, argv):
        argv = list(argv)
        if argv[0] != "mise":
            return self.fallback.run(argv)
        if not self.installed_mise:
            return Result(127, "command not found: mise")
        if argv == ["mise", "--version"]:
            return Result(0, "2026.12.0 linux-x64\n")
        if argv == ["mise", "ls", "--global", "--json"]:
            data = {t: [{"version": v, "installed": True, "active": True}] for t, v in self.tools.items()}
            return Result(0, json.dumps(data))
        if argv[:2] == ["mise", "ls-remote"]:
            if self.offline:
                return Result(1, "mise ERROR failed to fetch\n")
            versions = self.remote.get(argv[2])
            return Result(0, "\n".join(versions) + "\n") if versions else Result(1, "mise ERROR tool not found\n")
        return Result(1, f"unscripted: {argv}")

    def stream(self, argv, log):
        argv = list(argv)
        if argv[0] != "mise":
            return self.fallback.stream(argv, log)
        self.streamed.append(argv)
        if argv[1] == "use":
            for spec in argv[4:]:
                tool, _, version = spec.partition("@")
                self.tools[tool] = version
        elif argv[1] == "unuse":
            self.tools.pop(argv[-1], None)
        return 0


@pytest.fixture
def env(tmp_path, system) -> tuple[Service, MiseWorld]:
    world = MiseWorld(system)
    created = Service(tmp_path / "home", world, UBUNTU)
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return created, world


def save(service: Service, components: str) -> None:
    service.save_profile(
        doc.parse_profile(
            (
                "schema_version: 2\nkind: profile\nmetadata: {name: rt}\n"
                "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
                f"components:\n{components}"
            ).encode()
        ),
        replace=True,
    )


def codes(findings) -> set[str]:
    return {f.code for f in findings}


def test_newest_release_within_the_constraint_is_planned(env):
    service, _ = env
    save(service, "- {id: nodejs, method: mise, version: '>=22,<23'}\n")
    plan = service.build_plan("rt")
    assert [(o.method, o.package, o.version) for o in plan.operations] == [("mise", "node", "22.12.0")]
    assert {"experimental", "simulation_approximate"} <= codes(plan.findings) and not plan.blocked
    assert plan.privileged == []  # per user, no sudo


def test_without_a_constraint_the_newest_release_is_planned(env):
    service, _ = env
    save(service, "- {id: nodejs, method: mise}\n")
    assert [o.version for o in service.build_plan("rt").operations] == ["25.2.0"]


def test_no_release_within_the_constraint_blocks_the_plan(env):
    service, _ = env
    save(service, "- {id: nodejs, method: mise, version: '>=19,<20'}\n")
    plan = service.build_plan("rt")
    assert plan.blocked and "version_unavailable" in codes(plan.findings)


def test_apt_stays_the_default_method(env):
    service, _ = env
    save(service, "- {id: nodejs}\n")
    service.context.runner.fallback.available["nodejs"] = "22.20.0+dfsg-1"  # type: ignore[attr-defined]
    assert [o.method for o in service.build_plan("rt").operations] == ["apt"]


def test_without_mise_the_runtime_is_deferred(env):
    service, world = env
    world.installed_mise = False
    world.fallback.available["mise"] = "2026.11.0-1"
    save(service, "- {id: mise}\n- {id: nodejs, method: mise, version: '>=22,<23'}\n")
    plan = service.build_plan("rt")
    assert [(o.method, o.package) for o in plan.operations] == [("apt", "mise")]
    assert any("mise is not installed" in d for d in plan.deferred) and not plan.blocked


def test_an_unreachable_registry_defers_instead_of_failing(env):
    service, world = env
    world.offline = True
    save(service, "- {id: nodejs, method: mise}\n")
    plan = service.build_plan("rt")
    assert plan.operations == [] and any("cannot reach the mise source" in d for d in plan.deferred)


def test_apply_pins_the_version_records_ownership_and_remove_unuses(env):
    service, world = env
    save(service, "- {id: nodejs, method: mise, version: '>=22,<23'}\n")
    plan = service.build_plan("rt")
    service.apply(plan.plan_id)
    assert world.streamed == [["mise", "use", "--yes", "--global", "node@22.12.0"]]
    assert service.store.managed()[("mise", "node")]["ownership"] == "installed_by_us"
    assert service.build_plan("rt").operations == [] and service.diff("rt") == []
    service.remove("nodejs")
    assert world.streamed[-1] == ["mise", "unuse", "--yes", "--global", "node"] and world.tools == {}


def test_a_runtime_installed_before_is_adopted_and_never_removed(env):
    service, world = env
    world.tools["node"] = "22.11.0"
    save(service, "- {id: nodejs, method: mise, version: '>=22,<23'}\n")
    plan = service.build_plan("rt")
    assert plan.operations == [] and [o.package for o in plan.adopt] == ["node"]
    service.apply(plan.plan_id)
    assert service.store.managed()[("mise", "node")]["ownership"] == "preexisting"


def test_capture_offers_runtimes_from_the_global_config(env):
    service, world = env
    world.tools["go"] = "1.25.4"
    found = {(c["component"], c["method"]) for c in service.inspect()["components"] if c["status"] == "installed"}
    assert ("golang", "mise") in found


def test_capture_keeps_the_mise_method(env):
    service, world = env
    world.tools["go"] = "1.25.4"
    service.capture("cap", ["golang"])
    (item,) = service.get_profile("cap").components
    assert (item.id, item.method) == ("golang", "mise")


def test_doctor_mentions_mise_only_when_a_profile_uses_it(env):
    service, world = env
    world.installed_mise = False
    assert "mise" not in codes(service.doctor())
    save(service, "- {id: nodejs, method: mise}\n")
    (finding,) = [f for f in service.doctor() if f.code == "mise"]
    assert "experimental" in finding.message and "apt install" not in finding.message
