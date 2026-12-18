"""Command line behaviour: arguments, output, confirmations and exit codes (fake system, no real APT)."""

import json
from pathlib import Path

import pytest

from workstation_manager import cli

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "examples" / "backend-developer.yaml"


@pytest.fixture
def run(service, monkeypatch, capsys):
    """Run the CLI against the fake-system service; returns (exit code, stdout, stderr)."""
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)

    def invoke(*argv, answer=None):
        if answer is not None:
            monkeypatch.setattr("builtins.input", lambda prompt: answer)
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        return code, out, err

    return invoke


def test_refuses_to_run_as_root(monkeypatch, capsys):
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    assert cli.main(["doctor"]) == 2
    assert "running_as_root" in capsys.readouterr().err


def test_validate_needs_no_debian_system(monkeypatch, capsys):
    def no_service(**kwargs):
        raise AssertionError("validate must not build a Service")

    monkeypatch.setattr(cli, "Service", no_service)
    assert cli.main(["profile", "validate", str(EXAMPLE)]) == 0
    assert "valid: Backend Developer" in capsys.readouterr().out


def test_invalid_file_is_an_input_error_in_json(tmp_path, run):
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema_version: 2\n")
    code, out, _ = run("--json", "profile", "validate", str(bad))
    assert code == 2 and json.loads(out)["error"] == "unsupported_schema_version"


def test_catalog_listing_and_show(run):
    code, out, _ = run("catalog")
    assert code == 0 and "cli-essentials" in out and "git" in out
    code, out, _ = run("--json", "catalog", "git")
    shown = json.loads(out)
    assert code == 0 and shown["install"] == [
        {
            "method": "apt",
            "package": "git",
            "source": "ubuntu-archive",
            "privileges": "root",
            "removal": "keeps-configuration",
            "verification": "dpkg-status",
        }
    ]
    assert shown["license"] == "see /usr/share/doc/git/copyright" and shown["source"] == "bundled"
    code, out, _ = run("--json", "catalog", "postman")
    assert json.loads(out)["license"] == "LicenseRef-proprietary" and json.loads(out)["proprietary"] is True
    code, _, err = run("catalog", "nope")
    assert code == 2 and "component_unknown" in err


def test_profile_lifecycle(run, tmp_path):
    assert run("init")[0] == 0
    code, out, _ = run(
        "profile", "create", "dev", "--stack", "cli-essentials", "--include", "htop", "--component", "git"
    )
    assert code == 0 and "Saved 'dev'" in out
    code, out, _ = run("--json", "profile", "list")
    assert json.loads(out) == ["dev", "my-workstation"]
    code, out, _ = run("profile", "show", "dev")
    assert code == 0 and "include:\n  - htop" in out
    target = tmp_path / "dev.json"
    code, out, err = run("profile", "export", "dev", "-o", str(target))
    assert code == 0 and target.exists() and "Exported" in out
    assert run("profile", "export", "dev", "-o", str(target))[0] == 2  # no overwrite without --force
    assert run("profile", "export", "dev", "-o", str(target), "--force", "--no-resolution")[0] == 0
    code, out, err = run("profile", "import", str(target))
    assert code == 2 and "profile_exists" in err
    code, out, err = run("profile", "import", str(target), "--name", "copy")
    assert code == 0 and "Saved as 'copy'" in err and "The system was not changed" in err
    code, out, _ = run("profile", "delete", "copy")
    assert code == 0 and "No software was removed" in out
    assert run("profile", "show", "copy")[0] == 2


def test_inspect_reports_blocking_findings(run):
    code, out, _ = run("--json", "profile", "inspect", str(EXAMPLE))
    data = json.loads(out)
    assert code == 3 and {"component", "method", "status"} <= set(data["components"][0])


def test_export_with_sensitive_text_asks(run, tmp_path, service):
    service.create_profile("me@example.org", [], ["git"])
    target = tmp_path / "p.yaml"
    code, _, err = run("profile", "export", "me@example.org", "-o", str(target), answer="no")
    assert code == 3 and "email address" in err and not target.exists()
    code, _, _ = run("profile", "export", "me@example.org", "-o", str(target), answer="yes")
    assert code == 0 and target.exists()


def test_plan_apply_remove(run, system):
    run("profile", "create", "p", "--component", "git")
    code, out, _ = run("--json", "plan", "p")
    plan = json.loads(out)
    assert code == 0 and plan["operations"][0]["package"] == "git" and not plan["blocked"]
    code, out, err = run("apply", plan["plan_id"], answer="")
    assert code == 3 and "aborted" in err and not system.streamed
    code, out, _ = run("apply", plan["plan_id"], answer="yes")
    assert code == 0 and "Done." in out and system.installed["git"] == "1.0-1"
    code, out, _ = run("plan", "p")
    assert "nothing to install" in out
    code, out, _ = run("remove", "git", answer="yes")
    assert code == 0 and "Removed." in out and "git" not in system.installed
    code, out, _ = run("--json", "history")
    assert [h["outcome"] for h in json.loads(out)] == ["success", "success"]
    code, out, _ = run("history")
    assert code == 0 and "    install  apt      git - -> 1.0-1  success" in out
    assert "    remove   apt      git 1.0-1 -> -  success" in out


def test_blocked_plan_exit_code(run):
    run("profile", "create", "p", "--component", "wget")  # not available in the fake system
    code, out, _ = run("plan", "p")
    assert code == 3 and "Plan is blocked." in out


def test_unknown_plan_id(run):
    code, _, err = run("apply", "deadbeef0000")
    assert code == 2 and "plan_unknown" in err


def test_capture_interactive_and_explicit(run, system):
    system.installed.update(git="1.0-1", jq="1.0-1")
    code, out, _ = run("inspect", "--all")
    assert code == 0 and "apt:secret-internal-tool" in out
    code, out, _ = run("capture", "c", answer="1")
    assert code == 0 and "with 1 components" in out
    code, _, err = run("capture", "d", answer="x")
    assert code == 2 and "nothing_selected" in err
    code, out, _ = run("capture", "e", "--include", "git,jq")
    assert code == 0 and "with 2 components" in out


def test_diff_and_doctor(run, system):
    run("profile", "create", "p", "--component", "git")
    code, out, _ = run("diff", "p")
    assert code == 3 and "[missing]" in out
    system.installed["git"] = "1.0-1"
    assert run("diff", "p")[1].strip() == "no drift"
    code, out, _ = run("--json", "doctor")
    assert code == 0 and {f["code"] for f in json.loads(out)} == {"flatpak"}


def test_keyboard_interrupt(monkeypatch, capsys):
    def interrupted(args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_run", interrupted)
    assert cli.main(["doctor"]) == 130
