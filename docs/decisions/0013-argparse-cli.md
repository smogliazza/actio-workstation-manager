# 0013. argparse instead of Typer and Rich

- Status: Accepted
- Date: 2026-12-17

## Context
Typer and Rich add dependencies that are not needed for the current CLI.

## Decision
Use the standard-library argparse. Runtime dependencies stay at pydantic and PyYAML, both packaged by Ubuntu.

## Consequences
Plainer terminal output. Command names and options are a stable contract regardless of the library.
