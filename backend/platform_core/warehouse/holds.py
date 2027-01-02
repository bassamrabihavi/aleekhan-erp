"""Quality holds and lot grade (PHASE_06 / 06.3; WH-03, INV-06-05, STATE_EVENT "release requires QA, not
Warehouse alone").

* ``apply_quality_hold`` (``qa.material_hold.apply``, not gated: a hold only *adds* a restriction): a RELEASED
  lot goes ON_HOLD and every active reservation of it is **suspended** (kept, not deleted; an issue of a
  suspended reservation is refused by the 0052 trigger).
* ``release_quality_hold`` (``qa.material_hold.release``, QA only: a Warehouse caller gets 403
  ``QA_RELEASE_NOT_BY_WAREHOUSE``; MFA + BA; gated by DEC-015): four-eyes - the releaser is not the person who
  applied the hold (``APPROVER_IS_MAKER``, 06.2 review note). RELEASE: when no other hold of the lot is ACTIVE
  the lot is RELEASED and its suspended reservations resume. REJECT_LOT: the lot is REJECTED (terminal).
  DEC-151 (APPROVED, employer card 2026-12-24 08:13 UTC; built by PHASE_08 / 08.3c): a lot that is or was in
  quarantine is released only after a recorded inspection of this very lot. Quality is asked first
  (:mod:`.ports`) and names the rule in the refusal ``LOT_INSPECTION_REQUIRED``. INTERIM, not decided by the
  employer: the inspection covers this hold and the quantity, has every value and none outside its limits; a
  lot that was inspected without a quarantine falls under it too; an open inspection is decided there, not
  here. The database refuses the same.
* The remnants of a lot stop with it (DEC-170 APPROVED, employer card 2027-01-02 07:26 UTC; built by PHASE_08
  / 08.5c): :func:`_stop_remnants`.
* ``set_lot_grade`` (``qa.material_grade.set``, MFA + BA + four-eyes; maker = the person who created the lot,
  PROVISIONAL with DEC-096): the grade text is evidence for the exact-match eligibility (DEC-096 (a)); a lot
  with active reservations keeps its grade (re-grading would silently change their eligibility).

Known 06.2 schema limit (reported): a suspended reservation cannot be released or closed while its lot is not
RELEASED (``ck_warehouse_reservation_resume_lot_released`` +
``ck_warehouse_reservation_suspended_active_only``),
so rejecting a lot with suspended reservations is refused (``RESERVATION_SUSPENDED``) until a later migration
relaxes it.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError
from platform_core.engine.uow import UnitOfWork, unit_of_work

from . import gates, ports
from .machines import HOLD, LOT
from .models import (
    ACTIVE_RESERVATION_STATES,
    LotKind,
    LotQualityStatus,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    QualityHoldKind,
    QualityHoldStatus,
)
from .refusals import R6, refuse
from .w6common import authorize, check_version, edge6, lock, not_same, reason6, record6, text6, uuid6

APPLY: Final = "qa.material_hold.apply"
RELEASE: Final = "qa.material_hold.release"
GRADE: Final = "qa.material_grade.set"
HOLD_RES: Final = "qa.material_hold"
LOT_RES: Final = "warehouse.material_lot"
RES_RES: Final = "warehouse.reservation"


def hold_payload(h: QualityHold) -> dict[str, Any]:
    return {"id": str(h.pk), "lot_id": str(h.lot_id), "kind": h.kind, "status": h.status}


def reservation_payload(r: MaterialReservation) -> dict[str, Any]:
    return {"id": str(r.pk), "separation_id": str(r.separation_id), "lot_id": str(r.lot_id), "state": r.state}


def _lot_status(uow: UnitOfWork, caller: Caller, lt: MaterialLot, dst: str) -> None:
    edge6(LOT, lt.quality_status, dst, field="quality_status")
    MaterialLot.objects.filter(pk=lt.pk).update(
        quality_status=dst, updated_by_id=caller.user_id, updated_at=Now()
    )
    lt.refresh_from_db()
    record6(
        uow,
        resource=LOT_RES,
        verb="set_status",
        event="status_changed",
        obj=lt,
        payload={"id": str(lt.pk), "quality_status": lt.quality_status},
    )


def apply_quality_hold(
    caller: Caller,
    *,
    lot_id: Any,
    reason: Any,
    kind: str = QualityHoldKind.QUALITY_HOLD,
    request_id: uuid.UUID | None = None,
) -> QualityHold:
    authorize(caller, APPLY)
    why = reason6(reason)
    if kind not in QualityHoldKind.values:
        refuse(R6.INVALID, field="kind")
    with unit_of_work(caller.context(request_id)) as uow:
        lt = lock(MaterialLot, uuid6(lot_id, field="lot_id"))
        if lt.quality_status == LotQualityStatus.REJECTED:
            refuse(R6.LOT_REJECTED, field="lot_id")
        if QualityHold.objects.filter(lot=lt, kind=kind, status=QualityHoldStatus.ACTIVE).exists():
            refuse(
                R6.STATE_NOT_ALLOWED, field="lot_id", detail="the lot already has an active hold of this kind"
            )
        return _apply(uow, caller, lt, kind, why)


def _apply(uow: UnitOfWork, caller: Caller, lt: MaterialLot, kind: str, why: str) -> QualityHold:
    """The caller holds the lock of the lot."""
    h = QualityHold.objects.create(
        lot=lt,
        kind=kind,
        reason=why,
        applied_by_id=caller.user_id,
        created_by_id=caller.user_id,
        updated_by_id=caller.user_id,
    )
    h.refresh_from_db()
    record6(uow, resource=HOLD_RES, verb="apply", event="applied", obj=h, payload=hold_payload(h), reason=why)
    if lt.quality_status == LotQualityStatus.RELEASED:
        for r in MaterialReservation.objects.select_for_update().filter(
            lot=lt, state__in=ACTIVE_RESERVATION_STATES, suspended_at__isnull=True
        ):
            MaterialReservation.objects.filter(pk=r.pk).update(
                suspended_at=Now(), suspended_by_hold=h, updated_by_id=caller.user_id, updated_at=Now()
            )
            r.refresh_from_db()
            record6(
                uow,
                resource=RES_RES,
                verb="suspend",
                event="suspended",
                obj=r,
                payload=reservation_payload(r),
            )
        _lot_status(uow, caller, lt, LotQualityStatus.ON_HOLD)
    _stop_remnants(uow, caller, lt)
    return h


def _stop_remnants(uow: UnitOfWork, caller: Caller, lt: MaterialLot) -> None:
    """DEC-170: what was cut from a lot that is held or rejected is held with it, in the same transaction, and
    its reservations are suspended as those of the lot. It follows from the stop of the lot, so nobody is
    asked for another right. The person of the stop applied these holds too, so another one ends them. Not
    connected: nothing is asked, and the database (0810) refuses to stop a lot past a free remnant."""
    port = ports.inspection()
    for lot_id, why in sorted(port.remnants_to_stop(lt.pk).items()) if port is not None else ():
        piece = lock(MaterialLot, lot_id)
        # a remnant of a remnant stopped with the one it was cut from
        if piece.quality_status == LotQualityStatus.RELEASED:
            _apply(uow, caller, piece, QualityHoldKind.QUALITY_HOLD, why)


def hold_raised_lots(uow: UnitOfWork, caller: Caller, cycle_count_id: uuid.UUID) -> None:
    """After the entries of an approved count, in its transaction: Quality names the released lots that
    it made larger, and each is put on hold (DEC-162, PROVISIONAL by DEC-068). It follows from the count, so
    nobody is asked for the right to apply a hold; the approver of the count applied it and cannot lift it.
    The list is older than the holds: a remnant that stopped with its lot a moment ago has its one hold
    already (REV-1410)."""
    port = ports.inspection()
    if port is None:
        refuse(R6.LOT_INSPECTION_REQUIRED, field="count", detail="Quality is not connected")
    for lot_id, why in sorted(port.raised_by_count(cycle_count_id).items()):
        lt = lock(MaterialLot, lot_id)
        if lt.quality_status == LotQualityStatus.RELEASED:
            _apply(uow, caller, lt, QualityHoldKind.QUALITY_HOLD, why)


def release_quality_hold(
    caller: Caller,
    hold_id: Any,
    *,
    disposition: str,
    note: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> QualityHold:
    authorize(caller, RELEASE, sod_reason=R6.QA_RELEASE_NOT_BY_WAREHOUSE)
    gates.require_operation("releaseQualityHold")
    memo = reason6(note, field="note")
    if disposition not in ("RELEASE", "REJECT_LOT"):
        refuse(R6.INVALID, field="disposition")
    with unit_of_work(caller.context(request_id)) as uow:
        h = lock(QualityHold, uuid6(hold_id, field="hold_id"))
        check_version(h, expected_version)
        not_same(caller, h.applied_by_id, R6.APPROVER_IS_MAKER, field="hold")
        lt = lock(MaterialLot, h.lot_id)
        dst = QualityHoldStatus.RELEASED if disposition == "RELEASE" else QualityHoldStatus.LOT_REJECTED
        edge6(HOLD, h.status, dst)
        suspended = MaterialReservation.objects.select_for_update().filter(
            lot=lt, state__in=ACTIVE_RESERVATION_STATES, suspended_at__isnull=False
        )
        if disposition == "REJECT_LOT" and suspended.exists():
            refuse(R6.RESERVATION_SUSPENDED, field="hold", detail="release the lot's reservations first")
        _ask_quality(caller, h, lt, disposition)
        holds = (
            [h]
            if disposition == "RELEASE"
            else list(QualityHold.objects.select_for_update().filter(lot=lt, status=QualityHoldStatus.ACTIVE))
        )
        for x in holds:
            QualityHold.objects.filter(pk=x.pk).update(
                status=dst,
                released_by_id=caller.user_id,
                released_at=Now(),
                release_note=memo,
                updated_by_id=caller.user_id,
                updated_at=Now(),
            )
            x.refresh_from_db()
            record6(
                uow,
                resource=HOLD_RES,
                verb="release" if disposition == "RELEASE" else "reject_lot",
                event="released" if disposition == "RELEASE" else "lot_rejected",
                obj=x,
                payload=hold_payload(x),
                reason=memo,
            )
        h.refresh_from_db()
        if disposition == "REJECT_LOT":
            _lot_status(uow, caller, lt, LotQualityStatus.REJECTED)
            _stop_remnants(uow, caller, lt)
            return h
        if QualityHold.objects.filter(lot=lt, status=QualityHoldStatus.ACTIVE).exists():
            return h  # another hold still stops the lot
        _lot_status(uow, caller, lt, LotQualityStatus.RELEASED)
        for r in suspended:
            MaterialReservation.objects.filter(pk=r.pk).update(
                suspended_at=None, suspended_by_hold=None, updated_by_id=caller.user_id, updated_at=Now()
            )
            r.refresh_from_db()
            record6(
                uow, resource=RES_RES, verb="resume", event="resumed", obj=r, payload=reservation_payload(r)
            )
    return h


def _ask_quality(caller: Caller, h: QualityHold, lt: MaterialLot, disposition: str) -> None:
    """Under the locks of the hold and of the lot. Quality names the rule, DEC-151 or another one."""
    port = ports.inspection()
    if port is None:
        refuse(
            R6.LOT_INSPECTION_REQUIRED,
            field="hold",
            detail="Quality is not connected",
            extra=_cause("QUALITY_NOT_CONNECTED"),
        )
    no = port.refusal(
        material_lot_id=lt.pk, quality_hold_id=h.pk, disposition=disposition, person=caller.user_id
    )
    if no is not None:
        refuse(
            R6.APPROVER_IS_MAKER if no.own_work else R6.LOT_INSPECTION_REQUIRED,
            field="hold",
            detail=no.detail,
            extra=_cause(no.cause),
        )


def _cause(name: str) -> tuple[FieldError, ...]:
    """One reason stands for several things that can be missing: the page needs to know which (REV-1401)."""
    return (FieldError("hold", name),) if name else ()


def set_lot_grade(
    caller: Caller,
    lot_id: Any,
    *,
    grade_text: Any,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> MaterialLot:
    authorize(caller, GRADE)
    gates.require_operation("setLotGrade")  # DEC-096 (N6-3) (a) APPROVED (06.8): exact-match grade text
    grade = text6(grade_text, field="grade_text", max_len=64, required=True)
    memo = text6(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        lt = lock(MaterialLot, uuid6(lot_id, field="lot_id"))
        check_version(lt, expected_version)
        not_same(caller, lt.created_by_id, R6.APPROVER_IS_MAKER, field="lot")
        if lt.quality_status == LotQualityStatus.REJECTED:
            refuse(R6.LOT_REJECTED, field="lot_id")
        if lt.lot_kind == LotKind.UNLOTTED:  # DEC-095 (c): the unlotted opening carries no grade (0056 CHECK)
            refuse(R6.STATE_NOT_ALLOWED, field="lot_id", detail="an unlotted lot carries no grade")
        if MaterialReservation.objects.filter(lot=lt, state__in=ACTIVE_RESERVATION_STATES).exists():
            refuse(R6.STATE_NOT_ALLOWED, field="lot_id", detail="a reserved lot keeps its grade")
        before = {"grade_set": lt.grade_text is not None}
        MaterialLot.objects.filter(pk=lt.pk).update(
            grade_text=grade, updated_by_id=caller.user_id, updated_at=Now()
        )
        lt.refresh_from_db()
        record6(
            uow,
            resource=LOT_RES,
            verb="set_grade",
            event="grade_set",
            obj=lt,
            payload={"id": str(lt.pk), "quality_status": lt.quality_status},
            before=before,
            after={"grade_set": True},
            reason=memo,
        )
    return lt
