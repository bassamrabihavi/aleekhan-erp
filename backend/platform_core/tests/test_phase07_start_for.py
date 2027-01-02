"""What the supervisor reads before he starts work for other people: who of another line can help, and what
the start will check (synthetic data)."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from typing import Any

import pytest
from django.db import connection
from django.db.models.functions import Now
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase01_factories import SYN, user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, AleekhanError, NotFound
from platform_core.identity.models import User
from platform_core.planning.calendar_windows import local_day
from platform_core.production import models as m
from platform_core.production import startfor
from platform_core.production.refusals import R7
from platform_core.workforce.models import SkillValidity, WorkforceMember
from platform_core.workforce.namesakes import marked

from .phase07_floor import Doubles, doubles, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, _need, begin, count, finish, fix
from .test_phase07_orders import rows, uid
from .test_phase07_own_line import lend, pause

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


def names(p: Plant, q: str, caller: Any = None) -> list[str]:
    return [h.display_label for h in startfor.helpers(caller or p.sup, p.line.pk, q)[0]]


def needs(p: Plant, *people: Any, name: str = "cut", **over: Any) -> startfor.StartNeeds:
    caller = over.pop("caller", p.sup)
    return startfor.start_needs(caller, p.op(name).pk, member_ids=[x.pk for x in people], **over)


# ---------------------------------------------------------------------------------------- who can help
def test_people_of_other_lines_by_name_and_nobody_else(plant: Plant) -> None:
    far = new_line()
    _, helper = plant.person(far, display_label="SYN آزاد کریمی")
    f5.member(display_label="SYN بی خط")
    gone = f5.member(display_label="SYN رفته", home_line=far)
    WorkforceMember.objects.filter(pk=gone.pk).update(status="INACTIVE")
    f5.member(display_label="SYN خودی", home_line=plant.line)
    assert names(plant, "syn") == ["SYN آزاد کریمی", "SYN بی خط"]
    # Arabic letters, a half-space for a space, and spaces around it
    assert names(plant, " كريمي ") == ["SYN آزاد کریمی"] and names(plant, "بی\u200cخط") == ["SYN بی خط"]
    assert names(plant, "%%") == names(plant, "__") == []
    (found,), more = startfor.helpers(plant.sup, plant.line.pk, "آزاد")
    assert (
        found == startfor.Helper(helper.pk, "SYN آزاد کریمی", far.pk, far.title_fa, False, None) and not more
    )
    # nothing else of a person ever leaves this read
    fields = [f.name for f in dataclasses.fields(startfor.Helper)]
    assert fields == ["member_id", "display_label", "home_line_id", "home_line_title_fa", "busy", "name_mark"]


def test_people_of_one_name_are_told_apart(plant: Plant) -> None:
    """REV-1964, REV-2101: the username, while anybody else who counts goes by the same name."""
    far, same = new_line(), f"SYN علی رضایی {SYN}"
    (one, a), (two, b) = (plant.person(far, display_label=same) for _ in range(2))
    third = f5.member(display_label=same, home_line=far)  # no account: no username to show
    login = {x.user_id: User.objects.get(pk=x.user_id).username for x in (one, two)}

    def marks() -> dict[Any, str | None]:
        return {h.member_id: h.name_mark for h in startfor.helpers(plant.sup, plant.line.pk, "رضایی")[0]}

    assert set(marks().values()) == {login[one.user_id], login[two.user_id], None}
    assert (marks()[a.pk], marks()[b.pk]) == (login[one.user_id], login[two.user_id])
    User.objects.filter(pk=two.user_id).update(status="DISABLED")
    # he can still be chosen from the list of people, and so can the one without an account
    assert (marks()[a.pk], marks()[b.pk]) == (login[one.user_id], login[two.user_id])
    WorkforceMember.objects.filter(pk__in=(b.pk, third.pk)).update(status="INACTIVE")
    assert marks() == {a.pk: None}  # one of them left, and his account is disabled: nobody else
    User.objects.filter(pk=two.user_id).update(
        status="LOCKED", locked_until=db_now() + timedelta(hours=1), display_name=same
    )
    assert marks() == {a.pk: login[one.user_id]}  # an account that is only locked counts by itself
    User.objects.filter(pk=two.user_id).update(status="DISABLED")
    assert marks() == {a.pk: None}
    # another one who is not in this answer, by the name of his account, with Arabic letters
    User.objects.filter(pk=plant.operator.user_id).update(display_name=f"SYN علي رضايي {SYN}")
    assert marks() == {a.pk: login[one.user_id]}
    WorkforceMember.objects.filter(pk=a.pk).update(display_label="SYN علی رضایی دوم")
    assert marks()[a.pk] is None


def test_names_before_the_first_sign_in_without_an_account_and_with_two_spaces(plant: Plant) -> None:
    """REV-2101: the three cases of the reviewer, and the crew as the mark of who has no account."""
    far = new_line()

    def marks(part: str) -> dict[Any, str | None]:
        return {h.member_id: h.name_mark for h in startfor.helpers(plant.sup, plant.line.pk, part)[0]}

    (one, a), (two, b) = (plant.person(far, display_label="SYN زهرا محمدی") for _ in range(2))
    login = {x.user_id: User.objects.get(pk=x.user_id).username for x in (one, two)}
    User.objects.filter(pk__in=(one.user_id, two.user_id)).update(status="CREATED")
    assert marks("زهرا") == {a.pk: login[one.user_id], b.pk: login[two.user_id]}
    # one name typed with two spaces and a space behind it; found with either
    spaced, c = plant.person(far, display_label="SYN مینا  احمدی")
    _, d = plant.person(far, display_label="SYN مینا احمدی")
    assert set(marks("مینا احمدی")) == set(marks("مینا   احمدی")) == {c.pk, d.pk}
    assert marks("مینا")[c.pk] == User.objects.get(pk=spaced.user_id).username
    assert startfor.helpers(plant.sup, plant.line.pk, "SYN مینا")[0]
    with refuses(R7.INVALID):  # two half-spaces are no part of a name
        startfor.helpers(plant.sup, plant.line.pk, "\u200c\u200c")
    # without an account: the crew, only when it tells them apart, and never an invented mark
    who, e = plant.person(far, display_label="SYN لیلا کاظمی")
    f, g = (f5.member(display_label="SYN لیلا کاظمی", home_line=far) for _ in range(2))
    user = User.objects.get(pk=who.user_id).username
    assert marks("لیلا") == {e.pk: user, f.pk: None, g.pk: None}
    WorkforceMember.objects.filter(pk__in=(e.pk, f.pk)).update(crew_code="A")
    assert marks("لیلا") == {e.pk: user, f.pk: "A", g.pk: None}
    WorkforceMember.objects.filter(pk=g.pk).update(crew_code="A")
    assert marks("لیلا") == {e.pk: user, f.pk: None, g.pk: None}
    WorkforceMember.objects.filter(pk=g.pk).update(crew_code="B")
    assert marks("لیلا") == {e.pk: user, f.pk: "A", g.pk: "B"}


def test_the_list_of_people_marks_them_without_a_query_for_each(plant: Plant) -> None:
    """The same mark for everybody of a line, in ``/resources/workforce`` and in the presence."""
    same = f"SYN نام یکی {SYN}"
    with CaptureQueriesContext(connection) as few:
        list(marked(WorkforceMember.objects.filter(home_line=plant.line)))
    pair = [plant.person(plant.line, display_label=same) for _ in range(2)]
    with CaptureQueriesContext(connection) as many:
        people = marked(WorkforceMember.objects.filter(home_line=plant.line))
        found = {p.pk: p.name_mark for p in people}  # type: ignore[attr-defined]
    assert found == {plant.member.pk: None} | {
        p.pk: User.objects.get(pk=who.user_id).username for who, p in pair
    }
    assert len(few) == len(many) == 1


def test_busy_is_open_work_anywhere(plant: Plant) -> None:
    _, helper = plant.person(new_line(), display_label="SYN کمکی")

    def busy() -> bool:
        ((one,), _) = startfor.helpers(plant.sup, plant.line.pk, "کمکی")
        return one.busy

    assert not busy()
    a = begin(plant, caller=plant.sup, member_ids=[helper.pk])
    assert busy()
    pause(plant, a, plant.sup)
    assert not busy()


def test_one_answer_is_short_and_says_so(plant: Plant) -> None:
    far = new_line()
    for i in range(startfor.MOST):
        f5.member(display_label=f"SYN انبوه {i:02d}", home_line=far)
    found, more = startfor.helpers(plant.sup, plant.line.pk, "انبوه")
    assert len(found) == startfor.MOST and not more
    f5.member(display_label="SYN انبوه 99", home_line=far)
    with CaptureQueriesContext(connection) as nobody:
        assert names(plant, "هیچ‌کس") == []
    with CaptureQueriesContext(connection) as many:
        found, more = startfor.helpers(plant.sup, plant.line.pk, "انبوه")
    assert len(found) == startfor.MOST and more and len(many) == len(nobody)  # never row by row


@pytest.mark.parametrize("q", [None, "", "  ", " a ", "x" * 65, 12, "a\x00b"])
def test_without_a_part_of_the_name_nobody_is_listed(plant: Plant, q: Any) -> None:
    with refuses(R7.INVALID):
        startfor.helpers(plant.sup, plant.line.pk, q)


def test_only_who_may_start_for_others_on_this_line(plant: Plant) -> None:
    before, op = rows(), plant.op("cut").pk
    lend(plant.member, new_line())
    for stranger in (plant.operator, supervisor(new_line())):  # his own work only; another line
        with pytest.raises(NotFound):
            startfor.helpers(stranger, plant.line.pk, "SYN")
        with pytest.raises(NotFound):
            startfor.start_needs(stranger, op)
    with pytest.raises(AccessDenied):  # the production manager does not start work
        startfor.helpers(plant.pm, plant.line.pk, "SYN")
    with pytest.raises(AccessDenied):
        startfor.start_needs(plant.pm, op)
    for unknown in (uid(), new_line().pk):
        with pytest.raises(NotFound):
            startfor.helpers(plant.sup, unknown, "SYN")
    with pytest.raises(NotFound):
        startfor.start_needs(plant.sup, uid())
    assert rows() == before  # reads write nothing


# ---------------------------------------------------------------------------------------- what a start checks
def test_an_operation_that_asks_for_nothing(plant: Plant) -> None:
    n = needs(plant, plant.member)
    assert (n.skill_needed, list(n.machine_classes), n.people) == (False, [], [(plant.member.pk, True)])
    assert n.max_persons == plant.ops["cut"].max_persons
    assert needs(plant).people == []


def _skill(member: Any, cls: Any, status: str, level: str = "TRAINED", **over: Any) -> None:
    today = local_day(db_now())
    row = SkillValidity.objects.create(
        member=member,
        resource_class=cls,
        skill_status=level,
        proposed_by=user(),
        **{"valid_from": today, **over},
    )
    if status != "PROPOSED":
        SkillValidity.objects.filter(pk=row.pk).update(status="APPROVED", decided_by=user(), decided_at=Now())
    if status == "REVOKED":
        SkillValidity.objects.filter(pk=row.pk).update(status="REVOKED", revoked_by=user(), revoked_at=Now())


def test_yes_exactly_when_the_start_accepts_the_skill(plant: Plant) -> None:
    """Every state of a record, against the real start of the same person."""
    first, second = _need(plant, "SKILL"), _need(plant, "SKILL")
    today, day = local_day(db_now()), timedelta(days=1)
    cases: list[tuple[bool, dict[str, Any]]] = [
        (True, {"status": "APPROVED"}),
        (True, {"status": "APPROVED", "valid_to": today + day}),
        (False, {"status": "PROPOSED"}),
        (False, {"status": "REVOKED"}),
        (False, {"status": "APPROVED", "level": "LEARNER"}),
        (False, {"status": "APPROVED", "valid_from": today - 3 * day, "valid_to": today}),
        (False, {"status": "APPROVED", "valid_from": today + day}),
    ]
    people = []
    for able, record in cases:
        _, member = plant.person(new_line())
        _skill(member, second, "APPROVED")
        _skill(member, first, **record)
        people.append((able, member))
    _, half = plant.person(new_line())  # one of two skills only
    _skill(half, second, "APPROVED")
    people.append((False, half))
    n = needs(plant, *(x for _, x in people))
    assert n.skill_needed and n.people == [(x.pk, able) for able, x in people]
    for able, member in people:
        try:
            began = begin(plant, caller=plant.sup, member_ids=[member.pk]).state == "RUNNING"
        except AleekhanError as e:
            assert e.errors[0].code in (R7.SKILL_NOT_APPROVED, R7.SKILL_NOT_VALID)
            began = False
        assert began is able, member


def test_the_class_of_the_machine_and_the_number_of_people(plant: Plant) -> None:
    cls = _need(plant, "MACHINE_CLASS")
    n = needs(plant)
    assert [c.pk for c in n.machine_classes] == [cls.pk] and not n.skill_needed
    with refuses(R7.REQUIRED):
        begin(plant)
    crowd = [plant.person(new_line())[1] for _ in range(n.max_persons + 1)]
    machine = f5.machine(user(), resource_class=cls)
    with refuses(R7.TOO_MANY_PERSONS):
        begin(plant, caller=plant.sup, member_ids=[x.pk for x in crowd], machine_id=machine.pk)
    crowd.pop()
    a = begin(plant, caller=plant.sup, member_ids=[x.pk for x in crowd], machine_id=machine.pk)
    assert a.state == "RUNNING"


def test_work_that_is_over_and_people_who_left(plant: Plant) -> None:
    with refuses(R7.INVALID):
        needs(plant, plant.member, plant.member)
    with refuses(R7.INVALID):
        startfor.start_needs(plant.sup, plant.op("cut").pk, member_ids=[uid()])
    with refuses(R7.INVALID):
        startfor.start_needs(plant.sup, plant.op("cut").pk, member_ids=[uid() for _ in range(21)])
    WorkforceMember.objects.filter(pk=plant.member.pk).update(status="INACTIVE")
    with refuses(R7.INVALID):
        needs(plant, plant.member)
    WorkforceMember.objects.filter(pk=plant.member.pk).update(status="ACTIVE")
    a = begin(plant)
    count(plant, a, 5)
    w = fix(plant, a, 1)
    assert needs(plant, rework_order_id=w.pk).max_persons >= 1
    with refuses(R7.INVALID):  # the rework of another operation
        needs(plant, name="pack", rework_order_id=w.pk)
    finish(plant, w, 1)
    assert m.BatchOperation.objects.get(pk=plant.op("cut").pk).state == "DONE"
    with refuses(R7.STATE_NOT_ALLOWED):
        needs(plant)
    with refuses(R7.STATE_NOT_ALLOWED):
        needs(plant, rework_order_id=w.pk)
