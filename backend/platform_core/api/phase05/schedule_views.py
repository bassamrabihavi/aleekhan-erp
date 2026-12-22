"""``/planning/schedule-versions``, ``/planning/operation-schedule``, ``/planning/commitments``,
``/planning/fasttrack-requests`` and ``/planning/control-tower`` (PHASE_05 / 05.4, pages 3 / 31 / 33).

* The committed schedule is read-only here; a change goes through a REPAIR scenario (``startScheduleRepair``
  on the COMMITTED version) and a new approved run - the committed rows are never edited in place.
* FastTrack: requested by ``planning.fasttrack.request``; **approval stays closed** (DEC-014 (a): no approved
  cap / ageing / freeze values) - ``approveFastTrackRequest`` always answers 409 RULE_NOT_APPROVED
  ``FASTTRACK_RULE_NOT_APPROVED``; reject / withdraw work.
* The control tower shows counts, line load, bottlenecks and pending decisions; sections owned by later
  phases (material shortage, WIP progress, SWU) are explicit ``unavailable`` markers, never a number.
"""

from __future__ import annotations

import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.planning import fasttrack as ft
from platform_core.planning import scenarios
from platform_core.planning.models import (
    Commitment,
    CommitmentStatus,
    FastTrackRequest,
    FastTrackStatus,
    OperationInstance,
    ScheduleStatus,
    ScheduleVersion,
)
from platform_core.planning.read_models import control_tower

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid, utc_req
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from . import serializers as S
from .common import NEWEST, Phase05View, line_filter, query_window

SCHEDULE_READ: Final = "planning.schedule.read"
SC_MANAGE: Final = scenarios.SC_MANAGE
FT_REQUEST: Final = ft.REQUEST
FT_APPROVE: Final = ft.APPROVE


class ScheduleVersionsView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ScheduleVersion.objects.all())
        status = query_choice(request, "status", ScheduleStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(
            request, self, qs, S.rows_of(S.schedule_version), ordering=("-version_no", "id")
        )


class ScheduleVersionView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request, schedule_version_id: uuid.UUID) -> Response:
        v = object_or_404(self, ScheduleVersion.objects.all(), schedule_version_id)
        return etag_response(S.schedule_version(v), v.row_version)


class OperationScheduleView(Phase05View):
    """Operations of the COMMITTED schedule that overlap ``[from, to)`` (line scope: the operation's line)."""

    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        lo, hi = query_window(request)
        qs = OperationInstance.objects.filter(
            schedule_version__status=ScheduleStatus.COMMITTED, start_at__lt=hi, end_at__gt=lo
        ).filter(line_filter(self, "line__org_unit_id"))
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            qs = qs.filter(line_id=line_id)
        serial_id = query_uuid(request, "serial_id")
        if serial_id is not None:
            qs = qs.filter(serial_id=serial_id)
        return paginate_batch(request, self, qs, S.operation_rows, ordering=("start_at", "id"))


class ScheduleRepairView(Phase05View):
    required_action = SC_MANAGE

    def post(self, request: Request, schedule_version_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ScheduleRepairRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            sc = scenarios.start_schedule_repair(
                caller,
                schedule_version_id=schedule_version_id,
                expected_version=expected,
                trigger_kind=data["trigger_kind"],
                code=data["code"],
                title_fa=data["title_fa"],
                trigger_ref=data.get("trigger_ref_id"),
                request_id=rid,
            )
            return stored(201, S.scenario(sc), sc.row_version)

        return write(self, run)


class CommitmentsView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, Commitment.objects.all())
        status = query_choice(request, "status", CommitmentStatus.values)
        if status:
            qs = qs.filter(status=status)
        serial_id = query_uuid(request, "serial_id")
        if serial_id is not None:
            qs = qs.filter(serial_id=serial_id)
        return paginate_batch(request, self, qs, S.rows_of(S.commitment), ordering=("committed_date", "id"))


class CommitmentView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request, commitment_id: uuid.UUID) -> Response:
        c = object_or_404(self, Commitment.objects.all(), commitment_id)
        return etag_response(S.commitment(c), c.row_version)


# =============================================================================================== FastTrack
class FastTracksView(Phase05View):
    required_action = SCHEDULE_READ
    write_action = FT_REQUEST

    def get(self, request: Request) -> Response:
        qs = scoped(self, FastTrackRequest.objects.all())
        status = query_choice(request, "status", FastTrackStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.fasttrack), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "FastTrackCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            f = ft.request_fasttrack(caller, data["serial_id"], reason=data["reason"], request_id=rid)
            return stored(201, S.fasttrack(f), f.row_version)

        return write(self, run)


class ApproveFastTrackView(Phase05View):
    """Closed (DEC-014 (a)): the engine refuses FASTTRACK_RULE_NOT_APPROVED before any read or write."""

    required_action = FT_APPROVE

    def post(self, request: Request, fasttrack_request_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "FastTrackApproveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            f = ft.decide_fasttrack(
                caller, fasttrack_request_id, approve=True, expected_version=expected, request_id=rid
            )
            return stored(200, S.fasttrack(f), f.row_version)  # pragma: no cover - closed by DEC-014 (a)

        return write(self, run)


class RejectFastTrackView(Phase05View):
    required_action = FT_APPROVE

    def post(self, request: Request, fasttrack_request_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            f = ft.decide_fasttrack(
                caller,
                fasttrack_request_id,
                approve=False,
                expected_version=expected,
                reason=data["reason"],
                request_id=rid,
            )
            return stored(200, S.fasttrack(f), f.row_version)

        return write(self, run)


class WithdrawFastTrackView(Phase05View):
    required_action = FT_REQUEST

    def post(self, request: Request, fasttrack_request_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            f = ft.withdraw_fasttrack(
                caller, fasttrack_request_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return stored(200, S.fasttrack(f), f.row_version)

        return write(self, run)


# =============================================================================================== page 3
class ControlTowerView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        body = control_tower()
        body["as_of"] = utc_req(body["as_of"])
        body["decisions_pending"] = [{**d, "since": utc_req(d["since"])} for d in body["decisions_pending"]]
        return Response(body, headers=NO_STORE)
