"""PHASE_10 / 10.3m (P10-D11 (a), the employer 2026-12-30): an approved pay change is cancelled before its
start date. Engine, real roles over HTTP, race with the pay job, database (1012). SYNTHETIC data."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.costing import p10common
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import person
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    IdempotencyKeyReused,
    NotFound,
    VersionConflict,
)
from platform_core.hr import commands, pay, pay_cancel
from platform_core.hr.models import PayAccessLog, PayChangeCancellation, PayChangeRequest, PayRecord
from platform_core.hr.refusals import H10
from platform_core.identity.models import User
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase10_matrix import WHY, YES, decided, sent
from platform_core.workforce.models import WorkforceMember

tx = pytest.mark.django_db(transaction=True)
LATER = "2090-01-01"  # synthetic, far enough for any clock
VALUE = "987654.5"
REASON = "دلیل ساختگی لغو"
NOTE = "یادداشت ساختگی لغو"
NO = {"decision": "REJECT", "note": NOTE}
RULE = "ck_hr_pay_change_cancellation_%s"


@pytest.fixture(autouse=True)
def no_limits(settings: Any) -> None:
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")


def of(*codes: str) -> Session:
    return Session.of(holder(*codes))


def ask_of(req: Any) -> dict[str, Any]:
    return {"target": req["id"], "version": req["row_version"]}


def item(who: Session, req: Any) -> Any:
    (found,) = [i for i in who.ask("listPayChangeRequests")["items"] if i["id"] == req["id"]]
    return found


class Staff:
    def __init__(self) -> None:
        self.officer, self.production, self.hr, self.owner = (
            of(r) for r in ("hr_officer", "production_manager", "hr_manager", "owner_admin")
        )

    def approved(self, member: WorkforceMember | None = None, start: str = LATER, **by: Session) -> Any:
        req = sent(self.officer, member or f5.member(), VALUE, start)
        for who in (self.production, self.hr, by.get("last", self.owner)):
            req = decided(who, req)
        return req

    def asked(self, req: Any) -> Any:
        return self.officer.do("requestPayChangeCancellation", {"reason": REASON}, **ask_of(req))


@pytest.fixture
def staff(http: None) -> Staff:
    return Staff()


# -------------------------------------------------------------------------------- the way through
@tx
def test_hr_asks_and_the_owner_cancels(staff: Staff) -> None:
    member = f5.member()
    req = staff.approved(member)
    assert req["stage"] == "APPROVED" and item(staff.officer, req)["cancellation_open"] is False
    asked = staff.asked(req)
    assert asked["stage"] == "APPROVED" and asked["row_version"] > req["row_version"]
    row = item(staff.owner, req)
    assert (row["cancellation_open"], row["waiting_for"]) == (True, "STAGE_HOLDER")
    staff.owner.fail("decidePayChangeCancellation", YES, status=412, **ask_of(req))  # what he saw is old
    stale = Session.of(staff.owner.who, mfa=False)
    stale.fail("decidePayChangeCancellation", YES, status=401, reason="MFA_REQUIRED", **ask_of(asked))

    events = OutboxEvent.objects.count()
    gone = staff.owner.do("decidePayChangeCancellation", {**YES, "note": NOTE}, **ask_of(asked))
    assert gone["stage"] == "CANCELLED" and OutboxEvent.objects.count() == events
    row = item(staff.officer, req)
    assert (row["stage"], row["cancellation_open"], row["waiting_for"]) == ("CANCELLED", False, None)
    shown = staff.officer.ask("getPayChangeRequest", WHY, target=req["id"])
    (entry,) = shown["cancellations"]
    assert (entry["status"], entry["reason"], entry["note"]) == ("APPROVED", REASON, NOTE)
    assert entry["requested_by"] == str(staff.officer.who.pk)
    assert entry["decided_by"] == str(staff.owner.who.pk) and len(shown["decisions"]) == 3
    # it is over: no pay, no second end, and the day is free for a new change
    assert pay.apply_due_pay() == 0 and not PayRecord.objects.exists()
    for who, op, body in (
        (staff.officer, "requestPayChangeCancellation", {"reason": REASON}),
        (staff.owner, "decidePayChangeCancellation", YES),
    ):
        who.fail(op, body, status=409, reason="STATE_NOT_ALLOWED", **ask_of(gone))
    assert staff.approved(member)["stage"] == "APPROVED"


@tx
def test_a_refused_one_leaves_the_change_and_can_be_asked_again(staff: Staff) -> None:
    req = staff.approved()
    staff.owner.fail(
        "decidePayChangeCancellation", YES, status=409, reason="STATE_NOT_ALLOWED", **ask_of(req)
    )
    asked = staff.asked(req)
    staff.officer.fail("requestPayChangeCancellation", {"reason": REASON}, status=409,
                       reason="PAY_CANCEL_PENDING", **ask_of(asked))  # fmt: skip
    kept = staff.owner.do("decidePayChangeCancellation", NO, **ask_of(asked))
    assert kept["stage"] == "APPROVED" and kept["row_version"] > asked["row_version"]
    assert item(staff.owner, req)["cancellation_open"] is False
    gone = staff.owner.do("decidePayChangeCancellation", YES, **ask_of(staff.asked(kept)))
    assert gone["stage"] == "CANCELLED"
    shown = staff.owner.ask("getPayChangeRequest", WHY, target=req["id"])
    assert [c["status"] for c in shown["cancellations"]] == ["REJECTED", "APPROVED"]


@tx
def test_only_an_approved_change_before_its_start_date(staff: Staff) -> None:
    body = {"reason": REASON}
    member = f5.member()
    draft = staff.officer.do("createPayChangeRequest", {
        "member_id": str(member.pk), "proposed_salary_value": VALUE, "effective_from": LATER, "reason": "x",
    })  # fmt: skip
    waiting = sent(staff.officer, f5.member(), VALUE, LATER)
    rejected = staff.production.do("decidePayChangeRequest", {**YES, "decision": "REJECT"}, **ask_of(
        sent(staff.officer, f5.member(), VALUE, LATER)))  # fmt: skip
    for req in (draft, waiting, rejected):
        staff.officer.fail("requestPayChangeCancellation", body, status=409, reason="STATE_NOT_ALLOWED",
                           **ask_of(req))  # fmt: skip
    done = staff.approved(start="2020-01-01")
    assert done["stage"] == "EFFECTIVE"
    staff.officer.fail("requestPayChangeCancellation", body, status=409, reason="PAY_CANCEL_TOO_LATE",
                       **ask_of(done))  # fmt: skip
    for bad in ({}, {"reason": " "}, {"reason": None}):
        staff.officer.fail("requestPayChangeCancellation", bad, status=400, **ask_of(waiting))
    assert not PayChangeCancellation.objects.exists()


@tx
def test_the_last_possible_day_is_the_one_before_the_start_in_tehran(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also when the job is late: from the start date on nothing is cancelled, and the change takes effect."""
    today = p10common.today()
    start = today + dt.timedelta(days=1)
    first, second = staff.approved(start=start.isoformat()), staff.approved(start=start.isoformat())
    asked, other = staff.asked(first), staff.asked(second)
    assert staff.owner.do("decidePayChangeCancellation", YES, **ask_of(asked))["stage"] == "CANCELLED"

    monkeypatch.setattr(pay, "today", lambda: start)
    monkeypatch.setattr(pay_cancel, "today", lambda: start)
    third = staff.approved(start=(start + dt.timedelta(days=1)).isoformat())
    for body in (YES, NO):
        staff.owner.fail("decidePayChangeCancellation", body, status=409, reason="PAY_CANCEL_TOO_LATE",
                         **ask_of(other))  # fmt: skip
    row = item(staff.owner, second)
    assert (row["stage"], row["cancellation_open"], row["waiting_for"]) == ("APPROVED", False, None)
    assert staff.asked(third)["stage"] == "APPROVED"


@tx
def test_midnight_between_the_check_and_the_write_is_an_ordinary_refusal(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine still sees yesterday, the clock of the database the start date."""
    today = p10common.today()
    yesterday = today - dt.timedelta(days=1)
    monkeypatch.setattr(pay, "today", lambda: yesterday)
    monkeypatch.setattr(pay_cancel, "today", lambda: yesterday)
    req = staff.approved(start=today.isoformat())
    assert req["stage"] == "APPROVED"
    staff.officer.fail("requestPayChangeCancellation", {"reason": REASON}, status=409,
                       reason="PAY_CANCEL_TOO_LATE", **ask_of(req))  # fmt: skip


@tx
def test_an_undecided_one_ends_with_the_change(staff: Staff, monkeypatch: pytest.MonkeyPatch) -> None:
    today = p10common.today()
    member = f5.member()
    req = _due_today_with_an_open_cancellation(staff, member, monkeypatch)
    assert pay.apply_due_pay() == 1
    assert PayRecord.objects.get().effective_from == today
    row = PayChangeCancellation.objects.get()
    assert (row.status, row.decided_by_id, row.decided_at) == ("LAPSED", None, None)
    audit = AuditEvent.objects.get(action="hr.pay_change_request.take_effect")
    assert (audit.after or {})["cancellation"] == "LAPSED"
    shown = staff.owner.ask("getPayChangeRequest", WHY, target=req["id"])
    assert (shown["stage"], shown["cancellations"][0]["status"]) == ("EFFECTIVE", "LAPSED")
    staff.owner.fail("decidePayChangeCancellation", YES, status=409, reason="PAY_CANCEL_TOO_LATE",
                     target=req["id"], version=shown["row_version"])  # fmt: skip


def _due_today_with_an_open_cancellation(
    staff: Staff, member: WorkforceMember, monkeypatch: pytest.MonkeyPatch
) -> Any:
    """Asked yesterday: the trigger that reads the clock is switched off for the one INSERT."""
    today = p10common.today()
    with monkeypatch.context() as before:
        before.setattr(pay, "today", lambda: today - dt.timedelta(days=1))
        req = staff.approved(member, start=today.isoformat())
    guard = "ALTER TABLE hr_pay_change_cancellation {} TRIGGER trg_hr_pay_change_cancellation_guard"
    with connection.cursor() as cur:
        cur.execute(guard.format("DISABLE"))
        try:
            _insert(PayChangeRequest.objects.get(pk=req["id"]), staff.officer.who.user)
        finally:
            cur.execute(guard.format("ENABLE"))
    return req


def change(member: WorkforceMember | None, start: dt.date, by: User | None = None) -> PayChangeRequest:
    """Approved, by the factory, with a known writer: an unknown one proves nothing and is refused."""
    maker = by or person()
    req = f.pay_request(member, start, requested_by=maker, created_by=maker)
    f.submit_pay(req)
    for stage in pay.STAGE_PERMISSION:
        f.pay_decision(req, stage)
    req.refresh_from_db()
    return req


def _insert(req: PayChangeRequest, by: User | None = None) -> PayChangeCancellation:
    who = by or person()
    return PayChangeCancellation.objects.create(request=req, reason="x", requested_by=who, created_by=who)


# -------------------------------------------------------------------------------- who
@tx
def test_who_may_ask_and_who_may_decide(staff: Staff) -> None:
    req = staff.approved()
    for who in (staff.production, staff.hr, staff.owner, of("finance_manager"), of("pay_deputy_owner")):
        who.fail("requestPayChangeCancellation", {"reason": REASON}, status=403, **ask_of(req))
    other = of("hr_officer")  # any HR officer, not only the one who made the request
    asked = other.do("requestPayChangeCancellation", {"reason": REASON}, **ask_of(req))
    for who in (staff.officer, other, of("finance_manager")):
        who.fail("decidePayChangeCancellation", YES, status=403, **ask_of(asked))
    staff.hr.fail("decidePayChangeCancellation", YES, status=403, **ask_of(asked))  # knows it, not his stage
    for who in (staff.production, of("pay_deputy_owner"), of("pay_deputy_production")):  # do not know it
        who.fail("decidePayChangeCancellation", YES, status=404, **ask_of(asked))
        who.fail("getPayChangeRequest", WHY, status=404, target=req["id"])
        assert who.ask("listPayChangeRequests")["items"] == []
    assert not PayAccessLog.objects.exists()
    # the decision of the change is not asked for again
    staff.owner.fail("decidePayChangeRequest", YES, status=409, reason="PAY_REQUEST_STAGE_ORDER",
                     **ask_of(asked))  # fmt: skip


@tx
def test_neither_who_asked_nor_who_proposed_the_change_decides(staff: Staff) -> None:
    both = of("hr_officer", "owner_admin")
    req = staff.approved(last=staff.owner)
    asked = both.do("requestPayChangeCancellation", {"reason": REASON}, **ask_of(req))
    for body in (YES, NO):
        both.fail(
            "decidePayChangeCancellation", body, status=403, reason="APPROVER_IS_MAKER", **ask_of(asked)
        )
    assert item(staff.owner, req)["waiting_for"] == "STAGE_HOLDER"
    # he proposed the change; somebody else wants it back: he does not keep it alive
    mine = sent(both, f5.member(), VALUE, LATER)
    for who in (staff.production, staff.hr, staff.owner):
        mine = decided(who, mine)
    asked = staff.asked(mine)
    both.fail("decidePayChangeCancellation", NO, status=403, reason="APPROVER_IS_MAKER", **ask_of(asked))
    w.narrow(staff.owner.who, to_unit=False)
    assert item(staff.officer, mine)["waiting_for"] == "STAGE_HOLDER_MISSING"


@tx
def test_about_the_owner_his_deputy_decides(staff: Staff) -> None:
    deputy, subject = of("pay_deputy_owner"), f5.member(user=staff.owner.who.user)
    req = staff.approved(subject, last=deputy)
    assert deputy.ask("listPayChangeRequests")["items"] == []  # decided: unknown to him again
    deputy.fail("getPayChangeRequest", WHY, status=404, target=req["id"])
    asked = staff.asked(req)
    assert item(deputy, req)["waiting_for"] == item(staff.owner, req)["waiting_for"] == "DEPUTY"
    staff.owner.fail("decidePayChangeCancellation", YES, status=403, reason="OWN_RECORD", **ask_of(asked))
    shown = deputy.ask("getPayChangeRequest", WHY, target=req["id"])
    assert shown["cancellations"][0]["reason"] == REASON
    assert PayAccessLog.objects.get().actor_id == deputy.who.pk
    stale = Session.of(deputy.who, mfa=False)
    stale.fail("decidePayChangeCancellation", YES, status=401, reason="MFA_REQUIRED", **ask_of(asked))
    assert deputy.do("decidePayChangeCancellation", YES, **ask_of(asked))["stage"] == "CANCELLED"
    row = AuditEvent.objects.get(action="hr.pay_change_request.cancel_approve")
    assert (row.after or {})["as_deputy"] is True and row.actor_id == deputy.who.pk
    assert deputy.ask("listPayChangeRequests")["items"] == []
    # without a deputy it waits and says so; another owner may as well
    req = staff.approved(subject, "2090-06-01", last=deputy)
    w.narrow(deputy.who, to_unit=False)
    staff.asked(req)
    assert item(staff.officer, req)["waiting_for"] == "DEPUTY_MISSING"
    of("owner_admin")
    assert item(staff.officer, req)["waiting_for"] == "STAGE_HOLDER"


@tx
def test_nobody_asks_about_himself_and_an_inactive_person_is_no_obstacle(staff: Staff) -> None:
    second = of("hr_officer")
    own = staff.approved(f5.member(user=second.who.user))
    second.fail("requestPayChangeCancellation", {"reason": REASON}, status=403, reason="OWN_RECORD",
                **ask_of(own))  # fmt: skip
    member = f5.member()
    req = staff.approved(member)
    WorkforceMember.objects.filter(pk=member.pk).update(status="INACTIVE")
    gone = staff.owner.do("decidePayChangeCancellation", YES, **ask_of(staff.asked(req)))
    assert gone["stage"] == "CANCELLED"


@pytest.mark.django_db
def test_without_the_right_to_read_pay_only_the_own_request_is_known(staff: Staff) -> None:
    maker, other = (w.holder(pay.CREATE) for _ in range(2))
    req = change(None, dt.date(2090, 1, 1), maker.user)
    with pytest.raises(NotFound):
        pay_cancel.request_cancellation(other.caller, req.pk, reason="x", expected_version=req.row_version)
    with pytest.raises(NotFound):
        pay_cancel.request_cancellation(other.caller, uuid.uuid4(), reason="x", expected_version=1)
    got = pay_cancel.request_cancellation(maker.caller, req.pk, reason="x", expected_version=req.row_version)
    assert got.stage == "APPROVED"


# -------------------------------------------------------------------------------- texts and repeats
@tx
def test_the_reason_is_in_its_row_and_in_the_logged_view_only(staff: Staff) -> None:
    req = staff.approved()
    asked = staff.asked(req)
    listed = item(staff.owner, req)
    gone = staff.owner.do("decidePayChangeCancellation", {**YES, "note": NOTE}, **ask_of(asked))
    answers = json.dumps([asked, listed, gone], ensure_ascii=False)
    stored = [answers, repr(list(AuditEvent.objects.values())), repr(list(OutboxEvent.objects.values())),
              repr(list(IdempotencyRecord.objects.values()))]  # fmt: skip
    for text in (REASON, NOTE, VALUE, "987654"):
        assert not [s for s in stored if text in s or ascii(text)[1:-1] in s], text
    verbs = AuditEvent.objects.filter(action__contains=".cancel_").order_by("chain_seq")
    assert [(a.action.rsplit(".", 1)[1], (a.after or {})["stage"]) for a in verbs] == [
        ("cancel_request", "APPROVED"), ("cancel_approve", "CANCELLED"),
    ]  # fmt: skip
    row = PayChangeCancellation.objects.get()
    assert all((a.after or {})["cancellation_id"] == str(row.pk) for a in verbs)
    assert (row.reason, row.decision_note) == (REASON, NOTE)


@tx
@pytest.mark.usefixtures("http")
def test_a_repetition_gives_the_stored_answer_while_he_holds_the_stage() -> None:
    officer, owner = holder("hr_officer"), holder("owner_admin")
    req = change(None, dt.date(2090, 1, 1))
    send: dict[str, Any] = {"key": uuid.uuid4(), "operation": "requestPayChangeCancellation",
                            "body": {"reason": REASON}, "target": req.pk,
                            "expected_version": req.row_version}  # fmt: skip
    assert [commands.run(officer.caller, **send).replayed for _ in range(2)] == [False, True]
    with pytest.raises(IdempotencyKeyReused):
        commands.run(officer.caller, **{**send, "body": {"reason": "another"}})
    req.refresh_from_db()
    send = {"key": uuid.uuid4(), "operation": "decidePayChangeCancellation", "body": YES, "target": req.pk,
            "expected_version": req.row_version}  # fmt: skip
    assert [commands.run(owner.caller, **send).replayed for _ in range(2)] == [False, True]
    assert PayChangeCancellation.objects.count() == 1
    w.narrow(owner, to_unit=False)
    with pytest.raises((AccessDenied, NotFound)):
        commands.run(owner.caller, **send)


@pytest.mark.django_db
def test_the_list_costs_the_same_for_many_cancellations() -> None:
    officer = holder("hr_officer")
    counts = []
    for _ in range(2):
        for _n in range(2):
            _insert(change(None, dt.date(2090, 1, 1)))
        with CaptureQueriesContext(connection) as seen:
            rows = pay.list_pay_requests(officer.caller)
        assert all(r["cancellation_open"] for r in rows)
        counts.append((len(seen), len(rows)))
    assert counts[0][0] == counts[1][0] and counts[0][1] < counts[1][1], counts


# -------------------------------------------------------------------------------- races
def _ask(officer: Who, req: PayChangeRequest) -> PayChangeRequest:
    return pay_cancel.request_cancellation(
        officer.caller, req.pk, reason="x", expected_version=req.row_version
    )


@tx
@pytest.mark.usefixtures("http")
def test_the_job_and_a_cancellation_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The start date comes while the owner decides: the one that gets the lock first wins, never both."""
    officer, owner = holder("hr_officer"), holder("owner_admin")
    today = p10common.today()
    start = today + dt.timedelta(days=1)

    def decide(req: PayChangeRequest) -> Any:
        return pay_cancel.decide_cancellation(
            owner.caller, req.pk, decision="APPROVE", note="x", expected_version=req.row_version
        )

    def asked() -> PayChangeRequest:
        return _ask(officer, change(None, start))

    # the decision first: the job waits, finds nothing and writes nothing
    req = asked()
    job = _second_session_waits_for_first(_job_on(start), lambda: decide(req))
    assert job == 0 and not PayRecord.objects.exists()
    req.refresh_from_db()
    assert req.stage == "CANCELLED"
    # the job first (the record of a past day, by its own clock)
    late = change(None, today)
    result = _second_session_waits_for_first(lambda: _ask(officer, late), pay.apply_due_pay)
    assert isinstance(result, AleekhanError), result
    assert isinstance(result, VersionConflict) or [e.code for e in result.errors] == ["PAY_CANCEL_TOO_LATE"]
    assert PayRecord.objects.get().source_request_id == late.pk
    assert not PayChangeCancellation.objects.filter(request=late).exists()


def _job_on(day: dt.date) -> Any:
    def run() -> int:
        with pytest.MonkeyPatch.context() as clock:
            clock.setattr(pay, "today", lambda: day)
            return pay.apply_due_pay()

    return run


@tx
@pytest.mark.usefixtures("http")
def test_two_decisions_and_two_requests_at_once_leave_one() -> None:
    officer, a, b = holder("hr_officer"), holder("owner_admin"), holder("owner_admin")
    req = change(None, dt.date(2090, 1, 1))
    got = _second_session_waits_for_first(lambda: _ask(officer, req), lambda: _ask(officer, req))
    assert isinstance(got, VersionConflict) and PayChangeCancellation.objects.count() == 1
    now = PayChangeRequest.objects.get(pk=req.pk)

    def decide(who: Who, decision: str) -> Any:
        return pay_cancel.decide_cancellation(
            who.caller, req.pk, decision=decision, note="x", expected_version=now.row_version
        )

    got = _second_session_waits_for_first(lambda: decide(b, "APPROVE"), lambda: decide(a, "REJECT"))
    assert isinstance(got, VersionConflict)
    assert PayChangeCancellation.objects.get().status == "REJECTED"


# -------------------------------------------------------------------------------- database
def _decide(row: PayChangeCancellation, by: User, status: str = "APPROVED") -> None:
    PayChangeCancellation.objects.filter(pk=row.pk).update(status=status, decided_by=by, decision_note="x")


def no(rule: str, fn: Any) -> None:
    with pytest.raises(IntegrityError, match=rule), transaction.atomic():
        fn()


@pytest.mark.django_db
def test_the_database_keeps_the_rules_for_every_other_way_in() -> None:
    far = dt.date(2090, 1, 1)
    # asking
    no(RULE % "before_start", lambda: _insert(f.pay_request(None, far)))
    no(RULE % "before_start", lambda: _insert(change(None, p10common.today())))
    subject = person()
    req = change(f5.member(user=subject), far)
    no(RULE % "not_subject", lambda: _insert(req, subject))
    one = PayChangeRequest.objects.filter(pk=req.pk)
    no("ck_hr_pay_change_request_cancelled_by_row", lambda: one.update(stage="CANCELLED"))
    asker = person()
    row = _insert(req, asker)
    no("uq_hr_pay_change_cancellation_one_open", lambda: _insert(req))
    no("ck_hr_pay_change_request_cancelled_by_row", lambda: one.update(stage="CANCELLED"))
    # deciding
    no(RULE % "not_subject", lambda: _decide(row, subject))
    no(RULE % "decided_by_not_", lambda: _decide(row, asker))
    no(RULE % "not_requester", lambda: _decide(row, req.requested_by))
    no(RULE % "lapsed", lambda: PayChangeCancellation.objects.filter(pk=row.pk).update(status="LAPSED"))
    mine = PayChangeCancellation.objects.filter(pk=row.pk)
    no(RULE % "decided_pair", lambda: mine.update(status="APPROVED", decision_note="x"))
    no(RULE % "decision_note", lambda: mine.update(status="APPROVED", decided_by=person()))
    no("immutable_column", lambda: mine.update(reason="other"))
    no("_stamped", lambda: mine.update(decision_note="other"))
    no("append-only", lambda: mine.delete())
    deputy = holder("pay_deputy_owner")
    no(RULE % "deputy", lambda: _decide(row, deputy.user))  # no owner, so not about one
    _decide(row, person())
    req.refresh_from_db()
    assert req.stage == "CANCELLED"
    # afterwards
    no("terminal_immutable", lambda: _decide(row, person(), "REJECTED"))
    no("terminal_immutable", lambda: one.update(stage="APPROVED"))
    no("ck_hr_pay_record_approved_request", lambda: f.pay_record(req))
    no(RULE % "before_start", lambda: _insert(req))
    no("ck_hr_pay_change_request_lifecycle", lambda: PayChangeRequest.objects.filter(
        pk=f.pay_request(None, far).pk).update(stage="CANCELLED"))  # fmt: skip


@pytest.mark.django_db
def test_its_times_are_the_clock_of_the_database() -> None:
    old, who = dt.datetime(2020, 1, 1, tzinfo=dt.UTC), person()
    req = change(None, dt.date(2090, 1, 1))
    row = PayChangeCancellation.objects.create(
        request=req, reason="x", requested_by=who, created_by=who, created_at=old, updated_at=old
    )
    PayChangeCancellation.objects.filter(pk=row.pk).update(
        status="REJECTED", decided_by=person(), decision_note="x", decided_at=old, updated_at=old
    )
    row.refresh_from_db()
    for at in (row.created_at, row.updated_at, row.decided_at):
        assert at is not None and at.year > 2020


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_the_database_alone_writes_no_pay_for_a_change_that_is_being_cancelled() -> None:
    """Without the lock of the engine: the row of the change decides."""
    req = change(None, dt.date(2090, 1, 1))
    row = _insert(req)
    got = _second_session_waits_for_first(lambda: f.pay_record(req), lambda: _decide(row, person()))
    assert isinstance(got, IntegrityError) and "ck_hr_pay_record_approved_request" in str(got), got
    assert not PayRecord.objects.exists()


# -------------------------------------------------------------------------------- labour rates
@pytest.mark.django_db
def test_a_cancelled_change_was_and_is_in_no_labour_rate() -> None:
    """A run reads pay records up to a day that is not in the future; a change has none before its start."""
    member = f5.member()
    f.pay_record(change(member, f.D0))
    req = change(member, dt.date(2090, 1, 1))
    today = p10common.today()
    assert pay.due_before_run([member.pk], today) == set()
    _decide(_insert(req), person())
    for day in (today, dt.date(2090, 1, 1)):
        assert pay.due_before_run([member.pk], day) == set()
    assert list(pay.due_pay_members()) == []


# -------------------------------------------------------------------------------- migration
@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1012_goes_down_and_up_and_not_while_a_cancellation_exists() -> None:
    drop_all_added_kind_counters()
    schema, catalogue, name = _snapshot(), _catalogue(), "1012_phase10_pay_cancellation"
    before = ("platform_core", "1011_phase10_estimated_time")
    req = change(None, dt.date(2090, 1, 1))
    try:
        _migrate(before)
        assert name not in _applied()
        assert PayChangeRequest.objects.get(pk=req.pk).stage == "APPROVED"  # nothing is lost
        no("ck_hr_pay_change_request_(lifecycle|stage)", lambda: PayChangeRequest.objects.filter(
            pk=req.pk).update(stage="CANCELLED"))  # fmt: skip
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
    _insert(req)
    try:
        with pytest.raises(RuntimeError, match="PHASE10_CANCELLATION_ROLLBACK_REFUSED"):
            _migrate(before)
        assert name in _applied()
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema
    assert H10.PAY_CANCEL_PENDING  # the code of the head
