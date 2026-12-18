# 0033. Sensitive parameter values

- Status: Accepted (owner approved the 0.3.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
Configuration brings personal data (a Git e-mail address) and could bring secrets. Exports, plans, logs, history,
the diagnostic report and the web page must not leak them.

## Decision
`secret` values are never exported, logged, shown in plans or history, written to the diagnostic report or returned by
the web API; plans show `<secret>`. In 0.3.0 no bundled parameter is `secret`, but the path is implemented and covered
by the canary tests. `personal` values (name, e-mail) are omitted from exports unless `--include-personal` is given;
the export says which were left out, and whoever imports the file adds their own values to it. (Clarified in
0.3.0-a: the first wording said the import would ask for them at plan time; plans are not interactive, so the
export's message tells the user instead.) The canary tests cover
export, plan text and JSON, logs, history, report and web API.

## Consequences
A shared profile does not carry the author's identity by default. One more export option.
