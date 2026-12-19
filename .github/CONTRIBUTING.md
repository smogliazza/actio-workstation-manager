# Contributing

Thank you for helping. Open an issue before large changes so the approach can be agreed first.

## License of contributions
Workstation Manager is licensed under the [MIT License](../LICENSE). By submitting a contribution you agree that it
is licensed under the same terms (inbound = outbound). There is no contributor license agreement.
Only submit work you have the right to license this way; do not copy code, recipes or assets from other projects
without checking their license (see [docs/THIRD_PARTY.md](../docs/THIRD_PARTY.md)).

## Workflow
- Branch from `main`, open a pull request, use [conventional commits](https://www.conventionalcommits.org/).
- Before pushing: `pip install -e '.[dev]'`, then `pytest`, `ruff check .`, `ruff format --check .` and `mypy`.
  CI runs the same checks on Python 3.13 and 3.14 and builds the package.
- Significant design choices get a decision record in [docs/decisions/](../docs/decisions/README.md).
- `tests/e2e/run.sh` installs packages: run it only in a disposable VM.

## Catalog additions
- Run `workstation check-catalog` on changed files. Catalogs outside this repository: see
  [catalog sources](../docs/guides/catalog-sources.md).
- List a release only after testing the entry on it.
- No scripts, commands or third-party repositories.
- Note the software's license and where it comes from in the pull request.
