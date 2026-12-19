#!/usr/bin/env bash
# Install, upgrade and uninstall through pipx, the supported installation (decision 0048). Changes nothing outside a
# temporary folder: HOME, pipx's folders and the data folder all live there, and no command calls APT or sudo.
# Usage: tests/e2e/lifecycle.sh /path/to/repository WHEEL [OLD_REF]
#   OLD_REF: a released commit or tag to upgrade from (default v0.5.0).
set -Eeuo pipefail  # -E: the ERR trap also fires inside functions
log=$(mktemp)
# On failure: the failing command and the end of its output, also as a GitHub annotation (readable without log access).
report() {
    local code=$? line=$1 command=$2
    echo "FAIL (exit $code) at line $line: $command" >&3
    if [ -n "${GITHUB_ACTIONS:-}" ]; then
        printf >&3 '::error title=lifecycle %s::line %s: %s%%0A%s\n' "${old_ref:-}" "$line" "$command" \
            "$(tail -n 25 "$log" | sed 's/%/%25/g' | awk '{printf "%s%%0A", $0}')"
    fi
}
trap 'report $LINENO "$BASH_COMMAND"' ERR
exec 3>&1 > >(tee "$log") 2>&1
repo=$(cd "${1:?repository path}" && pwd)
[ -f "${2:?wheel}" ] || { echo "no wheel at $2" >&3; exit 2; }
wheel=$(realpath "$2")
old_ref=${3:-v0.5.0}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" PIPX_HOME="$work/pipx" PIPX_BIN_DIR="$work/bin" XDG_DATA_HOME="$work/home/.local/share"
unset WORKSTATION_HOME
mkdir -p "$HOME"
pipx() { python3 -m pipx "$@"; }
ws() { "$PIPX_BIN_DIR/workstation" "$@"; }
step() { echo; echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
data="$XDG_DATA_HOME/workstation-manager"
version=$(cat "$repo/VERSION")

step "install the previous release ($old_ref) and make a profile with it"
git -C "$repo" worktree add -q --detach "$work/old" "$old_ref"
trap 'git -C "$repo" worktree remove --force "$work/old" 2>/dev/null || true; rm -rf "$work"' EXIT
pipx install -q "$work/old"
old_version=$(ws --version)
echo "installed $old_version"
ws profile create dev --stack cli-essentials --component python3-venv
[ -f "$data/state.db" ] || fail "no database in the default data folder"

step "upgrade to $version from the wheel"
pipx install -q --force "$wheel"
[ "$(ws --version)" = "$version" ] || fail "upgraded version is $(ws --version), expected $version"
ws profile export dev -o "$work/dev.yaml" --no-resolution
grep -q python3-venv "$work/dev.yaml" || fail "the profile made by $old_version was lost"
ls "$data"/state.db.bak-v* >/dev/null 2>&1 || echo "(same database version: no backup needed)"
[ "$(stat -c %a "$data")" = 700 ] || fail "data folder is not private"
[ "$(stat -c %a "$data/state.db")" = 600 ] || fail "database is not private"

step "desktop launcher"
ws desktop install
launcher="$XDG_DATA_HOME/applications/workstation-manager.desktop"
grep -q '^Exec=".*/workstation" "gui"$' "$launcher" || fail "launcher does not run the installed program: $(cat "$launcher")"
ws desktop remove
[ ! -e "$launcher" ] || fail "launcher not removed"

step "uninstall keeps the data; reinstalling finds it"
pipx uninstall -q workstation-manager 2>/dev/null || pipx uninstall workstation-manager
[ ! -e "$PIPX_BIN_DIR/workstation" ] || fail "the program is still installed"
[ -f "$data/state.db" ] || fail "uninstalling removed the data folder"
pipx install -q "$wheel"
ws profile export dev -o "$work/again.yaml" --no-resolution
ws profile compare "$work/dev.yaml" "$work/again.yaml"

step "clean install in an empty home"
rm -rf "$data"
ws --version
ws doctor || [ $? -eq 3 ]  # 3: findings (for example not Ubuntu 26.04 on a CI runner); still runs
ws init
[ "$(ws profile list)" != "" ] || fail "init saved no profile"
ws profile list
echo
echo "LIFECYCLE PASSED ($old_version -> $version)"
