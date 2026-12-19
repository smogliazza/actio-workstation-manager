# 0039. The GUI reviews plans and reports runs; applying stays in the terminal

- Status: Accepted (delegated, 0036)
- Date: 2026-12-19

## Context
Acceptance criterion 9 of the brief: the GUI can compose profiles, inspect dependencies, import/export, review plans
and display execution results. Section 5.8 also lists progress, logs, history, drift and diagnostics. Applying needs
root for APT and the login shell; sudo-rs asks for the password on a terminal. Doing it from a browser means either
sending the password through the local server to `sudo --stdin`, or a polkit policy and a fixed helper run by
`pkexec`, which needs a polkit agent (present on desktops, absent on servers) and a security review of the helper.

## Decision
In 0.4.0 the GUI does not apply plans or remove components. It shows the reviewed plan with the exact command
(`workstation apply <id>`, ready to copy) and what will run as root. Runs started in the terminal are shown in the
GUI: history with each operation, the run's log, and live progress while a run is in progress (the page polls the
run's state and log). Each run records the name of its log file (database migration 3), so the GUI can open only
logs listed in the database, never a path from a request.

Applying from the GUI is reconsidered in 0.8.0 (usability) with its own decision, comparing a polkit helper with a
terminal hand-off, after the remote-catalog trust model of 0.5.0 exists.

## Consequences
The security property of the GUI since 0.1.0 holds: a page, even a compromised one, cannot change the system. The
user switches to a terminal for the one privileged step, which also keeps sudo's own prompt visible.
