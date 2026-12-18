# 0024. Typed domain layer and one module per use case

- Status: Accepted (owner approved the 0.2.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
`service.py` holds every use case in one class and passes untyped dicts (ownership rows, preview rows). The architecture document describes a domain layer that does not exist. Configuration modules (0.3.0) and more adapters would make this worse.

## Decision
Add `domain.py` with frozen dataclasses for the engine's concepts: desired item, observed state, ownership record, operation, plan, operation result, finding. Move use cases into `services/` (`planning`, `execution`, `inspection`, `drift`, `diagnostics`). Keep `Service` as a thin façade with the same methods, so the CLI and web interface do not change. Pydantic stays for documents and catalog files only. Each use case inspects the system once and passes that snapshot around.

## Consequences
More files, clearer boundaries. Behaviour must not change: the existing tests are the safety net. Removes the repeated subprocess calls found in the audit (B15).
