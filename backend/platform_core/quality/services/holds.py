"""Holds of released goods, and the hold state for the start of production (agreed with PHASE_07, discovery
4.1).

* A product hold stops one whole release record: nothing is received or shipped under it. Whoever may apply
  holds does so at once; another person, who did not inspect the goods either (INTERIM, REV-1296), lifts it
  (N8-5), and only after goods that were blocked under it are posted out.
* :func:`quality_hold_state` is a service call only, no HTTP operation. UNKNOWN blocks like ON_HOLD."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.production.models import QcSubmission, WorkBatch
from platform_core.warehouse.models import LotQualityStatus
from platform_core.warehouse.reads import lot_quality_status

from .. import inputs, machines
from ..commands import Command, Outcome, run
from ..models import NcrState, QualityNcr
from ..product_models import QualityBlockedGoodsDisposition, QualityProductHold, QualityReleaseRecord
from ..refusals import R8, refuse
from . import goods, records


class HoldState(StrEnum):
    CLEAR = "CLEAR"
    ON_HOLD = "ON_HOLD"
    UNKNOWN = "UNKNOWN"


_OF_LOT: Final[Mapping[str, HoldState]] = {
    LotQualityStatus.RELEASED: HoldState.CLEAR,
    LotQualityStatus.QUARANTINE: HoldState.ON_HOLD,
    LotQualityStatus.ON_HOLD: HoldState.ON_HOLD,
    LotQualityStatus.REJECTED: HoldState.ON_HOLD,
}


def quality_hold_state(
    caller: Caller, *, work_batch_id: Any = None, material_lot_id: Any = None
) -> HoldState:
    """CLEAR, ON_HOLD or UNKNOWN for exactly one batch or lot; never a reason text.

    Lot: the public read of PHASE_06 (``warehouse.reads``), with its permission ``qa.material_hold.read``.
    An active hold wins over a status that says released. An unknown lot is UNKNOWN.
    Batch: ON_HOLD while pieces of one of its submissions are held, one of its release records has an ACTIVE
    hold, or an inspection found a critical defect that no later inspection cleared (PROVISIONAL, DEC-149);
    otherwise CLEAR; an unknown batch is UNKNOWN. No permission of its own: Production asks after it checked
    its caller, and an operator who starts work has no right to read batches. The answer is what is committed
    now: a start that must not pass a decision holds the batch lock."""
    batch = inputs.optional_ident(work_batch_id, "work_batch_id")
    lot = inputs.optional_ident(material_lot_id, "material_lot_id")
    if (batch is None) == (lot is None):
        refuse(R8.INVALID, field="work_batch_id", detail="exactly one of batch and lot")
    if batch is not None:
        return _of_batch(batch)
    try:
        assert lot is not None
        facts = lot_quality_status(caller, material_lot_id=lot)
    except NotFound:
        return HoldState.UNKNOWN
    if facts.has_active_hold:
        return HoldState.ON_HOLD
    return _OF_LOT.get(facts.quality_status, HoldState.UNKNOWN)


def _of_batch(work_batch_id: uuid.UUID) -> HoldState:
    if not WorkBatch.objects.filter(pk=work_batch_id).exists():
        return HoldState.UNKNOWN
    submissions = QcSubmission.objects.filter(work_batch_id=work_batch_id).values_list("pk", flat=True)
    held = (
        QualityProductHold.objects.filter(
            status="ACTIVE", release_record__work_batch_id=work_batch_id
        ).exists()
        or any(goods.open_quantity(s)[1] for s in submissions)
        or goods.critical_batch(work_batch_id)
    )
    return HoldState.ON_HOLD if held else HoldState.CLEAR


# ------------------------------------------------------------------------------------------- product holds
def apply_hold(
    caller: Caller,
    *,
    release_record_id: Any,
    reason: Any,
    ncr_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        pk = inputs.ident(release_record_id, "release_record_id")
        first = inputs.exists(QualityReleaseRecord, pk)
        case = inputs.optional_ident(ncr_id, "ncr_id")
        if case is not None:
            ncr = inputs.exists(QualityNcr, case)
            if ncr.state == NcrState.CLOSED or ncr.serial_id not in (None, first.serial_id):
                refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="ncr_id", detail="closed, or of another serial")
        c.goods([first.work_batch_id])
        r = c.lock(QualityReleaseRecord, pk)
        if r.state == "WITHDRAWN":
            refuse(R8.RELEASE_RECORD_WITHDRAWN, field="release_record_id")
        if r.state == "ON_HOLD":
            refuse(R8.PRODUCT_ON_HOLD, field="release_record_id")
        c.step(machines.RELEASE, r, "ON_HOLD")
        h = c.create(QualityProductHold, release_record=r, reason=why, ncr_id=case, applied_by_id=c.by)
        goods.release_event(c, r, "hold", "held", why)
        records.hold_event(c, h, "apply", "applied", why)
        c.settle()
        return Outcome.of(h, release_record=r.state)

    return run("applyProductHold", arguments, work)


def release_hold(
    caller: Caller,
    product_hold_id: Any,
    *,
    note: Any,
    evidence_document_revision_ids: Any = (),
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        pk = inputs.ident(product_hold_id, "product_hold_id")
        of = inputs.exists(QualityProductHold, pk).release_record
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=False, owner=goods.owned("product_hold", pk)
        )
        c.goods([of.work_batch_id])
        r = c.lock(QualityReleaseRecord, of.pk)
        h = c.versioned(QualityProductHold, pk, expected_version)
        if h.status != "ACTIVE":
            refuse(R8.RELEASE_NOT_ON_HOLD, field="product_hold_id")
        if h.applied_by_id == c.by:
            refuse(R8.HOLD_RELEASED_BY_APPLIER, detail="another person lifts a hold")
        goods.outsider(c, r.inspection_id)
        if QualityBlockedGoodsDisposition.objects.filter(release_record=r, state="OPEN").exists():
            refuse(R8.BLOCKED_GOODS_STILL_OPEN, field="product_hold_id")
        c.step(machines.RELEASE, r, "ACTIVE")
        c.step(machines.HOLD, h, "RELEASED", released_by_id=c.by, released_at=Now(), release_note=memo)
        goods.add_evidence(c, files, product_hold=h)
        goods.release_event(c, r, "release_hold", "hold_released", memo)
        records.hold_event(c, h, "release", "released", memo)
        c.settle()
        return Outcome.of(h, release_record=r.state)

    return run("releaseProductHold", arguments, work)
