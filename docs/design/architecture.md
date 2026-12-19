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
| services | Use cases shared by the CLI and the GUI | Contain UI code |

Three model sets stay separate: **document models** (public format, versioned), **domain models**, and **database rows**. A database change must not change the file format.

## As built (0.4.0)
Current mapping of the target shape to modules:

| Target module | Location |
|---|---|
| domain | `domain.py`: frozen dataclasses (finding, package state, request, change, ownership record, operation, operation result, setting state, setting change, setting record, plan) and ownership constants; no I/O. What a profile asks for after resolution is `catalog.Selected` |
| portability | `document.py` (format v2 with parameters, strict parsing, export); `migrations.py` (in-memory profile migrations, decision 0027) |
| catalog | `catalog.py` (formats 1–3, provenance, parameter declarations, loading, validation, dependency order, resolution; decisions 0028, 0031); `configuration.py` (modules, the parameters they accept, value formats) |
| engine | `services/`: one module per use case (`profiles`, `planning`, `execution`, `inspection`, `drift`, `diagnostics`, `settings`, `runs`) sharing a `Context`; each use case observes the system once through `inspection.Snapshot` |
| adapters | `adapters/apt.py`, `adapters/flatpak.py` and `adapters/mise.py` (experimental), contract in `adapters/__init__.py`. Configuration modules: contract in `modules/__init__.py` (decision 0032); the engine reaches them through `Context.modules` |
| platform | `system.py` (process runner, platform detection, Debian versions) |
| persistence | `store.py` (SQLite, versioned with `PRAGMA user_version` and migrated with a backup, decision 0026; stores profiles as documents of the format they were saved in, migrated on read; history with per-operation rows; settings ownership with value fingerprints, migration 2; the log file of each run, migration 3) |
| services / interfaces | `service.py` (thin façade with the methods the CLI, the API and tests use), `cli.py`; GUI: `api.py` (versioned API models and dispatch, decision 0038), `web.py` (HTTP transport), `data/gui/` (page as plain ES modules, decision 0037) |

Python >= 3.13; runtime dependencies pydantic and PyYAML. Domain types and use-case modules follow decision 0024;
the store keeps database rows and services map them to domain records (decision 0002). Departures from the originally
proposed stack are recorded in [decisions](../decisions/README.md) (0013, 0014).
