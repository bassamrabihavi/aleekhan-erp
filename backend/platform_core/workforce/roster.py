"""Planning roster use cases (PHASE_05 / 05.4; page 31 roster; DEC-086 (= N5-3 (a)) PROVISIONAL, DEC-068).

* Roster entries (``resource.workforce.manage``): a display label (may be a pseudonym), an optional link to a
  platform user, home line and crew - nothing else (no salary, contract, contact or performance column,
  INV-05-14). ACTIVE <-> INACTIVE (no delete).
* Skills: proposed by ``resource.workforce.manage`` (a PHASE_04 resource class of kind SKILL, TRAINED /
  LEARNER, validity dates), decided by ``resource.skill.approve`` (fresh MFA, approver != proposer, reason on
  reject); an APPROVED validity can be revoked (reason). Two APPROVED validities of one member and class never
  overlap (``PERIOD_OVERLAP``; DB EXCLUDE as second line).
* Planned absences (``resource.absence.manage``, LINE scope of the member's home line): kind and interval
  only - **no reason text is stored or accepted** (S3 minimisation); RECORDED absences of one member never
  overlap.
* Shift assignments (``resource.workforce.manage``): member -> line / calendar / crew on ``[valid_from,
  valid_to)``; one ACTIVE assignment per member at a time (``PERIOD_OVERLAP``); ended with an end date.

Every write: one unit of work (chain lock, then row lock), ``expected_version`` on state changes (412),
audit + catalogued outbox event (ids / codes only - never the label, a date or a reason).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any, Final

from django.db.models import Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.opc_models import ResourceClass
from platform_core.identity.models import AccountKind, User
from platform_core.planning.common import CREW_PATTERN
from platform_core.planning.machines import ABSENCE, MEMBER, SHIFT_ASSIGNMENT, SKILL
from platform_core.planning.p5common import (
    authorize,
    authorize_line,
    check_version,
    edge5,
    interval,
    lock,
    not_same,
    reason5,
    record5,
    text5,
    uuid5_of,
)
from platform_core.planning.refusals import R5, refuse
from platform_core.resources.models import LineInstance, ResourceCalendar

from .models import (
    AbsenceKind,
    AbsenceStatus,
    AssignmentStatus,
    PlannedAbsence,
    ShiftAssignment,
    SkillLevel,
    SkillStatus,
    SkillValidity,
    WorkforceMember,
)

READ: Final = "resource.workforce.read"
MANAGE: Final = "resource.workforce.manage"
SKILL_APPROVE: Final = "resource.skill.approve"
ABSENCE_READ: Final = "resource.absence.read"
ABSENCE_MANAGE: Final = "resource.absence.manage"
MEMBER_RES: Final = "workforce.member"
SKILL_RES: Final = "workforce.skill"
ABSENCE_RES: Final = "workforce.absence"
ASSIGN_RES: Final = "workforce.shift_assignment"
LABEL_MAX: Final = 64  # workforce_member.display_label
_CREW_RE: Final = re.compile(CREW_PATTERN)
UNSET: Final = object()


def _date(value: Any, *, field: str, required: bool = True) -> dt.date | None:
    if value is None and not required:
        return None
    if not isinstance(value, dt.date) or isinstance(value, dt.datetime):
        refuse(R5.INVALID, field=field)
    return value


def _range(lo: dt.date, hi: dt.date | None, *, field: str = "valid_to") -> None:
    if hi is not None and not lo < hi:
        refuse(R5.INTERVAL_INVALID, field=field, detail="validity is half-open [valid_from, valid_to)")


def _crew(value: Any) -> str | None:
    if value is None:
        return None
    c = text5(value, field="crew_code", max_len=16, required=True)
    if not _CREW_RE.fullmatch(c):
        refuse(R5.INVALID, field="crew_code")
    return c


def _line(value: Any, *, field: str = "home_line_id", required: bool = False) -> uuid.UUID | None:
    if value is None:
        if required:
            refuse(R5.REQUIRED, field=field)
        return None
    lid = uuid5_of(value, field=field)
    if not LineInstance.objects.filter(pk=lid).exists():
        refuse(R5.INVALID, field=field)
    return lid


def _dates_overlap(a0: dt.date, a1: dt.date | None, b0: dt.date, b1: dt.date | None) -> bool:
    return (a1 is None or b0 < a1) and (b1 is None or a0 < b1)


# ------------------------------------------------------------------------------------------- members
def _m_payload(m: WorkforceMember) -> dict[str, Any]:
    return {"id": str(m.pk), "status": m.status}


def create_member(
    caller: Caller,
    *,
    display_label: str,
    user_id: Any = None,
    home_line_id: Any = None,
    crew_code: Any = None,
    request_id: uuid.UUID | None = None,
) -> WorkforceMember:
    authorize(caller, MANAGE)
    label = text5(display_label, field="display_label", max_len=LABEL_MAX, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        uid = None
        if user_id is not None:
            uid = uuid5_of(user_id, field="user_id")
            if not User.objects.filter(pk=uid).exists():
                refuse(R5.INVALID, field="user_id")
            if User.objects.filter(pk=uid, account_kind=AccountKind.DISPLAY).exists():
                refuse(R5.INVALID, field="user_id", detail="the hall screen is not a person (DEC-121)")
            if WorkforceMember.objects.filter(user_id=uid).exists():
                refuse(R5.INVALID, field="user_id", detail="the user already has a roster entry")
        m = WorkforceMember.objects.create(
            display_label=label,
            user_id=uid,
            home_line_id=_line(home_line_id),
            crew_code=_crew(crew_code),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        m.refresh_from_db()
        record5(uow, resource=MEMBER_RES, verb="create", event="created", obj=m, payload=_m_payload(m))
    return m


def update_member(
    caller: Caller,
    member_id: uuid.UUID,
    *,
    expected_version: int,
    display_label: Any = UNSET,
    home_line_id: Any = UNSET,
    crew_code: Any = UNSET,
    status: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> WorkforceMember:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(WorkforceMember, member_id)
        check_version(m, expected_version)
        values: dict[str, Any] = {}
        if display_label is not UNSET:
            values["display_label"] = text5(
                display_label, field="display_label", max_len=LABEL_MAX, required=True
            )
        if home_line_id is not UNSET:
            values["home_line_id"] = _line(home_line_id)
        if crew_code is not UNSET:
            values["crew_code"] = _crew(crew_code)
        if status is not UNSET and status != m.status:
            edge5(MEMBER, m.status, str(status))
            values["status"] = status
        before = _m_payload(m)
        WorkforceMember.objects.filter(pk=m.pk).update(
            updated_by_id=caller.user_id, updated_at=Now(), **values
        )
        m.refresh_from_db()
        record5(
            uow,
            resource=MEMBER_RES,
            verb="update",
            event="changed",
            obj=m,
            payload=_m_payload(m),
            before=before,
            after={"fields": sorted(values)},
        )
    return m


# ------------------------------------------------------------------------------------------- skills
def _s_payload(s: SkillValidity) -> dict[str, Any]:
    return {
        "id": str(s.pk),
        "member_id": str(s.member_id),
        "resource_class_id": str(s.resource_class_id),
        "status": s.status,
    }


def propose_skill(
    caller: Caller,
    member_id: uuid.UUID,
    *,
    resource_class_id: Any,
    skill_status: str,
    valid_from: dt.date,
    valid_to: dt.date | None = None,
    request_id: uuid.UUID | None = None,
) -> SkillValidity:
    authorize(caller, MANAGE)
    if skill_status not in SkillLevel.values:
        refuse(R5.INVALID, field="skill_status")
    lo = _date(valid_from, field="valid_from")
    hi = _date(valid_to, field="valid_to", required=False)
    assert lo is not None
    _range(lo, hi)
    cid = uuid5_of(resource_class_id, field="resource_class_id")
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(WorkforceMember, member_id)
        if not ResourceClass.objects.filter(pk=cid, kind="SKILL").exists():
            refuse(R5.INVALID, field="resource_class_id", detail="a resource class of kind SKILL")
        s = SkillValidity.objects.create(
            member=m,
            resource_class_id=cid,
            skill_status=skill_status,
            valid_from=lo,
            valid_to=hi,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        s.refresh_from_db()
        record5(uow, resource=SKILL_RES, verb="propose", event="proposed", obj=s, payload=_s_payload(s))
    return s


def decide_skill(
    caller: Caller,
    skill_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> SkillValidity:
    authorize(caller, SKILL_APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = SkillStatus.APPROVED if approve else SkillStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        member_id = SkillValidity.objects.filter(pk=skill_id).values_list("member_id", flat=True).first()
        if member_id is not None:
            lock(WorkforceMember, member_id)  # serialises approvals of one member (overlap check)
        s = lock(SkillValidity, skill_id)
        check_version(s, expected_version)
        not_same(caller, s.proposed_by_id, R5.DECIDER_IS_PROPOSER, field="skill")
        edge5(SKILL, s.status, target)
        if approve:
            for other in SkillValidity.objects.filter(
                member_id=s.member_id, resource_class_id=s.resource_class_id, status=SkillStatus.APPROVED
            ).exclude(pk=s.pk):
                if _dates_overlap(s.valid_from, s.valid_to, other.valid_from, other.valid_to):
                    refuse(R5.PERIOD_OVERLAP, field="valid_from", detail="an approved validity overlaps")
        SkillValidity.objects.filter(pk=s.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        s.refresh_from_db()
        record5(
            uow,
            resource=SKILL_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=s,
            payload=_s_payload(s),
            reason=note,
        )
    return s


def revoke_skill(
    caller: Caller,
    skill_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> SkillValidity:
    authorize(caller, SKILL_APPROVE)
    why = reason5(reason, max_len=1000)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(SkillValidity, skill_id)
        check_version(s, expected_version)
        edge5(SKILL, s.status, SkillStatus.REVOKED)
        SkillValidity.objects.filter(pk=s.pk).update(
            status=SkillStatus.REVOKED,
            revoked_by_id=caller.user_id,
            revoked_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        s.refresh_from_db()
        record5(
            uow, resource=SKILL_RES, verb="revoke", event="revoked", obj=s, payload=_s_payload(s), reason=why
        )
    return s


# ------------------------------------------------------------------------------------------- absences
def _a_payload(a: PlannedAbsence) -> dict[str, Any]:
    return {"id": str(a.pk), "member_id": str(a.member_id), "status": a.status}


def record_absence(
    caller: Caller,
    member_id: uuid.UUID,
    *,
    start_at: dt.datetime,
    end_at: dt.datetime,
    kind: str,
    request_id: uuid.UUID | None = None,
) -> PlannedAbsence:
    """Kind and interval only (S3): no reason is accepted or stored."""
    home = WorkforceMember.objects.filter(pk=member_id).values_list("home_line_id", flat=True).first()
    authorize_line(caller, ABSENCE_MANAGE, home)
    if kind not in AbsenceKind.values:
        refuse(R5.INVALID, field="kind")
    s, e = interval(start_at, end_at)
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(WorkforceMember, member_id)
        # REV-0537: the line scope is checked again on the locked row (a concurrent move to another line)
        authorize_line(caller, ABSENCE_MANAGE, m.home_line_id)
        if PlannedAbsence.objects.filter(
            member=m, status=AbsenceStatus.RECORDED, start_at__lt=e, end_at__gt=s
        ).exists():
            refuse(R5.PERIOD_OVERLAP, field="start_at", detail="a recorded absence of the member overlaps")
        a = PlannedAbsence.objects.create(
            member=m,
            start_at=s,
            end_at=e,
            kind=kind,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        a.refresh_from_db()
        record5(uow, resource=ABSENCE_RES, verb="record", event="recorded", obj=a, payload=_a_payload(a))
    return a


def cancel_absence(
    caller: Caller, absence_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> PlannedAbsence:
    """RECORDED -> CANCELLED (no reason: an absence carries no reason text, S3)."""
    home = PlannedAbsence.objects.filter(pk=absence_id).values_list("member__home_line_id", flat=True).first()
    authorize_line(caller, ABSENCE_MANAGE, home)
    with unit_of_work(caller.context(request_id)) as uow:
        a = lock(PlannedAbsence, absence_id)
        # REV-0537: lock the member and check the line scope on its current home line
        authorize_line(caller, ABSENCE_MANAGE, lock(WorkforceMember, a.member_id).home_line_id)
        check_version(a, expected_version)
        edge5(ABSENCE, a.status, AbsenceStatus.CANCELLED)
        PlannedAbsence.objects.filter(pk=a.pk).update(
            status=AbsenceStatus.CANCELLED, updated_by_id=caller.user_id, updated_at=Now()
        )
        a.refresh_from_db()
        record5(uow, resource=ABSENCE_RES, verb="cancel", event="cancelled", obj=a, payload=_a_payload(a))
    return a


# ------------------------------------------------------------------------------------------- shift assignment
def _sa_payload(x: ShiftAssignment) -> dict[str, Any]:
    return {"id": str(x.pk), "member_id": str(x.member_id), "line_id": str(x.line_id), "status": x.status}


def create_shift_assignment(
    caller: Caller,
    *,
    member_id: Any,
    line_id: Any,
    calendar_id: Any,
    valid_from: dt.date,
    valid_to: dt.date | None = None,
    crew_code: Any = None,
    request_id: uuid.UUID | None = None,
) -> ShiftAssignment:
    authorize(caller, MANAGE)
    lo = _date(valid_from, field="valid_from")
    hi = _date(valid_to, field="valid_to", required=False)
    assert lo is not None
    _range(lo, hi)
    mid = uuid5_of(member_id, field="member_id")
    with unit_of_work(caller.context(request_id)) as uow:
        m = WorkforceMember.objects.select_for_update().filter(pk=mid).first()
        if m is None:
            refuse(R5.INVALID, field="member_id")
        lid = _line(line_id, field="line_id", required=True)
        assert lid is not None
        cid = uuid5_of(calendar_id, field="calendar_id")
        if not ResourceCalendar.objects.filter(pk=cid).exists():
            refuse(R5.INVALID, field="calendar_id")
        clash = ShiftAssignment.objects.filter(member=m, status=AssignmentStatus.ACTIVE).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gt=lo)
        )
        if hi is not None:
            clash = clash.filter(valid_from__lt=hi)
        if clash.exists():
            refuse(
                R5.PERIOD_OVERLAP, field="valid_from", detail="an active assignment of the member overlaps"
            )
        x = ShiftAssignment.objects.create(
            member=m,
            line_id=lid,
            calendar_id=cid,
            crew_code=_crew(crew_code),
            valid_from=lo,
            valid_to=hi,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        x.refresh_from_db()
        record5(uow, resource=ASSIGN_RES, verb="create", event="created", obj=x, payload=_sa_payload(x))
    return x


def end_shift_assignment(
    caller: Caller,
    assignment_id: uuid.UUID,
    *,
    expected_version: int,
    valid_to: dt.date,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> ShiftAssignment:
    """ACTIVE -> ENDED with an end date after the start (and not after an existing end date)."""
    authorize(caller, MANAGE)
    why = reason5(reason)
    hi = _date(valid_to, field="valid_to")
    assert hi is not None
    with unit_of_work(caller.context(request_id)) as uow:
        x = lock(ShiftAssignment, assignment_id)
        check_version(x, expected_version)
        edge5(SHIFT_ASSIGNMENT, x.status, AssignmentStatus.ENDED)
        _range(x.valid_from, hi)
        if x.valid_to is not None and hi > x.valid_to:
            refuse(
                R5.INTERVAL_INVALID, field="valid_to", detail="an assignment is never extended by ending it"
            )
        ShiftAssignment.objects.filter(pk=x.pk).update(
            status=AssignmentStatus.ENDED, valid_to=hi, updated_by_id=caller.user_id, updated_at=Now()
        )
        x.refresh_from_db()
        record5(
            uow, resource=ASSIGN_RES, verb="end", event="ended", obj=x, payload=_sa_payload(x), reason=why
        )
    return x


__all__ = [
    "ABSENCE_MANAGE",
    "ABSENCE_READ",
    "MANAGE",
    "READ",
    "SKILL_APPROVE",
    "UNSET",
    "cancel_absence",
    "create_member",
    "create_shift_assignment",
    "decide_skill",
    "end_shift_assignment",
    "propose_skill",
    "record_absence",
    "revoke_skill",
    "update_member",
]
