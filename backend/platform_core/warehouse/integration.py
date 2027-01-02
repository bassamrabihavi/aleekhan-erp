"""Warehouse integration (PHASE_06 / 06.6): the warehouse input consumer, the input-need queue of the
warehouse's open work and the input-freshness read model (incl. the Rahkaran snapshot queue).

Scope (PHASE_06.md 06.6 "only the relevant sources / events; staging, retries, backoff, compensation,
freshness and conflict queue; no direct change of another module"):

* **Consumer** ``warehouse.material_inputs`` (registered in ``integration.dispatcher``) subscribes to the
  upstream events that change an input of the warehouse (:data:`KIND_BY_EVENT`):

  - PHASE_02: order released / changed / cancelled, serial cancelled / snapshot added (the demand a
    separation and a GAP case are made for);
  - PHASE_04: technical package released / superseded (the BOM a separation copies), unit conversion
    approved / retired (the factor a separation line uses), material item lifecycle step;
  - PHASE_05: schedule version committed, program version approved / superseded (the demand a requirement
    run nets; freshness only - R-112: material readiness is never read back as a planning commitment).

  It writes ONLY Warehouse tables: one ``warehouse_input_signal`` row (staging, append-only) per event and,
  when an OPEN separation or a not-closed GAP case is hit, one ``warehouse_input_need`` per (reason, target)
  (the conflict queue). It reads other modules' tables read-only and never writes them; it never cancels a
  separation, releases a reservation, cancels a GAP or posts stock (those stay the warehouse user's commands,
  with their own permissions and rule gates - ``cancelGapCase`` stays 409 RULE_NOT_APPROVED until DEC-098).
* **Delivery**: the framework of 00.6 / 01.6 - at least once from the outbox, inbox dedupe per (consumer,
  event) (``process_once``), retries with exponential backoff + jitter (``INTEGRATION_POLICY``), DEAD_LETTER
  after the last attempt, per-aggregate ordering. The handler is idempotent on its own as well (UNIQUE
  (source event, delivery); one OPEN need per (reason, target) - a concurrent raise loses the UNIQUE race in a
  savepoint and is skipped).
* **Compensation** (dead letter): :func:`compensate` records the lost input (``delivery`` DEAD_LETTERED,
  scope GLOBAL) so the freshness answer turns ``INPUT_UNKNOWN`` until the event is replayed and processed
  (or the owner discards the dead letter), and - for an event that can invalidate open warehouse work - raises
  the GLOBAL need ``INPUT_DELIVERY_FAILED``. Compensation never repairs anything.
* **Freshness** (:func:`input_freshness`): delivery of the subscribed events (undelivered, dead letters,
  lost inputs), the open needs, the newest requirement run against the demand signals received after it, and
  the Rahkaran block (stale banner of the ACCOUNTED snapshot with its basis - TECHNICAL_DEFAULT while DEC-016
  is open -, the import source's last successful import, STAGED snapshots not accounted, import failures since
  the last success, open conflict items of the source and open reconciliation findings). A read model only:
  it opens no gate and changes nothing.

Not decided / not modelled (listed in the 06.6 report): what a cancelled order means for issued material
(PHASE_07 WIP, C-241) and whether a GAP is cancelled when its order is (N6-5 / DEC-098, question C of the
packet) - the consumer only raises the need; Planning consuming the PHASE_06 events (C-246) is a PHASE_05
change and is proposed, not built.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter
from collections.abc import Iterable
from typing import Any, Final

from django.db import IntegrityError, transaction
from django.db.models import Count, DateTimeField, Func, Max, Min, Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.consumers import EventHandler, HandlerContext
from platform_core.engine.context import RequestContext, db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.outbox import EventEnvelope
from platform_core.engine.uow import unit_of_work

from .integration_models import (
    InputNeedReason,
    InputNeedStatus,
    InputNeedTarget,
    WarehouseInputNeed,
    WarehouseInputSignal,
    WhSignalDelivery,
    WhSignalKind,
    WhSignalScope,
)
from .refusals import R6, refuse
from .w6common import authorize, check_version, lock, reason6, record6, uuid6

CONSUMER: Final = "warehouse.material_inputs"
READ: Final = "warehouse.stock.read"
RESOLVE: Final = "warehouse.reservation.confirm"  # the permission of cancelSeparation / releaseReservation
NEED_RES: Final = "warehouse.input_need"
RAHKARAN_SOURCE: Final = "rahkaran_excel"
K = WhSignalKind

KIND_BY_EVENT: Final[dict[str, WhSignalKind]] = {
    # PHASE_02 - the demand a separation / GAP case is made for
    "commercial.order.released": K.ORDER_RELEASED,
    "commercial.order.changed": K.ORDER_CHANGED,
    "commercial.order.cancelled": K.ORDER_CANCELLED,
    "identity.serial.cancelled": K.SERIAL_CANCELLED,
    "identity.serial.snapshot_added": K.ORDER_CHANGED,
    # PHASE_04 - the BOM a separation copies, the unit factors and the material master
    "engineering.package.released": K.PACKAGE_RELEASED,
    "engineering.package.superseded": K.PACKAGE_SUPERSEDED,
    "material.uom_conversion.approved": K.CONVERSION_APPROVED,
    "material.uom_conversion.retired": K.CONVERSION_RETIRED,
    "material.item.status_changed": K.MATERIAL_STATUS,
    # PHASE_05 - the demand a requirement run nets (freshness only, R-112)
    "planning.schedule_version.committed": K.SCHEDULE_COMMITTED,
    "planning.program_version.approved": K.PROGRAM_VERSION,
    "planning.program_version.superseded": K.PROGRAM_VERSION,
}
EVENTS: Final = frozenset(KIND_BY_EVENT)

# kinds that can make open warehouse work questionable -> need reason
NEED_REASON: Final[dict[WhSignalKind, InputNeedReason]] = {
    K.SERIAL_CANCELLED: InputNeedReason.SERIAL_CANCELLED,
    K.ORDER_CANCELLED: InputNeedReason.ORDER_CANCELLED,
    K.ORDER_CHANGED: InputNeedReason.ORDER_CHANGED,
    K.PACKAGE_SUPERSEDED: InputNeedReason.PACKAGE_SUPERSEDED,
    K.CONVERSION_RETIRED: InputNeedReason.CONVERSION_RETIRED,
}
# kinds that change the demand / BOM / unit input of a requirement run (run freshness)
DEMAND_KINDS: Final = frozenset(
    {
        K.ORDER_RELEASED,
        K.ORDER_CHANGED,
        K.ORDER_CANCELLED,
        K.SERIAL_CANCELLED,
        K.PACKAGE_RELEASED,
        K.PACKAGE_SUPERSEDED,
        K.CONVERSION_APPROVED,
        K.CONVERSION_RETIRED,
        K.MATERIAL_STATUS,
        K.SCHEDULE_COMMITTED,
        K.PROGRAM_VERSION,
    }
)
# cancelling the demand also questions the GAP cases of the serial; a change / BOM / unit only the separation
GAP_REASONS: Final = frozenset({InputNeedReason.SERIAL_CANCELLED, InputNeedReason.ORDER_CANCELLED})
OPEN_GAP_STATES: Final = ("OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED")
OPEN_LINE_STATES: Final = ("REQUESTED", "RESERVED", "SHORTAGE", "PARTIALLY_ISSUED")

# PHASE_06 events other modules are expected to consume (C-246 Planning signals, C-241 PHASE_07 issue): they
# are written in the producing unit of work (transactional outbox, at least once, ordered per aggregate) and
# stay S1 (ids / codes / counts). No consumer of another module is wired in 06.6 (that is a change of the
# consuming phase); until then the dispatcher acknowledges them. Every other PHASE_06 event is an audit
# trail event.
PUBLISHED_FOR_DOWNSTREAM: Final[dict[str, str]] = {
    **{
        f"warehouse.reservation.{v}": "PHASE_05 planning signal (C-246, proposed)"
        for v in ("created", "suspended", "resumed", "released", "closed")
    },
    **{
        f"warehouse.gap_case.{v}": "PHASE_05 planning signal (C-246, proposed)"
        for v in ("raised", "referred", "receipt_allocated", "closed", "cancelled")
    },
    "warehouse.separation.cancelled": "PHASE_05 planning signal (C-246, proposed)",
    "warehouse.stock_transaction.issued": "PHASE_07 WIP receipt of the issue (C-241)",
    "warehouse.stock_transaction.returned": "PHASE_07 WIP return (C-241)",
    "warehouse.source_snapshot.accounted": "PHASE_06 requirement-run / availability freshness",
    "warehouse.source_snapshot.superseded": "PHASE_06 requirement-run / availability freshness",
    "qa.material_hold.applied": "PHASE_08 quality (lot hold history)",
    "qa.material_hold.released": "PHASE_08 quality (lot hold history)",
    "supply.requirement_run.computed": "PHASE_06 supply follow-up",
}


def _clock() -> Func:
    """``clock_timestamp()``: the receipt time of a signal is its insert time, not the transaction start."""
    return Func(function="clock_timestamp", output_field=DateTimeField())


# --------------------------------------------------------------------------------------- read-only lookups
def _order_serials(order_id: str) -> list[str]:
    from platform_core.commercial.models import CustomerOrderLine

    try:
        oid = uuid.UUID(order_id)
    except ValueError:
        return []
    return sorted(
        str(s)
        for s in CustomerOrderLine.objects.filter(order_id=oid, serial__isnull=False).values_list(
            "serial_id", flat=True
        )
    )


def current_bom(style_revision_id: Any) -> Any:
    """BOM revision pinned by the newest RELEASED package of a style revision (None: no release)."""
    from platform_core.engineering.models import PackageStatus, TechnicalPackage

    return (
        TechnicalPackage.objects.filter(style_revision_id=style_revision_id, status=PackageStatus.RELEASED)
        .order_by("-revision_no")
        .values_list("released_bom_revision_id", flat=True)
        .first()
    )


def _open_separations(**f: Any) -> list[Any]:
    from .models import Separation, SeparationStatus

    return list(Separation.objects.filter(status=SeparationStatus.OPEN, **f).order_by("separation_no", "id"))


def _open_gaps(serials: Iterable[str]) -> list[Any]:
    from .models import GapCase

    return list(
        GapCase.objects.filter(serial_id__in=list(serials), state__in=OPEN_GAP_STATES).order_by(
            "gap_no", "id"
        )
    )


def _uuid_or_none(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def targets(kind: WhSignalKind, env: EventEnvelope) -> tuple[list[str], list[Any], list[Any]]:
    """(affected serials, OPEN separations hit, not-closed GAP cases hit) of an upstream change - read-only
    reads of the owning modules and of the warehouse's own rows. Empty lists for a freshness-only kind."""
    agg = str(env.aggregate_id)
    if kind in (K.SERIAL_CANCELLED, K.ORDER_CHANGED) and env.aggregate_type == "identity.serial":
        serials = [agg]
    elif kind in (K.ORDER_RELEASED, K.ORDER_CHANGED, K.ORDER_CANCELLED):
        serials = _order_serials(agg)
    else:
        serials = []
    reason = NEED_REASON.get(kind)
    if reason is None:
        return serials, [], []
    if kind == K.PACKAGE_SUPERSEDED:
        from platform_core.engineering.models import TechnicalPackage

        pid = _uuid_or_none(agg)
        style = (
            TechnicalPackage.objects.filter(pk=pid).values_list("style_revision_id", flat=True).first()
            if pid is not None
            else None
        )
        if style is None:
            return [], [], []
        bom_now = current_bom(style)
        # a separation copied the BOM of the superseded package: questionable only when the release that
        # replaced it pins another BOM revision (or no package of the style revision is released any more)
        seps = [s for s in _open_separations(technical_package_id=pid) if s.bom_revision_id != bom_now]
        return sorted({str(s.serial_id) for s in seps}), seps, []
    if kind == K.CONVERSION_RETIRED:
        from .models import SeparationLine

        cid = _uuid_or_none(agg)
        sep_ids = (
            set(
                SeparationLine.objects.filter(conversion_id=cid, state__in=OPEN_LINE_STATES).values_list(
                    "separation_id", flat=True
                )
            )
            if cid is not None
            else set()
        )
        seps = _open_separations(pk__in=sep_ids) if sep_ids else []
        return sorted({str(s.serial_id) for s in seps}), seps, []
    seps = _open_separations(serial_id__in=serials) if serials else []
    gaps = _open_gaps(serials) if serials and reason in GAP_REASONS else []
    return serials, seps, gaps


# ------------------------------------------------------------------------------------------- input needs
def _need_payload(n: WarehouseInputNeed) -> dict[str, Any]:
    return {
        "id": str(n.pk),
        "kind": n.reason,
        "target_type": n.target_type,
        "separation_id": str(n.separation_id) if n.separation_id else None,
        "gap_case_id": str(n.gap_case_id) if n.gap_case_id else None,
        "serial_id": str(n.serial_id) if n.serial_id else None,
        "status": n.status,
    }


def _raise_need(
    ctx: RequestContext,
    signal: WarehouseInputSignal,
    reason: InputNeedReason,
    *,
    separation: Any = None,
    gap: Any = None,
) -> WarehouseInputNeed | None:
    """One OPEN need per (reason, target): an existing one is kept (None returned). A new need is written with
    its audit row + ``warehouse.input_need.raised`` in a unit of work of ``ctx`` (the consumer's SYSTEM
    context; it joins the inbox transaction)."""
    if separation is not None:
        target, serial_id = InputNeedTarget.SEPARATION, separation.serial_id
    elif gap is not None:
        target, serial_id = InputNeedTarget.GAP_CASE, gap.serial_id
    else:
        target, serial_id = InputNeedTarget.GLOBAL, None
    open_q = WarehouseInputNeed.objects.filter(reason=reason, target_type=target, status=InputNeedStatus.OPEN)
    open_q = (
        open_q.filter(separation_id=separation.pk)
        if separation is not None
        else open_q.filter(separation=None)
    )
    open_q = open_q.filter(gap_case_id=gap.pk) if gap is not None else open_q.filter(gap_case=None)
    if open_q.exists():
        return None
    try:
        with transaction.atomic():  # savepoint: a concurrent raiser of the same need wins the UNIQUE race
            n = WarehouseInputNeed.objects.create(
                signal=signal,
                reason=reason,
                target_type=target,
                separation=separation,
                gap_case=gap,
                serial_id=serial_id,
            )
    except IntegrityError:
        if open_q.exists():
            return None
        raise
    n.refresh_from_db()
    with unit_of_work(ctx) as uow:
        record6(uow, resource=NEED_RES, verb="raise", event="raised", obj=n, payload=_need_payload(n))
    return n


def _signal_exists(event_id: uuid.UUID, delivery: WhSignalDelivery) -> bool:
    return WarehouseInputSignal.objects.filter(source_event_id=event_id, delivery=delivery).exists()


# ------------------------------------------------------------------------------------------- consumer
def handle(envelope: EventEnvelope, hctx: HandlerContext) -> None:
    kind = KIND_BY_EVENT[envelope.event_type]
    if _signal_exists(envelope.event_id, WhSignalDelivery.PROCESSED):
        return  # idempotent even without the inbox row
    serials, seps, gaps = targets(kind, envelope)
    reason = NEED_REASON.get(kind)
    # staging row: no audit of its own (a read model of upstream events, like the 05.6 planning signal)
    sig = WarehouseInputSignal.objects.create(
        source_event_id=envelope.event_id,
        delivery=WhSignalDelivery.PROCESSED,
        event_type=envelope.event_type,
        aggregate_type=envelope.aggregate_type,
        aggregate_id=str(envelope.aggregate_id)[:64],
        kind=kind,
        scope=WhSignalScope.SERIALS if serials else WhSignalScope.GLOBAL,
        serial_ids=serials,
        occurred_at=envelope.occurred_at,
        received_at=_clock(),
    )
    if reason is not None:
        for s in seps:
            _raise_need(hctx.request, sig, reason, separation=s)
        for g in gaps:
            _raise_need(hctx.request, sig, reason, gap=g)


def compensate(envelope: EventEnvelope, _failure_code: str, hctx: HandlerContext) -> None:
    """Dead letter: record the lost input (freshness -> INPUT_UNKNOWN) and, when the event can invalidate open
    warehouse work, raise the GLOBAL need ``INPUT_DELIVERY_FAILED``. Never a change of warehouse work."""
    kind = KIND_BY_EVENT.get(envelope.event_type)
    if kind is None or _signal_exists(envelope.event_id, WhSignalDelivery.DEAD_LETTERED):
        return
    # inside the compensation unit of work of the framework (its audit + event are recorded there)
    sig = WarehouseInputSignal.objects.create(
        source_event_id=envelope.event_id,
        delivery=WhSignalDelivery.DEAD_LETTERED,
        event_type=envelope.event_type,
        aggregate_type=envelope.aggregate_type,
        aggregate_id=str(envelope.aggregate_id)[:64],
        kind=kind,
        scope=WhSignalScope.GLOBAL,
        serial_ids=[],
        occurred_at=envelope.occurred_at,
        received_at=_clock(),
    )
    if kind in NEED_REASON:
        _raise_need(hctx.request, sig, InputNeedReason.INPUT_DELIVERY_FAILED)


HANDLER: Final = EventHandler(
    consumer=CONSUMER,
    event_types=EVENTS,
    handle=handle,
    compensate=compensate,
    compensation_doc=(
        "a dead-lettered input is recorded as a DEAD_LETTERED warehouse input signal (freshness "
        "INPUT_UNKNOWN until the event is replayed and processed or the dead letter is discarded) and, "
        "for an order / serial / package supersede / conversion retire, the GLOBAL input need "
        "INPUT_DELIVERY_FAILED is raised; separations, reservations, GAP cases and stock are never "
        "changed automatically."
    ),
)


# ------------------------------------------------------------------------------------------- user decision
def resolve_input_need(
    caller: Caller,
    need_id: Any,
    *,
    expected_version: int,
    outcome: str,
    note: Any,
    request_id: uuid.UUID | None = None,
) -> WarehouseInputNeed:
    """OPEN -> RESOLVED (handled, e.g. the separation was cancelled and re-created) | DISMISSED (nothing to
    do); a reason is mandatory and audited. No separation, reservation, GAP case or stock row is touched."""
    authorize(caller, RESOLVE)
    if outcome not in (InputNeedStatus.RESOLVED, InputNeedStatus.DISMISSED):
        refuse(R6.INVALID, field="outcome")
    why = reason6(note, field="note")
    nid = uuid6(need_id, field="input_need_id")
    with unit_of_work(caller.context(request_id)) as uow:
        n = lock(WarehouseInputNeed, nid)
        check_version(n, expected_version)
        if n.status != InputNeedStatus.OPEN:
            refuse(R6.STATE_NOT_ALLOWED, field="status", detail="only an OPEN input need is decided")
        WarehouseInputNeed.objects.filter(pk=n.pk).update(
            status=outcome, resolution_note=why, resolved_by_id=caller.user_id, resolved_at=Now()
        )
        n.refresh_from_db()
        resolved = outcome == InputNeedStatus.RESOLVED
        record6(
            uow,
            resource=NEED_RES,
            verb="resolve" if resolved else "dismiss",
            event="resolved" if resolved else "dismissed",
            obj=n,
            payload=_need_payload(n),
            reason=why,
        )
    return n


def get_need(need_id: uuid.UUID) -> WarehouseInputNeed:
    n = WarehouseInputNeed.objects.select_related("signal").filter(pk=need_id).first()
    if n is None:
        raise NotFound()
    return n


# ------------------------------------------------------------------------------------------- freshness
_NOT_DELIVERED: Final = ("PENDING", "FAILED", "DISPATCHED")


def _undelivered() -> tuple[int, dt.datetime | None, int]:
    """(upstream events of the subscribed types not delivered yet, oldest creation, dead letters)."""
    from platform_core.models import DeliveryStatus, OutboxEvent

    agg = OutboxEvent.objects.filter(event_type__in=sorted(EVENTS)).aggregate(
        n=Count("id", filter=Q(delivery_status__in=_NOT_DELIVERED)),
        oldest=Min("created_at", filter=Q(delivery_status__in=_NOT_DELIVERED)),
        dead=Count("id", filter=Q(delivery_status=DeliveryStatus.DEAD_LETTER)),
    )
    return int(agg["n"]), agg["oldest"], int(agg["dead"])


def lost_inputs(using: str = "default") -> int:
    """DEAD_LETTERED signals still open: no later PROCESSED signal of the same event and the dead letter was
    not DISCARDED by the owner (``outbox.discard_dead_letter``, the audited acknowledgement of the loss, as
    for Planning, REV-0560). The INPUT_DELIVERY_FAILED need stays OPEN until a warehouse user decides it."""
    from platform_core.models import DeliveryStatus, OutboxEvent

    processed = (
        WarehouseInputSignal.objects.using(using)
        .filter(delivery=WhSignalDelivery.PROCESSED)
        .values("source_event_id")
    )
    discarded = (
        OutboxEvent.objects.using(using).filter(delivery_status=DeliveryStatus.DISCARDED).values("event_id")
    )
    return (
        WarehouseInputSignal.objects.using(using)
        .filter(delivery=WhSignalDelivery.DEAD_LETTERED)
        .exclude(source_event_id__in=processed)
        .exclude(source_event_id__in=discarded)
        .count()
    )


def _by(rows: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(rows).items()))


def _requirement_run(lost: int) -> dict[str, Any] | None:
    """The newest requirement run against the demand signals received after it was computed."""
    from platform_core.supply.material_models import RequirementRun

    run = RequirementRun.objects.order_by("-computed_at", "-id").first()
    if run is None:
        return None
    since = list(
        WarehouseInputSignal.objects.filter(
            delivery=WhSignalDelivery.PROCESSED,
            kind__in=sorted(DEMAND_KINDS),
            received_at__gt=run.computed_at,
        ).values_list("kind", flat=True)[:5000]
    )
    from platform_core.warehouse.models import SourceSnapshot, SourceSnapshotStatus

    newer = SourceSnapshot.objects.filter(
        status=SourceSnapshotStatus.ACCOUNTED, accounted_at__gt=run.computed_at
    )
    if run.source_snapshot_id is not None:
        newer = newer.exclude(pk=run.source_snapshot_id)
    newer_snapshot = newer.exists()
    state = "INPUT_UNKNOWN" if lost else "INPUT_CHANGED" if since or newer_snapshot else "CURRENT"
    return {
        "requirement_run_id": str(run.pk),
        "computed_at": run.computed_at,
        "state": state,
        "signals_since_run": len(since),
        "signals_by_kind": _by(since),
        "newer_snapshot_accounted": newer_snapshot,
    }


def rahkaran_queue() -> dict[str, Any]:
    """The Rahkaran snapshot side of the queue: freshness of the ACCOUNTED snapshot (``as_of`` basis against
    the allowed age - TECHNICAL_DEFAULT while DEC-016 is open), the import source's last success, STAGED
    snapshots not accounted, import failures since the last success, open conflict items of the source and
    open reconciliation findings. ``attention`` lists the codes, worst first; nothing here opens a gate."""
    from platform_core.integration.freshness import freshness_of
    from platform_core.integration.models import ConflictItem, ConflictStatus, IntegrationSource
    from platform_core.integration.phase06_models import (
        ErpReconciliation,
        FindingStatus,
        ReconciliationFinding,
        ReconciliationStatus,
    )
    from platform_core.models import OutboxEvent

    from .models import SourceSnapshot, SourceSnapshotStatus
    from .snapshots import _banner

    now = db_now()
    src = IntegrationSource.objects.filter(code=RAHKARAN_SOURCE).first()
    banner = _banner(RAHKARAN_SOURCE)
    staged = SourceSnapshot.objects.filter(
        source__code=RAHKARAN_SOURCE, status=SourceSnapshotStatus.STAGED
    ).aggregate(n=Count("id"), newest=Max("as_of"))
    failures = OutboxEvent.objects.filter(
        event_type="platform.integration.import_failed", payload__source_code=RAHKARAN_SOURCE
    )
    if src is not None and src.last_success_at is not None:
        failures = failures.filter(created_at__gt=src.last_success_at)
    failed = failures.count()
    conflicts = _by(
        ConflictItem.objects.filter(source__code=RAHKARAN_SOURCE, status=ConflictStatus.OPEN).values_list(
            "kind", flat=True
        )
    )
    open_recs = ErpReconciliation.objects.filter(status=ReconciliationStatus.OPEN)
    findings = ReconciliationFinding.objects.filter(
        reconciliation__in=open_recs, status=FindingStatus.OPEN
    ).count()
    attention: list[str] = []
    if banner["snapshot_id"] is None:
        attention.append("SNAPSHOT_NOT_ACCOUNTED")
    elif banner["freshness"] == "STALE":
        attention.append("SNAPSHOT_STALE")
    if failed:
        attention.append("IMPORT_FAILED")
    if staged["n"]:
        attention.append("SNAPSHOT_STAGED_NOT_ACCOUNTED")
    if conflicts:
        attention.append("CONFLICTS_OPEN")
    if findings:
        attention.append("FINDINGS_OPEN")
    source_fresh = freshness_of(src, now) if src is not None else None
    return {
        "source_code": RAHKARAN_SOURCE,
        "snapshot": banner,
        "import": {
            "freshness": str(source_fresh.freshness) if source_fresh is not None else "never",
            "last_success_at": src.last_success_at if src is not None else None,
            "last_as_of": src.last_as_of if src is not None else None,
            "threshold_basis": str(src.threshold_basis) if src is not None else "UNKNOWN",
            "failures_since_success": failed,
        },
        "staged_snapshots": int(staged["n"]),
        "newest_staged_as_of": staged["newest"],
        "open_conflicts": sum(conflicts.values()),
        "open_conflicts_by_kind": conflicts,
        "open_reconciliations": open_recs.count(),
        "open_findings": findings,
        "attention": attention,
    }


def input_freshness() -> dict[str, Any]:
    """Freshness of the warehouse inputs. States, worst first: ``INPUT_UNKNOWN`` (an input event was lost to a
    dead letter, not replayed and not discarded), ``ACTION_NEEDED`` (an OPEN input need), ``PENDING_DELIVERY``
    (upstream events of the subscribed types not consumed yet), ``CURRENT``."""
    pending, oldest, dead = _undelivered()
    lost = lost_inputs()
    needs = list(
        WarehouseInputNeed.objects.filter(status=InputNeedStatus.OPEN).values_list("reason", flat=True)
    )
    if lost:
        state = "INPUT_UNKNOWN"
    elif needs:
        state = "ACTION_NEEDED"
    elif pending:
        state = "PENDING_DELIVERY"
    else:
        state = "CURRENT"
    last = WarehouseInputSignal.objects.order_by("-received_at").values_list("received_at", flat=True).first()
    return {
        "checked_at": db_now(),
        "state": state,
        "open_input_needs": len(needs),
        "open_by_reason": _by(needs),
        "delivery": {
            "consumer": CONSUMER,
            "undelivered_events": pending,
            "oldest_undelivered_at": oldest,
            "dead_letters": dead,
            "lost_inputs": lost,
            "last_signal_at": last,
        },
        "requirement_run": _requirement_run(lost),
        "rahkaran": rahkaran_queue(),
    }


def freshness_for(caller: Caller) -> dict[str, Any]:
    authorize(caller, READ)
    return input_freshness()


__all__ = [
    "CONSUMER",
    "EVENTS",
    "HANDLER",
    "KIND_BY_EVENT",
    "PUBLISHED_FOR_DOWNSTREAM",
    "compensate",
    "freshness_for",
    "handle",
    "input_freshness",
    "lost_inputs",
    "rahkaran_queue",
    "resolve_input_need",
]
