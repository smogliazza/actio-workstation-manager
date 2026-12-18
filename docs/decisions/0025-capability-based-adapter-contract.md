# 0025. Capability-based adapter contract with shared contract tests

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
The `Adapter` protocol forces every mechanism to implement every method. Flatpak fakes `simulate` and returns an empty version from `candidate`, and the planner special-cases it. mise and Docker would add more special cases.

## Decision
Each adapter declares its capabilities: exact or approximate simulation, version pinning, capture source, package-list freshness, install scope. The planner reads capabilities instead of adapter names; when simulation is approximate, the plan says that transitive changes are unknown. One contract test suite runs against every adapter with outputs recorded on a real system (Ubuntu 26.04 VM).

## Consequences
New adapters only implement what they can do and get tested the same way. The plan becomes more honest for Flatpak.
