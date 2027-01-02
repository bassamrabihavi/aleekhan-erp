"""Goods in the store under a held release (P08-INV-25). They leave the store only on :func:`decide_blocked`;
PHASE_09 posts them out and tells :func:`goods_issued` how many, inside its own transaction. Exactly the
posted pieces then go to rework or scrap in Production (source STORE_BLOCKED, this decision). The hold cannot
be lifted while a decision is not posted out completely.

A decision covers at most what Quality can still see in the store (REV-1332) and what PHASE_09 has there
unpicked (:mod:`..ports`). Pieces can still be missing afterwards: :func:`end_blocked` ends the part that
cannot be posted out (REV-1341), and only when PHASE_09 says that no piece of the release lies there. It
books nothing: posted pieces stay posted, the ended ones get no release, no room and no rework, and the hold
stays its own step. PHASE_09 refuses to take a receipt back while pieces of it are in an open decision."""

from __future__ import annotations

import uuid
from typing import Any

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.production import interfaces as production

from .. import inputs, machines, ports
from ..commands import Command, Outcome, run
from ..product_models import (
    BlockedGoodsKind,
    QualityBlockedGoodsDisposition,
    QualityProductHold,
    QualityReleaseRecord,
)
from ..refusals import R8, refuse
from . import dispositions, goods, returns

RES = "quality.blocked_goods_disposition"


def _event(c: Command, b: QualityBlockedGoodsDisposition, verb: str, event: str, reason: str = "") -> None:
    payload = {"id": str(b.pk), "release_record_id": str(b.release_record_id), "state": b.state}
    c.record(b, RES, verb, event, payload=payload, reason=reason)


def decide_blocked(
    caller: Caller,
    *,
    product_hold_id: Any,
    kind: Any,
    quantity: Any,
    reason: Any,
    defect_id: Any = None,
    ncr_id: Any = None,
    scrap_confirmed: Any = False,
    release_record_id: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """``expected_version`` is the version of the **hold**: every decision raises it, so nobody decides on
    goods that another decision, which he has not seen, takes already (REV-1331).
    ``release_record_id``: the record that the caller means, when he names it beside its hold."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        what = inputs.choice(kind, "kind", BlockedGoodsKind.values)
        qty = inputs.integer(quantity, "quantity")
        scrap = what == BlockedGoodsKind.SCRAP
        if scrap and scrap_confirmed is not True:
            refuse(R8.SCRAP_NOT_CONFIRMED, field="scrap_confirmed", detail="scrap is final")
        defect = None if defect_id is None else goods.product_defect(defect_id, "defect_id")
        pk = inputs.ident(product_hold_id, "product_hold_id")
        of = inputs.exists(QualityProductHold, pk).release_record
        if inputs.optional_ident(release_record_id, "release_record_id") not in (None, of.pk):
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="product_hold_id", detail="a hold of another release")
        case = goods.case_of(ncr_id, "ncr_id", of.serial_id)
        c.goods([of.work_batch_id])
        r = c.lock(QualityReleaseRecord, of.pk)
        h = c.versioned(QualityProductHold, pk, expected_version)
        if h.status != "ACTIVE":
            refuse(R8.RELEASE_NOT_ON_HOLD, field="product_hold_id")
        goods.of_record(c, r)
        if goods.critical_code(defect):
            goods.case_opened(case, "ncr_id", serial_id=r.serial_id)
        if qty > goods.in_store(r.pk):
            refuse(R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, field="quantity", detail="more than the store holds")
        free = ports.free_in_store(r.pk)  # None: PHASE_09 is not connected
        if free is not None and qty > free:
            refuse(R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, field="quantity", detail="the rest left or is picked")
        b = c.create(
            QualityBlockedGoodsDisposition,
            release_record=r,
            product_hold=h,
            kind=what,
            quantity=qty,
            defect=defect,
            ncr_id=case,
            reason=why,
            scrap_confirmed=scrap,
            decided_by_id=c.by,
        )
        c.update(h)
        _event(c, b, "decide", "decided", why)
        c.settle()
        return Outcome.of(b)

    return run("decideBlockedGoods", arguments, work)


def end_blocked(
    caller: Caller,
    blocked_goods_disposition_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """End the part that is not posted out and cannot be, because the pieces are not in the store. INTERIM
    (REV-1341): PHASE_09 confirms that nothing is there; not the person who decided, and nobody who
    inspected or handed in the pieces. The version is that of the decision, which every posting raises.
    Who ends it does not lift the hold (``holds``)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        pk = inputs.ident(blocked_goods_disposition_id, "blocked_goods_disposition_id")
        of = inputs.exists(QualityBlockedGoodsDisposition, pk)
        c.goods([of.release_record.work_batch_id])
        r = c.lock(QualityReleaseRecord, of.release_record_id)
        h = c.lock(QualityProductHold, of.product_hold_id)
        b = c.versioned(QualityBlockedGoodsDisposition, pk, expected_version)
        if b.decided_by_id == c.by:
            refuse(
                R8.APPROVER_IS_MAKER,
                field="blocked_goods_disposition_id",
                detail="another person ends the rest of a decision",
            )
        goods.of_record(c, r)
        if not ports.blocked_pieces_gone(b.pk):
            refuse(
                R8.BLOCKED_GOODS_STILL_IN_STORE,
                field="blocked_goods_disposition_id",
                detail="pieces of the release lie in the store: they are posted out first",
            )
        c.step(machines.BLOCKED, b, "ENDED", ended_by_id=c.by, ended_at=Now(), end_reason=why)
        c.update(h)
        _event(c, b, "end", "ended", why)
        c.settle()
        return Outcome.of(b)

    return run("endBlockedGoodsDisposition", arguments, work)


def goods_issued(
    caller: Caller,
    *,
    blocked_goods_disposition_id: Any,
    issued_quantity: Any,
    request_id: uuid.UUID | None = None,
) -> str:
    """``issued_quantity``: how many pieces PHASE_09 has posted out **altogether**, so a repetition changes
    nothing. The caller needs ``quality.blocked_goods.hand_over`` and ``production.batch.read``
    (Production asks). Returns the state."""
    total = inputs.integer(issued_quantity, "issued_quantity")
    pk = inputs.ident(blocked_goods_disposition_id, "blocked_goods_disposition_id")

    def work(c: Command) -> tuple[str, bool]:
        of = inputs.exists(QualityBlockedGoodsDisposition, pk).release_record
        c.goods([of.work_batch_id])
        c.lock(QualityReleaseRecord, of.pk)
        b = c.lock(QualityBlockedGoodsDisposition, pk)
        if total == b.issued_quantity:
            return b.state, False
        if b.state == "ENDED":
            refuse(R8.STATE_NOT_ALLOWED, field="blocked_goods_disposition_id", detail="the rest was ended")
        if not b.issued_quantity < total <= b.quantity:
            refuse(R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, field="issued_quantity")
        now = total - b.issued_quantity
        if total == b.quantity:
            c.step(machines.BLOCKED, b, "ISSUED", issued_quantity=total)
        else:
            c.update(b, issued_quantity=total)
        _event(c, b, "issue", "issued")
        with dispositions.booked_by_production():
            production.open_returned_goods_rework(
                caller,
                source_kind="STORE_BLOCKED",
                source_id=b.pk,
                serial_id=of.serial_id,
                source_work_batch_id=of.work_batch_id,
                outcome=b.kind,
                returned_qty=b.quantity,
                qty=now,
                idempotency_key=f"quality-blocked:{b.pk}:{total}",
                scrap_confirmed=b.scrap_confirmed,
                request_id=request_id,
            )
        c.settle()
        return b.state, True

    return returns.joined(caller, "goodsIssued", request_id, work)
