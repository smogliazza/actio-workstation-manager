"""Settings: plan, apply, restore and compare the configuration a profile asks for (docs/decisions/0031–0033).

Values come from the saved profile and go only to modules; plans, history and logs get masked values (`shown`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import IO

from ..catalog import Selection
from ..domain import PREEXISTING, SET_BY_US, Finding, SettingChange, SettingRecord, SettingState
from ..errors import EXIT_EXECUTION, WorkstationError
from ..modules import UNKNOWN, fingerprint, shown
from .context import Context


@dataclass(frozen=True)
class Desired:
    """One setting a profile asks for, with its real value. Never shown as is."""

    component: str
    module: str
    key: str
    value: str
    sensitivity: str


def desired(ctx: Context, selection: Selection) -> tuple[list[Desired], list[Finding]]:
    """Settings the selection asks for; a module this build does not have is reported, not guessed."""
    wanted: list[Desired] = []
    findings: list[Finding] = []
    for item in selection.items:
        configuration = item.component.configuration
        if not item.parameters or configuration is None:
            continue
        module = ctx.modules.get(configuration.module)
        if module is None:
            findings.append(
                Finding(
                    "configuration_unavailable",
                    f"{item.component.id}: this version cannot apply {configuration.module} settings yet; "
                    "they are skipped",
                    "warning",
                )
            )
            continue
        for name, value in item.parameters.items():
            spec = configuration.parameter(name)
            sensitivity = spec.sensitivity if spec else "secret"
            for key, setting in module.settings(item.component, name, value):
                wanted.append(Desired(item.component.id, module.name, key, setting, sensitivity))
    return wanted, findings


def records(ctx: Context) -> dict[tuple[str, str], SettingRecord]:
    return {
        (r[0], r[1]): SettingRecord(r[0], r[1], r[2], r[3], r[4], r[5], bool(r[6]), r[7]) for r in ctx.store.settings()
    }


def observe(ctx: Context, wanted: list[Desired]) -> dict[tuple[str, str], SettingState]:
    """Current values, one read per module."""
    states: dict[tuple[str, str], SettingState] = {}
    for name in sorted({d.module for d in wanted}):
        keys = [d.key for d in wanted if d.module == name]
        for key, state in ctx.modules[name].read(keys).items():
            states[name, key] = state
    return states


def _change(d: Desired, state: SettingState) -> SettingChange:
    before = shown(state.value, d.sensitivity) if state.known else UNKNOWN
    return SettingChange(d.component, d.module, d.key, before, shown(d.value, d.sensitivity), d.sensitivity)


def plan(
    ctx: Context, wanted: list[Desired], installing: set[str]
) -> tuple[list[SettingChange], list[SettingChange], list[str], list[dict[str, str]]]:
    """Changes, adoptions, deferred notes and the fingerprints that go into the plan digest.

    A setting that cannot be read yet is planned as a change only if its component is installed by this plan;
    apply reads it again after the install. Otherwise it is deferred.
    """
    states = observe(ctx, wanted)
    owned = records(ctx)
    changes: list[SettingChange] = []
    adopt: list[SettingChange] = []
    deferred: list[str] = []
    digest: list[dict[str, str]] = []
    for d in wanted:
        state = states.get((d.module, d.key), SettingState(False))
        if not state.known and d.component not in installing:
            deferred.append(f"{d.component}: {d.key} cannot be read; install {d.component} first")
            continue
        before = fingerprint(state.value) if state.known else "unknown"
        digest.append({"module": d.module, "key": d.key, "before": before, "after": fingerprint(d.value)})
        if state.known and state.value == d.value:
            if (d.module, d.key) not in owned:
                adopt.append(_change(d, state))
            continue
        changes.append(_change(d, state))
    return changes, adopt, deferred, digest


def _record(ctx: Context, run: int, change: SettingChange, action: str, before: str, after: str, outcome: str) -> None:
    ctx.store.record_operation(run, change.component, change.module, change.key, action, before, after, outcome)


def apply(
    ctx: Context,
    wanted: list[Desired],
    changes: list[SettingChange],
    adopt: list[SettingChange],
    run: int,
    log: IO[str],
) -> None:
    """Make the planned changes, after the packages. Stops at the first failure; nothing is rolled back."""
    values = {(d.module, d.key): d for d in wanted}
    for change in adopt:
        d = values[change.module, change.key]
        ctx.store.record_setting(
            d.module, d.key, d.component, PREEXISTING, fingerprint(d.value), None, False, d.sensitivity
        )
        _record(ctx, run, change, "adopt", change.before, change.after, "success")
    for index, change in enumerate(changes):
        d = values[change.module, change.key]
        module = ctx.modules[d.module]
        state = module.read([d.key])[d.key]
        before = shown(state.value, d.sensitivity) if state.known else UNKNOWN
        if state.known and state.value == d.value:
            ctx.store.record_setting(
                d.module, d.key, d.component, PREEXISTING, fingerprint(d.value), None, False, d.sensitivity
            )
            _record(ctx, run, change, "adopt", before, change.after, "success")
            continue
        log.write(f"configure {d.module} {d.key}: {before} -> {change.after}\n")
        log.flush()
        code, message = module.write(d.key, d.value) if state.known else (1, "cannot be read")
        after = module.read([d.key])[d.key]
        if code == 0 and after.known and after.value == d.value:
            keep = d.sensitivity != "secret"  # secret values are never stored (decision 0033)
            previous = state.value if keep else None
            ctx.store.record_setting(
                d.module, d.key, d.component, SET_BY_US, fingerprint(d.value), previous, keep, d.sensitivity
            )
            _record(ctx, run, change, "configure", before, change.after, "success")
            continue
        log.write(f"  failed: {message}\n")
        log.flush()
        _record(ctx, run, change, "configure", before, change.after, "failed")
        for later in changes[index + 1 :]:
            _record(ctx, run, later, "configure", later.before, later.after, "not_run")
        raise WorkstationError(
            "execution_failed",
            f"could not set {d.key} ({d.module}): {message}. Nothing was rolled back. Log: {log.name}",
            EXIT_EXECUTION,
        )


def restorations(ctx: Context, component: str) -> list[tuple[SettingRecord, str]]:
    """Settings `remove` would put back for a component (only those Workstation Manager changed), with a note."""
    result = []
    for record in records(ctx).values():
        if record.component != component or record.ownership != SET_BY_US:
            continue
        if not record.previous_known:
            note = "will be unset; its previous value was secret and was not kept"
        elif record.previous is None:
            note = "will be unset, as before"
        else:
            note = f"will be set back to {shown(record.previous, record.sensitivity)}"
        result.append((record, note))
    return result


def restore(ctx: Context, component: str, run: int, log: IO[str]) -> list[str]:
    """Put back what Workstation Manager changed for a component; returns warnings for settings left alone."""
    warnings: list[str] = []
    for record, _ in restorations(ctx, component):
        module, sensitivity = ctx.modules.get(record.module), record.sensitivity
        change = SettingChange(component, record.module, record.key, "", "", sensitivity)
        if module is None:
            warnings.append(f"{record.key}: this version cannot change {record.module} settings; left as is")
            continue
        state = module.read([record.key])[record.key]
        current = shown(state.value, sensitivity) if state.known else UNKNOWN
        target = record.previous if record.previous_known else None
        if not state.known or fingerprint(state.value) != record.value_hash:
            warnings.append(f"{record.key} was changed since Workstation Manager set it; left as is")
            ctx.store.forget_setting(record.module, record.key)
            _record(ctx, run, change, "restore", current, current, "skipped")
            continue
        log.write(f"restore {record.module} {record.key}: {current} -> {shown(target, sensitivity)}\n")
        log.flush()
        code, message = module.write(record.key, target)
        after = module.read([record.key])[record.key]
        if code != 0 or not after.known or after.value != target:
            log.write(f"  failed: {message}\n")
            log.flush()
            _record(ctx, run, change, "restore", current, shown(target, sensitivity), "failed")
            raise WorkstationError(
                "execution_failed", f"could not restore {record.key}: {message}. Log: {log.name}", EXIT_EXECUTION
            )
        ctx.store.forget_setting(record.module, record.key)
        _record(ctx, run, change, "restore", current, shown(target, sensitivity), "success")
    for record in records(ctx).values():  # preexisting settings were never changed: only forget them
        if record.component == component and record.ownership == PREEXISTING:
            ctx.store.forget_setting(record.module, record.key)
    return warnings


def drift(ctx: Context, selection: Selection) -> list[Finding]:
    """Read-only comparison of settings with the profile. Messages never contain values."""
    wanted, _ = desired(ctx, selection)
    states = observe(ctx, wanted)
    findings = [
        Finding("setting_mismatch", f"{d.component}: {d.key} differs from the profile")
        for d in wanted
        if (state := states.get((d.module, d.key))) is not None and state.known and state.value != d.value
    ]
    keys = {(d.module, d.key) for d in wanted}
    for record in records(ctx).values():
        if (record.module, record.key) not in keys and record.ownership == SET_BY_US:
            findings.append(
                Finding("no_longer_requested", f"{record.component}: {record.key} was set by us", "warning")
            )
    return findings
