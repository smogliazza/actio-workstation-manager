#!/usr/bin/env bash
# Records real command output for the adapter and module contract tests. It installs and removes nothing on the
# system: Git and mise outputs are recorded with HOME set to a temporary directory (mise downloads one Node.js
# release there). Run on the test VM as your user; it writes ~/wm-fixtures.tar.gz to send back. The files contain
# the VM user's name and home directory (getent), and no other personal data.
# Usage: tests/e2e/record-fixtures.sh
set -uo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this as your user, without sudo: it records what your user sees." >&2; exit 1; }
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

# 0.3.0: configuration modules and the archive packages they rely on.
rec apt-cache-policy-zsh apt-cache policy zsh
rec apt-cache-policy-fish apt-cache policy fish
rec apt-cache-policy-mise apt-cache policy mise
rec etc-shells cat /etc/shells
rec id-un id -un
rec getent-passwd getent passwd "$(id -un)"
scratch=$(mktemp -d)
rec git-version git --version
rec git-get-unset env HOME="$scratch" git config --global --get init.defaultBranch
env HOME="$scratch" git config --global --replace-all init.defaultBranch main
env HOME="$scratch" git config --global --replace-all alias.lg "log --oneline --graph"
rec git-get-set env HOME="$scratch" git config --global --get init.defaultBranch
rec git-get-alias env HOME="$scratch" git config --global --get alias.lg
rec git-unset-missing env HOME="$scratch" git config --global --unset-all user.email
# 0.6.0: capture reads aliases; the default-editor module relies on these program paths and select-editor's file.
rec git-get-regexp-alias env HOME="$scratch" git config --global --get-regexp '^alias\.'
rec git-get-regexp-none env HOME="$scratch" git config --global --get-regexp '^nosuchsection\.'
rec apt-cache-policy-nano apt-cache policy nano
rec apt-cache-policy-vim apt-cache policy vim
rec apt-cache-policy-neovim apt-cache policy neovim
rec dpkg-l-nano dpkg -L nano
rec selected-editor-home sh -c 'cat ~/.selected_editor 2>/dev/null || echo "(no ~/.selected_editor)"'
if command -v mise >/dev/null; then
  rec mise-version mise --version
  rec mise-ls-empty env HOME="$scratch" mise ls --global --json
  rec mise-ls-remote-node env HOME="$scratch" mise ls-remote node
  rec mise-ls-remote-unknown env HOME="$scratch" mise ls-remote nosuchtool-wm
  rec mise-use env HOME="$scratch" mise use --yes --global node@22
  rec mise-ls-installed env HOME="$scratch" mise ls --global --json
  rec mise-unuse env HOME="$scratch" mise unuse --yes --global node
else
  echo "mise is not installed: mise outputs not recorded" | tee "$out/mise-missing.txt"
fi
rm -rf "$scratch"
tar -czf ~/wm-fixtures.tar.gz -C "$out" .
rm -rf "$out"
echo "Wrote ~/wm-fixtures.tar.gz"
