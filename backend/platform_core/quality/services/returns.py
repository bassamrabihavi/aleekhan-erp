"""Goods that come back (discovery 4.2, 4.2c). PHASE_09 calls :func:`announce`, :func:`request_reinspection`
and :func:`counted_zero` **inside its own transaction**, after it locked its rows down to the batches and
before its stock. They have no permission of their own (the caller is another module that checked its person)
and no HTTP operation. Each is idempotent for ever on the return id; other content under the same id is
refused.

:func:`decide_return` is the command of the quality manager. Its parts sum to the counted quantity. A released
part gets a new release record; rework and scrap go to Production, exactly the decided pieces, once per part:

* a wrong receipt: source RECEIPT_REVERSED, this decision and the receipt that was taken back;
* a wrong grade: source STORE_BLOCKED and this decision; the receipt of the source batch stays (agreed with
  PHASE_07, 2026-12-24);
* refused or sent back goods and a wrong dispatch: source CUSTOMER_RETURN. Production asks PHASE_09 for the
  case; that port is not connected, so it answers ``INTERFACE_NOT_CONNECTED`` and nothing is written.

``shipped_quantities`` is GROSS: everything that left on that shipment line under each release record, the
same in every request of the line. The subtraction is ours (REV-1360): all returns of the line together never
bring back more than left, under a lock of the line.

INTERIM (not employer decisions): never more pieces than the notice says; one receipt, one return."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from django.db import connection
from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.authz import policy
from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, EngineContractError
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing
from platform_core.production import interfaces as production
from platform_core.production.ports import GoodsDecision, quality_rights

from .. import inputs, machines
from ..commands import Command, Outcome, run
from ..models import QualityDeviationPermit
from ..product_models import (
    QualityBlockedGoodsDisposition,
    QualityDeviationPermitUse,
    QualityInspection,
    QualityReleaseRecord,
    QualityReturnDisposition,
    QualityReturnDispositionPart,
    QualityReturnNotice,
    QualityReturnNoticeRecord,
    QualityReturnReinspection,
    ReturnOrigin,
    ReturnOutcome,
)
from ..refusals import R8, refuse
from . import dispositions, goods, inspections, records

NOTICE: Final = "quality.return_notice"
MAX_PARTS: Final = 20
UNITS: Final = ("PIECE", "PAIR")
WRONG_ENTRY: Final = (
    ReturnOrigin.DISPATCH_ENTRY_ERROR,
    ReturnOrigin.RECEIPT_ENTRY_ERROR,
    ReturnOrigin.GRADE_ERROR,
)


# origin -> source of Production that names our decision; the others name the return of PHASE_09
_OUR_SOURCE: Final[Mapping[str, str]] = {
    ReturnOrigin.RECEIPT_ENTRY_ERROR: "RECEIPT_REVERSED",
    ReturnOrigin.GRADE_ERROR: "STORE_BLOCKED",
}


def joined[T](
    caller: Caller, name: str, request_id: uuid.UUID | None, work: Callable[[Command], tuple[T, bool]]
) -> T:
    """Work inside the transaction of the calling phase. ``work`` returns its answer and whether it wrote
    something; a repetition writes nothing."""
    if not connection.in_atomic_block:
        raise EngineContractError("called by another phase inside its own transaction only")
    out: list[T] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        answer, wrote = work(Command(caller, uow, name))
        out.append(answer)
        if not wrote:
            raise NothingToDo
    return out[0]


def _notice_event(c: Command, n: QualityReturnNotice, verb: str, event: str) -> None:
    c.record(n, NOTICE, verb, event, payload={"id": str(n.pk), "serial_id": str(n.serial_id)})


def _named(n: QualityReturnNotice) -> list[uuid.UUID]:
    rows = QualityReturnNoticeRecord.objects.filter(notice=n).order_by("release_record_id")
    return list(rows.values_list("release_record_id", flat=True))


# ------------------------------------------------------------------------------------------- PHASE_09 calls
def announce(
    caller: Caller,
    *,
    return_id: Any,
    release_record_ids: Sequence[Any],
    received_quantity: Any,
    receipt_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """The notice: from now on none of these release records is withdrawn, corrected or reversed
    (P08-INV-23)."""
    back, receipt = inputs.ident(return_id, "return_id"), inputs.optional_ident(receipt_id, "receipt_id")
    qty = inputs.integer(received_quantity, "received_quantity")
    ids = sorted({inputs.ident(v, "release_record_ids") for v in release_record_ids})
    if not ids:
        refuse(R8.REQUIRED, field="release_record_ids")

    def work(c: Command) -> tuple[uuid.UUID, bool]:
        rows = [inputs.exists(QualityReleaseRecord, pk) for pk in ids]
        if len({(r.serial_id, r.unit_id) for r in rows}) != 1:
            refuse(
                R8.SUBJECT_REFERENCE_MISMATCH, field="release_record_ids", detail="one serial and one unit"
            )
        c.goods(r.work_batch_id for r in rows)
        old = QualityReturnNotice.objects.filter(return_id=back).first()
        if old is not None:
            if (old.receipt_id, old.received_quantity, _named(old)) != (receipt, qty, ids):
                refuse(R8.RETURN_REQUEST_CONTENT_DIFFERS, field="return_id")
            return old.pk, False
        n = c.create(
            QualityReturnNotice,
            return_id=back,
            receipt_id=receipt,
            serial_id=rows[0].serial_id,
            received_quantity=qty,
            unit_id=rows[0].unit_id,
        )
        for r in c.lock_all(QualityReleaseRecord, ids).values():
            if r.state == "WITHDRAWN":
                refuse(R8.RELEASE_RECORD_WITHDRAWN, field="release_record_ids")
            c.add(QualityReturnNoticeRecord, notice=n, release_record=r)
        _notice_event(c, n, "announce", "announced")
        c.settle()
        return n.pk, True

    return joined(caller, "announceReturn", request_id, work)


def _notice(c: Command, return_id: uuid.UUID) -> QualityReturnNotice:
    n = QualityReturnNotice.objects.filter(return_id=return_id).first()
    if n is None:
        refuse(
            R8.RETURN_REQUEST_CONTENT_DIFFERS, field="return_id", detail="there is no notice of this return"
        )
    of = QualityReleaseRecord.objects.filter(pk__in=_named(n))
    c.goods(of.values_list("work_batch_id", flat=True))
    return c.lock(QualityReturnNotice, n.pk)


def request_reinspection(
    caller: Caller,
    *,
    return_id: Any,
    origin: Any,
    counted_quantity: Any,
    reason: Any,
    received_at: Any,
    shipment_line_id: Any = None,
    shipped_quantities: Sequence[tuple[Any, Any]] | None = None,
    request_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """After the count, in the same transaction. Serial, unit, receipt and records are those of the notice.
    ``shipped_quantities``: (release record id, pieces that left on this shipment line under it, GROSS:
    earlier returns are not subtracted), exactly for goods that were shipped.
    It is fixed here; a record that is not listed shipped nothing, and no decision gives it pieces back."""
    back = inputs.ident(return_id, "return_id")
    kind = inputs.choice(origin, "origin", ReturnOrigin.values)
    counted = inputs.integer(counted_quantity, "counted_quantity")
    line = inputs.optional_ident(shipment_line_id, "shipment_line_id")
    content = {
        "origin": kind,
        "counted_quantity": counted,
        "reason": inputs.reason(reason),
        "received_at": inputs.moment(received_at, "received_at"),
        "shipment_line_id": line,
    }
    own_reference = kind in (ReturnOrigin.RECEIPT_ENTRY_ERROR, ReturnOrigin.GRADE_ERROR)
    if own_reference != (line is None):
        refuse(R8.INVALID, field="shipment_line_id", detail="named exactly for goods that were shipped")
    shipped = _shipped(shipped_quantities)
    if own_reference != (shipped is None):
        refuse(
            R8.INVALID if own_reference else R8.REQUIRED,
            field="shipped_quantities",
            detail="given exactly for goods that were shipped",
        )
    content["shipped_quantities"] = shipped

    def work(c: Command) -> tuple[uuid.UUID, bool]:
        n = _notice(c, back)
        old = QualityReturnReinspection.objects.filter(return_id=back).first()
        if old is not None:
            if {k: getattr(old, k) for k in content} != content:
                refuse(R8.RETURN_REQUEST_CONTENT_DIFFERS, field="return_id")
            return old.pk, False
        if n.ended_at is not None:
            refuse(R8.RETURN_ALREADY_DECIDED, field="return_id")
        if (kind == ReturnOrigin.RECEIPT_ENTRY_ERROR) != (n.receipt_id is not None):
            refuse(R8.RETURN_REQUEST_CONTENT_DIFFERS, field="origin", detail="a receipt goes with its origin")
        if shipped is not None:
            if not set(shipped) <= {str(pk) for pk in _named(n)}:
                refuse(R8.RELEASE_NOT_OF_RETURN, field="shipped_quantities")
            if counted > sum(shipped.values()):
                refuse(R8.RETURN_QUANTITY_EXCEEDED, field="counted_quantity", detail="more than was shipped")
            assert line is not None  # both or none, above
            _within_line(line, shipped, counted)
        graded = _named(n)[0] if kind == ReturnOrigin.GRADE_ERROR else None
        q = c.create(
            QualityReturnReinspection,
            notice=n,
            return_id=back,
            receipt_id=n.receipt_id,
            graded_release_record_id=graded,
            serial_id=n.serial_id,
            unit_id=n.unit_id,
            **content,
        )
        inspections.record_return(c, q, "request", "requested")
        c.settle()
        return q.pk, True

    return joined(caller, "requestReinspection", request_id, work)


def _within_line(line: uuid.UUID, shipped: dict[str, int], counted: int) -> None:
    """REV-1360: with every earlier return of the line. The second of two requests waits here."""
    goods.sql("SELECT public.phase08_lock_shipment_line(%s)", line)
    earlier = QualityReturnReinspection.objects.filter(shipment_line_id=line)
    for said in earlier.values_list("shipped_quantities", flat=True):
        if any(shipped.get(pk, n) != n for pk, n in (said or {}).items()):
            refuse(
                R8.RETURN_REQUEST_CONTENT_DIFFERS,
                field="shipped_quantities",
                detail="an earlier return of this shipment line says another gross number",
            )
    own = json.dumps(shipped)
    if goods.sql(
        "SELECT public.phase08_line_exceeded(%s, %s::jsonb, %s, NULL, NULL)", line, own, counted
    ) != (False,):
        refuse(
            R8.RETURN_QUANTITY_EXCEEDED,
            field="counted_quantity",
            detail="all returns of this shipment line together are more than was shipped",
        )


def _shipped(rows: Sequence[tuple[Any, Any]] | None) -> dict[str, int] | None:
    if rows is None:
        return None
    field = "shipped_quantities"
    out = {str(inputs.ident(pk, field)): inputs.integer(qty, field) for pk, qty in rows}
    if not out or len(out) != len(rows):
        refuse(R8.INVALID, field=field, detail="every release record once, at least one")
    return out


def counted_zero(caller: Caller, *, return_id: Any, request_id: uuid.UUID | None = None) -> None:
    """Nothing was there: no request, the notice ends and the release records are free again."""
    back = inputs.ident(return_id, "return_id")

    def work(c: Command) -> tuple[None, bool]:
        n = _notice(c, back)
        if n.end_kind == "COUNT_ZERO":
            return None, False
        if n.ended_at is not None or QualityReturnReinspection.objects.filter(return_id=back).exists():
            refuse(R8.RETURN_REQUEST_CONTENT_DIFFERS, field="return_id", detail="the return was counted")
        c.update(n, ended_at=Now(), end_kind="COUNT_ZERO")
        _notice_event(c, n, "end", "ended")
        return None, True

    return joined(caller, "countedZero", request_id, work)


# ------------------------------------------------------------------------------------------- PHASE_07 asks
def goods_decision(disposition_id: uuid.UUID) -> tuple[GoodsDecision, ...]:
    """The recorded decision on blocked or returned goods, for Production (``ports.goods_decision``); no
    permission of its own, the caller is a module. A return can have several outcomes and batches, so there is
    one row for each. Decisions of these two kinds are never taken back: a row that exists is in force."""
    b = (
        QualityBlockedGoodsDisposition.objects.select_related("release_record")
        .filter(pk=disposition_id)
        .first()
    )
    if b is not None:
        r = b.release_record
        # after the rest was ended only the posted pieces are left of it (REV-1341)
        there = b.issued_quantity if b.state == "ENDED" else b.quantity
        if not there:
            return ()
        mine = (b.pk, b.decided_by_id, b.kind, r.serial_id, r.work_batch_id)
        # ``goods_issued`` writes the posted quantity before it calls Production (REV-1357)
        return (GoodsDecision(*mine, there, True, posted=b.issued_quantity),)
    d = (
        QualityReturnDisposition.objects.select_related("return_reinspection")
        .filter(pk=disposition_id)
        .first()
    )
    if d is None:
        return ()
    of = QualityReturnDispositionPart.objects.filter(return_disposition=d).order_by()
    rows = of.values_list("outcome", "original_release_record__work_batch_id").annotate(n=Sum("quantity"))
    serial = d.return_reinspection.serial_id
    return tuple(
        GoodsDecision(d.pk, d.decided_by_id, o, serial, batch, int(n), True) for o, batch, n in sorted(rows)
    )


# ------------------------------------------------------------------------------------------- decision
class _Part:
    def __init__(self, n: int, r: Any) -> None:
        at = self.at = f"parts[{n}]"
        self.outcome = inputs.choice(r.get("outcome"), f"{at}.outcome", ReturnOutcome.values)
        self.quantity = inputs.integer(r.get("quantity"), f"{at}.quantity")
        self.record_id = inputs.ident(r.get("original_release_record_id"), f"{at}.original_release_record_id")
        permit = inputs.optional_ident(r.get("deviation_permit_id"), f"{at}.deviation_permit_id")
        grade, defect = r.get("grade_id"), r.get("defect_id")
        self.good: goods.Good | None = None
        if self.outcome == ReturnOutcome.RELEASED:
            self.good = goods.Good(goods.grade_of(grade, f"{at}.grade_id"), self.quantity, permit, at)
        elif grade is not None or permit is not None:
            refuse(R8.INVALID, field=at, detail="only a released part has a grade or a permit")
        self.defect = None if defect is None else goods.product_defect(defect, f"{at}.defect_id")
        self.note = inputs.optional_text(r.get("note"), f"{at}.note", 500)
        self.scrap = self.outcome == ReturnOutcome.SCRAP
        if self.scrap and r.get("scrap_confirmed") is not True:
            refuse(R8.SCRAP_NOT_CONFIRMED, field=f"{at}.scrap_confirmed", detail="scrap is final")


_PART: Final = (
    "outcome",
    "quantity",
    "original_release_record_id",
    "grade_id",
    "deviation_permit_id",
    "defect_id",
    "note",
    "scrap_confirmed",
)


def decide_return(
    caller: Caller,
    return_reinspection_id: Any,
    *,
    parts: Any,
    note: Any,
    ncr_id: Any = None,
    inspection_version: int | None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """``expected_version`` is the version of the return, ``inspection_version`` that of its inspection:
    values, defects, files and the proposal raise only the second one (REV-1331). ``ncr_id``: the open case,
    compulsory after a critical defect."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        rows = inputs.rows(parts, "parts", _PART)
        if not 0 < len(rows) <= MAX_PARTS:
            refuse(R8.INVALID if rows else R8.REQUIRED, field="parts")
        wanted = [_Part(n, r) for n, r in enumerate(rows)]
        pk = inputs.ident(return_reinspection_id, "return_reinspection_id")
        c.goods(inspections.return_batches(inputs.exists(QualityReturnReinspection, pk)))
        n = c.lock(QualityReturnNotice, inputs.exists(QualityReturnReinspection, pk).notice_id)
        q = c.versioned(QualityReturnReinspection, pk, expected_version)
        if q.state == "DECIDED":
            refuse(R8.RETURN_ALREADY_DECIDED, field="return_reinspection_id")
        _may_hand_over(caller, q, wanted)
        i = QualityInspection.objects.filter(return_reinspection=q, status="SUBMITTED").first()
        if i is None:
            refuse(R8.INSPECTION_NOT_SUBMITTED, field="return_reinspection_id")
        i = c.versioned(QualityInspection, i.pk, inspection_version)
        dispositions.deciding(c, i, [p.outcome for p in wanted])
        case = goods.case_of(ncr_id, "ncr_id", i.serial_id)
        if goods.critical_seen(i) or any(goods.critical_code(p.defect) for p in wanted):
            goods.case_opened(case, "ncr_id", serial_id=i.serial_id)
        if sum(p.quantity for p in wanted) != q.counted_quantity:
            refuse(R8.QUANTITY_SUM_MISMATCH, field="parts", detail="the parts sum to the counted quantity")
        if q.shipment_line_id is not None:
            goods.sql("SELECT public.phase08_lock_shipment_line(%s)", q.shipment_line_id)
        old = c.lock_all(QualityReleaseRecord, _named(n))
        for p in wanted:
            if p.record_id not in old:
                refuse(R8.RELEASE_NOT_OF_RETURN, field=f"{p.at}.original_release_record_id")
        _within_shipped(q, wanted)
        for r in old.values():
            goods.of_record(c, r)
        good = [p.good for p in wanted if p.good is not None]
        goods.graded_by_standard(i, good)
        # every permit first, ascending: those that get pieces back and those that the new releases name
        given_back = {r.deviation_permit_id for r in old.values()} if q.origin in WRONG_ENTRY else set()
        permits = {x for x in given_back | {g.permit_id for g in good} if x is not None}
        c.lock_all(QualityDeviationPermit, permits)

        c.step(machines.INSPECTION, i, "DECIDED", decided_by_id=c.by, decided_at=Now())
        inspections.record(c, i, "decide", "decided", memo)
        dispositions.final_grades(c, i, good)
        d = c.add(
            QualityReturnDisposition,
            return_reinspection=q,
            inspection=i,
            ncr_id=case,
            note=memo,
            decided_by_id=c.by,
        )
        written = [
            c.add(
                QualityReturnDispositionPart,
                return_disposition=d,
                part_no=no,
                outcome=p.outcome,
                quantity=p.quantity,
                original_release_record_id=p.record_id,
                grade=p.good.grade if p.good else None,
                deviation_permit_id=p.good.permit_id if p.good else None,
                defect=p.defect,
                scrap_confirmed=p.scrap,
                note=p.note,
            )
            for no, p in enumerate(wanted, 1)
        ]
        if q.origin in WRONG_ENTRY:
            _give_back(c, q, wanted, old)
        goods.releasable(c, i, [(p.good, old[p.record_id].work_batch_id) for p in wanted if p.good])
        for p, row in zip(wanted, written, strict=True):
            if p.good is not None:
                _released(c, q, i, p.good, row, old[p.record_id])
        c.step(machines.RETURN, q, "DECIDED")
        c.update(n, ended_at=Now(), end_kind="DECIDED")
        inspections.record_return(c, q, "decide", "decided", memo)
        for p, row in zip(wanted, written, strict=True):
            if p.good is None:
                _to_production(caller, q, d, p, row, old[p.record_id], request_id)
        c.settle()
        return Outcome.of(q, return_disposition_id=str(d.pk))

    return run("decideReturnDisposition", arguments, work)


def _may_hand_over(caller: Caller, q: QualityReturnReinspection, parts: list[_Part]) -> None:
    """Production asks this right for rework and scrap of goods that never left (REV-1363). Asked here first,
    so that the refusal names it and comes before any work."""
    if q.origin not in _OUR_SOURCE or all(p.good is not None for p in parts):
        return
    with dispositions.booked_by_production():
        right = quality_rights().hand_over
    if not policy.decide(caller, right).allowed:
        raise AccessDenied(f"rework and scrap of goods that never left the factory need the right {right}")


def _within_shipped(q: QualityReturnReinspection, parts: list[_Part]) -> None:
    """Per release record, its parts in all returns of the shipment line together (REV-1360); 0805 says the
    same to every other writer. The caller holds the lock of the line."""
    if q.shipped_quantities is None:
        return
    left = {uuid.UUID(pk): n for pk, n in q.shipped_quantities.items()}
    decided = QualityReturnDispositionPart.objects.filter(
        return_disposition__return_reinspection__shipment_line_id=q.shipment_line_id
    )
    for pk, n in decided.order_by().values_list("original_release_record_id").annotate(n=Sum("quantity")):
        left[pk] = left.get(pk, 0) - n
    for p in parts:
        left[p.record_id] = left.get(p.record_id, 0) - p.quantity
        if left[p.record_id] < 0:
            refuse(
                R8.RETURN_QUANTITY_EXCEEDED,
                field=f"{p.at}.quantity",
                detail="more than was shipped under this release record",
            )
    mine: dict[str, int] = defaultdict(int)
    for p in parts:
        mine[str(p.record_id)] += p.quantity
    if goods.sql(
        "SELECT public.phase08_line_exceeded(%s, NULL, NULL, %s, %s::jsonb)",
        q.shipment_line_id, q.pk, json.dumps(mine),
    ) != (False,):  # fmt: skip
        refuse(
            R8.RETURN_QUANTITY_EXCEEDED,
            field="parts",
            detail="an open return of this shipment line needs the pieces of one of these release records",
        )


def _give_back(
    c: Command, q: QualityReturnReinspection, parts: list[_Part], old: dict[uuid.UUID, QualityReleaseRecord]
) -> None:
    """The counted pieces of a wrong entry did not leave: their room on the permit is free again (4.2b)."""
    counted: dict[uuid.UUID, int] = defaultdict(int)
    for p in parts:
        counted[p.record_id] += p.quantity
    for pk, qty in sorted(counted.items()):
        permit = old[pk].deviation_permit_id
        if permit is not None:
            c.add(
                QualityDeviationPermitUse,
                permit_id=permit,
                release_record_id=pk,
                entry_kind="GIVE_BACK",
                return_reinspection=q,
                quantity=qty,
                booked_by_id=c.by,
            )


def _released(
    c: Command,
    q: QualityReturnReinspection,
    i: QualityInspection,
    good: goods.Good,
    row: QualityReturnDispositionPart,
    old: QualityReleaseRecord,
) -> None:
    """The good part of a wrong receipt keeps the original decision, because it is received again under it."""
    wrong_receipt = q.origin == ReturnOrigin.RECEIPT_ENTRY_ERROR
    records.create(
        c,
        good=good,
        work_batch_id=old.work_batch_id,
        inspection=i,
        origin="CUSTOMER_RETURN",
        qc_submission_id=old.qc_submission_id,
        disposition_id=old.disposition_id if wrong_receipt else None,
        return_part=row,
        customer_return_id=q.return_id,
    )


def _to_production(
    caller: Caller,
    q: QualityReturnReinspection,
    d: QualityReturnDisposition,
    p: _Part,
    row: QualityReturnDispositionPart,
    old: QualityReleaseRecord,
    request_id: uuid.UUID | None,
) -> None:
    receipt = q.origin == ReturnOrigin.RECEIPT_ENTRY_ERROR
    ours = _OUR_SOURCE.get(q.origin)
    with dispositions.booked_by_production():
        production.open_returned_goods_rework(
            caller,
            source_kind=ours or "CUSTOMER_RETURN",
            source_id=d.pk if ours else q.return_id,
            serial_id=q.serial_id,
            source_work_batch_id=old.work_batch_id,
            outcome=p.outcome,
            returned_qty=q.counted_quantity,
            qty=p.quantity,
            idempotency_key=f"quality-return-part:{row.pk}",
            source_receipt_id=q.receipt_id if receipt else None,
            scrap_confirmed=p.scrap,
            request_id=request_id,
        )
