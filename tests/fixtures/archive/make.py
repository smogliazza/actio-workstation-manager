"""Regenerates ubuntu-26.04-amd64.txt.gz: the binary package names of Ubuntu 26.04 (resolute) for amd64, from the
release and -updates pockets, one "name<TAB>component" line each, sorted. Used by tests/test_catalog_archive.py to
check that every APT package the catalog names exists. Data only.

Usage (needs network; reads the public archive index, sends nothing):
    python3 tests/fixtures/archive/make.py
"""

from __future__ import annotations

import gzip
import io
import urllib.request
from pathlib import Path

ARCHIVE = "http://archive.ubuntu.com/ubuntu/dists"
POCKETS = ("resolute", "resolute-updates")
COMPONENTS = ("main", "restricted", "universe", "multiverse")
OUT = Path(__file__).with_name("ubuntu-26.04-amd64.txt.gz")


def names(raw: bytes) -> set[str]:
    found = set()
    for line in io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)), encoding="utf-8", errors="replace"):
        if line.startswith("Package: "):
            found.add(line[9:].strip())
    return found


def main() -> None:
    packages: dict[str, str] = {}
    for pocket in POCKETS:
        for component in COMPONENTS:
            with urllib.request.urlopen(f"{ARCHIVE}/{pocket}/{component}/binary-amd64/Packages.gz", timeout=120) as r:
                for name in names(r.read()):
                    packages.setdefault(name, component)
    text = "".join(f"{name}\t{packages[name]}\n" for name in sorted(packages))
    OUT.write_bytes(gzip.compress(text.encode(), mtime=0))
    print(f"{len(packages)} packages -> {OUT}")


if __name__ == "__main__":
    main()
