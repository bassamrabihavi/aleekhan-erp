"""Planning integration (PHASE_05 / 05.6): the planning input consumer, the repair-need queue of the committed
schedule and the input-freshness read model.

Scope (PHASE_05.md 05.6 "only the relevant sources / events; staging, retries, backoff, compensation,
freshness and conflict queue; no direct change of another module"):

* **Consumer** ``planning.input_freshness`` (registered in ``integration.dispatcher``) subscribes to the
  upstream events that change an input of planning (:data:`KIND_BY_EVENT`): PHASE_02 order released /
  changed / cancelled and serial cancelled / snapshot added; PHASE_03 tool copies received / moved, die /
  jig / cliche revisions approved / superseded and supplier promises; PHASE_04 technical package released /
  superseded and time standard published / superseded / flagged for revalidation. It writes ONLY Planning
  tables: one ``planning_input_signal`` row (staging, append-only) per event and, when the COMMITTED
  schedule version is hit, one ``planning_repair_need`` per (version, reason, serial). It reads other
  modules' tables read-only (the same reads the snapshot builder makes) and never writes them; it never
  edits a committed schedule, an operation instance or a commitment.
* **Delivery**: the framework of 00.6 / 01.6 - at least once from the outbox, inbox dedupe per (consumer,
  event) (``process_once``), retries with exponential backoff + jitter (``INTEGRATION_POLICY``), DEAD_LETTER
  after the last attempt, per-aggregate ordering. The handler is idempotent on its own as well (UNIQUE
  (source event, delivery); one OPEN need per (version, reason, serial) - a concurrent raise loses the
  UNIQUE race in a savepoint and is skipped).
* **Compensation** (dead letter): :func:`compensate` records the lost input (``delivery`` DEAD_LETTERED,
  scope GLOBAL) so every freshness answer turns ``INPUT_UNKNOWN`` until the event is replayed and processed,
  and - for an event that can invalidate the committed schedule - raises the need ``INPUT_DELIVERY_FAILED``
  on the COMMITTED version. Compensation never repairs: the planner starts a REPAIR scenario
  (``startScheduleRepair``) or dismisses the need with a reason (:func:`resolve_repair_need`).
* **Committed schedule**: a new committed version (``apply.apply_scenario_run``) closes every OPEN need of
  the superseded version (``VERSION_SUPERSEDED``) and carries over to the new version those that still apply
  (:func:`carry_over`).
* **Freshness** (:func:`input_freshness`): per committed version and per run - signals since the commit /
  since the run snapshot, open needs, undelivered and dead-lettered upstream events; the state is never
  "current" while an input is lost or still waiting for delivery. Scenario runs stay protected at apply by
  the input hash (``INPUT_SNAPSHOT_STALE``); this read model only makes the staleness visible early.

Not decided / not modelled (listed in the 05.6 report): tool availability is not a constraint of the
PHASE_05 solver (``TOOL_PROMISE`` stays an unverified constraint, C-167), so tool signals mark freshness
only and never raise a need; a re-released package that pins the same OPC revision is not a change.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter
from collections.abc import Iterable
from typing import Any, Final

from django.db import IntegrityError, connection, transaction
from django.db.models import DateTimeField, Func
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.consumers import EventHandler, HandlerContext
from platform_core.engine.context import RequestContext, db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.outbox import EventEnvelope
from platform_core.engine.uow import UnitOfWork, unit_of_work

from .integration_models import (
    PlanningInputSignal,
    PlanningRepairNeed,
    RepairNeedStatus,
    RepairReason,
    RepairResolution,
    SignalDelivery,
    SignalKind,
    SignalScope,
)
from .models import OperationInstance, ScenarioRun, ScheduleStatus, ScheduleVersion
from .p5common import authorize, check_version, lock, reason5, record5
from .refusals import R5, refuse

CONSUMER: Final = "planning.input_freshness"
SC_MANAGE: Final = "planning.scenario.manage"
NEED_RES: Final = "planning.repair_need"
K = SignalKind

KIND_BY_EVENT: Final[dict[str, SignalKind]] = {
    # PHASE_02 - firm demand (order lines RELEASED_TO_PLAN with their serial)
    "commercial.order.released": K.ORDER_RELEASED,
    "commercial.order.changed": K.ORDER_CHANGED,
    "commercial.order.cancelled": K.ORDER_CANCELLED,
    "identity.serial.cancelled": K.SERIAL_CANCELLED,
    "identity.serial.snapshot_added": K.ORDER_CHANGED,
    # PHASE_03 - tools (availability is not a PHASE_05 solver constraint: freshness only, C-167)
    "toolroom.receipt.posted": K.TOOL_AVAILABILITY,
    "toolroom.instance.moved": K.TOOL_AVAILABILITY,
    **{
        f"engineering.{k}_revision.{v}": K.TOOL_REVISION
        for k in ("die", "jig", "cliche")
        for v in ("approved", "superseded")
    },
    "supply.tool_fabrication.promise_recorded": K.TOOL_PROMISE,
    # PHASE_04 - route and durations of a serial
    "engineering.package.released": K.PACKAGE_RELEASED,
    "engineering.package.superseded": K.PACKAGE_SUPERSEDED,
    "engineering.time_standard.published": K.STANDARD_PUBLISHED,
    "engineering.time_standard.superseded": K.STANDARD_SUPERSEDED,
    "engineering.time_standard.revalidation_flagged": K.STANDARD_REVALIDATION,
}
EVENTS: Final = frozenset(KIND_BY_EVENT)

# kinds that can make the COMMITTED version invalid for a serial -> repair need reason
NEED_REASON: Final[dict[SignalKind, RepairReason]] = {
    K.SERIAL_CANCELLED: RepairReason.SERIAL_CANCELLED,
    K.ORDER_CANCELLED: RepairReason.ORDER_CANCELLED,
    K.ORDER_CHANGED: RepairReason.ORDER_CHANGED,
    K.PACKAGE_SUPERSEDED: RepairReason.PACKAGE_SUPERSEDED,
    K.STANDARD_SUPERSEDED: RepairReason.STANDARD_SUPERSEDED,
    K.STANDARD_REVALIDATION: RepairReason.STANDARD_REVALIDATION,
}
# kinds that may add schedulable demand to any run (a new released order / package): never serial-limited
ADDS_DEMAND: Final = frozenset({K.ORDER_RELEASED, K.PACKAGE_RELEASED})
_LOCK_RETRIES: Final = 3


def _clock() -> Func:
    """``clock_timestamp()``: the receipt time of a signal is the insert time (after the share lock wait), not
    the start of the consumer's transaction - a signal stored after a commit is never dated before it."""
    return Func(function="clock_timestamp", output_field=DateTimeField())


# --------------------------------------------------------------------------------------- read-only lookups
def _committed_for_share() -> ScheduleVersion | None:
    """The COMMITTED version, row-locked ``FOR SHARE`` (an apply holds it ``FOR UPDATE``): a need is raised
    either before an apply (the apply then carries it over) or after it (on the new version) - never on a
    version that is being superseded. READ COMMITTED: after waiting, the superseded row no longer matches; the
    next statement sees the new version."""
    for _ in range(_LOCK_RETRIES):
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.planning_schedule_version WHERE status = %s FOR SHARE",
                [ScheduleStatus.COMMITTED],
            )
            row = cur.fetchone()
        if row is not None:
            return ScheduleVersion.objects.get(pk=row[0])
        if not ScheduleVersion.objects.filter(status=ScheduleStatus.COMMITTED).exists():
            return None
    return ScheduleVersion.objects.filter(status=ScheduleStatus.COMMITTED).first()


def _order_serials(order_id: str) -> list[str]:
    from platform_core.commercial.models import CustomerOrderLine

    return sorted(
        str(s)
        for s in CustomerOrderLine.objects.filter(
            order_id=uuid.UUID(order_id), serial__isnull=False
        ).values_list("serial_id", flat=True)
    )


def _style_revision_serials(style_revision_id: Any) -> list[str]:
    from platform_core.commercial.models import CustomerOrderLine

    return sorted(
        str(s)
        for s in CustomerOrderLine.objects.filter(
            style_revision_id=style_revision_id, serial__isnull=False
        ).values_list("serial_id", flat=True)
    )


def _package(package_id: str) -> Any:
    from platform_core.engineering.models import TechnicalPackage

    return TechnicalPackage.objects.filter(pk=package_id).first()


def current_route(style_revision_id: Any) -> Any:
    """OPC revision pinned by the newest RELEASED package of a style revision (None: no release)."""
    from platform_core.engineering.models import PackageStatus, TechnicalPackage

    return (
        TechnicalPackage.objects.filter(style_revision_id=style_revision_id, status=PackageStatus.RELEASED)
        .order_by("-revision_no")
        .values_list("released_opc_revision_id", flat=True)
        .first()
    )


def affected(kind: SignalKind, env: EventEnvelope) -> tuple[SignalScope, list[str]]:
    """Scope and serials an upstream change touches (read-only reads of the owning modules)."""
    agg = str(env.aggregate_id)
    if kind in (K.SERIAL_CANCELLED,) or env.event_type == "identity.serial.snapshot_added":
        return SignalScope.SERIALS, [agg]
    if kind in (K.ORDER_RELEASED, K.ORDER_CHANGED, K.ORDER_CANCELLED):
        return SignalScope.SERIALS, _order_serials(agg)
    if kind in (K.PACKAGE_RELEASED, K.PACKAGE_SUPERSEDED):
        pkg = _package(agg)
        if pkg is not None:
            return SignalScope.SERIALS, _style_revision_serials(pkg.style_revision_id)
    return SignalScope.GLOBAL, []


def _instances(version: ScheduleVersion) -> Any:
    return OperationInstance.objects.filter(schedule_version=version)


def committed_hits(
    kind: SignalKind, aggregate_id: str, version: ScheduleVersion, serials: Iterable[str]
) -> list[str]:
    """Serials of ``version`` the change invalidates (sorted; empty = the committed schedule is not hit)."""
    qs = _instances(version)
    if kind in (K.SERIAL_CANCELLED, K.ORDER_CANCELLED, K.ORDER_CHANGED):
        qs = qs.filter(serial_id__in=list(serials))
    elif kind == K.PACKAGE_SUPERSEDED:
        pkg = _package(aggregate_id)
        if pkg is None or pkg.released_opc_revision_id is None:
            return []
        if current_route(pkg.style_revision_id) == pkg.released_opc_revision_id:
            return []  # the new release pins the same route: nothing to repair
        qs = qs.filter(
            opc_operation__opc_revision_id=pkg.released_opc_revision_id,
            order_line__style_revision_id=pkg.style_revision_id,
        )
    elif kind in (K.STANDARD_SUPERSEDED, K.STANDARD_REVALIDATION):
        qs = qs.filter(time_standard_id=aggregate_id)
    else:
        return []
    return sorted({str(s) for s in qs.values_list("serial_id", flat=True)})


# ------------------------------------------------------------------------------------------- repair needs
def _need_payload(n: PlanningRepairNeed) -> dict[str, Any]:
    return {
        "id": str(n.pk),
        "schedule_version_id": str(n.schedule_version_id),
        "serial_id": str(n.serial_id) if n.serial_id else None,
        "kind": n.reason,
        "status": n.status,
        "resolution": n.resolution,
    }


def _raise_need(
    ctx: RequestContext,
    version: ScheduleVersion,
    signal: PlanningInputSignal,
    reason: RepairReason,
    serial_id: str | None,
    *,
    carried_from: PlanningRepairNeed | None = None,
) -> PlanningRepairNeed | None:
    """One OPEN need per (version, reason, serial): an existing one is kept (None returned). A new need is
    written with its audit row + ``planning.repair_need.raised`` in a unit of work of ``ctx`` (the consumer's
    SYSTEM context, or the apply's own unit of work when it carries a need over)."""
    open_q = PlanningRepairNeed.objects.filter(
        schedule_version=version, reason=reason, status=RepairNeedStatus.OPEN
    )
    open_q = open_q.filter(serial__isnull=True) if serial_id is None else open_q.filter(serial_id=serial_id)
    if open_q.exists():
        return None
    try:
        with transaction.atomic():  # savepoint: a concurrent raiser of the same need wins the UNIQUE race
            n = PlanningRepairNeed.objects.create(
                schedule_version=version,
                signal=signal,
                serial_id=serial_id,
                reason=reason,
                carried_from=carried_from,
            )
    except IntegrityError:
        if open_q.exists():
            return None
        raise
    n.refresh_from_db()
    with unit_of_work(ctx) as uow:
        record5(uow, resource=NEED_RES, verb="raise", event="raised", obj=n, payload=_need_payload(n))
    return n


def _signal_exists(event_id: uuid.UUID, delivery: SignalDelivery) -> bool:
    return PlanningInputSignal.objects.filter(source_event_id=event_id, delivery=delivery).exists()


# ------------------------------------------------------------------------------------------- consumer
def handle(envelope: EventEnvelope, hctx: HandlerContext) -> None:
    kind = KIND_BY_EVENT[envelope.event_type]
    if _signal_exists(envelope.event_id, SignalDelivery.PROCESSED):
        return  # idempotent even without the inbox row
    version = _committed_for_share()
    scope, serials = affected(kind, envelope)
    reason = NEED_REASON.get(kind)
    hits = (
        committed_hits(kind, str(envelope.aggregate_id), version, serials)
        if version is not None and reason is not None
        else []
    )
    # staging row: no audit of its own (a read model of upstream events, like the 03.6 projection)
    sig = PlanningInputSignal.objects.create(
        source_event_id=envelope.event_id,
        delivery=SignalDelivery.PROCESSED,
        event_type=envelope.event_type,
        aggregate_type=envelope.aggregate_type,
        aggregate_id=str(envelope.aggregate_id),
        kind=kind,
        scope=scope,
        serial_ids=serials if scope == SignalScope.SERIALS else [],
        schedule_version=version,
        committed_impact=bool(hits),
        occurred_at=envelope.occurred_at,
        received_at=_clock(),
    )
    assert version is not None or not hits
    for sid in hits:
        assert reason is not None and version is not None
        _raise_need(hctx.request, version, sig, reason, sid)


def compensate(envelope: EventEnvelope, _failure_code: str, hctx: HandlerContext) -> None:
    """Dead letter: record the lost input (freshness -> INPUT_UNKNOWN) and, when the event can invalidate the
    committed schedule, raise ``INPUT_DELIVERY_FAILED`` on the COMMITTED version. Never a repair."""
    kind = KIND_BY_EVENT.get(envelope.event_type)
    if kind is None or _signal_exists(envelope.event_id, SignalDelivery.DEAD_LETTERED):
        return
    version = _committed_for_share()
    impact = version is not None and kind in NEED_REASON
    # inside the compensation unit of work of the framework (its audit + event are recorded there)
    sig = PlanningInputSignal.objects.create(
        source_event_id=envelope.event_id,
        delivery=SignalDelivery.DEAD_LETTERED,
        event_type=envelope.event_type,
        aggregate_type=envelope.aggregate_type,
        aggregate_id=str(envelope.aggregate_id),
        kind=kind,
        scope=SignalScope.GLOBAL,
        serial_ids=[],
        schedule_version=version,
        committed_impact=impact,
        occurred_at=envelope.occurred_at,
        received_at=_clock(),
    )
    if impact:
        assert version is not None
        _raise_need(hctx.request, version, sig, RepairReason.INPUT_DELIVERY_FAILED, None)


HANDLER: Final = EventHandler(
    consumer=CONSUMER,
    event_types=EVENTS,
    handle=handle,
    compensate=compensate,
    compensation_doc=(
        "a dead-lettered input is recorded as a DEAD_LETTERED planning input signal (freshness INPUT_UNKNOWN "
        "until the event is replayed and processed) and, for an order / serial / package / standard change, "
        "a repair need INPUT_DELIVERY_FAILED is raised on the COMMITTED schedule version; the schedule is "
        "never repaired automatically."
    ),
)


# ------------------------------------------------------------------------------------------- planner decision
def resolve_repair_need(
    caller: Caller,
    need_id: uuid.UUID,
    *,
    expected_version: int,
    outcome: str,
    note: str,
    request_id: uuid.UUID | None = None,
) -> PlanningRepairNeed:
    """OPEN -> RESOLVED (repaired / handled, e.g. by a REPAIR scenario) | DISMISSED (no repair needed); a
    reason is mandatory and audited. The committed schedule is not touched."""
    authorize(caller, SC_MANAGE)
    if outcome not in (RepairNeedStatus.RESOLVED, RepairNeedStatus.DISMISSED):
        refuse(R5.INVALID, field="outcome")
    why = reason5(note, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        n = lock(PlanningRepairNeed, need_id)
        check_version(n, expected_version)
        if n.status != RepairNeedStatus.OPEN:
            refuse(R5.STATE_NOT_ALLOWED, field="status", detail="only an OPEN repair need is decided")
        PlanningRepairNeed.objects.filter(pk=n.pk).update(
            status=outcome,
            resolution=RepairResolution.DECIDED,
            resolution_note=why,
            resolved_by_id=caller.user_id,
            resolved_at=Now(),
        )
        n.refresh_from_db()
        verb = "resolve" if outcome == RepairNeedStatus.RESOLVED else "dismiss"
        record5(
            uow,
            resource=NEED_RES,
            verb=verb,
            event="resolved" if outcome == RepairNeedStatus.RESOLVED else "dismissed",
            obj=n,
            payload=_need_payload(n),
            reason=why,
        )
    return n


# --------------------------------------------------------------------------------------- carry over (apply)
def _still_applies(n: PlanningRepairNeed, new: ScheduleVersion, snapshot_at: dt.datetime) -> bool:
    sig = n.signal
    if n.reason == RepairReason.INPUT_DELIVERY_FAILED:
        return not _signal_exists(sig.source_event_id, SignalDelivery.PROCESSED)
    kind = SignalKind(sig.kind)
    serials = [str(n.serial_id)] if n.serial_id else []
    if kind in (K.SERIAL_CANCELLED, K.ORDER_CANCELLED, K.ORDER_CHANGED):
        # the new snapshot was built after the change was received: the new version already reflects it
        if sig.received_at <= snapshot_at:
            return False
    return bool(committed_hits(kind, sig.aggregate_id, new, serials))


def carry_over(
    uow: UnitOfWork, old: ScheduleVersion, new: ScheduleVersion, *, snapshot_at: dt.datetime
) -> int:
    """Called by ``apply_scenario_run`` in its unit of work after ``new`` was committed: every OPEN need of
    ``old`` is closed ``VERSION_SUPERSEDED``; the ones that still apply to ``new`` are raised again on it
    (``carried_from``). Returns the number carried over."""
    carried = 0
    for n in (
        PlanningRepairNeed.objects.select_for_update()
        .filter(schedule_version=old, status=RepairNeedStatus.OPEN)
        .select_related("signal")
        .order_by("created_at", "id")
    ):
        PlanningRepairNeed.objects.filter(pk=n.pk).update(
            status=RepairNeedStatus.RESOLVED,
            resolution=RepairResolution.VERSION_SUPERSEDED,
            resolved_at=Now(),
        )
        n.refresh_from_db()
        record5(uow, resource=NEED_RES, verb="close", event="resolved", obj=n, payload=_need_payload(n))
        if _still_applies(n, new, snapshot_at):
            again = _raise_need(
                uow.ctx,
                new,
                n.signal,
                RepairReason(n.reason),
                str(n.serial_id) if n.serial_id else None,
                carried_from=n,
            )
            carried += again is not None
    return carried


# ------------------------------------------------------------------------------------------- freshness
def _undelivered() -> tuple[int, dt.datetime | None, int]:
    """(upstream events of the subscribed types not delivered yet, oldest creation, dead letters)."""
    from django.db.models import Count, Min, Q

    from platform_core.models import DeliveryStatus, OutboxEvent

    agg = OutboxEvent.objects.filter(event_type__in=sorted(EVENTS)).aggregate(
        n=Count(
            "id",
            filter=Q(
                delivery_status__in=[DeliveryStatus.PENDING, DeliveryStatus.FAILED, DeliveryStatus.DISPATCHED]
            ),
        ),
        oldest=Min(
            "created_at",
            filter=Q(
                delivery_status__in=[DeliveryStatus.PENDING, DeliveryStatus.FAILED, DeliveryStatus.DISPATCHED]
            ),
        ),
        dead=Count("id", filter=Q(delivery_status=DeliveryStatus.DEAD_LETTER)),
    )
    return int(agg["n"]), agg["oldest"], int(agg["dead"])


def _lost_inputs(using: str = "default") -> int:
    """DEAD_LETTERED signals still open: no later PROCESSED signal of the same event (input still missing)
    and the dead letter was not DISCARDED by the owner.

    05.7 (REV-0560): ``outbox.discard_dead_letter`` is the owner's audited, terminal decision (server console,
    reason mandatory, ``platform.outbox.discard``) that the event will never be delivered - it is the
    acknowledgement of the loss. After it the input is no longer "unknown": freshness leaves
    ``INPUT_UNKNOWN`` and ``PLANNING_INPUT_LOST`` clears. The business consequence stays with the planner: an
    ``INPUT_DELIVERY_FAILED`` repair need raised by :func:`compensate` stays OPEN until resolved / dismissed
    with a reason (freshness ``REPAIR_NEEDED``), and the DEAD_LETTERED signal row stays (append-only)."""
    from platform_core.models import DeliveryStatus, OutboxEvent

    processed = (
        PlanningInputSignal.objects.using(using)
        .filter(delivery=SignalDelivery.PROCESSED)
        .values("source_event_id")
    )
    discarded = (
        OutboxEvent.objects.using(using).filter(delivery_status=DeliveryStatus.DISCARDED).values("event_id")
    )
    return (
        PlanningInputSignal.objects.using(using)
        .filter(delivery=SignalDelivery.DEAD_LETTERED)
        .exclude(source_event_id__in=processed)
        .exclude(source_event_id__in=discarded)
        .count()
    )


def _by_kind(rows: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(rows).items()))


def _run_serials(r: ScenarioRun) -> set[str]:
    snap = r.input_snapshot or {}
    return {str(s.get("serial_id")) for s in snap.get("serials", []) if s.get("serial_id")}


def run_freshness(r: ScenarioRun, *, lost: int, pending: int) -> dict[str, Any]:
    """Inputs changed since the run snapshot (``input_snapshot.as_of``)."""
    snap_at = dt.datetime.fromisoformat(str((r.input_snapshot or {}).get("as_of") or r.queued_at.isoformat()))
    signals = list(
        PlanningInputSignal.objects.filter(delivery=SignalDelivery.PROCESSED, received_at__gt=snap_at)
        .order_by("received_at", "id")
        .values_list("kind", "scope", "serial_ids")[:5000]
    )
    mine = _run_serials(r)
    relevant = [
        kind
        for kind, scope, serials in signals
        if scope == SignalScope.GLOBAL or kind in ADDS_DEMAND or mine & {str(s) for s in serials}
    ]
    if lost:
        state = "INPUT_UNKNOWN"
    elif relevant:
        state = "INPUT_CHANGED"
    elif pending:
        state = "PENDING_DELIVERY"
    else:
        state = "CURRENT"
    return {
        "scenario_run_id": str(r.pk),
        "snapshot_at": snap_at,
        "state": state,
        "signals_since_snapshot": len(signals),
        "relevant_signals": len(relevant),
        "relevant_by_kind": _by_kind(relevant),
    }


def input_freshness(*, run: ScenarioRun | None = None) -> dict[str, Any]:
    """Freshness of the inputs of the COMMITTED schedule (and of one run). States, worst first:
    ``INPUT_UNKNOWN`` (an input event was lost to a dead letter, not replayed and not discarded),
    ``REPAIR_NEEDED`` (an OPEN need), ``PENDING_DELIVERY`` (upstream events of the subscribed types not
    consumed yet), ``CHANGED_SINCE_COMMIT`` (inputs changed after the commit without invalidating it),
    ``CURRENT``; ``NO_COMMITTED_SCHEDULE`` without a committed version."""
    now = db_now()
    pending, oldest, dead = _undelivered()
    lost = _lost_inputs()
    v = ScheduleVersion.objects.filter(status=ScheduleStatus.COMMITTED).first()
    schedule: dict[str, Any] | None = None
    state = "NO_COMMITTED_SCHEDULE"
    if v is not None:
        since = list(
            PlanningInputSignal.objects.filter(
                delivery=SignalDelivery.PROCESSED, received_at__gt=v.committed_at
            ).values_list("kind", flat=True)[:5000]
        )
        needs = list(
            PlanningRepairNeed.objects.filter(schedule_version=v, status=RepairNeedStatus.OPEN).values_list(
                "reason", flat=True
            )
        )
        if lost:
            state = "INPUT_UNKNOWN"
        elif needs:
            state = "REPAIR_NEEDED"
        elif pending:
            state = "PENDING_DELIVERY"
        elif since:
            state = "CHANGED_SINCE_COMMIT"
        else:
            state = "CURRENT"
        schedule = {
            "schedule_version_id": str(v.pk),
            "version_no": v.version_no,
            "committed_at": v.committed_at,
            "signals_since_commit": len(since),
            "signals_by_kind": _by_kind(since),
            "open_repair_needs": len(needs),
            "open_by_reason": _by_kind(needs),
        }
    last = PlanningInputSignal.objects.order_by("-received_at").values_list("received_at", flat=True).first()
    return {
        "checked_at": now,
        "state": state,
        "schedule": schedule,
        "delivery": {
            "consumer": CONSUMER,
            "undelivered_events": pending,
            "oldest_undelivered_at": oldest,
            "dead_letters": dead,
            "lost_inputs": lost,
            "last_signal_at": last,
        },
        "run": run_freshness(run, lost=lost, pending=pending) if run is not None else None,
    }


def get_need(need_id: uuid.UUID) -> PlanningRepairNeed:
    n = PlanningRepairNeed.objects.filter(pk=need_id).first()
    if n is None:
        raise NotFound()
    return n


__all__ = [
    "CONSUMER",
    "EVENTS",
    "HANDLER",
    "KIND_BY_EVENT",
    "carry_over",
    "compensate",
    "handle",
    "input_freshness",
    "resolve_repair_need",
]
