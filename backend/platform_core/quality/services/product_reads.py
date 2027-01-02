"""Reads of the product part, for the later routes and for PHASE_09. Permission and scope as :mod:`.reads`;
they return rows and small records, no texts of grades or defects.

A figure here is a display: what binds is read again under the row locks of a command (QC-02)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from django.db.models import Exists, IntegerField, OuterRef, QuerySet, Sum
from django.db.models.expressions import RawSQL

from platform_core.authz.policy import Caller, can
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.models import Serial
from platform_core.product_identity.usecase import GLOBAL_RECORD, authorize
from platform_core.production.models import QcSubmission

from .. import inputs
from ..commands import Outcome
from ..lot_models import QualityLotDefect, QualityLotMeasurement
from ..models import QualityDeviationPermit, QualityGrade
from ..product_models import (
    QualityDeviationPermitUse,
    QualityDisposition,
    QualityDispositionLine,
    QualityDispositionReversal,
    QualityGradeResult,
    QualityInspection,
    QualityInspectionDefect,
    QualityMeasurement,
    QualityReleaseRecord,
    QualityReturnDisposition,
)
from ..pure import GoodsFacts, GradeAnswer, compare_grades, permit_refusal, remaining_quantity
from ..refusals import R8
from . import goods, inspections
from .reads import get_record, visible

INSPECTION_READ = "quality.inspection.read"
RELEASE_READ = "quality.release_status.read"
PRODUCT_INSPECTOR = "quality.actual_grade.propose"  # the right that only who inspects products has
BATCH_READ = "production.batch.read"
INCOMING = "INCOMING"  # the kind of an inspection of a lot; a product has PRODUCT or RETURN


# ------------------------------------------------------------------------------------------- inspection
def measurements(caller: Caller, inspection_id: Any) -> QuerySet[QualityMeasurement]:
    i = get_record(caller, "inspection", inspection_id)
    return (
        QualityMeasurement.objects.select_related("characteristic")
        .filter(inspection=i)
        .order_by("recorded_at", "pk")
    )


def defects_found(caller: Caller, inspection_id: Any) -> QuerySet[QualityInspectionDefect]:
    i = get_record(caller, "inspection", inspection_id)
    return QualityInspectionDefect.objects.filter(inspection=i).order_by("recorded_at", "pk")


def replaced_criticals(caller: Caller, inspection_id: Any, *, kind: str = "inspection") -> list[uuid.UUID]:
    """Critical entries that the inspector replaced before he submitted. The decision page shows them: who
    decides confirms the replacement, and with it the end of the hold (REV-1344, DEC-149)."""
    i = get_record(caller, kind, inspection_id)
    of = ((), (i.pk,)) if kind == "lot_inspection" else ((i.pk,), ())
    return replaced_criticals_of(*of).get(i.pk, [])


def replaced_criticals_of(
    product_ids: Sequence[uuid.UUID], lot_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """The same for a page of inspections that the caller may read; no permission of its own."""
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    for model, ids in ((QualityInspectionDefect, product_ids), (QualityLotDefect, lot_ids)):
        rows: Any = model._default_manager
        later = rows.filter(supersedes_id=OuterRef("pk"))
        found = rows.filter(Exists(later), inspection_id__in=ids, severity="CRITICAL")
        for pk, of in found.order_by("recorded_at", "pk").values_list("pk", "inspection_id"):
            out.setdefault(of, []).append(pk)
    return out


def lot_measurements(caller: Caller, inspection_id: Any) -> QuerySet[QualityLotMeasurement]:
    i = get_record(caller, "lot_inspection", inspection_id)
    return (
        QualityLotMeasurement.objects.select_related("characteristic")
        .filter(inspection=i)
        .order_by("recorded_at", "pk")
    )


def lot_defects(caller: Caller, inspection_id: Any) -> QuerySet[QualityLotDefect]:
    i = get_record(caller, "lot_inspection", inspection_id)
    return QualityLotDefect.objects.filter(inspection=i).order_by("recorded_at", "pk")


@dataclass(frozen=True)
class GradeSheet:
    inspection_id: uuid.UUID
    open_quantity: int
    lines: tuple[QualityGradeResult, ...]  # the final grades, before the decision the newest proposal
    row_version: int
    unit: str
    proposed_by: uuid.UUID | None  # of the newest proposal; None: decided without one

    @property
    def ungraded_quantity(self) -> int:
        return max(0, self.open_quantity - sum(x.quantity for x in self.lines))


def actual_grades(caller: Caller, inspection_id: Any) -> GradeSheet:
    return grade_sheet(get_record(caller, "inspection", inspection_id))


def grade_sheet_after(out: Outcome) -> GradeSheet:
    return grade_sheet(QualityInspection.objects.get(pk=out.id))


def grade_sheet(i: QualityInspection) -> GradeSheet:
    """Also the answer of a command that was allowed; no permission of its own."""
    rows = QualityGradeResult.objects.filter(inspection=i).order_by("grade__rank", "pk")
    lines = tuple(rows.filter(stage="FINAL"))
    proposed = list(rows.filter(stage="PROPOSED"))
    newest = max((x.proposal_no for x in proposed), default=0)
    last = tuple(x for x in proposed if x.proposal_no == newest)
    there = i.open_quantity if i.open_quantity is not None else inspections.open_pieces(i)
    of = i.qc_submission or i.return_reinspection
    unit = str(of.uom_id if isinstance(of, QcSubmission) else of.unit_id)
    by = last[0].recorded_by_id if last else None
    return GradeSheet(i.pk, there, lines or last, i.row_version, unit, by)


@dataclass(frozen=True)
class WaitingSubmission:
    submission: QcSubmission
    undecided: int
    held: int


def submissions_to_inspect(caller: Caller, *, limit: Any = 50, offset: Any = 0) -> list[WaitingSubmission]:
    """Submissions with undecided or held pieces, the oldest first."""
    authorize(caller, INSPECTION_READ)
    size, start = inputs.integer(limit, "limit"), inputs.integer(offset, "offset", low=0)
    # what production still holds at the gate for quality; the open quantity itself is our own formula
    rows = QcSubmission.objects.select_related("work_batch").order_by("transaction__recorded_at", "pk")
    out: list[WaitingSubmission] = []
    skipped = 0
    for sub in rows.iterator(chunk_size=200):
        undecided, held = goods.open_quantity(sub.pk)
        if not undecided + held:
            continue
        if skipped < start:
            skipped += 1
            continue
        out.append(WaitingSubmission(sub, undecided, held))
        if len(out) == min(size, 100):
            break
    return out


_LEFT = "(SELECT {} FROM public.phase08_open_quantity(production_qc_submission.id))"


def submissions(caller: Caller, *, open_only: bool = False) -> QuerySet[QcSubmission]:
    """Every submission with ``undecided_now`` and ``held_now``, counted by the database for each row, so that
    a page of 100 reads 100. ``open_only``: undecided or held pieces are left."""
    authorize(caller, INSPECTION_READ)
    rows = QcSubmission.objects.select_related("work_batch__serial").annotate(
        undecided_now=RawSQL(_LEFT.format("undecided"), (), output_field=IntegerField()),  # noqa: S611 - fixed
        held_now=RawSQL(_LEFT.format("held"), (), output_field=IntegerField()),  # noqa: S611 - fixed
    )
    if not open_only:
        return rows
    left = RawSQL(_LEFT.format("undecided + held"), (), output_field=IntegerField())  # noqa: S611 - fixed
    return rows.annotate(open_now=left).filter(open_now__gt=0)


def sees_numbers(caller: Caller) -> bool:
    """Whether the submissions show this caller the number of their batch and serial: who inspects products
    (DEC-189, PROVISIONAL), and who may read every batch in Production anyway. Nobody else learns a number
    here. Both rights count factory-wide only, as the list itself asks."""
    return any(can(caller, right, GLOBAL_RECORD) for right in (PRODUCT_INSPECTOR, BATCH_READ))


def inspections_of(
    caller: Caller,
    *,
    kind: str | None = None,
    status: str | None = None,
    serial_id: uuid.UUID | None = None,
    material_lot_id: uuid.UUID | None = None,
) -> tuple[QuerySet[Any], QuerySet[Any]]:
    """The inspections of products and those of lots; a filter that one cannot have leaves none of it."""
    of_products = visible(caller, "inspection")
    of_lots = visible(caller, "lot_inspection").select_related("material_lot")
    if kind is not None:
        of_products = of_products.filter(kind=kind)
        of_lots = of_lots if kind == INCOMING else of_lots.none()
    if status is not None:
        of_products, of_lots = of_products.filter(status=status), of_lots.filter(status=status)
    if serial_id is not None:
        of_products, of_lots = of_products.filter(serial_id=serial_id), of_lots.none()
    if material_lot_id is not None:
        of_products, of_lots = of_products.none(), of_lots.filter(material_lot_id=material_lot_id)
    return of_products, of_lots


def decision_on(caller: Caller, inspection_id: Any) -> Decision:
    """The decision on one inspection of products; 404 while there is none."""
    i = get_record(caller, "inspection", inspection_id)
    d = QualityDisposition.objects.filter(inspection=i).first()
    if d is None:
        raise NotFound()
    return decision(caller, d.pk)


@dataclass(frozen=True)
class Decision:
    disposition: QualityDisposition
    lines: tuple[QualityDispositionLine, ...]
    records: dict[uuid.UUID, uuid.UUID]  # line -> release record
    reversal: QualityDispositionReversal | None
    withdrawn_record_ids: tuple[uuid.UUID, ...]


def decision(caller: Caller, disposition_id: Any) -> Decision:
    authorize(caller, INSPECTION_READ)
    return decision_made(disposition_id)


def decision_made(disposition_id: Any) -> Decision:
    """Also the answer of a command that was allowed; no permission of its own."""
    d = inputs.exists(QualityDisposition, inputs.ident(disposition_id, "disposition_id"))
    of = QualityReleaseRecord.objects.filter(disposition=d)
    back = QualityDispositionReversal.objects.filter(disposition=d).first()
    return Decision(
        d,
        tuple(QualityDispositionLine.objects.filter(disposition=d).order_by("line_no")),
        dict(of.filter(disposition_line__isnull=False).values_list("disposition_line_id", "pk")),
        back,
        tuple(of.filter(state="WITHDRAWN").order_by("pk").values_list("pk", flat=True)) if back else (),
    )


# ------------------------------------------------------------------------------------------- release
def release_records(caller: Caller, *, awaiting_correction: bool | None = None) -> QuerySet[Any]:
    """``awaiting_correction``: only :func:`uncorrected`, or only the others."""
    rows = visible(caller, "release_record")
    if awaiting_correction is None:
        return rows
    waiting = uncorrected(caller).order_by().values("pk")
    return rows.filter(pk__in=waiting) if awaiting_correction else rows.exclude(pk__in=waiting)


def corrected(out: Outcome) -> list[QualityReleaseRecord]:
    """The record of a correction, then its replacements in their order; no permission of its own."""
    made = [out.related[f"replacement_{n}"] for n in range(1, len(out.related) + 1)]
    of = {str(r.pk): r for r in QualityReleaseRecord.objects.filter(pk__in=[out.id, *made])}
    return [of[pk] for pk in (str(out.id), *made)]


def return_decided(out: Outcome) -> QualityReturnDisposition:
    return QualityReturnDisposition.objects.get(pk=out.related["return_disposition_id"])


def blocked_goods(caller: Caller, release_record_id: Any) -> QuerySet[Any]:
    r = get_record(caller, "release_record", release_record_id)
    return visible(caller, "blocked_goods").filter(release_record=r)


def uncorrected(caller: Caller) -> QuerySet[QualityReleaseRecord]:
    """Records withdrawn alone whose decision stands: their pieces have no release until the correction."""
    authorize(caller, RELEASE_READ)
    replaced = QualityReleaseRecord.objects.filter(replaces_id=OuterRef("pk"))
    back = QualityDispositionReversal.objects.filter(disposition_id=OuterRef("disposition_id"))
    rows = QualityReleaseRecord.objects.filter(state="WITHDRAWN")
    return rows.filter(~Exists(replaced), ~Exists(back)).order_by("withdrawn_at", "pk")


@dataclass(frozen=True)
class Allowance:
    serial_id: uuid.UUID
    grade_id: uuid.UUID
    verdict: str
    active_released_quantity: int
    permit_remaining_quantity: int | None
    allowed_quantity: int
    permit_ids: tuple[uuid.UUID, ...]
    refusal: str | None
    computed_at: dt.datetime


@dataclass(frozen=True)
class ReleaseStatus:
    serial_id: uuid.UUID
    required: goods.Required
    active_quantity: int
    on_hold_quantity: int
    submission_held_quantity: int
    grades: tuple[Allowance, ...]
    computed_at: dt.datetime


def unit_of_serial(serial_id: Any) -> str:
    """The unit of its order line; 404 for a serial without one, of which no release exists."""
    unit = CustomerOrderLine.objects.filter(serial_id=serial_id).values_list("uom_id", flat=True).first()
    if unit is None:
        raise NotFound()
    return str(unit)


def _quantity(rows: QuerySet[QualityReleaseRecord]) -> int:
    n = rows.aggregate(n=Sum("quantity"), closed=Sum("closed_for_receipt_quantity"))
    return int(n["n"] or 0) - int(n["closed"] or 0)


def grade_allowance(caller: Caller, serial_id: Any, grade_id: Any) -> Allowance:
    """Is this grade allowed for this serial, and for how many pieces (DEC-019 Q1, Q6)? Unknown, unapproved,
    unranked or unmapped: REFUSED. Not a stock figure."""
    authorize(caller, RELEASE_READ)
    serial = inputs.exists(Serial, inputs.ident(serial_id, "serial_id"))
    grade = inputs.exists(QualityGrade, inputs.ident(grade_id, "grade_id"))
    return _allowance(serial.pk, grade)


def _allowance(serial_id: uuid.UUID, grade: QualityGrade) -> Allowance:
    now, required = db_now(), goods.required_grade(serial_id)
    want = goods.grade_facts(required.grade if required else None)
    active = QualityReleaseRecord.objects.filter(serial_id=serial_id, grade=grade, state="ACTIVE")
    released = _quantity(active)
    comparison = compare_grades(want, goods.grade_facts(grade))

    def answer(verdict: str, allowed: int, refusal: R8 | None = None, **over: Any) -> Allowance:
        room, ids = over.get("room"), tuple(over.get("ids", ()))
        why = None if refusal is None else refusal.value
        return Allowance(serial_id, grade.pk, verdict, released, room, allowed, ids, why, now)

    if comparison.answer == GradeAnswer.ALLOWED:
        return answer("ALLOWED_SAME_OR_HIGHER", released)
    if comparison.answer == GradeAnswer.REFUSED:
        return answer("REFUSED", 0, comparison.reason)
    fitting: dict[uuid.UUID, int] = {}
    covered = 0
    rows = QualityDeviationPermit.objects.filter(serial_id=serial_id, state="APPROVED", accepted_grade=grade)
    for p in rows.order_by("pk"):
        facts = goods.permit_facts(p)
        fits = []
        for r in active.filter(deviation_permit=p).select_related("inspection"):
            if permit_refusal(facts, _facts_of(r, want.id if want else None), now) is None:
                fits.append(r.pk)
        # a release that is still to come may use it too, when its serial and grades match
        if fits or _open_for_new(p, want.id if want else None, now):
            fitting[p.pk] = remaining_quantity(p.quantity, goods.permit_releases(p.pk))
        covered += _quantity(active.filter(pk__in=fits))
    if not fitting:
        return answer("REFUSED", 0, R8.DEVIATION_NOT_VALID)
    return answer("ALLOWED_BY_PERMIT", covered, room=sum(fitting.values()), ids=fitting)


def _facts_of(r: QualityReleaseRecord, required_grade_id: Any) -> GoodsFacts:
    return GoodsFacts(
        r.serial_id,
        str(r.unit_id),
        required_grade_id,
        r.grade_id,
        r.inspection.spec_revision_id,
        goods.package_of(r.work_batch_id),
    )


def _open_for_new(p: QualityDeviationPermit, required_grade_id: Any, now: dt.datetime) -> bool:
    return p.required_grade_id == required_grade_id and p.valid_from <= now < p.valid_to


def release_status(caller: Caller, serial_id: Any) -> ReleaseStatus:
    authorize(caller, RELEASE_READ)
    serial = inputs.exists(Serial, inputs.ident(serial_id, "serial_id"))
    required = goods.required_grade(serial.pk)
    if required is None:
        raise NotFound()
    of = QualityReleaseRecord.objects.filter(serial=serial)
    subs = QcSubmission.objects.filter(work_batch__serial=serial).values_list("pk", flat=True)
    grades = QualityGrade.objects.filter(pk__in=of.exclude(state="WITHDRAWN").values("grade")).order_by(
        "rank", "pk"
    )
    return ReleaseStatus(
        serial.pk,
        required,
        _quantity(of.filter(state="ACTIVE")),
        _quantity(of.filter(state="ON_HOLD")),
        sum(goods.open_quantity(s)[1] for s in subs),
        tuple(_allowance(serial.pk, g) for g in grades),
        db_now(),
    )


def permit_uses(caller: Caller, permit_id: Any) -> QuerySet[QualityDeviationPermitUse]:
    p = get_record(caller, "deviation_permit", permit_id)
    return (
        QualityDeviationPermitUse.objects.select_related("return_reinspection")
        .filter(permit=p)
        .order_by("booked_at", "pk")
    )
