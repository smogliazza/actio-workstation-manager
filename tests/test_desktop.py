"""The desktop launcher (decision 0048), written into a temporary XDG data folder."""

from __future__ import annotations

import json

import pytest

from workstation_manager import desktop
from workstation_manager.cli import main
from workstation_manager.errors import WorkstationError


@pytest.fixture
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path / "applications" / desktop.NAME


def test_install_and_remove(data_home, capsys):
    assert main(["--json", "desktop", "install"]) == 0
    shown = json.loads(capsys.readouterr().out)
    text = data_home.read_text()
    assert shown["installed"] == str(data_home) and shown["command"][-1] == "gui"
    assert "Terminal=true" in text and desktop.MARK in text and data_home.stat().st_mode & 0o777 == 0o600
    assert main(["desktop", "install"]) == 0  # rewriting our own launcher is fine
    assert main(["desktop", "remove"]) == 0 and not data_home.exists()
    assert main(["desktop", "remove"]) == 0
    assert "No launcher installed" in capsys.readouterr().out


def test_a_launcher_we_did_not_write_is_left_alone(data_home):
    data_home.parent.mkdir(parents=True)
    data_home.write_text("[Desktop Entry]\nName=Someone else's\n")
    assert main(["desktop", "install"]) != 0
    assert main(["desktop", "remove"]) != 0
    assert data_home.read_text() == "[Desktop Entry]\nName=Someone else's\n"


def test_exec_arguments_are_quoted():
    line = next(
        x for x in desktop.entry(['/opt/my apps/$x/work`s"%/workstation', "gui"]).splitlines() if x.startswith("Exec=")
    )
    assert line == 'Exec="/opt/my apps/\\$x/work\\`s\\"%%/workstation" "gui"'
    with pytest.raises(WorkstationError):
        desktop.entry(["/bin/evil\nX-Injected=1", "gui"])


def test_help_shows_examples(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "workstation plan dev" in capsys.readouterr().out
