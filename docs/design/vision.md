# Vision

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise (Phase 0)

Workstation Manager is an open-source, declarative Linux workstation provisioner. A user describes the workstation they want; the tool inspects the machine, shows the difference, and applies only what the user approves.

**Portability is a core capability.** A profile is a versioned, documented file that can be exported, inspected, validated, imported and reproduced on another machine.

## Principles
1. Plan before change. Importing never changes the system.
2. A profile is data, never code.
3. Detected does not mean managed.
4. Report honestly: no silent partial results, no rollback promises.
5. Smallest useful foundation first.

## "Reproduce" means
The same selected components, satisfying the same constraints, from the target machine's configured APT sources. It does **not** mean a bit-identical system: package versions and transitive dependencies can differ between machines and over time. The file may record the source versions, and the import preview reports differences.

## Non-goals
Windows and macOS; cloud or fleet management; profile sync; personal-data backup or migration; replacing package managers; a marketplace.

## Analysis of the master prompt

**Strengths:** desired-state planning, one core behind all interfaces, ownership states, distrust of catalog content, phased delivery.

| Weakness or risk | Proposed response |
|---|---|
| Component and Recipe overlap | Install methods live inside the component for now ([0004](../decisions/0004-no-separate-recipe-entity.md)) |
| FastAPI + Tauri + Python sidecar adds a local network surface | Defer to the 0.4.0 UI decision; prefer stdio IPC ([0009](../decisions/0009-no-fastapi-prefer-stdio-ipc.md)) |
| Version selection is implied to be free; APT offers what its sources offer | Constraints filter candidates; no downgrades in MVP ([0006](../decisions/0006-constraints-on-upstream-versions.md)) |
| Seven-package starter catalog limits the value of portability | Owner decision: extend the APT-only catalog (0.1.0 catalog: 52 components) |
| `workstation sync` has no defined meaning, and cloud sync is a non-goal | Drop the command |
| Missing concepts: portable document, resolution snapshot, plan digest, drift report | Added in the [domain model](domain-model.md) |
| APT maintainer scripts run as root | Trust boundary stated in the [security model](security-model.md) |
