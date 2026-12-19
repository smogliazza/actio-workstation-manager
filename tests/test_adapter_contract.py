"""Adapter contract (docs/decisions/0025): the same checks run against every adapter.

Each adapter gets a small scripted world with three packages: PRESENT (installed), ABSENT (installable) and
UNKNOWN (does not exist), plus an offline variant. `vm(...)` outputs were recorded on Ubuntu 26.04.1 with
tests/e2e/record-fixtures.sh (tests/fixtures/vm-ubuntu-26.04/README.md); the few others are marked "synthetic".
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from workstation_manager.adapters import Adapter, Capabilities, PackageState, Request, Unreachable
from workstation_manager.adapters.apt import AptAdapter
from workstation_manager.adapters.flatpak import FlatpakAdapter
from workstation_manager.adapters.mise import MiseAdapter
from workstation_manager.system import Result

RECORDED = Path(__file__).parent / "fixtures" / "vm-ubuntu-26.04"


def vm(name: str) -> Result:
    """A recorded output, as SystemRunner returns it: stdout, plus stderr when the exit code is not 0."""
    *lines, last = (RECORDED / f"{name}.txt").read_text().splitlines()
    assert last.startswith("exit "), name
    return Result(int(last.removeprefix("exit ")), "".join(f"{line}\n" for line in lines))


@dataclass
class World:
    outputs: dict[tuple[str, ...], Result]
    ran: list[list[str]] = field(default_factory=list)
    streamed: list[list[str]] = field(default_factory=list)

    def run(self, argv):
        self.ran.append(list(argv))
        for prefix, result in sorted(self.outputs.items(), key=lambda kv: -len(kv[0])):
            if tuple(argv[: len(prefix)]) == prefix:
                return result
        return Result(1, f"unscripted command: {argv}")

    def stream(self, argv, log):
        self.streamed.append(list(argv))
        return 0


@dataclass
class Case:
    name: str
    present: str
    present_version: str
    absent: str
    unknown: str
    make: object  # (world) -> Adapter
    online: dict[tuple[str, ...], Result]
    offline: dict[tuple[str, ...], Result]
    manual: str = ""  # a package the user installed explicitly (capture candidate); defaults to `present`
    automatic: str = ""  # an installed package that is not a capture candidate (pulled in as a dependency)


def _apt(world):
    return AptAdapter(world, lists_dir=Path("/nonexistent-apt-lists"))


APT = Case(
    name="apt",
    present="jq",
    present_version="1.8.1-4ubuntu2.2",
    absent="ripgrep",
    unknown="no-such-package",
    make=_apt,
    online={
        ("dpkg-query",): vm("dpkg-query"),  # exits 1 because two names are unknown, still reports jq
        ("apt-cache", "policy", "jq"): vm("apt-cache-policy-installed"),
        ("apt-cache", "policy", "ripgrep"): vm("apt-cache-policy-absent"),
        ("apt-cache", "policy", "no-such-package"): vm("apt-cache-policy-unknown"),
        ("apt-get", "--simulate", "install"): vm("apt-simulate-install"),
        ("apt-get", "--simulate", "remove"): vm("apt-simulate-remove"),
        ("apt-mark", "showmanual"): vm("apt-mark-showmanual"),
    },
    manual="git",
    automatic="jq",  # preinstalled as a dependency of ubuntu-server: not in apt-mark showmanual
    offline={},  # APT reads local lists: there is no "unreachable" state at planning time
)

_VM_OFFLINE = (  # VM, copied from the owner's terminal with DNS and HTTP blocked (not in the recordings)
    "error: Unable to load summary from remote flathub: While fetching "
    "https://dl.flathub.org/repo/summary.idx: [6] Could not resolve hostname"
)
FLATPAK = Case(
    name="flatpak",
    present="io.dbeaver.DBeaverCommunity",
    present_version="25.3.0",
    absent="com.usebruno.Bruno",
    unknown="org.example.DoesNotExist",
    make=FlatpakAdapter,
    online={
        ("flatpak", "--version"): vm("flatpak-version"),
        ("flatpak", "remotes", "--user"): vm("flatpak-remotes-user"),
        ("flatpak", "remotes", "--system"): vm("flatpak-remotes-system"),
        # synthetic: the VM had no application installed when outputs were recorded (vm("flatpak-list") is empty)
        ("flatpak", "list"): Result(0, "io.dbeaver.DBeaverCommunity\t25.3.0\n"),
        ("flatpak", "remote-info", "--user", "flathub", "com.usebruno.Bruno"): vm("flatpak-remote-info-found"),
        ("flatpak", "remote-info", "--user", "flathub", "org.example.DoesNotExist"): vm("flatpak-remote-info-unknown"),
    },
    offline={("flatpak", "remote-info"): Result(1, _VM_OFFLINE)},
)

# All mise outputs are synthetic, written from mise's documentation; checkpoint 0.3.0-e records them on the VM.
_MISE_LS = """{
  "node": [{"version": "22.12.0", "requested_version": "22", "installed": true, "active": true,
            "install_path": "/home/tester/.local/share/mise/installs/node/22.12.0",
            "source": {"type": "mise.toml", "path": "/home/tester/.config/mise/config.toml"}}],
  "go": [{"version": "1.25.4", "requested_version": "1.25", "installed": false, "active": false}]
}
"""
MISE = Case(
    name="mise",
    present="node",
    present_version="22.12.0",
    absent="python",
    unknown="nosuchtool",
    make=MiseAdapter,
    online={
        ("mise", "--version"): Result(0, "2026.12.0 linux-x64\n"),
        ("mise", "ls", "--global", "--json"): Result(0, _MISE_LS),
        ("mise", "ls-remote", "python"): Result(0, "3.13.9\n3.14.0rc3\n3.14.0\n3.14.2\n3.14.2t\n"),
        ("mise", "ls-remote", "nosuchtool"): Result(1, "mise ERROR tool not found: nosuchtool\n"),
    },
    offline={("mise", "ls-remote"): Result(1, "mise ERROR failed to fetch: error sending request for url\n")},
    automatic="go",  # requested in the config but not installed: not a capture candidate
)

CASES = [pytest.param(APT, id="apt"), pytest.param(FLATPAK, id="flatpak"), pytest.param(MISE, id="mise")]


def adapter(case: Case, offline: bool = False) -> tuple[Adapter, World]:
    outputs = dict(case.online)
    if offline:  # offline answers replace every online answer they cover
        outputs = {k: v for k, v in outputs.items() if not any(k[: len(o)] == o for o in case.offline)}
        outputs.update(case.offline)
    world = World(outputs)
    return case.make(world), world  # type: ignore[operator]


@pytest.mark.parametrize("case", CASES)
def test_declares_method_and_capabilities(case):
    a, _ = adapter(case)
    assert a.method == case.name and isinstance(a.capabilities, Capabilities) and a.capabilities.label


@pytest.mark.parametrize("case", CASES)
def test_inspect_answers_exactly_the_requested_packages(case):
    a, world = adapter(case)
    assert a.inspect([]) == {} and world.ran in ([], [["flatpak", "list", "--app", "--columns=application,version"]])
    states = a.inspect([case.present, case.absent, case.unknown])
    assert states == {
        case.present: PackageState("installed", case.present_version),
        case.absent: PackageState("missing"),
        case.unknown: PackageState("missing"),
    }


@pytest.mark.parametrize("case", CASES)
def test_candidate_tells_available_from_unknown(case):
    a, _ = adapter(case)
    found = a.candidate(case.absent)
    assert found is not None and (found != "" or not a.capabilities.version_pinning)
    assert a.candidate(case.unknown) is None


@pytest.mark.parametrize("case", CASES)
def test_unreachable_source_is_not_reported_as_missing(case):
    if not case.offline:
        pytest.skip(f"{case.name} plans from local data")
    a, _ = adapter(case, offline=True)
    with pytest.raises(Unreachable):
        a.candidate(case.absent)


@pytest.mark.parametrize("case", CASES)
def test_simulation_covers_the_request(case):
    a, _ = adapter(case)
    version = a.candidate(case.absent) or ""
    changes = a.simulate([Request(case.absent, version)], recommends=False)
    assert all(c.method == case.name for c in changes)
    assert [c.package for c in changes if c.action == "install"] == [case.absent]
    removal = a.simulate_remove(case.present)
    assert [(c.action, c.package) for c in removal] == [("remove", case.present)]


@pytest.mark.parametrize("case", CASES)
def test_commands_are_argument_lists_matching_capabilities(case):
    a, world = adapter(case)
    version = a.candidate(case.absent) or ""
    assert a.install([Request(case.absent, version)], False, io.StringIO()) == 0
    assert a.remove(case.present, io.StringIO()) == 0
    install, remove = world.streamed
    for argv in (install, remove):
        assert all(isinstance(arg, str) and arg for arg in argv)
        assert (argv[0] == "sudo") == a.capabilities.privileged
        assert "--user" in argv or "--global" in argv or a.capabilities.privileged  # per-user changes
    pinned = {f"{case.absent}={version}", f"{case.absent}@{version}"} & set(install)
    assert bool(pinned) == a.capabilities.version_pinning
    assert case.absent in install or pinned


@pytest.mark.parametrize("case", CASES)
def test_freshness_only_where_package_lists_matter(case, tmp_path):
    a, _ = adapter(case)
    if not a.capabilities.package_lists:
        assert a.freshness_warning() is None
    else:
        a.lists_dir = tmp_path  # type: ignore[attr-defined]  # an empty lists directory: never updated
        assert "apt update" in (a.freshness_warning() or "")


@pytest.mark.parametrize("case", CASES)
def test_capture_lists_explicit_installs(case):
    a, _ = adapter(case)
    manual = a.manual_packages()
    if not a.capabilities.capture:
        assert manual == []
        return
    assert (case.manual or case.present) in manual
    assert not case.automatic or case.automatic not in manual


def test_apt_keeps_locally_modified_configuration_files():
    a, world = adapter(APT)
    a.install([Request("ripgrep", "15.1.0-1ubuntu1")], False, io.StringIO())
    argv = world.streamed[0]
    assert "Dpkg::Options::=--force-confdef" in argv and "Dpkg::Options::=--force-confold" in argv
    assert argv.index("Dpkg::Options::=--force-confold") < argv.index("ripgrep=15.1.0-1ubuntu1")


def test_flatpak_unavailable_before_install_and_without_remote():
    world = World({("flatpak", "--version"): Result(127, "not found")})
    assert "not installed" in (FlatpakAdapter(world).unavailable_reason() or "")
    a, _ = adapter(FLATPAK)
    assert a.unavailable_reason() is None


def test_engine_reads_capabilities(service, system):
    """The planner warns when a mechanism cannot simulate, and names the mechanisms that run as root."""
    online = {**FLATPAK.online, ("flatpak", "list"): vm("flatpak-list")}  # nothing installed
    service.context.adapters["flatpak"] = FlatpakAdapter(World(online))
    system.installed["flatpak"] = "1.16.6-1"  # bruno depends on the flatpak component
    service.create_profile("p", [], ["git", "bruno"])
    plan = service.build_plan("p")
    assert {(o.method, o.package) for o in plan.operations} == {("apt", "git"), ("flatpak", "com.usebruno.Bruno")}
    assert "simulation_approximate" in {f.code for f in plan.findings} and not plan.blocked
    assert plan.privileged == ["APT"]
    service.create_profile("q", [], ["git"])
    plan = service.build_plan("q")
    assert "simulation_approximate" not in {f.code for f in plan.findings} and plan.to_dict()["privileged"] == ["APT"]


def test_versions_only_where_the_mechanism_offers_a_choice():
    for case in (APT, FLATPAK):
        a, _ = adapter(case)
        assert not a.capabilities.version_choice and a.versions(case.absent) is None
    a, _ = adapter(MISE)
    assert a.versions("python") == ["3.13.9", "3.14.0", "3.14.2"]  # stable releases only, oldest first
    assert a.candidate("python") == "3.14.2" and a.versions("nosuchtool") is None
    assert a.versions("Bad;name") is None


def test_mise_never_passes_unchecked_names_or_versions():
    a, world = adapter(MISE)
    for request in (Request("node", "latest"), Request("node", "22; rm -rf ~"), Request("-x", "1.0.0")):
        with pytest.raises(ValueError):
            a.install([request], False, io.StringIO())
    with pytest.raises(ValueError):
        a.remove("--all", io.StringIO())
    assert world.streamed == []


def test_mise_unavailable_until_installed():
    world = World({("mise", "--version"): Result(127, "command not found: mise")})
    assert "mise component" in (MiseAdapter(world).unavailable_reason() or "")
    a, _ = adapter(MISE)
    assert a.unavailable_reason() is None


def test_mise_tolerates_unexpected_list_output():
    for out in ("not json", "[]", '{"node": "22"}', '{"node": [{"version": 22, "installed": true}]}'):
        a = MiseAdapter(World({("mise", "ls", "--global", "--json"): Result(0, out)}))
        assert a.inspect(["node"]) == {"node": PackageState("missing")}


def test_candidates_of_recorded_editor_packages_in_one_call():
    from workstation_manager.adapters.apt import AptAdapter

    output = "".join(vm(f"apt-cache-policy-{n}").out for n in ("vim", "neovim", "nano"))

    class Once:
        def run(self, argv, env=None):
            assert argv[:2] == ["apt-cache", "policy"]
            return Result(0, output)

    assert AptAdapter(Once()).candidates(["vim", "neovim", "nano", "emacs"]) == {
        "vim": "2:9.1.2141-1ubuntu4.12",
        "neovim": "0.11.6-1",
        "nano": "8.7.1-1ubuntu0.1",
        "emacs": None,
    }
