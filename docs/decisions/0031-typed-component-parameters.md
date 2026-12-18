# 0031. Typed component parameters declared by the catalog

- Status: Accepted (owner approved the 0.3.0 plan, 2026-12-18)
- Date: 2026-12-18

## Context
Profile format v1 requires `parameters` to be empty. 1.0 needs typed configuration (Git identity, login shell,
runtime versions). Imported files are data and must never supply commands, keys or paths.

## Decision
The catalog declares each parameter of a component: name, type (`string`, `boolean`, `enum`, `string-map`),
allowed values or pattern, default, scope (`user` or `system`) and sensitivity (`public`, `personal`, `secret`).
A profile only supplies values. Values are validated against the declaration; an undeclared parameter is
`parameter_unknown`, a wrong value `parameter_invalid`. Each parameter is applied by a configuration module written
in Python and named by the catalog; the catalog cannot describe new commands, files or keys. Profile format **v2**
allows non-empty `parameters`; v1 documents are migrated in memory (0027) with no change in meaning.

## Consequences
Adding a configurable setting needs code and review, not only catalog data. Catalog format 3 is required for the
declarations; format 1 and 2 files keep loading. 0.2.0 cannot read v2 profiles.
