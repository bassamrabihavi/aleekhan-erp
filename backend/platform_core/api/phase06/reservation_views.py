"""``/qa/material-holds``, ``/qa/material-lots/{id}/grade``, ``/warehouse/separations``,
``/warehouse/reservations``, ``/warehouse/gaps`` and ``/supply/requirement-runs`` (PHASE_06 / 06.4, pages 24
/ 18 / 19 / 20) over the 06.3 engine.

* QA (DEC-099 (a), recommended option, not yet asked; P1): every received lot starts in QUARANTINE; only QA
  releases (``QA_RELEASE_NOT_BY_WAREHOUSE``), never the person who applied the hold (fresh MFA); a release is
  gated by DEC-015 (APPROVED (a), open). Recording a lot grade is gated by DEC-096 (APPROVED (a), open, 06.8).
* Separation (BOM-02): from the RELEASED package's BOM x the order quantity. Reserving is gated by DEC-015,
  DEC-017, DEC-096 and DEC-097 (all APPROVED and open, 06.8); issuing by DEC-015 (APPROVED (a), open).
  ``If-Match`` = the separation's row
  version, checked inside the write transaction.
* GAP (WH-04): raised up to the uncovered shortage, referred to supply; closing / cancelling is gated by
  DEC-098 (APPROVED (a), open, 06.8). An ETA never reduces the open quantity. 06.8 GAP allocation: a posted
  receipt (part of one RECEIPT entry) is allocated by ``warehouse.receipt.post`` and the GAP closes
  automatically at qty_open = 0 (``closeGapCase`` stays routed but is redundant: 409 for every GAP).
* Requirement runs: ``getRequirementRun`` only (``listRequirementRuns`` / ``startRequirementRun`` stay
  PLANNED: the engine has no input assembly from the database; the DEC-017 / DEC-106 gates are open).
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.supply.material_models import RequirementRun
from platform_core.warehouse import gaps as gp
from platform_core.warehouse import holds as hd
from platform_core.warehouse import separations as sp
from platform_core.warehouse.models import (
    GapCase,
    GapState,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    QualityHoldStatus,
    ReservationState,
    Separation,
    SeparationStatus,
)

from ..phase01.common import body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from ..phase04.common import uuids
from . import serializers as S
from .common import NEWEST, Phase06View, expect_version, key_of

HOLD_READ: Final = "qa.material_hold.read"
HOLD_APPLY: Final = "qa.material_hold.apply"
HOLD_RELEASE: Final = "qa.material_hold.release"
GRADE_SET: Final = "qa.material_grade.set"
RES_READ: Final = "warehouse.reservation.read"
RES_REQUEST: Final = "warehouse.reservation.request"
RES_CONFIRM: Final = "warehouse.reservation.confirm"
ISSUE_POST: Final = "warehouse.issue.post"
GAP_READ: Final = "warehouse.gap.read"
GAP_MANAGE: Final = "warehouse.gap.manage"
GAP_CLOSE: Final = "warehouse.gap.close"
GAP_CANCEL: Final = "warehouse.gap.cancel"  # DEC-098 (a): warehouse manager only (matrix v6.2, 0061)
RECEIPT_POST: Final = "warehouse.receipt.post"  # 06.8 GAP allocation: allocating is part of receiving
REQ_READ: Final = "supply.requirement.read"


# =============================================================================================== QA holds
class HoldsView(Phase06View):
    required_action = HOLD_READ
    write_action = HOLD_APPLY

    def get(self, request: Request) -> Response:
        qs = scoped(self, QualityHold.objects.all())
        status = query_choice(request, "status", QualityHoldStatus.values)
        if status:
            qs = qs.filter(status=status)
        lot = query_uuid(request, "material_lot_id")
        if lot is not None:
            qs = qs.filter(lot_id=lot)
        return paginate_batch(request, self, qs, S.rows_of(S.hold), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "QualityHoldCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            h = hd.apply_quality_hold(
                caller, lot_id=data["material_lot_id"], reason=data["reason"], request_id=rid
            )
            return stored(201, S.hold(h), h.row_version)

        return write(self, run)


class HoldView(Phase06View):
    required_action = HOLD_READ

    def get(self, request: Request, quality_hold_id: uuid.UUID) -> Response:
        h = object_or_404(self, QualityHold.objects.all(), quality_hold_id)
        return etag_response(S.hold(h), h.row_version)


class ReleaseHoldView(Phase06View):
    required_action = HOLD_RELEASE

    def post(self, request: Request, quality_hold_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "QualityHoldReleaseRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            h = hd.release_quality_hold(
                caller,
                quality_hold_id,
                disposition=data["disposition"],
                note=data["note"],
                expected_version=expected,
                request_id=rid,
            )
            return stored(200, S.hold(h), h.row_version)

        return write(self, run)


class LotGradeView(Phase06View):
    required_action = GRADE_SET

    def post(self, request: Request, material_lot_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "LotGradeRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            lt = hd.set_lot_grade(
                caller,
                material_lot_id,
                grade_text=data["grade_text"],
                expected_version=expected,
                note=data.get("note", ""),
                request_id=rid,
            )
            lt = MaterialLot.objects.get(pk=lt.pk)
            return stored(200, S.lot(lt), lt.row_version)

        return write(self, run)


# =============================================================================================== separations
def _sep_response(separation_id: Any) -> StoredResponse:
    s = Separation.objects.get(pk=separation_id)
    return stored(200, S.separation(s), s.row_version)


class SeparationsView(Phase06View):
    required_action = RES_READ
    write_action = RES_REQUEST

    def get(self, request: Request) -> Response:
        qs = scoped(self, Separation.objects.all())
        serial = query_uuid(request, "serial_id")
        if serial is not None:
            qs = qs.filter(serial_id=serial)
        status = query_choice(request, "status", SeparationStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.separations, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "SeparationCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = sp.create_separation(
                caller, serial_id=data["serial_id"], note=data.get("note", ""), request_id=rid
            )
            s = Separation.objects.get(pk=s.pk)
            return stored(201, S.separation(s), s.row_version)

        return write(self, run)


class SeparationView(Phase06View):
    required_action = RES_READ

    def get(self, request: Request, separation_id: uuid.UUID) -> Response:
        s = object_or_404(self, Separation.objects.all(), separation_id)
        return etag_response(S.separation(s), s.row_version)


class ReserveSeparationView(Phase06View):
    required_action = RES_CONFIRM

    def post(self, request: Request, separation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "SeparationReserveRequest")
        line_ids = (
            uuids(data["separation_line_ids"], "separation_line_ids")
            if "separation_line_ids" in data
            else None
        )

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            from platform_core.warehouse import gates

            gates.require_operation("reserveSeparation")  # rule gate before the record (engine order)
            expect_version(Separation, separation_id, expected)
            sp.reserve_separation(
                caller, separation_id, line_ids=line_ids, note=data.get("note", ""), request_id=rid
            )
            return _sep_response(separation_id)

        return write(self, run)


class IssueSeparationView(Phase06View):
    required_action = ISSUE_POST

    def post(self, request: Request, separation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "SeparationIssueRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            from platform_core.warehouse import gates

            gates.require_operation("issueSeparation")
            expect_version(Separation, separation_id, expected)
            sp.issue_separation(
                caller,
                separation_id,
                items=data["items"],
                note=data.get("note", ""),
                idempotency_key=key_of(self),
                request_id=rid,
            )
            return _sep_response(separation_id)

        return write(self, run)


class CancelSeparationView(Phase06View):
    required_action = RES_CONFIRM

    def post(self, request: Request, separation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            sp.cancel_separation(
                caller, separation_id, reason=data["reason"], expected_version=expected, request_id=rid
            )
            return _sep_response(separation_id)

        return write(self, run)


# =============================================================================================== reservations
class ReservationsView(Phase06View):
    required_action = RES_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialReservation.objects.all())
        for name, field in (
            ("material_id", "material_id"),
            ("material_lot_id", "lot_id"),
            ("serial_id", "serial_id"),
        ):
            value = query_uuid(request, name)
            if value is not None:
                qs = qs.filter(**{field: value})
        state = query_choice(request, "state", ReservationState.values)
        if state:
            qs = qs.filter(state=state)
        return paginate_batch(request, self, qs, S.rows_of(S.reservation), ordering=("-reserved_at", "-id"))


class ReservationView(Phase06View):
    required_action = RES_READ

    def get(self, request: Request, reservation_id: uuid.UUID) -> Response:
        r = object_or_404(self, MaterialReservation.objects.all(), reservation_id)
        return etag_response(S.reservation(r), r.row_version)


class ReleaseReservationView(Phase06View):
    required_action = RES_CONFIRM

    def post(self, request: Request, reservation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = sp.release_reservation(
                caller, reservation_id, reason=data["reason"], expected_version=expected, request_id=rid
            )
            r = MaterialReservation.objects.get(pk=r.pk)
            return stored(200, S.reservation(r), r.row_version)

        return write(self, run)


# =============================================================================================== GAP
def _gap_response(g: GapCase, status: int = 200) -> StoredResponse:
    g = GapCase.objects.get(pk=g.pk)
    return stored(status, S.gap(g), g.row_version)


class GapsView(Phase06View):
    required_action = GAP_READ
    write_action = GAP_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, GapCase.objects.all())
        state = query_choice(request, "state", GapState.values)
        if state:
            qs = qs.filter(state=state)
        for name in ("serial_id", "material_id"):
            value = query_uuid(request, name)
            if value is not None:
                qs = qs.filter(**{name: value})
        return paginate_batch(request, self, qs, S.gaps, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "GapCaseCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            g = gp.raise_gap(
                caller,
                serial_id=data["serial_id"],
                material_id=data["material_id"],
                qty_=data["qty"],
                uom=data["uom"],
                separation_line_id=data.get("separation_line_id"),
                note=data.get("note", ""),
                request_id=rid,
            )
            return _gap_response(g, 201)

        return write(self, run)


class GapView(Phase06View):
    required_action = GAP_READ

    def get(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        g = object_or_404(self, GapCase.objects.all(), gap_case_id)
        return etag_response(S.gap(g), g.row_version)


class ReferGapView(Phase06View):
    required_action = GAP_MANAGE

    def post(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            g = gp.refer_gap(
                caller, gap_case_id, expected_version=expected, note=data.get("note", ""), request_id=rid
            )
            return _gap_response(g)

        return write(self, run)


class GapReceiptCandidatesView(Phase06View):
    """06.8 GAP allocation (page-19 dialog): the posted receipt entries of the GAP's material that may still
    lower it. Same permission as the allocation (``warehouse.receipt.post``): only an allocator needs the
    list, and a stock reader without GAP access cannot probe GAP ids through it."""

    required_action = RECEIPT_POST

    def get(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        g = object_or_404(self, GapCase.objects.all(), gap_case_id)
        return Response(
            S.gap_receipt_candidates(gp.receipt_candidates(g)), headers={"Cache-Control": "no-store"}
        )


class AllocateGapReceiptView(Phase06View):
    """DEC-098 (a): part of a posted receipt lowers the GAP; at 0 the GAP closes automatically."""

    required_action = RECEIPT_POST

    def post(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "GapReceiptAllocationRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            gp.allocate_receipt(
                caller,
                gap_case_id,
                receipt_entry_id=data["receipt_entry_id"],
                qty_=data["qty"],
                uom=data["uom"],
                expected_version=expected,
                request_id=rid,
            )
            return _gap_response(GapCase.objects.get(pk=gap_case_id))

        return write(self, run)


class CloseGapView(Phase06View):
    required_action = GAP_CLOSE

    def post(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            g = gp.close_gap(
                caller, gap_case_id, expected_version=expected, note=data.get("note", ""), request_id=rid
            )
            return _gap_response(g)

        return write(self, run)


class CancelGapView(Phase06View):
    required_action = GAP_CANCEL

    def post(self, request: Request, gap_case_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            g = gp.cancel_gap(
                caller, gap_case_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return _gap_response(g)

        return write(self, run)


# ========================================================================================= requirement runs
class RequirementRunView(Phase06View):
    required_action = REQ_READ

    def get(self, request: Request, requirement_run_id: uuid.UUID) -> Response:
        run = object_or_404(self, RequirementRun.objects.all(), requirement_run_id)
        return Response(S.requirement_run(run), headers={"Cache-Control": "no-store"})
