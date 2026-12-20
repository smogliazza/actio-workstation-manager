# Security model

Status: implemented in 0.1.0 unless [current status](../project/current-status.md) says otherwise

## Trust

| Input | Trust | Control |
|---|---|---|
| Imported profile | Untrusted | Strict parsing; ids only; no commands, URLs, repositories or package names acted on |
| Resolution snapshot | Untrusted | Display and comparison only |
| Bundled catalog | Trusted through code review | Schema validation, restricted fields |
| Local custom catalog | Trusted by explicit user choice | Same schema; cannot redefine a bundled package; source file shown in previews and plans |
| Remote catalog source (0.5.0) | Untrusted until added; root only if granted | Pinned commit; Git without user configuration, hooks or checkout, https/file only; files copied with SHA-256 checked on every load; cannot shadow earlier catalogs; APT installs and root settings refused in planning and apply unless added with `--allow-root`; shown as `catalog source name@commit` in previews, plans and the GUI ([guide](../guides/catalog-sources.md)) |
| APT sources and packages | Trusted as the OS already trusts them | Maintainer scripts run as root; the plan says so |

A hostile profile can still ask for unwanted but legitimate catalog software, so the full plan and confirmation are mandatory.
A hostile catalog source can offer harmful archive packages under friendly names; without the root grant it cannot
cause any root operation, and with it every package is still listed, with its source, before apply.

## Privilege
- The application runs as the user and refuses to run as root.
- Only the APT execute step elevates, through `sudo` with an argument list. Ubuntu 26.04 uses `sudo-rs` by default, so test against it.
- The diagnostic report (`doctor --report`) removes the home directory, user and host names, e-mail addresses,
  tokens, URL credentials, `password=`-style values and private keys, and is written with mode 0600. Removal is
  heuristic, so the command and the file tell the user to review it before sharing.
- APT runs non-interactively and keeps configuration files the administrator changed (`--force-confdef
  --force-confold`, decision 0029); the package's new version is left beside them as `*.dpkg-dist`.
- Unattended `--yes` is out of the MVP.
- The GUI never applies (decision 0039); a narrower polkit helper for applying from it is reconsidered after 1.0.

## Argument safety
Package names come from the catalog, match the pattern in the [catalog spec](../specs/catalog.md), and are confirmed to exist exactly before use (APT otherwise may treat input as a glob or regex). `+`/`-` suffixes can change an install into a removal; `--no-remove` is the second barrier.

## Secrets and privacy
See [portability spec](../specs/portability.md) section 7. Logs are local, mode 0600, and do not dump the environment. No telemetry.
Setting values (decision 0033): plans, history, logs and the web page show personal and secret values masked; the
database keeps only a fingerprint of the values Workstation Manager wrote, plus the previous value of public and
personal settings for restore; the diagnostic report counts settings and never lists them.

## Not defended against
A compromised user account, APT source or machine administrator.

## Web interface
Binds 127.0.0.1, checks the Host header (against DNS rebinding), requires the random per-run token on every API call
(`X-WS-Token`; the token travels in the URL fragment, which browsers do not send to servers or in `Referer`), and
sends a CSP that allows only its own scripts and styles (no inline code), no framing, no forms to elsewhere. Pages
insert every value as text, never as HTML. Only a fixed list of package files is served. API requests are strict
models (decision 0038); there is no action that applies a plan or removes a component (decision 0039), so even a
compromised page cannot change the system: it can save, import and delete profiles in local state. Run logs are
opened only by run id, from names Workstation Manager wrote, inside its logs folder. Profiles shown for editing
mask secret values; saving the mask back keeps the stored value.

## mise (experimental)
Installs language runtimes per user (no sudo) with the `mise` program from the Ubuntu archive; no third-party APT
repository is added. mise downloads runtimes from their upstream projects and checks them as it does by itself: that
trust is the user's choice when they pick `method: mise`, and plans say the method is experimental. Tool names and
versions are checked against strict patterns (`node`, `22.12.0`) before they reach `mise use --global`.

## Flatpak (experimental)
Installs per user from a Flathub remote the user configured. Plans cannot list the runtimes Flatpak adds.
Not verified against real Flatpak and not part of the supported feature matrix
([0022](../decisions/0022-flatpak-experimental.md)).
