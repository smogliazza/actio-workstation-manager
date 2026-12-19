from importlib import resources
from pathlib import Path

import workstation_manager

ROOT = Path(__file__).parent.parent


def test_version_has_one_source():
    # pyproject.toml reads __version__; VERSION is the human-facing copy and must match it.
    assert (ROOT / "VERSION").read_text().strip() == workstation_manager.__version__


def test_package_data_is_present():
    data = resources.files("workstation_manager") / "data"
    assert (data / "catalog.yaml").is_file() and (data / "gui" / "index.html").is_file()
