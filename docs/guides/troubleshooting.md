# Troubleshooting

Every error has a code in brackets, for example `error [plan_stale]`. `--json` prints it as `{"error": …}`.

| Code or message | What it means | What to do |
|---|---|---|
| `running_as_root` | Started with sudo or as root | Run it as your user; it asks for sudo only for APT |
| `store_unavailable` | The data folder cannot be used | Check the permissions of `~/.local/share/workstation-manager`, or set `WORKSTATION_HOME` |
| `platform_incompatible` | A component is not listed for this distribution or release | 1.0 supports Ubuntu 26.04 amd64; on another release the plan is blocked by design |
| "APT has no package lists" / lists N days old | APT's package information is missing or old | `sudo apt update`, then plan again |
| `package_unavailable` | APT has no candidate for the package | `sudo apt update`; check that the archive component (universe) is enabled |
| `apt_blocked` | APT's simulation failed (held or broken packages, a lock) | Read the APT message shown; `sudo dpkg --configure -a` after an interrupted install |
| `plan_stale` | The system or profile changed after the plan was made | `workstation plan NAME` again and apply the new plan |
| `busy` | Another apply or remove is running | Wait for it; if none is running, the lock is released when its process ends |
| `not_removable` | Removing would touch software Workstation Manager did not install, or more than the component | Remove it with APT yourself if you really want to; `workstation diff` explains why |
| `catalog_not_trusted_for_root` | A community catalog asks for something that runs as root without your grant | Review the source; `workstation source add … --allow-root` only if you trust it |
| `catalog_source_unreachable` | A catalog source could not be fetched | Check the network; `workstation source list` shows the last good copy still in use |
| `parse_error`, `schema_invalid` | An imported file is not a valid profile | `workstation profile validate FILE` shows where |
| `port_unavailable` | The GUI port is taken | `workstation gui --port 8766` |
| `file_exists` | Refusing to overwrite a file | Choose another name, or pass `--force` where the command offers it |

## Reporting a problem
    workstation doctor --report report.json

The report has the versions, checks and recent runs, with personal data removed automatically. Read it before
sharing it, then attach it to an issue.
