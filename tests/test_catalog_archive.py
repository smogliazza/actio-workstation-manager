"""Every APT package the bundled catalog names exists in Ubuntu 26.04 amd64 (release or -updates pocket).

The package list is a fixture made from the public archive index by tests/fixtures/archive/make.py; regenerate it
when the archive changes. A catalog entry naming a missing package would fail only at plan time on a real machine.
"""

from __future__ import annotations

import gzip
from pathlib import Path

from workstation_manager.catalog import load_catalog

INDEX = Path(__file__).parent / "fixtures" / "archive" / "ubuntu-26.04-amd64.txt.gz"
NOT_IN_ARCHIVE = {"mise"}  # experimental, from mise's own repository (decision 0049); 1.2 adds that repository


def archive() -> dict[str, str]:
    with gzip.open(INDEX, "rt", encoding="utf-8") as lines:
        return dict(line.rstrip("\n").split("\t") for line in lines)


def test_every_apt_package_of_the_bundled_catalog_is_in_the_archive():
    packages = archive()
    named = {i.package for c in load_catalog().components.values() for i in c.install if i.method == "apt"}
    assert sorted(named - packages.keys() - NOT_IN_ARCHIVE) == []
    assert NOT_IN_ARCHIVE <= named and not NOT_IN_ARCHIVE & packages.keys()


def test_the_index_is_complete():
    packages = archive()
    assert len(packages) > 50_000 and {"bash", "docker.io", "dotnet-sdk-10.0"} <= packages.keys()
    assert set(packages.values()) == {"main", "restricted", "universe", "multiverse"}


def test_every_stack_member_exists_and_the_new_stacks_are_there():
    catalog = load_catalog()
    for stack in catalog.stacks.values():
        for member in (*stack.required, *stack.recommended, *stack.optional):
            assert member in catalog.components, (stack.id, member)
    assert {
        "python-data-science",
        "dotnet",
        "c-cpp",
        "go-development",
        "rust-development",
        "ruby-rails",
        "databases",
    } <= (catalog.stacks.keys())
