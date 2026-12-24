"""Inspection of a material lot and the decision on it (N8-4 = DEC-151 APPROVED, option a: no lot leaves the
quarantine without a recorded inspection).

* The criteria are those of the one factory standard of the material that is in force when the inspection
  starts (employer, 2026-12-23 04:32 UTC). The system names it; a caller may only confirm it. Without one the
  lot can be kept or rejected, never released (INTERIM).
* The inspected quantity is recorded. There is no sample size: DEC-145 speaks of products only (INTERIM).
* The decider worked neither on the inspection (DEC-143) nor on one of this lot that found a critical defect;
  a critical defect holds the lot (DEC-149).
* After a critical finding every decision names an open case (NCR) of the lot (``goods.case_opened``). On the
  hold page of the warehouse nobody can name one, so the only open case of the lot is taken; without one, or
  with several, the page refuses.
* The hold belongs to the warehouse: the decision calls its ``release_quality_hold``, which needs the
  right ``qa.material_hold.release`` and another person than the one who applied the hold.
  :class:`HoldGuard` is what that service asks before it lifts any hold, also one that nobody released from
  here; the database (0807) says the same to every other writer.
* A grade is not recorded: the list of material grades is open (DEC-019 Q2).

Lock order: hold, lot, inspection. Whoever starts, ends or decides an inspection also needs the right to
see the holds of a lot (``qa.material_hold.read``), because the warehouse checks it itself."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.warehouse import holds as warehouse_holds
from platform_core.warehouse import reads as warehouse

from .. import inputs, machines
from ..commands import Command, Outcome, db_guard, run
from ..lot_models import (
    LotDisposition,
    QualityLotDefect,
    QualityLotEvidence,
    QualityLotInspection,
    QualityLotMeasurement,
)
from ..models import NcrState, QualityDefect, QualityNcr
from ..product_models import InspectionStatus
from ..refusals import R8, refuse
from . import goods, inspections, standards
from .returns import joined

RES: Final = "quality.lot_inspection"
OPEN: Final = inspections.OPEN
# what ``phase08_lot_release_refusal`` (0807) can answer for a submitted inspection -> reason of the decision
_REASON: Final = {
    "RELEASED_BY_INSPECTOR": R8.APPROVER_IS_MAKER,
    "CRITICAL_DEFECT": R8.CRITICAL_DEFECT_HOLDS_WORK,
    "INSPECTION_OUTDATED": R8.INSPECTION_OUTDATED,
    "NO_APPROVED_SPEC": R8.NO_APPROVED_SPEC,
    "MEASUREMENTS_INCOMPLETE": R8.MEASUREMENTS_INCOMPLETE,
    "MEASUREMENT_OUTSIDE_LIMITS": R8.MEASUREMENT_OUTSIDE_LIMITS,
}


def _record(
    c: Command, i: QualityLotInspection, verb: str, event: str, reason: str = "", **rel: str
) -> Outcome:
    payload = {"id": str(i.pk), "material_lot_id": str(i.material_lot_id), "status": i.status}
    c.record(i, RES, verb, event, payload=payload, reason=reason)
    return Outcome.of(i, **rel)


def _found(inspection_id: Any) -> QualityLotInspection:
    return inputs.exists(QualityLotInspection, inputs.ident(inspection_id, "inspection_id"))


def _draft(
    c: Command, inspection_id: Any, expected: int | None = None, *, versioned: bool
) -> QualityLotInspection:
    pk = inputs.ident(inspection_id, "inspection_id")
    i = c.versioned(QualityLotInspection, pk, expected) if versioned else c.lock(QualityLotInspection, pk)
    if i.status != InspectionStatus.DRAFT:
        refuse(R8.INSPECTION_NOT_DRAFT, field="inspection_id")
    return i


def _worked_on(inspection_id: uuid.UUID, person: uuid.UUID) -> bool:
    return bool(goods.sql("SELECT public.phase08_worked_on_lot_inspection(%s, %s)", inspection_id, person)[0])


def _release_refusal(lot_id: uuid.UUID, hold_id: uuid.UUID, person: uuid.UUID) -> str | None:
    """The one rule of DEC-151, asked before the decision is written (0807)."""
    row = goods.sql("SELECT public.phase08_lot_release_refusal(%s, %s, %s, false)", lot_id, hold_id, person)
    return None if row[0] is None else str(row[0])


def _critical_seen(lot_id: uuid.UUID) -> bool:
    """Since the lot was last released, also an entry that was replaced (0807)."""
    return bool(goods.sql("SELECT public.phase08_lot_critical_seen(%s)", lot_id)[0])


def _open_cases(lot_id: uuid.UUID) -> list[uuid.UUID]:
    of = QualityNcr.objects.filter(material_lot_id=lot_id).exclude(state=NcrState.CLOSED)
    return list(of.order_by("pk").values_list("pk", flat=True)[:2])


# ------------------------------------------------------------------------------------------- record
def start_incoming_inspection(
    caller: Caller,
    *,
    material_lot_id: Any,
    spec_revision_id: Any = None,
    note: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """For a lot with an ACTIVE hold. Each later hold and each lot that grew needs a new inspection."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        lot = warehouse.lock_lot(caller, material_lot_id=material_lot_id)
        if not lot.active_hold_ids:
            refuse(R8.LOT_HOLD_NOT_ACTIVE, field="material_lot_id", detail="the lot is not on hold")
        of_lot = QualityLotInspection.objects.filter(material_lot_id=lot.material_lot_id)
        if of_lot.filter(status__in=OPEN).exists():
            refuse(R8.INSPECTION_ALREADY_OPEN, field="material_lot_id")
        standard = standards.of_material(lot.material_id)
        named = inputs.optional_ident(spec_revision_id, "spec_revision_id")
        if named is not None and (standard is None or named != standard.pk):
            refuse(
                R8.NO_APPROVED_SPEC,
                field="spec_revision_id",
                detail="this is not the approved standard of the material that is in force now",
            )
        i = c.create(
            QualityLotInspection,
            inspection_no=inputs.document_number("QM"),
            material_lot_id=lot.material_lot_id,
            sequence_no=(of_lot.aggregate(n=Max("sequence_no"))["n"] or 0) + 1,
            spec_revision=standard,
            note=inputs.optional_text(note, "note", 1000),
        )
        return _record(c, i, "start", "started")

    return run("startIncomingInspection", arguments, work)


def record_lot_measurement(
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
            refuse(R8.NO_APPROVED_SPEC, detail="the material had no approved standard at the start")
        given = inspections.measured(
            i.spec_revision_id, characteristic_no, value, visual_result, uom, instrument_id
        )
        m = c.add(
            QualityLotMeasurement,
            inspection=i,
            sample_no=inputs.integer(sample_no, "sample_no"),
            **given,
            supersedes_id=inputs.optional_ident(supersedes_measurement_id, "supersedes_measurement_id"),
            recorded_by_id=c.by,
        )
        c.update(i)
        return _record(c, i, "measure", "measured", measurement_id=str(m.pk))

    return run("recordInspectionMeasurement", arguments, work)


def record_lot_defect(
    caller: Caller,
    inspection_id: Any,
    *,
    defect_id: Any,
    quantity: Any,
    note: Any = None,
    evidence_document_revision_ids: Any = (),
    supersedes_lot_defect_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """An approved code for materials with its own severity (DEC-149); the quantity is in the unit of the
    lot."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        i = _draft(c, inspection_id, versioned=False)
        d = _material_defect(defect_id)
        files = inputs.files_of(caller, evidence_document_revision_ids, required=False, owner=_owner(i))
        row = c.add(
            QualityLotDefect,
            inspection=i,
            defect=d,
            severity=d.severity,
            quantity=_quantity(quantity, "quantity"),
            note=inputs.optional_text(note, "note", 1000),
            supersedes_id=inputs.optional_ident(supersedes_lot_defect_id, "supersedes_lot_defect_id"),
            recorded_by_id=c.by,
        )
        _add_files(c, i, files, row)
        c.update(i)
        return _record(c, i, "note_defect", "defect_found", lot_defect_id=str(row.pk))

    return run("recordInspectionDefect", arguments, work)


def attach_lot_evidence(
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
        files = inputs.files_of(caller, evidence_document_revision_ids, required=True, owner=_owner(i))
        _add_files(c, i, files, None)
        c.update(i)
        return _record(c, i, "attach", "evidence_attached", memo)

    return run("attachInspectionEvidence", arguments, work)


def _owner(i: QualityLotInspection) -> inputs.Owner:
    return goods.owned("lot_inspection", i.pk)


def _add_files(c: Command, i: QualityLotInspection, files: Any, defect: QualityLotDefect | None) -> None:
    for f in files:
        with db_guard(field=goods.EVIDENCE):
            QualityLotEvidence.objects.create(
                inspection=i, lot_defect=defect, document_revision=f, added_by_id=c.by
            )


def _material_defect(value: Any) -> QualityDefect:
    d = inputs.exists(QualityDefect, inputs.ident(value, "defect_id"))
    if d.status != "APPROVED":
        refuse(R8.DEFECT_CODE_NOT_APPROVED, field="defect_id")
    if d.applies_to not in ("MATERIAL", "BOTH"):
        refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="defect_id", detail="a defect of products")
    return d


def _quantity(value: Any, field: str) -> Any:
    n = inputs.decimal(value, field)
    if n is None:
        refuse(R8.REQUIRED, field=field)
    if n <= 0:
        refuse(R8.INVALID, field=field, detail="more than zero")
    return n


# ------------------------------------------------------------------------------------------- end
def submit_lot_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    inspected_quantity: Any,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The content is frozen. ``inspected_quantity``: how much was looked at, as decimal text in the unit of
    the lot. The database writes which holds the inspection covers and how much lay in the lot."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        looked = _quantity(inspected_quantity, "inspected_quantity")
        lot = warehouse.lock_lot(caller, material_lot_id=_found(inspection_id).material_lot_id)
        i = _draft(c, inspection_id, expected_version, versioned=True)
        if not lot.active_hold_ids:
            refuse(R8.LOT_HOLD_NOT_ACTIVE, field="inspection_id", detail="the lot is not on hold any more")
        c.update(i, inspected_quantity=looked)
        c.step(machines.LOT_INSPECTION, i, "SUBMITTED", inspected_by_id=c.by, submitted_at=Now())
        return _record(c, i, "submit", "submitted", memo)

    return run("submitInspection", arguments, work)


def cancel_lot_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only a draft without a critical finding; a submitted inspection is decided by another person."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        warehouse.lock_lot(caller, material_lot_id=_found(inspection_id).material_lot_id)
        i = _draft(c, inspection_id, expected_version, versioned=True)
        if QualityLotDefect.objects.filter(inspection=i, severity="CRITICAL").exists():
            refuse(
                R8.CRITICAL_DEFECT_HOLDS_WORK,
                field="inspection_id",
                detail="a critical defect was found: another person decides on the lot (DEC-149)",
            )
        c.step(
            machines.LOT_INSPECTION,
            i,
            "CANCELLED",
            cancelled_by_id=c.by,
            cancelled_at=Now(),
            cancel_reason=why,
        )
        return _record(c, i, "cancel", "cancelled", why)

    return run("cancelInspection", arguments, work)


def _decided(
    c: Command,
    i: QualityLotInspection,
    disposition: str,
    hold_id: uuid.UUID,
    memo: str,
    case: uuid.UUID | None,
) -> Outcome:
    c.step(
        machines.LOT_INSPECTION,
        i,
        "DECIDED",
        disposition=disposition,
        quality_hold_id=hold_id,
        ncr_id=case,
        decision_note=memo,
        decided_by_id=c.by,
        decided_at=Now(),
    )
    return _record(c, i, "decide", "decided", memo)


def decide_incoming_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    disposition: Any,
    quality_hold_id: Any,
    quality_hold_version: Any,
    note: Any,
    ncr_id: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """RELEASE lifts the named hold; another hold of the lot still stops it. REJECT_LOT is final.
    KEEP_ON_HOLD changes nothing in the warehouse; the lot then needs a new inspection."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        what = inputs.choice(disposition, "disposition", LotDisposition.values)
        of_lot = _found(inspection_id).material_lot_id
        hold = warehouse.lock_hold(
            caller,
            quality_hold_id=inputs.ident(quality_hold_id, "quality_hold_id"),
            expected_version=inputs.integer(quality_hold_version, "quality_hold_version"),
        )
        if hold.lot.material_lot_id != of_lot:
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="quality_hold_id", detail="a hold of another lot")
        i = c.versioned(QualityLotInspection, inputs.ident(inspection_id, "inspection_id"), expected_version)
        if i.status != InspectionStatus.SUBMITTED:
            refuse(R8.INSPECTION_NOT_SUBMITTED, field="inspection_id")
        if hold.quality_hold_id not in hold.lot.active_hold_ids:
            refuse(R8.LOT_HOLD_NOT_ACTIVE, field="quality_hold_id")
        if _worked_on(i.pk, c.by):
            refuse(
                R8.APPROVER_IS_MAKER, field="inspection_id", detail="who inspected never decides (DEC-143)"
            )
        if what == LotDisposition.RELEASE:
            why = _release_refusal(of_lot, hold.quality_hold_id, c.by)
            if why is not None:
                refuse(_REASON[why], field="disposition", detail=f"DEC-151: {why}")
        case = inputs.optional_ident(ncr_id, "ncr_id")
        if case is not None:
            named = inputs.exists(QualityNcr, case)
            if named.state == NcrState.CLOSED or named.material_lot_id != of_lot:
                refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="ncr_id", detail="closed, or of other goods")
        if _critical_seen(of_lot):
            goods.case_opened(case, "ncr_id", material_lot_id=of_lot)
        out = _decided(c, i, what, hold.quality_hold_id, memo, case)
        if what != LotDisposition.KEEP_ON_HOLD:
            warehouse_holds.release_quality_hold(
                caller,
                hold.quality_hold_id,
                disposition=what,
                note=memo,
                expected_version=hold.row_version,
                request_id=request_id,
            )
        c.settle()
        return out

    return run("decideIncomingInspection", arguments, work)


# ------------------------------------------------------------------------------------------- port
class HoldGuard:
    """``warehouse.ports.InspectionPort``: called by ``release_quality_hold`` under the locks of the hold and
    of the lot."""

    def refusal(
        self, *, material_lot_id: uuid.UUID, quality_hold_id: uuid.UUID, disposition: str, person: uuid.UUID
    ) -> str | None:
        """Why this person may not do it, or ``None``. A lot may be rejected without an inspection, but not
        while one is being written, and not by who worked on the one that waits for a decision."""
        i = QualityLotInspection.objects.filter(material_lot_id=material_lot_id, status__in=OPEN).first()
        if disposition == LotDisposition.RELEASE:
            why = _release_refusal(material_lot_id, quality_hold_id, person)
            if why is not None:
                return why
        elif i is not None:
            if i.status == InspectionStatus.DRAFT:
                return "INSPECTION_NOT_SUBMITTED"
            if _worked_on(i.pk, person):
                return "RELEASED_BY_INSPECTOR"
        if not _critical_seen(material_lot_id):
            return None
        cases = _open_cases(material_lot_id)
        if not cases:
            return "NCR_REQUIRED"
        return "NCR_NOT_NAMED" if i is not None and len(cases) > 1 else None

    def decided(
        self,
        caller: Caller,
        *,
        material_lot_id: uuid.UUID,
        quality_hold_id: uuid.UUID,
        disposition: str,
        note: str,
        request_id: uuid.UUID | None,
    ) -> None:
        """The hold is ended by this person now: that is the decision on the inspection that waited for one.
        Nothing waits when the call came from :func:`decide_incoming_inspection`."""

        def work(c: Command) -> tuple[None, bool]:
            i = QualityLotInspection.objects.filter(
                material_lot_id=material_lot_id, status=InspectionStatus.SUBMITTED
            ).first()
            if i is None:
                return None, False
            cases = _open_cases(material_lot_id) if _critical_seen(material_lot_id) else []
            case = cases[0] if cases else None
            _decided(c, c.lock(QualityLotInspection, i.pk), disposition, quality_hold_id, note, case)
            return None, True

        joined(caller, "decideIncomingInspection", request_id, work)
