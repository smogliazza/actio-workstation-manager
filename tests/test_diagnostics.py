"""Diagnostic report: useful content, no personal data or secrets, written safely (1.0 criterion 12)."""

from __future__ import annotations

import json
import os

import pytest

from workstation_manager.errors import WorkstationError
from workstation_manager.services import diagnostics

CANARIES = {
    "user": "canaryuser",
    "host": "canary-host.example",
    "home": "/home/canaryuser",
}
SECRETS = [
    "ghp_CANARYCANARYCANARY1234",
    "sk-CANARYSECRETKEY987654",
    "canary.person@example.org",
    "https://bob:hunter2canary@git.example.org/repo",
    "password=canarypass123",
    "-----BEGIN OPENSSH PRIVATE KEY-----\nCANARYKEYMATERIAL\n-----END OPENSSH PRIVATE KEY-----",
]


@pytest.fixture
def identities(monkeypatch):
    monkeypatch.setattr(diagnostics, "_identities", lambda: dict(CANARIES))


def seed(service, system):
    """A run whose history and log contain personal data and secrets."""
    service.create_profile("p", [], ["git"])
    service.apply(service.build_plan("p").plan_id)
    run_id = service.store.start_run("apply", f"from {CANARIES['host']} by {CANARIES['user']} {SECRETS[2]}")
    service.store.finish_run(run_id, "failed")
    logs = service.home / "logs"
    (logs / "9999-apply.log").write_text(
        f"cd {CANARIES['home']}/projects\n" + "\n".join(SECRETS) + f"\nuser {CANARIES['user']}\nE: last line\n"
    )


def test_report_contains_what_support_needs(service, system, identities):
    seed(service, system)
    data = json.loads(diagnostics.report(service.context, service.doctor()))
    assert data["version"] and data["platform"]["release"] == "26.04"
    assert data["state"] == {"database_version": 4, "profiles": 1, "settings": 0}
    assert data["catalog"]["components"] == 116 and data["catalog"]["custom_files"] == 0
    assert [r["action"] for r in data["recent_runs"]] == ["apply", "apply"]
    assert data["recent_runs"][1]["operations"][0]["package"] == "git"
    assert data["logs"][-1]["file"] == "9999-apply.log" and data["logs"][-1]["tail"][-1] == "E: last line"
    assert "review" in data["note"]


def test_report_never_contains_personal_data_or_secrets(service, system, identities):
    seed(service, system)
    text = diagnostics.report(service.context, service.doctor())
    for canary in [*CANARIES.values(), *SECRETS, "hunter2canary", "canarypass123", "CANARYKEYMATERIAL"]:
        assert canary.splitlines()[0] not in text, canary
    for marker in ("<user>", "<host>", "<home>", "<email>", "<token>", "<credentials>", "<secret>", "<private-key>"):
        assert marker in text, marker


def test_redaction_keeps_ordinary_words():
    text = diagnostics.redact("efrain installed jq 1.8 for efra at /home/efra", {"user": "efra", "home": "/home/efra"})
    assert text == "efrain installed jq 1.8 for <user> at <home>"


def test_cli_writes_a_private_file_and_refuses_to_overwrite(run, service, system, identities, tmp_path):
    seed(service, system)
    (tmp_path / "out").mkdir()
    target = tmp_path / "out" / "report.json"
    code, out, _ = run("doctor", "--report", str(target))
    assert code == 0 and "Report written" in out and "review it" in out
    assert target.stat().st_mode & 0o777 == 0o600 and json.loads(target.read_text())["version"]
    assert sorted(os.listdir(tmp_path / "out")) == ["report.json"]  # no temporary file left behind
    code, _, err = run("doctor", "--report", str(target))
    assert code == 2 and "file_exists" in err
    code, _, _ = run("doctor", "--report", str(target), "--force")
    assert code == 0


def test_unwritable_report_is_a_clean_error(service, identities, tmp_path):
    with pytest.raises(WorkstationError) as caught:
        diagnostics.write_report(service.context, tmp_path / "missing" / "r.json", [])
    assert caught.value.code == "report_failed"
