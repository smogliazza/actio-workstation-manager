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
# No drift for PROFILE. `diff` treats the named profile as the whole machine's intent, so what another profile of
# this run installed is reported as no_longer_requested (a warning); only other findings count as drift here.
no_drift() {
    local out
    out=$(ws --json diff "$1") && return 0
    python3 - "$out" <<'PY' || fail "drift for $1: $out"
import json, sys
other = [f for f in json.loads(sys.argv[1]) if f["code"] != "no_longer_requested"]
sys.exit(1 if other else 0)
PY
    echo "no drift for $1 (other profiles' software reported as no longer requested, as designed)"
}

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
no_drift demo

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

step "plan --prune removes what the profile no longer asks for (0.6.0)"
if [ "${#absent[@]}" -ge 2 ]; then
    second=${absent[1]}
    ws profile create demo --stack cli-essentials --component python3-venv --replace
    plan=$(ws --json plan demo)
    grep -q '"prunable"' <<<"$plan" || fail "the plan does not report $second as prunable: $plan"
    ws plan demo --prune
    plan=$(ws --json plan demo --prune)
    grep -q "\"package\": \"$second\"" <<<"$(field removals <<<"$plan")" || fail "the pruning plan does not remove $second"
    id=$(field plan_id <<<"$plan" | tr -d '"')
    echo yes | ws apply "$id" | tail -n 12
    installed "$second" && fail "$second is still installed after the pruning plan"
    installed git || fail "git was removed by pruning"
    echo "pruned $second"
else
    echo "SKIPPED: only one absent candidate package on this image"
fi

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
no_drift config
git config --global init.defaultBranch changed-by-hand
drift=$(ws --json diff config) && fail "diff reports no drift after a setting changed"
grep -q setting_mismatch <<<"$drift" || fail "diff does not report setting_mismatch: $drift"
git config --global init.defaultBranch wm-e2e-branch
echo "settings applied; drift reported as expected"

step "capture proposes the settings in place (0.6.0)"
proposal=$(ws --json capture captured --include git,zsh --dry-run)
grep -q '"default_branch": "wm-e2e-branch"' <<<"$proposal" || fail "capture did not propose default_branch: $proposal"
grep -q '"login_shell": true' <<<"$proposal" || fail "capture did not propose the login shell: $proposal"
if grep -q "WM E2E Tester" <<<"$proposal"; then fail "capture proposed a personal value without --with-personal"; fi
echo "capture proposal has the settings, without the personal name"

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

step "default editor: Git core.editor and ~/.selected_editor (0.6.0)"
editor_before=$(git config --global --get core.editor || true)
selected_before=$(cat ~/.selected_editor 2>/dev/null || true)
cat >editor.yaml <<'YAML'
schema_version: 2
kind: profile
metadata: {name: editor}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: nano
  parameters: {default_editor: true}
YAML
ws profile import editor.yaml
ws plan editor
id=$(ws --json plan editor | field plan_id | tr -d '"')
echo yes | ws apply "$id" | tail -n 12
[ -x /usr/bin/nano ] || fail "/usr/bin/nano does not exist: the editor path in code is wrong"
[ "$(git config --global --get core.editor)" = /usr/bin/nano ] || fail "core.editor was not set"
[ "$(bash -c '. ~/.selected_editor; echo "$SELECTED_EDITOR"')" = /usr/bin/nano ] || fail "the .selected_editor file does not select nano"
no_drift editor
echo yes | ws remove nano | tail -n 8
[ "$(git config --global --get core.editor || true)" = "$editor_before" ] || fail "core.editor was not restored"
[ "$(cat ~/.selected_editor 2>/dev/null | grep SELECTED_EDITOR || true)" = "$(grep SELECTED_EDITOR <<<"$selected_before" || true)" ] \
    || fail "the .selected_editor file was not restored"
echo "default editor set and restored"

step "every bundled stack plans on this system (1.1); nothing is applied"
for stack in $(ws --json catalog | python3 -c 'import json, sys; print(" ".join(json.load(sys.stdin)["stacks"]))'); do
    ws profile create "stack-$stack" --stack "$stack" --replace >/dev/null
    plan=$(ws --json plan "stack-$stack")
    [ "$(field blocked <<<"$plan")" = false ] || fail "the $stack stack's plan is blocked: $plan"
    echo "  $stack: $(python3 -c 'import json, sys; print(len(json.load(sys.stdin)["operations"]))' <<<"$plan") operations"
done

step "Docker with docker_group, then removal (1.1, decision 0051)"
if installed docker.io; then
    echo "SKIPPED: docker.io was installed before the test"
else
    cat >docker.yaml <<'YAML'
schema_version: 2
kind: profile
metadata: {name: docker}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: docker
  parameters: {docker_group: true}
- id: docker-compose
YAML
    ws profile import docker.yaml
    ws plan docker
    id=$(ws --json plan docker | field plan_id | tr -d '"')
    echo yes | ws apply "$id" | tail -n 20
    member() { [[ ",$(getent group docker | cut -d: -f4)," == *",$(id -un),"* ]]; }
    member || fail "not added to the docker group"
    # The membership applies to new logins; sg starts a shell that has it now.
    sg docker -c 'docker version --format "{{.Server.Version}}"' || fail "docker does not answer for the docker group"
    sg docker -c 'docker compose version' || fail "docker compose is missing"
    no_drift docker
    echo yes | ws remove docker | tail -n 8
    if member; then fail "still in the docker group after removal"; fi
    installed docker.io && fail "docker.io is still installed"
    echo "docker installed, used without sudo, and removed"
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
