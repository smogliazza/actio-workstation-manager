"""Adapter parsing and argument construction, against recorded command output (no real package manager)."""

import io

from workstation_manager.adapters import Request
from workstation_manager.adapters.apt import AptAdapter
from workstation_manager.adapters.flatpak import FlatpakAdapter
from workstation_manager.system import Result


class Recorder:
    def __init__(self, outputs=None):
        self.outputs = outputs or {}
        self.ran: list[list[str]] = []
        self.streamed: list[list[str]] = []

    def run(self, argv):
        self.ran.append(list(argv))
        for prefix, result in self.outputs.items():
            if tuple(argv[: len(prefix)]) == prefix:
                return result
        return Result(0, "")

    def stream(self, argv, log):
        self.streamed.append(list(argv))
        return 0


def test_flatpak_inspect_and_capture_candidates():
    runner = Recorder({("flatpak", "list"): Result(0, "com.usebruno.Bruno\t2.3.0\norg.gimp.GIMP\t\n")})
    adapter = FlatpakAdapter(runner)
    states = adapter.inspect(["com.usebruno.Bruno", "com.getpostman.Postman"])
    assert states["com.usebruno.Bruno"].status == "installed" and states["com.usebruno.Bruno"].version == "2.3.0"
    assert states["com.getpostman.Postman"].status == "missing"
    assert adapter.manual_packages() == ["com.usebruno.Bruno", "org.gimp.GIMP"]
    assert (
        FlatpakAdapter(Recorder({("flatpak", "list"): Result(1, "")})).inspect(["a.b.C"])["a.b.C"].status == "missing"
    )


def test_flatpak_commands_are_user_scoped_argument_lists():
    runner = Recorder()
    adapter = FlatpakAdapter(runner)
    log = io.StringIO()
    adapter.install([Request("com.usebruno.Bruno", "")], recommends=False, log=log)
    adapter.remove("com.usebruno.Bruno", log)
    assert runner.streamed == [
        ["flatpak", "install", "--user", "--noninteractive", "flathub", "com.usebruno.Bruno"],
        ["flatpak", "uninstall", "--user", "--noninteractive", "com.usebruno.Bruno"],
    ]
    assert adapter.simulate_remove("com.usebruno.Bruno")[0].action == "remove"


def test_apt_candidate_requires_an_exact_name():
    policy = "git:\n  Installed: (none)\n  Candidate: 1:2.53.0-1\n"
    assert AptAdapter(Recorder({("apt-cache", "policy"): Result(0, policy)})).candidate("git") == "1:2.53.0-1"
    assert (
        AptAdapter(Recorder({("apt-cache", "policy"): Result(0, "git-all:\n  Candidate: 1\n")})).candidate("git")
        is None
    )
    none = "virtual:\n  Installed: (none)\n  Candidate: (none)\n"
    assert AptAdapter(Recorder({("apt-cache", "policy"): Result(0, none)})).candidate("virtual") is None


def test_apt_states_and_commands():
    out = "a\tii \t1.0\nb\tiU \t2.0\nc\trc \t3.0\nunasked\tii \t1\n"
    runner = Recorder({("dpkg-query",): Result(1, out), ("apt-mark",): Result(0, "a\nb\n")})
    adapter = AptAdapter(runner)
    states = adapter.inspect(["a", "b", "c", "d"])
    assert [states[p].status for p in "abcd"] == ["installed", "partial", "missing", "missing"]
    assert adapter.inspect([]) == {}
    assert adapter.manual_packages() == ["a", "b"]
    log = io.StringIO()
    adapter.install([Request("a", "1.0")], recommends=True, log=log)
    adapter.remove("a", log)
    install, remove = runner.streamed
    assert install[:5] == ["sudo", "--", "/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "/usr/bin/apt-get"]
    assert "--install-recommends" in install and "--no-remove" in install and install[-1] == "a=1.0"
    assert remove[5] == "remove" and remove[-1] == "a" and "--no-remove" not in remove


def test_candidates_of_several_packages_in_one_call():
    policy = (
        "git:\n  Installed: (none)\n  Candidate: 1:2.53.0-1\n  Version table:\n     1:2.53.0-1 500\n"
        "git:i386:\n  Installed: (none)\n  Candidate: 1:2.53.0-1\n"
        "virtual:\n  Installed: (none)\n  Candidate: (none)\n"
    )
    recorder = Recorder({("apt-cache", "policy"): Result(0, policy)})
    assert AptAdapter(recorder).candidates(["git", "virtual", "missing"]) == {
        "git": "1:2.53.0-1",
        "virtual": None,
        "missing": None,
    }
