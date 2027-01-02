"""Shifts, stops, reasons, stations, devices, boards and the PHASE_07 part of maintenance (PHASE_07 / 07.4,
pages 21 - 23, 27, 28, 50, 51). Presence and personal figures follow DEC-120 (c), the public board
DEC-121 (a). Maintenance orders and instruments belong to the maintenance officer, DEC-124 (a);
devices and their limits wait for DEC-018."""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from typing import Any

from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller, scope_q
from platform_core.engine.context import db_now
from platform_core.engine.errors import FieldError, NotFound, PayloadTooLarge, ValidationFailed
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.params.values import effective_int
from platform_core.planning.calendar_windows import local_day
from platform_core.production import boards, downtimes, lists, maintenance, performance, shifts, standin
from platform_core.production import models as m
from platform_core.production.calibration import CalibrationState
from platform_core.production.closed_keys import close_command
from platform_core.production.figures import one_moment
from platform_core.production.refusals import R7, refuse
from platform_core.resources.models import LineInstance

from ..permissions import SessionOperation
from ..phase01.common import NO_STORE, body_of, etag_response, query_choice, utc, utc_req
from ..phase02.common import scoped
from ..phase03.common import audit_noop, http_key, paginate_batch, query_bool, stored
from ..phase05.common import NEWEST, line_filter
from . import serializers as S
from .common import (
    Phase07View,
    by_ids,
    command,
    dated,
    of_batch,
    on_line,
    one,
    optional_date,
    require_sender,
    undecided,
    write,
)

BATCH_READ = "production.batch.read"
SHIFT_READ = "production.shift.read"
DEVICE_MANAGE = "production.terminal_device.manage"
CONFLICT_READ = "production.offline_conflict.read"
ORDER_READ, INSTRUMENT_READ = "maintenance.order.read", "maintenance.instrument.read"


# =============================================================================================== shifts
def _shift(s: m.ShiftInstance) -> S.Row:
    return S.shifts([m.ShiftInstance.objects.get(pk=s.pk)])[0]


class ShiftsView(Phase07View):
    required_action = SHIFT_READ
    write_action = shifts.MANAGE

    def get(self, request: Request) -> Response:
        qs = by_ids(request, m.ShiftInstance.objects.filter(on_line(self)), {"line_id": "line_id"})
        if day := optional_date(request, "business_date"):
            qs = qs.filter(business_date=day)
        if status := query_choice(request, "status", m.ShiftState):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.shifts, ordering=("-planned_start_at", "-id"))

    def post(self, request: Request) -> Response:
        return command(self, shifts.open_shift, show=_shift, status=201, body="OpenShiftRequest")


class ShiftPlanView(Phase07View):
    """What can be opened today: ``openShift`` needs the id of the calendar shift, no other read has it."""

    required_action = shifts.MANAGE

    def get(self, request: Request) -> Response:
        with one_moment():
            mine = LineInstance.objects.filter(line_filter(self, "org_unit_id"))
            if "line_id" not in request.query_params:
                refuse(R7.REQUIRED, field="line_id")
            line = by_ids(request, mine, {"line_id": "pk"}).first()
            if line is None:
                raise NotFound()
            day = local_day(db_now())
            return Response(S.shift_plan(line, day, shifts.planned_shifts(line, day)), headers=NO_STORE)


class ShiftView(Phase07View):
    required_action = SHIFT_READ

    def get(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        s = one(m.ShiftInstance.objects.filter(on_line(self)), shift_instance_id)
        return etag_response(_shift(s), s.row_version)


def _revise(caller: Any, shift_instance_id: uuid.UUID, *, target_person_min: str, **rest: Any) -> Any:
    target = Decimal(target_person_min)
    return shifts.revise_shift_target(caller, shift_instance_id, target_person_min=target, **rest)


class ShiftTargetsView(Phase07View):
    """Person-minutes, never SWU. The answer is the shift with all its targets."""

    required_action = shifts.TARGET

    def post(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        return command(
            self,
            _revise,
            shift_instance_id,
            show=lambda t: _shift(t.shift_instance),
            status=201,
            body="ShiftTargetRequest",
        )


class WithdrawShiftView(Phase07View):
    required_action = shifts.MANAGE

    def post(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        return command(
            self, shifts.withdraw_shift, shift_instance_id, show=_shift, body="ReasonRequest", versioned=True
        )


class ShiftSupervisorView(Phase07View):
    """An absent supervisor and the handover that waits for him: who may take over, and naming him. The
    production manager only (the service checks it: the right alone is also that of a supervisor)."""

    required_action = shifts.MANAGE

    def get(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        with one_moment():
            choice = standin.supervisor_choice(self.caller(), shift_instance_id)
            return etag_response(S.supervisor_choice(choice), choice.shift.row_version)

    def post(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        return command(
            self,
            standin.replace_supervisor,
            shift_instance_id,
            show=_shift,
            body="ReplaceShiftSupervisorRequest",
            versioned=True,
        )


class PresenceView(Phase07View):
    """Yes or no, without a reason (DEC-120 (c)). The answer is what is known of the shift by now. Only who
    records it reads it."""

    required_action = shifts.MANAGE

    def get(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        with one_moment():
            s = one(m.ShiftInstance.objects.filter(on_line(self)), shift_instance_id)
            return etag_response(S.presence_board(s), s.row_version)

    def post(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        return command(
            self,
            shifts.record_presence,
            shift_instance_id,
            show=S.presence,
            body="ShiftPresenceRequest",
            versioned=True,
        )


class PerformanceView(Phase07View):
    """S3. An operator gets his own rows only; no order by a figure, no pages, no export (DEC-120 (c))."""

    required_action = performance.READ

    def get(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        with one_moment():
            shift, rows = performance.shift_performance(self.caller(), shift_instance_id)
            out = {
                "shift_instance_id": str(shift.pk),
                "rows": [S.person_row(r) for r in rows[: performance.MAX_ROWS]],
                "as_of": utc_req(db_now()),
                "truncated": len(rows) > performance.MAX_ROWS,
            }
        return Response(out, headers=NO_STORE)


class SubmitHandoverView(Phase07View):
    required_action = shifts.MANAGE

    def post(self, request: Request, shift_instance_id: uuid.UUID) -> Response:
        return command(
            self,
            shifts.submit_handover,
            shift_instance_id,
            show=S.handover,
            body="HandoverSubmitRequest",
            versioned=True,
        )


class HandoverView(Phase07View):
    required_action = SHIFT_READ

    def get(self, request: Request, handover_id: uuid.UUID) -> Response:
        h = one(m.ShiftHandover.objects.filter(on_line(self, "shift_instance__line")), handover_id)
        return etag_response(S.handover(h), h.row_version)


class _DecideHandover(Phase07View):
    required_action = shifts.MANAGE
    accept = False

    def post(self, request: Request, handover_id: uuid.UUID) -> Response:
        return command(
            self,
            shifts.decide_handover,
            handover_id,
            show=S.handover,
            body="HandoverDecisionRequest",
            versioned=True,
            accept=self.accept,
        )


class AcceptHandoverView(_DecideHandover):
    accept = True


class DisputeHandoverView(_DecideHandover):
    accept = False


# =============================================================================================== stops
def _downtime(d: m.ProductionDowntime) -> S.Row:
    return S.downtimes([d])[0]


class DowntimesView(Phase07View):
    required_action = "production.downtime.read"
    write_action = downtimes.RECORD

    def get(self, request: Request) -> Response:
        qs = by_ids(request, m.ProductionDowntime.objects.filter(on_line(self)), {"line_id": "line_id"})
        if status := query_choice(request, "status", ("OPEN", "RESOLVED", "CANCELLED", "VOIDED")):
            qs = qs.filter(status=status)
        late = query_bool(request, "recorded_late")
        if late is not None:
            qs = qs.exclude(late_reason="") if late else qs.filter(late_reason="")
        qs = qs.select_related("voided_by", "machine_downtime")
        return paginate_batch(request, self, qs, S.downtimes, ordering=("-started_at", "-id"))

    def post(self, request: Request) -> Response:
        return command(
            self,
            downtimes.start_downtime,
            show=_downtime,
            status=201,
            body="ProductionDowntimeCreateRequest",
        )


class ResolveDowntimeView(Phase07View):
    required_action = downtimes.RECORD

    def post(self, request: Request, production_downtime_id: uuid.UUID) -> Response:
        return command(
            self,
            downtimes.resolve_downtime,
            production_downtime_id,
            show=_downtime,
            body="ProductionDowntimeResolveRequest",
            versioned=True,
        )


class CancelDowntimeView(Phase07View):
    required_action = downtimes.RECORD

    def post(self, request: Request, production_downtime_id: uuid.UUID) -> Response:
        return command(
            self,
            downtimes.cancel_downtime,
            production_downtime_id,
            show=_downtime,
            body="ReasonRequest",
            versioned=True,
        )


class VoidDowntimeView(Phase07View):
    required_action = downtimes.RECORD

    def post(self, request: Request, production_downtime_id: uuid.UUID) -> Response:
        return command(
            self,
            downtimes.void_downtime,
            production_downtime_id,
            show=_downtime,
            body="ReasonRequest",
            versioned=True,
        )


# =============================================================================================== reasons
def _reason(r: m.ProductionReasonCode) -> S.Row:
    return S.reason_codes([r])[0]


class ReasonCodesView(Phase07View):
    """One list for the factory; it belongs to no line and names no one's work, so every holder reads it."""

    required_action = "production.reason_code.read"
    write_action = lists.REASONS

    def get(self, request: Request) -> Response:
        qs = m.ProductionReasonCode.objects.all()
        if kind := query_choice(request, "kind", m.ReasonKind):
            qs = qs.filter(kind=kind)
        return paginate_batch(request, self, qs, S.reason_codes, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        return command(
            self, lists.propose_reason_code, show=_reason, status=201, body="ReasonCodeCreateRequest"
        )


class ApproveReasonCodeView(Phase07View):
    required_action = lists.APPROVE

    def post(self, request: Request, reason_code_id: uuid.UUID) -> Response:
        return command(self, lists.approve_reason_code, reason_code_id, show=_reason, versioned=True)


class RetireReasonCodeView(Phase07View):
    required_action = lists.REASONS

    def post(self, request: Request, reason_code_id: uuid.UUID) -> Response:
        return command(
            self,
            lists.retire_reason_code,
            reason_code_id,
            show=_reason,
            body="ReasonRequest",
            versioned=True,
        )


# =============================================================================================== stations
def _station(s: m.ProductionStation) -> S.Row:
    return S.stations([s])[0]


class StationsView(Phase07View):
    required_action = "production.station.read"
    write_action = lists.STATIONS

    def get(self, request: Request) -> Response:
        qs = by_ids(request, m.ProductionStation.objects.filter(on_line(self)), {"line_id": "line_id"})
        return paginate_batch(request, self, qs, S.stations, ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        return command(
            self,
            lists.create_station,
            show=_station,
            status=201,
            body="StationCreateRequest",
            lists=("operation_template_ids",),
        )


class StationView(Phase07View):
    required_action = lists.STATIONS

    def patch(self, request: Request, station_id: uuid.UUID) -> Response:
        return command(
            self,
            lists.update_station,
            station_id,
            show=_station,
            body="StationUpdateRequest",
            versioned=True,
            lists=("operation_template_ids",),
        )


# =============================================================================== devices, offline events
class DevicesView(Phase07View):
    required_action = "production.terminal_device.read"
    write_action = DEVICE_MANAGE

    def get(self, request: Request) -> Response:
        qs = m.TerminalDevice.objects.filter(on_line(self))
        return paginate_batch(request, self, qs, S.devices, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        return undecided(self, "registerTerminalDevice", body="TerminalDeviceCreateRequest")


class RevokeDeviceView(Phase07View):
    required_action = DEVICE_MANAGE

    def post(self, request: Request, device_id: uuid.UUID) -> Response:
        return undecided(self, "revokeTerminalDevice", body="ReasonRequest", versioned=True)


class OfflineSyncView(Phase07View):
    """Nothing is recorded without the network (DEC-018, offline part (a)): the queue is refused."""

    required_action = "production.activity.record"

    def post(self, request: Request) -> Response:
        body_of(request, "OfflineSyncRequest")

        def run(*_: Any) -> Any:
            refuse(R7.OFFLINE_NOT_ALLOWED, detail="nothing is recorded without the network")

        return write(self, run)


class OfflineConflictsView(Phase07View):
    """None exists while offline work is not allowed. An operator sees what he captured himself."""

    required_action = CONFLICT_READ

    def get(self, request: Request) -> Response:
        seen = scope_q(
            self.caller(),
            self.required_action,
            unit_field="offline_event__activity__batch_operation__line__org_unit_id",
            owner_fields=("offline_event__captured_by",),
        )
        qs = m.OfflineConflict.objects.select_related("offline_event").filter(seen)
        if status := query_choice(request, "status", m.ConflictState):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.offline_conflicts, ordering=NEWEST)


class ResolveConflictView(Phase07View):
    required_action = "production.offline_conflict.resolve"

    def post(self, request: Request, offline_conflict_id: uuid.UUID) -> Response:
        return undecided(self, "resolveOfflineConflict", body="OfflineConflictResolveRequest", versioned=True)


# =============================================================================================== boards
class TerminalWorkView(Phase07View):
    """Only the caller's own work and what is ready on his line."""

    required_action = S.ACTIVITY_READ

    def get(self, request: Request) -> Response:
        with one_moment():
            now = db_now()
            items, truncated = boards.my_work(self.caller())
            out = {
                **S.own_day(boards.my_day(self.caller(), now)),
                "items": [S.work_item(w) for w in items],
                "server_time": utc_req(now),
                "offline_capture_allowed": False,
                "truncated": truncated,
            }
        return Response(out, headers=NO_STORE)


class CommandOutcomeView(Phase07View):
    """What became of an own write whose answer was lost; its key stands in ``Idempotency-Key`` as in the
    write itself. A key that is not recorded is closed by the question (REV-1071). Open to everybody who may
    send a write of PHASE_07 (:func:`require_sender`); it answers for the caller's own keys only."""

    permission_classes = [SessionOperation]  # an own request; the permission is one of several, asked below
    required_action = "production.activity.record"  # the one the contract names

    def post(self, request: Request) -> Response:
        require_sender(self)
        state = close_command(self.caller(), http_key(self), request_id=self.rid())
        return Response({"state": state.value, "as_of": utc_req(db_now())}, headers=NO_STORE)


class LineBoardView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request) -> Response:
        lines = LineInstance.objects.filter(line_filter(self, "org_unit_id"))
        lines = by_ids(request, lines, {"line_id": "pk"})
        with one_moment():
            now = db_now()
            rows, truncated = boards.line_board(list(lines.order_by("code", "pk")), now)
        out = {"items": [S.line_row(r) for r in rows], "as_of": utc_req(now), "truncated": truncated}
        return Response(out, headers=NO_STORE)


class CuttingBoardView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request) -> Response:
        qs = m.WorkBatch.objects.filter(of_batch(self, "pk"), status__in=boards.WORKING)
        qs = qs.filter(batch_kind="STANDARD")
        if "line_id" in request.query_params:
            there = by_ids(request, m.BatchOperation.objects.all(), {"line_id": "line_id"})
            qs = qs.filter(pk__in=there.values("work_batch_id"))

        def many(rows: Any) -> list[S.Row]:
            return [S.cutting_row(r) for r in boards.cutting_rows(self.caller(), rows)]

        with one_moment():
            response = paginate_batch(request, self, qs, many, ordering=NEWEST)
            response.data["as_of"] = utc_req(db_now())
        return response


class PublicBoardView(Phase07View):
    """DEC-121 (a). The one page of the hall screen, whose account reaches nothing else (``session_auth``)."""

    required_action = "production.public_board.read"
    allow_display = True

    def get(self, request: Request) -> Response:
        lines = LineInstance.objects.filter(line_filter(self, "org_unit_id"), status="ACTIVE")
        with one_moment():
            now, some = db_now(), list(lines.order_by("code", "pk")[: boards.MAX_LINES + 1])
            rows, shift = boards.public_board(some[: boards.MAX_LINES], now)
        out = {
            "business_date": local_day(now).isoformat(),
            "shift_title_fa": shift.title_fa,
            "shift_start_at": utc(shift.start_at),
            "shift_end_at": utc(shift.end_at),
            "lines": [S.public_line(r) for r in rows],
            "as_of": utc_req(now),
            "truncated": len(some) > boards.MAX_LINES,
        }
        return Response(out, headers=NO_STORE)


# =============================================================================================== maintenance
def _repair(o: m.MaintenanceOrder) -> S.Row:
    return S.maintenance_orders([m.MaintenanceOrder.objects.get(pk=o.pk)])[0]


def _instrument(i: m.MeasuringInstrument) -> S.Row:
    return S.instruments([i], local_day(db_now()))[0]


class MaintenanceOrdersView(Phase07View):
    required_action = ORDER_READ
    write_action = maintenance.ORDERS

    def get(self, request: Request) -> Response:
        qs = m.MaintenanceOrder.objects.filter(on_line(self, "machine__home_line"))
        qs = by_ids(request, qs, {"machine_id": "machine_id"})
        if status := query_choice(request, "status", m.MaintenanceOrderState):
            qs = qs.filter(status=status)
        return dated(paginate_batch(request, self, qs, S.maintenance_orders, ordering=NEWEST), db_now())

    def post(self, request: Request) -> Response:
        return command(
            self,
            maintenance.open_maintenance_order,
            show=_repair,
            status=201,
            body="MaintenanceOrderCreateRequest",
            keyed=True,
        )


class MaintenanceOrderView(Phase07View):
    required_action = ORDER_READ

    def get(self, request: Request, maintenance_order_id: uuid.UUID) -> Response:
        o = one(m.MaintenanceOrder.objects.filter(on_line(self, "machine__home_line")), maintenance_order_id)
        return etag_response(S.maintenance_orders([o])[0], o.row_version)


class SparePartNeedsView(Phase07View):
    required_action = maintenance.ORDERS

    def post(self, request: Request, maintenance_order_id: uuid.UUID) -> Response:
        return command(
            self,
            maintenance.add_spare_part_need,
            maintenance_order_id,
            show=_repair,
            status=201,
            body="SparePartNeedRequest",
            keyed=True,
        )


class CompleteMaintenanceOrderView(Phase07View):
    required_action = maintenance.ORDERS

    def post(self, request: Request, maintenance_order_id: uuid.UUID) -> Response:
        return command(
            self,
            maintenance.complete_maintenance_order,
            maintenance_order_id,
            show=_repair,
            body="MaintenanceOrderCompleteRequest",
            versioned=True,
        )


class CancelMaintenanceOrderView(Phase07View):
    required_action = maintenance.ORDERS

    def post(self, request: Request, maintenance_order_id: uuid.UUID) -> Response:
        return command(
            self,
            maintenance.cancel_maintenance_order,
            maintenance_order_id,
            show=_repair,
            body="ReasonRequest",
            versioned=True,
        )


class InstrumentsView(Phase07View):
    """Instruments belong to no line: a factory-wide grant sees them all."""

    required_action = INSTRUMENT_READ
    write_action = maintenance.INSTRUMENTS

    def get(self, request: Request) -> Response:
        qs, now = scoped(self, m.MeasuringInstrument.objects.all()), db_now()
        today = local_day(now)
        if state := query_choice(request, "calibration_state", CalibrationState):
            qs = qs.filter(pk__in=S.in_calibration_state(qs, state, today))

        def many(rows: Any) -> list[S.Row]:
            return S.instruments(rows, today)

        return dated(paginate_batch(request, self, qs, many, ordering=NEWEST), now)

    def post(self, request: Request) -> Response:
        return command(
            self,
            maintenance.register_measuring_instrument,
            show=_instrument,
            status=201,
            body="InstrumentCreateRequest",
            keyed=True,
        )


class CalibrationsView(Phase07View):
    """The history behind the state of an instrument; a missing certificate is null and has a state."""

    required_action = INSTRUMENT_READ
    write_action = maintenance.INSTRUMENTS

    def get(self, request: Request, instrument_id: uuid.UUID) -> Response:
        tool = one(scoped(self, m.MeasuringInstrument.objects.all()), instrument_id)
        qs = m.CalibrationRecord.objects.filter(instrument=tool)
        page = paginate_batch(request, self, qs, S.calibrations, ordering=("-calibrated_on", "-id"))
        return dated(page, db_now())

    def post(self, request: Request, instrument_id: uuid.UUID) -> Response:
        return command(
            self,
            maintenance.record_calibration,
            instrument_id,
            show=lambda r: S.calibrations([r])[0],
            status=201,
            body="CalibrationRecordRequest",
            keyed=True,
        )


class CalibrationCertificateView(Phase07View):
    """One file for one calibration (N7-13b), ``multipart/form-data`` with ``file`` only. The answer is the
    calibration, never the document: this right opens no other document and does not read this one."""

    required_action = maintenance.INSTRUMENTS
    parser_classes = [MultiPartParser]

    def post(self, request: Request, instrument_id: uuid.UUID, calibration_record_id: uuid.UUID) -> Response:
        tool = one(scoped(self, m.MeasuringInstrument.objects.all()), instrument_id)
        one(m.CalibrationRecord.objects.filter(instrument=tool), calibration_record_id)  # before any byte
        form: Any = request.data
        unknown = sorted((set(form.keys()) | set(request.FILES.keys())) - {"file"})
        if unknown:
            raise ValidationFailed(errors=[FieldError(str(k)[:64], "UNKNOWN_FIELD") for k in unknown])
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationFailed(errors=[FieldError("file", "REQUIRED")])
        if upload.size is None or upload.size > effective_int("document_upload_max_bytes"):
            raise PayloadTooLarge("the file exceeds document_upload_max_bytes (DEC-053)")
        data, name = upload.read(), str(upload.name or "upload")
        key = str(http_key(self))

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            row = maintenance.attach_certificate(
                caller,
                instrument_id,
                calibration_record_id,
                filename=name,
                data=data,
                idempotency_key=key,
                request_id=rid,
            )
            audit_noop(
                uow,
                action="production.attach_certificate.no_change",
                resource_type="production.command",
                resource_id=str(row.pk),
            )
            return stored(202, S.calibrations([row])[0])

        hashed = {"filename": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        return write(self, run, file=hashed)


class MaintenanceUnitsView(Phase07View):
    """What the form of a spare part need offers: code and name of the units in use, under the right that
    records the need. ``material.master.read`` stays closed to the officer."""

    required_action = maintenance.ORDERS

    def get(self, request: Request) -> Response:
        rows = maintenance.units_in_use(self.caller())
        return Response({"items": [{"code": c, "label_fa": n} for c, n in rows]}, headers=NO_STORE)
