"""Job runs (page 36; STATE_TRANSITIONS 4.7) and the housekeeping job functions of PHASE_01.

* enqueue: ``task_key`` unique -> enqueueing the same key twice returns the existing run (idempotent).
* worker side: start (QUEUED -> RUNNING), :func:`checkpoint` (a requested cancel stops the job safely there),
  finish (SUCCEEDED / FAILED with a machine ``error_code``, never exception text; a cancel that came too late
  is recorded as ``cancel_too_late``).
* :func:`request_cancel` (``platform.ops.job.cancel``, MFA step-up, reason >= 3): protected or non-cancellable
  job types -> 409 ``JOB_PROTECTED`` (the DB trigger refuses too); QUEUED -> CANCELLED at once, RUNNING ->
  CANCEL_REQUESTED. **Force kill does not exist**: :func:`force_kill` always refuses, names the reason
  (``JOB_PROTECTED`` or ``JOB_FORCE_CANCEL_NOT_AVAILABLE``, DEC-024: no) and audits the attempt (SEC-02).
* :data:`HOUSEKEEPING` maps the job types seeded by migration 0011 to their functions; :func:`run_job` runs
  one
  under the job-run lifecycle with a checkpoint after each batch.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Final, NoReturn

from django.db import IntegrityError, transaction

from platform_core.authz.policy import Caller, require_permission, require_step_up
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import (
    AleekhanError,
    EngineContractError,
    FieldError,
    JobProtected,
    NotFound,
    StateTransitionNotAllowed,
    ValidationFailed,
    VersionConflict,
)
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import (
    NothingToDo,
    UnitOfWork,
    inside_unit_of_work,
    unit_of_work,
    unit_of_work_or_nothing,
)
from platform_core.models import AuditOutcome
from platform_core.ops import liveness
from platform_core.rules import refusals
from platform_core.schema_common import ERROR_CODE_PATTERN

from .models import JobDefinition, JobRun, JobState

CANCEL: Final = "platform.ops.job.cancel"
FORCE_CANCEL: Final = "platform.ops.job.force_cancel"  # planned (N11-1); held by nobody, not in the catalogue
J = JobState
JOB_MACHINE: Final = StateMachine(
    name="job_run",
    states=frozenset(JobState.values),
    transitions={
        J.QUEUED: frozenset({J.RUNNING, J.CANCELLED}),
        J.RUNNING: frozenset({J.SUCCEEDED, J.FAILED, J.CANCEL_REQUESTED}),
        J.CANCEL_REQUESTED: frozenset({J.CANCELLED, J.SUCCEEDED, J.FAILED}),
        J.CANCELLED: frozenset(),
        J.SUCCEEDED: frozenset(),
        J.FAILED: frozenset(),
    },
)


def _system(request_id: uuid.UUID | None = None) -> RequestContext:
    return RequestContext(Actor.system(), request_id=request_id)


def _view(run: JobRun) -> dict[str, object]:
    return {
        "job_type": run.job_type_id,
        "state": run.state,
        "cancel_too_late": run.cancel_too_late,
        "error_code": run.error_code,
    }


def _audit(
    uow: UnitOfWork, verb: str, run: JobRun, *, before: dict[str, object] | None, reason: str = ""
) -> None:
    uow.audit(
        action=f"platform.ops.job.{verb}",
        resource_type="platform.job_run",
        resource_id=str(run.pk),
        resource_version=run.row_version,
        before=before,
        after=_view(run),
        reason=reason,
    )
    uow.emit(
        event_type="platform.ops.job.changed",
        aggregate_type="platform.job_run",
        aggregate_id=str(run.pk),
        aggregate_version=run.row_version,
        payload={"id": str(run.pk), "job_type": run.job_type_id, "state": run.state},
    )


def _lock(run_id: uuid.UUID) -> JobRun:
    # 03.7 (found by ops/db/roles_check.sh): lock the job run row only. A plain FOR UPDATE over the join would
    # also lock ``platform_job_definition``, which needs UPDATE on that reviewed, migration-only catalogue -
    # revoked from the runtime role (grants.sql) - so every start / finish failed under least privilege.
    run = JobRun.objects.select_for_update(of=("self",)).select_related("job_type").filter(pk=run_id).first()
    if run is None:
        raise NotFound()
    return run


def _set(
    uow: UnitOfWork, run: JobRun, state: JobState, verb: str, *, reason: str = "", **values: object
) -> None:
    JOB_MACHINE.assert_transition(run.state, state)
    before = _view(run)
    if state in (J.CANCELLED, J.SUCCEEDED, J.FAILED):
        values["finished_at"] = db_now()
    JobRun.objects.filter(pk=run.pk).update(state=state, **values)
    run.refresh_from_db()
    _audit(uow, verb, run, before=before, reason=reason)


# ------------------------------------------------------------------------------------------ lifecycle
def enqueue(ctx: RequestContext, *, job_type: str, task_key: str) -> JobRun:
    if not JobDefinition.objects.filter(job_type=job_type).exists():
        raise NotFound()
    existing = JobRun.objects.filter(task_key=task_key).first()
    if existing is not None:
        return existing
    try:
        with unit_of_work(ctx) as uow:
            run = JobRun.objects.create(
                job_type_id=job_type, task_key=task_key, requested_by_id=ctx.actor.actor_id
            )
            run.refresh_from_db()
            _audit(uow, "enqueue", run, before=None)
        return run
    except IntegrityError:  # concurrent enqueue of the same task key: the other one won
        return JobRun.objects.get(task_key=task_key)


def start(run_id: uuid.UUID, *, worker_task_id: str = "") -> JobRun:
    with unit_of_work(_system()) as uow:
        run = _lock(run_id)
        _set(uow, run, J.RUNNING, "start", started_at=db_now(), worker_task_id=worker_task_id[:64])
    return run


def checkpoint(run_id: uuid.UUID, *, progress: int | None = None) -> bool:
    """Safe stop point. Returns False if the job must stop now (a cancel was requested -> CANCELLED)."""
    with transaction.atomic():
        state = JobRun.objects.filter(pk=run_id).values_list("state", flat=True).first()
    if state == J.CANCEL_REQUESTED:
        with unit_of_work(_system()) as uow:
            run = _lock(run_id)
            if run.state == J.CANCEL_REQUESTED:
                _set(uow, run, J.CANCELLED, "cancelled_at_checkpoint", progress=progress)
                return False
    if state != J.RUNNING:
        return False
    values: dict[str, object] = {"last_checkpoint_at": db_now()}
    if progress is not None:
        values["progress"] = max(0, min(100, progress))
    JobRun.objects.filter(pk=run_id, state=J.RUNNING).update(**values)  # technical progress, no audit row
    return True


def finish(run_id: uuid.UUID, *, ok: bool, error_code: str = "") -> JobRun:
    if not ok and not re.fullmatch(ERROR_CODE_PATTERN, error_code):
        raise ValidationFailed(errors=[FieldError("error_code", "INVALID")])
    with unit_of_work(_system()) as uow:
        run = _lock(run_id)
        too_late = run.state == J.CANCEL_REQUESTED
        _set(
            uow,
            run,
            J.SUCCEEDED if ok else J.FAILED,
            "finish",
            error_code="" if ok else error_code,
            cancel_too_late=too_late,
            progress=100 if ok and run.progress is not None else run.progress,
        )
    return run


def finish_if_open(run_id: uuid.UUID, *, ok: bool, error_code: str = "") -> JobRun | None:
    """:func:`finish`, but a run that is already final (closed by a sweep, cancelled) is left as it is and
    ``None`` is returned instead of a state-machine error (04.8 / REV-0471). Inside an enclosing unit of work
    the finish commits or rolls back with it."""
    if not ok and not re.fullmatch(ERROR_CODE_PATTERN, error_code):
        raise ValidationFailed(errors=[FieldError("error_code", "INVALID")])
    done: JobRun | None = None
    with unit_of_work_or_nothing(_system()) as uow:
        run = _lock(run_id)
        if run.state not in (J.RUNNING, J.CANCEL_REQUESTED):
            raise NothingToDo()
        too_late = run.state == J.CANCEL_REQUESTED
        _set(
            uow,
            run,
            J.SUCCEEDED if ok else J.FAILED,
            "finish",
            error_code="" if ok else error_code,
            cancel_too_late=too_late,
            progress=100 if ok and run.progress is not None else run.progress,
        )
        done = run
    return done


def finish_stale(run_id: uuid.UUID, *, started_before: datetime, error_code: str) -> bool:
    """Close one RUNNING run FAILED ``error_code`` if it is *still* RUNNING and started before
    ``started_before`` - re-checked under the row lock; a row locked by its own (late) finisher is skipped
    (``SKIP LOCKED``). Two concurrent sweeps close it once; returns whether this call closed it (REV-0471)."""
    if not re.fullmatch(ERROR_CODE_PATTERN, error_code):
        raise ValidationFailed(errors=[FieldError("error_code", "INVALID")])
    closed = False
    with unit_of_work_or_nothing(_system()) as uow:
        run = (
            JobRun.objects.select_for_update(of=("self",), skip_locked=True)
            .select_related("job_type")
            .filter(pk=run_id, state=J.RUNNING, started_at__lt=started_before)
            .first()
        )
        if run is None:
            raise NothingToDo()
        _set(uow, run, J.FAILED, "finish", error_code=error_code, cancel_too_late=False)
        closed = True
    return closed


def request_cancel(
    caller: Caller, run_id: uuid.UUID, *, reason: str, request_id: uuid.UUID | None = None
) -> JobRun:
    """Safe cancel only (Gate-1 "Job kill under permission and reason"; force kill = DEC-024)."""
    require_permission(caller, CANCEL)
    require_step_up(caller, CANCEL)
    text = reason.strip()
    if len(text) < 3:
        raise ValidationFailed("a reason is required", errors=[FieldError("reason", "REQUIRED")])
    with unit_of_work(caller.context(request_id)) as uow:
        run = _lock(run_id)
        if run.job_type.protected or not run.job_type.cancellable:
            raise JobProtected()
        values = {
            "cancel_requested_by_id": caller.user_id,
            "cancel_requested_at": db_now(),
            "cancel_reason": text[:500],
        }
        if run.state == J.QUEUED:
            _set(uow, run, J.CANCELLED, "cancel", reason=text, **values)
        elif run.state == J.RUNNING:
            _set(uow, run, J.CANCEL_REQUESTED, "cancel_request", reason=text, **values)
        else:
            raise StateTransitionNotAllowed(f"job_run: cancel is not possible in {run.state}")
    return run


def cancel_for_owner(
    ctx: RequestContext, run_id: uuid.UUID, *, reason: str, requested_by: uuid.UUID
) -> JobRun:
    """Safe cancel requested by the module that owns the job (05.3: ``cancelScenarioRun`` of a
    ``capacity_solve`` job). The owner checks its own business permission first
    (``planning.scenario.manage``);
    this applies the same lifecycle as :func:`request_cancel` (QUEUED -> CANCELLED, RUNNING ->
    CANCEL_REQUESTED, protected / non-cancellable types refused), audited under the caller's context. A job
    that is already final is returned unchanged."""
    text = reason.strip()
    if len(text) < 3:
        raise ValidationFailed("a reason is required", errors=[FieldError("reason", "REQUIRED")])
    out: JobRun | None = None
    with unit_of_work_or_nothing(ctx) as uow:
        run = _lock(run_id)
        out = run
        if run.job_type.protected or not run.job_type.cancellable:
            raise JobProtected()
        values = {
            "cancel_requested_by_id": requested_by,
            "cancel_requested_at": db_now(),
            "cancel_reason": text[:500],
        }
        if run.state == J.QUEUED:
            _set(uow, run, J.CANCELLED, "cancel", reason=text, **values)
        elif run.state == J.RUNNING:
            _set(uow, run, J.CANCEL_REQUESTED, "cancel_request", reason=text, **values)
        else:  # already final or already requested: nothing to change
            raise NothingToDo()
    assert out is not None
    return out


def force_kill(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> NoReturn:
    """SEC-02, DEC-024 (employer, 2026-12-30: safe stop only): a job is never stopped by force.
    Every attempt is refused **and audited**, also the one of a person without the right; the audit row says
    whether the job is protected and which refusal was given.

    The audit row must survive the refusal, so this function opens its own unit of work and refuses to run
    inside another one (``run_idempotent`` would roll the row back together with the error)."""
    if inside_unit_of_work():
        raise EngineContractError("force_kill records its refusal itself; call it outside a unit of work")
    run = _find_run(run_id)
    text, clean = _attempt_reason(reason)
    refusal = _force_refusal(caller, run, text if clean else "", expected_version)
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        uow.audit(
            action="platform.ops.job.force_cancel",
            resource_type="platform.job_run",
            resource_id=str(run.pk) if run else "",
            resource_version=run.row_version if run else None,
            outcome=AuditOutcome.DENIED,
            after={
                "refused_with": str(refusal.code),
                "protected": run.job_type.protected if run else None,
                "job_type": run.job_type_id if run else None,
                "state": run.state if run else None,
                **({} if clean else {"reason_changed": True}),
            },
            reason=text,
        )
    raise refusal


def _find_run(run_id: object) -> JobRun | None:
    try:
        pk = uuid.UUID(str(run_id))
    except ValueError:
        return None
    return JobRun.objects.select_related("job_type").filter(pk=pk).first()


def _attempt_reason(reason: object) -> tuple[str, bool]:
    """The reason as the audit row can keep it, and whether it was usable as typed. The attempt is recorded in
    every case (P11-INV-10): what cannot be stored becomes a question mark."""
    if not isinstance(reason, str):
        return "", False
    reason = re.sub(r"[\r\n\t]+", " ", reason)
    kept = "".join("?" if unicodedata.category(c) in ("Cc", "Cs", "Cn", "Co") else c for c in reason[:5000])
    return kept.strip()[:500], kept == reason


def _force_refusal(
    caller: Caller, run: JobRun | None, reason: str, expected_version: int | None
) -> AleekhanError:
    try:
        require_permission(caller, FORCE_CANCEL)
        require_step_up(caller, FORCE_CANCEL)
    except AleekhanError as exc:
        return exc
    if run is None:
        return NotFound()
    if run.job_type.protected:
        return refusals.error(
            refusals.R11.JOB_FORCE_CANCEL_PROTECTED, detail="a protected job is never stopped (SEC-02)"
        )
    if len(reason) < 3:
        return ValidationFailed("a reason is required", errors=[FieldError("reason", "REQUIRED")])
    if expected_version is not None and run.row_version != expected_version:
        return VersionConflict()
    return refusals.error(
        refusals.R11.JOB_FORCE_CANCEL_NOT_AVAILABLE,
        detail="no job is stopped by force (DEC-024); use the safe cancel",
    )


# --------------------------------------------------------------------------------------- housekeeping
def _housekeeping() -> dict[str, Callable[[], int]]:
    from platform_core.commercial.changes import expire_due as expire_due_change_requests
    from platform_core.documents.service import purge_orphans, purge_rejected, scan_pending
    from platform_core.identity.roles import expire_due_assignments
    from platform_core.identity.sessions import expire_due_sessions
    from platform_core.workflow.approvals import expire_due

    from .retention import purge_login_events, run_audit_integrity

    return {
        "approval_expiry_sweep": expire_due,
        "role_assignment_expiry_sweep": expire_due_assignments,
        "session_expiry_sweep": expire_due_sessions,
        "document_scan": lambda: sum(scan_pending().values()),
        "document_rejected_purge": purge_rejected,
        "login_event_retention_purge": purge_login_events,
        "audit_integrity_check": run_audit_integrity,
        "document_orphan_cleanup": purge_orphans,  # 01.7 (migration 0018)
        # DEC-059 amendment 2026-11-17 (REV-0290, migration 0029): DEC-032 expiry for order change requests
        "change_request_expiry_sweep": expire_due_change_requests,
    }


HOUSEKEEPING_TYPES: Final = (
    "approval_expiry_sweep",
    "role_assignment_expiry_sweep",
    "session_expiry_sweep",
    "document_scan",
    "document_rejected_purge",
    "login_event_retention_purge",
    "audit_integrity_check",
    "document_orphan_cleanup",
    "change_request_expiry_sweep",
)


def run_job(job_type: str, *, task_key: str | None = None, max_batches: int = 100) -> JobRun:
    """Run one housekeeping job under the job-run lifecycle; a checkpoint after each batch."""
    if job_type not in HOUSEKEEPING_TYPES:
        raise NotFound()
    run = enqueue(_system(), job_type=job_type, task_key=task_key or f"{job_type}:{uuid.uuid4()}")
    if run.state != J.QUEUED:
        return run
    return execute_housekeeping(run, max_batches=max_batches)


def execute_housekeeping(run: JobRun, *, max_batches: int = 100) -> JobRun:
    """Execute one QUEUED housekeeping run (new, or queued by ``jobs/retry.py``).

    The lock of the run is held from before its start to its end: ``jobs/recovery.py`` tells a slow run from a
    dead one by it. A run that was closed meanwhile stays as it is."""
    fn = _housekeeping()[run.job_type_id]
    with liveness.owning(liveness.JOB_RUN, run.pk) as mine:
        if not mine:
            raise StateTransitionNotAllowed("another runner has this run")
        start(run.pk)
        ok = True
        try:
            for _ in range(max_batches):
                if not (liveness.keep(liveness.JOB_RUN, run.pk) and checkpoint(run.pk)):
                    return JobRun.objects.get(pk=run.pk)
                if fn() == 0:
                    break
        except Exception:
            ok = False
        done = finish_if_open(run.pk, ok=ok, error_code="" if ok else "JOB_FAILED")
        return done or JobRun.objects.get(pk=run.pk)
