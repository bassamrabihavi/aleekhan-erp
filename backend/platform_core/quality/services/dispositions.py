"""The QC decision (N8-5 = DEC-150, employer card 2026-12-24 04:36 UTC, option (a)): quality divides the
submitted pieces into released, rework, held and scrap, never more than there are, and takes a decision
back only whole.

One transaction per command: our rows and the booking of Production under the same id (P08-INV-31), audit,
events and the stored answer. If one of them is refused, nothing remains. Locks: work order, all its batches,
the inspection, the release records, the permits (P08-INV-27); Production then finds its rows locked already.

* Another person than everybody who worked on the inspection decides (P08-INV-11, DEC-143), and Production
  refuses whoever submitted the pieces.
* A released line of the final gate has one grade, given by the pinned standard of the customer (DEC-019 Q3),
  and becomes one release record. A lower grade names its permit (Q1, Q6). A gate in the middle releases
  without both.
* DEC-149: an inspection that found a critical defect releases nothing, and whoever found it decides on no
  other inspection of the same pieces and takes none of these decisions back.
* After a critical defect every line names an open case (NCR) of the serial (``goods.case_opened``).
* Reworked pieces come back as a new submission of Production and are inspected again."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError
from platform_core.production import interfaces as production
from platform_core.production.refusals import R7

from .. import inputs, machines, pure
from ..commands import Command, Outcome, run
from ..product_models import (
    DispositionKind,
    DispositionSource,
    QualityDisposition,
    QualityDispositionLine,
    QualityDispositionReversal,
    QualityGradeResult,
    QualityInspection,
    QualityReleaseRecord,
)
from ..refusals import R8, error, refuse
from . import goods, inspections, records

RES: Final = "quality.disposition"
_LINE: Final = (
    "kind",
    "source",
    "quantity",
    "grade_id",
    "deviation_permit_id",
    "defect_id",
    "ncr_id",
    "note",
)
# Production's reason -> ours; any other refusal of Production goes out as it is
_FROM_PRODUCTION: Final[Mapping[str, R8]] = {
    R7.DECIDER_IS_SUBMITTER: R8.APPROVER_IS_MAKER,
    R7.DISPOSITION_EXCEEDS_UNDECIDED: R8.DISPOSITION_EXCEEDS_UNDECIDED,
    **dict.fromkeys(
        (
            R7.DISPOSITION_GOODS_RECEIVED,
            R7.DISPOSITION_REWORK_STARTED,
            R7.DISPOSITION_UNITS_MOVED,
            R7.REVERSAL_BREAKS_NEXT_OPERATION,
            R7.SCRAP_USED_BY_REPLACEMENT,
            R7.UNITS_HANDED_OVER,
            R7.WORK_ORDER_CLOSED,
        ),
        R8.DISPOSITION_IN_USE,
    ),
}


@contextmanager
def booked_by_production() -> Iterator[None]:
    try:
        yield
    except AleekhanError as exc:
        reason = _FROM_PRODUCTION.get(exc.errors[0].code) if exc.errors else None
        if reason is None:
            raise
        raise error(reason, field=exc.errors[0].field, detail="refused by production") from None


@dataclass(frozen=True)
class _Line:
    kind: str
    source: str
    quantity: int
    good: goods.Good | None  # a released line of the final gate
    defect: Any
    ncr_id: uuid.UUID | None
    note: str | None


def _lines(value: Any, *, final_gate: bool, serial_id: uuid.UUID) -> list[_Line]:
    rows = inputs.rows(value, "lines", _LINE)
    if not rows:
        refuse(R8.REQUIRED, field="lines")
    if len(rows) > goods.MAX_LINES:
        refuse(R8.INVALID, field="lines", detail=f"at most {goods.MAX_LINES} lines")
    out = []
    for n, r in enumerate(rows):
        at = f"lines[{n}]"
        kind = inputs.choice(r.get("kind"), f"{at}.kind", DispositionKind.values)
        source = inputs.choice(r.get("source"), f"{at}.source", DispositionSource.values)
        if (kind, source) == ("HOLD", "HELD"):
            refuse(R8.HELD_UNITS_ALREADY_HELD, field=f"{at}.source")
        qty = inputs.integer(r.get("quantity"), f"{at}.quantity")
        grade, permit = (
            r.get("grade_id"),
            inputs.optional_ident(r.get("deviation_permit_id"), f"{at}.deviation_permit_id"),
        )
        good = None
        if kind == "RELEASED" and final_gate:
            good = goods.Good(goods.grade_of(grade, f"{at}.grade_id"), qty, permit, at)
        elif kind == "RELEASED" and grade is not None:
            refuse(
                R8.QUALITY_GATE_NOT_FINAL, field=f"{at}.grade_id", detail="only the final gate gives a grade"
            )
        elif grade is not None or permit is not None:
            refuse(
                R8.INVALID, field=at, detail="only a released line of the final gate has a grade or a permit"
            )
        defect = r.get("defect_id")
        case = goods.case_of(r.get("ncr_id"), f"{at}.ncr_id", serial_id)
        out.append(
            _Line(
                kind,
                source,
                qty,
                good,
                None if defect is None else goods.product_defect(defect, f"{at}.defect_id"),
                case,
                inputs.optional_text(r.get("note"), f"{at}.note", 500),
            )
        )
    return out


def _fits(lines: list[_Line], undecided: int, held: int, covered: int) -> None:
    """P08-INV-06: a line takes at most what its source has, a decision at most what its inspection
    covered."""
    wanted: dict[str, int] = defaultdict(int)
    for ln in lines:
        wanted[ln.source] += ln.quantity
    if wanted["UNDECIDED"] > undecided or sum(wanted.values()) > covered:
        refuse(R8.DISPOSITION_EXCEEDS_UNDECIDED, field="lines")
    if wanted["HELD"] > held:
        refuse(R8.DISPOSITION_EXCEEDS_HELD, field="lines")


def final_grades(c: Command, i: QualityInspection, parts: list[goods.Good]) -> None:
    per_grade: dict[uuid.UUID, int] = defaultdict(int)
    for p in parts:
        per_grade[p.grade.pk] += p.quantity
    for grade_id, qty in sorted(per_grade.items()):
        c.add(
            QualityGradeResult,
            inspection=i,
            stage="FINAL",
            grade_id=grade_id,
            quantity=qty,
            recorded_by_id=c.by,
        )


def deciding(c: Command, i: QualityInspection, outcomes: list[str]) -> None:
    """What must hold before any decision on an inspection."""
    if i.status != "SUBMITTED":
        refuse(R8.INSPECTION_NOT_SUBMITTED, field="inspection_id")
    goods.decided_by_another(c, i)
    reason = pure.critical_refusal(goods.critical_found(i.pk), outcomes)
    if reason is not None:
        refuse(reason, detail="no piece is released on this inspection (DEC-149)")


def _event(c: Command, d: QualityDisposition, verb: str, event: str, reason: str) -> None:
    """A decision has no version of its own: the one of its inspection stands for it."""
    d.row_version = d.inspection.row_version  # type: ignore[attr-defined]
    payload = {
        "id": str(d.pk),
        "inspection_id": str(d.inspection_id),
        "qc_submission_id": str(d.qc_submission_id),
    }
    c.record(d, RES, verb, event, payload=payload, reason=reason)


def decide(
    caller: Caller,
    inspection_id: Any,
    *,
    lines: Any,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Pieces that no line names stay as they are; a later inspection covers them."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        i = inspections.found(inspection_id)
        if i.qc_submission is None:
            refuse(R8.INVALID, field="inspection_id", detail="a return has its own decision")
        sub = i.qc_submission
        wanted = _lines(lines, final_gate=sub.is_final_gate, serial_id=i.serial_id)
        inspections.lock_goods(c, i)
        i = c.versioned(QualityInspection, i.pk, expected_version)
        deciding(c, i, [ln.kind for ln in wanted])
        critical = goods.critical_seen(i)
        for n, ln in enumerate(wanted):
            if critical or goods.critical_code(ln.defect):
                goods.case_opened(ln.ncr_id, f"lines[{n}].ncr_id", serial_id=i.serial_id)
        assert i.open_quantity is not None
        _fits(wanted, *goods.open_quantity(sub.pk), i.open_quantity)
        good = [ln.good for ln in wanted if ln.good is not None]
        goods.releasable(c, i, [(g, sub.work_batch_id) for g in good])

        c.step(machines.INSPECTION, i, "DECIDED", decided_by_id=c.by, decided_at=Now())
        inspections.record(c, i, "decide", "decided", memo)
        final_grades(c, i, good)
        last = QualityDisposition.objects.filter(qc_submission=sub).aggregate(n=Max("sequence_no"))["n"] or 0
        d = c.add(
            QualityDisposition,
            inspection=i,
            qc_submission=sub,
            sequence_no=last + 1,
            note=memo,
            decided_by_id=c.by,
        )
        for no, ln in enumerate(wanted, 1):
            row = c.add(
                QualityDispositionLine,
                disposition=d,
                line_no=no,
                kind=ln.kind,
                source=ln.source,
                quantity=ln.quantity,
                grade_id=ln.good.grade.pk if ln.good else None,
                deviation_permit_id=ln.good.permit_id if ln.good else None,
                defect=ln.defect,
                ncr_id=ln.ncr_id,
                note=ln.note,
            )
            if ln.good is not None:
                records.create(
                    c,
                    origin="QC_DISPOSITION",
                    work_batch_id=sub.work_batch_id,
                    qc_submission=sub,
                    inspection=i,
                    disposition=d,
                    disposition_line=row,
                    good=ln.good,
                )
        _event(c, d, "decide", "recorded", memo)
        with booked_by_production():
            production.apply_quality_disposition(
                caller,
                qc_submission_id=sub.pk,
                disposition_id=d.pk,
                lines=[
                    {
                        "outcome": ln.kind,
                        "source": ln.source,
                        "qty": ln.quantity,
                        "defect_code": ln.defect.code if ln.defect else None,
                    }
                    for ln in wanted
                ],
                idempotency_key=f"quality-disposition:{d.pk}",
                request_id=request_id,
            )
        c.settle()
        return Outcome.of(i, disposition_id=str(d.pk))

    return run("decideQcDisposition", arguments, work)


def reverse(
    caller: Caller,
    disposition_id: Any,
    *,
    reason: Any,
    evidence_document_revision_ids: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The whole decision, with its release records (P08-INV-24); every piece goes back to where it came from.
    ``expected_version`` is the version of the inspection. Production refuses once the pieces moved on."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        d = inputs.exists(QualityDisposition, inputs.ident(disposition_id, "disposition_id"))
        owner = goods.owned("disposition", d.pk)
        files = inputs.files_of(caller, evidence_document_revision_ids, required=True, owner=owner)
        c.goods([d.qc_submission.work_batch_id])
        i = c.versioned(QualityInspection, d.inspection_id, expected_version)
        if QualityDispositionReversal.objects.filter(disposition=d).exists():
            refuse(R8.DISPOSITION_ALREADY_REVERSED, field="disposition_id")
        goods.decided_by_another(c, i)
        goods.pieces_came_back(c, d.qc_submission_id)
        of = QualityReleaseRecord.objects.filter(disposition=d).exclude(state="WITHDRAWN")
        held = c.lock_all(QualityReleaseRecord, of.values_list("pk", flat=True))
        if any(goods.in_use(r) for r in held.values()):
            refuse(R8.DISPOSITION_IN_USE, field="disposition_id", detail="its released goods moved on")
        records.take_back_all(c, held.values(), why)
        back = c.add(QualityDispositionReversal, disposition=d, reason=why, reversed_by_id=c.by)
        goods.add_evidence(c, files, disposition_reversal=back)
        d.inspection = i
        _event(c, d, "reverse", "reversed", why)
        with booked_by_production():
            production.reverse_quality_disposition(
                caller,
                disposition_id=d.pk,
                reversal_id=back.pk,
                reason=why,
                idempotency_key=f"quality-reversal:{back.pk}",
                request_id=request_id,
            )
        c.settle()
        return Outcome.of(i, disposition_id=str(d.pk), reversal_id=str(back.pk))

    return run("reverseQcDisposition", arguments, work)
