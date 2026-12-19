"""Remote catalog sources (decisions 0040, 0041): fetch a pinned commit, check it, show what it brings, save it.

Git is used only here, only when a source is added or updated, with an argument list, no user or system Git
configuration, hooks off and only the file and https protocols. Nothing is checked out: files are read from the
commit with `git cat-file`. Loading a source later (catalog.load_catalog) reads the copies and checks their SHA-256.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..catalog import (
    MAX_SOURCE_FILE,
    MAX_SOURCE_FILES,
    SOURCE_NAME,
    Catalog,
    Component,
    RemoteSource,
    add_source,
    load_catalog,
    root_needs,
)
from ..errors import WorkstationError
from ..store import Store
from .context import Context

COMMIT = re.compile(r"^[0-9a-f]{40}$")
PATH = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")
FILE = re.compile(r"^[A-Za-z0-9._-]{1,80}\.yaml$")
HTTPS = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/[A-Za-z0-9._~/%+-]*$")  # no user:password@, no query
MAX_FILES = MAX_SOURCE_FILES
MAX_FILE = MAX_SOURCE_FILE
GIT = [
    "env",
    "GIT_CONFIG_NOSYSTEM=1",
    "GIT_CONFIG_GLOBAL=/dev/null",
    "GIT_TERMINAL_PROMPT=0",
    "GIT_ASKPASS=/bin/false",
    "git",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "protocol.allow=never",
    "-c",
    "protocol.file.allow=always",
    "-c",
    "protocol.https.allow=always",
]


@dataclass
class Change:
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)


@dataclass
class Pending:
    """A fetched and checked source, not saved yet. `summary` is what the user confirms."""

    name: str
    url: str
    commit: str
    path: str
    allow_root: bool
    files: list[tuple[str, bytes]]
    components: list[Component]
    stacks: list[str]
    root: dict[str, list[str]]  # component id -> what runs as root
    previous: str | None = None  # commit being replaced, for an update
    change: Change | None = None

    @property
    def refused(self) -> list[str]:
        """Components whose root parts plans will refuse, because the source has no root grant."""
        return [] if self.allow_root else sorted(self.root)

    def summary(self) -> list[str]:
        lines = [
            f"Source {self.name}: {self.url} at {self.commit}" + (f" (now {self.previous})" if self.previous else "")
        ]
        lines.append(f"  {len(self.files)} file(s), {len(self.components)} component(s), {len(self.stacks)} stack(s)")
        for c in self.components:
            methods = ", ".join(i.method for i in c.install)
            lines.append(f"  {c.id:24} {c.name} [{methods}]")
        if self.change:
            for label, ids in (("added", self.change.added), ("removed", self.change.removed),
                               ("changed", self.change.changed)):  # fmt: skip
                if ids:
                    lines.append(f"  {label}: {', '.join(ids)}")
        if self.root:
            lines.append("Runs as root (APT package scripts, or settings changed through sudo):")
            lines += [f"  {cid}: {', '.join(needs)}" for cid, needs in sorted(self.root.items())]
            lines.append(
                "  Allowed: you granted root to this source (--allow-root)."
                if self.allow_root
                else "  Not allowed: plans refuse these until you add the source with --allow-root."
            )
        return lines


def _git(ctx: Context, *args: str) -> str:
    result = ctx.runner.run([*GIT, *args])
    if result.code != 0:
        text = result.out.strip().splitlines()
        raise WorkstationError("catalog_source_unreachable", text[-1] if text else f"git exited with {result.code}")
    return result.out


def _check_url(url: str) -> str:
    if url.startswith("-"):
        raise WorkstationError("bad_request", "invalid source URL")
    if HTTPS.fullmatch(url):
        return url
    local = Path(url.removeprefix("file://"))
    if (url.startswith("file:///") or url.startswith("/")) and local.is_absolute() and ".." not in local.parts:
        return url
    raise WorkstationError(
        "bad_request", "the source URL must be https://host/path (without user name or password) or an absolute path"
    )


def _cache(ctx: Context, name: str) -> Path:
    return ctx.home / "catalogs" / name


def fetch(ctx: Context, name: str, url: str, commit: str, path: str) -> list[tuple[str, bytes]]:
    """Fetch the commit into a bare cache and read the catalog files directly in `path`. Raises WorkstationError."""
    if not re.fullmatch(SOURCE_NAME, name):
        raise WorkstationError("bad_request", "a source name is lowercase letters, digits and '-', 31 at most")
    if not COMMIT.fullmatch(commit):
        raise WorkstationError("bad_request", "--commit must be a full 40-character commit id (no branch or tag)")
    if not PATH.fullmatch(path) or ".." in path.split("/"):
        raise WorkstationError("bad_request", "--path must be a relative folder inside the repository")
    url = _check_url(url)
    repo = _cache(ctx, name) / "repo.git"
    repo.parent.parent.mkdir(mode=0o700, exist_ok=True)  # <state>/catalogs: private, like the rest of the state
    repo.parent.mkdir(mode=0o700, exist_ok=True)
    if not repo.is_dir():
        _git(ctx, "init", "--quiet", "--bare", str(repo))
    _git(ctx, "-C", str(repo), "fetch", "--quiet", "--depth", "1", "--no-tags", "--", url, commit)
    if _git(ctx, "-C", str(repo), "cat-file", "-t", commit).strip() != "commit":
        raise WorkstationError("catalog_source_invalid", f"{commit} is not a commit")
    listing = _git(ctx, "-C", str(repo), "ls-tree", "-l", commit, "--", f"{path}/")
    files: list[tuple[str, bytes]] = []
    for line in listing.splitlines():
        info, _, full = line.partition("\t")
        mode, kind, blob, size = info.split()
        file = full.removeprefix(f"{path}/")
        if kind != "blob" or not file.endswith(".yaml"):
            continue
        if not FILE.fullmatch(file) or mode not in ("100644", "100755"):
            raise WorkstationError("catalog_source_invalid", f"unexpected catalog file name {file!r}")
        if int(size) > MAX_FILE:
            raise WorkstationError("catalog_source_invalid", f"{file} is larger than {MAX_FILE // 1024} KiB")
        files.append((file, _git(ctx, "-C", str(repo), "cat-file", "blob", blob).encode()))
    if not files:
        raise WorkstationError("catalog_source_invalid", f"no *.yaml files in {path}/ at {commit[:12]}")
    if len(files) > MAX_FILES:
        raise WorkstationError("catalog_source_invalid", f"more than {MAX_FILES} catalog files")
    return sorted(files)


def _others(ctx: Context, skip: str) -> Catalog:
    """The catalog without the named source, as it would load now."""
    return load_catalog(_local_dirs(ctx), [s for s in recorded(ctx) if s.name != skip])


def _local_dirs(ctx: Context) -> list[Path]:
    return list(ctx.catalog_dirs)


def recorded_in(store: Store, home: Path) -> list[RemoteSource]:
    """Sources as recorded in local state, pointing at their copied files."""
    return [
        RemoteSource(r["name"], r["commit"], r["allow_root"], home / "catalogs" / r["name"] / r["commit"], r["files"])
        for r in store.catalog_sources()
    ]


def recorded(ctx: Context) -> list[RemoteSource]:
    return recorded_in(ctx.store, ctx.home)


def prepare(ctx: Context, name: str, url: str, commit: str, path: str, allow_root: bool | None) -> Pending:
    """Fetch and check a source (new, or an update when the name exists); saves nothing. `allow_root` None keeps the
    grant of an existing source (no grant for a new one)."""
    existing = {r["name"]: r for r in ctx.store.catalog_sources()}.get(name)
    grant = allow_root if allow_root is not None else bool(existing and existing["allow_root"])
    files = fetch(ctx, name, url, commit, path)
    base = _others(ctx, name)
    trial = RemoteSource(name, commit, grant, Path("/nonexistent"), {})
    owners: dict[tuple[str, str], str] = {
        (str(i.method), i.package): c.id for c in base.components.values() for i in c.install
    }
    before, before_stacks = set(base.components), set(base.stacks)
    add_source(base, owners, trial, files)  # raises if the source does not load with the others
    components = [c for cid, c in base.components.items() if cid not in before]
    stacks = sorted(set(base.stacks) - before_stacks)
    pending = Pending(
        name, url, commit, path, grant, files, components, stacks,
        {c.id: needs for c in components if (needs := root_needs(c))},
    )  # fmt: skip
    if existing:
        pending.previous = existing["commit"]
        old = {c.id: c for c in ctx.catalog.components.values() if ctx.catalog.sources.get(c.id, "").startswith(
            f"remote:{name}@")}  # fmt: skip
        new = {c.id: c for c in components}
        pending.change = Change(
            added=sorted(set(new) - set(old)),
            removed=sorted(set(old) - set(new)),
            changed=sorted(cid for cid in set(old) & set(new) if old[cid] != new[cid]),
        )
    return pending


def save(ctx: Context, pending: Pending) -> None:
    """Copy the files into the state folder and record the source with their digests."""
    target = _cache(ctx, pending.name) / pending.commit
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(mode=0o700, parents=True)
    digests = {}
    for file, raw in pending.files:
        path = target / file
        path.write_bytes(raw)
        path.chmod(0o600)
        digests[file] = hashlib.sha256(raw).hexdigest()
    ctx.store.save_catalog_source(pending.name, pending.url, pending.commit, pending.path, pending.allow_root, digests)
    for old in _cache(ctx, pending.name).iterdir():
        if old.is_dir() and old.name not in ("repo.git", pending.commit):
            shutil.rmtree(old)


def remove(ctx: Context, name: str) -> None:
    if name not in {r["name"] for r in ctx.store.catalog_sources()}:
        raise WorkstationError("source_unknown", f"no catalog source named {name!r}")
    ctx.store.forget_catalog_source(name)
    shutil.rmtree(_cache(ctx, name), ignore_errors=True)
