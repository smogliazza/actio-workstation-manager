"""Adapter contract (docs/decisions/0025): the same checks run against every adapter.

Each adapter gets a small scripted world with three packages: PRESENT (installed), ABSENT (installable) and
UNKNOWN (does not exist), plus an offline variant. Outputs marked "VM" were recorded on Ubuntu 26.04 (Multipass,
2026-12-18); the others follow the documented output formats and are replaced by recordings made with
tests/e2e/record-fixtures.sh when the owner sends them.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pytest

from workstation_manager.adapters import Adapter, Capabilities, PackageState, Request, Unreachable
from workstation_manager.adapters.apt import AptAdapter
from workstation_manager.adapters.flatpak import FlatpakAdapter
from workstation_manager.system import Result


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


def _apt(world):
    return AptAdapter(world, lists_dir=__import__("pathlib").Path("/nonexistent-apt-lists"))


APT = Case(
    name="apt",
    present="jq",
    present_version="1.8.1-4ubuntu2.2",
    absent="ripgrep",
    unknown="no-such-package",
    make=_apt,
    online={
        ("dpkg-query",): Result(1, "jq\tii \t1.8.1-4ubuntu2.2\n"),  # exits 1 because some names are unknown
        ("apt-cache", "policy", "jq"): Result(0, "jq:\n  Installed: 1.8.1-4ubuntu2.2\n  Candidate: 1.8.1-4ubuntu2.2\n"),
        ("apt-cache", "policy", "ripgrep"): Result(0, "ripgrep:\n  Installed: (none)\n  Candidate: 15.1.0-1ubuntu1\n"),
        ("apt-cache", "policy", "no-such-package"): Result(0, ""),
        ("apt-get", "--simulate", "install"): Result(
            0, "Inst ripgrep (15.1.0-1ubuntu1 Ubuntu:26.04/resolute [amd64])\nConf ripgrep (15.1.0-1ubuntu1)\n"
        ),
        ("apt-get", "--simulate", "remove"): Result(0, "Remv jq [1.8.1-4ubuntu2.2]\n"),
        ("apt-mark", "showmanual"): Result(0, "jq\ngit\n"),
    },
    offline={},  # APT reads local lists: there is no "unreachable" state at planning time
)

_VM_NOT_FOUND = "error: Error searching remote flathub: Can't find ref org.example.DoesNotExist"  # VM
_VM_OFFLINE = (  # VM
    "error: Unable to load summary from remote flathub: While fetching "
    "https://dl.flathub.org/repo/summary.idx: [6] Could not resolve hostname"
)
FLATPAK = Case(
    name="flatpak",
    present="com.usebruno.Bruno",
    present_version="v4.3.0",  # VM: flatpak list --app --columns=application,version
    absent="org.gimp.GIMP",
    unknown="org.example.DoesNotExist",
    make=FlatpakAdapter,
    online={
        ("flatpak", "--version"): Result(0, "Flatpak 1.16.6\n"),
        ("flatpak", "remotes", "--user"): Result(0, "flathub\n"),
        ("flatpak", "list"): Result(0, "com.usebruno.Bruno\tv4.3.0\n"),
        ("flatpak", "remote-info", "--user", "flathub", "org.gimp.GIMP"): Result(0, "GNU Image Manipulation Program\n"),
        ("flatpak", "remote-info", "--user", "flathub", "com.usebruno.Bruno"): Result(0, "Bruno\n"),
        ("flatpak", "remote-info", "--user", "flathub", "org.example.DoesNotExist"): Result(1, _VM_NOT_FOUND),
    },
    offline={("flatpak", "remote-info"): Result(1, _VM_OFFLINE)},
)

CASES = [pytest.param(APT, id="apt"), pytest.param(FLATPAK, id="flatpak")]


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
        assert "--user" in argv or a.capabilities.privileged
    pinned = f"{case.absent}={version}"
    assert (pinned in install) == a.capabilities.version_pinning
    assert case.absent in install or pinned in install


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
    assert case.present in manual if a.capabilities.capture else manual == []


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
    online = {k: v for k, v in FLATPAK.online.items() if k != ("flatpak", "list")}
    online[("flatpak", "list")] = Result(0, "")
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
