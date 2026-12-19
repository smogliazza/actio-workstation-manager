#!/usr/bin/env bash
# Acceptance criterion 3 across two machines: export on one, import and apply on a second clean one, export again,
# and compare the intent. It INSTALLS packages and changes Git settings and the default editor: run it only in
# disposable Ubuntu 26.04 VMs, as a non-root user with sudo.
#
#   first VM:   tests/e2e/roundtrip.sh export /path/to/repository ~/roundtrip.yaml
#   (copy ~/roundtrip.yaml to the second VM)
#   second VM:  tests/e2e/roundtrip.sh import /path/to/repository ~/roundtrip.yaml
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo: it asks for sudo itself when needed." >&2; exit 1; }
phase=${1:?export or import}
repo=${2:?repository path}
file=${3:?profile file}
export PYTHONPATH="$repo/src"
export WORKSTATION_HOME="${WORKSTATION_HOME:-$HOME/.local/share/wm-roundtrip}"

ws() { python3 -m workstation_manager "$@"; }
step() { echo; echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
field() { python3 -c 'import json, sys; print(json.dumps(json.load(sys.stdin)[sys.argv[1]]))' "$1"; }
apply_profile() {
    ws plan "$1"
    local id
    id=$(ws --json plan "$1" | field plan_id | tr -d '"')
    echo yes | ws apply "$id" | tail -n 20
    # A component whose mechanism is installed by the same plan is deferred: plan once more.
    id=$(ws --json plan "$1" | field plan_id | tr -d '"')
    echo yes | ws apply "$id" | tail -n 5
}

case "$phase" in
export)
    step "set up this machine from a profile, then export it"
    mkdir -p "$WORKSTATION_HOME"
    cat >"$WORKSTATION_HOME/seed.yaml" <<'YAML'
schema_version: 2
kind: profile
metadata: {name: roundtrip, description: Acceptance criterion 3}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
stacks:
- {id: cli-essentials, version: 1, include: [htop, tmux], exclude: [unzip]}
components:
- {id: python3-venv}
- id: git
  parameters: {default_branch: trunk, aliases: {st: status --short, lg: log --oneline --graph}}
- id: nano
  parameters: {default_editor: true}
YAML
    ws profile import "$WORKSTATION_HOME/seed.yaml" --replace
    apply_profile roundtrip
    ws diff roundtrip || fail "drift right after apply"
    ws profile export roundtrip -o "$file" --force
    cat "$file"
    echo
    echo "EXPORTED $file: copy it to the second VM and run: tests/e2e/roundtrip.sh import <repo> <file>"
    ;;
import)
    step "a clean machine: nothing recorded yet"
    [ ! -e "$WORKSTATION_HOME/state.db" ] || fail "$WORKSTATION_HOME already has state; use a clean VM"
    step "import, check compatibility, apply"
    ws profile inspect "$file"
    ws profile import "$file"
    apply_profile roundtrip
    ws diff roundtrip || fail "drift right after apply"
    [ "$(git config --global --get init.defaultBranch)" = trunk ] || fail "Git settings were not applied"
    [ "$(git config --global --get core.editor)" = /usr/bin/nano ] || fail "the default editor was not applied"
    step "export again and compare the intent"
    again="${file%.*}-again.yaml"
    ws profile export roundtrip -o "$again" --force
    ws profile compare "$file" "$again" || fail "the intent changed between the two machines"
    step "capture on this machine proposes the same software"
    ws capture captured --include git,curl,jq,tree,htop,tmux,python3-venv,nano --dry-run
    echo
    echo "ROUNDTRIP PASSED"
    ;;
*)
    fail "the first argument is export or import"
    ;;
esac
