"""Regression tests for the 0.1.1 stabilization findings (docs/project/audits/2026-12-17-1.0-continuation-audit.md)."""

import errno
import os
import socket
import time

import pytest
from conftest import UBUNTU

from workstation_manager import cli
from workstation_manager import document as doc
from workstation_manager.adapters import PackageState, Unreachable
from workstation_manager.adapters.apt import AptAdapter
from workstation_manager.adapters.flatpak import SETUP, FlatpakAdapter
from workstation_manager.catalog import load_catalog
from workstation_manager.errors import WorkstationError
from workstation_manager.service import Service
from workstation_manager.system import Result

COMPONENT = (
    "- {{id: {id}, name: n, category: x, platforms: [{{distribution: ubuntu, releases: ['26.04']}}], "
    "install: [{{method: apt, package: {package}}}]}}\n"
)


def custom_catalog(directory, *entries):
    directory.mkdir(exist_ok=True)
    body = "".join(COMPONENT.format(id=i, package=p) for i, p in entries)
    (directory / "custom.yaml").write_text("schema_version: 1\ncomponents:\n" + body)
    return directory


def codes(findings):
    return {f.code for f in findings}


def profile_text(stacks="", components="components: [{id: git}]"):
    return (
        "schema_version: 1\nkind: profile\nmetadata: {name: p}\n"
        'target: {distributions: [{id: ubuntu, releases: ["26.04"]}], architectures: [amd64]}\n'
        f"{stacks}\n{components}\n"
    )


# B1: one package belongs to one component


def test_two_components_cannot_share_a_package(tmp_path):
    with pytest.raises(WorkstationError, match="already declared by git") as caught:
        load_catalog([custom_catalog(tmp_path / "c", ("git2", "git"))])
    assert caught.value.code == "catalog_invalid"


# B4: include/exclude mistakes are reported


@pytest.mark.parametrize(
    ("stack", "code", "blocked"),
    [
        ("{id: cli-essentials, version: 1, include: [htop], exclude: [htop]}", "conflict", True),
        ("{id: cli-essentials, version: 1, exclude: [postgresql]}", "exclude_ineffective", False),
        ("{id: cli-essentials, version: 1, exclude: [htop]}", "exclude_ineffective", False),
    ],
)
def test_stack_selection_findings(service, system, stack, code, blocked):
    system.available.update(dict.fromkeys(["git", "curl", "jq", "tree", "unzip"], "1.0-1"))
    service.save_profile(doc.parse_profile(profile_text(f"stacks: [{stack}]", "").encode()))
    plan = service.build_plan("p")
    assert code in codes(plan.findings) and plan.blocked is blocked


# B2: export works where hard links are not supported


def test_export_without_hard_links(tmp_path, monkeypatch):
    def no_link(*args, **kwargs):
        raise OSError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "link", no_link)
    profile = doc.parse_profile(profile_text().encode())
    target = tmp_path / "p.yaml"
    doc.write_profile(profile, target)
    assert doc.read_profile(target) == profile and target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(WorkstationError, match="exists"):
        doc.write_profile(profile, target)
    assert list(tmp_path.iterdir()) == [target]


# B3: environment problems are reported without tracebacks


def test_busy_port_is_a_clean_error(service, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        assert cli.main(["gui", "--port", str(busy.getsockname()[1])]) == 2
    assert "port_unavailable" in capsys.readouterr().err


def test_unusable_home_is_a_clean_error(tmp_path, monkeypatch, capsys):
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("WORKSTATION_HOME", str(tmp_path / "file" / "home"))
    assert cli.main(["profile", "list"]) == 1
    assert "store_unavailable" in capsys.readouterr().err


def test_unexpected_os_error_is_reported(service, monkeypatch, capsys):
    def broken(**kwargs):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(cli, "Service", broken)
    assert cli.main(["--json", "catalog"]) == 1
    assert '"system_error"' in capsys.readouterr().out


# B5: custom catalog origin is visible in the plan


def test_plan_shows_custom_catalog_source(tmp_path, system):
    directory = custom_catalog(tmp_path / "c", ("mytool", "mytool"))
    system.available["mytool"] = "1.0-1"
    service = Service(tmp_path / "home", system, UBUNTU, catalog_dirs=[directory])
    service.create_profile("p", [], ["mytool"])
    lines = "\n".join(cli._plan_lines(service.build_plan("p")))
    assert f"(custom catalog: {directory / 'custom.yaml'})" in lines


# B7: a different catalog is reported as such


def test_catalog_change_is_reported(tmp_path, system):
    directory = custom_catalog(tmp_path / "c", ("mytool", "mytool"))
    first = Service(tmp_path / "home", system, UBUNTU, catalog_dirs=[directory])
    first.create_profile("p", [], ["git"])
    plan = first.build_plan("p")
    second = Service(tmp_path / "home", system, UBUNTU)
    with pytest.raises(WorkstationError) as caught:
        second.apply(plan.plan_id)
    assert caught.value.code == "catalog_changed" and not system.streamed


# B9: adoption is shown and confirmed


def test_adoption_is_listed_and_confirmed(service, system, monkeypatch, capsys):
    system.installed["git"] = "1.0-1"
    service.create_profile("p", [], ["git"])
    plan = service.build_plan("p")
    assert [o.component for o in plan.adopt] == ["git"] and not plan.operations
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)
    monkeypatch.setattr("builtins.input", lambda prompt: "no")
    assert cli.main(["apply", plan.plan_id]) == 3
    assert "apply records these as preexisting" in capsys.readouterr().out
    assert service.store.managed() == {}
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.main(["apply", plan.plan_id]) == 0
    assert service.store.managed()["apt", "git"]["ownership"] == "preexisting"
    assert service.build_plan("p").adopt == []


# B6: Flatpak availability and reachability


class FlatpakRunner:
    def __init__(self, responses):
        self.responses = responses

    def run(self, argv):
        for prefix, result in self.responses.items():
            if list(argv[: len(prefix)]) == list(prefix):
                return result
        return Result(0, "")

    def stream(self, argv, log):
        return 0


def test_flatpak_reasons():
    missing = FlatpakRunner({("flatpak", "--version"): Result(127, "command not found")})
    assert "not installed" in FlatpakAdapter(missing).unavailable_reason()
    system_only = FlatpakRunner(
        {
            ("flatpak", "remotes", "--user"): Result(0, ""),
            ("flatpak", "remotes", "--system"): Result(0, "flathub\n"),
        }
    )
    reason = FlatpakAdapter(system_only).unavailable_reason()
    assert "system-wide" in reason and SETUP in reason
    ready = FlatpakRunner({("flatpak", "remotes", "--user"): Result(0, "flathub\n")})
    assert FlatpakAdapter(ready).unavailable_reason() is None


def test_flatpak_candidate_distinguishes_missing_from_unreachable():
    info = ("flatpak", "remote-info")
    assert FlatpakAdapter(FlatpakRunner({info: Result(0, "ID: x")})).candidate("org.x.App") == ""
    # Messages recorded from flatpak 1.16.6 on Ubuntu 26.04 (VM, 2026-12-18), plus one older wording.
    for message in (
        "error: Error searching remote flathub: Can't find ref org.x.App",
        "error: No such ref 'app/org.x.App' in remote flathub",
    ):
        assert FlatpakAdapter(FlatpakRunner({info: Result(1, message)})).candidate("org.x.App") is None
    offline = (
        "error: Unable to load summary from remote flathub: While fetching "
        "https://dl.flathub.org/repo/summary.idx: [6] Could not resolve hostname"
    )
    with pytest.raises(Unreachable, match="Could not resolve hostname"):
        FlatpakAdapter(FlatpakRunner({info: Result(1, offline)})).candidate("org.x.App")


def test_unreachable_flatpak_is_deferred_and_flagged_experimental(service, system, monkeypatch):
    system.installed["flatpak"] = "1.0-1"
    flatpak = service.adapters["flatpak"]
    monkeypatch.setattr(flatpak, "unavailable_reason", lambda: None)
    monkeypatch.setattr(flatpak, "inspect", lambda packages: {p: PackageState("missing") for p in packages})

    def offline(package):
        raise Unreachable("Could not resolve hostname")

    monkeypatch.setattr(flatpak, "candidate", offline)
    service.create_profile("p", [], ["bruno"])
    plan = service.build_plan("p")
    assert not plan.blocked and plan.deferred and "cannot reach" in plan.deferred[0]
    assert {"experimental", "source_unreachable"} <= codes(plan.findings)


# B8: stale APT package lists


def test_apt_list_freshness(tmp_path):
    adapter = AptAdapter(FlatpakRunner({}), tmp_path / "lists")
    assert adapter.freshness_warning() is None  # unknown: no directory
    (tmp_path / "lists").mkdir()
    assert "no package lists" in adapter.freshness_warning()
    index = tmp_path / "lists" / "archive.ubuntu.com_dists_Packages"
    index.write_text("")
    assert adapter.freshness_warning() is None
    old = time.time() - 10 * 86400
    os.utime(index, (old, old))
    assert "10 days old" in adapter.freshness_warning()


def test_stale_lists_warn_in_plan(service, system, tmp_path):
    (tmp_path / "lists").mkdir()
    old = time.time() - 30 * 86400
    (tmp_path / "lists" / "Packages").write_text("")
    os.utime(tmp_path / "lists" / "Packages", (old, old))
    service.adapters["apt"].lists_dir = tmp_path / "lists"
    service.create_profile("p", [], ["git"])
    plan = service.build_plan("p")
    assert "package_lists_stale" in codes(plan.findings) and not plan.blocked


# B10: pending triggers are not a broken package


def test_pending_triggers_count_as_installed(service, system):
    system.installed["git"] = "1.0-1"
    system.abbrev["git"] = "it "
    service.create_profile("p", [], ["git"])
    plan = service.build_plan("p")
    assert not plan.blocked and not plan.operations and "package_note" in codes(plan.findings)
