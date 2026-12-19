#!/usr/bin/env bash
# Upgrade check: a state database written by the previous release keeps working after upgrading to this checkout.
# It INSTALLS and REMOVES one package: run only in a disposable Ubuntu 26.04 VM, as a non-root user with sudo.
# Usage: tests/e2e/upgrade.sh /path/to/repository
# The previous release defaults to 0.3.0; older: OLD_REF=025b137 OLD_VERSION=0.2.0 (or bfb5b5f and 0.1.1) tests/e2e/upgrade.sh ...
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo: it asks for sudo itself when needed." >&2; exit 1; }
repo=$(cd "${1:?usage: upgrade.sh /path/to/repository}" && pwd)
old_ref=${OLD_REF:-c35c626}  # 0.3.0 (tag v0.3.0)
old_version=${OLD_VERSION:-0.3.0}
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

step "install $old_version ($old_ref) and the current checkout in separate virtual environments"
git -C "$repo" archive --format=tar --prefix=old/ "$old_ref" | tar -x -C "$work"
python3 -m venv "$work/old-venv" && "$work/old-venv/bin/pip" install -q "$work/old"
python3 -m venv "$work/new-venv" && "$work/new-venv/bin/pip" install -q "$repo"
old="$work/old-venv/bin/workstation"
new="$work/new-venv/bin/workstation"
[ "$("$old" --version)" = "$old_version" ] || fail "old version is $("$old" --version)"
echo "old: $("$old" --version)   new: $("$new" --version)"

step "$old_version: create, plan and apply (sudo may ask for your password)"
"$old" profile create up --component "$target"
"$old" plan up
plan_id=$("$old" --json plan up | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_id"])')
"$old" apply "$plan_id" <<<yes >/dev/null
installed "$target" || fail "$old_version did not install $target"
stale_id=$("$old" --json plan up | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_id"])')

db_version() {
  python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("PRAGMA user_version").fetchone()[0])' "$1"
}
old_db=$(db_version "$WORKSTATION_HOME/state.db")

step "upgrade: the first command migrates the database (version $old_db) and keeps a backup"
"$new" history
version=$(db_version "$WORKSTATION_HOME/state.db")
if [ -f "$WORKSTATION_HOME/state.db.bak-v$old_db" ]; then
  [ "$version" -gt "$old_db" ] || fail "database version is $version"
  echo "database version $old_db -> $version, backup present"
else
  [ "$version" = "$old_db" ] || fail "database migrated from $old_db to $version without a backup"
  echo "database version $old_db is already current: no migration, no backup"
fi

catalog=src/workstation_manager/data/catalog.yaml
if git -C "$repo" diff --quiet "$old_ref" HEAD -- "$catalog"; then
  step "stale plan check skipped: the catalog did not change since $old_version"
else
  step "a plan made by $old_version is refused (the catalog changed)"
  if out=$("$new" apply "$stale_id" <<<yes 2>&1); then fail "old plan was accepted: $out"; fi
  grep -q catalog_changed <<<"$out" || fail "expected catalog_changed, got: $out"
  echo "refused: catalog_changed"
fi

step "new version on the migrated state: plan, diff, ownership"
"$new" plan up | tee "$work/plan.txt"
grep -q "nothing to install" "$work/plan.txt" || fail "second plan is not empty"
"$new" diff up || fail "drift reported after the upgrade"
"$new" inspect | grep -E "^ *$target " || true

step "new version removes what $old_version installed, and records the operation"
"$new" remove "$target" <<<yes
installed "$target" && fail "$target is still installed"
"$new" history | tee "$work/history.txt"
grep -q "remove   apt      $target" "$work/history.txt" || fail "remove operation not in history"

step "a profile exported by the new version is refused cleanly by $old_version"
"$new" profile export up -o "$work/up.yaml" --no-resolution
if out=$("$old" profile validate "$work/up.yaml" 2>&1); then
  echo "$old_version accepts the exported file (expected only if the format did not change): $out"
else
  grep -q unsupported_schema_version <<<"$out" || fail "expected unsupported_schema_version, got: $out"
  echo "refused: unsupported_schema_version"
fi

step "diagnostic report"
"$new" doctor --report "$work/report.json" || true
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("report version", d["version"], "database", d["state"]["database_version"])' "$work/report.json"
# The home folder and the host name must not appear. The bare user name is only checked when it is not a word the
# report uses anyway (the default VM user is "ubuntu", which is also the distribution's id).
for private in "$HOME" "$(hostname)" "$USER"; do
  case "$private" in ubuntu|root|"") continue ;; esac
  if grep -qwF -- "$private" "$work/report.json"; then fail "report contains $private"; fi
done

rm -rf "$work"
printf '\nUPGRADE PASSED\n'
