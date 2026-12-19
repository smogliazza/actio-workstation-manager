# Local GUI API, version 1

Decision [0038](../decisions/0038-versioned-local-gui-api.md). The API the GUI page uses to reach the services. It is
served by `workstation gui` on 127.0.0.1 only; it is not a network service and has no stability promise for other
clients beyond the version in its path.

## Transport
- `POST /api/v1/<action>` with a JSON object as body (`{}` when the action takes nothing), header `X-WS-Token` with
  the token printed in the link `workstation gui` opens. The `Host` header must be `127.0.0.1:<port>` or
  `localhost:<port>`.
- Success: HTTP 200 with the response object. Errors: `{"error": code, "message": text}` with HTTP 400 (bad request
  or a service error, same codes as the CLI), 403 (token or Host), 404 (unknown action or path).
- Requests are strict: unknown fields and wrong types (no `"5"` for 5) are rejected.

## Actions
Requests and responses are in [`schemas/gui-api-v1.schema.json`](../../schemas/gui-api-v1.schema.json) (`x-actions`
maps each action to its two models), generated from `src/workstation_manager/api.py`.

| Action | Does | Changes |
|---|---|---|
| `catalog` | Components with install methods, license, parameters, dependencies, dependants, stack roles, source and refused root parts; stacks | — |
| `sources` | Remote catalog sources (pin, root grant, files) and the problems of disabled ones; read only (decision 0041) | — |
| `profiles` | Names of saved profiles | — |
| `profile_get` | A saved profile as a format 2 document; secret values shown as `<secret>` | — |
| `profile_save` | Save an edited document (`replace` to overwrite); `<secret>` keeps the stored value | local state |
| `profile_delete` | Delete a saved profile (no software is removed) | local state |
| `create` | Save a profile from stacks, optional members and components | local state |
| `capture_proposal` | What capture would save (components, proposed stacks, settings masked, notes); saves nothing (decision 0043) | — |
| `capture` | Save what `capture_proposal` shows for the same request | local state |
| `inspect` | Preview a pasted document: per component status, version, source, why it is there, and its compatibility class; with the selective import options, what an import would save (decision 0044) | — |
| `import` | Same as `inspect`, then save it; `left_out` says what the options left out and why | local state |
| `compare` | Differences in intent between a saved profile (`name`) and a document; personal and secret values show only "(set)" | — |
| `export` | A saved profile as YAML or JSON text, with what was left out (personal or secret) | — |
| `plan` | Build and store a plan (`prune` adds removals of what is no longer requested, decision 0045); includes `apply_command` to run in a terminal | stored plan |
| `diff` | Drift findings, each with a `remedy` | — |
| `environment` | Installed catalog components with ownership; packages not in the catalog | — |
| `history` | Recent runs with their operations; whether a run is in progress now | — |
| `run` | One run with its operations and the last lines of its log (to follow a run in progress) | — |
| `report` | The diagnostic report text, personal data and secrets removed (as `doctor --report`) | — |
| `doctor` | Health findings | — |

No action applies a plan or removes a component ([0039](../decisions/0039-gui-reviews-and-reports-the-terminal-applies.md)).

## Changing the API
Adding an action or an optional field is compatible. Removing or changing one needs `/api/v2`. After changing
`api.py`, regenerate the schema:

```bash
python -c "import json, pathlib; from workstation_manager.api import api_schema; pathlib.Path('schemas/gui-api-v1.schema.json').write_text(json.dumps(api_schema(), indent=2, sort_keys=True) + '\n')"
```

`tests/test_api.py` fails while the published schema and the models differ.
