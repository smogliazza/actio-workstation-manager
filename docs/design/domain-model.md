# Domain model

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise

| Concept | Definition | Key fields / relations |
|---|---|---|
| Component | Manageable unit, defined by the catalog | id, platforms, install methods, dependencies, conflicts, parameters |
| Recipe | Install/verify/remove description | Part of an install method in the MVP |
| Stack | Reusable component bundle | id, version, required / recommended / optional members |
| Profile | The user's intent | stacks, components, constraints, preferences, target |
| Dependency | Catalog relationship | required or optional; conflicts; cycles are errors |
| Adapter | One installation mechanism | `inspect`, `resolve`, `simulate`, `execute` |
| Desired state | Profile resolved against the catalog | Derived, never hand-edited |
| Actual state | Result of inspecting the machine | Per component: presence, version |
| Operation | One typed planned action | kind, adapter, package, version |
| Execution plan | Ordered operations | profile, catalog and state digests; plan digest |
| Execution result | Outcome per operation | success, failed, skipped |
| Profile document | Portable file | Versioned; see [portability spec](../specs/portability.md) |
| Resolution snapshot | What the source machine had resolved | Informational only |
| Drift report | Desired versus actual | Read-only findings |

## State: two independent axes
A single status list mixes different questions, so record them separately.

- **Presence:** installed, missing, partial, failed
- **Ownership:** installed_by_us, preexisting (adopted into management), unmanaged

`failed` and `partial` come from execution history and dpkg inspection. Removing a component from a profile never uninstalls it.

## Adapter contract
```
inspect(packages) -> list[PackageState]              # unprivileged
resolve(package, constraint) -> Candidate | Unavailable
simulate(operations) -> Simulation                   # includes transitive changes
execute(plan) -> list[OperationResult]               # only privileged method
```
Inputs are typed objects. No method accepts a command string.
