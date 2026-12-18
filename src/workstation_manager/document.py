"""The public profile format (schema version 1): models, strict parsing and export."""

from __future__ import annotations

import errno
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from .errors import WorkstationError

SCHEMA_VERSION = 1
MAX_BYTES = 256 * 1024
MAX_DEPTH = 20
ID_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$"
CONSTRAINT_PATTERN = r"^(any|(>=|<=|=|>|<)[0-9][A-Za-z0-9.+~-]*(,(>=|<=|=|>|<)[0-9][A-Za-z0-9.+~-]*)*)$"


def _printable(text: str) -> str:
    """Reject control and format characters, which could rewrite what the user sees."""
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") and ch != "\n" for ch in text):
        raise ValueError("control characters are not allowed")
    return text


def _unique[T](items: list[T]) -> list[T]:
    """Reject repeated entries, as the published JSON Schema does (uniqueItems)."""
    if len(items) != len(set(items)):
        raise ValueError("entries must be unique")
    return items


Id = Annotated[str, Field(pattern=ID_PATTERN)]
Constraint = Annotated[str, Field(pattern=CONSTRAINT_PATTERN, max_length=128)]
Text = Annotated[str, AfterValidator(_printable)]
IdList = Annotated[list[Id], AfterValidator(_unique)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Metadata(Model):
    name: Annotated[Text, Field(min_length=1, max_length=80)]
    description: Annotated[Text, Field(max_length=500)] = ""


class Distribution(Model):
    id: Id
    releases: Annotated[list[Annotated[Text, Field(max_length=32)]], Field(min_length=1)]


class Target(Model):
    distributions: Annotated[list[Distribution], Field(min_length=1)]
    architectures: Annotated[list[Literal["amd64", "arm64"]], Field(min_length=1), AfterValidator(_unique)]


class StackRef(Model):
    id: Id
    version: Annotated[int, Field(ge=1)]
    include: IdList = []
    exclude: IdList = []


class ComponentRef(Model):
    id: Id
    version: Constraint = "any"
    method: Literal["apt", "flatpak"] | None = None
    parameters: Annotated[dict[str, str], Field(max_length=0)] = {}


class Preferences(Model):
    install_recommends: bool = False


class ResolvedComponent(Model):
    id: Id
    installed_version: Annotated[Text, Field(max_length=128)]
    depends_on: IdList = []


class Resolution(Model):
    components: Annotated[list[ResolvedComponent], Field(max_length=1000)]


class Profile(Model):
    schema_version: Literal[1]
    kind: Literal["profile"]
    metadata: Metadata
    target: Target
    stacks: Annotated[list[StackRef], Field(max_length=100)] = []
    components: Annotated[list[ComponentRef], Field(max_length=500)] = []
    preferences: Preferences = Preferences()
    resolution: Resolution | None = None

    @model_validator(mode="after")
    def _selection(self) -> Profile:
        if not self.stacks and not self.components:
            raise ValueError("select at least one stack or component")
        for label, ids in (("stack", [s.id for s in self.stacks]), ("component", [c.id for c in self.components])):
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate {label} id")
        return self


def _check_yaml_events(text: str) -> None:
    depth = documents = 0
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise WorkstationError("parse_error", "anchors and aliases are not allowed")
        if getattr(event, "tag", None):
            raise WorkstationError("parse_error", "explicit tags are not allowed")
        if isinstance(event, yaml.DocumentStartEvent):
            documents += 1
        if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
            depth += 1
        elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
            depth -= 1
        if depth > MAX_DEPTH:
            raise WorkstationError("limit_exceeded", "document is nested too deeply")
    if documents > 1:
        raise WorkstationError("parse_error", "only one document is allowed")


def _unique_pairs(pairs: list[tuple[Any, Any]]) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WorkstationError("parse_error", f"duplicate key: {key!r}")
        result[key] = value
    return result


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    pairs = [(loader.construct_object(k, deep=True), loader.construct_object(v, deep=True)) for k, v in node.value]
    try:
        return _unique_pairs(pairs)
    except TypeError as exc:
        raise WorkstationError("parse_error", "mapping keys must be scalars") from exc


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def load_data(raw: bytes, fmt: str = "yaml") -> Any:
    """Parse untrusted YAML or JSON into plain data."""
    if len(raw) > MAX_BYTES:
        raise WorkstationError("limit_exceeded", f"file is larger than {MAX_BYTES} bytes")
    try:
        text = raw.decode("utf-8")
        if fmt == "json":
            return json.loads(text, object_pairs_hook=_unique_pairs)
        _check_yaml_events(text)
        return yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
    except (UnicodeDecodeError, ValueError, yaml.YAMLError, RecursionError) as exc:
        raise WorkstationError("parse_error", str(exc)) from exc


def parse_profile(raw: bytes, fmt: str = "yaml") -> Profile:
    data = load_data(raw, fmt)
    if not isinstance(data, dict):
        raise WorkstationError("schema_invalid", "the document must be a mapping")
    version = data.get("schema_version")
    if type(version) is not int:
        raise WorkstationError("schema_invalid", "schema_version must be an integer")
    if version != SCHEMA_VERSION:
        hint = "upgrade Workstation Manager" if version > SCHEMA_VERSION else "no migration exists"
        raise WorkstationError("unsupported_schema_version", f"schema version {version}: {hint}")
    try:
        return Profile.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'document'}: {e['msg']}" for e in exc.errors()[:10])
        raise WorkstationError("schema_invalid", details) from exc


def format_of(path: Path) -> str:
    return "json" if path.suffix.lower() == ".json" else "yaml"


def read_profile(path: Path) -> Profile:
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise WorkstationError("parse_error", f"cannot read {path}: {exc}") from exc
    return parse_profile(raw, format_of(path))


def dump_profile(profile: Profile, fmt: str = "yaml") -> str:
    """Serialize only the fields the format defines, in declaration order."""
    data = profile.model_dump(mode="json", exclude_defaults=True, exclude_none=True)
    if fmt == "json":
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


_SENSITIVE = {
    "email address": r"[\w.+-]+@[\w-]+\.\w+",
    "private key": r"BEGIN [A-Z ]*PRIVATE KEY",
    "access token": r"\b(gh[pousr]_|github_pat_|sk-|xox[abprs]-|AKIA)[A-Za-z0-9_-]{8,}",
    "password or secret": r"(?i)\b(password|passwd|secret|token|api[_-]?key)\b\s*[:=]",
    "credentials in URL": r"://[^/\s:]+:[^/\s@]+@",
    "home directory path": r"/home/[^/\s]+",
    "long opaque string": r"\b[A-Za-z0-9+/_-]{32,}\b",
}


def sensitive_findings(profile: Profile) -> list[str]:
    """Heuristic scan of the free-text fields. It cannot prove that nothing is sensitive."""
    text = f"{profile.metadata.name}\n{profile.metadata.description}"
    return [label for label, pattern in _SENSITIVE.items() if re.search(pattern, text)]


# os.link fails with these on file systems without hard links (vfat, exFAT, some FUSE mounts).
_NO_HARD_LINKS = {errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK, errno.EXDEV}


def _publish(temp: str, path: Path, force: bool) -> None:
    """Move the finished temporary file into place without ever exposing a partial file."""
    if force:
        os.replace(temp, path)
        return
    try:
        os.link(temp, path)  # fails atomically if the target exists
    except OSError as exc:
        if exc.errno not in _NO_HARD_LINKS:
            raise
        # No hard links: reserve the name exclusively (fails if it exists), then replace it atomically.
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        os.replace(temp, path)


def _sync_directory(directory: Path) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass  # some file systems cannot sync directories; the data itself was synced
    finally:
        os.close(fd)


def write_profile(profile: Profile, path: Path, force: bool = False) -> None:
    fmt = format_of(path)
    content = dump_profile(profile, fmt)
    parse_profile(content.encode(), fmt)  # never publish a file we could not import
    try:
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".ws-export-")  # mode 0600
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            _publish(temp, path, force)
            _sync_directory(path.parent)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    except FileExistsError as exc:
        raise WorkstationError("file_exists", f"{path} exists; use --force to overwrite") from exc
    except OSError as exc:
        raise WorkstationError("export_failed", str(exc)) from exc
