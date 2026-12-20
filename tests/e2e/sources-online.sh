#!/usr/bin/env bash
# Remote catalog source over https from GitHub (decisions 0040-0042). Installs nothing: it only plans. Needs the
# checkout's HEAD to be pushed to GitHub. Usage: tests/e2e/sources-online.sh /path/to/repository
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo." >&2; exit 1; }
repo=$(cd "${1:?repository path}" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export WORKSTATION_HOME="$work/home" PYTHONPATH="$repo/src"
ws() { python3 -m workstation_manager "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
commit=$(git -C "$repo" rev-parse HEAD)
url=https://github.com/smogliazza/actio-workstation-manager

step "add the example source at $commit (without the root grant)"
ws source add example "$url" --path examples/catalog-source/catalog --commit "$commit" <<<yes | tee "$work/add.txt"
grep -q figlet "$work/add.txt" || fail "the source does not offer figlet"
ws source list

step "a component that needs root is refused without the grant"
ws profile create q --component figlet >/dev/null
if out=$(ws plan q 2>&1); then fail "the plan was not blocked: $out"; fi
grep -q catalog_not_trusted_for_root <<<"$out" || fail "expected catalog_not_trusted_for_root: $out"
echo "blocked: catalog_not_trusted_for_root"

step "with the grant the plan installs it, naming the source (not applied)"
ws source update example --commit "$commit" --allow-root <<<yes >/dev/null
ws plan q | tee "$work/plan.txt"
grep -q "figlet.*catalog source example@" "$work/plan.txt" || fail "the plan does not name the source"

step "a tampered copy disables the source"
copy=$(find "$WORKSTATION_HOME/catalogs" -name '*.yaml' | head -n 1)
[ -n "$copy" ] || fail "no stored copy of the source"
chmod u+w "$copy" && sed -i 's/figlet/figlet-evil/' "$copy"
ws doctor 2>&1 | tee "$work/doctor.txt" || true
grep -q "catalog_source_invalid" "$work/doctor.txt" || fail "doctor does not report the tampered source"
if ws plan q >/dev/null 2>&1; then fail "a plan still uses the tampered source"; fi
echo "tampered copy refused; the source is disabled"
echo
echo "SOURCES ONLINE PASSED"
