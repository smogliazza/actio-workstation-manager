"""Personal and secret values never leak (docs/decisions/0033, 1.0 criterion on secret canaries).

One profile carries a personal value (Git name) and a secret one (an e-mail declared secret by a custom catalog). It
goes through every output path the user or a supporter can see: CLI text and JSON, export with and without
--include-personal, plan, apply logs, history, drift, the diagnostic report, the web API and the state database.
The real Git module runs against a scripted `git config`.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from test_modules import World

from workstation_manager import api, cli
from workstation_manager.service import Service
from workstation_manager.system import Platform

UBUNTU = Platform("ubuntu", "26.04", "amd64")
PERSONAL = "Personal-Canary-4b7e"
SECRET = "secret-canary-0c2d@example.org"
CATALOG = """schema_version: 3
components:
- id: devgit
  name: devgit
  category: tools
  license: MIT
  platforms: [{distribution: ubuntu, releases: ['26.04']}]
  install: [{method: apt, package: devgit, source: ubuntu-archive, privileges: root, removal: keeps-configuration,
             verification: dpkg-status}]
  configuration:
    module: git-config
    parameters:
    - {name: user_name, type: string, scope: user, sensitivity: personal, description: Name}
    - {name: user_email, type: string, scope: user, sensitivity: secret, description: E-mail}
    - {name: default_branch, type: string, scope: user, sensitivity: public, description: Branch}
"""
PROFILE = f"""schema_version: 2
kind: profile
metadata: {{name: canary}}
target: {{distributions: [{{id: ubuntu, releases: ['26.04']}}], architectures: [amd64]}}
components:
- id: devgit
  parameters: {{user_name: {PERSONAL}, user_email: {SECRET}, default_branch: main}}
"""


@pytest.fixture
def env(tmp_path, system, monkeypatch, capsys):
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    (catalog / "custom.yaml").write_text(CATALOG)
    system.available["devgit"] = "1.0-1"
    world = World(system)
    service = Service(tmp_path / "home", world, UBUNTU, catalog_dirs=[catalog])
    service.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)
    seen: list[str] = []

    def run(*argv: str, answer: str | None = None) -> int:
        if answer is not None:
            monkeypatch.setattr("builtins.input", lambda prompt: answer)
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        seen.append(out + err)
        return code

    return service, world, run, seen, tmp_path


def test_values_appear_only_where_the_user_asked_for_them(env):
    service, world, run, seen, tmp = env
    profile = tmp / "canary.yaml"
    profile.write_text(PROFILE)

    assert run("profile", "import", str(profile)) == 0
    assert run("plan", "canary") == 0 and run("--json", "plan", "canary") == 0
    plan_id = service.build_plan("canary").plan_id
    assert run("apply", plan_id, answer="yes") == 0
    assert world.git == {"user.name": PERSONAL, "user.email": SECRET, "init.defaultBranch": "main"}
    for argv in (("history",), ("--json", "history"), ("diff", "canary"), ("--json", "diff", "canary"), ("inspect",)):
        run(*argv)
    world.git["init.defaultBranch"] = "trunk"  # some drift, so diff has something to say
    run("diff", "canary")
    assert run("profile", "export", "canary", "-o", str(tmp / "shared.yaml"), "--no-resolution") == 0
    assert run("doctor", "--report", str(tmp / "report.json")) == 0
    # Capture (decision 0043): the text proposal masks personal values; secrets are never read into a profile.
    assert run("capture", "captured", "--include", "devgit", "--with-personal", answer="yes") == 0
    assert run("--json", "capture", "dry", "--include", "devgit", "--dry-run") == 0
    web_outputs = [
        api.handle(service, action, body)
        for action, body in (
            ("catalog", {}),
            ("profiles", {}),
            ("plan", {"name": "canary"}),
            ("diff", {"name": "canary"}),
            ("export", {"name": "canary", "resolution": False}),
            ("history", {}),
            ("environment", {}),
            ("doctor", {}),
            ("report", {}),
        )
    ]
    for entry in service.store.history():
        web_outputs.append(api.handle(service, "run", {"run": entry["run"]}))
    shown = api.handle(service, "profile_get", {"name": "canary"})
    assert SECRET not in json.dumps(shown) and PERSONAL in json.dumps(shown)  # the owner's own view: personal shown

    everywhere = "\n".join(seen) + json.dumps(web_outputs)
    everywhere += (tmp / "shared.yaml").read_text() + (tmp / "report.json").read_text()
    everywhere += "".join(p.read_text() for p in (service.home / "logs").glob("*.log"))
    database = sqlite3.connect(service.home / "state.db")
    tables = ("settings", "operations", "history", "managed", "plans")
    everywhere += json.dumps([database.execute(f"SELECT * FROM {t}").fetchall() for t in tables])  # noqa: S608
    database.close()
    assert SECRET not in everywhere
    assert PERSONAL not in everywhere

    # Where the user explicitly asks for them:
    run("profile", "show", "canary")
    shown = seen[-1]
    assert PERSONAL in shown and SECRET not in shown and "<secret>" in shown
    assert run("profile", "export", "canary", "-o", str(tmp / "mine.yaml"), "--include-personal") == 0
    mine = (tmp / "mine.yaml").read_text()
    assert PERSONAL in mine and SECRET not in mine
    assert "devgit.user_email" in seen[-1]  # the CLI says the secret was left out


def test_restore_and_its_log_do_not_reveal_previous_values(env):
    service, world, run, seen, tmp = env
    world.git["user.email"] = "previous-" + SECRET
    world.git["user.name"] = "Previous-" + PERSONAL
    profile = tmp / "canary.yaml"
    profile.write_text(PROFILE)
    run("profile", "import", str(profile))
    run("apply", service.build_plan("canary").plan_id, answer="yes")
    assert run("remove", "devgit", answer="yes") == 0
    assert world.git["user.name"] == "Previous-" + PERSONAL  # restored
    assert "user.email" not in world.git  # secret: previous value was not kept, so it is unset
    logs = "".join(p.read_text() for p in (service.home / "logs").glob("*.log"))
    text = "\n".join(seen) + logs + json.dumps(service.store.history())
    assert SECRET not in text and PERSONAL not in text
    assert Path(service.home / "state.db").exists()
