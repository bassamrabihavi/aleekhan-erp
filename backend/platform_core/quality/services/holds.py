"""Holds of released goods, and the hold state for the start of production (agreed with PHASE_07, discovery
4.1).

* A product hold stops one whole release record: nothing is received or shipped under it. Whoever may apply
  holds does so at once; another person, who did not inspect the goods either (INTERIM, REV-1296), lifts it
  (N8-5), and only after goods that were blocked under it are posted out and a return for a wrong grade is
  decided (asked by PHASE_09, its notes section 36).
* :func:`quality_hold_state` is a service call only, no HTTP operation. UNKNOWN blocks like ON_HOLD."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, NotFound
from platform_core.production.models import WorkBatch
from platform_core.warehouse.models import LotQualityStatus
from platform_core.warehouse.reads import lot_quality_status

from .. import inputs, machines
from ..commands import Command, Outcome, run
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
    An active hold wins over a status that says released. An unknown lot is UNKNOWN, and so is every lot for a
    caller without that permission (REV-1338): his start is refused with a reason and never fails.
    Batch: ON_HOLD only while a critical defect holds it (DEC-149, ``goods.critical_batch``); otherwise
    CLEAR; an unknown batch is UNKNOWN. **Held pieces stop only themselves** (DEC-150): Production keeps them
    in a bucket of their own, from which only a decision takes them. An ACTIVE product hold stops its own
    release record: no receipt and no shipment (``releases``, 0805). No permission of its own: Production asks
    after it checked its caller, and an operator who starts work has no right to read batches. The answer is
    what is committed now: a start that must not pass a decision holds the batch lock."""
    batch = inputs.optional_ident(work_batch_id, "work_batch_id")
    lot = inputs.optional_ident(material_lot_id, "material_lot_id")
    if (batch is None) == (lot is None):
        refuse(R8.INVALID, field="work_batch_id", detail="exactly one of batch and lot")
    if batch is not None:
        return _of_batch(batch)
    try:
        assert lot is not None
        facts = lot_quality_status(caller, material_lot_id=lot)
    except (NotFound, AccessDenied):
        return HoldState.UNKNOWN
    if facts.has_active_hold:
        return HoldState.ON_HOLD
    return _OF_LOT.get(facts.quality_status, HoldState.UNKNOWN)


def _of_batch(work_batch_id: uuid.UUID) -> HoldState:
    if not WorkBatch.objects.filter(pk=work_batch_id).exists():
        return HoldState.UNKNOWN
    held = goods.critical_batch(work_batch_id)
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
        case = goods.case_of(ncr_id, "ncr_id", first.serial_id)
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
        goods.of_record(c, r)
        blocked = QualityBlockedGoodsDisposition.objects.filter(release_record=r)
        if blocked.filter(product_hold=h, ended_by_id=c.by).exists():  # INTERIM (REV-1341)
            refuse(R8.APPROVER_IS_MAKER, field="product_hold_id", detail="who ended blocked goods")
        if blocked.filter(state="OPEN").exists():
            refuse(R8.BLOCKED_GOODS_STILL_OPEN, field="product_hold_id")
        if goods.wrong_grade_open(r.pk):
            refuse(R8.GRADED_RETURN_STILL_OPEN, field="product_hold_id", detail="its goods wait for QC again")
        c.step(machines.RELEASE, r, "ACTIVE")
        c.step(machines.HOLD, h, "RELEASED", released_by_id=c.by, released_at=Now(), release_note=memo)
        goods.add_evidence(c, files, product_hold=h)
        goods.release_event(c, r, "release_hold", "hold_released", memo)
        records.hold_event(c, h, "release", "released", memo)
        c.settle()
        return Outcome.of(h, release_record=r.state)

    return run("releaseProductHold", arguments, work)
