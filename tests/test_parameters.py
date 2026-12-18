"""Typed component parameters (docs/decisions/0031, 0033): formats, validation and export rules."""

from __future__ import annotations

import json
import typing
from pathlib import Path

import jsonschema
import pytest
import yaml

from workstation_manager import configuration as config
from workstation_manager import document as doc
from workstation_manager.catalog import Configuration, load_catalog, resolve
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Platform

ROOT = Path(__file__).resolve().parents[1]
UBUNTU = Platform("ubuntu", "26.04", "amd64")
EXAMPLE = (ROOT / "examples" / "backend-developer.yaml").read_text()
APT = (
    "{method: apt, package: %s, source: ubuntu-archive, privileges: root, removal: keeps-configuration, "
    "verification: dpkg-status}"
)
GIT_CONFIG = """  configuration:
    module: git-config
    parameters:
    - {name: user_name, type: string, scope: user, sensitivity: personal, description: Name in commits}
    - {name: user_email, type: string, scope: user, sensitivity: %s, description: E-mail in commits}
    - {name: default_branch, type: string, scope: user, sensitivity: public, description: First branch,
       default: main}
    - {name: aliases, type: string-map, scope: user, sensitivity: public, description: Git aliases}
"""
SHELL = """  configuration:
    module: login-shell
    parameters:
    - {name: login_shell, type: boolean, scope: system, sensitivity: public, description: Use as login shell}
"""
CANARY = "canary-7f3a9c@example.org"


def entry(cid: str, extra: str) -> str:
    return (
        f"- id: {cid}\n  name: {cid}\n  category: tools\n  license: MIT\n"
        f"  platforms: [{{distribution: ubuntu, releases: ['26.04']}}]\n  install: [{APT % cid}]\n{extra}"
    )


def write_catalog(tmp_path: Path, body: str, version: int = 3) -> Path:
    directory = tmp_path / "catalog"
    directory.mkdir(exist_ok=True)
    (directory / "custom.yaml").write_text(f"schema_version: {version}\ncomponents:\n{body}")
    return directory


CATALOG = (
    entry("devgit", GIT_CONFIG % "personal")
    + entry("devgit-secret", GIT_CONFIG % "secret")
    + entry("shell-a", SHELL)
    + entry("shell-b", SHELL)
)


@pytest.fixture
def custom(tmp_path):
    return write_catalog(tmp_path, CATALOG)


@pytest.fixture
def svc(tmp_path, system, custom):
    system.available.update({p: "1.0-1" for p in ("devgit", "devgit-secret", "shell-a", "shell-b")})
    created = Service(tmp_path / "home", system, UBUNTU, catalog_dirs=[custom])
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return created


def profile(components: str) -> doc.Profile:
    return doc.parse_profile(
        (
            "schema_version: 2\nkind: profile\nmetadata: {name: cfg}\n"
            "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
            f"components:\n{components}"
        ).encode()
    )


def codes(findings) -> list[str]:
    return [f.code for f in findings]


# -- profile format 2 and the v1 -> v2 migration


def test_v1_example_migrates_to_v2_with_the_same_meaning():
    migrated = doc.parse_profile(EXAMPLE.encode())
    assert migrated.schema_version == 2
    assert migrated == doc.parse_profile(EXAMPLE.replace("schema_version: 1", "schema_version: 2").encode())


@pytest.mark.parametrize(
    "component",
    ["- {id: git, parameters: {user_name: x}}", "- {id: git, method: mise}"],
)
def test_v1_documents_keep_the_v1_rules(component):
    text = EXAMPLE.replace("components:\n", f"components:\n  {component}\n", 1)
    with pytest.raises(WorkstationError) as caught:
        doc.parse_profile(text.encode())
    assert caught.value.code == "schema_invalid" and "schema_version 2" in caught.value.message


@pytest.mark.parametrize(
    "value",
    ["{user_name: [a]}", "{user_name: 3}", "{UserName: x}", "{user_name: {a: [b]}}", '{user_name: "a\\e[2J"}'],
)
def test_parameter_values_have_a_closed_shape(value):
    with pytest.raises(WorkstationError) as caught:
        profile(f"- {{id: devgit, parameters: {value}}}\n")
    assert caught.value.code == "schema_invalid"


def test_published_profile_schema_is_generated_from_the_models():
    published = json.loads((ROOT / "schemas" / "profile-v2.schema.json").read_text())
    assert published == doc.profile_schema(), "regenerate schemas/profile-v2.schema.json from doc.profile_schema()"
    good = profile("- {id: devgit, parameters: {aliases: {st: status}, login: true}}\n")
    jsonschema.validate(yaml.safe_load(doc.dump_profile(good)), published)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**yaml.safe_load(doc.dump_profile(good)), "components": []}, published)


# -- catalog format 3


def test_catalog_modules_match_the_code():
    literal = typing.get_args(Configuration.model_fields["module"].annotation)
    assert set(literal) == set(config.MODULES)


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        ("{name: user_shell, type: string, scope: user, sensitivity: public, description: x}", "no parameter"),
        ("{name: user_name, type: boolean, scope: user, sensitivity: personal, description: x}", "expects type"),
        ("{name: user_name, type: string, scope: system, sensitivity: personal, description: x}", "expects type"),
        ("{name: user_name, type: string, scope: user, sensitivity: public, description: x}", "at least personal"),
        ("{name: aliases, type: string-map, scope: user, sensitivity: public, description: x, values: [a]}", "only"),
        ("{name: user_email, type: string, scope: user, sensitivity: personal, description: x, default: no@}", "email"),
        ("{name: user_name, type: string, scope: user, sensitivity: personal, description: x, run: sh}", "Extra"),
    ],
)
def test_catalog_declarations_must_match_their_module(tmp_path, declaration, message):
    body = entry("devgit", f"  configuration:\n    module: git-config\n    parameters:\n    - {declaration}\n")
    with pytest.raises(WorkstationError, match=message) as caught:
        load_catalog([write_catalog(tmp_path, body)])
    assert caught.value.code == "catalog_invalid"


def test_unknown_module_is_rejected(tmp_path):
    body = entry("x", "  configuration:\n    module: dotfiles\n    parameters: []\n")
    with pytest.raises(WorkstationError, match="catalog_invalid|module"):
        load_catalog([write_catalog(tmp_path, body)])


def test_catalog_format_2_cannot_declare_configuration(tmp_path):
    with pytest.raises(WorkstationError, match="format 3"):
        load_catalog([write_catalog(tmp_path, entry("devgit", GIT_CONFIG % "personal"), version=2)])
    load_catalog([write_catalog(tmp_path, entry("devgit", ""), version=2)])  # without it, format 2 still loads


# -- validation against the catalog


@pytest.mark.parametrize(
    ("parameters", "code"),
    [
        ("{user_email: not-an-address}", "parameter_invalid"),
        ("{default_branch: ../main}", "parameter_invalid"),
        ("{default_branch: feature.lock}", "parameter_invalid"),
        ("{aliases: {pwn: '!rm -rf ~'}}", "parameter_invalid"),  # would run a shell command
        ("{aliases: {pwn: '  !sh'}}", "parameter_invalid"),
        ("{aliases: {'Bad Name': status}}", "parameter_invalid"),
        ("{user_name: true}", "parameter_invalid"),
        ("{login_shell: true}", "parameter_unknown"),
    ],
)
def test_values_are_checked_against_the_declaration(custom, parameters, code):
    catalog = load_catalog([custom])
    found = resolve(profile(f"- {{id: devgit, parameters: {parameters}}}\n"), catalog, UBUNTU).findings
    assert code in codes(found)


def test_component_without_configuration_accepts_no_parameters(custom):
    found = resolve(profile("- {id: git, parameters: {user_name: x}}\n"), load_catalog([custom]), UBUNTU).findings
    assert "parameter_unknown" in codes(found)


def test_aliases_map_is_bounded():
    many = ", ".join(f"a{i}: status" for i in range(config.MAX_MAP_ENTRIES + 1))
    with pytest.raises(WorkstationError) as caught:
        profile(f"- {{id: devgit, parameters: {{aliases: {{{many}}}}}}}\n")
    assert caught.value.code == "schema_invalid"


def test_only_one_login_shell(custom):
    two = "- {id: shell-a, parameters: {login_shell: true}}\n- {id: shell-b, parameters: {login_shell: true}}\n"
    assert "parameter_conflict" in codes(resolve(profile(two), load_catalog([custom]), UBUNTU).findings)
    one = "- {id: shell-a, parameters: {login_shell: true}}\n- {id: shell-b, parameters: {login_shell: false}}\n"
    assert "parameter_conflict" not in codes(resolve(profile(one), load_catalog([custom]), UBUNTU).findings)


def test_valid_parameters_reach_the_selection_and_are_pending(custom):
    selection = resolve(
        profile("- {id: devgit, parameters: {default_branch: main, aliases: {st: status}}}\n"),
        load_catalog([custom]),
        UBUNTU,
    )
    assert codes(selection.findings) == ["configuration_pending"]
    assert selection.findings[0].severity == "warning"
    (item,) = selection.items
    assert item.parameters == {"default_branch": "main", "aliases": {"st": "status"}}


def test_mise_method_is_unsupported_until_the_adapter_exists(custom):
    found = resolve(profile("- {id: git, method: mise}\n"), load_catalog([custom]), UBUNTU).findings
    assert "method_unsupported" in codes(found)


def test_invalid_parameters_block_the_plan(svc):
    svc.save_profile(profile("- {id: devgit, parameters: {user_email: nope}}\n"))
    assert svc.build_plan("cfg").blocked


def test_pending_configuration_does_not_block_the_plan(svc):
    svc.save_profile(profile("- {id: devgit, parameters: {default_branch: main}}\n"))
    plan = svc.build_plan("cfg")
    assert not plan.blocked and "configuration_pending" in codes(plan.findings)


# -- export (decision 0033)

PERSONAL = f"- {{id: devgit, parameters: {{user_name: Ada, user_email: {CANARY}, default_branch: main}}}}\n"


def test_personal_values_are_left_out_by_default(svc, tmp_path):
    svc.save_profile(profile(PERSONAL))
    exported, omitted = svc.export_with_omissions("cfg", resolution=False)
    assert omitted == ["devgit.user_name", "devgit.user_email"]
    assert exported.components[0].parameters == {"default_branch": "main"}
    target = tmp_path / "out.yaml"
    doc.write_profile(exported, target)
    assert CANARY not in target.read_text() and "Ada" not in target.read_text()


def test_include_personal_keeps_them(svc):
    svc.save_profile(profile(PERSONAL))
    exported, omitted = svc.export_with_omissions("cfg", resolution=False, include_personal=True)
    assert omitted == [] and exported.components[0].parameters["user_email"] == CANARY


def test_secret_values_are_never_exported(svc):
    svc.save_profile(profile(f"- {{id: devgit-secret, parameters: {{user_email: {CANARY}}}}}\n"))
    exported, omitted = svc.export_with_omissions("cfg", resolution=False, include_personal=True)
    assert omitted == ["devgit-secret.user_email"] and CANARY not in doc.dump_profile(exported)
    assert CANARY not in doc.dump_profile(svc.shown_profile("cfg"))
    assert CANARY in doc.dump_profile(svc.get_profile("cfg"))  # still stored locally, for apply


def test_parameters_unknown_to_the_catalog_are_left_out(svc):
    svc.save_profile(profile(f"- {{id: git, parameters: {{token: {CANARY}}}}}\n"))  # saved despite the error
    exported, omitted = svc.export_with_omissions("cfg", resolution=False, include_personal=True)
    assert omitted == ["git.token"] and CANARY not in doc.dump_profile(exported)


def test_export_reimports(svc, tmp_path):
    svc.save_profile(profile(PERSONAL))
    target = tmp_path / "out.json"
    doc.write_profile(svc.export_with_omissions("cfg", resolution=False)[0], target)
    again = doc.read_profile(target)
    assert again.schema_version == 2 and again.components[0].parameters == {"default_branch": "main"}


def test_cli_export_reports_what_was_left_out(svc, monkeypatch, capsys, tmp_path):
    from workstation_manager import cli

    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)
    svc.save_profile(profile(PERSONAL))
    assert cli.main(["profile", "export", "cfg", "-o", str(tmp_path / "a.yaml"), "--no-resolution"]) == 0
    err = capsys.readouterr().err
    assert "devgit.user_name, devgit.user_email" in err and "--include-personal" in err
    assert CANARY not in (tmp_path / "a.yaml").read_text()
    out = tmp_path / "b.yaml"
    assert cli.main(["profile", "export", "cfg", "-o", str(out), "--no-resolution", "--include-personal"]) == 0
    assert CANARY in out.read_text() and "Left out" not in capsys.readouterr().err
