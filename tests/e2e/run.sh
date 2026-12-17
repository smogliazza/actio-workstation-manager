#!/usr/bin/env bash
# End-to-end check. It INSTALLS packages: run only in a disposable Ubuntu 26.04 VM or chroot,
# as a non-root user with sudo. Usage: tests/e2e/run.sh /path/to/repository
set -eu
repo=${1:?repository path}
export PYTHONPATH="$repo/src"
work=$(mktemp -d)
export WORKSTATION_HOME="$work/first"
cd "$work"

ws() { python3 -m workstation_manager "$@"; }
step() { echo; echo "== $*"; }
snapshot() { dpkg-query -W -f='${Package} ${Version}\n' | sha256sum; }

step doctor
ws doctor
step "create, export and inspect without changing the system"
before=$(snapshot)
ws profile create demo --stack cli-essentials --component python3-venv
ws profile export demo -o demo.yaml
ws profile inspect demo.yaml
ws plan demo
id=$(ws --json plan demo | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_id"])')
test "$before" = "$(snapshot)"
echo "unchanged before apply"
step apply
echo yes | ws apply "$id" | tail -n 15
step "second plan is empty, no drift"
ws plan demo
ws diff demo
step "export, import into an empty store, plan"
ws profile export demo -o after.yaml
cat after.yaml
WORKSTATION_HOME="$work/second" ws profile import after.yaml
WORKSTATION_HOME="$work/second" ws plan demo
step "remove something we installed"
echo yes | ws remove jq | tail -n 8
ws diff demo || echo "exit $? (drift expected)"
ws history
