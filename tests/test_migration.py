"""Compatibility report, selective import and intent comparison (decision 0044), on the fake system."""

from __future__ import annotations

import json

import pytest

from workstation_manager import api
from workstation_manager import document as doc
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Platform

UBUNTU = Platform("ubuntu", "26.04", "amd64")
OLD_ONLY = """schema_version: 3
components:
- id: old-tool
  name: Old tool
  category: tools
  license: MIT
  platforms: [{distribution: ubuntu, releases: ['24.04']}]
  install: [{method: apt, package: old-tool, source: ubuntu-archive, privileges: root, removal: keeps-configuration,
             verification: dpkg-status}]
- id: needs-fish
  name: Needs fish
  category: tools
  license: MIT
  platforms: [{distribution: ubuntu, releases: ['26.04']}]
  install: [{method: apt, package: needs-fish, source: ubuntu-archive, privileges: root,
             removal: keeps-configuration, verification: dpkg-status}]
  dependencies: [fish]
"""


def profile(stacks: str = "[]", components: str = "[]", resolution: str = "") -> doc.Profile:
    text = (
        "schema_version: 2\nkind: profile\nmetadata: {name: moved}\n"
        "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
        f"stacks: {stacks}\ncomponents: {components}\n{resolution}"
    )
    return doc.parse_profile(text.encode())


@pytest.fixture
def svc(tmp_path, system) -> Service:
    folder = tmp_path / "catalog"
    folder.mkdir()
    (folder / "extra.yaml").write_text(OLD_ONLY)
    system.available["needs-fish"] = "1.0-1"
    created = Service(tmp_path / "home", system, UBUNTU, catalog_dirs=[folder])
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return created


def kinds(svc: Service, p: doc.Profile) -> dict[str, str]:
    return {c.component: c.kind for c in svc.compatibility(p)}


def test_each_compatibility_class(svc, system):
    system.installed["tree"] = "2.0-1"
    p = profile(
        stacks="[{id: no-such-stack, version: 1}]",
        components="[{id: git}, {id: tree}, {id: nosuch}, {id: old-tool}, {id: curl, method: flatpak}, "
        "{id: jq, version: '>=9'}, {id: fish}, {id: htop}, {id: bruno}, "
        "{id: unzip, parameters: {login_shell: true}}]",
    )
    found = kinds(svc, p)
    assert found["git"] == "ok" and found["tree"] == "ok"
    assert found["stack:no-such-stack"] == "unknown" and found["nosuch"] == "unknown"
    assert found["old-tool"] == "not_listed"
    assert found["curl"] == "method_unavailable"
    assert found["jq"] == "version_unsatisfiable"
    assert found["fish"] == "package_unavailable"
    assert found["bruno"] == "deferred"  # Flatpak is not installed yet: the plan installs it first
    assert found["unzip"] == "settings_invalid"
    assert next(c for c in svc.compatibility(p) if c.component == "flatpak").reason == "needed by bruno"


def test_only_keeps_named_stacks_and_components_and_members_become_components(svc):
    p = profile(
        stacks="[{id: cli-essentials, version: 1, include: [htop]}]",
        components="[{id: tree}, {id: unzip}]",
    )
    chosen, left = svc.select_profile(p, only=["htop", "unzip"])
    assert chosen.stacks == [] and [c.id for c in chosen.components] == ["unzip", "htop"]
    assert ("stack cli-essentials", "not chosen") in left and ("tree", "not chosen") in left
    with pytest.raises(WorkstationError) as caught:
        svc.select_profile(p, only=["php-cli"])
    assert caught.value.code == "bad_request" and "not in this profile: php-cli" in caught.value.message


def test_exclude_stack_members_components_and_settings(svc):
    p = profile(
        stacks="[{id: cli-essentials, version: 1, include: [htop]}]",
        components="[{id: git, parameters: {default_branch: trunk}}, {id: tree}]",
    )
    chosen, left = svc.select_profile(p, exclude=["jq", "htop", "tree"], without_settings=True)
    (stack,) = chosen.stacks
    assert stack.exclude == ["jq", "tree"] and stack.include == []  # tree is also a recommended member
    assert [(c.id, c.parameters) for c in chosen.components] == [("git", {})]
    assert ("git settings", "left out (--without-settings)") in left
    with pytest.raises(WorkstationError) as caught:
        svc.select_profile(p, exclude=["curl"])
    assert (
        "required by stack cli-essentials" in caught.value.message
        and "--exclude cli-essentials" in caught.value.message
    )
    chosen, _ = svc.select_profile(p, exclude=["cli-essentials"])
    assert chosen.stacks == []


def test_drop_incompatible_leaves_out_what_cannot_work_and_says_why(svc):
    p = profile(
        stacks="[{id: python-development, version: 1}]",
        components="[{id: nosuch}, {id: old-tool}, {id: needs-fish}, {id: jq}, "
        "{id: unzip, parameters: {login_shell: true}}]",
    )
    chosen, left = svc.select_profile(p, drop_incompatible=True)
    # python3 is not available on the fake system: its stack is replaced by its other members, then python3-venv
    # (which needs python3) goes too; git stays.
    assert chosen.stacks == []
    assert sorted(c.id for c in chosen.components) == ["git", "jq", "unzip"]
    assert next(c for c in chosen.components if c.id == "unzip").parameters == {}
    reasons = dict(left)
    assert reasons["nosuch"].startswith("unknown") and reasons["old-tool"].startswith("not_listed")
    assert reasons["needs-fish"] == "needs fish (package_unavailable)"
    assert "needs python3" in reasons["stack python-development"]
    assert all(c.kind in ("ok", "deferred") for c in svc.compatibility(chosen))


def test_resolution_keeps_only_imported_components(svc):
    p = profile(
        components="[{id: git}, {id: tree}]",
        resolution="resolution: {components: [{id: git, installed_version: '1'}, {id: tree, installed_version: '2'}]}",
    )
    chosen, _ = svc.select_profile(p, exclude=["tree"])
    assert chosen.resolution is not None and [c.id for c in chosen.resolution.components] == ["git"]


def test_compare_ignores_metadata_and_snapshots_and_masks_personal_values(svc):
    svc.save_profile(profile(components="[{id: git, parameters: {user_email: a@example.org, default_branch: main}}]"))
    exported = svc.export_document("moved", resolution=True)
    renamed = exported.model_copy(update={"metadata": doc.Metadata(name="other", description="x")})
    same_intent = renamed.model_copy(update={"components": svc.get_profile("moved").components})
    assert svc.compare(svc.get_profile("moved"), same_intent) == []
    changed = profile(
        stacks="[{id: cli-essentials, version: 1}]",
        components="[{id: git, method: apt, parameters: {user_email: b@example.org, default_branch: trunk}}, "
        "{id: jq, version: '>=1.6'}]",
    )
    differences = {d.where: (d.left, d.right) for d in svc.compare(svc.get_profile("moved"), changed)}
    assert differences == {
        "stack cli-essentials": ("(absent)", "present"),
        "component git parameter default_branch": ("main", "trunk"),
        "component git parameter user_email": ("(set)", "(set)"),
        "component jq": ("(absent)", "present"),
    }  # method apt is git's default: not a difference
    assert "example.org" not in json.dumps(list(differences.values()))


def test_cli_import_options_compare_and_inspect(svc, monkeypatch, capsys, tmp_path):
    from workstation_manager import cli

    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)
    source = tmp_path / "moved.yaml"
    doc.write_profile(profile(components="[{id: git}, {id: tree}, {id: nosuch}]"), source)
    assert cli.main(["profile", "inspect", str(source)]) == 3
    assert "nosuch               unknown" in capsys.readouterr().out
    assert cli.main(["profile", "import", str(source), "--exclude", "nosuch,tree"]) == 0
    captured = capsys.readouterr()
    assert "Left out:\n  nosuch: excluded\n  tree: excluded" in captured.err
    assert [c.id for c in svc.get_profile("moved").components] == ["git"]
    assert cli.main(["profile", "compare", "moved", str(source)]) == 3
    out = capsys.readouterr().out
    assert "component nosuch: (absent) -> present" in out and "component tree: (absent) -> present" in out
    again = tmp_path / "again.yaml"
    doc.write_profile(svc.export_document("moved"), again)
    assert cli.main(["profile", "compare", "moved", str(again)]) == 0
    assert "Same intent." in capsys.readouterr().out
    assert cli.main(["--json", "profile", "compare", str(again), str(source)]) == 3
    assert {d["where"] for d in json.loads(capsys.readouterr().out)} == {"component nosuch", "component tree"}


def test_api_inspect_import_and_compare(svc):
    text = doc.dump_profile(profile(components="[{id: git}, {id: fish}]"))
    preview = api.handle(svc, "inspect", {"text": text})
    assert {c["component"]: c["kind"] for c in preview["compatibility"]}["fish"] == "package_unavailable"
    assert "moved" not in svc.store.profile_names()
    imported = api.handle(svc, "import", {"text": text, "drop_incompatible": True})
    assert imported["saved"] == "moved" and imported["left_out"][0]["what"] == "fish"
    result = api.handle(svc, "compare", {"name": "moved", "text": text})
    assert result == {
        "same": False,
        "differences": [{"where": "component fish", "left": "(absent)", "right": "present"}],
    }
