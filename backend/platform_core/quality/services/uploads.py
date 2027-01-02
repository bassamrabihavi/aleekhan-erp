"""A file that an inspector or the quality manager brings himself (DEC-169 APPROVED (a), employer card
2027-01-02 07:19 UTC): only for a quality record that he works on or decides on.

The right ``quality.evidence.upload`` says who may bring files at all; this module says for which record,
under its row lock:

* who works on a record brings files while it is being written: the inspector of a draft, who requested a
  permit, who opened, contained or analysed a case or has an action in it, who put goods on hold;
* who decides on a record brings files while the decision is open. He holds the right of that decision and did
  not work on the record himself (DEC-143); MFA belongs to the decision, not to the file;
* afterwards nobody (409), and for a record of somebody else never (403 ``RECORD_NOT_YOURS``; 404 when he may
  not even read it).

Everything else is the documents module as for every other file (size, type, encryption, quarantine, virus
scan, audit): one **new** document that names this record as its owner. No document that exists is touched,
and the right opens none; what he may read and attach is unchanged (``files``, ``inputs.file_of``)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import partial
from typing import Any, Final

from platform_core.authz.policy import Caller, can, require_permission
from platform_core.documents import service as documents
from platform_core.documents.service import ReceivedFile
from platform_core.engine.errors import SelfApprovalForbidden
from platform_core.warehouse.reads import HOLD_READ

from .. import inputs
from ..commands import Command, Outcome, run
from ..common import DefectSeverity
from ..lot_models import QualityLotDefect, QualityLotInspection
from ..models import DeviationState, NcrState, QualityDeviationPermit, QualityNcr
from ..product_models import (
    InspectionStatus,
    ProductHoldStatus,
    QualityDisposition,
    QualityDispositionReversal,
    QualityInspection,
    QualityProductHold,
    QualityReleaseRecord,
    QualityReturnNoticeRecord,
    ReleaseState,
)
from ..refusals import R8, refuse
from . import goods
from .files import OWNER_TYPE
from .reads import get_record

RIGHT: Final = "quality.evidence.upload"
SENSITIVITY: Final = "S2"
TITLE: Final = {
    "ncr": "مدرک پرونده عدم انطباق",
    "deviation_permit": "مدرک مجوز انحراف",
    "inspection": "مدرک بازرسی محصول",
    "lot_inspection": "مدرک بازرسی مواد",
    "disposition": "مدرک برگرداندن تصمیم کیفیت",
    "release_record": "مدرک سابقه ترخیص",
    "product_hold": "مدرک توقف محصول",
}


def _store(
    c: Command, kind: str, record: Any, file: ReceivedFile, *, his: bool, closed: R8 | None
) -> Outcome:
    if not his:
        refuse(R8.RECORD_NOT_YOURS, field="file", detail="files only for a record you work on or decide on")
    if closed is not None:
        refuse(closed, field="file", detail="this record takes no more files")
    rev = documents.add_owned_document(
        c.uow,
        c.caller,
        file,
        document_type="quality_evidence",
        title_fa=TITLE[kind],
        sensitivity=SENSITIVITY,
        owner_entity_type=OWNER_TYPE[kind],
        owner_entity_id=str(record.pk),
    )
    c.uow.audit(
        action=RIGHT,
        resource_type=OWNER_TYPE[kind].replace("quality_", "quality.", 1),
        resource_id=str(record.pk),
        after={"document_revision_id": str(rev.pk), "sha256": file.sha256},
    )
    return Outcome(rev.pk, rev.scan_status, rev.row_version)


def _worked(function: str, record_id: uuid.UUID, person: uuid.UUID) -> bool:
    return bool(goods.sql(f"SELECT public.{function}(%s, %s)", record_id, person)[0])


def _may_decide(c: Command, i: Any) -> bool:
    """Who decides on this inspection is an outsider to **all** work on these goods, as the decision asks:
    also to another inspection of them that found a critical defect, and for returned goods to their first
    release (REV-1412)."""
    if isinstance(i, QualityLotInspection):
        of_lot = QualityLotInspection.objects.filter(material_lot_id=i.material_lot_id).exclude(
            status=InspectionStatus.CANCELLED
        )
        critical = QualityLotDefect.objects.filter(inspection__in=of_lot, severity=DefectSeverity.CRITICAL)
        others = {i.pk, *critical.values_list("inspection_id", flat=True)}
        return not any(_worked("phase08_worked_on_lot_inspection", pk, c.by) for pk in others)
    if not _outside(lambda: goods.decided_by_another(c, i)):
        return False
    if i.return_reinspection_id is None:
        return True
    left_with = QualityReleaseRecord.objects.filter(
        pk__in=QualityReturnNoticeRecord.objects.filter(notice=i.return_reinspection.notice_id).values(
            "release_record_id"
        )
    )
    return all(_outside(partial(goods.of_record, c, r)) for r in left_with)


def _outside(check: Callable[[], None]) -> bool:
    try:
        check()
    except SelfApprovalForbidden:
        return False
    return True


# ------------------------------------------------------------------------------------------- cases, permits
def upload_ncr_file(
    caller: Caller,
    ncr_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        case = c.lock(QualityNcr, get_record(caller, "ncr", ncr_id).pk)
        his = _worked("phase08_worked_on_case", case.pk, c.by) or can(caller, "quality.ncr.verify")
        closed = R8.STATE_NOT_ALLOWED if case.state == NcrState.CLOSED else None
        return _store(c, "ncr", case, file, his=his, closed=closed)

    return run("uploadNcrFile", arguments, work)


def upload_permit_file(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The consent of the customer, before the request is sent; then whoever approves it."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        p = c.lock(QualityDeviationPermit, get_record(caller, "deviation_permit", deviation_permit_id).pk)
        wrote = c.by == p.created_by_id or c.by in p.content_editors
        decides = not wrote and p.state != DeviationState.DRAFT and can(caller, "quality.deviation.approve")
        is_open = p.state == (DeviationState.DRAFT if wrote else DeviationState.SUBMITTED)
        closed = None if is_open else R8.STATE_NOT_ALLOWED
        return _store(c, "deviation_permit", p, file, his=wrote or decides, closed=closed)

    return run("uploadDeviationPermitFile", arguments, work)


# ------------------------------------------------------------------------------------------- inspections
def upload_inspection_file(
    caller: Caller,
    inspection_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Of products or of a material lot: the id tells which one. A lot also needs the right to see its holds,
    which keeps the inspector of products out of the material (REV-1370)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        pk = inputs.ident(inspection_id, "inspection_id")
        if QualityLotInspection.objects.filter(pk=pk).exists():
            require_permission(caller, HOLD_READ)
            model: Any = QualityLotInspection
            kind, decide = "lot_inspection", "quality.incoming_inspection.decide"
            function = "phase08_worked_on_lot_inspection"
        else:
            model = QualityInspection
            kind, decide = "inspection", "quality.qc_disposition.decide"
            function = "phase08_worked_on_inspection"
        i: Any = c.lock(model, get_record(caller, kind, pk).pk)
        worked = _worked(function, i.pk, c.by)
        decides = (
            not worked and i.status != InspectionStatus.DRAFT and can(caller, decide) and _may_decide(c, i)
        )
        is_open = i.status == (InspectionStatus.DRAFT if worked else InspectionStatus.SUBMITTED)
        closed = None if is_open else R8.INSPECTION_NOT_DRAFT
        return _store(c, kind, i, file, his=worked or decides, closed=closed)

    return run("uploadInspectionFile", arguments, work)


# ------------------------------------------------------------------------------------------- after a decision
def upload_disposition_file(
    caller: Caller,
    qc_disposition_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The evidence for taking the decision back. The decision itself is append-only, so the inspection is the
    row to lock, as :func:`dispositions.reverse` does."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        d: QualityDisposition = get_record(caller, "disposition", qc_disposition_id)
        i = c.lock(QualityInspection, d.inspection_id)
        his = can(caller, "quality.qc_disposition.reverse") and _outside(
            lambda: goods.decided_by_another(c, i)
        )
        back = QualityDispositionReversal.objects.filter(disposition=d).exists()
        closed = R8.DISPOSITION_ALREADY_REVERSED if back else None
        return _store(c, "disposition", d, file, his=his, closed=closed)

    return run("uploadDispositionFile", arguments, work)


def upload_release_file(
    caller: Caller,
    release_record_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The evidence of a withdrawal or a correction. A withdrawn record is corrected once more, so it stays
    open until that is done or its whole decision was taken back."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        r = c.lock(QualityReleaseRecord, get_record(caller, "release_record", release_record_id).pk)
        his = can(caller, "quality.release_record.withdraw") and _outside(lambda: goods.of_record(c, r))
        done = r.state == ReleaseState.WITHDRAWN and (
            QualityReleaseRecord.objects.filter(replaces=r).exists()
            or QualityDispositionReversal.objects.filter(disposition_id=r.disposition_id).exists()
        )
        closed = R8.RELEASE_RECORD_WITHDRAWN if done else None
        return _store(c, "release_record", r, file, his=his, closed=closed)

    return run("uploadReleaseRecordFile", arguments, work)


def upload_hold_file(
    caller: Caller,
    product_hold_id: Any,
    *,
    file: ReceivedFile,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        h = c.lock(QualityProductHold, get_record(caller, "product_hold", product_hold_id).pk)
        lifts = can(caller, "quality.product_hold.release")
        his = h.applied_by_id == c.by or (lifts and _outside(lambda: goods.of_record(c, h.release_record)))
        closed = None if h.status == ProductHoldStatus.ACTIVE else R8.RELEASE_NOT_ON_HOLD
        return _store(c, "product_hold", h, file, his=his, closed=closed)

    return run("uploadProductHoldFile", arguments, work)
