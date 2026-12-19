# 0038. Versioned local API between the GUI and the services

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
The GUI posts to `/api/<action>` with free-form JSON that `web.py` unpacks by hand. 0.4.0 doubles the GUI's needs
(catalog details, profile editing, runs and logs, diagnostics). [0009](0009-no-fastapi-prefer-stdio-ipc.md) preferred
stdio IPC for a separate GUI process; with [0037](0037-gui-stays-a-local-web-application.md) the GUI is a page served
by the same process, so HTTP on loopback remains the transport.

## Decision
- The contract is `POST /api/v1/<action>` with a JSON body. Every action has a strict request model and a response
  model (pydantic, unknown fields rejected), kept in `api.py`, separate from document, domain and database models.
- `api.py` only translates between API models and `Service` calls; `web.py` only handles HTTP, the token and the
  Host check. No business logic in either.
- Errors keep one shape: HTTP 400 with `{"error": code, "message": text}`, the same codes as the CLI; 403 for a
  missing token or wrong Host; 404 for an unknown action.
- `schemas/gui-api-v1.schema.json` is generated from the models; a test and CI check it is in sync. Adding fields or
  actions is compatible; removing or changing one needs `/api/v2`.
- The API cannot apply plans or remove components (see [0039](0039-gui-reviews-and-reports-the-terminal-applies.md)).
- The unversioned `/api/<action>` is removed: its only client is the page shipped with the same version.

## Consequences
The GUI gets typed, documented answers and the tests can check every action's contract. A future native shell or a
second client could use the API without reading `web.py`.
