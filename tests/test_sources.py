"""Remote catalog sources with real Git against local repositories (decision 0040). No network."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from workstation_manager import cli
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Platform, SystemRunner

UBUNTU = Platform("ubuntu", "26.04", "amd64")
HEADER = "schema_version: 3\ncomponents:\n"


def component(cid: str, method: str = "flatpak", package: str | None = None, extra: str = "") -> str:
    facts = {
        "flatpak": "source: flathub, privileges: user, removal: keeps-runtimes-and-data, verification: flatpak-list",
        "apt": "source: ubuntu-archive, privileges: root, removal: keeps-configuration, verification: dpkg-status",
    }[method]
    package = package or (f"org.example.{cid.title().replace('-', '')}" if method == "flatpak" else cid)
    return (
        f"- id: {cid}\n  name: {cid.title()}\n  category: community\n  license: MIT\n"
        f"  platforms: [{{distribution: ubuntu, releases: ['26.04']}}]\n"
        f"  install: [{{method: {method}, package: {package}, {facts}}}]\n{extra}"
    )


class Repo:
    """A local Git repository standing in for a published catalog."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q")

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.email=t@example.org", "-c", "user.name=t", *args],
            cwd=self.path, capture_output=True, text=True, check=True,
        )  # fmt: skip
        return done.stdout.strip()

    def commit(self, files: dict[str, str | None]) -> str:
        for name, text in files.items():
            target = self.path / name
            if text is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change", "--allow-empty")
        return self.git("rev-parse", "HEAD")


class Hybrid:
    """Git runs for real; everything else goes to the fake system."""

    def __init__(self, fake) -> None:
        self.fake = fake
        self.real = SystemRunner()

    def run(self, argv):
        return self.real.run(argv) if argv[0] == "env" else self.fake.run(argv)

    def stream(self, argv, log):
        return self.fake.stream(argv, log)


@pytest.fixture
def svc(tmp_path, system) -> Service:
    created = Service(tmp_path / "home", Hybrid(system), UBUNTU)
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]
    return created


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path / "community")


def add(svc: Service, repo: Repo, commit: str, name: str = "community", **kwargs) -> None:
    svc.save_source(svc.prepare_source(name, str(repo.path), commit, **kwargs))


def test_add_loads_components_with_provenance_and_works_offline(svc, repo):
    commit = repo.commit({"catalog/apps.yaml": HEADER + component("calc") + component("notes"), "README.md": "x"})
    pending = svc.prepare_source("community", str(repo.path), commit)
    assert [c.id for c in pending.components] == ["calc", "notes"] and pending.root == {}
    assert "calc" not in svc.catalog.components  # nothing saved yet
    svc.save_source(pending)
    assert svc.catalog.sources["calc"] == f"remote:community@{commit[:7]}"
    (row,) = svc.catalog_sources()
    assert (row["commit"], row["allow_root"], list(row["files"])) == (commit, False, ["apps.yaml"])
    copied = svc.home / "catalogs" / "community" / commit / "apps.yaml"
    assert copied.stat().st_mode & 0o777 == 0o600
    assert (svc.home / "catalogs").stat().st_mode & 0o777 == 0o700
    # Offline: the bare cache and the repository may disappear; the copies are enough.
    subprocess.run(["rm", "-rf", str(svc.home / "catalogs" / "community" / "repo.git"), str(repo.path)], check=True)
    again = Service(svc.home, svc.runner, UBUNTU)
    assert "notes" in again.catalog.components and again.catalog.problems == []
    svc.create_profile("p", [], ["calc"])
    _, (row,) = svc.preview(svc.get_profile("p"))
    assert (row["component"], row["source"]) == ("calc", f"remote:community@{commit[:7]}")


def test_a_changed_or_extra_copy_disables_the_source(svc, repo):
    commit = repo.commit({"catalog/apps.yaml": HEADER + component("calc")})
    add(svc, repo, commit)
    copy = svc.home / "catalogs" / "community" / commit / "apps.yaml"
    copy.write_text(copy.read_text().replace("Calc", "Evil"))
    reloaded = Service(svc.home, svc.runner, UBUNTU)
    assert "calc" not in reloaded.catalog.components
    (problem,) = reloaded.catalog.problems
    assert problem.code == "catalog_source_invalid" and "changed since" in problem.message
    copy.write_text(HEADER + component("calc"))
    (copy.parent / "more.yaml").write_text(HEADER + component("more"))
    assert "unexpected files" in Service(svc.home, svc.runner, UBUNTU).catalog.problems[0].message
    copy.unlink()
    assert Service(svc.home, svc.runner, UBUNTU).catalog.problems


def test_update_shows_what_changes_and_keeps_the_old_pin_until_saved(svc, repo):
    first = repo.commit({"catalog/apps.yaml": HEADER + component("calc") + component("notes")})
    add(svc, repo, first)
    second = repo.commit({"catalog/apps.yaml": HEADER + component("calc", extra="  homepage: https://example.org\n")
                          + component("paint")})  # fmt: skip
    pending = svc.prepare_source("community", str(repo.path), second)
    assert pending.previous == first and pending.change is not None
    assert (pending.change.added, pending.change.removed, pending.change.changed) == (["paint"], ["notes"], ["calc"])
    assert svc.catalog_sources()[0]["commit"] == first and "notes" in svc.catalog.components
    svc.save_source(pending)
    assert svc.catalog_sources()[0]["commit"] == second and "paint" in svc.catalog.components
    assert not (svc.home / "catalogs" / "community" / first).exists()


def test_a_source_cannot_shadow_bundled_or_earlier_catalogs(svc, repo, tmp_path):
    commit = repo.commit({"catalog/a.yaml": HEADER + component("git", "flatpak", "org.example.Git")})
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), commit)
    assert "duplicate component git" in caught.value.message
    commit = repo.commit({"catalog/a.yaml": HEADER + component("my-jq", "apt", "jq")})
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), commit)
    assert "already declared by jq" in caught.value.message
    # Two sources: the first by name wins; a later one that collides is disabled, never merged.
    good = repo.commit({"catalog/a.yaml": HEADER + component("calc")})
    add(svc, repo, good, name="alpha")
    other = Repo(tmp_path / "other")
    clash = other.commit({"catalog/b.yaml": HEADER + component("paint")})
    add(svc, other, clash, name="beta")
    other_copy = svc.home / "catalogs" / "beta" / clash / "b.yaml"
    assert other_copy.exists()
    # Make "aaa" define paint too, after the fact, by adding it under an earlier name.
    third = Repo(tmp_path / "third")
    early = third.commit({"catalog/c.yaml": HEADER + component("paint", package="org.example.PaintToo")})
    with pytest.raises(WorkstationError):
        svc.prepare_source("aaa", str(third.path), early)  # refused while beta already defines paint
    assert {"calc", "paint"} <= set(svc.catalog.components)


@pytest.mark.parametrize(
    ("name", "url", "commit", "path", "code"),
    [
        ("Bad Name", "/x", "a" * 40, "catalog", "bad_request"),
        ("ok", "/x", "abc123", "catalog", "bad_request"),
        ("ok", "/x", "a" * 40, "../etc", "bad_request"),
        ("ok", "/x", "a" * 40, "/abs", "bad_request"),
        ("ok", "http://example.org/repo.git", "a" * 40, "catalog", "bad_request"),
        ("ok", "https://user:token@example.org/repo.git", "a" * 40, "catalog", "bad_request"),
        ("ok", "ext::sh -c touch% /tmp/x", "a" * 40, "catalog", "bad_request"),
        ("ok", "--upload-pack=touch /tmp/x", "a" * 40, "catalog", "bad_request"),
        ("ok", "relative/path", "a" * 40, "catalog", "bad_request"),
    ],
)
def test_unsafe_requests_are_refused_before_git_runs(svc, name, url, commit, path, code):
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source(name, url, commit, path)
    assert caught.value.code == code
    assert not (svc.home / "catalogs").exists() or not any((svc.home / "catalogs").iterdir())


def test_unknown_commit_or_empty_folder(svc, repo):
    repo.commit({"catalog/a.yaml": HEADER + component("calc")})
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), "0" * 40)
    assert caught.value.code == "catalog_source_unreachable"
    commit = repo.commit({"catalog/a.yaml": None, "other/a.yaml": HEADER + component("notes")})
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), commit)
    assert "no *.yaml files in catalog/" in caught.value.message
    assert [c.id for c in svc.prepare_source("community", str(repo.path), commit, "other").components] == ["notes"]


def test_files_are_read_from_the_commit_not_a_checkout(svc, repo):
    """Hooks and subfolders in the repository are ignored; only *.yaml directly in the folder count."""
    commit = repo.commit({
        "catalog/a.yaml": HEADER + component("calc"),
        "catalog/nested/b.yaml": HEADER + component("hidden"),
        "catalog/notes.txt": "ignored",
        ".githooks/post-checkout": "#!/bin/sh\ntouch /tmp/wm-hook-ran\n",
    })  # fmt: skip
    pending = svc.prepare_source("community", str(repo.path), commit)
    assert [name for name, _ in pending.files] == ["a.yaml"]
    assert not Path("/tmp/wm-hook-ran").exists()


def test_oversized_file_is_refused(svc, repo):
    commit = repo.commit({"catalog/a.yaml": HEADER + component("calc") + "#" * (300 * 1024)})
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), commit)
    assert "larger than 256 KiB" in caught.value.message


def test_cli_add_list_update_remove(svc, repo, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)
    commit = repo.commit({"catalog/a.yaml": HEADER + component("calc") + component("cowsay", "apt")})
    monkeypatch.setattr("builtins.input", lambda prompt: "no")
    assert cli.main(["source", "add", "community", str(repo.path), "--commit", commit]) == 3  # declined
    out = capsys.readouterr().out
    assert "cowsay: apt package cowsay" in out and "Not allowed" in out and svc.catalog_sources() == []
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.main(["source", "add", "community", str(repo.path), "--commit", commit]) == 0
    assert cli.main(["source", "add", "community", str(repo.path), "--commit", commit]) == 2  # exists
    capsys.readouterr()
    assert cli.main(["source", "list"]) == 0
    assert "user only" in capsys.readouterr().out
    assert cli.main(["source", "update", "community", "--commit", commit, "--allow-root"]) == 0
    assert "Allowed: you granted root" in capsys.readouterr().out and svc.catalog_sources()[0]["allow_root"]
    assert cli.main(["source", "update", "community", "--commit", commit]) == 0  # keeps the grant
    assert svc.catalog_sources()[0]["allow_root"]
    assert cli.main(["source", "remove", "community"]) == 0
    assert svc.catalog_sources() == [] and "calc" not in svc.catalog.components
    assert not (svc.home / "catalogs" / "community").exists()
    assert cli.main(["source", "remove", "community"]) == 2


# --- Trust (decision 0041) ---


def test_root_installs_need_the_grant_in_the_plan(svc, repo, system):
    system.available["cowsay"] = "3.0-1"
    commit = repo.commit({"catalog/a.yaml": HEADER + component("cowsay", "apt") + component("calc")})
    pending = svc.prepare_source("community", str(repo.path), commit)
    assert pending.root == {"cowsay": ["apt package cowsay"]} and pending.refused == ["cowsay"]
    svc.save_source(pending)
    svc.create_profile("p", [], ["cowsay"])
    plan = svc.build_plan("p")
    (finding,) = [f for f in plan.findings if f.code == "catalog_not_trusted_for_root"]
    assert plan.blocked and f"community@{commit[:7]}" in finding.message and not plan.operations
    svc.create_profile("q", [], ["calc"])  # user scope only: allowed
    assert not [f for f in svc.build_plan("q").findings if f.code == "catalog_not_trusted_for_root"]
    svc.save_source(svc.prepare_source("community", str(repo.path), commit, allow_root=True))
    granted = svc.build_plan("p")
    assert not granted.blocked and [(o.package, o.source) for o in granted.operations] == [
        ("cowsay", f"remote:community@{commit[:7]}")
    ]


def test_dependencies_on_trusted_catalogs_are_allowed(svc, repo, system):
    """A user-only component may depend on bundled software: that software is trusted on its own."""
    commit = repo.commit({"catalog/a.yaml": HEADER + component("calc", extra="  dependencies: [git]\n")})
    add(svc, repo, commit)
    svc.create_profile("p", [], ["calc"])
    plan = svc.build_plan("p")
    assert not plan.blocked and [o.package for o in plan.operations] == ["git"]


def test_the_executor_refuses_root_from_a_source_without_the_grant(svc, repo, system, monkeypatch):
    """Even a plan that got past planning is refused at apply (second barrier)."""
    system.available["cowsay"] = "3.0-1"
    commit = repo.commit({"catalog/a.yaml": HEADER + component("cowsay", "apt")})
    add(svc, repo, commit, allow_root=True)
    svc.create_profile("p", [], ["cowsay"])
    plan = svc.build_plan("p")
    assert not plan.blocked
    svc.save_source(svc.prepare_source("community", str(repo.path), commit, allow_root=False))
    from workstation_manager.services import execution

    monkeypatch.setattr(execution, "load_plan", lambda ctx, plan_id, snap: plan)
    with pytest.raises(WorkstationError) as caught:
        svc.apply(plan.plan_id)
    assert caught.value.code == "catalog_not_trusted_for_root" and system.streamed == []
    assert svc.store.history(10) == []


def test_changing_the_grant_invalidates_saved_plans(svc, repo, system):
    system.available["cowsay"] = "3.0-1"
    commit = repo.commit({"catalog/a.yaml": HEADER + component("cowsay", "apt")})
    add(svc, repo, commit, allow_root=True)
    svc.create_profile("p", [], ["cowsay"])
    plan = svc.build_plan("p")
    before = svc.catalog.fingerprint
    svc.save_source(svc.prepare_source("community", str(repo.path), commit, allow_root=False))
    assert svc.catalog.fingerprint != before
    with pytest.raises(WorkstationError) as caught:
        svc.apply(plan.plan_id)
    assert caught.value.code == "catalog_changed" and system.streamed == []


def test_root_modules_match_the_privileged_configuration_modules(svc):
    from workstation_manager.catalog import ROOT_MODULES

    assert {m.name for m in svc.context.modules.values() if m.privileged} == ROOT_MODULES


def test_plan_output_names_the_catalog_source(svc, repo, system, run_cli):
    system.available["cowsay"] = "3.0-1"
    commit = repo.commit({"catalog/a.yaml": HEADER + component("cowsay", "apt")})
    add(svc, repo, commit, allow_root=True)
    svc.create_profile("p", [], ["cowsay"])
    code, out = run_cli("plan", "p")
    assert code == 0
    assert f"(catalog source community@{commit[:7]})" in out
    assert f"From catalog source community@{commit[:7]}: apt cowsay" in out


@pytest.fixture
def run_cli(svc, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Service", lambda **kwargs: svc)

    def invoke(*argv):
        code = cli.main(list(argv))
        return code, capsys.readouterr().out

    return invoke


# --- Tools (decision 0042) ---


def test_check_catalog_reports_problems_and_root_needs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Service", lambda **kwargs: pytest.fail("check-catalog must not open the state"))
    folder = tmp_path / "catalog"
    folder.mkdir()
    (folder / "good.yaml").write_text(HEADER + component("calc") + component("cowsay", "apt"))
    assert cli.main(["check-catalog", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "2 component(s)" in out and "cowsay: apt package cowsay" in out and "Catalog is valid." in out
    (folder / "bad.yaml").write_text(HEADER + component("git") + component("x", extra="  dependencies: [nowhere]\n"))
    (folder / "broken.yaml").write_text("schema_version: 3\ncomponents: [{id: 1}]\n")
    assert cli.main(["--json", "check-catalog", str(folder), str(tmp_path / "missing.yaml")]) == 2
    result = json.loads(capsys.readouterr().out)
    assert not result["ok"] and result["components"] == ["calc", "cowsay"]
    assert any("duplicate component git" in p for p in result["problems"])
    assert any("broken.yaml" in p for p in result["problems"])
    assert any("missing.yaml: not found" in p for p in result["problems"])
    assert result["root"] == {"cowsay": ["apt package cowsay"]}


def test_check_catalog_and_source_add_agree(svc, repo, tmp_path):
    """The same rules: what check-catalog refuses, source add refuses."""
    text = HEADER + component("my-jq", "apt", "jq")
    commit = repo.commit({"catalog/a.yaml": text})
    (tmp_path / "a.yaml").write_text(text)
    from workstation_manager.catalog import check_catalog

    (problem,) = check_catalog([tmp_path / "a.yaml"]).problems
    with pytest.raises(WorkstationError) as caught:
        svc.prepare_source("community", str(repo.path), commit)
    assert "already declared by jq" in problem and "already declared by jq" in caught.value.message


def test_doctor_and_api_report_disabled_sources(svc, repo):
    from workstation_manager import api

    commit = repo.commit({"catalog/a.yaml": HEADER + component("calc") + component("cowsay", "apt")})
    add(svc, repo, commit)
    listed = api.handle(svc, "sources", {})
    (source,) = listed["sources"]
    assert (source["name"], source["commit"], source["allow_root"], source["files"]) == ("community", commit, False, 1)
    assert listed["problems"] == []
    shown = {c["id"]: c for c in api.handle(svc, "catalog", {})["components"]}
    assert shown["cowsay"]["root_refused"] == ["apt package cowsay"] and shown["calc"]["root_refused"] == []
    assert shown["git"]["root_refused"] == [] and shown["calc"]["source"] == f"remote:community@{commit[:7]}"
    (svc.home / "catalogs" / "community" / commit / "a.yaml").write_text("tampered")
    reloaded = Service(svc.home, svc.runner, UBUNTU)
    assert [f.code for f in reloaded.doctor() if f.code == "catalog_source_invalid"] == ["catalog_source_invalid"]
    assert api.handle(reloaded, "sources", {})["problems"][0]["code"] == "catalog_source_invalid"


def test_the_example_source_is_valid_and_needs_root_only_for_figlet():
    from workstation_manager.catalog import check_catalog

    root = Path(__file__).resolve().parents[1]
    result = check_catalog([root / "examples" / "catalog-source" / "catalog"])
    assert result.ok, result.problems
    assert result.components == ["figlet", "flatseal"] and result.stacks == ["community-example"]
    assert result.root == {"figlet": ["apt package figlet"]}
