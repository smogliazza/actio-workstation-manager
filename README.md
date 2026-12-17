# Workstation Manager (working name)

Declarative Linux workstation provisioning with portable profiles. Version 0.1.0, for **Ubuntu 26.04** (amd64).

## Install
    sudo apt install pipx
    pipx install .

Or run from the source tree using distribution packages:

    sudo apt install python3-pydantic python3-yaml
    PYTHONPATH=src python3 -m workstation_manager doctor

Run it as your user. It asks for sudo only to execute APT operations.

## Use
    workstation catalog
    workstation profile create dev --stack cli-essentials --component python3-venv
    workstation plan dev               # read-only
    workstation apply <plan-id>        # shows the plan again and asks
    workstation diff dev               # drift, read-only
    workstation remove jq              # only what Workstation Manager installed

## Move a configuration to another machine
    workstation profile export dev -o dev.yaml      # or dev.json
    workstation profile inspect dev.yaml            # on the other machine
    workstation profile import dev.yaml             # saves it; changes nothing
    workstation plan dev

## Capture an existing machine
    workstation inspect --all
    workstation capture laptop                      # you choose what is included

## Web interface
    workstation gui

Open the printed link. It listens on loopback only and cannot apply changes.

## Flatpak applications
VS Code, DBeaver, Postman and Bruno are Flatpaks. Apply once to install Flatpak, add the remote
(`workstation doctor` prints the command), then plan again.

## Custom catalog
Put `*.yaml` files in `~/.local/share/workstation-manager/catalog/` or pass `--catalog DIR`. See docs/CATALOG_SPEC.md.

## Development
    pip install -e '.[dev]' && pytest && ruff check . && mypy

`tests/e2e/run.sh` installs packages; use a disposable VM.
