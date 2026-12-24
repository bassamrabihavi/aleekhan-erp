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

from platform_core.engine.errors import AleekhanError
from platform_core.production import interfaces as production
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked

from .refusals import R9, refuse

# their reason -> ours, for a refusal that another command caused between our check and theirs
THEIRS: Final = {
    "RECEIPT_EXCEEDS_RELEASED": R9.RECEIPT_EXCEEDS_RELEASE,
    "RECEIPT_EXCEEDS_FINISHED": R9.RECEIPT_EXCEEDS_RELEASE,
    R8.BLOCKED_GOODS_QUANTITY_EXCEEDED.value: R9.DISPOSITION_QTY_EXCEEDED,
}


def number(sql: str, *values: Any) -> int:
    """One whole number of a database function."""
    with connection.cursor() as cur:
        cur.execute(f"SELECT {sql}", values)
        return int(cur.fetchone()[0] or 0)


def _translated(call: Callable[[], Any], field: str) -> None:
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
