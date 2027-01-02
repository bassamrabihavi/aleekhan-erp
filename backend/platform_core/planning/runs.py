"""Scenario runs: start, cancel, the ``capacity_solve`` worker, approval (PHASE_05 / 05.3; STATE_TRANSITIONS
8.5; Gate (b) / (d) / (e); INV-05-03, -05, -06, -13, -15, -16; TC05, TC14; DEC-088 (a) APPROVED,
values OPEN; REV-0525).

* :func:`start_scenario_run` (``planning.scenario.manage``): DRAFT scenario, no active run
  (``RUN_ALREADY_ACTIVE``), input snapshot + hash stored (TC05), the PHASE_01 job run ``capacity_solve``
  enqueued with the task key ``capacity_solve:<run id>`` (page 36). **Idempotent**: the same idempotency key
  returns the same run; the key on another scenario -> 422 ``IDEMPOTENCY_KEY_REUSED``.
* :func:`cancel_scenario_run`: QUEUED -> CANCELLED at once; RUNNING -> CANCEL_REQUESTED (the worker stops the
  search and keeps nothing). Page 36 ``requestJobCancel`` on the job has the same effect.
* :func:`execute_run` (worker): QUEUED -> RUNNING in a short transaction; the solve runs **outside** any
  transaction (no row lock is held while CP-SAT searches); the result is written in **one short
  transaction** with ``SET LOCAL lock_timeout`` (REV-0525: the allocation guard reads the machine row
  ``FOR SHARE``; a retire / slot change waits at most for this write, never for the search, and the write
  never
  waits for ever - on timeout the run is FAILED ``RESOURCE_LOCK_TIMEOUT`` and nothing is kept). Every plan is
  re-checked by the independent checker before it is stored (a defect -> FAILED ``RESOURCE_DOUBLE_BOOKED``).
  TC14: a time limit never reports OPTIMAL (FEASIBLE with gap, or UNKNOWN); a cancelled / failed run keeps no
  allocation (INV-05-06). Transfer effects (DEC-091) are computed from the finished run.
* :func:`decide_scenario_run` (``planning.scenario.approve``, MFA + BA): approver != scenario creator
  (INV-05-13), only a SUCCEEDED OPTIMAL / FEASIBLE run of a committable kind, listed warnings acknowledged.
  Approval never changes the committed schedule (INV-05-02); only ``applyScenarioRun`` does.
* :func:`fail_stale_runs`: a RUNNING run older than the lease (crashed worker) -> FAILED ``RUN_STALE``.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final

from django.db import IntegrityError, OperationalError, connection
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import StateTransitionNotAllowed
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobRun, JobState

from . import solver
from .machines import RUN, RUN_APPROVAL
from .models import (
    COMMITTABLE,
    RUN_ACTIVE,
    CapacityScenario,
    ConstraintViolation,
    ResourceAllocation,
    ResourceKind,
    ResourceTransfer,
    RunApproval,
    RunState,
    ScenarioRun,
    ScenarioStatus,
    Severity,
    TransferStatus,
)
from .p5common import authorize, check_version, edge5, lock, reason5, record5, text5
from .refusals import R5, VIOLATION_FA, VIOLATION_OWNER, Violation, refuse
from .snapshot import build_snapshot, current_rule_set, frozen_times, snapshot_hash

logger = logging.getLogger(__name__)
SC_MANAGE: Final = "planning.scenario.manage"
SC_APPROVE: Final = "planning.scenario.approve"
SC_READ: Final = "planning.scenario.read"
RUN_RES: Final = "planning.scenario_run"
TRANSFER_RES: Final = "planning.resource_transfer"
JOB_TYPE: Final = "capacity_solve"
E_RUN_STALE: Final = "RUN_STALE"
E_LOCK_TIMEOUT: Final = "RESOURCE_LOCK_TIMEOUT"
E_DOUBLE_BOOKED: Final = "RESOURCE_DOUBLE_BOOKED"
E_MODEL_INVALID: Final = "MODEL_INVALID"
E_MODEL_TOO_LARGE: Final = "MODEL_TOO_LARGE"
E_SOLVER_ERROR: Final = "SOLVER_ERROR"
FIRM_BLOCKERS: Final = (
    "SCENARIO_NOT_COMMITTABLE",
    "RULE_SET_NOT_APPROVED",
    "CALENDAR_NOT_APPROVED",
    "PLANNING_ESTIMATE_USED",
)


@dataclass(frozen=True)
class WorkerPolicy:
    """TECHNICAL DEFAULT (ops to confirm, not a business rule): write lock wait, RUNNING lease, cancel
    poll."""

    lock_timeout_ms: int = 5000
    lease: dt.timedelta = dt.timedelta(minutes=30)
    poll_s: float = 0.2
    batch_size: int = 5


WORKER_POLICY: Final = WorkerPolicy()


@dataclass
class RunHooks:
    """Test seams (no behaviour in production): called at fixed points of :func:`execute_run`."""

    after_job_start: Callable[[uuid.UUID], None] | None = None  # REV-0533: between job start and RUNNING
    before_solve: Callable[[uuid.UUID], None] | None = None
    after_solve: Callable[[uuid.UUID], None] | None = None
    params: solver.SolveParams | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _system() -> RequestContext:
    return RequestContext(Actor.system(), request_id=uuid.uuid4())


def _payload(r: ScenarioRun) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "scenario_id": str(r.scenario_id),
        "kind": r.scenario_kind,
        "state": r.state,
        "solver_status": r.solver_status,
        "approval_status": r.approval_status,
    }


def _record(
    uow: UnitOfWork, r: ScenarioRun, verb: str, event: str, *, before: str = "", reason: str = ""
) -> None:
    record5(
        uow,
        resource=RUN_RES,
        verb=verb,
        event=event,
        obj=r,
        payload=_payload(r),
        before={"state": before} if before else None,
        after={"state": r.state, "solver_status": r.solver_status, "approval_status": r.approval_status},
        reason=reason,
    )


def firm_blockers(snapshot: dict[str, Any]) -> list[str]:
    """DEC-085 (a) run-level blockers of a FIRM commitment (serial-level: standards / package, at apply)."""
    out: list[str] = []
    if snapshot["kind"] not in COMMITTABLE:
        out.append("SCENARIO_NOT_COMMITTABLE")
    if snapshot["rule_set"]["status"] != "APPROVED":
        out.append("RULE_SET_NOT_APPROVED")
    cal_bad = any(s != "APPROVED" for s in snapshot["calendar_revisions"].values()) or any(
        v["code"] in (Violation.CALENDAR_NOT_APPROVED, Violation.NO_CALENDAR) for v in snapshot["violations"]
    )
    if cal_bad or not snapshot["calendar_revisions"]:
        out.append("CALENDAR_NOT_APPROVED")
    if any(o["time_source"] == "PLANNING_ESTIMATE" for o in snapshot["operations"]):
        out.append("PLANNING_ESTIMATE_USED")
    return out


# ------------------------------------------------------------------------------------------- start / cancel
def start_scenario_run(
    caller: Caller,
    scenario_id: uuid.UUID,
    *,
    idempotency_key: uuid.UUID,
    time_limit_seconds: int | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[ScenarioRun, bool]:
    """Returns ``(run, created)``; a replay of the same key returns the existing run (``created`` False)."""
    authorize(caller, SC_MANAGE)
    if not isinstance(idempotency_key, uuid.UUID):
        refuse(R5.REQUIRED, field="idempotency_key")
    rules = current_rule_set()
    given = rules["default_time_limit_seconds"] if time_limit_seconds is None else time_limit_seconds
    if isinstance(given, bool) or not isinstance(given, int):
        refuse(R5.TIME_LIMIT_OUT_OF_RANGE, field="time_limit_seconds")
    limit = int(given)
    if not 1 <= limit <= int(rules["max_time_limit_seconds"]):
        refuse(R5.TIME_LIMIT_OUT_OF_RANGE, field="time_limit_seconds")
    existing = ScenarioRun.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return _replay(existing, scenario_id)
    try:
        with unit_of_work(caller.context(request_id)) as uow:
            sc = CapacityScenario.objects.select_for_update().filter(pk=scenario_id).first()
            if sc is None:
                from platform_core.engine.errors import NotFound

                raise NotFound()
            if sc.status != ScenarioStatus.DRAFT:
                refuse(R5.SCENARIO_NOT_DRAFT, field="scenario_id")
            if ScenarioRun.objects.filter(scenario=sc, state__in=RUN_ACTIVE).exists():
                refuse(R5.RUN_ALREADY_ACTIVE, field="scenario_id")
            if sc.kind == "REPAIR" and not _base_is_committed(sc):
                refuse(
                    R5.NO_COMMITTED_SCHEDULE,
                    field="scenario_id",
                    detail="the repaired version was superseded",
                )
            snap = build_snapshot(sc, as_of=db_now())
            r = ScenarioRun.objects.create(
                scenario=sc,
                scenario_kind=sc.kind,
                idempotency_key=idempotency_key,
                time_limit_seconds=limit,
                input_hash=snapshot_hash(snap),
                input_snapshot=snap,
                rule_set_version=snap["rule_set"]["version"],
                rule_set_status=snap["rule_set"]["status"],
                calendar_revision_ids=sorted(snap["calendar_revisions"]),
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            job = jobs.enqueue(caller.context(request_id), job_type=JOB_TYPE, task_key=f"{JOB_TYPE}:{r.pk}")
            ScenarioRun.objects.filter(pk=r.pk).update(job_run=job)
            r.refresh_from_db()
            _record(uow, r, "queue", "queued")
        return r, True
    except IntegrityError:  # a concurrent start with the same key / on the same scenario won
        again = ScenarioRun.objects.filter(idempotency_key=idempotency_key).first()
        if again is not None:
            return _replay(again, scenario_id)
        refuse(R5.RUN_ALREADY_ACTIVE, field="scenario_id")


def _replay(run: ScenarioRun, scenario_id: uuid.UUID) -> tuple[ScenarioRun, bool]:
    if run.scenario_id != scenario_id:
        refuse(R5.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
    return run, False


def _base_is_committed(sc: CapacityScenario) -> bool:
    from .models import ScheduleStatus, ScheduleVersion

    if sc.base_schedule_version_id is None:
        return False
    return ScheduleVersion.objects.filter(
        pk=sc.base_schedule_version_id, status=ScheduleStatus.COMMITTED
    ).exists()


def cancel_scenario_run(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> ScenarioRun:
    authorize(caller, SC_MANAGE)
    why = reason5(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ScenarioRun, run_id)
        check_version(r, expected_version)
        before = r.state
        if r.state == RunState.QUEUED:
            target = RunState.CANCELLED
        elif r.state == RunState.RUNNING:
            target = RunState.CANCEL_REQUESTED
        else:
            refuse(
                R5.STATE_NOT_ALLOWED,
                field="state",
                detail=f"scenario_run: cancel is not possible in {r.state}",
            )
        edge5(RUN, r.state, target, field="state")
        values: dict[str, Any] = {
            "state": target,
            "cancel_requested_by_id": caller.user_id,
            "cancel_requested_at": Now(),
            "cancel_reason": why,
            "updated_by_id": caller.user_id,
            "updated_at": Now(),
        }
        if target == RunState.CANCELLED:
            values.update(stop_reason="CANCELLED", finished_at=Now())
        ScenarioRun.objects.filter(pk=r.pk).update(**values)
        if r.job_run_id is not None:
            jobs.cancel_for_owner(
                caller.context(request_id), r.job_run_id, reason=why, requested_by=caller.user_id
            )
        r.refresh_from_db()
        verb = "cancel" if target == RunState.CANCELLED else "cancel_request"
        _record(
            uow,
            r,
            verb,
            "cancelled" if target == RunState.CANCELLED else "cancel_requested",
            before=before,
            reason=why,
        )
    return r


# ------------------------------------------------------------------------------------------- worker
def _cancel_wanted(run_id: uuid.UUID, job_id: uuid.UUID | None) -> bool:
    if ScenarioRun.objects.filter(pk=run_id, state=RunState.CANCEL_REQUESTED).exists():
        return True
    return (
        job_id is not None
        and JobRun.objects.filter(
            pk=job_id, state__in=(JobState.CANCEL_REQUESTED, JobState.CANCELLED)
        ).exists()
    )


def _to_running(r: ScenarioRun) -> bool:
    moved = False
    with unit_of_work_or_nothing(_system()) as uow:
        cur = lock(ScenarioRun, r.pk)
        if cur.state != RunState.QUEUED:
            raise NothingToDo()
        edge5(RUN, cur.state, RunState.RUNNING, field="state")
        ScenarioRun.objects.filter(pk=cur.pk).update(
            state=RunState.RUNNING, started_at=Now(), updated_at=Now()
        )
        cur.refresh_from_db()
        _record(uow, cur, "start", "started", before=RunState.QUEUED)
        moved = True
    return moved


def _fail(run_id: uuid.UUID, code: str, *, job_id: uuid.UUID | None) -> ScenarioRun:
    with unit_of_work_or_nothing(_system()) as uow:
        r = lock(ScenarioRun, run_id)
        if r.state not in (RunState.QUEUED, RunState.RUNNING, RunState.CANCEL_REQUESTED):
            raise NothingToDo()
        before = r.state
        ResourceAllocation.objects.filter(run=r).delete()  # allowed only while the run is active (0047)
        ScenarioRun.objects.filter(pk=r.pk).update(
            state=RunState.FAILED,
            stop_reason="ERROR",
            error_code=code,
            finished_at=Now(),
            updated_at=Now(),
        )
        r.refresh_from_db()
        _record(uow, r, "fail", "failed", before=before)
    if job_id is not None:
        jobs.finish_if_open(job_id, ok=False, error_code=code)
    return ScenarioRun.objects.get(pk=run_id)


def _cancelled(run_id: uuid.UUID, job_id: uuid.UUID | None) -> ScenarioRun:
    """CANCEL_REQUESTED (or a job cancel from page 36) -> CANCELLED; nothing of the search is kept."""
    with unit_of_work_or_nothing(_system()) as uow:
        r = lock(ScenarioRun, run_id)
        before = r.state
        if r.state not in (RunState.RUNNING, RunState.CANCEL_REQUESTED):
            raise NothingToDo()
        values: dict[str, Any] = {
            "state": RunState.CANCELLED,
            "stop_reason": "CANCELLED",
            "finished_at": Now(),
        }
        if r.cancel_requested_at is None:  # cancelled on page 36: copy the job's request
            job = JobRun.objects.filter(pk=job_id).first() if job_id else None
            values.update(
                cancel_requested_at=(job.cancel_requested_at if job and job.cancel_requested_at else Now()),
                cancel_requested_by_id=job.cancel_requested_by_id if job else None,
                cancel_reason=(job.cancel_reason if job and len(job.cancel_reason) >= 3 else "job cancelled"),
            )
        if r.state == RunState.RUNNING:
            ScenarioRun.objects.filter(pk=r.pk).update(
                state=RunState.CANCEL_REQUESTED,
                cancel_requested_at=values.get("cancel_requested_at", r.cancel_requested_at),
                cancel_requested_by_id=values.get("cancel_requested_by_id", r.cancel_requested_by_id),
                cancel_reason=values.get("cancel_reason", r.cancel_reason),
            )
        ResourceAllocation.objects.filter(run=r).delete()
        ScenarioRun.objects.filter(pk=r.pk).update(
            state=RunState.CANCELLED, stop_reason="CANCELLED", finished_at=Now(), updated_at=Now()
        )
        r.refresh_from_db()
        _record(uow, r, "cancelled_by_worker", "cancelled", before=before)
    if job_id is not None:
        _close_job_cancelled(job_id)
    return ScenarioRun.objects.get(pk=run_id)


def _close_job_cancelled(job_id: uuid.UUID) -> None:
    """The run was cancelled: its job ends now (CANCEL_REQUESTED -> CANCELLED at this safe point; a job still
    RUNNING -> FAILED ``CANCELLED_BY_OWNER``); a job that is already final is left as it is."""
    jobs.checkpoint(job_id)
    job = JobRun.objects.filter(pk=job_id).first()
    if job is not None and job.state == JobState.RUNNING:
        jobs.finish_if_open(job_id, ok=False, error_code="CANCELLED_BY_OWNER")


def execute_run(
    run_id: uuid.UUID, *, policy: WorkerPolicy = WORKER_POLICY, hooks: RunHooks | None = None
) -> ScenarioRun:
    """Execute one QUEUED run under its ``capacity_solve`` job (no-op for a run that is no longer QUEUED)."""
    hk = hooks or RunHooks()
    r = ScenarioRun.objects.get(pk=run_id)
    if r.state != RunState.QUEUED:
        return r
    job_id = r.job_run_id
    job = JobRun.objects.filter(pk=job_id).first() if job_id else None
    if job is not None and job.state != JobState.QUEUED:
        if job.state == JobState.CANCELLED:  # cancelled on page 36 while queued
            return _queued_job_cancelled(r, job)
        return r  # another worker owns it
    if job is not None:
        try:
            jobs.start(job.pk, worker_task_id=f"capacity-solve:{uuid.uuid4().hex[:12]}")
        except StateTransitionNotAllowed:  # cancelled on page 36 / by the owner after the read above
            fresh = JobRun.objects.get(pk=job.pk)
            if fresh.state == JobState.CANCELLED:
                return _queued_job_cancelled(r, fresh)
            return ScenarioRun.objects.get(pk=run_id)  # another worker owns it
        if hk.after_job_start is not None:
            hk.after_job_start(run_id)
    if not _to_running(r):
        # REV-0533: the run left QUEUED (cancelled) after the job was started - close the job now instead of
        # leaving it RUNNING until its lease expires.
        if job is not None:
            _close_job_cancelled(job.pk)
        return ScenarioRun.objects.get(pk=run_id)
    if hk.before_solve is not None:
        hk.before_solve(run_id)
    snap = r.input_snapshot
    params = hk.params or solver.SolveParams(time_limit_s=float(r.time_limit_seconds), poll_s=policy.poll_s)
    try:
        result = solver.solve(snap, params, should_stop=lambda: _cancel_wanted(run_id, job_id))
    except solver.ModelTooLarge:
        return _fail(run_id, E_MODEL_TOO_LARGE, job_id=job_id)
    except Exception:
        logger.warning("capacity solve failed", extra={"run_id": str(run_id)})
        return _fail(run_id, E_SOLVER_ERROR, job_id=job_id)
    if hk.after_solve is not None:
        hk.after_solve(run_id)
    if result.stopped or _cancel_wanted(run_id, job_id):
        return _cancelled(run_id, job_id)
    if result.cp_status == "MODEL_INVALID":
        return _fail(run_id, E_MODEL_INVALID, job_id=job_id)
    defects = solver.check_plan(snap, result) if result.has_plan else []
    if defects:
        logger.error(
            "solver plan failed the independent check", extra={"run_id": str(run_id), "n": len(defects)}
        )
        return _fail(run_id, E_DOUBLE_BOOKED, job_id=job_id)
    try:
        out = _write_result(run_id, snap, result, policy)
    except _CancelSeen:
        return _cancelled(run_id, job_id)
    except OperationalError as exc:
        if getattr(getattr(exc, "__cause__", None), "sqlstate", "") == "55P03" or "lock timeout" in str(exc):
            return _fail(run_id, E_LOCK_TIMEOUT, job_id=job_id)
        raise
    if job_id is not None:
        jobs.finish_if_open(job_id, ok=True)
    return out


def _queued_job_cancelled(r: ScenarioRun, job: JobRun) -> ScenarioRun:
    with unit_of_work_or_nothing(_system()) as uow:
        cur = lock(ScenarioRun, r.pk)
        if cur.state != RunState.QUEUED:
            raise NothingToDo()
        ScenarioRun.objects.filter(pk=cur.pk).update(
            state=RunState.CANCELLED,
            stop_reason="CANCELLED",
            finished_at=Now(),
            cancel_requested_at=job.cancel_requested_at or Now(),
            cancel_requested_by_id=job.cancel_requested_by_id,
            cancel_reason=job.cancel_reason if len(job.cancel_reason) >= 3 else "job cancelled",
            updated_at=Now(),
        )
        cur.refresh_from_db()
        _record(uow, cur, "cancelled_by_worker", "cancelled", before=RunState.QUEUED)
    return ScenarioRun.objects.get(pk=r.pk)


def _instant(snap: dict[str, Any], minute: int) -> dt.datetime:
    return dt.datetime.fromisoformat(snap["horizon_from"]) + dt.timedelta(minutes=minute)


def _dec(v: str | None) -> Decimal | None:
    return Decimal(v) if v is not None else None


def _violation_rows(
    snap: dict[str, Any], result: solver.SolveResult
) -> list[tuple[Violation, str, str, str]]:
    rows = [
        (Violation(v["code"]), v["severity"], v["ref_kind"] or "", v["ref_id"] or "")
        for v in snap["violations"]
    ]
    if result.has_plan:
        for sid in result.unscheduled:
            rows.append((Violation.CAPACITY_INSUFFICIENT, Severity.HARD, "serial", sid))
        for sid in sorted(result.late_minutes):
            rows.append((Violation.LATE_AGAINST_DUE_DATE, Severity.SOFT, "serial", sid))
    return rows


def _write_result(
    run_id: uuid.UUID, snap: dict[str, Any], result: solver.SolveResult, policy: WorkerPolicy
) -> ScenarioRun:
    """ONE short transaction (REV-0525): violations, allocations, the run result and transfer effects."""
    with unit_of_work_or_nothing(_system()) as uow:
        with connection.cursor() as cur:
            cur.execute(f"SET LOCAL lock_timeout = '{int(policy.lock_timeout_ms)}ms'")
        r = lock(ScenarioRun, run_id)
        if r.state == RunState.CANCEL_REQUESTED:  # cancel arrived after the search: keep nothing
            raise _CancelSeen()
        if r.state != RunState.RUNNING:
            raise NothingToDo()
        for code, severity, ref_kind, ref_id in _violation_rows(snap, result):
            ConstraintViolation.objects.create(
                run=r,
                code=code.value,
                severity=severity,
                ref_kind=ref_kind or None,
                ref_id=ref_id or None,
                message_fa=VIOLATION_FA[code],
                owner_module=VIOLATION_OWNER[code],
            )
        ops = {o["key"]: o for o in snap["operations"]}
        serials = {s["serial_id"]: s for s in snap["serials"]}
        rows: list[ResourceAllocation] = []
        exact = frozen_times(snap)
        for key, res in sorted(result.ops.items()):
            o = ops[key]
            start_at, end_at = (
                exact[key] if res.fixed else (_instant(snap, res.start), _instant(snap, res.end))
            )
            s = serials[o["serial_id"]]
            common = {
                "run": r,
                "order_line_id": s["order_line_id"],
                "serial_id": o["serial_id"],
                "opc_operation_id": o["opc_operation_id"],
                "line_id": res.line,
                "start_at": start_at,
                "end_at": end_at,
                "time_source": o["time_source"],
                "fast_track": bool(s["fast_track"]),
            }
            for pid in res.persons:
                rows.append(
                    ResourceAllocation(
                        resource_kind=ResourceKind.PERSON,
                        resource_id=pid,
                        slot_no=1,
                        person_min=_dec(o["person_minutes"]),
                        **common,
                    )
                )
            for mid, slot in res.machines:
                rows.append(
                    ResourceAllocation(
                        resource_kind=ResourceKind.MACHINE,
                        resource_id=mid,
                        slot_no=slot,
                        machine_min=_dec(o["machine_minutes"]),
                        **common,
                    )
                )
        ResourceAllocation.objects.bulk_create(rows)
        solver_status, stop_reason = solver.map_status(result)
        gap = (
            solver.relative_gap(result)
            if stop_reason == "TIME_LIMIT" and solver_status == "FEASIBLE"
            else None
        )
        blockers = firm_blockers(snap) if result.has_plan else ["RUN_HAS_NO_PLAN"]
        eligible = result.has_plan and not blockers
        ScenarioRun.objects.filter(pk=r.pk).update(
            state=RunState.SUCCEEDED,
            solver_status=solver_status,
            stop_reason=stop_reason,
            objective_value=Decimal(round(result.objective)) if result.objective is not None else None,
            best_bound=Decimal(round(result.bound)) if result.bound is not None else None,
            relative_gap=Decimal(str(round(gap, 8))) if gap is not None else None,
            firm_commit_blockers=blockers,
            firm_commit_eligible=eligible,
            finished_at=Now(),
            updated_at=Now(),
        )
        r.refresh_from_db()
        _record(uow, r, "calculate", "calculated", before=RunState.RUNNING)
        if result.has_plan:
            _transfer_effects(uow, r, snap, result)
    return ScenarioRun.objects.get(pk=run_id)


class _CancelSeen(Exception):
    pass


def _transfer_effects(
    uow: UnitOfWork, r: ScenarioRun, snap: dict[str, Any], result: solver.SolveResult
) -> None:
    """DEC-091 (a) / INV-05-09 / Gate (c): donor, receiver and net effect of every transfer of the run."""
    ops = {o["key"]: o for o in snap["operations"]}
    for t in snap["transfers"]:
        tr = (
            ResourceTransfer.objects.select_for_update()
            .filter(pk=t["id"], status=TransferStatus.PROPOSED)
            .first()
        )
        if tr is None:
            continue

        def load(line: str, t: dict[str, Any] = t) -> dict[str, int]:
            minutes, serials = 0, set()
            for key, res in result.ops.items():
                if res.line != line or res.end <= t["start"] or t["end"] <= res.start:
                    continue
                overlap = min(res.end, t["end"]) - max(res.start, t["start"])
                minutes += overlap * len(res.persons)
                serials.add(ops[key]["serial_id"])
            late = sum(
                1
                for sid in result.late_minutes
                if any(res.line == line for res in result.ops.values() if res.serial_id == sid)
            )
            return {"planned_person_minutes": minutes, "planned_serials": len(serials), "late_serials": late}

        moved_p, moved_m = int(t["moved_person_minutes"]), int(t["moved_machine_slot_minutes"])
        donor = {
            "line_id": t["from_line"],
            "capacity_person_minutes": -moved_p,
            "capacity_machine_slot_minutes": -moved_m,
            **load(t["from_line"]),
        }
        receiver = {
            "line_id": t["to_line"],
            "capacity_person_minutes": moved_p,
            "capacity_machine_slot_minutes": moved_m,
            **load(t["to_line"]),
        }
        net = {
            "capacity_person_minutes": donor["capacity_person_minutes"] + receiver["capacity_person_minutes"],
            "capacity_machine_slot_minutes": donor["capacity_machine_slot_minutes"]
            + receiver["capacity_machine_slot_minutes"],
            "late_serials_total": len(result.late_minutes),
            "unscheduled_serials_total": len(result.unscheduled),
        }
        ResourceTransfer.objects.filter(pk=tr.pk).update(
            donor_effect=donor, receiver_effect=receiver, net_effect=net, computed_by_run=r, updated_at=Now()
        )
        tr.refresh_from_db()
        record5(
            uow,
            resource=TRANSFER_RES,
            verb="compute_effects",
            event="effects_computed",
            obj=tr,
            payload={
                "id": str(tr.pk),
                "scenario_id": str(tr.scenario_id),
                "from_line_id": str(tr.from_line_id),
                "to_line_id": str(tr.to_line_id),
                "status": tr.status,
            },
            after={"computed_by_run_id": str(r.pk)},
        )


def run_queued(*, policy: WorkerPolicy = WORKER_POLICY) -> dict[str, int]:
    """One worker pass: fail stale runs, then execute up to ``batch_size`` QUEUED runs, oldest first."""
    stats = {"stale_failed": fail_stale_runs(policy=policy), "picked": 0}
    ids = list(
        ScenarioRun.objects.filter(state=RunState.QUEUED)
        .order_by("queued_at", "id")
        .values_list("pk", flat=True)[: policy.batch_size]
    )
    for run_id in ids:
        stats["picked"] += 1
        try:
            execute_run(run_id, policy=policy)
        except Exception:  # recorded on the run / job; the next run is still processed
            logger.warning("capacity run failed in the worker", extra={"run_id": str(run_id)})
    return stats


def fail_stale_runs(*, policy: WorkerPolicy = WORKER_POLICY) -> int:
    """RUNNING / CANCEL_REQUESTED longer than the lease (crashed worker): FAILED ``RUN_STALE`` (INV-05-16)."""
    cutoff = db_now() - policy.lease
    stale = list(
        ScenarioRun.objects.filter(
            state__in=(RunState.RUNNING, RunState.CANCEL_REQUESTED), started_at__lt=cutoff
        ).values_list("pk", "job_run_id")
    )
    for run_id, job_id in stale:
        _fail(run_id, E_RUN_STALE, job_id=job_id)
    return len(stale)


# ------------------------------------------------------------------------------------------- decide
def decide_scenario_run(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    acknowledge_warnings: bool = False,
    request_id: uuid.UUID | None = None,
) -> ScenarioRun:
    authorize(caller, SC_APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = RunApproval.APPROVED if approve else RunApproval.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ScenarioRun, run_id)
        check_version(r, expected_version)
        sc = CapacityScenario.objects.get(pk=r.scenario_id)
        if sc.created_by_id is None or sc.created_by_id == caller.user_id:
            refuse(
                R5.APPROVER_IS_SCENARIO_CREATOR,
                field="run",
                detail="the scenario creator never decides its run",
            )
        if r.state != RunState.SUCCEEDED:
            refuse(R5.RUN_NOT_FINISHED, field="state")
        edge5(RUN_APPROVAL, r.approval_status, target, field="approval_status")
        if approve:
            if r.scenario_kind not in COMMITTABLE:
                refuse(
                    R5.SCENARIO_NOT_COMMITTABLE,
                    field="kind",
                    detail="WHAT_IF output is never approved for commit",
                )
            if r.solver_status not in ("OPTIMAL", "FEASIBLE"):
                refuse(R5.RUN_HAS_NO_PLAN, field="solver_status")
            warn = ConstraintViolation.objects.filter(
                run=r, severity__in=(Severity.WARNING, Severity.SOFT)
            ).exists()
            if warn and not acknowledge_warnings:
                refuse(R5.WARNINGS_NOT_ACKNOWLEDGED, field="acknowledge_warnings")
        ScenarioRun.objects.filter(pk=r.pk).update(
            approval_status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        r.refresh_from_db()
        _record(
            uow, r, "approve" if approve else "reject", "approved" if approve else "rejected", reason=note
        )
    return r


def run_summary(r: ScenarioRun) -> dict[str, Any]:
    """Read model of a run (ids, states, counts; never a person label)."""
    vio = list(ConstraintViolation.objects.filter(run=r).order_by("severity", "code", "ref_id"))
    return {
        **_payload(r),
        "stop_reason": r.stop_reason,
        "relative_gap": str(r.relative_gap) if r.relative_gap is not None else None,
        "rule_set_version": r.rule_set_version,
        "rule_set_status": r.rule_set_status,
        "firm_commit_eligible": r.firm_commit_eligible,
        "firm_commit_blockers": list(r.firm_commit_blockers),
        "error_code": r.error_code,
        "allocations": ResourceAllocation.objects.filter(run=r).count(),
        "violations": [
            {
                "code": v.code,
                "severity": v.severity,
                "ref_kind": v.ref_kind,
                "ref_id": v.ref_id,
                "owner": v.owner_module,
            }
            for v in vio
        ],
    }


__all__ = [
    "RunHooks",
    "WorkerPolicy",
    "cancel_scenario_run",
    "decide_scenario_run",
    "execute_run",
    "fail_stale_runs",
    "firm_blockers",
    "run_queued",
    "run_summary",
    "start_scenario_run",
]
