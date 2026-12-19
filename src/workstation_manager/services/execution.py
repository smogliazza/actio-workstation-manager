"""Changing the system: apply an approved plan, remove a component Workstation Manager installed."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from typing import IO

from ..catalog import ordered, resolve
from ..domain import INSTALLED_BY_US, PREEXISTING, Change, OperationResult, Plan, Request
from ..errors import EXIT_BLOCKED, EXIT_EXECUTION, WorkstationError
from ..store import now
from . import settings
from .context import Context
from .inspection import Snapshot, ownership
from .planning import load_plan
from .profiles import get_profile


@contextmanager
def locked(ctx: Context) -> Iterator[None]:
    with (ctx.home / "lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise WorkstationError("busy", "another run is in progress", EXIT_BLOCKED) from exc
        yield


def busy(ctx: Context) -> bool:
    """Whether a run holds the lock now. A run recorded as "running" while nothing holds it was interrupted."""
    path = ctx.home / "lock"
    if not path.exists():
        return False
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
        return False


@contextmanager
def logfile(ctx: Context, action: str, run: int) -> Iterator[IO[str]]:
    logs = ctx.home / "logs"
    logs.mkdir(mode=0o700, exist_ok=True)
    path = logs / f"{now().replace(':', '')}-{action}-{run}.log"
    with path.open("a", encoding="utf-8") as handle:
        path.chmod(0o600)
        ctx.store.set_run_log(run, path.name)
        yield handle


def _record(ctx: Context, run: int, result: OperationResult) -> None:
    ctx.store.record_operation(
        run,
        result.component,
        result.method,
        result.package,
        result.action,
        result.version_before,
        result.version_after,
        result.outcome,
    )


def apply(ctx: Context, plan_id: str) -> Plan:
    """Execute a plan the caller has already shown to the user and had approved."""
    with locked(ctx):
        snap = Snapshot(ctx)
        plan = load_plan(ctx, plan_id, snap)
        _refuse_untrusted_root(ctx, plan)
        run = ctx.store.start_run("apply", plan_id)
        try:
            _apply(ctx, plan, run, snap)
        except BaseException:
            ctx.store.finish_run(run, "failed")
            raise
        ctx.store.finish_run(run, "success")
    return plan


def _refuse_untrusted_root(ctx: Context, plan: Plan) -> None:
    """Second barrier after planning (decision 0041): nothing from a source without the root grant runs as root."""
    untrusted = {
        o.component
        for o in plan.operations
        if o.component in ctx.catalog.user_only and ctx.adapters[o.method].capabilities.privileged
    }
    untrusted |= {
        s.component for s in plan.settings if s.component in ctx.catalog.user_only and ctx.modules[s.module].privileged
    }
    if untrusted:
        raise WorkstationError(
            "catalog_not_trusted_for_root",
            f"{', '.join(sorted(untrusted))} would run as root, but their catalog source was added without "
            "--allow-root; nothing was changed",
            EXIT_BLOCKED,
        )


def _apply(ctx: Context, plan: Plan, run: int, snap: Snapshot) -> None:
    adopt = {(o.method, o.package) for o in plan.adopt}
    for op in plan.satisfied:
        ctx.store.record(op.component, op.method, op.package, PREEXISTING, op.version)
        if (op.method, op.package) in adopt:
            _record(
                ctx,
                run,
                OperationResult(op.component, op.method, op.package, "adopt", op.version, op.version, "success"),
            )
    pending = list(plan.operations)
    with logfile(ctx, "apply", run) as log:
        for method, adapter in ctx.adapters.items():
            ops = [o for o in pending if o.method == method]
            if not ops:
                continue
            # The plan was just rebuilt and rechecked under the lock: its observations are the state before.
            before = {o.package: snap.state(method, o.package) for o in ops}
            code = adapter.install([Request(o.package, o.version) for o in ops], plan.recommends, log)
            after = snap.refresh(method, [o.package for o in ops])
            for op in ops:
                pending.remove(op)
                state = after[op.package]
                installed = state.status == "installed"
                if installed:
                    owner = INSTALLED_BY_US if op.action == "install" else PREEXISTING
                    ctx.store.record(op.component, method, op.package, owner, state.version)
                outcome = "success" if installed else "failed"
                result = OperationResult(
                    op.component, method, op.package, op.action, before[op.package].version, state.version, outcome
                )
                _record(ctx, run, result)
            failed = [o.package for o in ops if after[o.package].status != "installed"]
            if code != 0 or failed:
                for op in pending:  # later install methods never ran
                    _record(
                        ctx, run, OperationResult(op.component, op.method, op.package, op.action, "", "", "not_run")
                    )
                audit = ctx.runner.run(["dpkg", "--audit"]).out.strip()
                raise WorkstationError(
                    "execution_failed",
                    f"{method} exited with {code}; not installed: {', '.join(failed) or 'none'}. "
                    f"Nothing was rolled back. Log: {log.name}" + (f"\n{audit}" if audit else ""),
                    EXIT_EXECUTION,
                )
        if plan.settings or plan.settings_adopt:
            # Settings come after the packages that provide them. The plan was rebuilt under the lock, so the
            # profile is the one it was made from (otherwise its digest would differ).
            selection = resolve(get_profile(ctx, plan.profile), ctx.catalog, ctx.platform)
            wanted, _ = settings.desired(ctx, selection)
            settings.apply(ctx, wanted, plan.settings, plan.settings_adopt, run, log)


def removal(ctx: Context, component: str) -> list[Change]:
    """Package changes removing a component would make; refuses anything Workstation Manager did not install.

    A component whose package was preexisting but whose settings Workstation Manager changed can still be
    "removed": its settings are restored and the package stays (an empty list).
    """
    owned = ownership(ctx.store)
    record = next((r for r in owned.values() if r.component == component), None)
    if record is None or record.ownership != INSTALLED_BY_US:
        if settings.restorations(ctx, component):
            return []
        raise WorkstationError("not_removable", f"{component} was not installed by Workstation Manager")
    dependents = [
        r.component
        for r in owned.values()
        if r.component != component
        and r.component in ctx.catalog.components
        and component in ordered(ctx.catalog, {r.component})
    ]
    if dependents:
        raise WorkstationError("not_removable", f"required by {', '.join(dependents)}", EXIT_BLOCKED)
    changes = ctx.adapters[record.method].simulate_remove(record.package)
    if extra := [c.package for c in changes if c.package != record.package]:
        raise WorkstationError("not_removable", f"would also change: {', '.join(extra)}", EXIT_BLOCKED)
    return changes


def remove(ctx: Context, component: str) -> list[str]:
    """Restore the component's settings, then remove its package if Workstation Manager installed it.

    Returns warnings about settings that were left alone because someone changed them since.
    """
    with locked(ctx):
        changes = removal(ctx, component)
        restoring = settings.restorations(ctx, component)
        if not changes and not restoring:
            raise WorkstationError("not_removable", f"{component} is not installed")
        run = ctx.store.start_run("remove", component)
        try:
            with logfile(ctx, "remove", run) as log:
                warnings = settings.restore(ctx, component, run, log)
                if changes:
                    _remove_package(ctx, component, run, log)
        except BaseException:
            ctx.store.finish_run(run, "failed")
            raise
        ctx.store.finish_run(run, "success")
        return warnings


def _remove_package(ctx: Context, component: str, run: int, log: IO[str]) -> None:
    record = next(r for r in ownership(ctx.store).values() if r.component == component)
    adapter, method, package = ctx.adapters[record.method], record.method, record.package
    outcome, after = "failed", record.version
    try:
        code = adapter.remove(package, log)
        state = adapter.inspect([package])[package]
        after = state.version if state.status != "missing" else ""
        if code == 0 and state.status == "missing":
            outcome = "success"
            ctx.store.forget(method, package)
    finally:
        _record(ctx, run, OperationResult(component, method, package, "remove", record.version, after, outcome))
    if outcome != "success":
        raise WorkstationError("execution_failed", f"could not remove {component}", EXIT_EXECUTION)
