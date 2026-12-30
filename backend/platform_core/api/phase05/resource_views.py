"""``/resources/...`` (PHASE_05 / 05.4, pages 26 / 29 / 46): lines, resource calendars and their revisions
(DEC-013 / DEC-034 (a) APPROVED: approval with fresh MFA, approver != maker), working windows, the roster
(DEC-086 (a) APPROVED: a label per entry, never a personnel number / national id / phone), skills (proposed
-> approved by another holder of ``resource.skill.approve``), planned absences and shift assignments.

Line scope: a ``line_supervisor`` (LINE scope = ORG_UNIT assignment of the line's org unit) sees and writes
only the records of the lines of its org units (roster entry: its home line; assignment: its line). A
calendar is not line-bound: its reads need a GLOBAL grant. No shift time, break, holiday or crew is seeded -
every value is entered from the DEC-013 / DEC-034 answers.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.planning import calendar_windows as cw
from platform_core.planning.capacity import load_calendars
from platform_core.resources import calendars as cal
from platform_core.resources import lines as ln_engine
from platform_core.resources.models import CalendarRevision, CalendarShift, LineInstance, ResourceCalendar
from platform_core.workforce import roster
from platform_core.workforce.models import PlannedAbsence, ShiftAssignment, SkillValidity, WorkforceMember
from platform_core.workforce.namesakes import marked

from ..phase01.common import body_of, etag_response, if_match, query_choice, query_uuid, utc_req
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from . import serializers as S
from .common import Phase05View, clock, line_filter, must_exist, query_window, require_line, uuids

LINE_READ: Final = ln_engine.READ
LINE_MANAGE: Final = ln_engine.MANAGE
CAL_READ: Final = cal.READ
CAL_MANAGE: Final = cal.MANAGE
CAL_APPROVE: Final = cal.APPROVE
WF_READ: Final = roster.READ
WF_MANAGE: Final = roster.MANAGE
SKILL_APPROVE: Final = roster.SKILL_APPROVE
ABS_READ: Final = roster.ABSENCE_READ
ABS_MANAGE: Final = roster.ABSENCE_MANAGE


def _opt(data: dict[str, Any], key: str) -> Any:
    return data[key] if key in data else roster.UNSET


# =============================================================================================== lines
class LinesView(Phase05View):
    required_action = LINE_READ
    write_action = LINE_MANAGE

    def get(self, request: Request) -> Response:
        qs = LineInstance.objects.filter(line_filter(self, "org_unit_id"))
        return paginate_batch(request, self, qs, S.lines, ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "LineInstanceCreateRequest")
        types = uuids(data.get("product_type_ids"), "product_type_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            x = ln_engine.create_line(
                caller,
                code=data["code"],
                title_fa=data["title_fa"],
                product_type_ids=types,
                calendar_id=data.get("calendar_id"),
                org_unit_id=data.get("org_unit_id"),
                request_id=rid,
            )
            return stored(201, S.line(x), x.row_version)

        return write(self, run)


class LineView(Phase05View):
    required_action = LINE_READ
    write_action = LINE_MANAGE

    def get(self, request: Request, line_id: uuid.UUID) -> Response:
        x = must_exist(LineInstance.objects.filter(pk=line_id).first())
        require_line(self, x.pk)
        return etag_response(S.line(x), x.row_version)

    def patch(self, request: Request, line_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "LineInstanceUpdateRequest")
        types = (
            uuids(data["product_type_ids"], "product_type_ids")
            if "product_type_ids" in data
            else ln_engine.UNSET
        )

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            x = ln_engine.update_line(
                caller,
                line_id,
                expected_version=expected,
                title_fa=data.get("title_fa", ln_engine.UNSET),
                product_type_ids=types,
                calendar_id=data["calendar_id"] if "calendar_id" in data else ln_engine.UNSET,
                org_unit_id=data["org_unit_id"] if "org_unit_id" in data else ln_engine.UNSET,
                status=data.get("status", ln_engine.UNSET),
                request_id=rid,
            )
            return stored(200, S.line(x), x.row_version)

        return write(self, run)


# =============================================================================================== calendars
class CalendarsView(Phase05View):
    required_action = CAL_READ
    write_action = CAL_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, ResourceCalendar.objects.all())
        return paginate_batch(request, self, qs, S.calendars, ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ResourceCalendarCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = cal.create_calendar(
                caller,
                code=data["code"],
                title_fa=data["title_fa"],
                scope_kind=data["scope_kind"],
                request_id=rid,
            )
            return stored(201, S.calendar(c), c.row_version)

        return write(self, run)


class CalendarView(Phase05View):
    required_action = CAL_READ

    def get(self, request: Request, calendar_id: uuid.UUID) -> Response:
        c = object_or_404(self, ResourceCalendar.objects.all(), calendar_id)
        return etag_response(S.calendar(c), c.row_version)


class CalendarRevisionsView(Phase05View):
    required_action = CAL_READ
    write_action = CAL_MANAGE

    def get(self, request: Request, calendar_id: uuid.UUID) -> Response:
        object_or_404(self, ResourceCalendar.objects.all(), calendar_id)
        qs = CalendarRevision.objects.filter(calendar_id=calendar_id)
        return paginate_batch(request, self, qs, S.calendar_revisions, ordering=("-revision_no", "id"))

    def post(self, request: Request, calendar_id: uuid.UUID) -> Response:
        data = body_of(request, "CalendarRevisionCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            parent_id = data.get("copy_from_revision_id")
            cycle = None
            if parent_id is not None:  # the copy keeps the parent's rotation cycle (DEC-034 (a))
                cycle = (
                    CalendarRevision.objects.filter(pk=parent_id, calendar_id=calendar_id)
                    .values_list("rotation_cycle_days", flat=True)
                    .first()
                )
            r = cal.create_calendar_revision(
                caller,
                calendar_id,
                valid_from=data["valid_from"],
                valid_to=data.get("valid_to"),
                rotation_cycle_days=cycle,
                parent_revision_id=parent_id,
                change_reason=data.get("change_reason", ""),
                request_id=rid,
            )
            return stored(201, S.calendar_revision(r), r.row_version)

        return write(self, run)


def _content(data: dict[str, Any]) -> dict[str, Any]:
    """The validated body as engine values (clock times -> ``datetime.time``, ``-`` -> off)."""
    out: dict[str, Any] = {}
    for key in ("valid_from", "valid_to"):
        if key in data:
            out[key] = data[key]
    if "shifts" in data:
        out["shifts"] = [
            {
                "shift_code": s["shift_code"],
                "title_fa": s["title_fa"],
                "start_local": clock(s["start_local"]),
                "end_local": clock(s["end_local"]),
                "crosses_midnight": s["crosses_midnight"],
                "breaks": [
                    {
                        "start_local": clock(b["start_local"]),
                        "end_local": clock(b["end_local"]),
                        "counts_as_work": b["counts_as_work"],
                    }
                    for b in s["breaks"]
                ],
            }
            for s in data["shifts"]
        ]
    if "week_pattern" in data:
        out["week_pattern"] = data["week_pattern"]
    if "rotation" in data:
        rot = data["rotation"]
        out["rotation"] = (
            None
            if rot is None
            else {
                "cycle_days": rot["cycle_days"],
                "crews": [
                    {
                        "crew_code": c["crew_code"],
                        "shift_sequence": [None if x == "-" else x for x in c["shift_sequence"]],
                    }
                    for c in rot["crews"]
                ],
            }
        )
    if "exceptions" in data:
        out["exceptions"] = data["exceptions"]
    return out


class CalendarRevisionView(Phase05View):
    required_action = CAL_READ
    write_action = CAL_MANAGE

    def get(self, request: Request, calendar_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, CalendarRevision.objects.all(), calendar_revision_id)
        return etag_response(S.calendar_revision(r), r.row_version)

    def patch(self, request: Request, calendar_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        content = _content(body_of(request, "CalendarRevisionUpdateRequest"))

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = cal.replace_calendar_content(
                caller, calendar_revision_id, expected_version=expected, request_id=rid, **content
            )
            return stored(200, S.calendar_revision(r), r.row_version)

        return write(self, run)


class SubmitCalendarRevisionView(Phase05View):
    required_action = CAL_MANAGE

    def post(self, request: Request, calendar_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = cal.submit_calendar_revision(
                caller, calendar_revision_id, expected_version=expected, request_id=rid
            )
            return stored(200, S.calendar_revision(r), r.row_version)

        return write(self, run)


def _calendar_decision(approve: bool) -> type[Phase05View]:
    class _View(Phase05View):
        required_action = CAL_APPROVE

        def post(self, request: Request, calendar_revision_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, "OptionalNoteRequest" if approve else "ReasonRequest")

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                r = cal.decide_calendar_revision(
                    caller,
                    calendar_revision_id,
                    approve=approve,
                    expected_version=expected,
                    reason=data.get("note", "") if approve else data["reason"],
                    request_id=rid,
                )
                return stored(200, S.calendar_revision(r), r.row_version)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = ("Approve" if approve else "Reject") + "CalendarRevisionView"
    return _View


ApproveCalendarRevisionView = _calendar_decision(True)
RejectCalendarRevisionView = _calendar_decision(False)


class CalendarWorkingWindowsView(Phase05View):
    """Working windows of ONE revision (any status: a DRAFT is previewed before it is submitted), per shift,
    clipped to ``[from, to)``; ``crew_code`` selects a rotating crew (DEC-034 (a)). Days outside the
    revision's validity have no window; SHORT_DAY dates without hours are listed (never guessed)."""

    required_action = CAL_READ

    def get(self, request: Request, calendar_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, CalendarRevision.objects.all(), calendar_revision_id)
        lo, hi = query_window(request)
        crew = request.query_params.get("crew_code")
        defs = [
            d
            for d in load_calendars(
                [r.calendar_id], cw.local_day(lo), cw.local_day(hi), approved_only=False
            ).get(str(r.calendar_id), [])
            if d.revision_id == str(r.pk)
        ]
        code_of = {
            str(pk): code
            for pk, code in CalendarShift.objects.filter(calendar_revision=r).values_list("pk", "shift_code")
        }
        windows: list[dict[str, Any]] = []
        short: list[str] = []
        total = 0
        if defs:
            d = defs[0]
            day = cw.local_day(lo) - dt.timedelta(days=1)  # a night shift of the previous day reaches into lo
            while day <= cw.local_day(hi):
                if d.covers(day):
                    ids, is_short = cw.shifts_on(d, day, crew)
                    if is_short and lo <= _midnight(day) < hi:
                        short.append(day.isoformat())
                    for shift_id in ids:
                        for a, b in cw.clip(cw.shift_windows(d.shifts[shift_id], day), lo, hi):
                            windows.append(
                                {
                                    "start_at": utc_req(a),
                                    "end_at": utc_req(b),
                                    "shift_code": code_of.get(shift_id, ""),
                                    "crew_code": crew,
                                }
                            )
                            total += int((b - a).total_seconds() // 60)
                day += dt.timedelta(days=1)
        windows.sort(key=lambda w: (w["start_at"], w["shift_code"]))
        body = {
            "calendar_revision_id": str(r.pk),
            "from": utc_req(lo),
            "to": utc_req(hi),
            "crew_code": crew,
            "windows": windows[:2000],
            "short_days": short,
            "working_minutes": str(total),
        }
        return etag_response(body, r.row_version)


def _midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(0), tzinfo=cw.TEHRAN)


# =============================================================================================== roster
def _member_in_scope(view: Phase05View, member_id: uuid.UUID, action: str | None = None) -> WorkforceMember:
    m = must_exist(WorkforceMember.objects.filter(pk=member_id).first())
    require_line(view, m.home_line_id, action)
    return m


class MembersView(Phase05View):
    required_action = WF_READ
    write_action = WF_MANAGE

    def get(self, request: Request) -> Response:
        qs = WorkforceMember.objects.filter(line_filter(self, "home_line__org_unit_id"))
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            qs = qs.filter(home_line_id=line_id)
        rows = S.rows_of(S.listed_member)
        return paginate_batch(request, self, marked(qs), rows, ordering=("display_label", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "WorkforceMemberCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = roster.create_member(
                caller,
                display_label=data["display_label"],
                user_id=data.get("user_id"),
                home_line_id=data.get("home_line_id"),
                crew_code=data.get("crew_code"),
                request_id=rid,
            )
            return stored(201, S.member(m), m.row_version)

        return write(self, run)


class MemberView(Phase05View):
    required_action = WF_READ
    write_action = WF_MANAGE

    def get(self, request: Request, member_id: uuid.UUID) -> Response:
        m = _member_in_scope(self, member_id)
        return etag_response(S.member(m), m.row_version)

    def patch(self, request: Request, member_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "WorkforceMemberUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            m = roster.update_member(
                caller,
                member_id,
                expected_version=expected,
                display_label=_opt(data, "display_label"),
                home_line_id=_opt(data, "home_line_id"),
                crew_code=_opt(data, "crew_code"),
                status=_opt(data, "status"),
                request_id=rid,
            )
            return stored(200, S.member(m), m.row_version)

        return write(self, run)


class MemberSkillsView(Phase05View):
    required_action = WF_READ
    write_action = WF_MANAGE

    def get(self, request: Request, member_id: uuid.UUID) -> Response:
        _member_in_scope(self, member_id)
        qs = SkillValidity.objects.filter(member_id=member_id)
        return paginate_batch(request, self, qs, S.rows_of(S.skill), ordering=("-valid_from", "id"))

    def post(self, request: Request, member_id: uuid.UUID) -> Response:
        data = body_of(request, "MemberSkillProposeRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = roster.propose_skill(
                caller,
                member_id,
                resource_class_id=data["resource_class_id"],
                skill_status=data["skill_status"],
                valid_from=data["valid_from"],
                valid_to=data.get("valid_to"),
                request_id=rid,
            )
            return stored(201, S.skill(s), s.row_version)

        return write(self, run)


def _skill_action(kind: str) -> type[Phase05View]:
    class _View(Phase05View):
        required_action = SKILL_APPROVE

        def post(self, request: Request, skill_validity_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, "OptionalNoteRequest" if kind == "approve" else "ReasonRequest")

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if kind == "revoke":
                    s = roster.revoke_skill(
                        caller,
                        skill_validity_id,
                        expected_version=expected,
                        reason=data["reason"],
                        request_id=rid,
                    )
                else:
                    s = roster.decide_skill(
                        caller,
                        skill_validity_id,
                        approve=kind == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if kind == "approve" else data["reason"],
                        request_id=rid,
                    )
                return stored(200, S.skill(s), s.row_version)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = kind.capitalize() + "MemberSkillView"
    return _View


ApproveMemberSkillView = _skill_action("approve")
RejectMemberSkillView = _skill_action("reject")
RevokeMemberSkillView = _skill_action("revoke")


class AbsencesView(Phase05View):
    required_action = ABS_READ
    write_action = ABS_MANAGE

    def get(self, request: Request, member_id: uuid.UUID) -> Response:
        _member_in_scope(self, member_id)
        qs = PlannedAbsence.objects.filter(member_id=member_id)
        return paginate_batch(request, self, qs, S.rows_of(S.absence), ordering=("-start_at", "id"))

    def post(self, request: Request, member_id: uuid.UUID) -> Response:
        data = body_of(request, "PlannedAbsenceCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = roster.record_absence(
                caller,
                member_id,
                start_at=data["start_at"],
                end_at=data["end_at"],
                kind=data["kind"],
                request_id=rid,
            )
            return stored(201, S.absence(a), a.row_version)

        return write(self, run)


class CancelAbsenceView(Phase05View):
    required_action = ABS_MANAGE

    def post(self, request: Request, absence_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = roster.cancel_absence(caller, absence_id, expected_version=expected, request_id=rid)
            return stored(200, S.absence(a), a.row_version)

        return write(self, run)


class ShiftAssignmentsView(Phase05View):
    required_action = WF_READ
    write_action = WF_MANAGE

    def get(self, request: Request) -> Response:
        qs = ShiftAssignment.objects.filter(line_filter(self, "line__org_unit_id"))
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            qs = qs.filter(line_id=line_id)
        member_id = query_uuid(request, "member_id")
        if member_id is not None:
            qs = qs.filter(member_id=member_id)
        status = query_choice(request, "status", ("ACTIVE", "ENDED"))
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.assignment), ordering=("-valid_from", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ShiftAssignmentCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = roster.create_shift_assignment(
                caller,
                member_id=data["member_id"],
                line_id=data["line_id"],
                calendar_id=data["calendar_id"],
                valid_from=data["valid_from"],
                valid_to=data.get("valid_to"),
                crew_code=data.get("crew_code"),
                request_id=rid,
            )
            return stored(201, S.assignment(a), a.row_version)

        return write(self, run)


class EndShiftAssignmentView(Phase05View):
    required_action = WF_MANAGE

    def post(self, request: Request, shift_assignment_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ShiftAssignmentEndRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = roster.end_shift_assignment(
                caller,
                shift_assignment_id,
                expected_version=expected,
                valid_to=data["valid_to"],
                reason=data["reason"],
                request_id=rid,
            )
            return stored(200, S.assignment(a), a.row_version)

        return write(self, run)
