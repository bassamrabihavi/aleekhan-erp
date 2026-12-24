"""Goods in the store under a held release (P08-INV-25). They leave the store only on :func:`decide_blocked`;
PHASE_09 posts them out and tells :func:`goods_issued` how many, inside its own transaction. Exactly the
posted pieces then go to rework or scrap in Production (source STORE_BLOCKED, this decision). The hold cannot
be lifted while a decision is not posted out completely."""

from __future__ import annotations

import uuid
from typing import Any

from platform_core.authz.policy import Caller
from platform_core.production import interfaces as production

from .. import inputs, machines
from ..commands import Command, Outcome, run
from ..models import QualityNcr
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
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        what = inputs.choice(kind, "kind", BlockedGoodsKind.values)
        qty = inputs.integer(quantity, "quantity")
        scrap = what == BlockedGoodsKind.SCRAP
        if scrap and scrap_confirmed is not True:
            refuse(R8.SCRAP_NOT_CONFIRMED, field="scrap_confirmed", detail="scrap is final")
        defect = None if defect_id is None else goods.product_defect(defect_id, "defect_id")
        case = inputs.optional_ident(ncr_id, "ncr_id")
        if case is not None:
            inputs.exists(QualityNcr, case)
        pk = inputs.ident(product_hold_id, "product_hold_id")
        of = inputs.exists(QualityProductHold, pk).release_record
        c.goods([of.work_batch_id])
        r = c.lock(QualityReleaseRecord, of.pk)
        h = c.lock(QualityProductHold, pk)
        if h.status != "ACTIVE":
            refuse(R8.RELEASE_NOT_ON_HOLD, field="product_hold_id")
        goods.outsider(c, r.inspection_id)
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
        _event(c, b, "decide", "decided", why)
        c.settle()
        return Outcome.of(b)

    return run("decideBlockedGoods", arguments, work)


def goods_issued(
    caller: Caller,
    *,
    blocked_goods_disposition_id: Any,
    issued_quantity: Any,
    request_id: uuid.UUID | None = None,
) -> str:
    """``issued_quantity``: how many pieces PHASE_09 has posted out **altogether**, so a repetition changes
    nothing. The caller needs the right of a quality decision in Production as well. Returns the state."""
    total = inputs.integer(issued_quantity, "issued_quantity")
    pk = inputs.ident(blocked_goods_disposition_id, "blocked_goods_disposition_id")

    def work(c: Command) -> tuple[str, bool]:
        of = inputs.exists(QualityBlockedGoodsDisposition, pk).release_record
        c.goods([of.work_batch_id])
        c.lock(QualityReleaseRecord, of.pk)
        b = c.lock(QualityBlockedGoodsDisposition, pk)
        if total == b.issued_quantity:
            return b.state, False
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
