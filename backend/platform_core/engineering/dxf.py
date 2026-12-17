"""DXF artifacts and extraction runs (PHASE_03 / 03.3; ENG-01, ENG-02, DEC-029, T03-T07, T12, T14).

Artifact (``engineering_dxf_artifact``; STATE_TRANSITIONS 6.1 / 6.11)::

    register   -> REGISTERED          engineering.dxf.import; a CLEAN document revision of the DXF upload type
                                      (SEC-03); identity = SHA-256 of the bytes: the same bytes again return
                                      the
                                      existing artifact (the new file name is added as an alias, C-98 / T06);
                                      ``$ACADVER`` / ``$INSUNITS`` are read from the header and stored as read
                                      (C-103: never assumed mm); the file-name tokens are a hint only
                                      (DEC-029)
    approve    REGISTERED -> CURRENT_APPROVED   engineering.dxf.approve (fresh MFA; DEC-029: the registrant
    MAY
                                      approve his own file, no maker-checker); purpose PATTERN / DIE / JIG /
                                      SKIVING with a style revision; the previous CURRENT_APPROVED of the same
                                      (style revision, purpose) becomes SUPERSEDED in the same transaction
                                      (T07);
                                      a new current PATTERN puts the ACTIVE jigs / skiving plans of that style
                                      revision into REVIEW_REQUIRED (6.5)
    reject     REGISTERED -> REJECTED            same permission, reason

Extraction run (``engineering_dxf_extraction_run``)::

    start      -> QUEUED              engineering.dxf.import; one run per (artifact, rule, parser version):
    the
                                      existing run is returned (T06)
    execute    QUEUED -> RUNNING -> SUCCEEDED | FAILED   system actor (job); the bytes are re-hashed and
    must be
                                      the artifact; candidates are written only in the final transaction of a
                                      SUCCEEDED run (T12); FAILED keeps a stable error code and publishes
                                      nothing
    retry      FAILED -> new QUEUED run   engineering.extraction_run.retry (engineering_approver; DEC-073 (a)
                                      PROVISIONAL): attempt + 1 (max 3), ``retry_of`` = the failed run, which
                                      stays FAILED; one re-queue per failed run; same parser version only

The parser (``dxf_parse``) never proposes or issues an ERP / die code (ENG-02); a candidate becomes a die
only by
an engineering triage (``candidates``) and gets a code only by ``engineering.die_code.issue`` (``die_codes``).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision, StoredObject
from platform_core.engine.context import RequestContext
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import EngineContractError, NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.models import ActorType
from platform_core.product_identity.models import StyleRevision

from . import dxf_parse, machines
from .common import authorize, check_version, edge, lock, reason_text, record, via_role
from .models import (
    APPROVABLE_PURPOSES,
    MAX_EXTRACTION_ATTEMPTS,
    DieCandidate,
    DxfArtifact,
    DxfArtifactStatus,
    DxfExtractionRun,
    DxfPurpose,
    Jig,
    RunState,
    SkivingPlan,
    ToolStatus,
)
from .refusals import Reason, refuse

READ: Final = "engineering.dxf.read"
IMPORT: Final = "engineering.dxf.import"
APPROVE: Final = "engineering.dxf.approve"
RETRY: Final = "engineering.extraction_run.retry"  # DEC-073 (a) PROVISIONAL, matrix v3.2
DXF_UPLOAD_TYPE: Final = "dxf"
ART: Final = "engineering.dxf_artifact"
RUN: Final = "engineering.extraction_run"
MAX_ALIASES: Final = 50
_RUN_EVENTS: Final = {"queue": "queued", "start": "started", "fail": "failed"}

Loader = Callable[[DocumentRevision], bytes]


def stored_bytes(rev: DocumentRevision) -> bytes:
    """The bytes of a document revision from the encrypted store (read-only)."""
    obj = StoredObject.objects.filter(pk=rev.stored_object_id).first()
    if obj is None or obj.bytes_purged_at is not None:
        raise dxf_parse.DxfParseError(dxf_parse.E_SOURCE_UNAVAILABLE)
    return storage.read(obj.storage_key, key_ref=obj.key_ref)


def _art_view(a: DxfArtifact) -> dict[str, Any]:
    return {
        "status": a.status,
        "purpose": a.purpose,
        "style_revision_id": str(a.style_revision_id) if a.style_revision_id else None,
        "sha256": a.sha256,
        "source_unit": a.source_unit,
    }


def _art_payload(a: DxfArtifact) -> dict[str, Any]:
    return {"id": str(a.pk), "status": a.status, "purpose": a.purpose}


def _art_write(uow: UnitOfWork, verb: str, event: str, a: DxfArtifact, **kw: Any) -> None:
    record(
        uow,
        action=f"{ART}.{verb}",
        resource_type=ART,
        obj=a,
        event=f"{ART}.{event}",
        payload=_art_payload(a),
        after=_art_view(a),
        **kw,
    )


# ------------------------------------------------------------------------------------------- artifacts
def register_dxf_artifact(
    caller: Caller,
    *,
    document_revision_id: uuid.UUID,
    purpose: str = DxfPurpose.OTHER,
    style_revision_id: uuid.UUID | None = None,
    loader: Loader = stored_bytes,
    request_id: uuid.UUID | None = None,
) -> tuple[DxfArtifact, bool]:
    """Register a CLEAN DXF document revision. Returns ``(artifact, created)``; the same bytes return the
    existing
    artifact (``created=False``) with the new file name recorded as an alias."""
    authorize(caller, IMPORT)
    if purpose not in DxfPurpose.values:
        refuse(Reason.INVALID, field="purpose")
    rev = DocumentRevision.objects.filter(pk=document_revision_id).first()
    if rev is None:
        raise NotFound()
    if rev.upload_type_id != DXF_UPLOAD_TYPE:
        refuse(Reason.DOCUMENT_NOT_DXF, field="document_revision_id")
    if rev.scan_status != "CLEAN":
        refuse(
            Reason.DOCUMENT_NOT_CLEAN, field="document_revision_id", detail="only a CLEAN revision (SEC-03)"
        )
    if style_revision_id is not None and not StyleRevision.objects.filter(pk=style_revision_id).exists():
        raise NotFound()
    result: list[tuple[DxfArtifact, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        existing = DxfArtifact.objects.select_for_update().filter(sha256=rev.sha256).first()
        if existing is not None:
            names = [existing.original_name, *[str(x) for x in existing.aliases]]
            result.append((existing, False))
            if rev.original_name in names or len(existing.aliases) >= MAX_ALIASES:
                raise NothingToDo()  # same bytes, same name: nothing to record
            before = _art_view(existing)
            DxfArtifact.objects.filter(pk=existing.pk).update(
                aliases=[*existing.aliases, rev.original_name[:255]], updated_by_id=caller.user_id
            )
            existing.refresh_from_db()
            _art_write(uow, "alias_add", "alias_added", existing, before=before)
            result[0] = (existing, False)
        else:
            try:
                header = dxf_parse.read_header(loader(rev))
            except dxf_parse.DxfParseError:
                refuse(
                    Reason.DOCUMENT_NOT_DXF,
                    field="document_revision_id",
                    detail="the DXF header is unreadable",
                )
            with db_rules():
                art = DxfArtifact.objects.create(
                    document_revision=rev,
                    sha256=rev.sha256,
                    original_name=rev.original_name[:255],
                    purpose=purpose,
                    style_revision_id=style_revision_id,
                    filename_version_hint=dxf_parse.filename_hint(rev.original_name),
                    dxf_version=header.dxf_version,
                    insunits_code=header.insunits_code,
                    source_unit=header.source_unit,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
            art.refresh_from_db()
            _art_write(uow, "register", "registered", art)
            result.append((art, True))
    return result[0]


def _flag_review_required(uow: UnitOfWork, caller: Caller, style_revision_id: uuid.UUID) -> int:
    """6.5: a new current PATTERN puts the ACTIVE jigs / skiving plans of the style revision under review."""
    flagged = 0
    text = "الگوی جاری این نسخه استایل عوض شد؛ مقر/لیویس دوباره ارزیابی شود"
    for model, kind in ((Jig, "jig"), (SkivingPlan, "skiving_plan")):
        tools: Any = model.objects.select_for_update().filter(
            style_revision_id=style_revision_id, status=ToolStatus.ACTIVE
        )
        for t in tools:
            machine = machines.JIG if kind == "jig" else machines.SKIVING_PLAN
            edge(machine, t.status, ToolStatus.REVIEW_REQUIRED)
            model.objects.filter(pk=t.pk).update(
                status=ToolStatus.REVIEW_REQUIRED, review_reason=text, updated_by_id=caller.user_id
            )
            t.refresh_from_db()
            record(
                uow,
                action=f"engineering.{kind}.review_required",
                resource_type=f"engineering.{kind}",
                obj=t,
                event=f"engineering.{kind}.status_changed",
                payload={"id": str(t.pk), "status": t.status},
                before={"status": ToolStatus.ACTIVE},
                after={"status": t.status},
                scope={"style_revision_id": str(style_revision_id)},
            )
            flagged += 1
    return flagged


def approve_dxf_artifact(
    caller: Caller,
    artifact_id: uuid.UUID,
    *,
    expected_version: int,
    purpose: str | None = None,
    style_revision_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> DxfArtifact:
    """DEC-029: mark CURRENT_APPROVED per (style revision, purpose); the previous current one is SUPERSEDED
    in the
    same transaction. No maker-checker (the registrant may approve); fresh MFA + audit."""
    decision = authorize(caller, APPROVE)
    with unit_of_work(caller.context(request_id)) as uow:
        a = lock(DxfArtifact, artifact_id)
        check_version(a, expected_version)
        edge(machines.DXF, a.status, DxfArtifactStatus.CURRENT_APPROVED)
        final_purpose = purpose or a.purpose
        if final_purpose not in APPROVABLE_PURPOSES:
            refuse(Reason.PURPOSE_NOT_APPROVABLE, field="purpose")
        final_style = style_revision_id or a.style_revision_id
        if final_style is None:
            refuse(Reason.STYLE_REVISION_REQUIRED, field="style_revision_id")
        if not StyleRevision.objects.filter(pk=final_style).exists():
            raise NotFound()
        superseded = 0
        for old in DxfArtifact.objects.select_for_update().filter(
            style_revision_id=final_style, purpose=final_purpose, status=DxfArtifactStatus.CURRENT_APPROVED
        ):
            before_old = _art_view(old)
            DxfArtifact.objects.filter(pk=old.pk).update(
                status=DxfArtifactStatus.SUPERSEDED, superseded_at=Now(), updated_by_id=caller.user_id
            )
            old.refresh_from_db()
            _art_write(
                uow, "supersede", "superseded", old, before=before_old, scope={"superseded_by": str(a.pk)}
            )
            superseded += 1
        before = _art_view(a)
        with db_rules():
            DxfArtifact.objects.filter(pk=a.pk).update(
                status=DxfArtifactStatus.CURRENT_APPROVED,
                purpose=final_purpose,
                style_revision_id=final_style,
                approved_by_id=caller.user_id,
                approved_at=Now(),
                updated_by_id=caller.user_id,
            )
        a.refresh_from_db()
        _art_write(
            uow,
            "approve",
            "approved",
            a,
            before=before,
            scope={**via_role(decision), "self_registered": a.created_by_id == caller.user_id},
        )
        if final_purpose == DxfPurpose.PATTERN and superseded:
            _flag_review_required(uow, caller, final_style)
    return a


def reject_dxf_artifact(
    caller: Caller,
    artifact_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DxfArtifact:
    authorize(caller, APPROVE)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        a = lock(DxfArtifact, artifact_id)
        check_version(a, expected_version)
        edge(machines.DXF, a.status, DxfArtifactStatus.REJECTED)
        before = _art_view(a)
        DxfArtifact.objects.filter(pk=a.pk).update(
            status=DxfArtifactStatus.REJECTED, rejected_reason=text, updated_by_id=caller.user_id
        )
        a.refresh_from_db()
        _art_write(uow, "reject", "rejected", a, before=before, reason=text)
    return a


# ------------------------------------------------------------------------------------------ extraction
def _run_view(r: DxfExtractionRun) -> dict[str, Any]:
    return {
        "state": r.state,
        "rule_version": r.rule_version,
        "parser_version": r.parser_version,
        "entity_count": r.entity_count,
        "candidate_count": r.candidate_count,
        "error_code": r.error_code,
        "attempt_no": r.attempt_no,
    }


def _run_event(uow: UnitOfWork, verb: str, r: DxfExtractionRun, before: dict[str, Any] | None) -> None:
    if verb == "succeed":
        event, payload = (
            "engineering.die_candidate.extracted",
            {
                "id": str(r.pk),
                "dxf_artifact_id": str(r.dxf_artifact_id),
                "state": r.state,
                "entity_count": int(r.entity_count or 0),
                "candidate_count": int(r.candidate_count or 0),
                "warning_count": sum(int(w.get("count", 0)) for w in r.warnings if isinstance(w, dict)),
            },
        )
    else:
        event = f"{RUN}.{_RUN_EVENTS[verb]}"
        payload = {"id": str(r.pk), "dxf_artifact_id": str(r.dxf_artifact_id), "state": r.state}
    record(
        uow,
        action=f"{RUN}.{verb}",
        resource_type=RUN,
        obj=r,
        event=event,
        payload=payload,
        before=before,
        after=_run_view(r),
        scope={"error_code": r.error_code} if r.error_code else None,
    )


def start_extraction(
    caller: Caller,
    artifact_id: uuid.UUID,
    *,
    rule_version: str = dxf_parse.RULE_LEGACY_ACI1_V1,
    request_id: uuid.UUID | None = None,
) -> tuple[DxfExtractionRun, bool]:
    """Queue a read-only parse. Returns ``(run, existed)``: the same (artifact, rule, parser) returns its
    run."""
    authorize(caller, IMPORT)
    if rule_version not in dxf_parse.SUPPORTED_RULES:
        refuse(Reason.RULE_VERSION_UNKNOWN, field="rule_version")
    version = dxf_parse.parser_version()
    out: list[tuple[DxfExtractionRun, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        a = lock(DxfArtifact, artifact_id)
        existing = (  # the newest attempt of that input (DEC-073: a FAILED run may have been re-queued)
            DxfExtractionRun.objects.filter(dxf_artifact=a, rule_version=rule_version, parser_version=version)
            .order_by("-attempt_no")
            .first()
        )
        if existing is not None:
            out.append((existing, True))
            raise NothingToDo()
        if a.status == DxfArtifactStatus.REJECTED:
            refuse(
                Reason.STATE_NOT_ALLOWED, field="dxf_artifact_id", detail="a rejected artifact is not parsed"
            )
        with db_rules():
            run = DxfExtractionRun.objects.create(
                dxf_artifact=a,
                source_sha256=a.sha256,
                rule_version=rule_version,
                parser_version=version,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        run.refresh_from_db()
        _run_event(uow, "queue", run, None)
        out.append((run, False))
    return out[0]


def retry_extraction(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> DxfExtractionRun:
    """DEC-073 (a) PROVISIONAL: re-queue a FAILED run as a NEW QUEUED run (attempt + 1, max
    :data:`MAX_EXTRACTION_ATTEMPTS`) of the same artifact bytes, rule and parser version.

    ``engineering.extraction_run.retry`` (engineering_approver, matrix v3.2). The failed run stays FAILED
    (terminal, its error code kept) and becomes ``retry_of`` of the new attempt; one re-queue per failed run
    (unique ``retry_of``). Refused: not FAILED (``RUN_NOT_FAILED``), already re-queued
    (``RUN_ALREADY_RETRIED``), last attempt (``EXTRACTION_ATTEMPTS_EXHAUSTED``), parser changed since
    (``RETRY_PARSER_CHANGED``: ``start_extraction`` gives a new run for the new parser), rejected artifact
    (``STATE_NOT_ALLOWED``). Audit + ``engineering.extraction_run.requeued`` in the same transaction."""
    decision = authorize(caller, RETRY)
    with unit_of_work(caller.context(request_id)) as uow:
        failed = lock(DxfExtractionRun, run_id)
        check_version(failed, expected_version)
        a = lock(DxfArtifact, failed.dxf_artifact_id)
        if failed.state != RunState.FAILED:
            refuse(Reason.RUN_NOT_FAILED, field="state", detail="only a FAILED extraction run is re-queued")
        if DxfExtractionRun.objects.filter(retry_of=failed).exists():
            refuse(
                Reason.RUN_ALREADY_RETRIED, field="extraction_run_id", detail="this run was re-queued already"
            )
        if failed.attempt_no >= MAX_EXTRACTION_ATTEMPTS:
            refuse(
                Reason.EXTRACTION_ATTEMPTS_EXHAUSTED,
                field="attempt_no",
                detail=f"at most {MAX_EXTRACTION_ATTEMPTS} attempts per artifact, rule and parser version",
            )
        if failed.parser_version != dxf_parse.parser_version():
            refuse(
                Reason.RETRY_PARSER_CHANGED,
                field="parser_version",
                detail="the parser changed since this run: start a new extraction run instead",
            )
        if a.status == DxfArtifactStatus.REJECTED:
            refuse(
                Reason.STATE_NOT_ALLOWED, field="dxf_artifact_id", detail="a rejected artifact is not parsed"
            )
        with db_rules():
            run = DxfExtractionRun.objects.create(
                dxf_artifact=a,
                source_sha256=failed.source_sha256,
                rule_version=failed.rule_version,
                parser_version=failed.parser_version,
                attempt_no=failed.attempt_no + 1,
                retry_of=failed,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        run.refresh_from_db()
        record(
            uow,
            action=RETRY,
            resource_type=RUN,
            obj=run,
            event=f"{RUN}.requeued",
            payload={
                "id": str(run.pk),
                "dxf_artifact_id": str(run.dxf_artifact_id),
                "state": run.state,
                "attempt_no": int(run.attempt_no),
                "retry_of_id": str(failed.pk),
            },
            after=_run_view(run),
            scope={
                **via_role(decision),
                "retry_of_id": str(failed.pk),
                "previous_error_code": failed.error_code,
            },
        )
    return run


def _fail(ctx: RequestContext, run_id: uuid.UUID, code: str) -> DxfExtractionRun:
    with unit_of_work(ctx) as uow:
        r = lock(DxfExtractionRun, run_id)
        edge(machines.RUN, r.state, RunState.FAILED, field="state")
        before = _run_view(r)
        DxfExtractionRun.objects.filter(pk=r.pk).update(
            state=RunState.FAILED, error_code=code, finished_at=Now()
        )
        r.refresh_from_db()
        _run_event(uow, "fail", r, before)
    return r


def execute_extraction(
    ctx: RequestContext,
    run_id: uuid.UUID,
    *,
    loader: Loader = stored_bytes,
    limits: dxf_parse.Limits = dxf_parse.DEFAULT_LIMITS,
) -> DxfExtractionRun:
    """The job body (system actor): QUEUED -> RUNNING, parse outside any transaction, then SUCCEEDED with
    every
    candidate in one transaction, or FAILED with a stable code and no candidate (T12)."""
    if ctx.actor.actor_type != ActorType.SYSTEM:
        raise EngineContractError("an extraction run is executed by the job runner (system actor)")
    started: list[DxfExtractionRun] = []
    with unit_of_work_or_nothing(ctx) as uow:
        r = lock(DxfExtractionRun, run_id)
        if r.state != RunState.QUEUED:
            started.append(r)
            raise NothingToDo()
        before = _run_view(r)
        DxfExtractionRun.objects.filter(pk=r.pk).update(state=RunState.RUNNING, started_at=Now())
        r.refresh_from_db()
        _run_event(uow, "start", r, before)
        started.append(r)
    run = started[0]
    if run.state != RunState.RUNNING:
        return run  # already finished (or cancelled): nothing to do, same result
    artifact = DxfArtifact.objects.select_related("document_revision").get(pk=run.dxf_artifact_id)
    try:
        data = loader(artifact.document_revision)
    except dxf_parse.DxfParseError as exc:
        return _fail(ctx, run.pk, exc.code)
    except Exception:
        return _fail(ctx, run.pk, dxf_parse.E_SOURCE_UNAVAILABLE)
    if dxf_parse.sha256_hex(data) != run.source_sha256:
        return _fail(ctx, run.pk, dxf_parse.E_HASH_MISMATCH)
    if dxf_parse.parser_version() != run.parser_version:
        return _fail(ctx, run.pk, dxf_parse.E_PARSER_CHANGED)
    try:
        result = dxf_parse.parse(data, rule_version=run.rule_version, limits=limits)
    except dxf_parse.DxfParseError as exc:
        return _fail(ctx, run.pk, exc.code)
    except Exception:  # an unexpected parser failure publishes nothing (T12); the code is generic
        return _fail(ctx, run.pk, dxf_parse.E_PARSE_FAILED)
    if result.source_unit != artifact.source_unit:
        return _fail(ctx, run.pk, dxf_parse.E_UNIT_MISMATCH)
    with unit_of_work(ctx) as uow:
        r = lock(DxfExtractionRun, run.pk)
        edge(machines.RUN, r.state, RunState.SUCCEEDED, field="state")
        before = _run_view(r)
        with db_rules():
            DieCandidate.objects.bulk_create(
                [
                    DieCandidate(
                        extraction_run=r,
                        group_index=c.group_index,
                        source_entity_handles=list(c.source_entity_handles),
                        source_aci_color=c.source_aci_color,
                        source_layer=c.source_layer,
                        geometry_types=list(c.geometry_types),
                        member_count=c.member_count,
                        bbox_min_x=c.bbox.min_x,
                        bbox_min_y=c.bbox.min_y,
                        bbox_max_x=c.bbox.max_x,
                        bbox_max_y=c.bbox.max_y,
                        bbox_unit=artifact.source_unit,
                        extracted_text_raw=list(c.extracted_text_raw),
                        candidate_name_normalized=c.candidate_name_normalized,
                        warnings=list(c.warnings),
                        created_by_id=r.created_by_id,
                        updated_by_id=r.created_by_id,
                    )
                    for c in result.candidates
                ]
            )
            DxfExtractionRun.objects.filter(pk=r.pk).update(
                state=RunState.SUCCEEDED,
                entity_count=result.entity_count,
                candidate_count=result.candidate_count,
                warnings=result.warnings_json(),
                coverage_note=result.coverage_note,
                finished_at=Now(),
            )
        r.refresh_from_db()
        _run_event(uow, "succeed", r, before)
    return r


def scan_watched_folder(caller: Caller, **_kw: Any) -> None:
    """DEC-066 (OPEN): whether / how a watched drawing folder is scanned is not decided; files are registered
    explicitly (``register_dxf_artifact``) until then."""
    authorize(caller, IMPORT)
    refuse(
        Reason.WATCHED_FOLDER_NOT_DECIDED,
        field="folder",
        detail="watched-folder scanning is not decided (DEC-066)",
    )
