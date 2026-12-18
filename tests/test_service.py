import pytest

from workstation_manager import document as doc
from workstation_manager.adapters.apt import parse_simulation
from workstation_manager.catalog import load_catalog
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Platform, upstream_version


def codes(findings):
    return {f.code for f in findings}


def make(service, **kwargs):
    return service.create_profile("p", kwargs.get("stacks", []), kwargs.get("components", ["git"]))


def test_plan_apply_is_idempotent_and_records_ownership(service, system):
    system.installed["curl"] = "1.0-1"
    make(service, components=["git", "curl"])
    plan = service.build_plan("p")
    assert [o.package for o in plan.operations] == ["git"]
    service.apply(plan.plan_id)
    owners = {r["component"]: r["ownership"] for r in service.store.managed().values()}
    assert owners == {"git": "installed_by_us", "curl": "preexisting"}
    assert service.build_plan("p").operations == []
    assert system.streamed[0][:2] == ["sudo", "--"] and "--no-remove" in system.streamed[0]


def test_dependencies_are_ordered_first(service):
    make(service, components=["composer"])
    assert [o.component for o in service.build_plan("p").operations] == ["php-cli", "composer"]


def test_stale_plan_is_refused(service, system):
    make(service)
    plan = service.build_plan("p")
    system.available["git"] = "2.0-1"
    with pytest.raises(WorkstationError) as caught:
        service.apply(plan.plan_id)
    assert caught.value.code == "plan_stale" and not system.streamed


def test_removals_block(service, system):
    system.removes = ["important"]
    make(service)
    plan = service.build_plan("p")
    assert plan.blocked and "would_remove" in codes(plan.findings)


def test_failure_claims_nothing(service, system):
    make(service)
    plan = service.build_plan("p")
    system.fail = True
    with pytest.raises(WorkstationError) as caught:
        service.apply(plan.plan_id)
    assert caught.value.code == "execution_failed" and service.store.managed() == {}


@pytest.mark.parametrize(
    ("component", "code"),
    [
        ("{id: nope}", "component_unknown"),
        ("{id: git, version: '>=9'}", "version_unavailable"),
        ("{id: git, method: flatpak}", "method_unsupported"),
        ("{id: wget}", "dependency_missing"),
    ],
)
def test_import_findings_block_planning(service, component, code):
    text = f"""schema_version: 1
kind: profile
metadata: {{name: p}}
target: {{distributions: [{{id: ubuntu, releases: ["26.04"]}}], architectures: [amd64]}}
components: [{component}]
"""
    service.save_profile(doc.parse_profile(text.encode()))
    plan = service.build_plan("p")
    assert plan.blocked and code in codes(plan.findings)


def test_other_platform_is_incompatible(tmp_path, system, service):
    make(service)
    other = Service(tmp_path / "home", system, Platform("debian", "13", "amd64"))
    assert "platform_incompatible" in codes(other.build_plan("p").findings)


def test_flatpak_is_deferred_until_available(service, system):
    system.available["flatpak"] = "1.0"
    make(service, components=["bruno"])
    plan = service.build_plan("p")
    assert [o.package for o in plan.operations] == ["flatpak"] and plan.deferred and not plan.blocked


def test_export_import_round_trip_keeps_intent_and_no_secrets(service, system, tmp_path, monkeypatch):
    monkeypatch.setenv("API_TOKEN", "canary-123")
    system.installed["git"] = "1:2.0-1"
    service.create_profile("p", ["cli-essentials"], [], include=["htop"])
    target = tmp_path / "p.yaml"
    doc.write_profile(service.export_document("p"), target)
    text = target.read_text()
    assert "canary" not in text and "secret-internal-tool" not in text and str(tmp_path) not in text
    other = Service(tmp_path / "second", system, service.platform)
    other.save_profile(doc.read_profile(target))
    assert other.export_document("p", resolution=False) == service.export_document("p", resolution=False)


def test_capture_requires_selection_and_diff_is_read_only(service, system):
    system.installed.update(git="1.0-1", jq="1.0-1")
    assert "apt:secret-internal-tool" in service.inspect()["unrecognized"]
    with pytest.raises(WorkstationError):
        service.capture("c", [])
    service.capture("c", ["git"])
    assert service.diff("c") == []
    del system.installed["git"]
    assert codes(service.diff("c")) == {"missing"} and not system.streamed


def test_remove_only_what_we_installed(service, system):
    system.installed["curl"] = "1.0-1"
    make(service, components=["git", "curl"])
    service.apply(service.build_plan("p").plan_id)
    with pytest.raises(WorkstationError):
        service.removal("curl")
    system.removes = ["something-else"]
    with pytest.raises(WorkstationError, match="something-else"):
        service.remove("git")
    system.removes = []
    service.remove("git")
    assert "git" not in system.installed


def test_unsafe_custom_catalog_is_rejected(tmp_path):
    (tmp_path / "c.yaml").write_text(
        "schema_version: 1\ncomponents:\n- {id: evil, name: e, category: x,\n"
        "   platforms: [{distribution: ubuntu, releases: ['26.04']}], install: [{method: apt, package: sudo-}]}\n"
    )
    with pytest.raises(WorkstationError, match="unsafe package"):
        load_catalog([tmp_path])


def test_parsing_helpers():
    out = "Inst a [1] (2 x [amd64])\nRemv b [3]\nInst c (4 x [amd64])\nConf c (4)"
    assert [(c.action, c.package, c.version) for c in parse_simulation(out)] == [
        ("upgrade", "a", "2"),
        ("remove", "b", "3"),
        ("install", "c", "4"),
    ]
    assert upstream_version("1:2.53.0-1ubuntu1.2") == "2.53.0"


def test_catalog_cycle_is_reported(tmp_path):
    entry = (
        "- {{id: {i}, name: n, category: x, platforms: [{{distribution: ubuntu, releases: ['26.04']}}], "
        "install: [{{method: apt, package: pkg-{i}}}], dependencies: [{d}]}}\n"
    )
    (tmp_path / "c.yaml").write_text(
        "schema_version: 1\ncomponents:\n" + entry.format(i="aa", d="bb") + entry.format(i="bb", d="aa")
    )
    with pytest.raises(WorkstationError) as caught:
        load_catalog([tmp_path])
    assert caught.value.code == "dependency_cycle" and "aa -> bb -> aa" in caught.value.message


def test_conflicting_components_block_the_plan(service):
    make(service, components=["mariadb-server", "mysql-server"])
    plan = service.build_plan("p")
    assert plan.blocked and any(f.code == "conflict" and "mariadb-server" in f.message for f in plan.findings)


def test_excluding_a_required_member_is_a_conflict(service):
    text = """schema_version: 1
kind: profile
metadata: {name: p}
target: {distributions: [{id: ubuntu, releases: ["26.04"]}], architectures: [amd64]}
stacks: [{id: cli-essentials, version: 1, exclude: [git]}]
"""
    service.save_profile(doc.parse_profile(text.encode()))
    assert "conflict" in codes(service.build_plan("p").findings)


def test_secrets_in_local_state_never_reach_an_export(service, system, tmp_path):
    canary = "CANARY-db-7f3a"
    system.installed["git"] = "1.0-1"
    make(service)
    service.store.log("apply", canary, canary)
    service.store.save_plan("abc", "p", {"digest": canary})
    service.store.record("git", "apt", "git", "preexisting", canary)
    for fmt in ("yaml", "json"):
        target = tmp_path / f"p.{fmt}"
        doc.write_profile(service.export_document("p"), target)
        text = target.read_text()
        assert canary not in text and str(service.home) not in text
