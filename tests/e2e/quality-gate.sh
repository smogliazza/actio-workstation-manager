#!/usr/bin/env bash
# The 1.0 quality gate (decision 0047): every real-system check, in one run, on disposable Ubuntu 26.04 VMs.
# It INSTALLS and REMOVES packages and changes Git settings, the login shell and the default editor (each check
# restores what it changed, except the round trip, which leaves its profile applied). Never run it on a machine
# you care about. Guide: docs/project/verification/1.0-quality-gate-run.md
#
#   first VM:   tests/e2e/quality-gate.sh first  /path/to/repository [CHECK...]
#   second VM:  tests/e2e/quality-gate.sh second /path/to/repository ~/roundtrip.yaml
# CHECK limits a re-run to some checks by number, for example: first "$PWD" 02 03 08
#
# Every check runs even if an earlier one fails. The result is ~/wm-gate-<phase>-<host>.tar.gz: one log per check,
# summary.txt (PASS / FAIL / SKIP with durations) and, on the first VM, the recorded fixtures and roundtrip.yaml.
set -uo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo: the checks ask for sudo themselves." >&2; exit 1; }
phase=${1:?first or second}
repo=$(cd "${2:?repository path}" && pwd)
host=$(hostname -s)
out=$(mktemp -d)
summary="$out/summary.txt"
failures=0
cd "$repo" || exit 1

only=()
[ "$phase" = first ] && only=("${@:3}")

check() {  # check NAME COMMAND...: runs it, logs it, records the outcome
    local name=$1 start code wanted
    shift
    if [ "${#only[@]}" -gt 0 ]; then
        wanted=no
        for n in "${only[@]}"; do [ "${name%%-*}" = "$n" ] && wanted=yes; done
        [ "$wanted" = yes ] || return 0
    fi
    printf '\n######## %s\n' "$name"
    start=$(date +%s)
    "$@" >"$out/$name.log" 2>&1 </dev/null
    code=$?
    if [ "$code" -eq 0 ]; then
        printf '%-28s PASS  %4ss\n' "$name" "$(($(date +%s) - start))" | tee -a "$summary"
    else
        failures=$((failures + 1))
        printf '%-28s FAIL  %4ss  (exit %s; last lines below)\n' "$name" "$(($(date +%s) - start))" "$code" | tee -a "$summary"
        tail -n 15 "$out/$name.log" | sed 's/^/    /' | tee -a "$summary"
    fi
}
skip() { printf '%-28s SKIP  %s\n' "$1" "$2" | tee -a "$summary"; }

environment() {
    cat /etc/os-release
    uname -a
    python3 --version
    git -C "$repo" log -1 --format='%H %s'
    dpkg-query -W -f='${Package} ${Version}\n' python3-pydantic python3-yaml pipx sudo 2>&1
    apt-cache policy | head -n 20
    flatpak --version 2>&1 || true
    mise --version 2>&1 || true
}

unit_tests() {
    python3 -m venv "$out/venv" && "$out/venv/bin/pip" install -q -e "${repo}[dev]" && \
        "$out/venv/bin/pytest" -q -p no:cacheprovider --ignore=tests/ui "$repo/tests"
}

lifecycle() {
    python3 -m venv "$out/build" && "$out/build/bin/pip" wheel -q --no-deps -w "$out/dist" "$repo" && \
        tests/e2e/lifecycle.sh "$repo" "$out"/dist/*.whl v0.5.0
}

plan_time() {  # planning with every stack of the catalog, three times; the first run fills nothing persistent
    local home="$out/plan-home" stacks=() id
    for id in $(python3 -c 'import yaml; print(" ".join(s["id"] for s in yaml.safe_load(open("src/workstation_manager/data/catalog.yaml"))["stacks"]))'); do
        stacks+=(--stack "$id")
    done
    WORKSTATION_HOME="$home" PYTHONPATH=src python3 -m workstation_manager profile create everything "${stacks[@]}"
    local TIMEFORMAT="plan took %R s"
    for _ in 1 2 3; do
        time (WORKSTATION_HOME="$home" PYTHONPATH=src python3 -m workstation_manager plan everything >/dev/null || true)
    done
    # Where the time goes: the slowest functions and every command the plan ran, with its duration.
    WORKSTATION_HOME="$home" PYTHONPATH=src python3 - <<'PY'
import cProfile, pstats, subprocess, sys, time
from workstation_manager import system
calls = []
real = subprocess.run
def timed(argv, *args, **kwargs):
    start = time.perf_counter()
    try:
        return real(argv, *args, **kwargs)
    finally:
        calls.append((time.perf_counter() - start, " ".join(argv)[:110]))
system.subprocess.run = timed
from workstation_manager.cli import main
profile = cProfile.Profile()
sys.stdout = open("/dev/null", "w")
profile.runcall(main, ["plan", "everything"])
sys.stdout = sys.__stdout__
print(f"{len(calls)} commands, {sum(c[0] for c in calls):.2f} s in commands; slowest:")
for seconds, line in sorted(calls, reverse=True)[:15]:
    print(f"  {seconds:6.2f} s  {line}")
pstats.Stats(profile).sort_stats("cumulative").print_stats(25)
PY
}

fixtures() {
    rm -f ~/wm-fixtures.tar.gz
    tests/e2e/record-fixtures.sh && cp ~/wm-fixtures.tar.gz "$out/"
}

case "$phase" in
first)
    check 00-environment environment
    check 01-unit-tests unit_tests
    check 02-e2e tests/e2e/run.sh "$repo"
    check 03-upgrade-from-0.1.1 env OLD_REF=v0.1.1 OLD_VERSION=0.1.1 tests/e2e/upgrade.sh "$repo"
    check 04-upgrade-from-0.3.0 env OLD_REF=v0.3.0 OLD_VERSION=0.3.0 tests/e2e/upgrade.sh "$repo"
    check 05-upgrade-from-0.6.0 env OLD_REF=ae992d5 OLD_VERSION=0.6.0 tests/e2e/upgrade.sh "$repo"
    if command -v pipx >/dev/null; then check 06-pipx-lifecycle lifecycle; else skip 06-pipx-lifecycle "pipx not installed"; fi
    check 07-sources-online tests/e2e/sources-online.sh "$repo"
    check 08-plan-time plan_time
    check 09-record-fixtures fixtures
    check 10-roundtrip-export tests/e2e/roundtrip.sh export "$repo" "$HOME/roundtrip.yaml"
    [ -f ~/roundtrip.yaml ] && cp ~/roundtrip.yaml "$out/"
    ;;
second)
    file=${3:?the roundtrip.yaml exported on the first VM}
    check 00-environment environment
    check 11-roundtrip-import tests/e2e/roundtrip.sh import "$repo" "$file"
    ;;
*)
    echo "the first argument is first or second" >&2
    exit 2
    ;;
esac

grep -h "plan took" "$out/08-plan-time.log" 2>/dev/null | sed 's/^/    /' >>"$summary"
result=~/wm-gate-$phase-$host.tar.gz
tar -czf "$result" -C "$out" --exclude=venv --exclude=build --exclude=dist --exclude=plan-home .
rm -rf "$out"
echo
echo "Checks failed: $failures. Send $result"
[ "$failures" -eq 0 ]
