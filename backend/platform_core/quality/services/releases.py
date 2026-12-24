"""What the consuming phases read about a QC release record (REV-1300; WORK-AHEAD, connected nowhere yet).

A service call only, no HTTP operation and no permission of its own: the caller is another module inside its
own unit of work. Production receives finished goods under a record, PHASE_09 stores and ships them. Both ask
here, because their tables alone accept a withdrawn record and a part that was closed for receipt."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import connection

from platform_core.production.ports import QcRelease

from ..product_models import QualityReleaseRecord


@dataclass(frozen=True)
class ReleaseFacts:
    """``receivable_quantity``: what Production may still receive under the record; 0 unless it is ACTIVE.
    It leaves out what was received, returned, blocked, shipped under a permit or closed for receipt.
    ``disposition_id`` is ``None`` for goods that a customer sent back: Production never receives them."""

    release_record_id: uuid.UUID
    state: str
    disposition_id: uuid.UUID | None
    qc_submission_id: uuid.UUID
    work_batch_id: uuid.UUID
    quantity: int
    closed_for_receipt_quantity: int
    receivable_quantity: int


def release_facts(release_record_id: uuid.UUID, *, lock: bool = True) -> ReleaseFacts | None:
    """With ``lock`` the row stays locked until the end of the transaction. The caller already holds the work
    order and the batch (lock order P08-INV-27)."""
    rows = QualityReleaseRecord.objects.filter(pk=release_record_id)
    r = (rows.select_for_update(no_key=True) if lock else rows).first()
    if r is None:
        return None
    with connection.cursor() as cur:  # a new statement: it sees what was committed before the lock
        cur.execute("SELECT public.phase08_receivable(%s)", [r.pk])
        receivable = int(cur.fetchone()[0])
    return ReleaseFacts(
        r.pk,
        r.state,
        r.disposition_id,
        r.qc_submission_id,
        r.work_batch_id,
        r.quantity,
        r.closed_for_receipt_quantity,
        receivable,
    )


def qc_release(qc_release_id: uuid.UUID) -> QcRelease | None:
    """The answer of ``production.ports.QualityPort.qc_release``. A record without a decision of Production's
    submission (goods of a customer) is unknown there."""
    f = release_facts(qc_release_id)
    if f is None or f.disposition_id is None:
        return None
    return QcRelease(
        f.release_record_id,
        f.disposition_id,
        f.qc_submission_id,
        f.work_batch_id,
        state=f.state,
        receivable_qty=f.receivable_quantity,
    )
