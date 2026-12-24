"""QC release records after the decision: withdraw and correct (N8-5). Grade and quantity never change; a
record is withdrawn and, for another grade, replaced by new ones for exactly the same pieces.

* Only while nothing is received under the record and no return, permit use or decision on blocked goods names
  it (P08-INV-23, RELEASE_RECORD_IN_USE).
* **A part is received already:** the record must be held. Then the replacements cover pieces that are not
  received; that part of the old record is closed for receipt for ever, and the received part comes back as a
  return with the origin GRADE_ERROR.
* A record that was withdrawn alone can be corrected later, whole. Until then its pieces have no release:
  :func:`.product_reads.uncorrected` lists them.
* INTERIM (not an employer decision): a correction never gives a higher grade; that needs a new inspection."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.db.models.functions import Now

from platform_core.authz.policy import Caller

from .. import inputs, machines
from ..commands import Command, Outcome, run
from ..product_models import (
    QualityDispositionReversal,
    QualityInspection,
    QualityProductHold,
    QualityReleaseRecord,
)
from ..refusals import R8, refuse
from . import goods

MAX_REPLACEMENTS = 20


def hold_event(c: Command, h: QualityProductHold, verb: str, event: str, reason: str = "") -> None:
    payload = {"id": str(h.pk), "release_record_id": str(h.release_record_id), "status": h.status}
    c.record(h, "quality.product_hold", verb, event, payload=payload, reason=reason)


def create(
    c: Command, *, good: goods.Good, work_batch_id: uuid.UUID, inspection: QualityInspection, **values: Any
) -> QualityReleaseRecord:
    r = c.create(
        QualityReleaseRecord,
        work_batch_id=work_batch_id,
        serial_id=inspection.serial_id,
        inspection=inspection,
        grade=good.grade,
        deviation_permit_id=good.permit_id,
        quantity=good.quantity,
        unit_id=goods.unit_of(work_batch_id),
        released_by_id=c.by,
        **values,
    )
    goods.release_event(c, r, "create", "created")
    return r


def take_back_all(c: Command, records: Iterable[QualityReleaseRecord], why: str) -> None:
    """WITHDRAWN, each with its active hold. The caller checked the use and holds the locks of all records;
    the holds come after them in the lock order."""
    rows = list(records)
    of = QualityProductHold.objects.filter(release_record__in=rows, status="ACTIVE")
    holds = c.lock_all(QualityProductHold, of.values_list("pk", flat=True))
    for r in rows:
        c.step(
            machines.RELEASE, r, "WITHDRAWN", withdrawn_by_id=c.by, withdrawn_at=Now(), withdrawal_reason=why
        )
        goods.release_event(c, r, "withdraw", "withdrawn", why)
    for h in holds.values():
        c.step(machines.HOLD, h, "RECORD_WITHDRAWN")
        hold_event(c, h, "end", "ended_with_record", why)


def _locked(c: Command, release_record_id: Any, expected: int | None) -> QualityReleaseRecord:
    pk = inputs.ident(release_record_id, "release_record_id")
    c.goods([inputs.exists(QualityReleaseRecord, pk).work_batch_id])
    return c.versioned(QualityReleaseRecord, pk, expected)


def withdraw(
    caller: Caller,
    release_record_id: Any,
    *,
    reason: Any,
    evidence_document_revision_ids: Any = (),
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        r = _locked(c, release_record_id, expected_version)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=False, owner=goods.owned("release_record", r.pk)
        )
        if r.state == "WITHDRAWN":
            refuse(R8.RELEASE_RECORD_WITHDRAWN, field="release_record_id")
        goods.outsider(c, r.inspection_id)
        if goods.in_use(r):
            refuse(R8.RELEASE_RECORD_IN_USE, field="release_record_id")
        _not_split(r)
        take_back_all(c, [r], why)
        goods.add_evidence(c, files, release_record=r)
        c.settle()
        return Outcome.of(r)

    return run("withdrawReleaseRecord", arguments, work)


def _not_split(r: QualityReleaseRecord) -> None:
    """A part has a new record already and nothing is received under the old one any more. 0805 replaces a
    withdrawn record completely or not at all, and closes a part only behind a receipt: the rest is received
    first (or the whole decision reversed, if Production still allows it)."""
    if r.closed_for_receipt_quantity:
        refuse(R8.RELEASE_RECORD_IN_USE, field="release_record_id", detail="a part was replaced already")


def correct(
    caller: Caller,
    release_record_id: Any,
    *,
    reason: Any,
    evidence_document_revision_ids: Any,
    replacements: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The right grade, or several (module docstring). The replacements cover the withdrawn quantity
    exactly."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        parts = _replacements(replacements)
        total = sum(p.quantity for p in parts)
        r = _locked(c, release_record_id, expected_version)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=True, owner=goods.owned("release_record", r.pk)
        )
        goods.outsider(c, r.inspection_id)
        for p in parts:
            if p.grade.rank is not None and r.grade.rank is not None and p.grade.rank < r.grade.rank:
                refuse(R8.CORRECTION_GRADE_HIGHER, field=f"{p.at}.grade_id", detail="inspect the goods again")
        if QualityDispositionReversal.objects.filter(disposition_id=r.disposition_id).exists():
            refuse(R8.DISPOSITION_ALREADY_REVERSED, field="release_record_id", detail="decide the goods anew")
        partly = r.state == "ON_HOLD" and r.disposition_id is not None and goods.net_received(r.pk) > 0
        if not partly:
            _not_split(r)
        if r.state == "WITHDRAWN":
            if QualityReleaseRecord.objects.filter(replaces=r).exists():
                refuse(R8.RELEASE_RECORD_WITHDRAWN, field="release_record_id", detail="corrected already")
        elif not partly and goods.in_use(r):
            refuse(R8.RELEASE_RECORD_IN_USE, field="release_record_id")
        if not partly and total != r.quantity:
            refuse(R8.QUANTITY_SUM_MISMATCH, field="replacements", detail="exactly the withdrawn quantity")
        goods.add_evidence(c, files, release_record=r)
        if partly:
            c.update(r, closed_for_receipt_quantity=r.closed_for_receipt_quantity + total)
            goods.release_event(c, r, "close_part", "part_closed", why)
        elif r.state != "WITHDRAWN":
            take_back_all(c, [r], why)
        # the room of the old record is free on its permit by now
        goods.releasable(c, r.inspection, [(p, r.work_batch_id) for p in parts])
        made = [
            create(
                c,
                good=p,
                work_batch_id=r.work_batch_id,
                inspection=r.inspection,
                origin="CORRECTION",
                replaces=r,
                qc_submission_id=r.qc_submission_id,
                disposition_id=r.disposition_id,
                customer_return_id=r.customer_return_id,
            )
            for p in parts
        ]
        c.settle()
        return Outcome.of(r, **{f"replacement_{n}": str(x.pk) for n, x in enumerate(made, 1)})

    return run("correctReleaseRecord", arguments, work)


def _replacements(value: Any) -> list[goods.Good]:
    rows = inputs.rows(value, "replacements", ("grade_id", "quantity", "deviation_permit_id"))
    if not rows:
        refuse(R8.REQUIRED, field="replacements")
    if len(rows) > MAX_REPLACEMENTS:
        refuse(R8.INVALID, field="replacements", detail=f"at most {MAX_REPLACEMENTS} rows")
    out = []
    for n, x in enumerate(rows):
        at = f"replacements[{n}]"
        out.append(
            goods.Good(
                goods.grade_of(x.get("grade_id"), f"{at}.grade_id"),
                inputs.integer(x.get("quantity"), f"{at}.quantity"),
                inputs.optional_ident(x.get("deviation_permit_id"), f"{at}.deviation_permit_id"),
                at,
            )
        )
    return out
