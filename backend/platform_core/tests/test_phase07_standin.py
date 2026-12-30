"""The supervisor who opened the next shift is absent (DEC-161 (a), APPROVED 2026-12-30): the
production manager names another one with a reason, who accepts or disputes the waiting handover (synthetic
data)."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.devtools.engine_fixtures import give_role, with_role
from platform_core.devtools.phase01_factories import SYN
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.identity.models import User
from platform_core.models import AuditEvent
from platform_core.production import models as m
from platform_core.production import p7common, policy, shifts, standin
from platform_core.production.refusals import R7, SUPERVISOR

from .phase07_calendar import daily_calendar
from .phase07_floor import Doubles, as_owner, days_ago, doubles, new_line, refuses, settle, supervisor
from .test_phase07_orders import WHY, rows, sent, uid
from .test_phase07_shifts import Hall

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


class Waiting(Hall):
    """Yesterday handed over by ``p.sup``; ``away`` opened today and is absent; ``mate`` could take over."""

    def __init__(self) -> None:
        super().__init__()
        self.first = self.open()
        self.handover = self.submit(self.first)
        days_ago(self.first)
        self.away, self.mate = supervisor(self.p.line), supervisor(self.p.line)
        self.today = self.open(caller=self.away)

    def name(self, who: Caller | Any, **over: Any) -> m.ShiftInstance:
        self.today.refresh_from_db()
        given: dict[str, Any] = {
            "supervisor_user_id": getattr(who, "user_id", who),
            "reason": WHY,
            "expected_version": self.today.row_version,
        }
        return standin.replace_supervisor(over.pop("caller", self.p.pm), self.today.pk, **{**given, **over})


@pytest.fixture
def w(doubles: Doubles) -> Waiting:
    return Waiting()


@pytest.mark.parametrize("accept", [True, False])
def test_the_new_supervisor_decides_and_the_old_one_no_more(w: Waiting, accept: bool) -> None:
    version = w.today.row_version
    s = w.name(w.mate)
    assert (s.supervisor_id, s.replaced_supervisor_id) == (w.mate.user_id, w.away.user_id)
    assert (s.supervisor_replaced_by_id, s.supervisor_replace_reason) == (w.p.pm.user_id, WHY)
    assert s.supervisor_replaced_at is not None and s.row_version > version
    assert s.created_by_id == w.away.user_id  # who opened it stays who opened it
    told = AuditEvent.objects.get(action="production.shift.replace_supervisor")
    assert told.before == {"supervisor_id": str(w.away.user_id)} and told.reason == WHY
    assert told.after == {
        "supervisor_id": str(w.mate.user_id),
        "waiting_handover_ids": [str(w.handover.pk)],
    }
    assert told.actor_id == w.p.pm.user_id
    assert sent("production.shift.supervisor_replaced", shift_instance_id=s.pk, line_id=s.line_id) == 1

    before = rows()
    for caller in (w.away, w.p.pm, w.p.sup):  # the old one, the manager himself, who handed over
        with pytest.raises(AccessDenied):
            w.decide(w.handover, accept, caller=caller)
    with pytest.raises(AccessDenied):  # nor does the old one withdraw the shift any more
        shifts.withdraw_shift(w.away, s.pk, reason=WHY, expected_version=s.row_version)
    with pytest.raises(AccessDenied):  # and the new one did not open it
        shifts.withdraw_shift(w.mate, s.pk, reason=WHY, expected_version=s.row_version)
    assert rows() == before
    done = w.decide(w.handover, accept, caller=w.mate)
    settle()
    assert (done.received_by_id, done.same_person) == (w.mate.user_id, False)
    w.first.refresh_from_db()
    assert w.first.status == "CLOSED" and w.first.supervisor_id == w.p.sup.user_id
    with refuses(R7.NO_HANDOVER_WAITS):  # decided: nothing left to replace anybody for
        w.name(w.away)


def test_who_may_name_and_what_is_refused(w: Waiting) -> None:
    before = rows()
    for caller in (w.p.sup, w.away, w.mate, w.p.operator, with_role("planning_manager")[1]):
        with pytest.raises(AccessDenied):
            w.name(w.mate, caller=caller)
    with pytest.raises(NotFound):  # a supervisor of another line does not learn that the shift exists
        w.name(w.mate, caller=supervisor(new_line()))
    elsewhere = with_role("production_manager", scope_kind="ORG_UNIT", scope_unit=new_line().org_unit)[1]
    with pytest.raises(NotFound):
        w.name(w.mate, caller=elsewhere)
    with pytest.raises(VersionConflict):
        w.name(w.mate, expected_version=99)
    for reason in (None, "", "  a "):
        with refuses(R7.REQUIRED):
            w.name(w.mate, reason=reason)
    for wrong in ("", None):
        with refuses(R7.REQUIRED):
            w.name(wrong)
    with refuses(R7.INVALID):
        w.name("x")
    with refuses(R7.INVALID):  # he is it already
        w.name(w.away)
    assert rows() == before


def test_who_can_take_over(w: Waiting) -> None:
    line, before = w.p.line, rows()
    with refuses(R7.SUPERVISOR_HANDED_OVER):
        w.name(w.p.sup)
    gone = supervisor(line)
    User.objects.filter(pk=gone.user_id).update(status="DISABLED")
    for who in (w.p.operator, supervisor(new_line()), with_role("planning_officer")[1], gone, uid()):
        with refuses(R7.SUPERVISOR_NOT_OF_LINE):
            w.name(who)
    # the manager decides nothing himself, neither as a supervisor of the line nor through another manager
    both, other = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=line.org_unit)
    give_role(both, "production_manager")
    give_role(User.objects.get(pk=w.p.pm.user_id), "line_supervisor", scope_kind="GLOBAL")
    for who in (w.p.pm, other, with_role("production_manager")[1]):
        with refuses(R7.SUPERVISOR_IS_MANAGER):
            w.name(who)
    assert rows() == before
    choice = standin.supervisor_choice(w.p.pm, w.today.pk)
    assert [h.pk for h in choice.handovers] == [w.handover.pk] and choice.supervisor.pk == w.away.user_id
    # exactly the one who is not refused
    assert [(u.user_id, u.name_mark) for u in choice.candidates] == [(w.mate.user_id, None)]
    for caller in (w.p.sup, w.mate, w.p.operator):
        with pytest.raises(AccessDenied):
            standin.supervisor_choice(caller, w.today.pk)


def test_two_candidates_of_one_name_are_told_apart(w: Waiting) -> None:
    """REV-1964: the username, and only while another active user has the name."""
    second = supervisor(w.p.line)
    people = {x.user_id: User.objects.get(pk=x.user_id).username for x in (w.mate, second)}

    def marks() -> dict[Any, str | None]:
        return {c.user_id: c.name_mark for c in standin.supervisor_choice(w.p.pm, w.today.pk).candidates}

    assert marks() == dict.fromkeys(people)
    User.objects.filter(pk__in=people).update(display_name=f"علی رضایی {SYN}")
    assert marks() == people
    User.objects.filter(pk=second.user_id).update(status="DISABLED")
    assert marks() == {w.mate.user_id: None}
    # whoever is no candidate counts too: he is somebody else of that name
    User.objects.filter(pk=w.p.operator.user_id).update(display_name=f"علي رضايي {SYN}")
    assert marks() == {w.mate.user_id: people[w.mate.user_id]}


def test_only_while_a_handover_waits_for_this_shift(w: Waiting) -> None:
    w.today = w.first  # nobody waits for the supervisor of the first day
    with refuses(R7.NO_HANDOVER_WAITS):
        w.name(w.mate)
    choice = standin.supervisor_choice(w.p.pm, w.first.pk)
    assert (choice.handovers, choice.candidates) == ([], [])


def test_the_next_one_may_be_absent_too(w: Waiting) -> None:
    third = supervisor(w.p.line)
    w.name(w.mate)
    s = w.name(third, reason="synthetic, again")
    assert (s.supervisor_id, s.replaced_supervisor_id) == (third.user_id, w.mate.user_id)
    assert AuditEvent.objects.filter(action="production.shift.replace_supervisor").count() == 2
    with pytest.raises(AccessDenied):
        w.decide(w.handover, caller=w.mate)
    assert w.decide(w.handover, caller=third).status == "ACCEPTED"


def test_a_handover_that_waits_longer_than_the_shift(w: Waiting) -> None:
    """Days later: the shift of the absent one was handed over by a colleague and is closed itself."""
    second = w.submit(w.today, caller=w.mate)
    days_ago(w.first)
    w.today.refresh_from_db()
    days_ago(w.today)
    last = supervisor(w.p.line)
    w.open(caller=last)
    w.decide(second, caller=last)
    settle()
    w.today.refresh_from_db()
    assert w.today.status == "CLOSED"
    before = {f.attname: getattr(w.today, f.attname) for f in w.today._meta.concrete_fields}
    s = w.name(w.mate)
    settle()
    changed = {k for k, v in before.items() if getattr(s, k) != v}
    assert s.status == "CLOSED" and changed == {
        *("supervisor_id", "replaced_supervisor_id", "supervisor_replaced_by_id", "supervisor_replaced_at"),
        *("supervisor_replace_reason", "updated_by_id", "updated_at", "row_version"),
    }
    assert w.decide(w.handover, caller=w.mate).status == "ACCEPTED"


def test_he_does_not_take_over_what_he_hands_over_later(w: Waiting) -> None:
    """Two shifts of the day before; one is handed over only after the change, by the new supervisor."""
    older = w.first
    other = daily_calendar()
    with as_owner():  # the second shift of that day; its supervisor did not hand over yet
        values = {f.attname: getattr(older, f.attname) for f in older._meta.concrete_fields}
        own = {"id": uid(), "shift_id": other.pk, "calendar_revision_id": other.calendar_revision_id}
        late = m.ShiftInstance(**{**values, **own, "status": "OPEN", "supervisor_id": w.mate.user_id})
        late.save(force_insert=True)
    w.name(w.mate)
    late.refresh_from_db()
    h = w.submit(late, caller=w.mate)
    with refuses(R7.SUPERVISOR_HANDED_OVER):
        w.decide(h, caller=w.mate)
    with pytest.raises(IntegrityError, match="ck_production_shift_handover_receiver"), transaction.atomic():
        m.ShiftHandover.objects.filter(pk=h.pk).update(
            status="ACCEPTED", received_by_id=w.mate.user_id, same_person=True, decided_at=Now()
        )
    assert w.decide(w.handover, caller=w.mate).status == "ACCEPTED"
    third = supervisor(w.p.line)
    w.name(third)
    assert w.decide(h, caller=third).received_by_id == third.user_id


def test_one_line_of_the_policy_switches_it_off(w: Waiting, monkeypatch: pytest.MonkeyPatch) -> None:
    w.name(w.mate)
    assert policy.APPROVED.options[SUPERVISOR] == "a" and SUPERVISOR not in policy.PROVISIONAL
    left = {k: v for k, v in policy.IN_FORCE.options.items() if k != SUPERVISOR}
    monkeypatch.setattr(p7common, "IN_FORCE", policy.Policy(MappingProxyType(left)))
    before = rows()
    with refuses(R7.SUPERVISOR_RULE_NOT_APPROVED):
        w.name(w.away)
    with refuses(R7.SUPERVISOR_RULE_NOT_APPROVED):
        standin.supervisor_choice(w.p.pm, w.today.pk)
    with pytest.raises(AccessDenied):  # who may not is not told about the rule
        w.name(w.away, caller=w.p.sup)
    assert rows() == before
    assert w.decide(w.handover, caller=w.mate).status == "ACCEPTED"  # what was done stays


def test_the_database_holds_it_too(w: Waiting) -> None:
    pm, s = w.p.pm.user_id, w.today
    whole: dict[str, Any] = {
        "supervisor_id": w.mate.user_id,
        "replaced_supervisor_id": w.away.user_id,
        "supervisor_replaced_by_id": pm,
        "supervisor_replaced_at": Now(),
        "supervisor_replace_reason": WHY,
        "updated_by_id": pm,
    }

    def refused(name: str, shift: m.ShiftInstance = s, **over: Any) -> None:
        with pytest.raises(IntegrityError, match=name), transaction.atomic():
            m.ShiftInstance.objects.filter(pk=shift.pk).update(**{**whole, **over})

    guard = "ck_production_shift_instance_supervisor"
    with pytest.raises(IntegrityError, match=guard), transaction.atomic():
        m.ShiftInstance.objects.filter(pk=s.pk).update(supervisor_id=w.mate.user_id)
    refused(guard, supervisor_id=w.away.user_id)
    refused(guard, replaced_supervisor_id=w.p.sup.user_id)
    refused(guard, updated_by_id=w.mate.user_id)
    refused(guard, status="WITHDRAWN")
    refused(f"{guard}: SUPERVISOR_HANDED_OVER", supervisor_id=w.p.sup.user_id)
    refused(f"{guard}: NO_HANDOVER_WAITS", w.first, replaced_supervisor_id=w.p.sup.user_id)
    refused("ck_production_shift_instance_replaced", supervisor_replace_reason="ab")
    refused("ck_production_shift_instance_replaced_by_other", supervisor_id=pm)
    values = {f.attname: getattr(s, f.attname) for f in s._meta.concrete_fields}
    with pytest.raises(IntegrityError, match=guard), transaction.atomic():
        m.ShiftInstance(**{**values, **whole, "id": uid()}).save(force_insert=True)
    w.name(w.mate)
    with pytest.raises(IntegrityError, match="ck_production_shift_instance_withdraw"), transaction.atomic():
        m.ShiftInstance.objects.filter(pk=s.pk).update(status="WITHDRAWN", updated_by_id=w.mate.user_id)
