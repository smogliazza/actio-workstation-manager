# Getting started

From an installed Workstation Manager to a machine set up from a profile, in about ten minutes. Everything before
`apply` is read-only.

## 1. Install and check
Install with pipx as the [README](../../README.md#install) shows, then:

    workstation doctor

It reports what is missing (for example stale APT package lists: run `sudo apt update`). Run Workstation Manager as
your user, never with `sudo`: it asks for sudo itself, only to run APT.

## 2. Make a profile
A profile says what this machine should have. Start from a stack (a curated group) and add components:

    workstation catalog                       # stacks and components
    workstation catalog cli-essentials        # what a stack contains
    workstation profile create dev --stack cli-essentials --component python3-venv

Or capture what this machine already has (you review it before anything is saved):

    workstation capture dev --dry-run
    workstation capture dev

Or import a profile someone gave you; it is checked against this machine first, and nothing in it is ever executed:

    workstation profile inspect their.yaml
    workstation profile import their.yaml --drop-incompatible

Settings such as your Git name, your login shell or your default editor go into the profile as parameters (see the
README section "Configuration"). The GUI does all of this with forms: `workstation gui`.

## 3. Plan, then apply
    workstation plan dev

The plan lists every package to install, every setting to change (before and after) and anything blocking. Nothing
has changed yet. When it looks right:

    workstation apply <plan-id>

`apply` shows the plan again and asks; sudo asks for your password. If the system changed since the plan was made, it
refuses (`plan_stale`): plan again.

## 4. Keep it in shape
    workstation diff dev              # drift: what differs from the profile, each with a suggested fix
    workstation plan dev --prune      # also remove what dev no longer asks for (only what Workstation Manager installed)
    workstation remove jq             # remove one component it installed, restoring settings it changed
    workstation history               # every run and what it changed

## 5. Take it to another machine
    workstation profile export dev -o dev.yaml        # personal values left out; add --include-personal for your own use

On the other machine: `workstation profile import dev.yaml`, `workstation plan dev`, `workstation apply …`. Compare
two profiles with `workstation profile compare dev.yaml other.yaml`.

When something goes wrong, see [troubleshooting](troubleshooting.md).
