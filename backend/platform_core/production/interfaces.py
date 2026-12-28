"""What Production offers to other phases (07.3 part B, discovery section 15).

PHASE_08 (Quality) and PHASE_09 (finished goods) call these inside their **own** transaction, before they
lock their release or stock rows: the lock order is work order, its batches, QC release, stock balance. A call
outside a transaction is a defect of the caller. If that transaction fails, the booking goes with it.

Who may give a disposition or book a receipt is a right of the calling phase, with its own record scope and
checks. So that a caller that forgets them fails closed (REV-1005), every write here needs both: the caller
sees the batch (``production.batch.read``; out of scope or unknown is "not found") and holds the right that
the connected phase names in its port (403). Nobody decides units that he submitted himself
(``DECIDER_IS_SUBMITTER``). For goods Quality blocked in the store, the person who decided and the person who
hands them over differ: the decision is read from Quality (``ports.goods_decision``) and compared with the
call.

Dispositions, their reversals, receipts and theirs are idempotent for ever on their own id, whatever the key;
returned goods on the key (``opening_key``), because one source may need several calls.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final, NoReturn

from django.db import connection
from django.db.models import Exists, OuterRef, QuerySet, Sum

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, EngineContractError, NotFound
from platform_core.engine.uow import UnitOfWork

from . import ports
from .book import Line, Outcome, Source, SourceKind
from .handed import keeps_handed
from .models import (
    FgReceiptMirror,
    ProductionPosting,
    QcDispositionEntry,
    QcDispositionReversal,
    QcSubmission,
    ReworkOrder,
    WorkBatch,
)
from .p7common import authorize, batch_scope, has_action, once, reason7, record7, text7, uuid7
from .refusals import R7, refuse
from .store import Info, Store

READ = "production.batch.read"


@dataclass(frozen=True)
class DispositionResult:
    disposition_id: uuid.UUID
    qc_submission_id: uuid.UUID
    work_batch_id: uuid.UUID
    transaction_id: uuid.UUID
    rework_order_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class DispositionReversalResult:
    disposition_id: uuid.UUID
    reversal_id: uuid.UUID
    work_batch_id: uuid.UUID
    transaction_id: uuid.UUID


@dataclass(frozen=True)
class ReceiptResult:
    receipt_id: uuid.UUID
    work_batch_id: uuid.UUID
    disposition_id: uuid.UUID
    qty: int
    transaction_id: uuid.UUID


@dataclass(frozen=True)
class ReturnedGoodsResult:
    work_batch_id: uuid.UUID
    source_work_batch_id: uuid.UUID
    rework_order_id: uuid.UUID | None  # None: scrapped at once
    transaction_id: uuid.UUID


def _inside() -> None:
    if not connection.in_atomic_block:
        raise EngineContractError("called by another phase inside its own transaction only")


def _batch(caller: Caller, work_batch_id: Any, *, field: str = "work_batch_id") -> WorkBatch:
    pk = uuid7(work_batch_id, field=field)
    authorize(caller, READ, batch_scope(pk))  # 403 before 404
    row = WorkBatch.objects.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    return row


def _may(caller: Caller, batch: WorkBatch, right: str) -> Callable[[], None]:
    """``right`` of the deciding phase; its record scope is checked there."""

    def check() -> None:
        has_action(caller, right)
        authorize(caller, READ, batch_scope(batch.pk))

    return check


def _not_the_submitter(decider: uuid.UUID | None, submissions: QuerySet[QcSubmission]) -> None:
    if submissions.filter(transaction__recorded_by_id=decider).exists():
        refuse(R7.DECIDER_IS_SUBMITTER, detail="who submitted the units does not decide them")


def _unknown(caller: Caller) -> NoReturn:
    authorize(caller, READ)
    raise NotFound()


# ------------------------------------------------------------------------------------------- quality
def _lines(lines: Any) -> list[Line]:
    if isinstance(lines, (str, bytes, Mapping)) or not isinstance(lines, Iterable):
        refuse(R7.INVALID, field="lines")
    out = []
    for i, ln in enumerate(lines):
        at = f"lines[{i}]"
        if not isinstance(ln, Mapping) or set(ln) - {"outcome", "source", "qty", "defect_code"}:
            refuse(R7.INVALID, field=at)
        if ln.get("outcome") not in Outcome.__members__:
            refuse(R7.INVALID, field=f"{at}.outcome")
        if ln.get("source") not in Source.__members__:
            refuse(R7.INVALID, field=f"{at}.source")
        code = text7(ln.get("defect_code"), field=f"{at}.defect_code", max_len=40)
        out.append(Line(Outcome(ln["outcome"]), Source(ln["source"]), ln.get("qty"), code or None))  # type: ignore[arg-type]
    return out


def _disposition_result(disposition_id: uuid.UUID) -> DispositionResult:
    row = QcDispositionEntry.objects.select_related("qc_submission", "ledger_entry").filter(
        disposition_id=disposition_id
    )[0]
    reworks = ReworkOrder.objects.filter(disposition_id=disposition_id).order_by("pk")
    return DispositionResult(
        disposition_id,
        row.qc_submission_id,
        row.qc_submission.work_batch_id,
        row.ledger_entry.transaction_id,
        tuple(reworks.values_list("pk", flat=True)),
    )


def apply_quality_disposition(
    caller: Caller,
    *,
    qc_submission_id: uuid.UUID,
    disposition_id: uuid.UUID,
    lines: Iterable[Mapping[str, Any]],
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> DispositionResult:
    """Quality decided units of a submission: released, rework, scrap or hold, each from undecided or held."""
    _inside()
    right = ports.quality_rights().decide
    has_action(caller, right)
    decision, wanted = uuid7(disposition_id, field="disposition_id"), _lines(lines)
    sub = QcSubmission.objects.filter(pk=uuid7(qc_submission_id, field="qc_submission_id")).first()
    if sub is None:
        _unknown(caller)
    batch = _batch(caller, sub.work_batch_id)
    store: list[Store] = []

    def known() -> DispositionResult | None:
        store.append(Store(batch.work_order_id))
        rows = QcDispositionEntry.objects.filter(disposition_id=decision)
        if not rows.exists():
            return None
        s = store[0]
        if decision not in s.book.dispositions:  # of another work order
            refuse(R7.DISPOSITION_CONTENT_DIFFERS, field="disposition_id")
        s.book.apply_disposition(s.submissions.index(sub.pk), decision, wanted)
        return _disposition_result(decision)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> DispositionResult:
        _not_the_submitter(caller.user_id, QcSubmission.objects.filter(pk=sub.pk))
        s = store[0]
        s.book.apply_disposition(s.submissions.index(sub.pk), decision, wanted)
        s.save(posting)
        out = _disposition_result(decision)
        record7(
            uow,
            "production.qc_submission",
            "dispose",
            "disposed",
            sub,
            {
                "qc_submission_id": sub.pk,
                "work_batch_id": batch.pk,
                "disposition_id": decision,
                "transaction_id": posting.pk,
            },
            after={"lines": [{"outcome": x.outcome, "source": x.source, "qty": x.qty} for x in wanted]},
        )
        for rework in ReworkOrder.objects.filter(pk__in=out.rework_order_ids).order_by("pk"):
            rework_opened(uow, rework)
        return out

    return once(
        caller,
        command="apply_quality_disposition",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "qc_submission_id": str(sub.pk),
            "disposition_id": str(decision),
            "lines": [[x.outcome, x.source, x.qty, x.defect_code] for x in wanted],
        },
        may=_may(caller, batch, right),
        known=known,
        act=act,
        again=lambda posting: _disposition_result(decision),
        request_id=request_id,
    )


def rework_opened(uow: UnitOfWork, rework: ReworkOrder) -> None:
    record7(
        uow,
        "production.rework",
        "open",
        "opened",
        rework,
        {"rework_order_id": rework.pk, "qc_submission_id": rework.qc_submission_id},
        after={"qty": rework.qty, "origin": str(rework.origin)},
    )


def reverse_quality_disposition(
    caller: Caller,
    *,
    disposition_id: uuid.UUID,
    reversal_id: uuid.UUID,
    reason: str,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> DispositionReversalResult:
    """Quality takes a whole disposition back; every unit goes back to where it came from."""
    _inside()
    right = ports.quality_rights().reverse
    has_action(caller, right)
    decision, reversal = (
        uuid7(disposition_id, field="disposition_id"),
        uuid7(reversal_id, field="reversal_id"),
    )
    why = reason7(reason)
    line = QcDispositionEntry.objects.select_related("qc_submission").filter(disposition_id=decision).first()
    if line is None:
        _unknown(caller)
    batch = _batch(caller, line.qc_submission.work_batch_id)
    first = line.ledger_entry_id
    result = DispositionReversalResult

    def known() -> DispositionReversalResult | None:
        row = QcDispositionReversal.objects.filter(reversal_id=reversal).first()
        if row is None:
            return None
        if (row.disposition_id, row.reason) != (decision, why):
            refuse(R7.DISPOSITION_CONTENT_DIFFERS, field="reversal_id")
        return result(decision, reversal, batch.pk, row.transaction_id)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> DispositionReversalResult:
        _not_the_submitter(caller.user_id, QcSubmission.objects.filter(pk=line.qc_submission_id))
        s = Store(batch.work_order_id)
        i, o = s.place(line.qc_submission.batch_operation_id)
        with keeps_handed(s, i, o):
            s.book.reverse_disposition(decision, reversal, why)
        s.save(posting)
        of = QcDispositionEntry.objects.select_related("ledger_entry").get(ledger_entry_id=first)
        reversed_event(uow, posting, of.ledger_entry.transaction_id, batch.pk, why)
        return result(decision, reversal, batch.pk, posting.pk)

    return once(
        caller,
        command="reverse_quality_disposition",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={"disposition_id": str(decision), "reversal_id": str(reversal), "reason": why},
        may=_may(caller, batch, right),
        known=known,
        act=act,
        again=lambda posting: result(decision, reversal, batch.pk, posting.pk),
        request_id=request_id,
    )


def reversed_event(
    uow: UnitOfWork, posting: ProductionPosting, old: uuid.UUID, work_batch_id: uuid.UUID, reason: str
) -> None:
    record7(
        uow,
        "production.quantity_ledger",
        "reverse",
        "reversed",
        posting,
        {"transaction_id": posting.pk, "reversed_transaction_id": old, "work_batch_id": work_batch_id},
        reason=reason,
    )


# ------------------------------------------------------------------------------------------- finished goods
def _receipt_result(row: FgReceiptMirror) -> ReceiptResult:
    return ReceiptResult(row.receipt_id, row.work_batch_id, row.disposition_id, row.qty, row.transaction_id)


def apply_fg_receipt(
    caller: Caller,
    *,
    receipt_id: uuid.UUID,
    work_batch_id: uuid.UUID,
    qc_submission_id: uuid.UUID,
    qc_release_id: uuid.UUID,
    qty: int,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> ReceiptResult:
    """Finished goods received units of a release. The disposition behind the release is read from Quality."""
    _inside()
    right = ports.receipt_rights().receive
    has_action(caller, right)
    receipt = uuid7(receipt_id, field="receipt_id")
    submission = uuid7(qc_submission_id, field="qc_submission_id")
    release = uuid7(qc_release_id, field="qc_release_id")
    batch = _batch(caller, work_batch_id)

    def book(s: Store, disposition: uuid.UUID) -> None:
        if submission not in s.submissions:
            refuse(R7.QC_RELEASE_UNKNOWN, field="qc_release_id")
        at = s.submissions.index(submission)
        s.book.receive(receipt, s.batch_no(batch.pk), at, disposition, release, qty)

    def known() -> ReceiptResult | None:
        row = FgReceiptMirror.objects.filter(receipt_id=receipt).first()
        if row is None:
            return None
        if row.reversal_id is None and (row.work_batch_id, row.qc_submission_id) != (batch.pk, submission):
            refuse(R7.RECEIPT_CONTENT_DIFFERS, field="receipt_id")
        if row.reversal_id is not None:
            refuse(R7.RECEIPT_REVERSED, field="receipt_id")
        book(Store(batch.work_order_id), row.disposition_id)
        return _receipt_result(row)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReceiptResult:
        found = ports.qc_release(release)
        if found is None or (found.qc_submission_id, found.work_batch_id) != (submission, batch.pk):
            refuse(R7.QC_RELEASE_UNKNOWN, field="qc_release_id")
        if found.state != "ACTIVE":
            refuse(R7.STATE_NOT_ALLOWED, field="qc_release_id", detail="the release is held or withdrawn")
        if found.receivable_qty is not None and isinstance(qty, int) and qty > found.receivable_qty:
            refuse(R7.RECEIPT_EXCEEDS_RELEASED, field="qty")
        s = Store(batch.work_order_id)
        book(s, found.disposition_id)
        s.save(posting)
        row = FgReceiptMirror.objects.get(receipt_id=receipt)
        payload = {"receipt_id": receipt, "work_batch_id": batch.pk, "transaction_id": posting.pk}
        record7(uow, "production.fg_receipt", "book", "booked", row, payload, after={"qty": row.qty})
        return _receipt_result(row)

    return once(
        caller,
        command="apply_fg_receipt",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "receipt_id": str(receipt),
            "work_batch_id": str(batch.pk),
            "qc_submission_id": str(submission),
            "qc_release_id": str(release),
            "qty": qty,
        },
        may=_may(caller, batch, right),
        known=known,
        act=act,
        again=lambda posting: _receipt_result(FgReceiptMirror.objects.get(transaction=posting)),
        request_id=request_id,
    )


def reverse_fg_receipt(
    caller: Caller,
    *,
    receipt_id: uuid.UUID,
    reversal_id: uuid.UUID,
    reason: str,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> ReceiptResult:
    """A receipt is taken back whole. The transaction in the answer is that of the reversal."""
    _inside()
    right = ports.receipt_rights().reverse
    has_action(caller, right)
    receipt, reversal = uuid7(receipt_id, field="receipt_id"), uuid7(reversal_id, field="reversal_id")
    why = reason7(reason)
    row = FgReceiptMirror.objects.filter(receipt_id=receipt).first()
    if row is None:
        _unknown(caller)
    batch = _batch(caller, row.work_batch_id)

    def result(posting_id: uuid.UUID) -> ReceiptResult:
        return ReceiptResult(receipt, batch.pk, row.disposition_id, row.qty, posting_id)

    def known() -> ReceiptResult | None:
        old = FgReceiptMirror.objects.filter(reversal_id=reversal).first()
        if old is None:
            return None
        if (old.receipt_id, old.reversal_reason) != (receipt, why) or old.reversal_transaction_id is None:
            refuse(R7.RECEIPT_CONTENT_DIFFERS, field="reversal_id")
        return result(old.reversal_transaction_id)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReceiptResult:
        s = Store(batch.work_order_id)
        s.book.reverse_receipt(receipt, reversal, why)
        s.save(posting)
        now = FgReceiptMirror.objects.get(receipt_id=receipt)
        payload = {"receipt_id": receipt, "work_batch_id": batch.pk, "transaction_id": posting.pk}
        record7(uow, "production.fg_receipt", "reverse", "reversed", now, payload, reason=why)
        return result(posting.pk)

    return once(
        caller,
        command="reverse_fg_receipt",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={"receipt_id": str(receipt), "reversal_id": str(reversal), "reason": why},
        may=_may(caller, batch, right),
        known=known,
        act=act,
        again=lambda posting: result(posting.pk),
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- returned goods
#: these goods carry out a decision Quality made before; a customer return is decided by the call itself
DECIDED_BEFORE: Final = (SourceKind.STORE_BLOCKED, SourceKind.RECEIPT_REVERSED)


def _others(kind: SourceKind, source_id: uuid.UUID, order_id: uuid.UUID, returned: int, qty: int) -> None:
    """The limit per source id over other work orders. Their locks do not meet, so the source
    id has its own."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 707))", [f"{kind}:{source_id}"])
    rows = WorkBatch.objects.filter(source_kind=kind, source_id=source_id)
    used = rows.aggregate(n=Sum("planned_qty"))["n"] or 0
    elsewhere = rows.exclude(work_order_id=order_id)
    if elsewhere.exclude(returned_qty=returned).exists() or used + qty > returned:
        refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="qty")


def _decision(
    disposition: uuid.UUID, batch: WorkBatch, outcome: str, returned_qty: Any
) -> ports.GoodsDecision:
    """The row of Quality's decision this call carries out: the one of this outcome and source batch. Refused
    when it is not there, names another serial or is not in force. The rows together never exceed
    ``returned_qty``."""
    rows = ports.goods_decision(disposition)
    if not rows:
        refuse(R7.INVALID, field="source_id", detail="Quality knows no such decision")
    mine = [r for r in rows if (r.outcome, r.source_work_batch_id) == (outcome, batch.pk)]
    if len(mine) != 1 or (mine[0].disposition_id, mine[0].serial_id) != (disposition, batch.serial_id):
        refuse(R7.DISPOSITION_CONTENT_DIFFERS, field="source_id", detail="Quality decided something else")
    if not mine[0].in_force:
        refuse(R7.DISPOSITION_REVERSED, field="source_id")
    if sum(r.qty for r in rows) > returned_qty:
        refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="returned_qty")
    return mine[0]


def _within(decision: ports.GoodsDecision, qty: int) -> None:
    """One decision may be carried out in several calls, together never beyond its quantity, and of goods that
    lay in the store only what is posted out. Both ways goods reach a decision count together, whatever the
    single call names (REV-1215). The lock of the source batch is held."""
    of = WorkBatch.objects.filter(
        source_kind__in=DECIDED_BEFORE,
        source_id=decision.disposition_id,
        source_work_batch_id=decision.source_work_batch_id,
    )
    reworked = ReworkOrder.objects.filter(batch_operation__work_batch=OuterRef("pk"), origin="RETURNED_GOODS")
    same = of.filter(Exists(reworked) if decision.outcome == Outcome.REWORK else ~Exists(reworked))
    there = decision.qty if decision.posted is None else min(decision.qty, decision.posted)
    if (same.aggregate(n=Sum("planned_qty"))["n"] or 0) + qty > there:
        refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="qty")


def open_returned_goods_rework(
    caller: Caller,
    *,
    source_kind: str,
    source_id: uuid.UUID,
    serial_id: uuid.UUID,
    source_work_batch_id: uuid.UUID,
    outcome: str,
    returned_qty: int,
    qty: int,
    idempotency_key: str,
    source_receipt_id: uuid.UUID | None = None,
    scrap_confirmed: bool = False,
    request_id: uuid.UUID | None = None,
) -> ReturnedGoodsResult:
    """Goods that came back go to rework or scrap in a batch of their own.

    ``scrap_confirmed``: SCRAP cannot be taken back by any command, so the caller states that the person
    was asked; without it the call is refused (``SCRAP_NOT_CONFIRMED``).

    STORE_BLOCKED and RECEIPT_REVERSED carry out a decision of Quality (``source_id``): the caller needs its
    right to hand goods over, and "not your own submission" is asked of the person who decided. A
    CUSTOMER_RETURN names the return and no decision, so there the caller decides."""
    _inside()
    rights = ports.quality_rights()
    decided_before = source_kind in DECIDED_BEFORE
    right = rights.hand_over if decided_before else rights.decide
    if not right:
        raise AccessDenied("Quality names no right to hand goods over")
    has_action(caller, right)
    if source_kind not in SourceKind.__members__ or source_kind == SourceKind.ORDER:
        refuse(R7.INVALID, field="source_kind")
    if outcome not in (Outcome.REWORK, Outcome.SCRAP):
        refuse(R7.INVALID, field="outcome")
    kind, source = SourceKind(source_kind), uuid7(source_id, field="source_id")
    receipt = None if source_receipt_id is None else uuid7(source_receipt_id, field="source_receipt_id")
    batch = _batch(caller, source_work_batch_id, field="source_work_batch_id")
    if batch.serial_id != uuid7(serial_id, field="serial_id"):
        refuse(R7.INVALID, field="serial_id", detail="not the serial of the source batch")
    if outcome == Outcome.SCRAP and scrap_confirmed is not True:
        refuse(R7.SCRAP_NOT_CONFIRMED, field="scrap_confirmed", detail="scrap of returned goods is final")

    def result(posting: ProductionPosting) -> ReturnedGoodsResult:
        new = WorkBatch.objects.get(opening_key=posting.posting_key)
        rework = ReworkOrder.objects.filter(batch_operation__work_batch=new, origin="RETURNED_GOODS").first()
        return ReturnedGoodsResult(new.pk, batch.pk, None if rework is None else rework.pk, posting.pk)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReturnedGoodsResult:
        decision = _decision(source, batch, outcome, returned_qty) if decided_before else None
        if decision is None:
            case = ports.customer_return(source)
            if case is None or case.serial_id != batch.serial_id:
                refuse(R7.INVALID, field="source_id", detail="no such customer return of this serial")
            if case.returned_qty != returned_qty:
                refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="returned_qty")
        decider = caller.user_id if decision is None else decision.decided_by
        _not_the_submitter(decider, QcSubmission.objects.filter(work_batch=batch))
        s = Store(batch.work_order_id)
        s.book.open_returned_goods(
            kind,
            source,
            s.batch_no(batch.pk),
            Outcome(outcome),
            returned_qty=returned_qty,
            qty=qty,
            key=posting.posting_key,
            source_receipt=receipt,
        )
        if decision is not None:
            _within(decision, qty)
        _others(kind, source, batch.work_order_id, returned_qty, qty)
        s.save(posting, Info(opening_key=posting.posting_key))
        out = result(posting)
        record7(
            uow,
            "production.returned_goods",
            "open",
            "opened",
            WorkBatch.objects.get(pk=out.work_batch_id),
            {
                "work_batch_id": out.work_batch_id,
                "source_work_batch_id": batch.pk,
                "source_kind": str(kind),
                "source_id": source,
                "rework_order_id": out.rework_order_id,
            },
            after={
                "outcome": str(outcome),
                "qty": qty,
                "returned_qty": returned_qty,
                "decided_by": str(decider),
                "handed_over_by": str(caller.user_id),
            },
        )
        return out

    return once(
        caller,
        command="open_returned_goods_rework",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "source_kind": str(kind),
            "source_id": str(source),
            "source_work_batch_id": str(batch.pk),
            "outcome": str(outcome),
            "returned_qty": returned_qty,
            "qty": qty,
            "source_receipt_id": None if receipt is None else str(receipt),
        },
        may=_may(caller, batch, right),
        act=act,
        again=result,
        request_id=request_id,
    )
