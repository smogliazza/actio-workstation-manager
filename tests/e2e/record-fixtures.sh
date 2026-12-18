#!/usr/bin/env bash
# Records real package-manager output for the adapter contract tests. Read-only: it installs and removes nothing.
# Run on the test VM as your user; it writes ~/wm-fixtures.tar.gz to send back.
# Usage: tests/e2e/record-fixtures.sh
set -uo pipefail
out=$(mktemp -d)
export LC_ALL=C
rec() {  # rec NAME COMMAND...: stdout+stderr and exit code
  local name=$1; shift
  { "$@" 2>&1; echo "exit $?"; } >"$out/$name.txt"
}
rec os-release cat /etc/os-release
rec apt-version apt-get --version
# shellcheck disable=SC2016  # dpkg-query expands these itself
rec dpkg-query dpkg-query -W '-f=${Package}\t${db:Status-Abbrev}\t${Version}\n' jq ripgrep no-such-package
rec apt-cache-policy-installed apt-cache policy jq
rec apt-cache-policy-absent apt-cache policy ripgrep
rec apt-cache-policy-unknown apt-cache policy no-such-package
rec apt-simulate-install apt-get --simulate install --no-remove --no-install-recommends ripgrep
rec apt-simulate-remove apt-get --simulate remove jq
rec apt-mark-showmanual apt-mark showmanual
if command -v flatpak >/dev/null; then
  rec flatpak-version flatpak --version
  rec flatpak-remotes-user flatpak remotes --user --columns=name
  rec flatpak-remotes-system flatpak remotes --system --columns=name
  rec flatpak-list flatpak list --app --columns=application,version
  rec flatpak-remote-info-found flatpak remote-info --user flathub com.usebruno.Bruno
  rec flatpak-remote-info-unknown flatpak remote-info --user flathub org.example.DoesNotExist
  for app in com.visualstudio.code io.dbeaver.DBeaverCommunity com.getpostman.Postman com.usebruno.Bruno; do
    rec "flatpak-license-$app" flatpak remote-info --user flathub "$app"  # includes the License line
  done
fi
tar -czf ~/wm-fixtures.tar.gz -C "$out" .
rm -rf "$out"
echo "Wrote ~/wm-fixtures.tar.gz"
