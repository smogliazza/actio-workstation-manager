#!/usr/bin/env bash
# End-to-end check. It INSTALLS and REMOVES packages: run only in a disposable Ubuntu 26.04 VM or chroot,
# as a non-root user with sudo. Usage: tests/e2e/run.sh /path/to/repository
#
# The check picks catalog components that are NOT installed yet, so it exercises a real install, sudo,
# apt-get --simulate parsing and removal even on images that already ship git, curl, jq and friends.
# It fails, instead of passing vacuously, if nothing would be installed.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo: it asks for sudo itself when needed." >&2; exit 1; }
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

step "configuration (profile format 2): Git settings and zsh as login shell"
user=$(id -un)
login_shell() { getent passwd "$user" | cut -d: -f7; }
shell_before=$(login_shell)
branch_before=$(git config --global --get init.defaultBranch || true)
name_before=$(git config --global --get user.name || true)
echo "before: login shell $shell_before, init.defaultBranch '${branch_before:-unset}'"
cat >config.yaml <<'YAML'
schema_version: 2
kind: profile
metadata: {name: config}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: git
  parameters: {user_name: WM E2E Tester, default_branch: wm-e2e-branch, aliases: {wmst: status --short}}
- id: zsh
  parameters: {login_shell: true}
YAML
ws profile import config.yaml
ws plan config
plan=$(ws --json plan config)
[ "$(field settings <<<"$plan")" != "[]" ] || fail "the plan changes no settings"
id=$(field plan_id <<<"$plan" | tr -d '"')
echo yes | ws apply "$id" | tail -n 20
[ "$(git config --global --get init.defaultBranch)" = wm-e2e-branch ] || fail "init.defaultBranch was not set"
[ "$(git config --global --get alias.wmst)" = "status --short" ] || fail "alias.wmst was not set"
[ "$(login_shell)" = /usr/bin/zsh ] || fail "login shell is $(login_shell), not /usr/bin/zsh"
plan=$(ws --json plan config)
[ "$(field settings <<<"$plan")" = "[]" ] || fail "second plan still changes settings"
[ "$(field operations <<<"$plan")" = "[]" ] || fail "second plan still installs packages"
ws diff config
git config --global init.defaultBranch changed-by-hand
drift=$(ws --json diff config) && fail "diff reports no drift after a setting changed"
grep -q setting_mismatch <<<"$drift" || fail "diff does not report setting_mismatch: $drift"
git config --global init.defaultBranch wm-e2e-branch
echo "settings applied; drift reported as expected"

step "personal values are exported only with --include-personal"
ws profile export config -o shared.yaml --no-resolution
if grep -q "WM E2E Tester" shared.yaml; then fail "the personal Git name was exported"; fi
ws profile export config -o mine.yaml --no-resolution --include-personal
grep -q "WM E2E Tester" mine.yaml || fail "--include-personal did not export the Git name"
for file in shared.yaml mine.yaml; do
    WORKSTATION_HOME="$work/third-$file" ws profile import "$file"
    WORKSTATION_HOME="$work/third-$file" ws plan config
done
echo "export with and without personal values re-imports"

step "remove zsh: the previous login shell comes back first"
echo yes | ws remove zsh | tail -n 8
[ "$(login_shell)" = "$shell_before" ] || fail "login shell is $(login_shell), expected $shell_before"
echo "login shell restored: $shell_before"

step "remove git: Git settings are restored and Git stays"
echo yes | ws remove git | tail -n 8
if installed git; then
    [ "$(git config --global --get init.defaultBranch || true)" = "$branch_before" ] || fail "init.defaultBranch not restored"
    [ "$(git config --global --get user.name || true)" = "$name_before" ] || fail "user.name not restored"
    if git config --global --get alias.wmst >/dev/null; then fail "alias.wmst was not removed"; fi
    echo "Git settings restored"
else
    echo "(Git was installed by this test, so it was removed as well)"
fi

step "mise (experimental)"
if grep -q 'Candidate: [0-9]' <<<"$(apt-cache policy mise 2>/dev/null)"; then
    cat >runtimes.yaml <<'YAML'
schema_version: 2
kind: profile
metadata: {name: runtimes}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: mise
- {id: nodejs, method: mise, version: '>=22,<23'}
YAML
    ws profile import runtimes.yaml
    ws plan runtimes
    id=$(ws --json plan runtimes | field plan_id | tr -d '"')
    echo yes | ws apply "$id" | tail -n 20
    if ! command -v mise >/dev/null; then fail "mise was not installed"; fi
    # The first apply installs mise; node is deferred until mise exists, so plan again.
    id=$(ws --json plan runtimes | field plan_id | tr -d '"')
    ws plan runtimes
    echo yes | ws apply "$id" | tail -n 20
    mise ls --global --json
    ws inspect | grep -E '^nodejs ' || fail "nodejs is not reported as installed"
    plan=$(ws --json plan runtimes)
    [ "$(field operations <<<"$plan")" = "[]" ] || fail "second mise plan is not empty"
    echo yes | ws remove nodejs | tail -n 8
    if grep -q '"node"' <<<"$(mise ls --global --json)"; then fail "node is still in the global mise config"; fi
    echo "MISE PASSED (mise stays installed, for record-fixtures.sh)"
else
    echo "SKIPPED: mise is not in this system's APT sources"
fi
echo
echo "E2E PASSED"
