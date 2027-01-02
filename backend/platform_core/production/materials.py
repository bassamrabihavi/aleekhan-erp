"""Material on the floor (07.2 part B, DEC-122 (a), APPROVED 2026-12-24).

**Only the warehouse posts stock.** Production mirrors one ISSUE entry (:func:`issued`, from the event of the
warehouse), the supervisor counts it once (:func:`accept_issued_material`), and what was used, wasted or asked
back is written against that count. Nothing here has a stock effect. Nothing is counted twice: what is free of
a delivery is one figure of the database (``phase07_material_left``), per delivery and per lot and serial, and
it contains what the warehouse took back without a request.

**Measured or calculated.** Real use and waste are measured only for leather, lining and upper, item by item
(:class:`~.models.MeasuredMaterial`). The material master cannot tell those three groups, so the list is
explicit and **empty** until the factory fills it; for every other item :func:`batch_use` gives the quantity
of the BOM and says that it is calculated. No waste figure or percentage is assumed anywhere. Waste names a
reason; the factory has given none yet, so none is seeded.

What neither the documents nor the register settle stands in :class:`MaterialRules`. What lies on the floor is
read by ``material_facts``; a wrong count is corrected in ``material_counts``; deliveries from before the
consumer existed are taken over by ``material_takeover``.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from django.db import connection
from django.db.models import Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope
from platform_core.engine.context import RequestContext, db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.material.models import MaterialItem
from platform_core.warehouse.models import (
    LedgerKind,
    LotKind,
    StockLedgerEntry,
)
from platform_core.warehouse.pure import QTY_TEXT_RE, SCALE, ZERO
from platform_core.workflow.tasks import system_task

from .material_facts import OrderMaterial, deliveries, read
from .models import (
    BatchOperation,
    MaterialConsumption,
    MaterialReceiptBatch,
    MaterialReturnRequest,
    MeasuredGroup,
    MeasuredMaterial,
    ProductionMaterialReceipt,
    ProductionPosting,
    ProductionReasonCode,
    WorkBatch,
    WorkOrder,
)
from .p7common import (
    active_reason,
    authorize,
    batch_scope,
    changing,
    check_version,
    db_guard,
    edge7,
    has_action,
    ids,
    line_scope,
    lock_rows,
    not_same,
    once,
    order_scope,
    policy_in_force,
    reason7,
    record7,
    text7,
    units_of,
    uuid7,
    uuids7,
    yes_no,
)
from .ports import MaterialState
from .refusals import R7, refuse
from .shiftread import own_turn, shift_of, turn_of
from .store import Store

READ: Final = "production.material.read"
ACCEPT: Final = "production.material.accept"
CONSUME: Final = "production.material.consume"
CORRECT: Final = "production.ledger.reverse"  # the right to correct (DEC-117 (a))
NAME: Final = "production.station.manage"  # lists of the factory that only the production manager keeps
RULE: Final = "DEC-122"
WASTE: Final = "MATERIAL_WASTE"


@dataclass(frozen=True)
class MaterialRules:
    """Questions to the employer that DEC-122 leaves open; none is approved. Changing one is one word here, no
    migration. What was recorded before stays."""

    # a batch starts only when every material of the BOM was counted for it in the whole quantity of the
    # order. False: one counted delivery that names the batch is enough
    whole_order_before_start: bool = True
    # no start and no resuming while a later delivery of the serial lies there uncounted, although enough was
    # counted without it. **NOT ASKED** (register "DEC-122, work while a delivery is not counted"): False is
    # the recommended reading, the work goes on with the warning MATERIAL_NOT_COUNTED and the order does not
    # close before the count. True is the strict reading that was in force until 2027-01-02
    uncounted_stops_start: bool = False
    # no closing of the order while a delivery lies there uncounted (an open return always stops it)
    uncounted_stops_closing: bool = True
    # a wrong count is corrected with a reason (DEC-117 (a) applied to it): by the supervisor of the line
    # until the end of the shift, afterwards by the production manager; the first count stays visible. **ASKED
    # 2027-01-02 13:22 UTC, NOT APPROVED** (register "DEC-122, wrong count of a delivery"), therefore off: 409
    # RULE_NOT_APPROVED. True = (a), once the employer said so or the two hours of DEC-068 are over and the
    # register says PROVISIONAL
    wrong_count_corrected: bool = False
    # may the production manager name the items whose use is measured? **NOT ASKED** who does; he alone for
    # now. False: nobody
    manager_names_measured: bool = True


RULES: MaterialRules = MaterialRules()


# =============================================================================================== reads
def left(receipt_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """What is free of each counted delivery; one that waits for its count is left out. Negative: the
    warehouse took back more than Production had left."""
    wanted = list(receipt_ids)
    if not wanted:
        return {}
    with connection.cursor() as cur:
        cur.execute("SELECT r, public.phase07_material_left(r) FROM unnest(%s::uuid[]) AS r", [wanted])
        return {r: q for r, q in cur.fetchall() if q is not None}


def returns_in_force(path: str = "") -> Q:
    """RETURN entries the warehouse did not reverse."""
    gone = StockLedgerEntry.objects.filter(reverses_entry__isnull=False).values("reverses_entry_id")
    return ~Q(**{f"{path}pk__in": gone})


def uncounted(serial_id: uuid.UUID) -> bool:
    """A delivery of the serial that nobody counted, also one whose event has not arrived yet. What the
    warehouse took back whole needs no count any more."""
    return any(d.to_count for d in deliveries([serial_id])[serial_id])


def accepted(x: OrderMaterial, work_batch_id: uuid.UUID) -> bool:
    """Is there counted material to start (or go on) with?"""
    if RULES.uncounted_stops_start and x.uncounted:
        return False
    if not RULES.whole_order_before_start:
        return bool(x.to_work_with(work_batch_id))
    return x.enough(work_batch_id) and x.has_all(work_batch_id)


class OwnMaterial:
    """The port ``ports.MaterialPort`` over the tables of this module."""

    def states(self, work_batch_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, MaterialState]:
        """A lot that went back whole is not among the lots of a batch: a hold on it stops nothing here."""
        order_of = dict(WorkBatch.objects.filter(pk__in=work_batch_ids).values_list("pk", "work_order_id"))
        found = read(set(order_of.values()))
        return {
            b: MaterialState(
                accepted=accepted(found[o], b),
                uncounted=found[o].uncounted,
                lots=frozenset(d.lot_id for d in found[o].at_hand(b)),
            )
            for b, o in order_of.items()
        }

    def open_returns(self, work_order_id: uuid.UUID) -> bool | None:
        serial = WorkOrder.objects.values_list("serial_id", flat=True).get(pk=work_order_id)
        rows = MaterialReturnRequest.objects.filter(material_receipt__serial_id=serial, status="OPEN")
        return rows.exists()

    def uncounted(self, work_order_id: uuid.UUID) -> bool:
        """Does an uncounted delivery stop the closing of the order?"""
        serial = WorkOrder.objects.values_list("serial_id", flat=True).get(pk=work_order_id)
        return RULES.uncounted_stops_closing and uncounted(serial)


# ------------------------------------------------------------------------------- measured or calculated
MEASURED: Final = "MEASURED"
CALCULATED: Final = "CALCULATED"


def measured(material_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Item -> its group, for the items whose use is measured now."""
    rows = MeasuredMaterial.objects.filter(material_id__in=list(material_ids), status="ACTIVE")
    return dict(rows.values_list("material_id", "material_group"))


def measured_once(material_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Item -> the group it had last, for items with entries: what was recorded stays measured after the item
    left the list."""
    rows = MeasuredMaterial.objects.filter(material_id__in=list(material_ids)).order_by("created_at", "pk")
    return dict.fromkeys(material_ids, "") | dict(rows.values_list("material_id", "material_group"))


@dataclass(frozen=True)
class MaterialUse:
    """One item of one batch. ``calculated_qty`` comes from the BOM with its waste rate, always; ``None``: not
    known. ``used_qty``
    and ``waste_qty`` are entries of the supervisor and ``None`` for an item that is not measured."""

    material: MaterialItem
    uom_id: str
    basis: str
    material_group: str | None
    calculated_qty: Decimal | None
    used_qty: Decimal | None
    waste_qty: Decimal | None


def batch_use(batch: WorkBatch) -> tuple[list[MaterialUse], list[MaterialConsumption]]:
    """Every item of the batch, and its entries (also those taken back, never the mirrors). The BOM quantity
    is the share of the batch: quantity of the order x planned pieces of the batch / pieces of the order."""
    order = batch.work_order
    x_all = read([order.pk])[order.pk]
    need = x_all.need or {}
    entries = list(
        MaterialConsumption.objects.filter(batch_operation__work_batch=batch, reverses__isnull=True)
        .select_related("material_receipt__stock_ledger_entry", "recorded_by")
        .order_by("recorded_at", "pk")
    )
    back = set(
        MaterialConsumption.objects.filter(reverses__in=[e.pk for e in entries]).values_list(
            "reverses_id", flat=True
        )
    )
    sums: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(Decimal)
    units = {x: uom for x, (_, uom) in need.items()}
    named = {d.entry_id for d in x_all.of_batch(batch.pk)}
    units_of_entries = StockLedgerEntry.objects.filter(pk__in=named).values_list("material_id", "uom_id")
    for material, uom in units_of_entries:
        units.setdefault(material, uom)
    for e in entries:
        item = e.material_receipt.stock_ledger_entry
        units.setdefault(item.material_id, item.uom_id)
        if e.pk not in back:
            sums[item.material_id, e.kind] += e.qty
    groups = measured_once({e.material_receipt.stock_ledger_entry.material_id for e in entries}) | measured(
        units
    )
    rows = []
    for m in MaterialItem.objects.filter(pk__in=units).order_by("code", "pk"):
        real, calc = m.pk in groups, None
        if m.pk in need and batch.batch_kind == "STANDARD":
            share = need[m.pk][0] * batch.planned_qty / order.quantity
            calc = share.quantize(SCALE, rounding=ROUND_HALF_UP)
        rows.append(
            MaterialUse(
                material=m,
                uom_id=units[m.pk],
                basis=MEASURED if real else CALCULATED,
                material_group=groups.get(m.pk) or None,
                calculated_qty=calc,
                used_qty=sums[m.pk, "USED"] if real else None,
                waste_qty=sums[m.pk, "WASTE"] if real else None,
            )
        )
    for e in entries:
        e.taken_back = e.pk in back  # type: ignore[attr-defined]
    return rows, entries


# =============================================================================================== helpers
def _qty(value: Any, *, field: str = "qty", zero: bool = False) -> Decimal:
    """Decimal text as the warehouse takes it; never a float."""
    text = format(value, "f") if isinstance(value, Decimal) else value
    if not isinstance(text, str) or not QTY_TEXT_RE.fullmatch(text):
        refuse(R7.INVALID, field=field, detail="a decimal text with at most six places, never negative")
    out = Decimal(text)
    if out == 0 and not zero:
        refuse(R7.INVALID, field=field, detail="more than zero")
    return out


def _find(caller: Caller, action: str, receipt_id: Any) -> tuple[ProductionMaterialReceipt, WorkOrder]:
    """The delivery and the live order of its serial; 404 when that order stands on no line of the caller."""
    has_action(caller, action)
    pk = uuid7(receipt_id, field="material_receipt_id")
    row = ProductionMaterialReceipt.objects.select_related("stock_ledger_entry__lot").filter(pk=pk).first()
    if row is None:
        raise NotFound()
    order = WorkOrder.objects.filter(serial_id=row.serial_id).exclude(status="CANCELLED").first()
    if order is None:
        raise NotFound()
    authorize(caller, action, order_scope(order.pk))
    return row, order


def _still_open(order: WorkOrder) -> None:
    order.refresh_from_db()
    if order.status == "CLOSED":
        refuse(R7.WORK_ORDER_CLOSED, detail="the work order is closed")


def _counted(row: ProductionMaterialReceipt) -> None:
    if row.state == "PENDING":
        refuse(R7.MATERIAL_NOT_ACCEPTED, field="material_receipt_id", detail="the delivery is counted first")


def _named_scope(row: ProductionMaterialReceipt, order: WorkOrder) -> RecordScope:
    """The lines of the batches named for a counted delivery; before that, those of the order."""
    named = MaterialReceiptBatch.objects.filter(material_receipt=row).values("work_batch_id")
    lines = BatchOperation.objects.filter(work_batch_id__in=named).values_list("line_id", flat=True)
    return order_scope(order.pk) if row.state == "PENDING" else RecordScope(units=units_of(lines))


def _free(row: ProductionMaterialReceipt, wanted: Decimal) -> None:
    if wanted > left([row.pk]).get(row.pk, ZERO):
        refuse(
            R7.CONSUMPTION_EXCEEDS_ACCEPTED,
            field="qty",
            detail="more than is left of this delivery (used, wasted, asked back or returned already)",
        )


def _event(
    uow: UnitOfWork,
    r: ProductionMaterialReceipt,
    verb: str,
    event: str,
    before: str = "",
    reason: str = "",
    **more: Any,
) -> None:
    r.refresh_from_db()
    record7(
        uow,
        "production.material",
        verb,
        event,
        r,
        {"material_receipt_id": r.pk, "stock_ledger_entry_id": r.stock_ledger_entry_id, "status": r.state},
        before={"state": before} if before else None,
        after={
            "state": r.state,
            "accepted_qty": None if r.accepted_qty is None else str(r.accepted_qty),
            **more,
        },
        reason=reason,
    )


# ============================================================================= from the warehouse (events)
def issued(
    ctx: RequestContext, transaction_id: uuid.UUID, *, tell: bool = True
) -> list[ProductionMaterialReceipt]:
    """One PENDING receipt for each ISSUE entry of the transaction; those that are there stay untouched.
    Nobody can count for an order that is closed already, so who issued is told to take the material back
    (``tell``)."""
    rows = StockLedgerEntry.objects.filter(transaction_id=transaction_id, kind=LedgerKind.ISSUE)
    have = ProductionMaterialReceipt.objects.filter(stock_ledger_entry__in=rows)
    if not rows.exclude(pk__in=have.values("stock_ledger_entry_id")).exists():
        return []
    made = []
    with (
        unit_of_work(ctx, require_event=False) as uow,
        db_guard(),
    ):  # the lock of the audit chain: nobody else makes them now
        for e in rows.exclude(pk__in=have.values("stock_ledger_entry_id")).order_by("recorded_at", "pk"):
            assert e.serial_id is not None  # every ISSUE names its serial (CHECK of the warehouse)
            r = ProductionMaterialReceipt.objects.create(stock_ledger_entry=e, serial_id=e.serial_id)
            _event(uow, r, "issue", "issued")
            made.append(r)
            if tell and WorkOrder.objects.filter(serial_id=e.serial_id, status="CLOSED").exists():
                system_task(
                    uow,
                    subject="دستور کار این سریال بسته است؛ مواد حواله‌شده را به انبار برگردانید",
                    assignee_user_id=e.recorded_by_id,
                    related_type="production_material_receipt",
                    related_id=str(r.pk),
                )
        if not made:  # another session made them while this one waited
            uow.audit(
                action="production.material.no_change",
                resource_type="production.material",
                resource_id=str(transaction_id),
            )
    return made


def returned(ctx: RequestContext, transaction_id: uuid.UUID) -> list[MaterialReturnRequest]:
    """A RETURN entry of the warehouse answers the oldest open request for the same serial, lot, form and
    quantity. With another quantity it answers none: the request stays open until the supervisor cancels it,
    and the entry counts all the same (:func:`left`). A request written after the goods went back is joined to
    the entry by the supervisor (:func:`join_material_return`)."""
    done = []
    rows = StockLedgerEntry.objects.select_related("lot").filter(
        returns_in_force(), transaction_id=transaction_id, kind=LedgerKind.RETURN, serial__isnull=False
    )
    for e in rows.order_by("pk"):
        if e.serial_id is None or MaterialReturnRequest.objects.filter(posted_entry=e).exists():
            continue
        fitting = MaterialReturnRequest.objects.filter(
            status="OPEN",
            qty=e.qty,
            as_remnant=e.lot.parent_lot_id is not None,
            material_receipt__serial_id=e.serial_id,
            material_receipt__stock_ledger_entry__lot_id=e.lot.parent_lot_id or e.lot_id,
        ).order_by("created_at", "pk")
        if not fitting.exists():
            continue
        with unit_of_work(ctx, require_event=False) as uow, db_guard():
            for order in WorkOrder.objects.filter(serial_id=e.serial_id).exclude(status="CANCELLED"):
                lock_rows(order.pk)
            q = fitting.select_for_update(of=("self",)).first()
            if q is None:  # cancelled while this waited
                uow.audit(
                    action="production.material_return.no_match",
                    resource_type="production.material_return",
                    resource_id=str(e.pk),
                )
                continue
            edge7("production_material_return_request", q.status, "POSTED")
            MaterialReturnRequest.objects.filter(pk=q.pk).update(
                status="POSTED", posted_entry=e, updated_at=Now()
            )
            _return_event(uow, q, "post", "posted", "OPEN")
            done.append(q)
    return done


# =============================================================================================== commands
def accept_issued_material(
    caller: Caller,
    material_receipt_id: Any,
    *,
    work_batch_ids: Any,
    accepted_qty: Any,
    difference_note: Any = "",
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ProductionMaterialReceipt:
    """The supervisor counts one delivery, once, and names the batches that use it. Another count than the
    issued quantity is DISPUTED and a task for who issued it. The same count again with further batches adds
    those: a batch made later must be able to use the material."""
    row, order = _find(caller, ACCEPT, material_receipt_id)
    wanted = uuids7(work_batch_ids, field="work_batch_ids")
    batches = list(WorkBatch.objects.filter(pk__in=wanted, serial_id=row.serial_id))
    n, note = (
        _qty(accepted_qty, field="accepted_qty", zero=True),
        text7(difference_note, field="difference_note"),
    )

    def may() -> None:
        for b in batches:
            authorize(caller, ACCEPT, batch_scope(b.pk))

    with changing(caller, order.pk, may, request_id) as uow:
        policy_in_force().require(RULE)
        _still_open(order)
        row.refresh_from_db()
        check_version(row, expected_version)
        entry = row.stock_ledger_entry
        live = WorkBatch.objects.filter(pk__in=wanted, serial_id=row.serial_id)
        if live.exclude(status__in=("CANCELLED", "MERGED")).count() != len(wanted):
            refuse(R7.INVALID, field="work_batch_ids", detail="live batches of the serial of this delivery")
        named = set(
            MaterialReceiptBatch.objects.filter(material_receipt=row).values_list("work_batch_id", flat=True)
        )
        new = [b for b in wanted if b not in named]
        before = row.state
        if before != "PENDING":
            if n != row.accepted_qty or not new or note:
                refuse(R7.ISSUE_ALREADY_ACCEPTED, detail="a delivery is counted once")
        else:
            not_same(caller, entry.recorded_by_id, R7.RECEIVER_IS_SENDER)
            if note and n == entry.qty:
                refuse(R7.INVALID, field="difference_note", detail="there is no difference")
        values: dict[str, Any] = {}
        if before == "PENDING":
            state = "ACCEPTED" if n == entry.qty else "DISPUTED"
            edge7("production_material_receipt", before, state, field="state")
            values = {
                "state": state,
                "accepted_qty": n,
                "accepted_by_id": caller.user_id,
                "accepted_at": Now(),
                "difference_note": note,
            }
        ProductionMaterialReceipt.objects.filter(pk=row.pk).update(
            **values, updated_by_id=caller.user_id, updated_at=Now()
        )
        MaterialReceiptBatch.objects.bulk_create(
            MaterialReceiptBatch(material_receipt=row, work_batch_id=b, added_by_id=caller.user_id)
            for b in new
        )
        row.refresh_from_db()
        verb = "accept" if before == "PENDING" else "add_batches"
        event = "batches_added" if before != "PENDING" else str(row.state).lower()
        _event(uow, row, verb, event, before, work_batch_ids=sorted(ids(new)))
        if before == "PENDING" and row.state == "DISPUTED":
            system_task(
                uow,
                subject="شمارش تولید با مقدار حواله یکی نیست؛ تحویل مواد را بررسی کنید",
                assignee_user_id=entry.recorded_by_id,
                related_type="production_material_receipt",
                related_id=str(row.pk),
            )
        Store(order.pk).save_states()  # PLANNED -> MATERIAL_READY
    return row


def _waste_reason(kind: str, reason_code_id: Any) -> ProductionReasonCode | None:
    if kind == "USED":
        if reason_code_id is not None:
            refuse(R7.INVALID, field="reason_code_id", detail="only waste has a reason")
        return None
    if not ProductionReasonCode.objects.filter(kind=WASTE, status="ACTIVE").exists():
        refuse(
            R7.REASON_CODE_NOT_ACTIVE,
            field="reason_code_id",
            detail="the factory has given no reason for material waste yet",
        )
    return active_reason(reason_code_id, WASTE)


def record_material_consumption(
    caller: Caller,
    material_receipt_id: Any,
    *,
    qty: Any,
    batch_operation_id: Any,
    kind: Any,
    reason_code_id: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> MaterialConsumption:
    """Really used or wasted, for an item that is measured, on the line where it happened."""
    row, order = _find(caller, CONSUME, material_receipt_id)
    wanted = uuid7(batch_operation_id, field="batch_operation_id")
    op = BatchOperation.objects.select_related("work_batch").filter(pk=wanted).first()
    if op is None or op.work_batch.work_order_id != order.pk:
        refuse(R7.INVALID, field="batch_operation_id", detail="no operation of the order of this delivery")
    if kind not in ("USED", "WASTE"):
        refuse(R7.INVALID, field="kind")
    n = _qty(qty)
    reason_id = None if reason_code_id is None else uuid7(reason_code_id, field="reason_code_id")

    def may() -> None:
        line = BatchOperation.objects.values_list("line_id", flat=True).get(pk=op.pk)
        authorize(caller, CONSUME, line_scope(line))

    def act(uow: UnitOfWork, posting: ProductionPosting) -> MaterialConsumption:
        policy_in_force().require(RULE)
        _still_open(order)
        row.refresh_from_db()
        op.refresh_from_db()
        _counted(row)
        if row.stock_ledger_entry.material_id not in measured([row.stock_ledger_entry.material_id]):
            refuse(
                R7.MATERIAL_NOT_MEASURED,
                field="material_receipt_id",
                detail="the use of this item is calculated from the BOM and not recorded",
            )
        if op.state == "SKIPPED" or op.work_batch.status in ("CANCELLED", "MERGED"):
            refuse(R7.STATE_NOT_ALLOWED, field="batch_operation_id", detail="no work is done there")
        found = read([order.pk])[order.pk].of_batch(op.work_batch_id)
        if row.pk not in {d.receipt_id for d in found}:
            refuse(
                R7.INVALID, field="batch_operation_id", detail="the delivery was not counted for this batch"
            )
        why = _waste_reason(kind, reason_id)
        _free(row, n)
        c = MaterialConsumption.objects.create(
            pk=posting.pk,
            material_receipt=row,
            batch_operation=op,
            kind=kind,
            qty=n,
            reason_code=why,
            transaction=posting,
            recorded_by_id=caller.user_id,
        )
        _use_event(uow, c, "record", "recorded")
        return c

    return once(
        caller,
        command="recordMaterialConsumption",
        order_id=order.pk,
        key=idempotency_key,
        content={
            "material_receipt_id": str(row.pk),
            "batch_operation_id": str(wanted),
            "qty": format(n.normalize(), "f"),
            "kind": kind,
            "reason_code_id": None if reason_id is None else str(reason_id),
        },
        may=may,
        act=act,
        again=lambda p: MaterialConsumption.objects.get(transaction=p),
        request_id=request_id,
    )


def _use_event(uow: UnitOfWork, c: MaterialConsumption, verb: str, event: str, reason: str = "") -> None:
    c.refresh_from_db()
    record7(
        uow,
        "production.material_consumption",
        verb,
        event,
        c,
        {
            "consumption_id": c.pk,
            "material_receipt_id": c.material_receipt_id,
            "batch_operation_id": c.batch_operation_id,
            "kind": c.kind,
        },
        after={
            "kind": c.kind,
            "qty": str(c.qty),
            "reverses": None if c.reverses_id is None else str(c.reverses_id),
        },
        reason=reason,
    )


def reverse_material_consumption(
    caller: Caller,
    consumption_id: Any,
    *,
    reason: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> MaterialConsumption:
    """A wrong entry is mirrored, never changed, and only once. Who, until when: as every entry of the line
    (DEC-117 (a), DEC-154); never an operator, he records none."""
    has_action(caller, CORRECT)
    rows = MaterialConsumption.objects.select_related("batch_operation__work_batch")
    c = rows.filter(pk=uuid7(consumption_id, field="consumption_id")).first()
    if c is None:
        raise NotFound()
    order, line, why = c.batch_operation.work_batch.work_order, c.batch_operation.line_id, reason7(reason)

    def may() -> None:
        authorize(caller, CORRECT, line_scope(line))

    def act(uow: UnitOfWork, posting: ProductionPosting) -> MaterialConsumption:
        _still_open(order)
        own_turn(caller, CORRECT, line_scope(line), turn_of(shift_of(line, c.recorded_at), db_now()))
        if c.reverses_id is not None:
            refuse(R7.ENTRY_NOT_REVERSIBLE, detail="a correction is not corrected; record it again")
        if MaterialConsumption.objects.filter(reverses=c).exists():
            refuse(R7.ALREADY_REVERSED)
        mirror = MaterialConsumption.objects.create(
            pk=posting.pk,
            material_receipt_id=c.material_receipt_id,
            batch_operation_id=c.batch_operation_id,
            kind=c.kind,
            qty=c.qty,
            reason_code_id=c.reason_code_id,
            reverses=c,
            reason=why,
            transaction=posting,
            recorded_by_id=caller.user_id,
        )
        _use_event(uow, mirror, "reverse", "reversed", why)
        return mirror

    return once(
        caller,
        command="reverseMaterialConsumption",
        order_id=order.pk,
        key=idempotency_key,
        content={"consumption_id": str(c.pk), "reason": why},
        may=may,
        act=act,
        again=lambda p: MaterialConsumption.objects.get(transaction=p),
        request_id=request_id,
    )


def _return_event(
    uow: UnitOfWork, q: MaterialReturnRequest, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    q.refresh_from_db()
    record7(
        uow,
        "production.material_return",
        verb,
        event,
        q,
        {"return_request_id": q.pk, "material_receipt_id": q.material_receipt_id, "status": q.status},
        before={"status": before} if before else None,
        after={
            "status": q.status,
            "qty": str(q.qty),
            "as_remnant": q.as_remnant,
            "posted_entry_id": None if q.posted_entry_id is None else str(q.posted_entry_id),
        },
        reason=reason,
    )


def request_material_return(
    caller: Caller,
    material_receipt_id: Any,
    *,
    qty: Any,
    as_remnant: Any,
    reason: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> MaterialReturnRequest:
    """Only a request: the warehouse counts and posts. From now on the quantity is not free for anything else.
    Of a remnant nothing is asked back, because the warehouse books no return on one."""
    row, order = _find(caller, ACCEPT, material_receipt_id)
    n, remnant, why = _qty(qty), yes_no(as_remnant, field="as_remnant"), reason7(reason)

    def may() -> None:
        row.refresh_from_db()
        authorize(caller, ACCEPT, _named_scope(row, order))

    def act(uow: UnitOfWork, posting: ProductionPosting) -> MaterialReturnRequest:
        policy_in_force().require(RULE)
        _still_open(order)
        _counted(row)
        if row.stock_ledger_entry.lot.lot_kind == LotKind.REMNANT:
            refuse(
                R7.STATE_NOT_ALLOWED,
                field="material_receipt_id",
                detail="the warehouse books no return on a remnant",
            )
        _free(row, n)
        q = MaterialReturnRequest.objects.create(
            pk=posting.pk,
            material_receipt=row,
            qty=n,
            as_remnant=remnant,
            reason=why,
            transaction=posting,
            requested_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        _return_event(uow, q, "request", "requested", reason=why)
        return q

    return once(
        caller,
        command="requestMaterialReturn",
        order_id=order.pk,
        key=idempotency_key,
        content={
            "material_receipt_id": str(row.pk),
            "qty": format(n.normalize(), "f"),
            "as_remnant": remnant,
            "reason": why,
        },
        may=may,
        act=act,
        again=lambda p: MaterialReturnRequest.objects.get(transaction=p),
        request_id=request_id,
    )


def cancel_material_return(
    caller: Caller,
    return_request_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> MaterialReturnRequest:
    """While the warehouse has not posted it: the quantity is free again."""
    has_action(caller, ACCEPT)
    pk = uuid7(return_request_id, field="return_request_id")
    q = MaterialReturnRequest.objects.filter(pk=pk).first()
    if q is None:
        raise NotFound()
    row, order = _find(caller, ACCEPT, q.material_receipt_id)
    why = reason7(reason)
    with changing(
        caller, order.pk, lambda: authorize(caller, ACCEPT, _named_scope(row, order)), request_id
    ) as uow:
        q.refresh_from_db()
        check_version(q, expected_version)
        edge7("production_material_return_request", q.status, "CANCELLED")
        MaterialReturnRequest.objects.filter(pk=q.pk).update(
            status="CANCELLED",
            cancelled_by_id=caller.user_id,
            cancelled_at=Now(),
            cancel_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _return_event(uow, q, "cancel", "cancelled", "OPEN", why)
    return q


def unanswered(requests: Collection[MaterialReturnRequest]) -> dict[uuid.UUID, uuid.UUID]:
    """Open request -> the oldest RETURN entry of the warehouse that fits it and answers no request: the goods
    were brought first and the request was written afterwards (REV-2148). ``requests`` with the entry of their
    delivery loaded."""
    waiting = [q for q in requests if q.status == "OPEN"]
    if not waiting:
        return {}
    taken = MaterialReturnRequest.objects.filter(posted_entry__isnull=False).values("posted_entry_id")
    rows = StockLedgerEntry.objects.filter(
        returns_in_force(),
        kind=LedgerKind.RETURN,
        serial_id__in={q.material_receipt.serial_id for q in waiting},
    ).exclude(pk__in=taken)
    free: dict[tuple[Any, ...], uuid.UUID] = {}
    for pk, serial, lot, parent, n in rows.order_by("occurred_at", "pk").values_list(
        "pk", "serial_id", "lot_id", "lot__parent_lot_id", "qty"
    ):
        free.setdefault((serial, parent or lot, parent is not None, n), pk)
    found = {}
    for q in waiting:
        r = q.material_receipt
        entry = free.get((r.serial_id, r.stock_ledger_entry.lot_id, q.as_remnant, q.qty))
        if entry is not None:
            found[q.pk] = entry
    return found


def join_material_return(
    caller: Caller,
    return_request_id: Any,
    *,
    stock_ledger_entry_id: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> MaterialReturnRequest:
    """The warehouse had booked these goods before the request was written: the entry answers it, and the
    quantity is counted once. Any entry that fits and answers no other request may be named, not only the
    oldest."""
    has_action(caller, ACCEPT)
    pk = uuid7(return_request_id, field="return_request_id")
    q = MaterialReturnRequest.objects.filter(pk=pk).first()
    if q is None:
        raise NotFound()
    row, order = _find(caller, ACCEPT, q.material_receipt_id)
    wanted = uuid7(stock_ledger_entry_id, field="stock_ledger_entry_id")
    with changing(
        caller, order.pk, lambda: authorize(caller, ACCEPT, _named_scope(row, order)), request_id
    ) as uow:
        q.refresh_from_db()
        check_version(q, expected_version)
        edge7("production_material_return_request", q.status, "POSTED")
        lot = row.stock_ledger_entry.lot_id
        fitting = StockLedgerEntry.objects.filter(
            returns_in_force(), pk=wanted, kind=LedgerKind.RETURN, serial_id=row.serial_id, qty=q.qty
        ).filter(Q(lot__parent_lot=lot) if q.as_remnant else Q(lot=lot, lot__parent_lot__isnull=True))
        if not fitting.exists() or MaterialReturnRequest.objects.filter(posted_entry=wanted).exists():
            refuse(
                R7.INVALID,
                field="stock_ledger_entry_id",
                detail="a return of the same lot, form and quantity that answers no request",
            )
        MaterialReturnRequest.objects.filter(pk=q.pk).update(
            status="POSTED", posted_entry_id=wanted, updated_by_id=caller.user_id, updated_at=Now()
        )
        _return_event(uow, q, "join", "posted", "OPEN")
    return q


# ------------------------------------------------------------------------------- the list of measured items
def _may_name(caller: Caller) -> None:
    authorize(caller, NAME)
    policy_in_force().require(RULE)
    if not RULES.manager_names_measured:
        refuse(
            R7.MATERIAL_RULE_NOT_APPROVED,
            detail="who names the items of leather, lining and upper is not decided",
        )


def _measured_event(uow: UnitOfWork, x: MeasuredMaterial, verb: str, event: str, reason: str) -> None:
    x.refresh_from_db()
    record7(
        uow,
        "production.measured_material",
        verb,
        event,
        x,
        {"measured_material_id": x.pk, "material_id": x.material_id, "status": x.status},
        after={"status": x.status, "material_group": x.material_group},
        reason=reason,
    )


def name_measured_material(
    caller: Caller,
    *,
    material_id: Any,
    material_group: Any,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> MeasuredMaterial:
    """This item is leather, lining or upper: from now on its use and waste are recorded."""
    _may_name(caller)
    pk, why = uuid7(material_id, field="material_id"), reason7(reason)
    if material_group not in {str(g) for g in MeasuredGroup}:
        refuse(R7.INVALID, field="material_group")
    if not MaterialItem.objects.filter(pk=pk).exists():
        refuse(R7.INVALID, field="material_id", detail="no such item")
    with changing(caller, None, lambda: _may_name(caller), request_id) as uow:
        if MeasuredMaterial.objects.filter(material_id=pk, status="ACTIVE").exists():
            refuse(R7.STATE_NOT_ALLOWED, field="material_id", detail="the item is in the list already")
        row = MeasuredMaterial.objects.create(
            material_id=pk, material_group=material_group, reason=why, created_by_id=caller.user_id
        )
        _measured_event(uow, row, "name", "named", why)
    return row


def retire_measured_material(
    caller: Caller,
    measured_material_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> MeasuredMaterial:
    """From now on calculated again; what was recorded stays."""
    _may_name(caller)
    pk, why = uuid7(measured_material_id, field="measured_material_id"), reason7(reason)
    with changing(caller, None, lambda: _may_name(caller), request_id) as uow:
        row = MeasuredMaterial.objects.select_for_update().filter(pk=pk).first()
        if row is None:
            raise NotFound()
        check_version(row, expected_version)
        if row.status != "ACTIVE":
            refuse(R7.STATE_NOT_ALLOWED, field="status")
        MeasuredMaterial.objects.filter(pk=pk).update(
            status="RETIRED", updated_by_id=caller.user_id, updated_at=Now()
        )
        _measured_event(uow, row, "retire", "retired", why)
    return row


__all__: Sequence[str] = (
    "OwnMaterial",
    "accept_issued_material",
    "batch_use",
    "cancel_material_return",
    "issued",
    "join_material_return",
    "left",
    "name_measured_material",
    "record_material_consumption",
    "request_material_return",
    "retire_measured_material",
    "returned",
    "reverse_material_consumption",
)
