"""Contract of the local GUI API, version 1 (decision 0038): every action, its models, its schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from workstation_manager import api
from workstation_manager.errors import WorkstationError

ROOT = Path(__file__).resolve().parents[1]


def call(service, action, **body):
    return api.handle(service, action, body)


def error(service, action, **body) -> str:
    with pytest.raises(WorkstationError) as caught:
        call(service, action, **body)
    return caught.value.code


def test_schema_is_generated_from_the_models():
    published = json.loads((ROOT / "schemas" / "gui-api-v1.schema.json").read_text())
    assert published == api.api_schema(), "regenerate schemas/gui-api-v1.schema.json (see docs/specs/gui-api.md)"
    assert set(published["x-actions"]) == set(api.ACTIONS)


def test_no_action_changes_the_system():
    assert not {"apply", "remove"} & set(api.ACTIONS)
    assert not any("apply" in name or "remove" in name for name in api.ACTIONS)


def test_unknown_actions_and_malformed_requests(service):
    assert error(service, "apply", plan_id="x") == "not_found"
    assert error(service, "plan") == "bad_request"  # name missing
    assert error(service, "plan", name="p", extra=1) == "bad_request"
    assert error(service, "create", name="p", components="git") == "bad_request"
    assert error(service, "history", limit="5") == "bad_request"  # strict: no string to number coercion
    assert error(service, "history", limit=10_000) == "bad_request"
    assert error(service, "export", name="p", format="xml") == "bad_request"


def test_catalog_explains_components(service):
    catalog = call(service, "catalog")
    components = {c["id"]: c for c in catalog["components"]}
    assert catalog["platform"] == "ubuntu 26.04 amd64" and len(components) == len(service.catalog.components)
    git = components["git"]
    assert git["install"][0]["method"] == "apt" and git["install"][0]["privileges"] == "root"
    assert {p["name"] for p in git["parameters"]} == {"user_name", "user_email", "default_branch", "aliases"}
    assert {"stack": "cli-essentials", "role": "required"} in git["stacks"]
    venv = components["python3-venv"]
    assert venv["dependencies"] == ["python3"] and "python3-venv" in components["python3"]["required_by"]
    assert [i["method"] for i in components["nodejs"]["install"]] == ["apt", "mise"]
    assert {s["id"] for s in catalog["stacks"]} >= {"cli-essentials"}


def test_profiles_create_get_save_delete(service):
    assert call(service, "profiles") == {"profiles": []}
    assert call(service, "create", name="p", stacks=["cli-essentials"], components=["git"]) == {"saved": "p"}
    document = call(service, "profile_get", name="p")["document"]
    assert document["schema_version"] == 2 and document["metadata"]["name"] == "p"
    document["components"] = [{"id": "git", "parameters": {"default_branch": "trunk"}}, {"id": "zsh"}]
    assert error(service, "profile_save", document=document) == "profile_exists"
    assert call(service, "profile_save", document=document, replace=True) == {"saved": "p"}
    assert service.get_profile("p").components[0].parameters == {"default_branch": "trunk"}
    document["metadata"]["name"] = "copy"
    assert call(service, "profile_save", document=document) == {"saved": "copy"}
    assert call(service, "profiles") == {"profiles": ["copy", "p"]}
    assert call(service, "profile_delete", name="copy") == {"deleted": "copy"}
    assert error(service, "profile_delete", name="copy") == "profile_unknown"
    document["kind"] = "something"
    assert error(service, "profile_save", document=document, replace=True) == "schema_invalid"


def test_editing_keeps_masked_secrets(service, tmp_path):
    """profile_get masks secrets; sending the mask back keeps the stored value instead of saving "<secret>"."""
    from test_canaries import CATALOG

    from workstation_manager.service import Service

    folder = tmp_path / "catalog"
    folder.mkdir()
    (folder / "custom.yaml").write_text(CATALOG)
    custom = Service(tmp_path / "h", service.runner, service.platform, catalog_dirs=[folder])
    document = {
        "schema_version": 2,
        "kind": "profile",
        "metadata": {"name": "s"},
        "target": {"distributions": [{"id": "ubuntu", "releases": ["26.04"]}], "architectures": ["amd64"]},
        "components": [{"id": "devgit", "parameters": {"user_email": "kept@example.org"}}],
    }
    call(custom, "profile_save", document=document)
    shown = call(custom, "profile_get", name="s")["document"]
    assert shown["components"][0]["parameters"]["user_email"] == "<secret>"
    shown["components"][0]["parameters"]["default_branch"] = "main"
    call(custom, "profile_save", document=shown, replace=True)
    assert custom.get_profile("s").components[0].parameters == {
        "user_email": "kept@example.org",
        "default_branch": "main",
    }
    fresh = shown | {"metadata": {"name": "new"}}
    assert error(custom, "profile_save", document=fresh) == "parameter_invalid"  # a mask with nothing to keep


def test_preview_says_why_each_component_is_there(service):
    text = json.dumps(
        {
            "schema_version": 2,
            "kind": "profile",
            "metadata": {"name": "why"},
            "target": {"distributions": [{"id": "ubuntu", "releases": ["26.04"]}], "architectures": ["amd64"]},
            "stacks": [{"id": "cli-essentials", "version": 1}],
            "components": [{"id": "python3-venv"}],
        }
    )
    preview = call(service, "inspect", text=text, format="json")
    reasons = {row["component"]: row["reason"] for row in preview["components"]}
    assert reasons["python3-venv"] == "selected"
    assert reasons["python3"] == "needed by python3-venv"
    assert reasons["git"].startswith("stack cli-essentials (required)")
    assert preview["saved"] is None and call(service, "profiles") == {"profiles": []}
    assert call(service, "import", text=text, format="json")["saved"] == "why"


def test_plan_export_diff_environment_history_doctor(service, system):
    call(service, "create", name="w", components=["git"])
    plan = call(service, "plan", name="w")
    assert plan["operations"][0]["package"] == "git" and plan["privileged"] == ["APT"]
    assert plan["apply_command"] == f"workstation apply {plan['plan_id']}" and not system.streamed
    exported = call(service, "export", name="w", format="json", resolution=False)
    assert json.loads(exported["text"])["metadata"]["name"] == "w" and exported["omitted"] == []
    assert call(service, "diff", name="w")["findings"][0]["code"] == "missing"
    service.apply(plan["plan_id"])
    environment = call(service, "environment")
    assert {"component": "git", "method": "apt", "status": "installed", "version": "1.0-1",
            "ownership": "installed_by_us"} in environment["components"]  # fmt: skip
    runs = call(service, "history", limit=5)["runs"]
    assert runs[0]["action"] == "apply" and runs[0]["operations"][0]["package"] == "git"
    assert call(service, "doctor") == {"findings": []}
    assert call(service, "capture", name="c", components=["git"]) == {"saved": "c"}


def test_runs_show_operations_and_their_log(service, system):
    call(service, "create", name="w", components=["git"])
    service.apply(call(service, "plan", name="w")["plan_id"])
    history = call(service, "history")
    assert history["busy"] is False
    first = history["runs"][0]
    detail = call(service, "run", run=first["run"])
    assert detail["run"] == first and detail["busy"] is False and detail["log_truncated"] is False
    assert detail["log"] is not None  # the fake system writes nothing, but the file exists
    name = service.store.run_log(first["run"])
    assert name and name.endswith(f"-apply-{first['run']}.log")
    (service.home / "logs" / name).write_text("".join(f"line {i}\n" for i in range(500)))
    tail = call(service, "run", run=first["run"], lines=3)
    assert tail["log"] == ["line 497", "line 498", "line 499"] and tail["log_truncated"] is True
    assert error(service, "run", run=999) == "run_unknown"
    assert error(service, "run", run=0) == "bad_request"


def test_run_log_is_never_opened_from_an_unexpected_name(service, tmp_path):
    secret = tmp_path / "outside.log"
    secret.write_text("not for the GUI\n")
    run_id = service.store.log("apply", "x", "success")
    for name in ("../../outside.log", str(secret), "20261219T000000+0000-apply-1.log/../../x", "notes.txt"):
        service.store.set_run_log(run_id, name)
        assert call(service, "run", run=run_id)["log"] is None
    service.store.set_run_log(run_id, None)  # type: ignore[arg-type]
    assert call(service, "run", run=run_id)["log"] is None


def test_a_run_in_progress_is_reported_busy(service):
    import fcntl

    (service.home / "lock").touch()
    with (service.home / "lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert call(service, "history")["busy"] is True
    assert call(service, "history")["busy"] is False


def test_report_is_the_redacted_diagnostic_report(service):
    report = json.loads(call(service, "report")["text"])
    assert report["report"] == "workstation-manager diagnostics" and report["state"]["database_version"] == 3
