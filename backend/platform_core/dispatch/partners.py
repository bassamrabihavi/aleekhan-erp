"""What the store asks of Production (PHASE_07), Quality (PHASE_08) and Commercial (PHASE_02), and what
it answers them. Always through their service functions or their read-only database functions; none
of their tables is written here.

Both sides book inside **our** transaction with their own right (REV-1005): the caller of a receipt also needs
``production.batch.read``, the caller of an issue of blocked goods also that and
``quality.blocked_goods.hand_over``. A missing right refuses the whole command."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Final

from django.db import connection
from django.db.models import Sum

from platform_core.commercial.fulfilment import set_delivery_status
from platform_core.engine.errors import AleekhanError, NotFound
from platform_core.production import interfaces as production
from platform_core.quality.product_models import (
    QualityBlockedGoodsDisposition,
    QualityReleaseRecord,
)
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, permit_use, returns

from .delivery_models import DispatchReturn
from .refusals import R9, refuse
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
    # all returns of a shipment line together, or the pieces that can come back under the releases
    R8.RETURN_QUANTITY_EXCEEDED.value: R9.RETURN_EXCEEDS_DELIVERED,
    # Quality knows other facts of this return than we do; nothing that a person can enter differently
    R8.SUBJECT_REFERENCE_MISMATCH.value: R9.INVALID,
    R8.RELEASE_NOT_OF_RETURN.value: R9.INVALID,
    R8.RETURN_REQUEST_CONTENT_DIFFERS.value: R9.STATE_NOT_ALLOWED,
    R8.RETURN_ALREADY_DECIDED.value: R9.STATE_NOT_ALLOWED,
    R8.RELEASE_NOT_ON_HOLD.value: R9.STATE_NOT_ALLOWED,  # a wrong grade is counted while QC holds it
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


# --------------------------------------------------------------------------------- Identity, Commercial
def serial_delivery(cmd: Any, serial_id: uuid.UUID, status: str) -> None:
    """The serial and its order show what the quantities say: PARTIALLY_DELIVERED or CLOSED (C9-6, C9-14).
    Called at the end of every command that may change them, also when the status stays; the caller holds the
    order and its line. A re-opened serial gets PARTIALLY_DELIVERED back, so its replacement may leave."""
    set_delivery_status(cmd.uow, serial_id, status)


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
    """What left with a shipment line, whole pieces per release. It never changes: the ledger only grows
    and a line leaves once. No correction and no return is subtracted (Quality relies on it, notes s.36)."""
    left = FgStockLedgerEntry.objects.filter(kind="DISPATCH", shipment_line=shipment_line_id)
    rows = left.values("qc_release_id").annotate(n=Sum("qty")).order_by("qc_release_id")
    return {r["qc_release_id"]: int(r["n"]) for r in rows}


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
    """The counted goods wait in quarantine for the decision of Quality. Of shipped goods it also gets what
    left with the line per release: the plain numbers, also when an earlier return of the line used some.
    Quality subtracts those itself, at this request and at its decision (notes section 36)."""
    line = back.shipment_line_id
    _translated(
        lambda: returns.request_reinspection(
            cmd.caller,
            return_id=back.pk,
            origin=back.origin,
            counted_quantity=back.counted_qty,
            reason=back.reason,
            received_at=back.received_at,
            shipment_line_id=line,
            shipped_quantities=None if line is None else list(shipped_with(line).items()),
            request_id=cmd.uow.ctx.request_id,
        ),
        "counted_qty",
    )


def nothing_arrived(cmd: Any, back: DispatchReturn) -> None:
    """The count found nothing: the notice of goods that left the store ends."""
    _translated(
        lambda: returns.counted_zero(cmd.caller, return_id=back.pk, request_id=cmd.uow.ctx.request_id),
        "return_id",
    )
