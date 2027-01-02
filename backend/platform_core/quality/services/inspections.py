"""Product inspection (N8-5, N8-3): started by an inspector on a counted submission of Production or on the
counted goods of a return, recorded while it is DRAFT, submitted, and then decided by another person
(:mod:`.dispositions`, :mod:`.returns`).

* The inspector **names** the standard; the system never chooses one, because which revision a running order
  uses is DEC-019 Q5 (open). While the customer has one in force he must name one. Without a standard the
  goods can be held, reworked or scrapped, never graded.
* Every open piece is inspected unless the approved sampling table of the standard names a number (N8-3).
* The calibration state of an instrument is recorded as the register says; its effect is N8-7 (open).
* DEC-149: an inspection that found a critical defect is not cancelled, it is decided, also one of a return
  (REV-1333) and also when the entry was replaced by a new one while DRAFT; otherwise one person alone would
  end the hold or hide the finding.
* INTERIM: every write of the inspection raises its version, so nobody submits or decides on content that he
  has not seen, and whoever recorded something never decides (P08-INV-11)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.product_identity.models import Serial
from platform_core.production.models import MeasuringInstrument, QcSubmission

from .. import inputs, machines
from ..commands import Command, Outcome, run
from ..models import QualitySpecCharacteristic, QualitySpecRevision
from ..product_models import (
    InspectionKind,
    InspectionStatus,
    QualityGradeResult,
    QualityInspection,
    QualityInspectionDefect,
    QualityMeasurement,
    QualityReturnNoticeRecord,
    QualityReturnReinspection,
    VisualResult,
)
from ..refusals import R8, refuse
from . import goods, standards

RES: Final = "quality.inspection"
RETURN: Final = "quality.return_reinspection"
OPEN: Final = (InspectionStatus.DRAFT, InspectionStatus.SUBMITTED)


def record(c: Command, i: QualityInspection, verb: str, event: str, reason: str = "", **rel: str) -> Outcome:
    payload = {"id": str(i.pk), "serial_id": str(i.serial_id), "status": i.status}
    c.record(i, RES, verb, event, payload=payload, reason=reason)
    return Outcome.of(i, **rel)


def record_return(c: Command, q: QualityReturnReinspection, verb: str, event: str, reason: str = "") -> None:
    payload = {"id": str(q.pk), "serial_id": str(q.serial_id), "state": q.state}
    c.record(q, RETURN, verb, event, payload=payload, reason=reason)


def lock_goods(c: Command, i: QualityInspection) -> None:
    """The batches of the inspected goods; for a return those of its named release records."""
    if i.kind == InspectionKind.PRODUCT:
        assert i.qc_submission is not None
        c.goods([i.qc_submission.work_batch_id])
        return
    assert i.return_reinspection is not None
    c.goods(return_batches(i.return_reinspection))


def return_batches(q: QualityReturnReinspection) -> list[uuid.UUID]:
    named = QualityReturnNoticeRecord.objects.filter(notice_id=q.notice_id)
    return list(named.values_list("release_record__work_batch_id", flat=True))


def found(inspection_id: Any) -> QualityInspection:
    return inputs.exists(QualityInspection, inputs.ident(inspection_id, "inspection_id"))


def _draft(
    c: Command, inspection_id: Any, expected: int | None = None, *, versioned: bool
) -> QualityInspection:
    pk = inputs.ident(inspection_id, "inspection_id")
    i = c.versioned(QualityInspection, pk, expected) if versioned else c.lock(QualityInspection, pk)
    if i.status != InspectionStatus.DRAFT:
        refuse(R8.INSPECTION_NOT_DRAFT, field="inspection_id")
    return i


# ------------------------------------------------------------------------------------------- start
def _start(
    c: Command, spec_revision_id: Any, sample_size: Any, note: Any, serial_id: uuid.UUID, **of: Any
) -> Any:
    spec = inputs.optional_ident(spec_revision_id, "spec_revision_id")
    plan = None
    if spec is not None:
        rev = QualitySpecRevision.objects.select_related("sample_plan_revision").filter(pk=spec).first()
        if rev is None or rev.status != "APPROVED":
            refuse(R8.NO_APPROVED_SPEC, field="spec_revision_id")
        table = rev.sample_plan_revision
        plan = table if table is not None and table.status == "APPROVED" else None
    elif standards.product_standard_in_force(Serial.objects.get(pk=serial_id)):
        # the system does not choose it (DEC-019 Q5, open), but nobody starts without it by mistake
        refuse(
            R8.REQUIRED,
            field="spec_revision_id",
            detail="an approved standard of this customer is in force: name the revision to inspect by",
        )
    want = goods.required_grade(serial_id)
    if want is None:
        refuse(R8.REQUIRED_GRADE_NOT_MAPPED, detail="the serial has no order line")
    return c.create(
        QualityInspection,
        inspection_no=inputs.document_number("QI"),
        serial_id=serial_id,
        spec_revision_id=spec,
        sample_plan_revision=plan,
        sample_size=inputs.optional_integer(sample_size, "sample_size"),
        note=inputs.optional_text(note, "note", 1000),
        required_grade_text=want.text,
        required_grade=want.grade,
        required_grade_mapping=want.mapping,
        required_order_version=want.order_version,
        **of,
    )


def start_product_inspection(
    caller: Caller,
    *,
    qc_submission_id: Any,
    spec_revision_id: Any = None,
    sample_size: Any = None,
    note: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        sub: QcSubmission = goods.submission_of(qc_submission_id)
        c.goods([sub.work_batch_id])
        if QualityInspection.objects.filter(qc_submission=sub, status__in=OPEN).exists():
            refuse(R8.INSPECTION_ALREADY_OPEN, field="qc_submission_id")
        if not sum(goods.open_quantity(sub.pk)):
            refuse(R8.SUBMISSION_NOTHING_OPEN, field="qc_submission_id")
        serial = sub.work_batch.serial_id
        i = _start(c, spec_revision_id, sample_size, note, serial, kind="PRODUCT", qc_submission=sub)
        return record(c, i, "start", "started")

    return run("startProductInspection", arguments, work)


def start_return_inspection(
    caller: Caller,
    *,
    return_reinspection_id: Any,
    spec_revision_id: Any = None,
    sample_size: Any = None,
    note: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        pk = inputs.ident(return_reinspection_id, "return_reinspection_id")
        c.goods(return_batches(inputs.exists(QualityReturnReinspection, pk)))
        q = c.lock(QualityReturnReinspection, pk)
        if q.state != "REQUESTED":
            refuse(
                R8.INSPECTION_ALREADY_OPEN if q.state == "IN_INSPECTION" else R8.RETURN_ALREADY_DECIDED,
                field="return_reinspection_id",
            )
        i = _start(c, spec_revision_id, sample_size, note, q.serial_id, kind="RETURN", return_reinspection=q)
        c.step(machines.RETURN, q, "IN_INSPECTION")
        record_return(c, q, "start", "started")
        c.settle()
        return record(c, i, "start", "started")

    return run("startReturnInspection", arguments, work)


# ------------------------------------------------------------------------------------------- content
def _judge(ch: QualitySpecCharacteristic, value: Decimal | None, visual: str | None) -> str:
    if ch.kind == "VISUAL":
        return "WITHIN" if visual == VisualResult.CONFORMING else "OUTSIDE"
    assert value is not None
    if ch.lower is None and ch.upper is None:
        return "NOT_JUDGED"
    low = ch.lower is not None and value < ch.lower
    high = ch.upper is not None and value > ch.upper
    return "OUTSIDE" if low or high else "WITHIN"


def _calibration(ch: QualitySpecCharacteristic, instrument: uuid.UUID | None) -> str:
    """The state of the register of today (Asia/Tehran), only recorded: what an invalid one means is N8-7."""
    if instrument is None:
        return "NOT_VERIFIED" if ch.instrument_required else "NOT_REQUIRED"
    today = "(statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date"
    return str(goods.sql(f"SELECT public.phase08_calibration_state(%s, {today})", instrument)[0])


def measured(
    spec_revision_id: uuid.UUID,
    characteristic_no: Any,
    value: Any,
    visual_result: Any,
    uom: Any,
    instrument_id: Any,
) -> dict[str, Any]:
    """One result, judged by the limits of the standard; the same for a product and for a lot."""
    no = inputs.integer(characteristic_no, "characteristic_no")
    ch = QualitySpecCharacteristic.objects.filter(
        spec_revision_id=spec_revision_id, characteristic_no=no
    ).first()
    if ch is None:
        refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="characteristic_no", detail="not in the standard")
    number = inputs.decimal(value, "value")
    look = None
    if ch.kind == "VISUAL":
        look = inputs.choice(visual_result, "visual_result", VisualResult.values)
        if number is not None:
            refuse(R8.INVALID, field="value", detail="a visual characteristic has no number")
    elif number is None:
        refuse(R8.REQUIRED, field="value")
    elif visual_result is not None:
        refuse(R8.INVALID, field="visual_result", detail="a measured characteristic has a number")
    if uom is not None and uom != ch.uom:
        refuse(R8.UNIT_MISMATCH, field="uom")
    tool = inputs.optional_ident(instrument_id, "instrument_id")
    if tool is not None:
        inputs.exists(MeasuringInstrument, tool)
    return {
        "characteristic": ch,
        "value": number,
        "visual_result": look,
        "uom": ch.uom,
        "instrument_id": tool,
        "instrument_calibration": _calibration(ch, tool),
        "judgement": _judge(ch, number, look),
    }


def record_measurement(
    caller: Caller,
    inspection_id: Any,
    *,
    characteristic_no: Any,
    sample_no: Any,
    value: Any = None,
    visual_result: Any = None,
    uom: Any = None,
    instrument_id: Any = None,
    supersedes_measurement_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Append-only: a wrong value is answered by one that names it."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        i = _draft(c, inspection_id, versioned=False)
        if i.spec_revision_id is None:
            refuse(R8.NO_APPROVED_SPEC, detail="the inspection was started without a standard")
        given = measured(i.spec_revision_id, characteristic_no, value, visual_result, uom, instrument_id)
        old = inputs.optional_ident(supersedes_measurement_id, "supersedes_measurement_id")
        m = c.add(
            QualityMeasurement,
            inspection=i,
            sample_no=inputs.integer(sample_no, "sample_no"),
            **given,
            supersedes_id=old,
            recorded_by_id=c.by,
        )
        c.update(i)
        return record(c, i, "measure", "measured", measurement_id=str(m.pk))

    return run("recordInspectionMeasurement", arguments, work)


def record_defect(
    caller: Caller,
    inspection_id: Any,
    *,
    defect_id: Any,
    quantity: Any,
    note: Any = None,
    evidence_document_revision_ids: Any = (),
    supersedes_inspection_defect_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """An approved code with its own severity (N8-2 = DEC-149); the inspector never chooses it."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        i = _draft(c, inspection_id, versioned=False)
        d = goods.product_defect(defect_id, "defect_id")
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=False, owner=goods.owned("inspection", i.pk)
        )
        row = c.add(
            QualityInspectionDefect,
            inspection=i,
            defect=d,
            severity=d.severity,
            quantity=inputs.integer(quantity, "quantity"),
            note=inputs.optional_text(note, "note", 1000),
            supersedes_id=inputs.optional_ident(
                supersedes_inspection_defect_id, "supersedes_inspection_defect_id"
            ),
            recorded_by_id=c.by,
        )
        goods.add_evidence(c, files, inspection_defect=row)
        c.update(i)
        return record(c, i, "note_defect", "defect_found", inspection_defect_id=str(row.pk))

    return run("recordInspectionDefect", arguments, work)


def attach_evidence(
    caller: Caller,
    inspection_id: Any,
    *,
    evidence_document_revision_ids: Any,
    note: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.optional_text(note, "note", 500) or ""
        i = _draft(c, inspection_id, expected_version, versioned=True)
        owner = goods.owned("inspection", i.pk)
        files = inputs.files_of(caller, evidence_document_revision_ids, required=True, owner=owner)
        goods.add_evidence(c, files, inspection=i)
        c.update(i)
        return record(c, i, "attach", "evidence_attached", memo)

    return run("attachInspectionEvidence", arguments, work)


# ------------------------------------------------------------------------------------------- end
def submit_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    inspected_quantity: Any,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The content is frozen. ``inspected_quantity``: how many pieces were looked at; the database compares it
    with what is open now and with the sampling table (N8-3)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        lock_goods(c, found(inspection_id))
        i = _draft(c, inspection_id, expected_version, versioned=True)
        if i.qc_submission_id is not None and not sum(goods.open_quantity(i.qc_submission_id)):
            refuse(R8.SUBMISSION_NOTHING_OPEN, field="inspection_id")
        c.update(i, inspected_quantity=inputs.integer(inspected_quantity, "inspected_quantity"))
        c.step(machines.INSPECTION, i, "SUBMITTED", inspected_by_id=c.by, submitted_at=Now())
        return record(c, i, "submit", "submitted", memo)

    return run("submitInspection", arguments, work)


def cancel_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Before the decision. The goods stay where they are: undecided, held or in the quarantine of the
    return."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        i = found(inspection_id)
        lock_goods(c, i)
        q = c.lock(QualityReturnReinspection, i.return_reinspection_id) if i.return_reinspection_id else None
        i = c.versioned(QualityInspection, i.pk, expected_version)
        if i.status not in OPEN:
            refuse(R8.STATE_NOT_ALLOWED, field="inspection_id", detail="decided or cancelled already")
        if goods.critical_ever(i.pk):
            refuse(
                R8.CRITICAL_DEFECT_HOLDS_WORK,
                field="inspection_id",
                detail="a critical defect was found: another person decides on the goods (DEC-149)",
            )
        c.step(
            machines.INSPECTION, i, "CANCELLED", cancelled_by_id=c.by, cancelled_at=Now(), cancel_reason=why
        )
        if q is not None:
            c.step(machines.RETURN, q, "REQUESTED")
            record_return(c, q, "cancel_inspection", "inspection_cancelled", why)
        c.settle()
        return record(c, i, "cancel", "cancelled", why)

    return run("cancelInspection", arguments, work)


# ------------------------------------------------------------------------------------------- proposal
def propose_grades(
    caller: Caller,
    inspection_id: Any,
    *,
    lines: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """How many pieces have which actual grade, in the eyes of the inspector. A new proposal replaces the one
    before it; the decision is made by another person."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        rows = inputs.rows(lines, "lines", ("grade_id", "quantity"))
        if not rows:
            refuse(R8.REQUIRED, field="lines")
        i = found(inspection_id)
        lock_goods(c, i)
        i = c.versioned(QualityInspection, i.pk, expected_version)
        if i.status not in OPEN:
            refuse(R8.STATE_NOT_ALLOWED, field="inspection_id", detail="decided or cancelled already")
        if i.qc_submission is not None and not i.qc_submission.is_final_gate:
            refuse(R8.QUALITY_GATE_NOT_FINAL, field="lines", detail="only the final gate gives a grade")
        parts = [
            goods.Good(
                goods.grade_of(r.get("grade_id"), f"lines[{n}].grade_id"),
                inputs.integer(r.get("quantity"), f"lines[{n}].quantity"),
                None,
                f"lines[{n}]",
            )
            for n, r in enumerate(rows)
        ]
        if len({p.grade.pk for p in parts}) != len(parts):
            refuse(R8.INVALID, field="lines", detail="a grade is listed twice")
        goods.graded_by_standard(i, parts)
        there = open_pieces(i)
        if sum(p.quantity for p in parts) > there:
            refuse(R8.QUANTITY_SUM_MISMATCH, field="lines", detail="more pieces than are open")
        no = QualityGradeResult.objects.filter(inspection=i, stage="PROPOSED").aggregate(n=Max("proposal_no"))
        for p in parts:
            c.add(
                QualityGradeResult,
                inspection=i,
                stage="PROPOSED",
                proposal_no=(no["n"] or 0) + 1,
                grade=p.grade,
                quantity=p.quantity,
                recorded_by_id=c.by,
            )
        c.update(i)
        return record(c, i, "propose_grades", "grades_proposed")

    return run("proposeActualGrades", arguments, work)


def open_pieces(i: QualityInspection) -> int:
    if i.qc_submission_id is not None:
        return sum(goods.open_quantity(i.qc_submission_id))
    assert i.return_reinspection is not None
    return int(i.return_reinspection.counted_quantity)
