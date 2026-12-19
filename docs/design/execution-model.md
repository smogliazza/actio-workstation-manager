# Execution model

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise

`load → validate → resolve → inspect → compare → simulate → plan → approve → recheck → execute → verify → record → report`

## Planning
- The plan lists requested packages **and** every transitive change from `apt-get --simulate`.
- Installing never removes or downgrades: a simulation that would do either blocks the plan.
- `plan --prune` (0.6.0, decision 0045) adds removals of components Workstation Manager installed that the profile
  no longer asks for, and restores the settings it changed for them (also for components whose package was
  preexisting). Each removal follows the rules of `remove`; packages removed in the same plan may depend on each other.
  Removals are part of the digest and run after installs and settings, dependents first. Without `--prune` such
  components are reported as `prunable` (warning).
- An installed version that fails a constraint is upgraded only if the candidate satisfies it; the upgrade is shown explicitly. Otherwise `version_unavailable`.
- Installed and satisfying: no operation (idempotency).
- Simulation takes no locks, and as non-root may not see all APT configuration, so it is rechecked before execution.
- Package lists are not refreshed implicitly. Refreshing is a separate, confirmed step followed by a new plan.

## Approval and execution
- The user approves a specific plan digest.
- Before executing, re-inspect and re-simulate. Any difference aborts with `plan_stale`. A plan made with a
  different catalog (changed file or different `--catalog` options) aborts earlier with `catalog_changed`.
- Components that are already installed but not yet recorded are listed in the plan as adopted; `apply` records
  them as preexisting (never removed). `apply` asks for confirmation whenever the plan changes or records anything
  (before 0.6.0 a plan with only setting changes did not ask).
- Operations pin the planned `package=version`.
- `apt-get install --no-remove` as an argument list, never a shell string. `--no-install-recommends` unless the profile says otherwise.
- One lock prevents concurrent runs.

## Settings (0.3.0)
- Parameters become settings through their module (for example `aliases: {st: status}` → `alias.st`). The plan lists
  each change with its current and new value, masked when personal or secret; values already as wanted are adopted
  (recorded as preexisting, never restored).
- Settings are applied after the packages, so a setting of a program the same plan installs is read again after the
  install (shown as "(read after install)"). One that cannot be read and is not being installed is deferred.
- The plan digest includes fingerprints of each setting's current and new value: a setting changed after planning
  makes the plan stale.
- Before changing a setting, its previous value is recorded (not for secret ones). `remove` restores it only if the
  setting still holds the value Workstation Manager wrote; otherwise it is left alone and reported. A component
  whose package was preexisting can still be "removed" to restore its settings; the package stays.
- A module never writes values to logs; the engine logs masked values, because logs reach diagnostic reports.

## Failure
- Stop at the first failed transaction.
- Re-inspect and record what actually changed; run `dpkg --audit` to detect partial configuration.
- Every run is recorded in the history when it starts (`running`), with one row per operation (action, versions
  before and after, outcome), and is marked `success` or `failed` at the end. A run left `running` was interrupted.
- No automatic rollback. Print the failing command, log location and state.
- Ownership is recorded from the pre-execution inspection, so preexisting packages are never claimed.

## Errors and exit codes
Errors carry a stable code, message and context; `--json` emits them. Exit: 0 ok, 1 execution failed, 2 invalid input, 3 blocked plan.

## Deferred and removal
A component whose mechanism is not ready (Flatpak or its remote missing) is listed as deferred; the rest of the plan applies.
`remove` works only for components installed by Workstation Manager (or whose settings it changed), refuses if anything else would change, and keeps configuration files.
