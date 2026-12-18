# Architecture

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise

## Shape
A modular monolith in Python. Dependencies point inward.

```
cli  ──►  services  ──►  domain
              │
              ├── portability   (file format ⇄ domain)
              ├── catalog       (load, validate, resolve)
              ├── engine        (compare, plan, execute)
              ├── adapters.apt  (only package-manager-aware code)
              ├── platform      (OS and architecture detection)
              └── persistence   (SQLite ⇄ domain)
```

| Module | Responsibility | Must not |
|---|---|---|
| domain | Types and invariants | Do I/O |
| portability | Parse, version-gate, validate, migrate, export | Touch the system or persistence rows |
| catalog | Load trusted definitions, resolve dependencies | Run commands |
| engine | Compare desired and actual, build and run plans | Know APT syntax |
| adapters | Inspect, plan and execute for one mechanism | Accept raw command strings |
| persistence | Saved profiles, managed state, history | Define the file format |
| services | Use cases shared by CLI and later GUI | Contain UI code |

Three model sets stay separate: **document models** (public format, versioned), **domain models**, and **database rows**. A database change must not change the file format.

## As built (0.1.0)
The target shape above is not yet reflected one-to-one in modules. Current mapping:

| Target module | 0.1.0 location |
|---|---|
| domain | No separate layer: catalog models (`catalog.py`) and dataclasses in `service.py` / `adapters/__init__.py` act as domain types; ownership rows are plain dicts |
| portability | `document.py` (format v1, strict parsing, export) |
| catalog | `catalog.py` (loading, validation, dependency order, resolution) |
| engine | `service.py` (planning, execution, capture, drift, doctor, all in one class) |
| adapters | `adapters/apt.py`, `adapters/flatpak.py` (experimental), contract in `adapters/__init__.py` |
| platform | `system.py` (process runner, platform detection, Debian versions) |
| persistence | `store.py` (SQLite, versioned with `PRAGMA user_version` and migrated with a backup, decision 0026; stores profiles as format-v1 documents; history with per-operation rows) |
| services / interfaces | `service.py`, `cli.py`, `web.py`, `data/` (catalog and page) |

Python >= 3.13; runtime dependencies pydantic and PyYAML. Splitting `service.py` and introducing typed domain objects
is planned for 0.2.0 ([implementation plan](../project/implementation-plan.md)). Departures from the originally
proposed stack are recorded in [decisions](../decisions/README.md) (0013, 0014).
