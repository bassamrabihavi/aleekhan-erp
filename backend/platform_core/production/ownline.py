"""Own work begins and goes on only on an own line (packet part 4, question 7 (a), PROVISIONAL). Help on
another line is started by the supervisor of that line, who holds the right for the line itself; so whoever
does may start there.

The lines of a person come from the roster (PHASE_05): his home line and every line he is assigned to today.
All of them count; that is also who belongs to a line in the presence of a shift. The rule is about starting
and resuming only: work that runs is paused, counted and closed wherever it is."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Collection
from typing import Final

from django.db.models import Q, QuerySet

from platform_core.authz import policy as authz
from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.planning.calendar_windows import local_day
from platform_core.workforce.models import ShiftAssignment, WorkforceMember

from .p7common import line_scope, policy_in_force
from .refusals import OWN_LINE, R7, refuse

_RECORD: Final = "production.activity.record"
_WHY: Final = {
    R7.LINE_NOT_OWN: "the supervisor of that line starts it",
    R7.PERSON_HAS_NO_LINE: "no line is recorded for the caller; a supervisor starts it",
}


def assigned(day: dt.date) -> QuerySet[ShiftAssignment]:
    """The assignments to a line that hold on this day, ``[valid_from, valid_to)``."""
    ends = Q(valid_to__isnull=True) | Q(valid_to__gt=day)
    return ShiftAssignment.objects.filter(ends, status="ACTIVE", valid_from__lte=day)


def lines_of(member: WorkforceMember) -> list[uuid.UUID]:
    """The lines of a person today, the home line first."""
    lent = assigned(local_day(db_now())).filter(member=member).order_by("valid_from", "pk")
    home = [] if member.home_line_id is None else [member.home_line_id]
    return list(dict.fromkeys([*home, *lent.values_list("line_id", flat=True)]))


def refused_lines(caller: Caller, line_ids: Collection[uuid.UUID | None]) -> dict[uuid.UUID, R7]:
    """Those of the lines on which the caller may not start his own work, each with the reason."""
    member = WorkforceMember.objects.filter(user_id=caller.user_id, status="ACTIVE").first()
    mine = [] if member is None else lines_of(member)
    others = {x for x in line_ids if x is not None and x not in mine}
    others = {x for x in others if not authz.can(caller, _RECORD, line_scope(x))}
    option = policy_in_force().options.get(OWN_LINE)
    if option == "b" or not others:
        return {}
    if option != "a":
        return dict.fromkeys(others, R7.OWN_LINE_RULE_NOT_APPROVED)
    return dict.fromkeys(others, R7.LINE_NOT_OWN if mine else R7.PERSON_HAS_NO_LINE)


def own_line(caller: Caller, line_id: uuid.UUID, *, field: str) -> None:
    why = refused_lines(caller, [line_id]).get(line_id)
    if why is not None:
        refuse(why, field=field, detail=_WHY.get(why, f"no approved rule: {OWN_LINE}"))
