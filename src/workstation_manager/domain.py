"""Domain types: what the engine reasons about, independent of files, databases and install mechanisms.

Document models (the public profile format) live in `document.py`, database rows in `store.py`; services translate
between them and these types (docs/decisions/0002, 0024). Nothing here does I/O or imports other package modules.
What a profile asks for, after catalog resolution, is `catalog.Selected` (one install method of one component).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# Ownership of an installed package, as recorded in local state.
INSTALLED_BY_US = "installed_by_us"  # Workstation Manager installed it, so it may remove it
PREEXISTING = "preexisting"  # it was there before; never removed by Workstation Manager
# Ownership of a setting (decision 0032): PREEXISTING when it already had the wanted value, otherwise SET_BY_US.
SET_BY_US = "set_by_us"  # Workstation Manager changed it and kept the previous value, so it may restore it

# Install methods outside the supported feature matrix until verified on a VM (docs/decisions/0022, 0034).
EXPERIMENTAL = frozenset({"flatpak", "mise"})


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    severity: str = "error"  # "error" | "warning"
    remedy: str = ""  # how to fix it, for drift findings (decision 0045): a command or short advice


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == "error" for f in findings)


@dataclass(frozen=True)
class PackageState:
    """Observed state of one package on this machine."""

    status: str  # "installed" | "missing" | "partial"
    version: str = ""
    note: str = ""  # something worth a warning, for example pending dpkg triggers


@dataclass(frozen=True)
class Request:
    package: str
    version: str  # candidate to pin; "" when the mechanism cannot pin


@dataclass(frozen=True)
class Change:
    """One package change a mechanism reports it would make, including transitive dependencies."""

    action: str  # "install" | "upgrade" | "remove"
    package: str
    version: str
    method: str


@dataclass(frozen=True)
class Capabilities:
    """What an install mechanism can do; the engine reads these instead of mechanism names (decision 0025)."""

    label: str  # name shown to users, for example "APT"
    exact_simulation: bool  # simulate() lists every package that will change, dependencies included
    version_pinning: bool  # install() installs exactly the planned version
    privileged: bool  # changes run as root (through sudo); package scripts run as root
    package_lists: bool  # relies on local package lists whose age matters (freshness_warning)
    capture: bool  # manual_packages() lists what the user installed explicitly
    version_choice: bool = False  # versions() lists releases; the planner picks the newest within the constraints


@dataclass(frozen=True)
class OwnershipRecord:
    component: str
    method: str
    package: str
    ownership: str  # INSTALLED_BY_US | PREEXISTING
    version: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.method, self.package)


@dataclass(frozen=True)
class Operation:
    """A step of a plan, for one component."""

    action: str  # "install" | "upgrade" | "keep" | "remove"
    method: str
    package: str
    version: str
    component: str
    source: str = "bundled"  # catalog file of a custom component


@dataclass(frozen=True)
class SettingState:
    """Observed value of one setting. `known` is false when it cannot be read yet (its program is not installed)."""

    known: bool
    value: str | None = None  # None: not set


@dataclass(frozen=True)
class SettingChange:
    """A setting a plan changes or adopts. Values are for display: personal and secret ones are masked (0033)."""

    component: str
    module: str
    key: str  # the module's own name for the setting, for example "user.email"
    before: str
    after: str
    sensitivity: str  # "public" | "personal" | "secret"


@dataclass(frozen=True)
class SettingRecord:
    """Ownership of one setting in local state (decision 0032)."""

    module: str
    key: str
    component: str
    ownership: str  # SET_BY_US | PREEXISTING
    value_hash: str  # fingerprint of the value we wrote or adopted, to tell whether someone changed it since
    previous: str | None  # value before we changed it; None: it was not set (or not kept, see previous_known)
    previous_known: bool  # false for secret values, which are never stored
    sensitivity: str  # of the parameter it came from; decides how values are shown


@dataclass(frozen=True)
class OperationResult:
    """What happened to one package during a run, as recorded in the history."""

    component: str
    method: str
    package: str
    action: str  # "adopt" | "install" | "upgrade" | "remove"
    version_before: str
    version_after: str
    outcome: str  # "success" | "failed" | "not_run"


@dataclass(frozen=True)
class Plan:
    profile: str
    recommends: bool
    operations: list[Operation] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)  # includes transitive dependencies
    satisfied: list[Operation] = field(default_factory=list)
    adopt: list[Operation] = field(default_factory=list)  # satisfied, not yet recorded: apply records them
    deferred: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    digest: str = ""
    privileged: list[str] = field(default_factory=list)  # mechanism labels, or "<module label> settings", run as root
    settings: list[SettingChange] = field(default_factory=list)  # settings apply changes, after the packages
    settings_adopt: list[SettingChange] = field(default_factory=list)  # already as wanted, not yet recorded
    prune: bool = False  # made with --prune (decision 0045)
    removals: list[Operation] = field(default_factory=list)  # packages removed, after installs and settings
    restores: list[str] = field(default_factory=list)  # components whose settings are restored as they are pruned

    @property
    def plan_id(self) -> str:
        return self.digest[:12]

    @property
    def blocked(self) -> bool:
        return has_errors(self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "plan_id": self.plan_id, "blocked": self.blocked}
