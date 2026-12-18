# 0032. Configuration ownership and restore

- Status: Accepted (owner approved the 0.3.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
Package ownership (installed by us vs preexisting) keeps `remove` from touching what the user owned. Settings need
the same guarantee, plus a way back to the value that was there before.

## Decision
A setting already holding the requested value is adopted as **preexisting** and never changed back. Before changing a
setting, its previous value (or "unset") is stored with the ownership record; `remove` of the component, or a
`restore` plan, puts that value back, after rechecking that the current value is still the one we wrote. If someone
changed it since, the setting is left alone and reported. Previous values of `secret` parameters are not stored, so
they are restored to "unset" only with the user's confirmation. Drift reports `setting_mismatch` and
`no_longer_requested` for settings, read-only as for packages.

## Consequences
New database migration (settings ownership table). Restore is best effort and said so; there is no rollback promise.
