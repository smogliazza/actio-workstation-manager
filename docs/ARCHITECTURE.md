# Architecture

Status: implemented in 0.1.0 unless CURRENT_STATUS.md says otherwise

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

## As built
`src/workstation_manager/`: `document.py` (format), `catalog.py` (loading and resolution), `service.py`
(planning, execution, capture, drift), `system.py` (processes, platform, versions), `store.py` (SQLite),
`adapters/`, `cli.py`, `web.py`, `data/` (catalog and page). Python >= 3.13; runtime dependencies pydantic and PyYAML.
See INITIAL_DECISIONS.md for departures from the proposed stack.
