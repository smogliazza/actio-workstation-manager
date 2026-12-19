from __future__ import annotations

import subprocess
from pathlib import Path
from typing import IO

import pytest

from workstation_manager import cli
from workstation_manager.service import Service
from workstation_manager.system import Platform, Result

UBUNTU = Platform("ubuntu", "26.04", "amd64")


class FakeSystem:
    """Simulates dpkg/apt closely enough to exercise planning and execution."""

    def __init__(self) -> None:
        self.installed: dict[str, str] = {}
        self.available = {p: "1.0-1" for p in ("git", "curl", "jq", "tree", "unzip", "htop", "php-cli", "composer")}
        self.removes: list[str] = []
        self.fail = False
        self.streamed: list[list[str]] = []
        self.abbrev: dict[str, str] = {}  # dpkg Status-Abbrev per package; default "ii "

    def run(self, argv):
        cmd = argv[0]
        if cmd == "dpkg" and argv[1] == "--compare-versions":
            return Result(subprocess.run(list(argv), check=False).returncode, "")
        if cmd == "dpkg":
            return Result(0, "")
        if cmd == "dpkg-query":
            lines = [f"{p}\t{self.abbrev.get(p, 'ii ')}\t{self.installed[p]}" for p in argv[3:] if p in self.installed]
            return Result(0, "\n".join(lines))
        if cmd == "apt-cache" and argv[1] == "policy":
            blocks = [
                f"{name}:\n  Installed: (none)\n  Candidate: {self.available[name]}\n"
                for name in argv[2:]
                if name in self.available
            ]
            return Result(0, "".join(blocks))
        if cmd == "apt-get":
            if "remove" in argv:
                return Result(0, "\n".join(f"Remv {p} [1.0]" for p in [argv[-1], *self.removes]))
            targets = [a.split("=") for a in argv if "=" in a]
            lines = [f"Inst {n} ({v} Ubuntu [amd64])" for n, v in targets]
            lines += [f"Remv {p} [1.0]" for p in self.removes]
            return Result(0, "\n".join(lines))
        if cmd == "apt-mark":
            return Result(0, "git\nsecret-internal-tool\n")
        if cmd == "flatpak":
            return Result(127, "not found")
        if list(argv[:3]) == ["git", "config", "--global"] and argv[3] in ("--get", "--get-regexp"):
            return Result(1, "")  # nothing set, as on a fresh account (git config exits 1)
        return Result(0, "")

    def stream(self, argv, log: IO[str]) -> int:
        self.streamed.append(list(argv))
        if self.fail:
            return 100
        if "remove" in argv:
            self.installed.pop(argv[-1], None)
        else:
            self.installed.update(dict(a.split("=") for a in argv[5:] if "=" in a and "::" not in a))
        return 0


@pytest.fixture
def system() -> FakeSystem:
    return FakeSystem()


@pytest.fixture
def service(tmp_path: Path, system: FakeSystem) -> Service:
    created = Service(tmp_path / "home", system, UBUNTU)
    created.adapters["apt"].lists_dir = tmp_path / "no-apt-lists"  # type: ignore[attr-defined]  # host-independent
    return created


@pytest.fixture
def run(service, monkeypatch, capsys):
    """Run the CLI against the fake-system service; returns (exit code, stdout, stderr)."""
    monkeypatch.setattr(cli, "Service", lambda **kwargs: service)

    def invoke(*argv, answer=None):
        if isinstance(answer, list):  # one answer per prompt, in order
            answers = iter(answer)
            monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
        elif answer is not None:
            monkeypatch.setattr("builtins.input", lambda prompt: answer)
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        return code, out, err

    return invoke


@pytest.fixture(autouse=True)
def private_home(request, tmp_path_factory, monkeypatch):
    """Modules that write files in the user's home (default-editor) must never touch the real one in tests. The
    browser tests keep HOME: Playwright finds its browsers there, and they apply nothing."""
    if "tests/ui/" not in str(request.node.path).replace("\\", "/"):
        home = tmp_path_factory.mktemp("user-home")
        monkeypatch.setenv("HOME", str(home))
