#!/usr/bin/env bash
# Upgrade check: a state database written by 0.1.1 keeps working after upgrading to this checkout.
# It INSTALLS and REMOVES one package: run only in a disposable Ubuntu 26.04 VM, as a non-root user with sudo.
# Usage: tests/e2e/upgrade.sh /path/to/repository
set -euo pipefail
repo=$(cd "${1:?usage: upgrade.sh /path/to/repository}" && pwd)
old_ref=bfb5b5f  # last 0.1.1 commit (merged to main in pull request #2)
work=$(mktemp -d)
export WORKSTATION_HOME="$work/home"

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
installed() { [ "$(dpkg-query -W -f='${db:Status-Abbrev}' "$1" 2>/dev/null)" = "ii " ]; }

target=""
# Catalog components whose package has the same name; the first one not installed is used. Cloud images ship
# htop, tmux, wget and rsync, and run.sh leaves zip installed, so lighter server-absent packages come first.
for candidate in ripgrep minicom sqlite3 neovim cmake gdb htop tmux wget rsync zip; do
  if ! installed "$candidate"; then target=$candidate; break; fi
done
[ -n "$target" ] || fail "every candidate package is already installed; use a fresh VM snapshot"
echo "Will install and remove: $target"

step "install 0.1.1 ($old_ref) and the current checkout in separate virtual environments"
git -C "$repo" archive --format=tar --prefix=old/ "$old_ref" | tar -x -C "$work"
python3 -m venv "$work/old-venv" && "$work/old-venv/bin/pip" install -q "$work/old"
python3 -m venv "$work/new-venv" && "$work/new-venv/bin/pip" install -q "$repo"
old="$work/old-venv/bin/workstation"
new="$work/new-venv/bin/workstation"
[ "$("$old" --version)" = "0.1.1" ] || fail "old version is $("$old" --version)"
echo "old: $("$old" --version)   new: $("$new" --version)"

step "0.1.1: create, plan and apply (sudo may ask for your password)"
"$old" profile create up --component "$target"
"$old" plan up
plan_id=$("$old" --json plan up | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_id"])')
"$old" apply "$plan_id" <<<yes >/dev/null
installed "$target" || fail "0.1.1 did not install $target"
stale_id=$("$old" --json plan up | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_id"])')

step "upgrade: the first command migrates the database and keeps a backup"
"$new" history
[ -f "$WORKSTATION_HOME/state.db.bak-v0" ] || fail "no backup state.db.bak-v0"
version=$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("PRAGMA user_version").fetchone()[0])' "$WORKSTATION_HOME/state.db")
[ "$version" -ge 1 ] || fail "database version is $version"
echo "database version $version, backup present"

step "a plan made by 0.1.1 is refused (the catalog changed)"
if out=$("$new" apply "$stale_id" <<<yes 2>&1); then fail "old plan was accepted: $out"; fi
grep -q catalog_changed <<<"$out" || fail "expected catalog_changed, got: $out"
echo "refused: catalog_changed"

step "0.2.0 on the migrated state: plan, diff, ownership"
"$new" plan up | tee "$work/plan.txt"
grep -q "nothing to install" "$work/plan.txt" || fail "second plan is not empty"
"$new" diff up || fail "drift reported after the upgrade"
"$new" inspect | grep -E "^ *$target " || true

step "0.2.0 removes what 0.1.1 installed, and records the operation"
"$new" remove "$target" <<<yes
installed "$target" && fail "$target is still installed"
"$new" history | tee "$work/history.txt"
grep -q "remove   apt      $target" "$work/history.txt" || fail "remove operation not in history"

step "diagnostic report"
"$new" doctor --report "$work/report.json" || true
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("report version", d["version"], "database", d["state"]["database_version"])' "$work/report.json"
if grep -q -e "$USER" -e "$(hostname)" "$work/report.json"; then fail "report contains the user or host name"; fi

rm -rf "$work"
printf '\nUPGRADE PASSED\n'
