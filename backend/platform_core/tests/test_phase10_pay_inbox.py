"""PHASE_10 / 10.3t (REV-1530): waiting pay changes and cancellations in ``GET /me/decision-inbox``, only for
somebody who could decide them now, and nothing but number and time. Real roles, SYNTHETIC people and values.
"""

from __future__ import annotations

import datetime as dt
from itertools import count
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.api.phase02 import inbox_views
from platform_core.costing import p10common
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.errors import AccessDenied
from platform_core.hr import pay, pay_cancel
from platform_core.hr.models import PayAccessLog, PayChangeCancellation, PayChangeRequest
from platform_core.models import AuditEvent
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase10_world as w
from platform_core.tests.phase01_api import API
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase10_matrix import YES, decided, sent
from platform_core.tests.test_phase10_pay_cancellation import LATER, REASON, VALUE, Staff, ask_of
from platform_core.tests.test_phase10_pay_cancellation import staff as staff  # pytest fixture
from platform_core.tests.test_phase10_pay_deputy import OF, at_stage_of, entry, of
from platform_core.tests.test_phase10_pay_deputy import no_limits as no_limits  # pytest fixture

pytestmark = pytest.mark.django_db(transaction=True)
PATH = "/me/decision-inbox"
CHANGE, CANCEL = "PAY_CHANGE_DECIDE", "PAY_CANCELLATION_DECIDE"
NAMED = {
    "kind", "entity_type", "entity_id", "number", "revision_no", "requested_by", "requested_by_name",
    "requested_at", "row_version",
}  # fmt: skip


def inbox(who: Session) -> dict[str, Any]:
    r = who.client.get(f"{API}{PATH}")
    assert r.status_code == 200, r.content[:300]
    oc.validate_response(PATH, "get", r)
    out: dict[str, Any] = r.json()
    return out


def waits(who: Session) -> list[tuple[str, str]]:
    return sorted((i["kind"], i["entity_id"]) for i in inbox(who)["items"])


def everybody(staff: Staff) -> list[Session]:
    return [staff.officer, staff.production, staff.hr, staff.owner]


# ------------------------------------------------------------------------------------------------ changes
def test_a_change_is_shown_to_the_stage_it_waits_at_and_deciding_takes_it_away(staff: Staff) -> None:
    req = sent(staff.officer, f5.member(), VALUE)
    for who in (staff.production, staff.hr, staff.owner):
        assert [s for s in everybody(staff) if waits(s)] == [who]
        assert waits(who) == [(CHANGE, req["id"])]
        req = decided(who, req)
        assert waits(who) == []
    assert req["stage"] == "EFFECTIVE" and not any(waits(s) for s in everybody(staff))
    refused = sent(staff.officer, f5.member(), VALUE)
    decided(staff.production, refused, decision="REJECT")
    assert not any(waits(s) for s in everybody(staff))


def test_a_draft_and_a_withdrawn_one_wait_for_nobody(staff: Staff) -> None:
    body = {"member_id": str(f5.member().pk), "proposed_salary_value": VALUE, "effective_from": LATER,
            "reason": REASON}  # fmt: skip
    draft = staff.officer.do("createPayChangeRequest", body)
    assert not any(waits(s) for s in everybody(staff))
    staff.officer.do("withdrawPayChangeRequest", **ask_of(draft))
    assert not any(waits(s) for s in everybody(staff))


def test_the_answer_says_number_and_time_and_nothing_else(staff: Staff) -> None:
    """Also without a fresh MFA; nothing is logged as a read of pay."""
    member = f5.member()
    change = sent(staff.officer, member, VALUE, LATER)
    change = decided(staff.hr, decided(staff.production, change))
    asked = staff.asked(staff.approved())
    stale = Session.of(staff.owner.who, mfa=False)
    rows, logged = AuditEvent.objects.count(), PayAccessLog.objects.count()
    r = stale.client.get(f"{API}{PATH}")
    oc.validate_response(PATH, "get", r)
    assert r.status_code == 200 and r["Cache-Control"] == "no-store"
    items = {i["kind"]: i for i in r.json()["items"]}
    assert set(items) == {CHANGE, CANCEL} and set(r.json()) == {"as_of", "items", "truncated"}
    for kind, req in ((CHANGE, change), (CANCEL, asked)):
        row = PayChangeRequest.objects.get(pk=req["id"])
        at = row.updated_at if kind == CHANGE else PayChangeCancellation.objects.get(request=row).created_at
        assert set(items[kind]) == NAMED
        assert items[kind] == {
            "kind": kind, "entity_type": "pay_change_request", "entity_id": req["id"],
            "number": row.request_no, "revision_no": None, "requested_by": None, "requested_by_name": None,
            "requested_at": at.isoformat().replace("+00:00", "Z"), "row_version": req["row_version"],
        }  # fmt: skip
    text = r.content.decode()
    officer = staff.officer.who.user
    for secret in (VALUE, REASON, str(member.pk), member.display_label, LATER, "REVIEW", "APPROV",
                   str(officer.pk), officer.display_name, officer.username):  # fmt: skip
        assert secret not in text, secret
    assert (AuditEvent.objects.count(), PayAccessLog.objects.count()) == (rows, logged)


def test_nobody_finds_one_about_himself_his_own_or_one_he_decided(http: None) -> None:
    officer, other = of("hr_officer"), of("production_manager")
    subject = of("production_manager")
    about_him = sent(officer, entry(subject), VALUE)
    assert waits(subject) == [] and waits(other) == [(CHANGE, about_him["id"])]
    maker = of("hr_officer", "production_manager")
    own = sent(maker, f5.member(), VALUE)
    assert waits(maker) == [(CHANGE, about_him["id"])] and (CHANGE, own["id"]) in waits(other)
    # one person with two stages decides the first; the second is for somebody else
    both, hr = of("production_manager", "hr_manager"), of("hr_manager")
    own = decided(both, own)
    assert (CHANGE, own["id"]) not in waits(both) and waits(hr) == [(CHANGE, own["id"])]
    both.fail("decidePayChangeRequest", YES, status=403, reason="PAY_STAGE_ALREADY_DECIDED", **ask_of(own))


def test_written_by_somebody_else_in_his_name_counts_as_his(staff: Staff) -> None:
    """The decision refuses the requester and the writer; so does the list."""
    writer = staff.production.who.user
    row = f.pay_request(f5.member(), created_by=writer, request_no="PR-1405-00000000AB")
    f.submit_pay(row)
    row.refresh_from_db()
    assert waits(staff.production) == [] and waits(of("production_manager")) == [(CHANGE, str(row.pk))]
    staff.production.fail("decidePayChangeRequest", YES, status=403, reason="APPROVER_IS_MAKER",
                          target=row.pk, version=row.row_version)  # fmt: skip


@pytest.mark.parametrize("role", list(OF))
def test_the_deputy_finds_it_only_when_it_is_about_the_person_he_stands_in_for(http: None, role: str) -> None:
    officer, subject, deputy = of("hr_officer"), of(role), of(OF[role])
    others = [of(code) for r, code in OF.items() if r != role]
    plain = at_stage_of(role, f5.member(), officer)
    assert waits(deputy) == [] and waits(subject) == [(CHANGE, plain["id"])]
    req = at_stage_of(role, entry(subject), officer)
    assert waits(deputy) == [(CHANGE, req["id"])] and waits(subject) == [(CHANGE, plain["id"])]
    assert not any(waits(o) for o in others)
    w.narrow(subject.who, to_unit=False)  # about no holder any more: nothing for a deputy
    assert waits(deputy) == []


def test_the_deputy_as_requester_and_after_his_decision(http: None) -> None:
    maker, subject = of("hr_officer", OF["production_manager"]), of("production_manager")
    req = sent(maker, entry(subject), VALUE)
    assert waits(maker) == []
    deputy = of(OF["production_manager"])
    assert waits(deputy) == [(CHANGE, req["id"])]
    decided(deputy, req)
    assert waits(deputy) == []


# ------------------------------------------------------------------------------------------ cancellations
def test_a_cancellation_goes_to_the_owner_also_when_he_approved_the_change(staff: Staff) -> None:
    req = staff.approved()
    assert not any(waits(s) for s in everybody(staff))  # approved, and nobody asked
    asked = staff.asked(req)
    assert [s for s in everybody(staff) if waits(s)] == [staff.owner]
    assert waits(staff.owner) == [(CANCEL, req["id"])]
    staff.owner.do("decidePayChangeCancellation", {**YES, "decision": "REJECT"}, **ask_of(asked))
    assert waits(staff.owner) == []
    again = staff.asked(staff.officer.ask("getPayChangeRequest", {"purpose": "x"}, target=req["id"]))
    assert waits(staff.owner) == [(CANCEL, req["id"])]
    staff.owner.do("decidePayChangeCancellation", YES, **ask_of(again))
    assert waits(staff.owner) == []


def test_a_cancellation_is_not_shown_to_who_asked_or_wanted_the_change(staff: Staff) -> None:
    second = of("hr_officer", "owner_admin")
    wanted = sent(second, f5.member(), VALUE, LATER)
    for who in (staff.production, staff.hr, staff.owner):
        wanted = decided(who, wanted)
    staff.asked(wanted)
    asked = second.do("requestPayChangeCancellation", {"reason": REASON}, **ask_of(staff.approved()))
    assert waits(second) == []
    assert waits(staff.owner) == sorted([(CANCEL, wanted["id"]), (CANCEL, asked["id"])])


def test_a_cancellation_about_the_owner_goes_to_his_deputy(staff: Staff) -> None:
    deputy, member = of("pay_deputy_owner"), entry(staff.owner)
    req = staff.approved(member, last=deputy)
    assert waits(deputy) == []
    staff.asked(req)
    assert waits(staff.owner) == [] and waits(deputy) == [(CANCEL, req["id"])]


def test_a_cancellation_is_gone_on_the_day_the_change_starts(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = p10common.today() + dt.timedelta(days=1)
    asked = staff.asked(staff.approved(start=start.isoformat()))
    assert waits(staff.owner) == [(CANCEL, asked["id"])]
    monkeypatch.setattr(pay, "today", lambda: start)
    monkeypatch.setattr(pay_cancel, "today", lambda: start)
    assert waits(staff.owner) == []  # before the job has written the pay
    staff.owner.fail("decidePayChangeCancellation", YES, status=409, reason="PAY_CANCEL_TOO_LATE",
                     **ask_of(asked))  # fmt: skip


# ------------------------------------------------------------------------------------ list and decision
def test_the_list_is_what_the_decision_accepts(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every person with every open request: it is in his list exactly when his decision is not refused for
    who he is. Nothing is decided: the decision stops where it would be written."""

    class Reached(Exception):
        pass

    def stop(*_a: Any, **_k: Any) -> None:
        raise Reached

    officer, production, hr, owner = (of(r) for r in ("hr_officer", *OF))
    people = [
        officer, production, hr, owner, of("production_manager", "hr_manager"),
        of("hr_officer", "owner_admin"), of("hr_officer", *OF.values()),
        *(of(code) for code in OF.values()), of("finance_manager"),
        of("employee"),
    ]  # fmt: skip
    makers, members = (officer, people[5], people[6]), [f5.member(), *(entry(p) for p in people[:7])]
    changes, cancels = [], []
    for n, member in enumerate(members):
        maker = next(m for m in makers[n % 3 :] + makers if m.who.user.pk != member.user_id)
        req = sent(maker, member, VALUE, LATER)
        for _stage in range(n % 4):
            able = next((p for p in people if (CHANGE, req["id"]) in waits(p)), None)
            if able is None:
                break
            req = decided(able, req)
        if req["stage"] == "APPROVED":
            asker = next(m for m in makers if m.who.user.pk != member.user_id)
            cancels.append(asker.do("requestPayChangeCancellation", {"reason": REASON}, **ask_of(req)))
        else:
            changes.append(req)
    assert changes and cancels
    monkeypatch.setattr(pay, "_db_guard", stop)
    shown = 0
    for who in people:
        for kind, reqs, decide in (
            (CHANGE, changes, pay.decide_pay_request),
            (CANCEL, cancels, pay_cancel.decide_cancellation),
        ):
            listed = {pk for k, pk in waits(who) if k == kind}
            for req in reqs:
                with pytest.raises(Exception) as e:
                    decide(who.who.caller, req["id"], decision="REJECT", note="x",
                           expected_version=req["row_version"])  # fmt: skip
                assert (e.type is Reached) == (req["id"] in listed), (kind, who.who, req["stage"], e.value)
            shown += len(listed)
    assert shown > 5


def test_the_decision_asks_the_condition_of_the_list(staff: Staff, monkeypatch: pytest.MonkeyPatch) -> None:
    from django.db.models import Q

    req = sent(staff.officer, f5.member(), VALUE)
    asked = staff.asked(staff.approved())
    monkeypatch.setattr(pay, "_decidable", lambda *_a, **_k: Q(pk__in=[]))
    for who, op, r in (
        (staff.production, "decidePayChangeRequest", req),
        (staff.owner, "decidePayChangeCancellation", asked),
    ):
        who.fail(op, YES, status=403, reason=AccessDenied.code.value, **ask_of(r))


# ------------------------------------------------------------------------------------------- who and how many
def test_without_a_part_the_list_is_empty_and_never_403(staff: Staff) -> None:
    sent(staff.officer, f5.member(), VALUE)
    unit = holder("production_manager")
    w.narrow(unit)  # the role for one unit only
    for who in (staff.officer, of("finance_manager"), of("employee"), of("it_ops"), Session.of(unit)):
        assert waits(who) == []
    assert waits(staff.production)


def test_at_most_100_of_a_kind_with_the_same_number_of_queries(staff: Staff) -> None:
    numbers = count(1)

    def many(n: int) -> None:
        maker = user()
        for _ in range(n):
            number = f"PR-1405-{next(numbers):010X}"
            req = f.pay_request(f5.member(user=user()), requested_by=maker, request_no=number)
            f.submit_pay(req)

    def queries() -> int:
        with CaptureQueriesContext(connection) as ctx:
            inbox(staff.production)
        return len(ctx)

    many(2)
    few = queries()
    assert len(inbox(staff.production)["items"]) == 2
    many(98)
    got = inbox(staff.production)
    assert (len(got["items"]), got["truncated"]) == (100, False)
    many(1)
    got = inbox(staff.production)
    assert (len(got["items"]), got["truncated"]) == (inbox_views.PER_KIND, True)
    assert queries() == few
    newest = PayChangeRequest.objects.order_by("-updated_at").first()
    assert newest is not None and got["items"][0]["entity_id"] == str(newest.pk)
