"""DEC-160 (a), APPROVED 2026-12-30: own work begins and goes on only on an own line; the supervisor
of a line starts it for a helper (synthetic data)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from platform_core.authz.policy import Caller
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import give_role
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.identity.models import User
from platform_core.planning.calendar_windows import local_day
from platform_core.production import floor, ownline, p7common
from platform_core.production import models as m
from platform_core.production.policy import IN_FORCE, Policy
from platform_core.production.refusals import OWN_LINE, R7
from platform_core.workforce.models import ShiftAssignment, WorkforceMember

from .phase07_floor import Doubles, doubles, key, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, fix
from .test_phase07_orders import rows

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


def lend(member: Any, line: Any, start: int = 0, end: int | None = None) -> ShiftAssignment:
    """An assignment from ``start`` to ``end`` days from today (the end does not belong to it)."""
    today = local_day(db_now())
    return ShiftAssignment.objects.create(
        member=member,
        line=line,
        calendar=f5.calendar(),
        valid_from=today + timedelta(days=start),
        valid_to=None if end is None else today + timedelta(days=end),
    )


def pause(p: Plant, a: Any, who: Caller) -> Any:
    a.refresh_from_db()
    return floor.pause_activity(
        who, a.pk, reason_code_id=p.reasons["PAUSE"].pk, expected_version=a.row_version
    )


def resume(a: Any, who: Caller) -> Any:
    a.refresh_from_db()
    return floor.resume_activity(who, a.pk, expected_version=a.row_version)


def test_another_line_is_refused_and_its_supervisor_starts_for_the_helper(plant: Plant) -> None:
    helper, member = plant.person(new_line())
    before = rows()
    with refuses(R7.LINE_NOT_OWN):
        begin(plant, caller=helper)
    assert rows() == before
    with pytest.raises(NotFound):  # the supervisor of the helper's own line is not the one
        begin(plant, caller=supervisor(member.home_line), member_ids=[member.pk])
    a = begin(plant, caller=plant.sup, member_ids=[member.pk])
    count(plant, a, 2, caller=helper)
    pause(plant, a, helper)
    with refuses(R7.LINE_NOT_OWN):
        resume(a, helper)
    a.refresh_from_db()
    assert a.state == "PAUSED"
    resume(a, plant.sup)
    pause(plant, a, helper)
    a.refresh_from_db()
    assert floor.close_activity(helper, a.pk, expected_version=a.row_version).state == "CLOSED"
    with refuses(R7.LINE_NOT_OWN):  # and it does not begin again by itself
        begin(plant, caller=helper)


def test_every_line_of_the_person_counts_while_it_holds(plant: Plant) -> None:
    for start, end in ((-3, 0), (1, None), (-3, 5)):  # over, not begun, ended by the planner
        guest, member = plant.person(new_line())
        lent = lend(member, plant.line, start, end)
        if end == 5:
            ShiftAssignment.objects.filter(pk=lent.pk).update(status="ENDED")
        with refuses(R7.LINE_NOT_OWN):
            begin(plant, caller=guest)
    helper, member = plant.person(new_line())
    lend(member, plant.line, 0, 1)  # today only
    assert ownline.lines_of(member) == [member.home_line_id, plant.line.pk]
    a = begin(plant, caller=helper)
    pause(plant, a, helper)
    assert resume(a, helper).state == "RUNNING"
    assert not ownline.refused_lines(helper, [member.home_line_id, plant.line.pk, None])


def test_a_person_without_a_line_is_told_so(plant: Plant) -> None:
    a = begin(plant)
    pause(plant, a, plant.operator)
    WorkforceMember.objects.filter(pk=plant.member.pk).update(home_line=None)
    with refuses(R7.PERSON_HAS_NO_LINE):
        begin(plant)
    with refuses(R7.PERSON_HAS_NO_LINE):
        resume(a, plant.operator)
    lend(plant.member, plant.line)  # the assignment is enough
    resume(a, plant.operator)
    begin(plant)


def test_rework_follows_the_same_rule(plant: Plant) -> None:
    w = fix(plant, begin(plant), 1)
    helper, member = plant.person(new_line())

    def start(who: Caller, **over: Any) -> m.ProductionActivity:
        return floor.start_rework_activity(who, w.pk, idempotency_key=key(), **over)

    with refuses(R7.LINE_NOT_OWN):
        start(helper)
    assert start(plant.sup, member_ids=[member.pk]).pass_kind == "REWORK"
    assert start(plant.operator).state == "RUNNING"


def test_who_supervises_the_line_may_start_there_himself(plant: Plant) -> None:
    """The right for the line itself counts: supervising another line gives nothing here."""
    elsewhere = new_line()
    both, _ = plant.person(elsewhere)
    account = User.objects.get(pk=both.user_id)
    give_role(account, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=elsewhere.org_unit)
    with refuses(R7.LINE_NOT_OWN):
        begin(plant, caller=both)
    give_role(account, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=plant.line.org_unit)
    assert begin(plant, caller=both).state == "RUNNING"


def test_a_repeated_start_answers_after_the_person_moved(plant: Plant) -> None:
    k = key()
    a = begin(plant, idempotency_key=k)
    WorkforceMember.objects.filter(pk=plant.member.pk).update(home_line=new_line())
    assert begin(plant, idempotency_key=k).pk == a.pk
    with refuses(R7.LINE_NOT_OWN):
        begin(plant)


def test_the_switch(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    helper, _ = plant.person(new_line())
    left = {k: v for k, v in IN_FORCE.options.items() if k != OWN_LINE}
    monkeypatch.setattr(p7common, "IN_FORCE", Policy(left))  # the line in policy.APPROVED is gone
    with refuses(R7.OWN_LINE_RULE_NOT_APPROVED):
        begin(plant, caller=helper)
    begin(plant)  # the own line needs no decision
    monkeypatch.setattr(p7common, "IN_FORCE", Policy({**IN_FORCE.options, OWN_LINE: "b"}))
    assert begin(plant, caller=helper).state == "RUNNING"
