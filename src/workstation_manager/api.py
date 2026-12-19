"""The local API between the GUI and the services, version 1 (decision 0038).

Every action has a strict request model and a response model; `handle` validates the request, calls `Service` and
validates the answer. These models are the GUI's contract: they are separate from the document, domain and database
models, and `schemas/gui-api-v1.schema.json` is generated from them. Nothing here applies a plan or removes a
component (decision 0039).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import document as doc
from .catalog import Component, root_needs
from .errors import WorkstationError
from .service import Service

API_VERSION = 1
Name = Annotated[str, Field(min_length=1, max_length=80)]
Id = Annotated[str, Field(pattern=doc.ID_PATTERN)]
Ids = Annotated[list[Id], Field(max_length=500)]
Format = Literal["yaml", "json"]
Text = Annotated[str, Field(max_length=doc.MAX_BYTES)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Request(Model):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


# -- requests -------------------------------------------------------------------------------------------------------


class Empty(Request):
    pass


class NameRequest(Request):
    name: Name


class CreateRequest(Request):
    name: Name
    stacks: Ids = []
    include: Ids = []
    components: Ids = []


class CaptureRequest(Request):
    name: Name
    components: Ids
    with_personal: bool = False  # keep personal values (decision 0043); secrets are never captured
    stacks: bool = True  # propose stacks whose required members are all selected


class DocumentRequest(Request):
    text: Text
    format: Format = "yaml"


class PlanRequest(NameRequest):
    prune: bool = False  # also remove what Workstation Manager installed and the profile no longer asks for


class ImportRequest(DocumentRequest):
    """Selective import (decision 0044); with no options the whole profile is imported."""

    only: Ids = []
    exclude: Ids = []
    without_settings: bool = False
    drop_incompatible: bool = False


class CompareRequest(DocumentRequest):
    name: Name  # a saved profile, compared with the document in `text`


class SaveRequest(Request):
    document: dict[str, Any]  # profile format 2, as profile_get returns it (schemas/profile-v2.schema.json)
    replace: bool = False


class ExportRequest(Request):
    name: Name
    format: Format = "yaml"
    resolution: bool = True
    include_personal: bool = False


class HistoryRequest(Request):
    limit: Annotated[int, Field(ge=1, le=200)] = 20


class RunRequest(Request):
    run: Annotated[int, Field(ge=1)]
    lines: Annotated[int, Field(ge=1, le=2000)] = 200


# -- responses ------------------------------------------------------------------------------------------------------


class FindingOut(Model):
    code: str
    message: str
    severity: Literal["error", "warning"]
    remedy: str = ""  # how to fix it (drift findings, decision 0045)


class InstallOut(Model):
    method: str
    package: str
    source: str
    privileges: str
    removal: str


class ParameterOut(Model):
    name: str
    type: str
    scope: str
    sensitivity: str
    description: str
    values: list[str]
    default: str | bool | dict[str, str] | None


class StackRole(Model):
    stack: str
    role: Literal["required", "recommended", "optional"]


class ComponentOut(Model):
    id: str
    name: str
    category: str
    license: str | None
    proprietary: bool
    homepage: str | None
    supported: bool  # listed for this machine's distribution and release
    source: str  # "bundled", the custom catalog file, or "remote:<name>@<commit>"
    root_refused: list[str]  # root parts plans refuse: the component's source has no root grant (decision 0041)
    install: list[InstallOut]  # the first one is the default method
    dependencies: list[str]
    required_by: list[str]  # components that depend on this one
    conflicts: list[str]
    stacks: list[StackRole]
    parameters: list[ParameterOut]


class StackOut(Model):
    id: str
    version: int
    name: str
    required: list[str]
    recommended: list[str]
    optional: list[str]


class CatalogOut(Model):
    platform: str
    components: list[ComponentOut]
    stacks: list[StackOut]


class ProposedComponent(Model):
    component: str
    method: str
    ownership: str
    stack: str  # the proposed stack that covers it, or ""


class ProposedSetting(Model):
    component: str
    parameter: str
    sensitivity: str
    value: str  # masked as in plans


class ProposalOut(Model):
    document: dict[str, Any]
    components: list[ProposedComponent]
    settings: list[ProposedSetting]
    notes: list[str]


class SourceOut(Model):
    name: str
    url: str
    commit: str
    path: str
    allow_root: bool
    files: int
    added: str
    updated: str


class SourcesOut(Model):
    sources: list[SourceOut]
    problems: list[FindingOut]


class ProfilesOut(Model):
    profiles: list[str]


class ProfileOut(Model):
    document: dict[str, Any]  # secret values are shown as "<secret>"; sending them back keeps the stored values


class SavedOut(Model):
    saved: str


class DeletedOut(Model):
    deleted: str


class PreviewRow(Model):
    component: str
    method: str
    package: str
    status: str
    installed: str
    source: str
    reason: str  # why it is installed: selected, a stack member, or needed by another component


class CompatibilityOut(Model):
    component: str
    kind: str  # ok | deferred | unchecked | unknown | not_listed | method_unavailable | package_unavailable
    #            | version_unsatisfiable | settings_unsupported | settings_invalid
    detail: str
    reason: str


class LeftOut(Model):
    what: str
    why: str


class PreviewOut(Model):
    name: str
    components: list[PreviewRow]
    findings: list[FindingOut]
    compatibility: list[CompatibilityOut]
    left_out: list[LeftOut] = []
    saved: str | None = None


class DifferenceOut(Model):
    where: str
    left: str  # the saved profile; personal and secret values show only "(set)"
    right: str  # the document


class CompareOut(Model):
    same: bool
    differences: list[DifferenceOut]


class ExportOut(Model):
    text: str
    sensitive: list[str]  # name/description may contain these kinds of data
    omitted: list[str]  # parameters left out (personal or secret)


class ChangeOut(Model):
    action: str
    package: str
    version: str
    method: str


class OperationOut(Model):
    action: str
    method: str
    package: str
    version: str
    component: str
    source: str


class SettingOut(Model):
    component: str
    module: str
    key: str
    before: str
    after: str
    sensitivity: str


class PlanOut(Model):
    plan_id: str
    profile: str
    blocked: bool
    recommends: bool
    digest: str
    operations: list[OperationOut]
    changes: list[ChangeOut]
    satisfied: list[OperationOut]
    adopt: list[OperationOut]
    deferred: list[str]
    findings: list[FindingOut]
    privileged: list[str]
    settings: list[SettingOut]
    settings_adopt: list[SettingOut]
    prune: bool  # made with --prune (decision 0045)
    removals: list[OperationOut]  # packages removed after installs and settings: no longer requested, installed by us
    restores: list[str]  # components whose settings are restored as they are pruned
    apply_command: str  # what to run in a terminal; the GUI cannot apply (decision 0039)


class FindingsOut(Model):
    findings: list[FindingOut]


class EnvironmentComponent(Model):
    component: str
    method: str
    status: str
    version: str
    ownership: str


class EnvironmentOut(Model):
    platform: dict[str, str]
    components: list[EnvironmentComponent]
    unrecognized: list[str]


class OperationRecord(Model):
    component: str
    method: str
    package: str
    action: str
    version_before: str
    version_after: str
    outcome: str


class RunOut(Model):
    run: int
    at: str
    action: str
    detail: str
    outcome: str
    operations: list[OperationRecord]


class HistoryOut(Model):
    runs: list[RunOut]
    busy: bool  # a run is in progress now; a run still "running" while busy is false was interrupted


class RunDetailOut(Model):
    run: RunOut
    busy: bool
    log: list[str] | None  # the last lines of the run's log; None when the run has no log
    log_truncated: bool  # earlier lines were left out


class ReportOut(Model):
    text: str  # the diagnostic report (JSON), personal data and secrets removed, as `doctor --report` writes it


# -- actions --------------------------------------------------------------------------------------------------------


def _findings(findings: list[Any]) -> list[FindingOut]:
    return [FindingOut(**asdict(f)) for f in findings]


def _component(service: Service, component: Component) -> ComponentOut:
    catalog = service.catalog
    roles: list[StackRole] = []
    for stack in catalog.stacks.values():
        for role in ("required", "recommended", "optional"):
            if component.id in getattr(stack, role):
                roles.append(StackRole(stack=stack.id, role=role))
    parameters = component.configuration.parameters if component.configuration else []
    return ComponentOut(
        id=component.id,
        name=component.name,
        category=component.category,
        license=component.license,
        proprietary=component.proprietary,
        homepage=component.homepage,
        supported=component.supports(service.platform),
        source=service.context.source(component.id),
        root_refused=root_needs(component) if component.id in catalog.user_only else [],
        install=[
            InstallOut(method=i.method, package=i.package, source=i.source, privileges=i.privileges, removal=i.removal)
            for i in component.install
        ],
        dependencies=list(component.dependencies),
        required_by=sorted(c.id for c in catalog.components.values() if component.id in c.dependencies),
        conflicts=list(component.conflicts),
        stacks=roles,
        parameters=[ParameterOut(**p.model_dump()) for p in parameters],
    )


def catalog(service: Service, _: Empty) -> CatalogOut:
    p = service.platform
    return CatalogOut(
        platform=f"{p.distribution} {p.release} {p.architecture}",
        components=[_component(service, c) for c in service.catalog.components.values()],
        stacks=[StackOut(**s.model_dump()) for s in service.catalog.stacks.values()],
    )


def sources(service: Service, _: Empty) -> SourcesOut:
    """Read only: adding, updating, removing and granting root stay in the terminal (decision 0041)."""
    return SourcesOut(
        sources=[SourceOut(**{**r, "files": len(r["files"])}) for r in service.catalog_sources()],
        problems=_findings(service.catalog.problems),
    )


def profiles(service: Service, _: Empty) -> ProfilesOut:
    return ProfilesOut(profiles=service.store.profile_names())


def _document(profile: doc.Profile) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(doc.dump_profile(profile, "json"))
    return data


def profile_get(service: Service, request: NameRequest) -> ProfileOut:
    return ProfileOut(document=_document(service.shown_profile(request.name)))


def profile_save(service: Service, request: SaveRequest) -> SavedOut:
    text = json.dumps(request.document).encode()
    if len(text) > doc.MAX_BYTES:
        raise WorkstationError("limit_exceeded", "profile is too large")
    profile = service.keep_masked_secrets(doc.parse_profile(text, "json"))
    return SavedOut(saved=service.save_profile(profile, replace=request.replace))


def profile_delete(service: Service, request: NameRequest) -> DeletedOut:
    service.get_profile(request.name)  # profile_unknown if it does not exist
    service.store.delete_profile(request.name)
    return DeletedOut(deleted=request.name)


def create(service: Service, request: CreateRequest) -> SavedOut:
    saved = service.create_profile(request.name, request.stacks, request.components, request.include)
    return SavedOut(saved=saved)


def _proposal(service: Service, request: CaptureRequest) -> Any:
    return service.capture_proposal(request.name, request.components, request.with_personal, request.stacks)


def capture_proposal(service: Service, request: CaptureRequest) -> ProposalOut:
    """What capture would save; saves nothing. Personal values appear masked in `settings` and, only when asked
    for, in `document`, which is the user's own profile."""
    proposal = _proposal(service, request)
    return ProposalOut(
        document=_document(proposal.profile),
        components=[ProposedComponent(**r) for r in proposal.components],
        settings=[ProposedSetting(**s) for s in proposal.settings],
        notes=proposal.notes,
    )


def capture(service: Service, request: CaptureRequest) -> SavedOut:
    return SavedOut(saved=service.save_proposal(_proposal(service, request)))


def _preview(service: Service, profile: doc.Profile, left: list[tuple[str, str]] | None = None) -> PreviewOut:
    selection, rows = service.preview(profile)
    return PreviewOut(
        name=profile.metadata.name,
        components=[PreviewRow(**row) for row in rows],
        findings=_findings(selection.findings),
        compatibility=[CompatibilityOut(**asdict(c)) for c in service.compatibility(profile)],
        left_out=[LeftOut(what=what, why=why) for what, why in left or []],
    )


def _selected(service: Service, request: ImportRequest) -> tuple[doc.Profile, list[tuple[str, str]]]:
    profile = doc.parse_profile(request.text.encode(), request.format)
    return service.select_profile(
        profile, request.only, request.exclude, request.without_settings, request.drop_incompatible
    )


def inspect(service: Service, request: ImportRequest) -> PreviewOut:
    """What an import with these options would save; saves nothing."""
    return _preview(service, *_selected(service, request))


def import_(service: Service, request: ImportRequest) -> PreviewOut:
    profile, left = _selected(service, request)
    result = _preview(service, profile, left)
    return result.model_copy(update={"saved": service.save_profile(profile)})


def compare(service: Service, request: CompareRequest) -> CompareOut:
    differences = service.compare(
        service.get_profile(request.name), doc.parse_profile(request.text.encode(), request.format)
    )
    return CompareOut(same=not differences, differences=[DifferenceOut(**asdict(d)) for d in differences])


def export(service: Service, request: ExportRequest) -> ExportOut:
    profile, omitted = service.export_with_omissions(request.name, request.resolution, request.include_personal)
    return ExportOut(
        text=doc.dump_profile(profile, request.format), sensitive=doc.sensitive_findings(profile), omitted=omitted
    )


def plan(service: Service, request: PlanRequest) -> PlanOut:
    built = service.build_plan(request.name, request.prune)
    return PlanOut(**built.to_dict(), apply_command=f"workstation apply {built.plan_id}")


def diff(service: Service, request: NameRequest) -> FindingsOut:
    return FindingsOut(findings=_findings(service.diff(request.name)))


def environment(service: Service, _: Empty) -> EnvironmentOut:
    return EnvironmentOut(**service.inspect())


def history(service: Service, request: HistoryRequest) -> HistoryOut:
    return HistoryOut(runs=[RunOut(**r) for r in service.store.history(request.limit)], busy=service.busy())


def run(service: Service, request: RunRequest) -> RunDetailOut:
    found = service.run(request.run)
    lines, truncated = service.run_log(request.run, request.lines)
    return RunDetailOut(run=RunOut(**found), busy=service.busy(), log=lines, log_truncated=truncated)


def report(service: Service, _: Empty) -> ReportOut:
    return ReportOut(text=service.report(service.doctor()))


def doctor(service: Service, _: Empty) -> FindingsOut:
    return FindingsOut(findings=_findings(service.doctor()))


# name -> (request model, response model, function). The response model documents the contract.
ACTIONS: dict[str, tuple[type[Request], type[Model], Callable[[Service, Any], Model]]] = {
    "catalog": (Empty, CatalogOut, catalog),
    "sources": (Empty, SourcesOut, sources),
    "profiles": (Empty, ProfilesOut, profiles),
    "profile_get": (NameRequest, ProfileOut, profile_get),
    "profile_save": (SaveRequest, SavedOut, profile_save),
    "profile_delete": (NameRequest, DeletedOut, profile_delete),
    "create": (CreateRequest, SavedOut, create),
    "capture_proposal": (CaptureRequest, ProposalOut, capture_proposal),
    "capture": (CaptureRequest, SavedOut, capture),
    "inspect": (ImportRequest, PreviewOut, inspect),
    "import": (ImportRequest, PreviewOut, import_),
    "compare": (CompareRequest, CompareOut, compare),
    "export": (ExportRequest, ExportOut, export),
    "plan": (PlanRequest, PlanOut, plan),
    "diff": (NameRequest, FindingsOut, diff),
    "environment": (Empty, EnvironmentOut, environment),
    "history": (HistoryRequest, HistoryOut, history),
    "run": (RunRequest, RunDetailOut, run),
    "report": (Empty, ReportOut, report),
    "doctor": (Empty, FindingsOut, doctor),
}


def handle(service: Service, action: str, body: Any) -> dict[str, Any]:
    """Run one action. Raises WorkstationError (`not_found` for an unknown action, `bad_request` for a request that
    does not match its model, or the service's own error)."""
    entry = ACTIONS.get(action)
    if entry is None:
        raise WorkstationError("not_found", f"unknown action {action!r}")
    request_model, response_model, function = entry
    try:
        request = request_model.model_validate(body)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "body"
        raise WorkstationError("bad_request", f"{where}: {first['msg']}") from None
    answer = function(service, request)
    assert isinstance(answer, response_model), action
    return answer.model_dump(mode="json")


def api_schema() -> dict[str, Any]:
    """JSON Schema of every action's request and response (schemas/gui-api-v1.schema.json)."""
    defs: dict[str, Any] = {}
    actions: dict[str, Any] = {}
    for name, (request_model, response_model, _) in ACTIONS.items():
        refs = {}
        for role, model in (("request", request_model), ("response", response_model)):
            schema = model.model_json_schema(ref_template="#/$defs/{model}")
            defs.update(schema.pop("$defs", {}))
            defs[model.__name__] = schema
            refs[role] = {"$ref": f"#/$defs/{model.__name__}"}
        actions[name] = refs
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/smogliazza/actio-workstation-manager/schemas/gui-api-v1.schema.json",
        "title": "Workstation Manager local GUI API, version 1",
        "description": "POST /api/v1/<action> with the request as JSON body; errors are "
        '{"error": code, "message": text} with HTTP 400 (403 forbidden, 404 unknown action). Decision 0038.',
        "x-actions": actions,
        "$defs": dict(sorted(defs.items())),
    }
