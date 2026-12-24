"""``/maintenance/...`` (PHASE_05 / 05.4, page 28): the machine register (DEC-087 (a) APPROVED: slot count
proposed by maintenance, approved by another holder of ``maintenance.machine.approve`` with fresh MFA), the
machine calendar and downtime (recorded by production / maintenance / the line supervisor of the machine's
home line; released only by ``maintenance.downtime.release``). A machine used by a future slot of the
COMMITTED schedule is never retired / reduced silently (``MACHINE_IN_COMMITTED_SCHEDULE``)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.maintenance import register as reg
from platform_core.maintenance.models import Downtime, DowntimeStatus, Machine, MachineStatus
from platform_core.planning import calendar_windows as cw
from platform_core.planning.capacity import calendar_span, downtime_cuts, load_calendars
from platform_core.resources.models import LineInstance

from ..phase01.common import body_of, etag_response, if_match, query_choice, query_uuid, utc_req
from ..phase03.common import paginate_batch, stored, write
from ..phase07.common import write as closable_write
from . import serializers as S
from .common import Phase05View, line_filter, must_exist, query_window, require_line

READ: Final = reg.READ
MANAGE: Final = reg.MANAGE
APPROVE: Final = reg.APPROVE
DT_RECORD: Final = reg.DOWNTIME_RECORD
DT_RELEASE: Final = reg.DOWNTIME_RELEASE


def _opt(data: dict[str, Any], key: str) -> Any:
    return data[key] if key in data else reg.UNSET


def _machine_in_scope(view: Phase05View, machine_id: uuid.UUID) -> Machine:
    m = must_exist(Machine.objects.filter(pk=machine_id).first())
    require_line(view, m.home_line_id)
    return m


class MachinesView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def get(self, request: Request) -> Response:
        qs = Machine.objects.filter(line_filter(self, "home_line__org_unit_id"))
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            qs = qs.filter(home_line_id=line_id)
        status = query_choice(request, "status", MachineStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.machine), ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "MachineRegisterRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = reg.register_machine(
                caller,
                code=data["code"],
                title_fa=data["title_fa"],
                resource_class_id=data["resource_class_id"],
                shared=data["shared"],
                home_line_id=data.get("home_line_id"),
                slots_proposed=data.get("slots_proposed"),
                request_id=rid,
            )
            return stored(201, S.machine(m), m.row_version)

        return write(self, run)


class MachineView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def get(self, request: Request, machine_id: uuid.UUID) -> Response:
        m = _machine_in_scope(self, machine_id)
        return etag_response(S.machine(m), m.row_version)

    def patch(self, request: Request, machine_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "MachineUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = reg.update_machine(
                caller,
                machine_id,
                expected_version=expected,
                title_fa=_opt(data, "title_fa"),
                home_line_id=_opt(data, "home_line_id"),
                shared=_opt(data, "shared"),
                slots_proposed=_opt(data, "slots_proposed"),
                request_id=rid,
            )
            return stored(200, S.machine(m), m.row_version)

        return write(self, run)


class ApproveMachineSlotsView(Phase05View):
    required_action = APPROVE

    def post(self, request: Request, machine_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "MachineSlotsApproveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = reg.approve_machine_slots(
                caller,
                machine_id,
                expected_version=expected,
                slots=data["slots"],
                note=data.get("note", ""),
                request_id=rid,
            )
            return stored(200, S.machine(m), m.row_version)

        return write(self, run)


class RetireMachineView(Phase05View):
    required_action = MANAGE

    def post(self, request: Request, machine_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = reg.retire_machine(
                caller, machine_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return stored(200, S.machine(m), m.row_version)

        return write(self, run)


class MachineCalendarView(Phase05View):
    """Available windows of a machine in ``[from, to)``: the APPROVED calendar of its home line minus its
    OPEN / RELEASED downtimes (an OPEN downtime without an estimate runs to ``to``). Days without an
    approved revision have no window and set ``status`` NO_APPROVED_CALENDAR (never a guessed day)."""

    required_action = READ

    def get(self, request: Request, machine_id: uuid.UUID) -> Response:
        m = _machine_in_scope(self, machine_id)
        lo, hi = query_window(request)
        first, last = cw.local_day(lo), cw.local_day(hi - dt.timedelta(microseconds=1))
        calendar_id = (
            LineInstance.objects.filter(pk=m.home_line_id).values_list("calendar_id", flat=True).first()
            if m.home_line_id
            else None
        )
        windows: list[cw.Window] = []
        status = "NO_APPROVED_CALENDAR"
        if calendar_id is not None:
            defs = load_calendars([calendar_id], first, last, approved_only=True).get(str(calendar_id), [])
            span = calendar_span(defs, first, last)
            if span.revisions and not span.uncovered_days:
                status = "OK"
            cuts = downtime_cuts([m.pk], hi).get(str(m.pk), [])
            windows = cw.clip(cw.subtract(span.windows, cuts), lo, hi)
        downs = (
            Downtime.objects.filter(
                machine=m, status__in=(DowntimeStatus.OPEN, DowntimeStatus.RELEASED), start_at__lt=hi
            )
            .order_by("start_at", "id")
            .values_list("pk", "status", "estimated_recovery_at", "actual_recovery_at")
        )
        ids = []
        for pk, st, est, act in downs:
            end = act if st == DowntimeStatus.RELEASED else (est or hi)
            if end is not None and end > lo:
                ids.append(str(pk))
        body = {
            "machine_id": str(m.pk),
            "from": utc_req(lo),
            "to": utc_req(hi),
            "slots": m.slots_approved,
            "available_windows": [{"start_at": utc_req(a), "end_at": utc_req(b)} for a, b in windows[:2000]],
            "downtime_ids": ids[:500],
            "status": status,
        }
        return etag_response(body, m.row_version)


# =============================================================================================== downtime
def _downtime_in_scope(view: Phase05View, downtime_id: uuid.UUID) -> Downtime:
    d = must_exist(Downtime.objects.filter(pk=downtime_id).first())
    home = Machine.objects.filter(pk=d.machine_id).values_list("home_line_id", flat=True).first()
    require_line(view, home, READ)
    return d


class DowntimesView(Phase05View):
    required_action = READ
    write_action = DT_RECORD

    def get(self, request: Request) -> Response:
        qs = Downtime.objects.filter(line_filter(self, "machine__home_line__org_unit_id"))
        machine_id = query_uuid(request, "machine_id")
        if machine_id is not None:
            qs = qs.filter(machine_id=machine_id)
        status = query_choice(request, "status", DowntimeStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.downtime), ordering=("-start_at", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "DowntimeCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            d = reg.record_downtime(
                caller,
                machine_id=data["machine_id"],
                kind=data["kind"],
                reason_text=data["reason_text"],
                start_at=data["start_at"],
                estimated_recovery_at=data.get("estimated_recovery_at"),
                request_id=rid,
            )
            return stored(201, S.downtime(d), d.row_version)

        return closable_write(self, run)


class DowntimeView(Phase05View):
    required_action = READ
    write_action = DT_RECORD

    def get(self, request: Request, downtime_id: uuid.UUID) -> Response:
        d = _downtime_in_scope(self, downtime_id)
        return etag_response(S.downtime(d), d.row_version)

    def patch(self, request: Request, downtime_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "DowntimeUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            d = reg.update_downtime(
                caller,
                downtime_id,
                expected_version=expected,
                estimated_recovery_at=_opt(data, "estimated_recovery_at"),
                reason_text=_opt(data, "reason_text"),
                request_id=rid,
            )
            return stored(200, S.downtime(d), d.row_version)

        return closable_write(self, run)


class ReleaseDowntimeView(Phase05View):
    required_action = DT_RELEASE

    def post(self, request: Request, downtime_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "DowntimeReleaseRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            d = reg.release_downtime(
                caller,
                downtime_id,
                expected_version=expected,
                actual_recovery_at=data["actual_recovery_at"],
                note=data.get("note", ""),
                request_id=rid,
            )
            return stored(200, S.downtime(d), d.row_version)

        return closable_write(self, run)


class CancelDowntimeView(Phase05View):
    required_action = DT_RECORD

    def post(self, request: Request, downtime_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            d = reg.cancel_downtime(
                caller, downtime_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return stored(200, S.downtime(d), d.row_version)

        return closable_write(self, run)
