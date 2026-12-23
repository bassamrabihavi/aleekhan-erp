"""Shipment plans of one customer and their match with sales documents (DISCOVERY s.7.1, INV-09-05, -06).

Nothing leaves the factory here: PICKED and every later state is part B, refused by
:data:`commands.PART_A_STATES` and by the database. A plan of an order that is on hold or not released is
allowed: the discovery checks the order state at the pick and the departure (INV-09-04), and
``checkShipmentEligibility`` shows it before."""

from __future__ import annotations

import secrets
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from django.db import connection
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine, LineStatus
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.jalali import jalali_year_tehran
from platform_core.product_identity.models import Customer

from .. import inputs
from ..commands import Command, Outcome, edge, run
from ..models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    SalesDocumentState,
)
from ..refusals import R9, refuse, refuse_conflicts
from ..rules import SHIPMENT_MACHINE, ShipAsk, ShipmentState, quantity_refusals

_LINE_KEYS: Final = ("serial_id", "qty")
_MATCH_KEYS: Final = ("shipment_line_id", "document_line_id")


def planned(serial_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Quantity of each serial in all not cancelled shipments. The database function is the one definition of
    it; part B changes it there, when refused, lost and returned goods are owed again."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT s, public.phase09_serial_planned(s, NULL) FROM unnest(%s::uuid[]) AS s",
            [[str(s) for s in set(serial_ids)]],
        )
        return {row[0]: int(row[1]) for row in cur.fetchall()}


def trace(sh: DispatchShipment) -> dict[str, Any]:
    """Planned date and lines for the audit row: ids and quantities as they are now."""
    rows = DispatchShipmentLine.objects.filter(shipment=sh).order_by("line_no")
    lines = [
        {
            "id": str(sl.pk),
            "serial_id": str(sl.serial_id),
            "qty": sl.qty,
            "document_line_id": str(sl.document_line_id) if sl.document_line_id else None,
        }
        for sl in rows
    ]
    return {"planned_date": sh.planned_date.isoformat() if sh.planned_date else None, "lines": lines}


def _asked(value: Any) -> list[tuple[uuid.UUID, int]]:
    return [
        (
            inputs.uid(row["serial_id"], field=f"lines[{i}].serial_id"),
            inputs.number(row["qty"], field=f"lines[{i}].qty"),
        )
        for i, row in enumerate(inputs.rows(value, keys=_LINE_KEYS))
    ]


def _live(order_line: CustomerOrderLine) -> None:
    if order_line.status != LineStatus.CONFIRMED:
        refuse(R9.SERIAL_NOT_SHIPPABLE, field="lines", detail="the order line is not confirmed")


def _write_lines(cmd: Command, sh: DispatchShipment, asked: Sequence[tuple[uuid.UUID, int]]) -> None:
    """Replace the lines of a DRAFT whose row is locked. A serial may stand in several lines."""
    serials = {serial for serial, _qty in asked}
    ids = dict(CustomerOrderLine.objects.filter(serial__in=serials).values_list("serial_id", "pk"))
    if set(ids) != serials:
        raise NotFound()
    old = DispatchShipmentLine.objects.filter(shipment=sh)
    order_lines = cmd.lock_all(
        CustomerOrderLine, {*ids.values(), *old.values_list("order_line_id", flat=True)}
    )
    old.delete()  # the shipment row, written before by this command, names the person
    elsewhere = planned(serials)
    wanted: Counter[uuid.UUID] = Counter()
    for serial, qty in asked:
        wanted[serial] += qty
    owners = dict(
        CustomerOrderLine.objects.filter(pk__in=ids.values()).values_list("pk", "order__customer_id")
    )
    for serial, qty in wanted.items():
        ln = order_lines[ids[serial]]
        if owners[ln.pk] != sh.customer_id:
            refuse(R9.INVALID, field="lines", detail="a serial of another customer")
        _live(ln)
        if elsewhere[serial] + qty > ln.quantity:
            refuse(R9.SHIP_EXCEEDS_ORDER, field="lines")
    for no, (serial, qty) in enumerate(asked, start=1):
        cmd.create(
            DispatchShipmentLine,
            shipment=sh,
            line_no=no,
            serial_id=serial,
            order_line_id=ids[serial],
            qty=qty,
        )


def create_shipment(
    caller: Caller,
    *,
    customer_id: Any,
    lines: list[Any],
    planned_date: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """A DRAFT. The number is an interim, unique text ``SH-<Jalali year>-<10 hex>``, as in PHASE_06."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        customer = inputs.uid(customer_id, field="customer_id")
        when = inputs.date(planned_date, field="planned_date") if planned_date is not None else None
        asked = _asked(lines)
        if not Customer.objects.filter(pk=customer).exists():
            raise NotFound()
        number = f"SH-{jalali_year_tehran(db_now()):04d}-{secrets.token_hex(5).upper()}"
        sh = cmd.create(DispatchShipment, shipment_no=number, customer_id=customer, planned_date=when)
        _write_lines(cmd, sh, asked)
        cmd.record(sh, "create", "created", new=trace(sh))
        return Outcome.of(sh)

    return run("createShipment", arguments, work)


def update_shipment(
    caller: Caller,
    shipment_id: Any,
    *,
    planned_date: Any = None,
    lines: list[Any] | None = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """DRAFT only. An argument left out stays as it is; ``lines`` replaces all lines, which get new ids."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        if planned_date is None and lines is None:
            refuse(R9.REQUIRED, field="lines")
        when = inputs.date(planned_date, field="planned_date") if planned_date is not None else None
        asked = _asked(lines) if lines is not None else None
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        if sh.state != ShipmentState.DRAFT:
            refuse(R9.STATE_NOT_ALLOWED, field="state", detail="only a DRAFT is changed")
        old = trace(sh)
        # always written, also for the lines alone: it names the person and raises the version
        cmd.update(sh, planned_date=when or sh.planned_date)
        if asked is not None:
            _write_lines(cmd, sh, asked)
        cmd.record(sh, "update", "updated", before=sh.state, old=old, new=trace(sh))
        return Outcome.of(sh)

    return run("updateShipment", arguments, work)


def _pairs(value: Any) -> dict[uuid.UUID, uuid.UUID]:
    rows = inputs.rows(value, keys=_MATCH_KEYS)
    out = {
        inputs.uid(row["shipment_line_id"], field=f"lines[{i}].shipment_line_id"): inputs.uid(
            row["document_line_id"], field=f"lines[{i}].document_line_id"
        )
        for i, row in enumerate(rows)
    }
    if len(out) != len(rows):
        refuse(R9.INVALID, field="lines", detail="a shipment line is named twice")
    return out


def _check_match(
    cmd: Command,
    sh: DispatchShipment,
    pairs: Mapping[uuid.UUID, uuid.UUID],
    own: Sequence[DispatchShipmentLine],
    order_lines: Mapping[uuid.UUID, CustomerOrderLine],
    documents: Mapping[uuid.UUID, DispatchSalesDocument],
    document_lines: Mapping[uuid.UUID, DispatchSalesDocumentLine],
) -> None:
    for sl in own:
        dl = document_lines[pairs[sl.pk]]
        doc = documents[dl.sales_document_id]
        if doc.state not in (SalesDocumentState.ENTERED, SalesDocumentState.MATCHED):
            refuse(R9.SALES_DOCUMENT_NOT_VALID, field="lines")
        if dl.serial_id != sl.serial_id or doc.customer_id != sh.customer_id:
            refuse(R9.DOCUMENT_SERIAL_MISMATCH, field="lines")
        if doc.entered_by_id == cmd.by:
            refuse(R9.APPROVER_IS_MAKER, field="lines", detail="who entered a document does not match it")
        _live(order_lines[sl.order_line_id])
    asks = [ShipAsk(str(sl.serial_id), str(pairs[sl.pk]), sl.qty) for sl in own]
    mine: Counter[uuid.UUID] = Counter()
    for sl in own:
        mine[sl.serial_id] += sl.qty
    everywhere = planned(mine)
    outstanding = {
        str(ln.serial_id): max(ln.quantity - (everywhere[ln.serial_id] - mine[ln.serial_id]), 0)
        for ln in order_lines.values()
        if ln.serial_id is not None
    }
    left = {str(dl.pk): dl.qty - dl.drawn_qty for dl in document_lines.values()}
    refuse_conflicts(quantity_refusals(asks, outstanding=outstanding, document_left=left), field="lines")


def match_shipment_document(
    caller: Caller,
    shipment_id: Any,
    *,
    lines: list[Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """DRAFT -> DOCUMENT_MATCHED: every line draws from one sales document line. The database writes
    ``drawn_qty`` and the MATCHED state of a document at its first match."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        pairs = _pairs(lines)
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        edge(SHIPMENT_MACHINE, sh.state, ShipmentState.DOCUMENT_MATCHED)
        own = list(DispatchShipmentLine.objects.filter(shipment=sh).order_by("pk"))
        named = {sl.pk for sl in own}
        if set(pairs) - named:
            refuse(R9.INVALID, field="lines", detail="a line of another shipment")
        if named - set(pairs):
            refuse(R9.ERP_DOCUMENT_REQUIRED, field="lines")
        targets = set(pairs.values())
        document_ids = DispatchSalesDocumentLine.objects.filter(pk__in=targets).values_list(
            "sales_document_id", flat=True
        )
        order_lines = cmd.lock_all(CustomerOrderLine, {sl.order_line_id for sl in own})
        documents = cmd.lock_all(DispatchSalesDocument, document_ids)
        document_lines = cmd.lock_all(DispatchSalesDocumentLine, targets)
        _check_match(cmd, sh, pairs, own, order_lines, documents, document_lines)

        for sl in own:
            cmd.update(sl, document_line_id=pairs[sl.pk])
        cmd.step(
            SHIPMENT_MACHINE,
            sh,
            ShipmentState.DOCUMENT_MATCHED,
            document_matched_by_id=cmd.by,
            document_matched_at=Now(),
        )
        for doc in documents.values():
            if doc.state == SalesDocumentState.ENTERED:
                doc.refresh_from_db()
                cmd.record(doc, "match", "matched", before=SalesDocumentState.ENTERED.value)
        cmd.record(sh, "match_document", "document_matched", before=ShipmentState.DRAFT.value, new=trace(sh))
        return Outcome.of(sh)

    return run("matchShipmentDocument", arguments, work)


def reopen_shipment_draft(
    caller: Caller,
    shipment_id: Any,
    *,
    reason: str,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Back to DRAFT; the database gives the document quantities back and clears the links."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        before, old = sh.state, trace(sh)
        cmd.step(SHIPMENT_MACHINE, sh, ShipmentState.DRAFT, reopen_reason=why)
        cmd.record(sh, "reopen", "reopened", before=before, reason=why, old=old)
        return Outcome.of(sh)

    return run("reopenShipmentDraft", arguments, work)


def cancel_shipment(
    caller: Caller,
    shipment_id: Any,
    *,
    reason: str,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Before departure only; the quantities can be planned and drawn again."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        before, old = sh.state, trace(sh)
        cmd.step(SHIPMENT_MACHINE, sh, ShipmentState.CANCELLED, cancel_reason=why)
        cmd.record(sh, "cancel", "cancelled", before=before, reason=why, old=old)
        return Outcome.of(sh)

    return run("cancelShipment", arguments, work)
