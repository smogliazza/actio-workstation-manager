"""Capture proposals (decision 0043): components, stacks and settings, reviewed before saving."""

from __future__ import annotations

import json

import pytest
from test_modules import World

from workstation_manager import api, cli
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Platform

UBUNTU = Platform("ubuntu", "26.04", "amd64")
EMAIL = "capture-canary-7f1e@example.org"


@pytest.fixture
def setup(tmp_path, system):
    world = World(system)
    service = Service(tmp_path / "home", world, UBUNTU)
    service.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    for package in ("git", "curl", "jq", "htop", "zsh"):
        system.installed[package] = "1.0-1"
    return service, world, system


def test_a_stack_is_proposed_when_its_required_members_are_present(setup):
    service, _, _ = setup
    proposal = service.capture_proposal("p", ["git", "curl", "jq", "htop"])
    (stack,) = proposal.profile.stacks
    assert (stack.id, stack.include, stack.exclude) == ("cli-essentials", ["htop"], ["tree", "unzip"])
    assert proposal.profile.components == []
    assert {r["component"]: r["stack"] for r in proposal.components} == {
        "curl": "cli-essentials", "git": "cli-essentials", "htop": "cli-essentials", "jq": "cli-essentials"
    }  # fmt: skip
    plain = service.capture_proposal("p", ["git", "curl"], stacks=False)
    assert plain.profile.stacks == [] and [c.id for c in plain.profile.components] == ["curl", "git"]
    # The same software is selected either way.
    _, via_stack = service.preview(proposal.profile)
    _, listed = service.preview(service.capture_proposal("q", ["git", "curl", "jq", "htop"], stacks=False).profile)
    assert {r["component"] for r in via_stack} == {r["component"] for r in listed}


def test_settings_are_proposed_public_by_default_personal_on_request(setup):
    service, world, _ = setup
    world.git.update({
        "init.defaultBranch": "trunk", "user.email": EMAIL,
        "alias.lg": "log --oneline", "alias.wipe": "!rm -rf .",
    })  # fmt: skip
    proposal = service.capture_proposal("p", ["git"])
    (git,) = proposal.profile.components
    assert git.parameters == {"default_branch": "trunk", "aliases": {"lg": "log --oneline"}}
    assert any("git.user_email: personal value left out" in n for n in proposal.notes)
    assert any("git.aliases: 1 entry not accepted (wipe)" in n for n in proposal.notes)
    mine = service.capture_proposal("p", ["git"], with_personal=True)
    assert mine.profile.components[0].parameters["user_email"] == EMAIL
    row = next(s for s in mine.settings if s["parameter"] == "user_email")
    assert row["value"] == "<personal>" and EMAIL not in json.dumps(mine.settings + mine.notes)
    # Saved, then exported for sharing: the personal value stays home.
    service.save_proposal(mine)
    assert "user_email" not in service.export_document("p", resolution=False).components[0].parameters


def test_login_shell_is_captured_only_for_the_current_shell(setup):
    service, world, _ = setup
    assert service.capture_proposal("p", ["zsh"]).profile.components[0].parameters == {}
    world.shell = "/usr/bin/zsh"
    proposal = service.capture_proposal("p", ["zsh"])
    assert proposal.profile.components[0].parameters == {"login_shell": True}


def test_capture_then_diff_shows_no_drift(setup):
    service, world, _ = setup
    world.git.update({"init.defaultBranch": "trunk", "alias.st": "status"})
    world.shell = "/usr/bin/zsh"
    service.capture("p", ["git", "curl", "zsh"])
    assert service.diff("p") == []
    world.git["alias.st"] = "status -sb"
    assert [f.code for f in service.diff("p")] == ["setting_mismatch"]


def test_selection_errors(setup):
    service, _, _ = setup
    with pytest.raises(WorkstationError) as caught:
        service.capture_proposal("p", [])
    assert caught.value.code == "nothing_selected"
    with pytest.raises(WorkstationError) as caught:
        service.capture_proposal("p", ["git", "tree"])
    assert caught.value.code == "component_unknown" and "tree" in caught.value.message


def test_cli_shows_the_proposal_and_asks(setup, monkeypatch, capsys):
    service, world, _ = setup
    world.git["init.defaultBranch"] = "trunk"
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)
    monkeypatch.setattr("builtins.input", lambda prompt: "no")
    assert cli.main(["capture", "p", "--include", "git,curl,jq"]) == 3
    out = capsys.readouterr().out
    assert "stack     cli-essentials (without tree, unzip)" in out and "git.default_branch: trunk" in out
    assert "p" not in service.store.profile_names()
    assert cli.main(["capture", "p", "--include", "git", "--dry-run"]) == 0
    assert "p" not in service.store.profile_names()
    capsys.readouterr()
    assert cli.main(["--json", "capture", "p", "--include", "git", "--dry-run"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["document"]["components"][0]["parameters"] == {"default_branch": "trunk"}
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.main(["capture", "p", "--include", "git"]) == 0 and "p" in service.store.profile_names()


def test_api_proposal_then_save(setup):
    service, world, _ = setup
    world.git.update({"init.defaultBranch": "trunk", "user.name": "Capture Canary"})
    body = {"name": "p", "components": ["git", "curl"], "with_personal": False, "stacks": True}
    proposed = api.handle(service, "capture_proposal", body)
    assert proposed["document"]["stacks"][0]["id"] == "cli-essentials"
    assert proposed["settings"] == [{"component": "git", "parameter": "default_branch", "sensitivity": "public",
                                     "value": "trunk"}]  # fmt: skip
    assert "Capture Canary" not in json.dumps(proposed) and "p" not in service.store.profile_names()
    assert api.handle(service, "capture", body)["saved"] == "p"
    assert service.get_profile("p").stacks[0].id == "cli-essentials"
