"""What the store asks of Production (PHASE_07) and Quality (PHASE_08), and what it answers them. Always
through their service functions or their read-only database functions; none of their tables is written here.

Both sides book inside **our** transaction with their own right (REV-1005): the caller of a receipt also needs
``production.batch.read``, the caller of an issue also needs the right that Production asks for a decision of
Quality. A missing right refuses the whole command."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Final

from django.db import connection
from django.db.models import Sum

from platform_core.engine.errors import AleekhanError, NotFound
from platform_core.production import interfaces as production
from platform_core.quality.product_models import (
    QualityBlockedGoodsDisposition,
    QualityReleaseRecord,
    QualityReturnDispositionPart,
    QualityReturnReinspection,
)
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, permit_use, returns

from .delivery_models import DispatchReturn
from .refusals import R9, refuse
from .rules import left_per_release
from .stock_models import FgStockBalance, FgStockLedgerEntry

# their reason -> ours, for a refusal that another command caused between our check and theirs
THEIRS: Final = {
    "RECEIPT_EXCEEDS_RELEASED": R9.RECEIPT_EXCEEDS_RELEASE,
    "RECEIPT_EXCEEDS_FINISHED": R9.RECEIPT_EXCEEDS_RELEASE,
    "RECEIPT_REVERSED": R9.RECEIPT_ALREADY_RETURNED,
    R8.BLOCKED_GOODS_QUANTITY_EXCEEDED.value: R9.DISPOSITION_QTY_EXCEEDED,
    R8.RELEASE_RECORD_WITHDRAWN.value: R9.QC_RELEASE_NOT_ACTIVE,
    # the permit does not cover the goods any more, so their grade may not leave (INV-09-11)
    R8.DEVIATION_NOT_VALID.value: R9.GRADE_NOT_ELIGIBLE,
    R8.DEVIATION_DOES_NOT_MATCH.value: R9.GRADE_NOT_ELIGIBLE,
    R8.DEVIATION_QUANTITY_EXCEEDED.value: R9.GRADE_NOT_ELIGIBLE,
}


def number(sql: str, *values: Any) -> int:
    """One whole number of a database function."""
    with connection.cursor() as cur:
        cur.execute(f"SELECT {sql}", values)
        return int(cur.fetchone()[0] or 0)


def _translated(call: Callable[[], Any], field: str) -> None:
    """Run their call; what the user can understand of a refusal becomes our reason."""
    try:
        call()
    except AleekhanError as exc:
        for given in exc.errors:
            if given.code in THEIRS:
                refuse(THEIRS[given.code], field=field)
        raise


# ------------------------------------------------------------------------------------------- Production
def batch_left(work_batch_id: uuid.UUID) -> int:
    """Good output of the batch that is neither received nor sent to rework or scrap (INV-09-13)."""
    left = "public.phase07_finished(%s) - public.phase07_net_received(%s) - public.phase07_settled(%s, NULL)"
    return max(number(left, *[work_batch_id] * 3), 0)


def receivable(release: QualityReleaseRecord) -> int:
    """What can be received under the release now. The caller holds the order, its batches and the release."""
    under_release = number("public.phase08_receivable(%s)", release.pk)
    return max(min(under_release, batch_left(release.work_batch_id)), 0)


def book_receipt(cmd: Any, release: QualityReleaseRecord, receipt_id: uuid.UUID, qty: int) -> None:
    """Production books the receipt first (INV-09-13)."""
    _translated(
        lambda: production.apply_fg_receipt(
            cmd.caller,
            receipt_id=receipt_id,
            work_batch_id=release.work_batch_id,
            qc_submission_id=release.qc_submission_id,
            qc_release_id=release.pk,
            qty=qty,
            idempotency_key=f"fg-receipt:{receipt_id}",
            request_id=cmd.uow.ctx.request_id,
        ),
        "counted_qty",
    )


def take_receipt_back(cmd: Any, receipt_id: uuid.UUID, return_id: uuid.UUID, reason: str) -> None:
    """Production takes the whole receipt back, before our return exists: its reversal has the id of the
    return, and the commit refuses a reversal without one (``ck_dispatch_return_follows_reversal``)."""
    _translated(
        lambda: production.reverse_fg_receipt(
            cmd.caller,
            receipt_id=receipt_id,
            reversal_id=return_id,
            reason=reason,
            idempotency_key=f"fg-receipt-return:{return_id}",
            request_id=cmd.uow.ctx.request_id,
        ),
        "receipt_id",
    )


# ------------------------------------------------------------------------------------------- Identity
# PHASE_02 owns the serial status and offers no function for the states of the delivery yet; its guard refuses
# them (C9-6, C9-14). The integration puts its function here: (unit of work, serial id, target status). Notes
# section 30 say which edges it must allow.
SERIAL_STATUS: Callable[[Any, uuid.UUID, str], Any] | None = None


def serial_delivery(cmd: Any, serial_id: uuid.UUID, status: str) -> None:
    """Tell Identity what the quantities say: PARTIALLY_DELIVERED or CLOSED. Called at the end of every
    command that changes them, also when the status stays; the caller holds the order line. A re-opened serial
    must get PARTIALLY_DELIVERED back, or the pick refuses the replacement as SERIAL_NOT_SHIPPABLE."""
    if SERIAL_STATUS is not None:
        SERIAL_STATUS(cmd.uow, serial_id, status)


# ------------------------------------------------------------------------------------------- Quality
def hand_over(cmd: Any, disposition_id: uuid.UUID, total: int) -> None:
    """Tell Quality how many pieces of the decision have left the store altogether."""
    _translated(
        lambda: blocked.goods_issued(
            cmd.caller,
            blocked_goods_disposition_id=disposition_id,
            issued_quantity=total,
            request_id=cmd.uow.ctx.request_id,
        ),
        "qty",
    )


def free_in_store(release_id: uuid.UUID) -> int:
    """For Quality (PHASE_08 notes section 31): pieces of the release that lie in the good stock, are not
    picked for a shipment and are in no decision on blocked goods. It knows every departure, also those
    without a permit. The caller holds the release record, so the number stays true until his transaction
    ends."""
    return max(number("public.phase09_free_stock(%s)", release_id), 0)


def in_open_decision(release_id: uuid.UUID) -> bool:
    """Goods of the release wait for rework or scrap. Pieces cannot be told apart, so any open decision
    stops the return of a receipt (agreed with PHASE_08). The caller holds the release record."""
    return QualityBlockedGoodsDisposition.objects.filter(release_record=release_id, state="OPEN").exists()


def blocked_pieces_gone(disposition_id: uuid.UUID) -> bool:
    """For Quality (``endBlockedGoodsDisposition``): nothing of this decision can be posted out any more,
    because no piece of its release lies in the store. While one is here, also a picked one, the answer is
    no: it is issued first. The caller holds the release record."""
    of = QualityBlockedGoodsDisposition.objects.filter(pk=disposition_id)
    release = of.values_list("release_record_id", flat=True).first()
    if release is None:
        raise NotFound()
    return not FgStockBalance.objects.filter(qc_release=release, on_hand_qty__gt=0).exists()


def book_permit_use(cmd: Any, lines: list[dict[str, Any]]) -> None:
    """Every shipped piece of a release that names a permit (INV-09-11); Quality leaves the others out."""
    _translated(
        lambda: permit_use.book_use(cmd.caller, lines=lines, request_id=cmd.uow.ctx.request_id), "lines"
    )


def shipped_with(shipment_line_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """What left with a shipment line, whole pieces per release. It never changes."""
    left = FgStockLedgerEntry.objects.filter(kind="DISPATCH", shipment_line=shipment_line_id)
    rows = left.values("qc_release_id").annotate(n=Sum("qty")).order_by("qc_release_id")
    return {r["qc_release_id"]: int(r["n"]) for r in rows}


def shipped_under(back: DispatchReturn) -> list[dict[str, Any]] | None:
    """The ``shipped_quantities`` of the request for a counted return of shipped goods: what QC may decide
    under each release. Quality takes the number as given, so earlier returns of the line are subtracted here.
    ``None``: ask after QC has decided the earlier return (:func:`~.rules.left_per_release`).

    PREPARED, not passed: the function of Quality has no parameter for it yet (notes section 32 say what
    changes then). The caller holds the shipment, so no other return of the line is counted meanwhile."""
    assert back.shipment_line_id is not None and back.counted_qty
    others = DispatchReturn.objects.filter(shipment_line=back.shipment_line_id).exclude(pk=back.pk)
    ids = list(others.values_list("pk", flat=True))
    # First who waits, then what is decided: a decision between the two reads counts twice, never not at all.
    asked = QualityReturnReinspection.objects.filter(return_id__in=ids).exclude(state="DECIDED")
    waiting = list(asked.values_list("counted_quantity", flat=True))
    parts = QualityReturnDispositionPart.objects.filter(
        return_disposition__return_reinspection__return_id__in=ids
    )
    rows = parts.values("original_release_record_id").annotate(n=Sum("quantity")).order_by()
    decided = {r["original_release_record_id"]: int(r["n"]) for r in rows}
    left = left_per_release(shipped_with(back.shipment_line_id), decided, waiting, back.counted_qty)
    if left is None:
        return None
    return [{"release_record_id": pk, "quantity": n} for pk, n in left.items()]


def announce(cmd: Any, back: DispatchReturn, release_ids: list[uuid.UUID], qty: int) -> None:
    """Quality learns that goods are back or out of the store (P08-INV-23)."""
    _translated(
        lambda: returns.announce(
            cmd.caller,
            return_id=back.pk,
            release_record_ids=release_ids,
            received_quantity=qty,
            receipt_id=back.receipt_id,
            request_id=cmd.uow.ctx.request_id,
        ),
        "return_id",
    )


def ask_reinspection(cmd: Any, back: DispatchReturn) -> None:
    """The counted goods wait in quarantine for the decision of Quality."""
    _translated(
        lambda: returns.request_reinspection(
            cmd.caller,
            return_id=back.pk,
            origin=back.origin,
            counted_quantity=back.counted_qty,
            reason=back.reason,
            received_at=back.received_at,
            shipment_line_id=back.shipment_line_id,
            request_id=cmd.uow.ctx.request_id,
        ),
        "return_id",
    )


def nothing_arrived(cmd: Any, back: DispatchReturn) -> None:
    """The count found nothing: the notice of goods that left the store ends."""
    returns.counted_zero(cmd.caller, return_id=back.pk, request_id=cmd.uow.ctx.request_id)
