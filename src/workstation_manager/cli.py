"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import __version__
from . import document as doc
from .catalog import Component, Stack, check_catalog
from .errors import EXIT_BLOCKED, EXIT_EXECUTION, EXIT_INPUT, Finding, WorkstationError, has_errors
from .service import Plan, Service


def _emit(args: argparse.Namespace, data: Any, lines: Sequence[str]) -> None:
    print(json.dumps(data, indent=2) if args.json else "\n".join(lines))


def _findings(findings: list[Finding]) -> list[str]:
    lines = []
    for f in findings:
        lines.append(f"{f.severity.upper()} [{f.code}] {f.message}")
        if f.remedy:
            lines.append(f"    fix: {f.remedy}")
    return lines


def _confirm(question: str) -> None:
    try:
        answer = input(f"{question} Type 'yes' to continue: ")
    except EOFError:
        answer = ""
    if answer.strip() != "yes":
        raise WorkstationError("aborted", "nothing was changed", EXIT_BLOCKED)


def _check_catalog(args: argparse.Namespace) -> int:
    result = check_catalog(args.paths)
    lines = [
        f"Checked {len(result.files)} file(s): {len(result.components)} component(s), {len(result.stacks)} stack(s)"
    ]
    lines += [f"ERROR {p}" for p in result.problems]
    if result.root:
        lines.append("Needs the root grant (users must add the source with --allow-root):")
        lines += [f"  {cid}: {', '.join(needs)}" for cid, needs in sorted(result.root.items())]
    lines.append("Catalog is valid." if result.ok else "Catalog is not valid.")
    _emit(args, {**asdict(result), "ok": result.ok}, lines)
    return 0 if result.ok else EXIT_INPUT


def _source(args: argparse.Namespace, service: Service) -> int:
    """Remote catalog sources (decisions 0040, 0041). Adding, updating and granting root always ask first."""
    action = args.action
    if action == "list":
        rows = service.catalog_sources()
        lines = [
            f"{r['name']:16} {r['commit'][:12]}  {'root allowed' if r['allow_root'] else 'user only':12}  "
            f"{len(r['files'])} file(s)  updated {r['updated']}\n{'':16} {r['url']} ({r['path']}/)"
            for r in rows
        ] or ["No catalog sources. Add one with: workstation source add NAME URL --commit SHA"]
        lines += [f"WARNING [{p.code}] {p.message}" for p in service.catalog.problems]
        _emit(args, rows, lines)
        return 0
    if action == "remove":
        _confirm(f"Forget catalog source {args.name!r}? Installed software is not removed.")
        service.remove_source(args.name)
        print("Source removed.")
        return 0
    if action == "update":
        existing = {r["name"]: r for r in service.catalog_sources()}.get(args.name)
        if existing is None:
            raise WorkstationError("source_unknown", f"no catalog source named {args.name!r}")
        grant = True if args.allow_root else False if args.revoke_root else None
        pending = service.prepare_source(args.name, existing["url"], args.commit, existing["path"], grant)
    else:
        if args.name in {r["name"] for r in service.catalog_sources()}:
            raise WorkstationError("source_exists", f"{args.name!r} exists; use 'workstation source update'")
        pending = service.prepare_source(args.name, args.url, args.commit, args.path, args.allow_root)
    print("\n".join(pending.summary()))
    print("Catalogs contain no commands: components name packages from your configured sources, shown in every plan.")
    _confirm("Use this catalog source?")
    service.save_source(pending)
    print("Saved. Nothing was installed; plan a profile to use its components.")
    return 0


def _proposal_lines(proposal: Any) -> list[str]:
    """A capture proposal for review (decision 0043): what goes in, through which stack, which settings, and notes."""
    lines = [f"Profile {proposal.profile.metadata.name!r} would contain:"]
    for ref in proposal.profile.stacks:
        extra = [f"with {', '.join(ref.include)}"] if ref.include else []
        extra += [f"without {', '.join(ref.exclude)}"] if ref.exclude else []
        lines.append(f"  stack     {ref.id}" + (f" ({'; '.join(extra)})" if extra else ""))
    for row in proposal.components:
        how = f"in stack {row['stack']}" if row["stack"] else "component"
        lines.append(f"  {row['component']:22} {row['method']:7} {row['ownership']:16} {how}")
    if proposal.settings:
        lines.append("Settings, as they are now:")
        lines += [f"  {s['component']}.{s['parameter']}: {s['value']}" for s in proposal.settings]
    lines += [f"Note: {n}" for n in proposal.notes]
    return lines


def _custom(source: str) -> str:
    if source == "bundled":
        return ""
    return f"  (catalog source {source[7:]})" if source.startswith("remote:") else f"  (custom catalog: {source})"


def _plan_lines(plan: Plan) -> list[str]:
    lines = [f"Plan for {plan.profile}"]
    requested = {(o.method, o.package): o for o in plan.operations}
    pruned = {(o.method, o.package) for o in plan.removals}
    for change in plan.changes:
        op = requested.get((change.method, change.package))
        if (change.method, change.package) in pruned:
            extra = "  (no longer requested)"
        else:
            extra = "  (dependency)" if op is None else _custom(op.source)
        lines.append(f"  {change.action:8} {change.method:7} {change.package} {change.version}{extra}")
    if not plan.changes and not plan.blocked:
        lines.append("  nothing to install or remove" if plan.prune else "  nothing to install")
    lines += [f"  set      {s.module:11} {s.key}: {s.before} -> {s.after}" for s in plan.settings]
    lines += [f"  restore  settings Workstation Manager changed for {c}" for c in plan.restores]
    if plan.adopt:
        lines.append("Already installed; apply records these as preexisting (never removed by Workstation Manager):")
        lines += [f"  {o.component} {o.version}" + _custom(o.source) for o in plan.adopt]
    if plan.settings_adopt:
        lines.append("Already set as wanted; apply records these as preexisting (never restored):")
        lines += [f"  {s.module} {s.key}: {s.after}" for s in plan.settings_adopt]
    lines += [f"  deferred: {d}" for d in plan.deferred]
    lines += _findings(plan.findings)
    if plan.blocked:
        lines.append("Plan is blocked.")
    else:
        lines += [
            f"{label} are changed as root (through sudo)." if label.endswith(" settings")
            else f"{label} packages run their maintainer scripts as root."
            for label in plan.privileged
        ]  # fmt: skip
        remote: dict[str, list[str]] = {}
        for op in plan.operations:
            if op.source.startswith("remote:"):
                remote.setdefault(op.source[7:], []).append(f"{op.method} {op.package}")
        lines += [f"From catalog source {name}: {', '.join(items)}" for name, items in sorted(remote.items())]
        lines.append(f"Plan id: {plan.plan_id}   apply with: workstation apply {plan.plan_id}")
    return lines


def _report(args: argparse.Namespace, service: Service, profile: doc.Profile) -> int:
    selection, rows = service.preview(profile)
    compatibility = service.compatibility(profile)
    data = {
        "components": rows,
        "findings": [asdict(f) for f in selection.findings],
        "compatibility": [asdict(c) for c in compatibility],
    }
    lines = [f"Profile: {profile.metadata.name}"]
    if profile.metadata.description:
        lines.append(profile.metadata.description)
    lines += [f"  {r['component']:20} {r['method']:7} {r['status']:9} {r['installed']}" for r in rows]
    if problems := [c for c in compatibility if c.kind not in ("ok", "deferred")]:
        lines.append("Compatibility with this machine:")
        lines += [f"  {c.component:20} {c.kind:21} {c.detail}" for c in problems]
    lines += _findings(selection.findings)
    _emit(args, data, lines)
    return EXIT_BLOCKED if has_errors(selection.findings) else 0


def _profile_arg(service: Service, value: str) -> doc.Profile:
    """An existing file is read as a profile document; anything else is a saved profile name."""
    path = Path(value)
    return doc.read_profile(path) if path.is_file() else service.get_profile(value)


def _profile(args: argparse.Namespace, service: Service) -> int:
    action = args.action
    if action == "validate":
        profile = doc.read_profile(args.file)
        _emit(args, {"valid": True, "name": profile.metadata.name}, [f"valid: {profile.metadata.name}"])
    elif action == "inspect":
        return _report(args, service, doc.read_profile(args.file))
    elif action == "import":
        profile, left = service.select_profile(
            doc.read_profile(args.file), args.only, args.exclude, args.without_settings, args.drop_incompatible
        )
        code = _report(args, service, profile)
        if left:
            print("Left out:\n" + "\n".join(f"  {what}: {why}" for what, why in left), file=sys.stderr)
        name = service.save_profile(profile, args.name, args.replace)
        print(f"Saved as {name!r}. The system was not changed.", file=sys.stderr)
        return code
    elif action == "compare":
        left_profile, right_profile = _profile_arg(service, args.left), _profile_arg(service, args.right)
        differences = service.compare(left_profile, right_profile)
        lines = [f"  {d.where}: {d.left} -> {d.right}" for d in differences]
        _emit(args, [asdict(d) for d in differences], ["Intent differs:", *lines] if lines else ["Same intent."])
        return EXIT_BLOCKED if differences else 0
    elif action == "export":
        profile, omitted = service.export_with_omissions(args.name, not args.no_resolution, args.include_personal)
        if flagged := doc.sensitive_findings(profile):
            print(
                f"WARNING: name/description may contain: {', '.join(flagged)}\n"
                f"  name: {profile.metadata.name}\n  description: {profile.metadata.description}",
                file=sys.stderr,
            )
            _confirm("Export anyway?")
        if profile.resolution:
            print("Note: the file includes installed versions (--no-resolution omits them).", file=sys.stderr)
        doc.write_profile(profile, args.output, args.force)
        print(f"Exported to {args.output}")
        if omitted:
            print(
                f"Left out of the file (personal or secret): {', '.join(omitted)}.\n"
                "Whoever imports it adds their own values; --include-personal keeps personal ones.",
                file=sys.stderr,
            )
    elif action == "create":
        name = service.create_profile(args.name, args.stack, args.component, args.include, args.replace)
        print(f"Saved {name!r}. Next: workstation plan {name!r}")
    elif action == "list":
        names = service.store.profile_names()
        _emit(args, names, names or ["no saved profiles"])
    elif action == "show":
        print(doc.dump_profile(service.shown_profile(args.name), "json" if args.json else "yaml"), end="")
    elif action == "delete":
        service.get_profile(args.name)
        service.store.delete_profile(args.name)
        print("Profile deleted. No software was removed.")
    return 0


def _run(args: argparse.Namespace) -> int:
    if args.command == "profile" and args.action == "validate":
        return _profile(args, None)  # type: ignore[arg-type]  # works without a Debian system
    if args.command == "check-catalog":
        return _check_catalog(args)  # needs no state folder (decision 0042)
    if args.command == "desktop":
        return _desktop(args)  # needs no state folder
    service = Service(catalog_dirs=args.catalog)
    command = args.command
    if command == "profile":
        return _profile(args, service)
    if command == "init":
        name = service.create_profile(args.name, ["cli-essentials"], [], replace=False)
        print(f"Created starter profile {name!r}. Next: workstation plan {name!r}")
    elif command == "catalog":
        catalog = service.catalog
        if args.show:
            item: Component | Stack | None = catalog.components.get(args.show) or catalog.stacks.get(args.show)
            if item is None:
                raise WorkstationError("component_unknown", f"not in the catalog: {args.show}")
            shown = item.model_dump(mode="json")
            if isinstance(item, Component):
                shown["license"] = item.license_text()
                shown["source"] = catalog.sources.get(item.id, "bundled")
            print(json.dumps(shown, indent=2))
        else:
            data = {"stacks": sorted(catalog.stacks), "components": sorted(catalog.components)}
            lines = ["Stacks:"] + [f"  {s.id:22} {s.name}" for s in catalog.stacks.values()]
            lines += ["Components:"] + [
                f"  {c.id:22} {c.category:17} {c.name}"
                for c in sorted(catalog.components.values(), key=lambda c: (c.category, c.id))
            ]
            _emit(args, data, lines)
    elif command == "source":
        return _source(args, service)
    elif command == "plan":
        plan = service.build_plan(args.name, args.prune)
        _emit(args, plan.to_dict(), _plan_lines(plan))
        return EXIT_BLOCKED if plan.blocked else 0
    elif command == "apply":
        plan = service.load_plan(args.plan_id)
        print("\n".join(_plan_lines(plan)))
        if plan.operations or plan.adopt or plan.settings or plan.settings_adopt or plan.removals or plan.restores:
            _confirm("Apply this plan?")
        service.apply(args.plan_id)
        print("Done.")
        for pending in plan.deferred:
            print(f"Still pending: {pending}")
    elif command == "remove":
        changes = service.removal(args.component)
        for change in changes:
            print(f"  remove {change.method} {change.package}")
        restoring = service.restorations(args.component)
        for line in restoring:
            print(f"  restore {line}")
        if changes:
            _confirm("Remove? Configuration and data are kept.")
        else:
            print("The package was installed before Workstation Manager and stays installed.")
            _confirm("Restore these settings?")
        for warning in service.remove(args.component):
            print(f"  left as is: {warning}", file=sys.stderr)
        print("Removed." if changes else "Settings restored.")
    elif command == "inspect":
        env = service.inspect()
        lines = [f"{c['component']:22} {c['ownership']:16} {c['status']:9} {c['version']}" for c in env["components"]]
        lines.append(f"{len(env['unrecognized'])} other explicitly installed packages are not in the catalog")
        if args.all:
            lines += [f"  {u}" for u in env["unrecognized"]]
        _emit(args, env, lines)
    elif command == "capture":
        include = args.include
        if not include:
            present = [c for c in service.inspect()["components"] if c["status"] == "installed"]
            for number, item in enumerate(present, 1):
                print(f"{number:3}. {item['component']:22} {item['ownership']}")
            try:
                reply = input("Numbers to include (space separated, empty cancels): ")
                include = [present[int(n) - 1]["component"] for n in reply.split() if int(n) > 0]
            except (ValueError, IndexError, EOFError) as exc:
                raise WorkstationError("nothing_selected", "invalid selection; nothing saved") from exc
        proposal = service.capture_proposal(args.name, include, args.with_personal, not args.no_stacks)
        if args.dry_run and args.json:
            shown_proposal = {
                "document": json.loads(doc.dump_profile(proposal.profile, "json")),
                "components": proposal.components,
                "settings": proposal.settings,
                "notes": proposal.notes,
            }
            print(json.dumps(shown_proposal, indent=2))
            return 0
        print("\n".join(_proposal_lines(proposal)))
        if args.dry_run:
            return 0
        _confirm(f"Save this as profile {args.name!r}?")
        name = service.save_proposal(proposal, args.replace)
        print(f"Saved {name!r}. Nothing was installed. Next: workstation plan {name!r}")
    elif command == "diff":
        findings = service.diff(args.name)
        _emit(args, [asdict(f) for f in findings], _findings(findings) or ["no drift"])
        return EXIT_BLOCKED if findings else 0
    elif command == "doctor":
        findings = service.doctor()
        lines = _findings(findings) or ["no problems found"]
        if args.report:
            service.write_report(args.report, findings, args.force)
            lines.append(
                f"Report written to {args.report}. Personal data was removed automatically; review it before sharing."
            )
        _emit(args, [asdict(f) for f in findings], lines)
        return EXIT_BLOCKED if has_errors(findings) else 0
    elif command == "history":
        rows = service.store.history()
        _emit(args, rows, _history(rows) or ["empty"])
    elif command == "gui":
        from .web import serve

        serve(service, args.port, browser=not args.no_browser)
    return 0


def _desktop(args: argparse.Namespace) -> int:
    from . import desktop

    if args.action == "install":
        path, argv = desktop.install()
        data: dict[str, Any] = {"installed": str(path), "command": argv}
        lines = [
            f"Launcher written to {path}; it runs: {' '.join(argv)}",
            "Run this command again if Workstation Manager moves (for example after reinstalling it elsewhere).",
        ]
    else:
        removed = desktop.remove()
        data = {"removed": str(removed) if removed else None}
        lines = [f"Removed {removed}" if removed else "No launcher installed."]
    _emit(args, data, lines)
    return 0


def _ids(value: str) -> list[str]:
    return [v for v in value.split(",") if v]


EXAMPLES = """examples:
  workstation profile create dev --stack cli-essentials   compose a profile
  workstation plan dev                                     see what would change (read-only)
  workstation apply PLAN_ID                                apply it (asks first; sudo for APT)
  workstation diff dev                                     drift, with a suggested fix for each finding
  workstation profile export dev -o dev.yaml               share it (personal values left out)
  workstation gui                                          the same in your browser

Guides: docs/guides/getting-started.md and troubleshooting.md in the repository."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="workstation",
        description="Declarative Linux workstation provisioning",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXAMPLES,
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--catalog", type=Path, action="append", default=[], help="extra local catalog directory")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create a starter profile")
    init.add_argument("name", nargs="?", default="my-workstation")
    sub.add_parser("catalog", help="browse the catalog").add_argument("show", nargs="?")

    profiles = sub.add_parser("profile", help="manage, import and export profiles")
    actions = profiles.add_subparsers(dest="action", required=True)
    for name in ("validate", "inspect", "import"):
        p = actions.add_parser(name)
        p.add_argument("file", type=Path)
        if name == "import":
            p.add_argument("--name")
            p.add_argument("--replace", action="store_true")
            p.add_argument(
                "--only", type=_ids, action="extend", default=[], help="stacks or components to keep (comma-separated)"
            )
            p.add_argument(
                "--exclude", type=_ids, action="extend", default=[], help="stacks or components to leave out"
            )
            p.add_argument("--without-settings", action="store_true", help="leave out every setting")
            p.add_argument(
                "--drop-incompatible", action="store_true", help="leave out what cannot be installed on this machine"
            )
    compare = actions.add_parser("compare", help="compare the intent of two profiles (saved names or files)")
    compare.add_argument("left")
    compare.add_argument("right")
    export = actions.add_parser("export")
    export.add_argument("name")
    export.add_argument("-o", "--output", type=Path, required=True, help=".yaml or .json")
    export.add_argument("--no-resolution", action="store_true")
    export.add_argument(
        "--include-personal", action="store_true", help="also export personal values such as the Git name and e-mail"
    )
    export.add_argument("--force", action="store_true")
    create = actions.add_parser("create")
    create.add_argument("name")
    create.add_argument("--stack", action="append", default=[])
    create.add_argument("--component", action="append", default=[])
    create.add_argument("--include", action="append", default=[], help="optional stack member")
    create.add_argument("--replace", action="store_true")
    actions.add_parser("list")
    actions.add_parser("show").add_argument("name")
    actions.add_parser("delete").add_argument("name")

    checker = sub.add_parser("check-catalog", help="validate catalog files for publishing (no state, no network)")
    checker.add_argument("paths", nargs="+", type=Path, metavar="PATH", help="catalog file or folder")
    source = sub.add_parser("source", help="remote catalog sources (Git, pinned to a commit)")
    source_actions = source.add_subparsers(dest="action", required=True)
    add = source_actions.add_parser("add", help="add a catalog from a Git repository at a commit")
    add.add_argument("name")
    add.add_argument("url", help="https://… or an absolute path")
    add.add_argument("--commit", required=True, help="full 40-character commit id")
    add.add_argument("--path", default="catalog", help="folder with the catalog files (default: catalog)")
    add.add_argument("--allow-root", action="store_true", help="allow its APT packages and root settings")
    update = source_actions.add_parser("update", help="move a source to another commit (shows what changes)")
    update.add_argument("name")
    update.add_argument("--commit", required=True)
    grant = update.add_mutually_exclusive_group()
    grant.add_argument("--allow-root", action="store_true")
    grant.add_argument("--revoke-root", action="store_true")
    source_actions.add_parser("list")
    source_actions.add_parser("remove").add_argument("name")
    plan_parser = sub.add_parser("plan", help="show what would change")
    plan_parser.add_argument("name")
    plan_parser.add_argument(
        "--prune", action="store_true", help="also remove what Workstation Manager installed and is no longer requested"
    )
    sub.add_parser("apply", help="execute an approved plan").add_argument("plan_id")
    sub.add_parser("remove", help="remove a component we installed").add_argument("component")
    sub.add_parser("inspect", help="inspect this machine").add_argument("--all", action="store_true")
    capture = sub.add_parser("capture", help="create a profile from installed software (shown before saving)")
    capture.add_argument("name")
    capture.add_argument("--include", type=_ids, default=[], help="comma-separated component ids")
    capture.add_argument("--replace", action="store_true")
    capture.add_argument("--with-personal", action="store_true", help="also keep personal values (name, e-mail)")
    capture.add_argument("--no-stacks", action="store_true", help="list components instead of proposing stacks")
    capture.add_argument("--dry-run", action="store_true", help="show the proposal and save nothing")
    sub.add_parser("diff", help="report drift (read-only)").add_argument("name")
    doctor = sub.add_parser("doctor", help="check the environment")
    doctor.add_argument("--report", type=Path, metavar="FILE", help="also write a diagnostic report to share")
    doctor.add_argument("--force", action="store_true", help="overwrite FILE")
    sub.add_parser("history", help="operation history")
    gui = sub.add_parser("gui", help="local web interface (opens your browser)")
    gui.add_argument("--port", type=int, default=8765)
    gui.add_argument("--no-browser", action="store_true", help="only print the link (for example over SSH)")
    launcher = sub.add_parser("desktop", help="add or remove the application menu entry for the GUI")
    launcher.add_argument("action", choices=["install", "remove"])
    return parser


def _history(rows: list[dict[str, Any]]) -> list[str]:
    lines = []
    for r in rows:
        lines.append(f"{r['at']} {r['action']:7} {r['detail']} {r['outcome']}")
        for o in r["operations"]:
            versions = (
                o["version_after"]
                if o["action"] == "adopt"
                else f"{o['version_before'] or '-'} -> {o['version_after'] or '-'}"
            )
            lines.append(f"    {o['action']:8} {o['method']:8} {o['package']} {versions}  {o['outcome']}")
    return lines


def _fail(args: argparse.Namespace, exc: WorkstationError) -> int:
    if args.json:
        print(json.dumps({"error": exc.code, "message": exc.message}))
    else:
        print(f"error [{exc.code}]: {exc.message}", file=sys.stderr)
    return exc.exit_code


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("error [running_as_root]: run as your user; sudo is requested only when needed", file=sys.stderr)
        return EXIT_INPUT
    try:
        return _run(args)
    except WorkstationError as exc:
        return _fail(args, exc)
    except (OSError, sqlite3.Error) as exc:
        # Environment problems (permissions, full disk, locked database) are reported, not dumped as tracebacks.
        return _fail(args, WorkstationError("system_error", f"{type(exc).__name__}: {exc}", EXIT_EXECUTION))
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
