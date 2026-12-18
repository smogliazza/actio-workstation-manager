#!/usr/bin/env bash
# End-to-end check. It INSTALLS and REMOVES packages: run only in a disposable Ubuntu 26.04 VM or chroot,
# as a non-root user with sudo. Usage: tests/e2e/run.sh /path/to/repository
#
# The check picks catalog components that are NOT installed yet, so it exercises a real install, sudo,
# apt-get --simulate parsing and removal even on images that already ship git, curl, jq and friends.
# It fails, instead of passing vacuously, if nothing would be installed.
set -euo pipefail
repo=${1:?repository path}
export PYTHONPATH="$repo/src"
work=$(mktemp -d)
export WORKSTATION_HOME="$work/first"
cd "$work"

ws() { python3 -m workstation_manager "$@"; }
step() { echo; echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
snapshot() { dpkg-query -W -f='${Package} ${Version}\n' | sha256sum; }
installed() { [ "$(dpkg-query -W -f='${db:Status-Abbrev}' "$1" 2>/dev/null)" = "ii " ]; }
field() { python3 -c 'import json, sys; print(json.dumps(json.load(sys.stdin)[sys.argv[1]]))' "$1"; }

# Optional cli-essentials members whose component id equals the APT package name.
absent=()
for candidate in ripgrep fd-find zip htop tmux wget rsync; do
    installed "$candidate" || absent+=("$candidate")
done
[ "${#absent[@]}" -ge 1 ] || fail "every candidate package is already installed; use a cleaner VM image"
target=${absent[0]}
extras=()
for component in "${absent[@]:0:2}"; do extras+=(--component "$component"); done
echo "Not installed before the test, will be installed: ${absent[*]:0:2}"

step doctor
ws doctor

step "create, export, inspect and plan without changing the system"
before=$(snapshot)
ws profile create demo --stack cli-essentials --component python3-venv "${extras[@]}"
ws profile export demo -o demo.yaml
ws profile inspect demo.yaml
ws plan demo
plan=$(ws --json plan demo)
id=$(field plan_id <<<"$plan" | tr -d '"')
[ "$(field operations <<<"$plan")" != "[]" ] || fail "the plan installs nothing; the test would prove nothing"
[ "$before" = "$(snapshot)" ] || fail "planning changed the dpkg database"
echo "unchanged before apply"

step "apply (sudo asks for your password here)"
echo yes | ws apply "$id" | tail -n 20
for component in "${absent[@]:0:2}"; do installed "$component" || fail "$component was not installed"; done

step "second plan installs nothing and adopts nothing; no drift"
plan=$(ws --json plan demo)
[ "$(field operations <<<"$plan")" = "[]" ] || fail "second plan is not empty"
[ "$(field adopt <<<"$plan")" = "[]" ] || fail "second plan still adopts components"
ws plan demo
ws diff demo

step "export, import into an empty store, plan"
ws profile export demo -o after.yaml
cat after.yaml
WORKSTATION_HOME="$work/second" ws profile import after.yaml
WORKSTATION_HOME="$work/second" ws plan demo

step "removing a preexisting component is refused"
if installed jq && ws remove jq </dev/null; then fail "removed jq, which Workstation Manager did not install"; fi
installed jq || echo "(jq was not preinstalled on this image; skipped)"

step "remove $target, which Workstation Manager installed"
echo yes | ws remove "$target" | tail -n 8
installed "$target" && fail "$target is still installed"
drift=$(ws --json diff demo) && fail "diff reports no drift after removing $target"
grep -q '"missing"' <<<"$drift" || fail "diff does not report $target as missing: $drift"
echo "drift reported as expected: $target missing"

step history
ws history
echo
echo "E2E PASSED"
