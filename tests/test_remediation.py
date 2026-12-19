"""Remediation (decision 0045): remedies for drift findings, and plans that prune what Workstation Manager installed."""

from __future__ import annotations

import pytest
from test_modules import World

from workstation_manager import api
from workstation_manager import document as doc
from workstation_manager.service import Service
from workstation_manager.system import Platform

UBUNTU = Platform("ubuntu", "26.04", "amd64")


def installed_by_plan(service: Service, components: list[str], name: str = "p") -> None:
    service.create_profile(name, [], components, replace=True)
    service.apply(service.build_plan(name).plan_id)


def test_dropped_components_are_pruned_only_on_request(service, system):
    installed_by_plan(service, ["git", "jq", "tree"])
    service.create_profile("p", [], ["git"], replace=True)
    drift = {f.code: f for f in service.diff("p")}
    assert drift["no_longer_requested"].remedy.startswith("workstation remove ")
    plain = service.build_plan("p")
    (note,) = [f for f in plain.findings if f.code == "prunable"]
    assert note.severity == "warning" and note.remedy == "workstation plan p --prune" and "jq, tree" in note.message
    assert plain.removals == [] and not plain.prune
    pruning = service.build_plan("p", prune=True)
    assert pruning.prune and sorted(o.package for o in pruning.removals) == ["jq", "tree"]
    assert {(c.action, c.package) for c in pruning.changes} == {("remove", "jq"), ("remove", "tree")}
    assert pruning.plan_id != plain.plan_id and "APT" in pruning.privileged
    service.apply(pruning.plan_id)
    assert "jq" not in system.installed and "tree" not in system.installed and "git" in system.installed
    assert {r["component"] for r in service.store.managed().values()} == {"git"}
    assert [s[-1] for s in system.streamed[-2:]] == ["jq", "tree"]
    assert service.diff("p") == [] and service.build_plan("p", prune=True).removals == []


def test_preexisting_software_is_never_pruned(service, system):
    system.installed["curl"] = "1.0-1"
    installed_by_plan(service, ["git", "curl"])
    service.create_profile("p", [], ["git"], replace=True)
    plan = service.build_plan("p", prune=True)
    assert plan.removals == [] and not [f for f in plan.findings if f.code == "prunable"]


def test_a_removal_that_would_take_other_packages_blocks_the_plan(service, system):
    installed_by_plan(service, ["git", "jq"])
    service.create_profile("p", [], ["git"], replace=True)
    system.removes = ["libonig5"]
    plan = service.build_plan("p", prune=True)
    assert plan.blocked and any(f.code == "not_removable" and "libonig5" in f.message for f in plan.findings)


def test_components_removed_together_may_depend_on_each_other(service, system):
    installed_by_plan(service, ["git", "composer"])  # composer needs php-cli, also installed by this plan
    service.create_profile("p", [], ["git"], replace=True)
    system.removes = ["composer"]  # APT removes composer with php-cli
    plan = service.build_plan("p", prune=True)
    assert not plan.blocked, plan.findings
    assert [o.component for o in plan.removals] == ["composer", "php-cli"]  # the dependent first
    service.apply(plan.plan_id)
    assert {r["component"] for r in service.store.managed().values()} == {"git"}


def test_pruning_restores_settings(tmp_path, system):
    world = World(system)
    service = Service(tmp_path / "home", world, UBUNTU)
    service.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    system.installed["git"] = "1.0-1"  # preexisting package: only its settings were ours
    world.git["init.defaultBranch"] = "master"
    service.save_profile(
        service.capture_proposal("p", ["git"]).profile.model_copy(
            update={"components": [doc.ComponentRef(id="git", parameters={"default_branch": "trunk"})]}
        )
    )
    service.apply(service.build_plan("p").plan_id)
    assert world.git["init.defaultBranch"] == "trunk"
    service.create_profile("p", [], ["curl"], replace=True)
    plan = service.build_plan("p", prune=True)
    assert plan.restores == ["git"] and plan.removals == []
    service.apply(plan.plan_id)
    assert world.git["init.defaultBranch"] == "master" and "git" in system.installed


def test_drift_findings_carry_remedies(service, system):
    installed_by_plan(service, ["git", "jq"])
    system.abbrev["jq"] = "iF "  # half-configured
    del system.installed["git"]
    found = {f.code: f.remedy for f in service.diff("p")}
    assert found["inconsistent"] == "workstation plan p"
    assert found["partial"].startswith("sudo dpkg --configure -a")


def test_version_mismatch_remedy_depends_on_what_is_available(service, system):
    system.installed["jq"] = "1.0-1"
    service.save_profile(
        doc.parse_profile(
            b"schema_version: 2\nkind: profile\nmetadata: {name: p}\n"
            b"target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
            b"components: [{id: jq, version: '>=2'}]\n"
        )
    )
    (finding,) = service.diff("p")
    assert finding.code == "version_mismatch" and finding.remedy.startswith("review the version constraint")
    system.available["jq"] = "2.1-1"
    (finding,) = service.diff("p")
    assert finding.remedy == "workstation plan p"


def test_cli_prune_asks_and_settings_only_plans_ask_too(run, system, service):
    installed_by_plan(service, ["git", "jq"])
    run("profile", "create", "p", "--component", "git", "--replace")
    code, out, _ = run("plan", "p", "--prune")
    assert code == 0 and "remove   apt     jq" in out and "(no longer requested)" in out
    plan_id = service.build_plan("p", prune=True).plan_id
    code, _, err = run("apply", plan_id, answer="no")
    assert code == 3 and "jq" in system.installed
    code, out, _ = run("diff", "p")
    assert "fix: workstation remove jq, or workstation plan p --prune" in out
    code, _, _ = run("apply", plan_id, answer="yes")
    assert code == 0 and "jq" not in system.installed


def test_api_plan_prune(service, system):
    installed_by_plan(service, ["git", "jq"])
    service.create_profile("p", [], ["git"], replace=True)
    plan = api.handle(service, "plan", {"name": "p", "prune": True})
    assert plan["prune"] and [o["package"] for o in plan["removals"]] == ["jq"]
    drift = api.handle(service, "diff", {"name": "p"})["findings"]
    assert drift[0]["remedy"].startswith("workstation remove jq")


@pytest.mark.parametrize("answer", ["no"])
def test_settings_only_plan_needs_confirmation(tmp_path, system, monkeypatch, capsys, answer):
    """Regression: a plan with only setting changes used to apply without asking (0.3.0 to 0.5.0)."""
    from workstation_manager import cli

    world = World(system)
    service = Service(tmp_path / "home", world, UBUNTU)
    service.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    system.installed["git"] = "1.0-1"
    service.save_profile(
        doc.parse_profile(
            b"schema_version: 2\nkind: profile\nmetadata: {name: p}\n"
            b"target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
            b"components: [{id: git, parameters: {default_branch: trunk}}]\n"
        )
    )
    plan = service.build_plan("p")
    assert plan.settings and not plan.operations
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    assert cli.main(["apply", plan.plan_id]) == 3
    assert "init.defaultBranch" not in world.git
