# Known issues

Every issue 1.0.0 ships with, **accepted by the owner on 2026-12-19** (criterion 16, decision 0050). The
[1.0 quality gate](verification/1.0-quality-gate.md) findings were fixed or added here. Severity uses the security review's scale; none is High or Critical.

| # | Area | Issue | Severity | Workaround or plan |
|---|---|---|---|---|
| K1 | Verification | Ubuntu Studio 26.04 was not run on a VM, and the GUI was not checked by hand with the keyboard only or a screen reader (the browser tests check names, focus and announcements) | Low | Studio is not in the supported list; a manual accessibility pass after 1.0 |
| K2 | Flatpak | Experimental, outside the 1.0 promise (0049); plans do not list the runtimes it pulls in; `remove` leaves shared runtimes; repeated `lseek error in child setup` messages during installs (cosmetic) | Low | `flatpak uninstall --user --unused` reclaims space |
| K3 | mise | Experimental, outside the 1.0 promise (0049); Ubuntu 26.04's archive does not carry mise, so its runtimes are deferred there | Low | Install mise yourself, then plan again |
| K4 | Versions | Constraints compare upstream versions; only the APT candidate is considered; no downgrades | Low | Pin with your own APT preferences if needed |
| K5 | Catalogs | A custom catalog cannot redefine a bundled package; extending a bundled entry to another release needs a change to the bundled catalog | Low | Contribute the entry |
| K6 | Privacy | Detection of secrets in profile names and descriptions is heuristic | Low | Do not put secrets in names or descriptions |
| K7 | GUI | The local server answers one request at a time; a local process can hold it for up to 30 s (review S5) | Info | Restart `workstation gui` |
| K8 | Inspect | `inspect` runs `flatpak list` twice (state and capture candidates) | Info | None needed |
| K9 | Desktop launcher | Points to the absolute path of the installed program; moving the installation breaks it | Info | `workstation desktop install` again |
| K11 | Drift | `diff` and `plan --prune` treat the named profile as the whole machine's intent: software another of your profiles installed is reported as `no_longer_requested` (a warning) and pruned with `--prune` | Low | Keep one profile per machine, or combine profiles before pruning |
| K12 | Performance | A plan is as slow as APT's simulation of it: about 6 s on a VM for a profile with all ten stacks (Workstation Manager's own part is about 0.3 s) | Info | None needed |
| K10 | Platform | Only Ubuntu 26.04 amd64; other releases are reported as `platform_incompatible` by design | Info | None for 1.0 |
