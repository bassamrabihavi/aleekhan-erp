"""Outbox / background-job monitoring snapshot (PHASE_00 / 00.7). Read-only: plain SELECTs, no locks.

Used by ``manage.py outbox_status`` (text or JSON, exit code for cron/monitoring) - see
docs/ops/JOB_MONITORING.md. There is no public HTTP endpoint for this on purpose: queue depth and error
codes are operational information; an authenticated ops page arrives with PHASE_01 roles.

Verdict thresholds are TECHNICAL DEFAULTS (not business rules; ops to confirm on staging):

* ``critical`` - at least one DEAD_LETTER event (needs a human: replay, discard (owner, 01.7) or compensate);
* ``warn``     - a DISPATCHED event older than the lease (dispatcher crashed; ``recover_stale`` needed), or
  the oldest due PENDING/FAILED event has waited longer than :data:`DUE_BACKLOG_WARN`;
* ``ok``       - otherwise.

01.6 (integration freshness, page 36): :func:`integration_health` - delivery lag (age of the oldest event not
yet delivered and not dead), a ``stale`` flag (lag > :data:`DELIVERY_STALE_AFTER`), aggregates whose events
wait behind a dead-letter head (per-aggregate ordering, ``outbox.claim_batch``; REV-0130: an aggregate with a
dead letter and nothing behind it is not counted) and the events held behind them, open
conflicts and compensation records that still need a human (``MANUAL_REQUIRED`` / ``HOOK_FAILED``).
Exposed in ``GET /admin/health`` (``integration``) and in ``outbox_snapshot`` (reasons ``DELIVERY_STALE`` /
``ORDERING_BLOCKED``).

02.7 (PHASE_02 Security & Ops), command output only (``/admin/health`` is unchanged):

* :func:`import_health` - import batches of the sources an owning module APPLIES
  (``imports.SOURCE_APPLY_POLICIES``): batches whose apply FAILED and that are still not APPLIED (an audit row
  ``platform.integration.batch.apply_failed`` exists; event ``platform.integration.batch_apply_failed``),
  batches VALIDATED and waiting for the operator's apply, open conflict items per source. Reason
  ``IMPORT_APPLY_FAILED`` (``warn``) in ``outbox_status`` and ``job_status``.
* :func:`event_families` - undelivered / dead-letter counts per event family (``identity``, ``commercial``,
  ``platform.integration``, ...), every family of the event catalogue listed (zero when idle), so the PHASE_02
  events are visible next to the PHASE_00/01 ones.

03.7 (PHASE_03 Security & Ops), command output only again (``/admin/health`` is unchanged; its generic job
counts already include the ``dxf_extraction`` job runs):

* :func:`dxf_extraction_health` - the queue of the DXF extraction runner (``manage.py run_dxf_extractions``,
  job type ``dxf_extraction``): queued / running counts, RUNNING runs older than the runner lease (a crashed
  runner; the next pass fails them ``RUN_STALE``), the age of the oldest queued run, failures of the last 24 h
  and FAILED runs an approver may still re-queue (DEC-073 (a) PROVISIONAL, attempt < 3, not re-queued yet).
  Reasons ``DXF_RUN_STALE`` / ``DXF_QUEUE_BACKLOG`` (``warn``) in ``outbox_status`` and ``job_status``. A
  failed run is a normal outcome (unreadable file, hash mismatch) and is counted, not alarmed.
* The PHASE_03 events (``engineering``, ``toolroom``, ``supply``) are families of :func:`event_families`; a
  dead letter of the tool location projection consumer (REV-0337) raises ``DEAD_LETTER_PRESENT`` (critical)
  and an open compensation record (``integration.compensation_open``) like every other consumer.

04.7 (PHASE_04 Security & Ops), command output only again (``/admin/health`` is unchanged):

* :func:`bom_dry_run_health` - the legacy BOM dry-run reader (``manage.py bom_import_dry_run``, job type
  ``bom_import_dry_run``, DEC-031 (a)): STAGED imports waiting for the operator's dry run (count + oldest age;
  counted, not alarmed - the dry run is an operator step like an import apply), RUNNING job runs older than
  the runner lease (a crashed console run; reason ``BOM_DRY_RUN_STALE``), STAGED imports whose newest dry-run
  job FAILED (a transient failure that outlived the retries: nothing was written, the operator re-runs it;
  reason ``BOM_DRY_RUN_RETRY_NEEDED``), permanent failures of the last 24 h per machine code (import FAILED;
  a normal outcome - unreadable / wrong-hash file - counted, not alarmed) and column maps waiting for
  engineering's decision. Both reasons are ``warn``.
* The Rahkaran item list import (``manage.py import_rahkaran_items``, DEC-076 (a)) is an applied source of
  ``imports.SOURCE_APPLY_POLICIES`` since 04.6, so :func:`import_health` already lists it
  (``rahkaran_item_list_xlsx``: apply failed / awaiting apply / open conflicts / last applied; reason
  ``IMPORT_APPLY_FAILED``). The legacy BOM source has no apply policy (apply closed, DEC-031) and is shown by
  :func:`bom_dry_run_health` instead.
* The PHASE_04 events (``material``, ``engineering``) are families of :func:`event_families`.

06.7 (PHASE_06 Security & Ops), command output only (``job_status``; ``/admin/health`` is unchanged):

* :func:`warehouse_inputs_health` - the 06.6 warehouse input consumer (undelivered / retrying / dead-letter
  counts of its upstream event types, the highest attempt count of a retrying event, inputs lost to a dead
  letter, open input needs) and the Rahkaran stock import (give-ups since the last success and in 24 h per
  error code, attempts of the last give-up). Reasons ``WAREHOUSE_INPUT_LOST``, ``WAREHOUSE_INPUT_BACKLOG``,
  ``RAHKARAN_IMPORT_FAILED`` (``warn``).
* The PHASE_06 events (``warehouse``, ``qa``, ``supply``, ``platform.integration``) are families of
  :func:`event_families`.

11.6 (PHASE_11): the state of the assistant and its overdue texts (``ops/assistant_health``) are in both
commands; the runners and the queues of PHASE_11 (``ops/health.runner_status``) are in ``job_status``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from django.db import models
from django.db.models import Count, Exists, Max, Min, OuterRef, Q
from django.db.models.functions import Cast

from platform_core.engine.context import db_now
from platform_core.engine.outbox import INTEGRATION_POLICY, OutboxPolicy
from platform_core.integration.models import BatchStatus, ConflictItem, ConflictStatus, ImportBatch
from platform_core.models import (
    AuditEvent,
    CompensationOutcome,
    CompensationRecord,
    DeliveryStatus,
    OutboxEvent,
)

from .assistant_health import AssistantHealth, assistant_health, assistant_verdict

# TECHNICAL DEFAULT: a due event waiting longer than this = the dispatcher is not keeping up / not running.
DUE_BACKLOG_WARN: Final = timedelta(minutes=15)
# TECHNICAL DEFAULT (01.6): consumers are "stale" when the oldest undelivered event is older than this.
DELIVERY_STALE_AFTER: Final = timedelta(minutes=15)
VERDICTS: Final = ("ok", "warn", "critical")
UNDELIVERED: Final = (DeliveryStatus.PENDING, DeliveryStatus.FAILED, DeliveryStatus.DISPATCHED)


@dataclass(frozen=True)
class IntegrationHealth:
    lag_seconds: int | None
    stale: bool
    stale_after_seconds: int
    blocked_aggregates: int
    held_events: int
    open_conflicts: int
    compensation_open: int
    last_acked_at: datetime | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "lag_seconds": self.lag_seconds,
            "stale": self.stale,
            "stale_after_seconds": self.stale_after_seconds,
            "blocked_aggregates": self.blocked_aggregates,
            "held_events": self.held_events,
            "open_conflicts": self.open_conflicts,
            "compensation_open": self.compensation_open,
            "last_acked_at": self.last_acked_at.isoformat() if self.last_acked_at else None,
        }


def integration_health(*, using: str = "default", now: datetime | None = None) -> IntegrationHealth:
    """Read-only freshness / ordering / compensation view of the event pipeline (plain SELECTs)."""
    now = now if now is not None else db_now(using)
    qs = OutboxEvent.objects.using(using)
    oldest = qs.filter(delivery_status__in=UNDELIVERED).aggregate(o=Min("created_at"))["o"]
    lag = _age(now, oldest)
    held_qs = qs.filter(delivery_status__in=UNDELIVERED).filter(
        Exists(
            OutboxEvent.objects.using(using).filter(
                aggregate_type=OuterRef("aggregate_type"),
                aggregate_id=OuterRef("aggregate_id"),
                id__lt=OuterRef("id"),
                delivery_status=DeliveryStatus.DEAD_LETTER,
            )
        )
    )
    held = held_qs.count()
    # REV-0130: only aggregates that really have events waiting behind a dead letter (= the OpenAPI text); a
    # dead letter with nothing behind it is counted in ``dead_letters`` / DEAD_LETTER_PRESENT, not here.
    blocked = held_qs.values("aggregate_type", "aggregate_id").distinct().count() if held else 0
    return IntegrationHealth(
        lag_seconds=lag,
        stale=lag is not None and lag > DELIVERY_STALE_AFTER.total_seconds(),
        stale_after_seconds=int(DELIVERY_STALE_AFTER.total_seconds()),
        blocked_aggregates=blocked,
        held_events=held,
        open_conflicts=ConflictItem.objects.using(using).filter(status=ConflictStatus.OPEN).count(),
        compensation_open=CompensationRecord.objects.using(using)
        .filter(outcome__in=[CompensationOutcome.MANUAL_REQUIRED, CompensationOutcome.HOOK_FAILED])
        .count(),
        last_acked_at=qs.aggregate(a=Max("acked_at"))["a"],
    )


# ------------------------------------------------------------------------------------ imports (02.7)
APPLY_FAILED_AUDIT: Final = "platform.integration.batch.apply_failed"


@dataclass(frozen=True)
class SourceImportHealth:
    source_code: str
    apply_failed: int
    awaiting_apply: int
    open_conflicts: int
    last_apply_failed_at: datetime | None
    last_applied_at: datetime | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_code": self.source_code,
            "apply_failed": self.apply_failed,
            "awaiting_apply": self.awaiting_apply,
            "open_conflicts": self.open_conflicts,
            "last_apply_failed_at": _ts(self.last_apply_failed_at),
            "last_applied_at": _ts(self.last_applied_at),
        }


def import_health(*, using: str = "default") -> list[SourceImportHealth]:
    """Per source of ``imports.SOURCE_APPLY_POLICIES`` (plain SELECTs; counts and times only, never a value).

    ``apply_failed``: batches not APPLIED whose apply failed (``batch_apply_failed`` recorded) - a re-run of
    the import resumes them (compensation = rollback, staging kept). ``awaiting_apply``: VALIDATED batches
    without a recorded failure (the operator's apply has not run yet). Once a batch is APPLIED it no longer
    counts as failed, whatever happened before."""
    from platform_core.integration.imports import SOURCE_APPLY_POLICIES

    out: list[SourceImportHealth] = []
    audits = AuditEvent.objects.using(using).filter(
        action=APPLY_FAILED_AUDIT, resource_type="platform.import_batch"
    )
    for code in sorted(SOURCE_APPLY_POLICIES):
        batches = ImportBatch.objects.using(using).filter(source__code=code)
        # a failed apply leaves the batch VALIDATED (rollback); APPLIED / REJECTED batches are settled
        validated = batches.filter(status=BatchStatus.VALIDATED).annotate(rid=Cast("id", models.CharField()))
        waiting = set(validated.values_list("rid", flat=True))
        failures = audits.filter(resource_id__in=validated.values("rid"))
        failed = set(failures.values_list("resource_id", flat=True))
        out.append(
            SourceImportHealth(
                source_code=code,
                apply_failed=len(failed),
                awaiting_apply=len(waiting - failed),
                open_conflicts=ConflictItem.objects.using(using)
                .filter(source__code=code, status=ConflictStatus.OPEN)
                .count(),
                last_apply_failed_at=failures.aggregate(t=Max("occurred_at"))["t"],
                last_applied_at=batches.filter(status=BatchStatus.APPLIED).aggregate(t=Max("closed_at"))["t"],
            )
        )
    return out


def import_verdict(sources: list[SourceImportHealth]) -> list[str]:
    """Reasons: ``IMPORT_APPLY_FAILED`` when any source has a failed, not yet applied batch."""
    return ["IMPORT_APPLY_FAILED"] if any(s.apply_failed for s in sources) else []


def event_families(*, using: str = "default") -> dict[str, dict[str, int]]:
    """``family -> {"undelivered": n, "dead_letter": n}`` for every family of the event catalogue; events of a
    type outside the catalogue (synthetic test / drill types) are counted under ``other`` (no free text from
    the table is printed). Family = first segment of the event type, two segments for ``platform.*``
    (``platform.integration``, ``platform.workflow``, ...)."""
    from platform_core.engine.events import CATALOGUE

    out: dict[str, dict[str, int]] = {
        event_family(t): {"undelivered": 0, "dead_letter": 0} for t in CATALOGUE.event_types
    }
    out[OTHER_FAMILY] = {"undelivered": 0, "dead_letter": 0}
    rows = (
        OutboxEvent.objects.using(using)
        .filter(delivery_status__in=[*UNDELIVERED, DeliveryStatus.DEAD_LETTER])
        .values("event_type", "delivery_status")
        .annotate(n=Count("id"))
    )
    for row in rows:
        known = row["event_type"] in CATALOGUE
        slot = out[event_family(row["event_type"]) if known else OTHER_FAMILY]
        key = "dead_letter" if row["delivery_status"] == DeliveryStatus.DEAD_LETTER else "undelivered"
        slot[key] += row["n"]
    return dict(sorted(out.items()))


OTHER_FAMILY: Final = "other"


def event_family(event_type: str) -> str:
    parts = event_type.split(".")
    return ".".join(parts[:2]) if parts[0] == "platform" and len(parts) > 2 else parts[0]


def _ts(v: datetime | None) -> str | None:
    return v.isoformat() if v is not None else None


# ------------------------------------------------------------------------------- DXF extraction jobs (03.7)
# TECHNICAL DEFAULT (03.7): a QUEUED run waiting longer than this = the runner timer is not running / not
# keeping up (same window as the outbox due backlog). Ops confirm on staging.
DXF_QUEUE_BACKLOG_WARN: Final = timedelta(minutes=15)


@dataclass(frozen=True)
class DxfExtractionHealth:
    queued: int
    running: int
    stale_running: int
    failed_24h: int
    awaiting_retry: int
    oldest_queued_age_seconds: int | None
    oldest_running_age_seconds: int | None
    last_succeeded_at: datetime | None
    lease_seconds: int
    backlog_warn_seconds: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "queued": self.queued,
            "running": self.running,
            "stale_running": self.stale_running,
            "failed_24h": self.failed_24h,
            "awaiting_retry": self.awaiting_retry,
            "oldest_queued_age_seconds": self.oldest_queued_age_seconds,
            "oldest_running_age_seconds": self.oldest_running_age_seconds,
            "last_succeeded_at": _ts(self.last_succeeded_at),
            "lease_seconds": self.lease_seconds,
            "backlog_warn_seconds": self.backlog_warn_seconds,
        }


def dxf_extraction_health(*, using: str = "default", now: datetime | None = None) -> DxfExtractionHealth:
    """Counts and ages only (plain SELECTs; no artifact, file name, hash or text)."""
    from platform_core.engineering.dxf_jobs import RUNNER_POLICY
    from platform_core.engineering.models import MAX_EXTRACTION_ATTEMPTS, DxfExtractionRun, RunState

    now = now if now is not None else db_now(using)
    runs = DxfExtractionRun.objects.using(using)
    queued = runs.filter(state=RunState.QUEUED).aggregate(n=Count("id"), oldest=Min("created_at"))
    running = runs.filter(state=RunState.RUNNING).aggregate(n=Count("id"), oldest=Min("started_at"))
    retried = runs.filter(retry_of__isnull=False).values("retry_of_id")
    return DxfExtractionHealth(
        queued=queued["n"],
        running=running["n"],
        stale_running=runs.filter(state=RunState.RUNNING, started_at__lt=now - RUNNER_POLICY.lease).count(),
        failed_24h=runs.filter(state=RunState.FAILED, finished_at__gte=now - timedelta(hours=24)).count(),
        awaiting_retry=runs.filter(state=RunState.FAILED, attempt_no__lt=MAX_EXTRACTION_ATTEMPTS)
        .exclude(pk__in=retried)
        .count(),
        oldest_queued_age_seconds=_age(now, queued["oldest"]),
        oldest_running_age_seconds=_age(now, running["oldest"]),
        last_succeeded_at=runs.filter(state=RunState.SUCCEEDED).aggregate(t=Max("finished_at"))["t"],
        lease_seconds=int(RUNNER_POLICY.lease.total_seconds()),
        backlog_warn_seconds=int(DXF_QUEUE_BACKLOG_WARN.total_seconds()),
    )


def dxf_extraction_verdict(h: DxfExtractionHealth) -> list[str]:
    """Reasons ``DXF_RUN_STALE`` (a RUNNING run older than the lease) and ``DXF_QUEUE_BACKLOG`` (the oldest
    QUEUED run waits longer than :data:`DXF_QUEUE_BACKLOG_WARN`); both ``warn``."""
    reasons: list[str] = []
    if h.stale_running:
        reasons.append("DXF_RUN_STALE")
    if h.oldest_queued_age_seconds is not None and h.oldest_queued_age_seconds > h.backlog_warn_seconds:
        reasons.append("DXF_QUEUE_BACKLOG")
    return reasons


# ------------------------------------------------------------------------------- BOM dry-run jobs (04.7)
BOM_DRY_RUN_JOB_TYPE: Final = "bom_import_dry_run"


@dataclass(frozen=True)
class BomDryRunHealth:
    staged: int
    oldest_staged_age_seconds: int | None
    running: int
    stale_running: int
    retry_needed: int
    failed_24h: dict[str, int]
    awaiting_decision: int
    last_succeeded_at: datetime | None
    lease_seconds: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "staged": self.staged,
            "oldest_staged_age_seconds": self.oldest_staged_age_seconds,
            "running": self.running,
            "stale_running": self.stale_running,
            "retry_needed": self.retry_needed,
            "failed_24h": dict(sorted(self.failed_24h.items())),
            "awaiting_decision": self.awaiting_decision,
            "last_succeeded_at": _ts(self.last_succeeded_at),
            "lease_seconds": self.lease_seconds,
        }


def bom_dry_run_health(*, using: str = "default", now: datetime | None = None) -> BomDryRunHealth:
    """Counts, ages and machine failure codes only (plain SELECTs; no file name, hash, cell or person)."""
    from platform_core.engineering.bom_models import (
        BomImport,
        BomImportColumnMap,
        BomImportState,
        ColumnMapStatus,
    )
    from platform_core.engineering.dxf_jobs import RUNNER_POLICY
    from platform_core.jobs.models import JobRun, JobState

    now = now if now is not None else db_now(using)
    imports = BomImport.objects.using(using)
    staged = imports.filter(state=BomImportState.STAGED).aggregate(n=Count("id"), oldest=Min("created_at"))
    runs = JobRun.objects.using(using).filter(job_type_id=BOM_DRY_RUN_JOB_TYPE)
    # the dry run's task key is "<job type>:<import id>:<nonce>" (bom_workbook_import.dry_run_bom_import)
    retry_needed = 0
    for imp_id in imports.filter(state=BomImportState.STAGED).values_list("id", flat=True):
        newest = (
            runs.filter(task_key__startswith=f"{BOM_DRY_RUN_JOB_TYPE}:{imp_id}:", finished_at__isnull=False)
            .order_by("-finished_at", "-id")
            .values_list("state", flat=True)
            .first()
        )
        retry_needed += newest == JobState.FAILED
    failed: dict[str, int] = {}
    rows = (
        imports.filter(state=BomImportState.FAILED, updated_at__gte=now - timedelta(hours=24))
        .values("failure_code")
        .annotate(n=Count("id"))
    )
    for row in rows:
        failed[row["failure_code"] or "UNKNOWN"] = row["n"]
    return BomDryRunHealth(
        staged=staged["n"],
        oldest_staged_age_seconds=_age(now, staged["oldest"]),
        running=runs.filter(state=JobState.RUNNING).count(),
        stale_running=runs.filter(state=JobState.RUNNING, started_at__lt=now - RUNNER_POLICY.lease).count(),
        retry_needed=retry_needed,
        failed_24h=failed,
        awaiting_decision=BomImportColumnMap.objects.using(using)
        .filter(status=ColumnMapStatus.PROPOSED)
        .count(),
        last_succeeded_at=runs.filter(state=JobState.SUCCEEDED).aggregate(t=Max("finished_at"))["t"],
        lease_seconds=int(RUNNER_POLICY.lease.total_seconds()),
    )


def bom_dry_run_verdict(h: BomDryRunHealth) -> list[str]:
    """Reasons ``BOM_DRY_RUN_STALE`` (a RUNNING dry-run job older than the lease) and
    ``BOM_DRY_RUN_RETRY_NEEDED`` (a STAGED import whose newest dry-run job FAILED); both ``warn``."""
    reasons: list[str] = []
    if h.stale_running:
        reasons.append("BOM_DRY_RUN_STALE")
    if h.retry_needed:
        reasons.append("BOM_DRY_RUN_RETRY_NEEDED")
    return reasons


# ------------------------------------------------------------------------------- capacity solver jobs (05.6)
# TECHNICAL DEFAULT (05.6): a QUEUED solver run waiting longer than this = the ``run_capacity_solves`` timer
# is not running / not keeping up (same window as the DXF queue). The lease is the worker's RUNNING lease
# (``planning.runs.WORKER_POLICY.lease``). Ops confirm on staging.
CAPACITY_QUEUE_BACKLOG_WARN: Final = timedelta(minutes=15)


@dataclass(frozen=True)
class CapacitySolveHealth:
    queued: int
    running: int
    stale_running: int
    failed_24h: dict[str, int]
    oldest_queued_age_seconds: int | None
    last_succeeded_at: datetime | None
    lease_seconds: int
    backlog_warn_seconds: int
    # planning input consumer (05.6): inputs lost to a dead letter and not replayed; open repair needs
    planning_inputs_lost: int
    open_repair_needs: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "queued": self.queued,
            "running": self.running,
            "stale_running": self.stale_running,
            "failed_24h": dict(sorted(self.failed_24h.items())),
            "oldest_queued_age_seconds": self.oldest_queued_age_seconds,
            "last_succeeded_at": _ts(self.last_succeeded_at),
            "lease_seconds": self.lease_seconds,
            "backlog_warn_seconds": self.backlog_warn_seconds,
            "planning_inputs_lost": self.planning_inputs_lost,
            "open_repair_needs": self.open_repair_needs,
        }


def capacity_solve_health(*, using: str = "default", now: datetime | None = None) -> CapacitySolveHealth:
    """Counts, ages and machine error codes only (plain SELECTs; no scenario code, title or person)."""
    from platform_core.planning.integration import _lost_inputs
    from platform_core.planning.integration_models import PlanningRepairNeed, RepairNeedStatus
    from platform_core.planning.models import RunState, ScenarioRun
    from platform_core.planning.runs import WORKER_POLICY

    now = now if now is not None else db_now(using)
    runs = ScenarioRun.objects.using(using)
    queued = runs.filter(state=RunState.QUEUED).aggregate(n=Count("id"), oldest=Min("queued_at"))
    active = (RunState.RUNNING, RunState.CANCEL_REQUESTED)
    failed: dict[str, int] = {}
    rows = (
        runs.filter(state=RunState.FAILED, finished_at__gte=now - timedelta(hours=24))
        .values("error_code")
        .annotate(n=Count("id"))
    )
    for row in rows:
        failed[row["error_code"] or "UNKNOWN"] = row["n"]
    return CapacitySolveHealth(
        queued=queued["n"],
        running=runs.filter(state__in=active).count(),
        stale_running=runs.filter(state__in=active, started_at__lt=now - WORKER_POLICY.lease).count(),
        failed_24h=failed,
        oldest_queued_age_seconds=_age(now, queued["oldest"]),
        last_succeeded_at=runs.filter(state=RunState.SUCCEEDED).aggregate(t=Max("finished_at"))["t"],
        lease_seconds=int(WORKER_POLICY.lease.total_seconds()),
        backlog_warn_seconds=int(CAPACITY_QUEUE_BACKLOG_WARN.total_seconds()),
        planning_inputs_lost=_lost_inputs(using),  # REV-0561: same database as the other counts
        open_repair_needs=PlanningRepairNeed.objects.using(using)
        .filter(status=RepairNeedStatus.OPEN)
        .count(),
    )


def capacity_solve_verdict(h: CapacitySolveHealth) -> list[str]:
    """Reasons ``CAPACITY_SOLVE_STALE`` (a run RUNNING longer than the worker lease: the worker died; the
    next pass fails it ``RUN_STALE``), ``CAPACITY_SOLVE_BACKLOG`` (the oldest QUEUED run waits longer than
    :data:`CAPACITY_QUEUE_BACKLOG_WARN`: the timer is not running) and ``PLANNING_INPUT_LOST`` (an upstream
    input of planning was dead-lettered and neither replayed nor discarded by the owner: freshness is
    INPUT_UNKNOWN; REV-0560); all ``warn``. Open
    repair needs are a planner's queue (page 31), not an ops alarm: counted only."""
    reasons: list[str] = []
    if h.stale_running:
        reasons.append("CAPACITY_SOLVE_STALE")
    if h.oldest_queued_age_seconds is not None and h.oldest_queued_age_seconds > h.backlog_warn_seconds:
        reasons.append("CAPACITY_SOLVE_BACKLOG")
    if h.planning_inputs_lost:
        reasons.append("PLANNING_INPUT_LOST")
    return reasons


# ----------------------------------------------------------------- warehouse inputs + Rahkaran import (06.7)
# TECHNICAL DEFAULT (06.7): an upstream event of the warehouse consumer waiting longer than this = backlog.
WAREHOUSE_INPUT_BACKLOG_WARN: Final = timedelta(minutes=15)
IMPORT_FAILED_EVENT: Final = "platform.integration.import_failed"


@dataclass(frozen=True)
class WarehouseInputsHealth:
    """The 06.6 warehouse input consumer (``warehouse.material_inputs``) and the Rahkaran stock import with
    its retries (``phase06_import.import_stock_workbook_with_retry``): counts, ages, attempts and machine
    error codes only."""

    consumer: str
    undelivered: int
    retrying: int
    max_attempts_retrying: int | None
    dead_letters: int
    lost_inputs: int
    oldest_undelivered_age_seconds: int | None
    backlog_warn_seconds: int
    open_input_needs: int
    delivery_failed_needs: int
    last_signal_at: datetime | None
    import_source_code: str
    import_failures_since_success: int
    import_failures_24h: dict[str, int]
    last_import_failed_at: datetime | None
    last_import_failed_attempts: int | None
    last_import_success_at: datetime | None
    import_retry_max_attempts: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "consumer": self.consumer,
            "undelivered": self.undelivered,
            "retrying": self.retrying,
            "max_attempts_retrying": self.max_attempts_retrying,
            "dead_letters": self.dead_letters,
            "lost_inputs": self.lost_inputs,
            "oldest_undelivered_age_seconds": self.oldest_undelivered_age_seconds,
            "backlog_warn_seconds": self.backlog_warn_seconds,
            "open_input_needs": self.open_input_needs,
            "delivery_failed_needs": self.delivery_failed_needs,
            "last_signal_at": _ts(self.last_signal_at),
            "import": {
                "source_code": self.import_source_code,
                "failures_since_success": self.import_failures_since_success,
                "failures_24h": dict(sorted(self.import_failures_24h.items())),
                "last_failed_at": _ts(self.last_import_failed_at),
                "last_failed_attempts": self.last_import_failed_attempts,
                "last_success_at": _ts(self.last_import_success_at),
                "retry_max_attempts": self.import_retry_max_attempts,
            },
        }


def warehouse_inputs_health(*, using: str = "default", now: datetime | None = None) -> WarehouseInputsHealth:
    """Plain SELECTs. Delivery side: upstream events of the subscribed types not delivered yet, those waiting
    for a retry (FAILED, attempts so far), dead letters, inputs lost to a dead letter and neither replayed nor
    discarded (``warehouse.integration.lost_inputs``), open input needs (the warehouse queue, counted only).
    Import side: give-up records of the Rahkaran import (``platform.integration.import_failed``; attempts and
    error code only) since the source's last success and in the last 24 h. A retry that succeeded leaves no
    record (by design: the batch is the evidence), so retries are visible only when they gave up."""
    from platform_core.integration.imports import APPLY_RETRY_POLICY
    from platform_core.integration.models import IntegrationSource
    from platform_core.warehouse import integration as wi
    from platform_core.warehouse.integration_models import (
        InputNeedReason,
        InputNeedStatus,
        WarehouseInputNeed,
        WarehouseInputSignal,
    )

    now = now if now is not None else db_now(using)
    events = OutboxEvent.objects.using(using).filter(event_type__in=sorted(wi.EVENTS))
    agg = events.aggregate(
        undelivered=Count("id", filter=Q(delivery_status__in=UNDELIVERED)),
        oldest=Min("created_at", filter=Q(delivery_status__in=UNDELIVERED)),
        retrying=Count("id", filter=Q(delivery_status=DeliveryStatus.FAILED)),
        max_attempts=Max("attempts", filter=Q(delivery_status=DeliveryStatus.FAILED)),
        dead=Count("id", filter=Q(delivery_status=DeliveryStatus.DEAD_LETTER)),
    )
    needs = WarehouseInputNeed.objects.using(using).filter(status=InputNeedStatus.OPEN)
    src = IntegrationSource.objects.using(using).filter(code=wi.RAHKARAN_SOURCE).first()
    failures = OutboxEvent.objects.using(using).filter(
        event_type=IMPORT_FAILED_EVENT, payload__source_code=wi.RAHKARAN_SOURCE
    )
    since = failures
    if src is not None and src.last_success_at is not None:
        since = failures.filter(created_at__gt=src.last_success_at)
    codes: dict[str, int] = {}
    for payload in failures.filter(created_at__gte=now - timedelta(hours=24)).values_list(
        "payload", flat=True
    ):
        code = str((payload or {}).get("error_code") or "UNKNOWN")[:40]
        codes[code] = codes.get(code, 0) + 1
    last = failures.order_by("-created_at", "-id").values_list("created_at", "payload").first()
    last_attempts = (last[1] or {}).get("attempts") if last is not None else None
    return WarehouseInputsHealth(
        consumer=wi.CONSUMER,
        undelivered=int(agg["undelivered"]),
        retrying=int(agg["retrying"]),
        max_attempts_retrying=agg["max_attempts"],
        dead_letters=int(agg["dead"]),
        lost_inputs=wi.lost_inputs(using),
        oldest_undelivered_age_seconds=_age(now, agg["oldest"]),
        backlog_warn_seconds=int(WAREHOUSE_INPUT_BACKLOG_WARN.total_seconds()),
        open_input_needs=needs.count(),
        delivery_failed_needs=needs.filter(reason=InputNeedReason.INPUT_DELIVERY_FAILED).count(),
        last_signal_at=WarehouseInputSignal.objects.using(using).aggregate(t=Max("received_at"))["t"],
        import_source_code=wi.RAHKARAN_SOURCE,
        import_failures_since_success=since.count(),
        import_failures_24h=codes,
        last_import_failed_at=last[0] if last is not None else None,
        last_import_failed_attempts=int(last_attempts) if isinstance(last_attempts, int) else None,
        last_import_success_at=src.last_success_at if src is not None else None,
        import_retry_max_attempts=APPLY_RETRY_POLICY.max_attempts,
    )


def warehouse_inputs_verdict(h: WarehouseInputsHealth) -> list[str]:
    """Reasons, all ``warn``: ``WAREHOUSE_INPUT_LOST`` (an input of the warehouse was dead-lettered and
    neither replayed nor discarded by the owner: freshness INPUT_UNKNOWN), ``WAREHOUSE_INPUT_BACKLOG`` (the
    oldest undelivered upstream event of the consumer waits longer than
    :data:`WAREHOUSE_INPUT_BACKLOG_WARN`: the dispatcher is not keeping up / not running) and
    ``RAHKARAN_IMPORT_FAILED`` (an import gave up after its retries since the source's last success). A dead
    letter itself is ``DEAD_LETTER_PRESENT`` (critical) of ``outbox_status``; open input needs are the
    warehouse's queue (page 49), counted only."""
    reasons: list[str] = []
    if h.lost_inputs:
        reasons.append("WAREHOUSE_INPUT_LOST")
    if (
        h.oldest_undelivered_age_seconds is not None
        and h.oldest_undelivered_age_seconds > h.backlog_warn_seconds
    ):
        reasons.append("WAREHOUSE_INPUT_BACKLOG")
    if h.import_failures_since_success:
        reasons.append("RAHKARAN_IMPORT_FAILED")
    return reasons


# ------------------------------------------------------------------------------- housekeeping jobs (01.7)
# TECHNICAL DEFAULT (01.7): a housekeeping job type without a SUCCEEDED run in this window is "overdue". The
# intended schedule is daily (docs/ops/JOB_MONITORING.md); 26 h leaves 2 h slack. Ops confirm on staging.
HOUSEKEEPING_MAX_AGE: Final = timedelta(hours=26)


@dataclass(frozen=True)
class HousekeepingJob:
    job_type: str
    last_state: str | None
    last_succeeded_at: datetime | None
    last_failed_at: datetime | None
    last_error_code: str | None
    max_age_seconds: int
    overdue: bool
    failing: bool

    def as_dict(self) -> dict[str, Any]:
        def ts(v: datetime | None) -> str | None:
            return v.isoformat() if v is not None else None

        return {
            "job_type": self.job_type,
            "last_state": self.last_state,
            "last_succeeded_at": ts(self.last_succeeded_at),
            "last_failed_at": ts(self.last_failed_at),
            "last_error_code": self.last_error_code,
            "max_age_seconds": self.max_age_seconds,
            "overdue": self.overdue,
            "failing": self.failing,
        }


def housekeeping_health(*, using: str = "default", now: datetime | None = None) -> list[HousekeepingJob]:
    """Per housekeeping job type (``jobs.service.HOUSEKEEPING_TYPES`` that have a seeded definition): newest
    run state, last success / failure, ``overdue`` (no success within :data:`HOUSEKEEPING_MAX_AGE` - also when
    it never ran: PHASE_01 has no scheduler, the honest answer is "overdue") and ``failing`` (newest finished
    run FAILED). Plain SELECTs; machine error codes only."""
    from platform_core.jobs.models import JobDefinition, JobRun, JobState
    from platform_core.jobs.service import HOUSEKEEPING_TYPES

    now = now if now is not None else db_now(using)
    seeded = set(
        JobDefinition.objects.using(using)
        .filter(job_type__in=HOUSEKEEPING_TYPES)
        .values_list("job_type", flat=True)
    )
    runs = JobRun.objects.using(using)
    out: list[HousekeepingJob] = []
    for job_type in HOUSEKEEPING_TYPES:
        if job_type not in seeded:
            continue
        mine = runs.filter(job_type_id=job_type)
        newest = mine.order_by("-queued_at", "-id").values_list("state", flat=True).first()
        ok_at = mine.filter(state=JobState.SUCCEEDED).aggregate(t=Max("finished_at"))["t"]
        last_finished = (
            mine.filter(finished_at__isnull=False)
            .order_by("-finished_at")
            .values("state", "error_code")
            .first()
        )
        failed_at = mine.filter(state=JobState.FAILED).aggregate(t=Max("finished_at"))["t"]
        failing = bool(last_finished and last_finished["state"] == JobState.FAILED)
        out.append(
            HousekeepingJob(
                job_type=job_type,
                last_state=newest,
                last_succeeded_at=ok_at,
                last_failed_at=failed_at,
                last_error_code=(last_finished["error_code"] or None) if failing and last_finished else None,
                max_age_seconds=int(HOUSEKEEPING_MAX_AGE.total_seconds()),
                overdue=ok_at is None or now - ok_at > HOUSEKEEPING_MAX_AGE,
                failing=failing,
            )
        )
    return out


def housekeeping_verdict(jobs: list[HousekeepingJob]) -> tuple[str, list[str]]:
    """``warn`` with reasons ``HOUSEKEEPING_FAILING`` / ``HOUSEKEEPING_OVERDUE``, else ``ok``."""
    reasons: list[str] = []
    if any(j.failing for j in jobs):
        reasons.append("HOUSEKEEPING_FAILING")
    if any(j.overdue for j in jobs):
        reasons.append("HOUSEKEEPING_OVERDUE")
    return ("warn" if reasons else "ok"), reasons


@dataclass(frozen=True)
class OutboxSnapshot:
    checked_at: datetime
    counts: dict[str, int]
    due_now: int
    oldest_due_age_seconds: int | None
    oldest_pending_age_seconds: int | None
    stale_dispatched: int
    dead_letters: int
    oldest_dead_letter_at: datetime | None
    last_dispatched_at: datetime | None
    last_acked_at: datetime | None
    open_conflicts: int
    lease_seconds: int
    verdict: str
    reasons: list[str] = field(default_factory=list)
    integration: IntegrationHealth | None = None
    imports: list[SourceImportHealth] = field(default_factory=list)
    families: dict[str, dict[str, int]] = field(default_factory=dict)
    dxf_extraction: DxfExtractionHealth | None = None
    bom_dry_run: BomDryRunHealth | None = None
    assistant: AssistantHealth | None = None

    def as_dict(self) -> dict[str, Any]:
        def ts(v: datetime | None) -> str | None:
            return v.isoformat() if v is not None else None

        return {
            "checked_at": ts(self.checked_at),
            "counts": dict(self.counts),
            "due_now": self.due_now,
            "oldest_due_age_seconds": self.oldest_due_age_seconds,
            "oldest_pending_age_seconds": self.oldest_pending_age_seconds,
            "stale_dispatched": self.stale_dispatched,
            "dead_letters": self.dead_letters,
            "oldest_dead_letter_at": ts(self.oldest_dead_letter_at),
            "last_dispatched_at": ts(self.last_dispatched_at),
            "last_acked_at": ts(self.last_acked_at),
            "open_conflicts": self.open_conflicts,
            "lease_seconds": self.lease_seconds,
            "verdict": self.verdict,
            "reasons": list(self.reasons),
            "integration": self.integration.as_dict() if self.integration is not None else None,
            "imports": [i.as_dict() for i in self.imports],
            "event_families": {k: dict(v) for k, v in self.families.items()},
            "dxf_extraction": self.dxf_extraction.as_dict() if self.dxf_extraction is not None else None,
            "bom_dry_run": self.bom_dry_run.as_dict() if self.bom_dry_run is not None else None,
            "assistant": self.assistant.as_dict() if self.assistant is not None else None,
        }


def _age(now: datetime, then: datetime | None) -> int | None:
    return None if then is None else max(0, int((now - then).total_seconds()))


@dataclass(frozen=True)
class DeliveryFigures:
    """The event queue alone, without the health of the modules that :func:`outbox_snapshot` adds."""

    counts: dict[str, int]
    due_now: int
    oldest_due_age: int | None
    oldest_pending_at: datetime | None
    stale: int
    integration: IntegrationHealth
    reasons: list[str]


def delivery_figures(
    *, policy: OutboxPolicy = INTEGRATION_POLICY, using: str = "default", now: datetime | None = None
) -> DeliveryFigures:
    now = now if now is not None else db_now(using)
    qs = OutboxEvent.objects.using(using)
    counts = {s: 0 for s in DeliveryStatus.values}
    for row in qs.values("delivery_status").annotate(n=Count("id")):
        counts[row["delivery_status"]] = row["n"]
    waiting = Q(delivery_status__in=[DeliveryStatus.PENDING, DeliveryStatus.FAILED])
    due = qs.filter(waiting, next_attempt_at__lte=now)
    agg_due = due.aggregate(n=Count("id"), oldest=Min("next_attempt_at"))
    oldest_pending = qs.filter(waiting).aggregate(oldest=Min("created_at"))["oldest"]
    stale = qs.filter(
        delivery_status=DeliveryStatus.DISPATCHED, dispatched_at__lte=now - policy.lease
    ).count()
    oldest_due_age = _age(now, agg_due["oldest"])
    reasons: list[str] = []
    if counts[DeliveryStatus.DEAD_LETTER]:
        reasons.append("DEAD_LETTER_PRESENT")
    if stale:
        reasons.append("STALE_DISPATCHED")
    if oldest_due_age is not None and oldest_due_age > DUE_BACKLOG_WARN.total_seconds():
        reasons.append("DUE_BACKLOG")
    health = integration_health(using=using, now=now)
    if health.stale:
        reasons.append("DELIVERY_STALE")
    if health.held_events:
        reasons.append("ORDERING_BLOCKED")
    return DeliveryFigures(counts, agg_due["n"], oldest_due_age, oldest_pending, stale, health, reasons)


def outbox_snapshot(
    *, policy: OutboxPolicy = INTEGRATION_POLICY, using: str = "default", now: datetime | None = None
) -> OutboxSnapshot:
    now = now if now is not None else db_now(using)
    queue = delivery_figures(policy=policy, using=using, now=now)
    qs = OutboxEvent.objects.using(using)
    oldest_dead = qs.filter(delivery_status=DeliveryStatus.DEAD_LETTER).aggregate(o=Min("occurred_at"))["o"]
    last = qs.aggregate(dispatched=Max("dispatched_at"), acked=Max("acked_at"))
    dead, reasons = queue.counts[DeliveryStatus.DEAD_LETTER], list(queue.reasons)
    imports = import_health(using=using)
    reasons.extend(import_verdict(imports))
    dxf = dxf_extraction_health(using=using, now=now)
    reasons.extend(dxf_extraction_verdict(dxf))
    bom_dry = bom_dry_run_health(using=using, now=now)
    reasons.extend(bom_dry_run_verdict(bom_dry))
    assistant = assistant_health(using=using, now=now)
    reasons.extend(assistant_verdict(assistant))
    verdict = "critical" if dead else ("warn" if reasons else "ok")
    return OutboxSnapshot(
        checked_at=now,
        counts=queue.counts,
        due_now=queue.due_now,
        oldest_due_age_seconds=queue.oldest_due_age,
        oldest_pending_age_seconds=_age(now, queue.oldest_pending_at),
        stale_dispatched=queue.stale,
        dead_letters=dead,
        oldest_dead_letter_at=oldest_dead,
        last_dispatched_at=last["dispatched"],
        last_acked_at=last["acked"],
        open_conflicts=queue.integration.open_conflicts,
        lease_seconds=int(policy.lease.total_seconds()),
        verdict=verdict,
        reasons=reasons,
        integration=queue.integration,
        imports=imports,
        families=event_families(using=using),
        dxf_extraction=dxf,
        bom_dry_run=bom_dry,
        assistant=assistant,
    )
