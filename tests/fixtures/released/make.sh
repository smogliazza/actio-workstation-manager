#!/usr/bin/env bash
# Regenerates the state and export fixtures with the code of every released version (no system changes: only profile
# commands, which never call APT). Usage, from the repository: tests/fixtures/released/make.sh
# Each version writes released/<version>/state.sql (a dump of the database it created) and the profiles it exports.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
out="$repo/tests/fixtures/released"
work=$(mktemp -d)
cleanup() {
    local dir
    for dir in "$work"/src-*; do git -C "$repo" worktree remove --force "$dir" 2>/dev/null || true; done
    rm -rf "$work"
}
trap cleanup EXIT
python=${PYTHON:-python3}
# Version -> commit. 0.6.0 was merged without a tag (pull request #16).
versions=("0.1.1 v0.1.1" "0.2.0 v0.2.0" "0.3.0 v0.3.0" "0.4.0 v0.4.0" "0.5.0 v0.5.0" "0.6.0 ae992d5")
cat >"$work/config.yaml" <<'YAML'
schema_version: 2
kind: profile
metadata: {name: config, description: Settings of every module}
target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}
components:
- id: git
  parameters: {default_branch: trunk, aliases: {st: status --short}}
- id: zsh
  parameters: {login_shell: true}
YAML
for entry in "${versions[@]}"; do
    read -r version ref <<<"$entry"
    src="$work/src-$version"
    git -C "$repo" worktree add -q --detach "$src" "$ref"
    home="$work/home-$version"
    ws() { (cd "$src" && WORKSTATION_HOME="$home" PYTHONPATH="$src/src" "$python" -m workstation_manager "$@"); }
    ws profile create dev --stack cli-essentials --component python3-venv >/dev/null
    target="$out/$version"
    rm -rf "$target" && mkdir -p "$target"
    if [ "$version" != 0.1.1 ] && [ "$version" != 0.2.0 ]; then  # profile format 2 exists from 0.3.0
        # Exit 3 only reports that this machine is not the profile's target; the profile is saved.
        ws profile import "$work/config.yaml" >/dev/null || [ $? -eq 3 ]
        ws profile export config -o "$target/config.yaml" --no-resolution >/dev/null
    fi
    ws profile export dev -o "$target/dev.yaml" >/dev/null
    git -C "$repo" show "$ref:src/workstation_manager/data/catalog.yaml" >"$target/catalog.yaml"
    "$python" - "$home/state.db" "$target/state.sql" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
version = db.execute("PRAGMA user_version").fetchone()[0]
with open(sys.argv[2], "w") as out:
    out.write(f"PRAGMA user_version = {version};\n")
    for line in db.iterdump():
        out.write(line + "\n")
PY
    echo "$version: written"
done
