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

## As built (0.2.0 in progress)
Current mapping of the target shape to modules:

| Target module | Location |
|---|---|
| domain | `domain.py`: frozen dataclasses (finding, package state, request, change, ownership record, operation, operation result, plan) and ownership constants; no I/O. What a profile asks for after resolution is `catalog.Selected` |
| portability | `document.py` (format v1, strict parsing, export); `migrations.py` (in-memory profile migrations, decision 0027) |
| catalog | `catalog.py` (formats 1 and 2, provenance, loading, validation, dependency order, resolution; decision 0028) |
| engine | `services/`: one module per use case (`profiles`, `planning`, `execution`, `inspection`, `drift`, `diagnostics`) sharing a `Context`; each use case observes the system once through `inspection.Snapshot` |
| adapters | `adapters/apt.py`, `adapters/flatpak.py` (experimental), contract in `adapters/__init__.py` |
| platform | `system.py` (process runner, platform detection, Debian versions) |
| persistence | `store.py` (SQLite, versioned with `PRAGMA user_version` and migrated with a backup, decision 0026; stores profiles as format-v1 documents; history with per-operation rows) |
| services / interfaces | `service.py` (thin façade with the methods the CLI, web page and tests use), `cli.py`, `web.py`, `data/` (catalog and page) |

Python >= 3.13; runtime dependencies pydantic and PyYAML. Domain types and use-case modules follow decision 0024;
the store keeps database rows and services map them to domain records (decision 0002). Departures from the originally
proposed stack are recorded in [decisions](../decisions/README.md) (0013, 0014).
