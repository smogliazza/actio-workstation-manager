"""Process runner and platform detection. Runs only harmless local commands (true, sh, printf)."""

import io

import pytest

from workstation_manager.errors import WorkstationError
from workstation_manager.system import Result, SystemRunner, detect_platform, satisfies


def test_runner_uses_argument_lists_and_reports_failures():
    runner = SystemRunner()
    assert runner.run(["printf", "%s", "a b; echo injected"]) == Result(0, "a b; echo injected")
    failed = runner.run(["sh", "-c", "echo out; echo err >&2; exit 3"])
    assert failed.code == 3 and "out" in failed.out and "err" in failed.out
    assert runner.run(["/nonexistent/tool"]).code == 127


def test_runner_streams_to_the_log(capsys):
    log = io.StringIO()
    assert SystemRunner().stream(["sh", "-c", "echo one; exit 4"], log) == 4
    assert log.getvalue() == "$ sh -c 'echo one; exit 4'\none\n" and "one" in capsys.readouterr().out
    assert SystemRunner().stream(["/nonexistent/tool"], log) == 127


class Arch:
    def __init__(self, result):
        self.result = result

    def run(self, argv):
        return self.result


def test_platform_detection(tmp_path):
    release = tmp_path / "os-release"
    release.write_text('NAME="Ubuntu"\nID=ubuntu\nVERSION_ID="26.04"\n# comment\n')
    platform = detect_platform(Arch(Result(0, "amd64\n")), release)
    assert (platform.distribution, platform.release, platform.architecture) == ("ubuntu", "26.04", "amd64")
    with pytest.raises(WorkstationError, match="dpkg is required"):
        detect_platform(Arch(Result(127, "")), release)
    with pytest.raises(WorkstationError) as caught:
        detect_platform(Arch(Result(0, "amd64")), tmp_path / "missing")
    assert caught.value.code == "platform_unknown"


def test_constraints_use_dpkg_ordering():
    runner = SystemRunner()
    assert satisfies(runner, "1:2.53.0-1ubuntu1", ">=2.40,<3")
    assert not satisfies(runner, "2.39.9-1", ">=2.40")
    assert satisfies(runner, "1.0~rc1-1", "<1.0") and satisfies(runner, "anything", "any")
