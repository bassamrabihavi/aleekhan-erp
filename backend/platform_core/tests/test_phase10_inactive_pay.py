"""PHASE_10 / 10.3k (P10-D12 (b), the employer 2026-12-30): no pay change of an inactive person. Engine,
database (1009), races with a deactivation, HTTP. SYNTHETIC people and values only."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.costing import p10common
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import AleekhanError, EngineContractError, ErrorCode, NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.hr import commands, pay
from platform_core.hr.models import PayChangeDecision, PayChangeRequest, PayRecord
from platform_core.hr.refusals import H10
from platform_core.models import AuditEvent, IdempotencyRecord
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase10_hr_services import approve, judge, propose_pay, refused, submit
from platform_core.workforce import roster
from platform_core.workforce.models import WorkforceMember

tx = pytest.mark.django_db(transaction=True)
STAGES = tuple(pay.STAGE_PERMISSION.values())
INACTIVE = H10.PAY_MEMBER_INACTIVE
RULE = "ck_hr_pay_change_%s_member_active"


def requester() -> Who:
    return w.holder("hr.payroll_request.create", "hr.payroll_request.read")


def deciders() -> list[Who]:
    return [w.holder("hr.payroll_request.decide", p) for p in STAGES]


def turn(member: WorkforceMember, status: str) -> None:
    WorkforceMember.objects.filter(pk=member.pk).update(status=status)


def inactive(**over: Any) -> WorkforceMember:
    member = f5.member(**over)  # an entry starts ACTIVE, by the database
    turn(member, "INACTIVE")
    return member


def deactivate(by: Who, member: WorkforceMember) -> None:
    now = WorkforceMember.objects.get(pk=member.pk)
    roster.update_member(by.caller, member.pk, expected_version=now.row_version, status="INACTIVE")


# ------------------------------------------------------------------------------------------------ engine
@pytest.mark.django_db
def test_no_request_no_submission_and_no_approval_at_any_stage() -> None:
    maker, people, member = requester(), deciders(), f5.member()
    turn(member, "INACTIVE")
    exc = refused(INACTIVE, propose_pay, maker, member)
    assert exc.code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED and exc.errors[0].field == "member_id"
    assert str(member.pk) not in str(exc.to_problem(uuid.uuid4()))
    assert not PayChangeRequest.objects.exists()

    turn(member, "ACTIVE")
    req = propose_pay(maker, member)
    turn(member, "INACTIVE")
    refused(INACTIVE, submit, maker, req)
    turn(member, "ACTIVE")
    submit(maker, req)
    for decider in people:
        req.refresh_from_db()
        stage = req.stage
        turn(member, "INACTIVE")
        refused(INACTIVE, judge, decider, req)
        req.refresh_from_db()
        assert req.stage == stage and not PayChangeDecision.objects.filter(stage=stage).exists()
        turn(member, "ACTIVE")  # he is back: the request goes on where it was
        judge(decider, req)
    req.refresh_from_db()
    assert req.stage == "EFFECTIVE"


@pytest.mark.django_db
@pytest.mark.parametrize("approved", [0, 1, 2])
def test_a_waiting_request_can_be_rejected_at_every_stage(approved: int) -> None:
    maker, people, member = requester(), deciders(), f5.member()
    req = submit(maker, propose_pay(maker, member))
    for decider in people[:approved]:
        judge(decider, req)
    turn(member, "INACTIVE")
    refused(INACTIVE, judge, people[approved], req)
    assert judge(people[approved], req, "REJECT").stage == "REJECTED"


@pytest.mark.django_db
def test_a_draft_can_be_withdrawn() -> None:
    maker, member = requester(), f5.member()
    req = propose_pay(maker, member)
    turn(member, "INACTIVE")
    done = pay.withdraw_pay_request(maker.caller, req.pk, expected_version=req.row_version)
    assert done.stage == "WITHDRAWN"


@pytest.mark.django_db
def test_a_change_approved_before_takes_effect_on_its_day(monkeypatch: pytest.MonkeyPatch) -> None:
    today, maker, member = p10common.today(), requester(), f5.member()
    monkeypatch.setattr(pay, "today", lambda: today - dt.timedelta(days=30))
    req = approve(maker, deciders(), propose_pay(maker, member, today))
    assert req.stage == "APPROVED"
    turn(member, "INACTIVE")
    monkeypatch.setattr(pay, "today", lambda: today)
    assert pay.apply_due_pay() == 1
    req.refresh_from_db()
    assert req.stage == "EFFECTIVE" and PayRecord.objects.get().member_id == member.pk


@pytest.mark.django_db
def test_whoever_may_not_know_the_request_gets_the_answer_of_an_unknown_one() -> None:
    maker, people, member = requester(), deciders(), f5.member()
    req = submit(maker, propose_pay(maker, member))
    turn(member, "INACTIVE")
    # it waits at the first stage; the second decider does not know it, the other requester neither
    calls: tuple[Callable[[uuid.UUID], Any], ...] = (
        lambda pk: pay.decide_pay_request(
            people[1].caller, pk, decision="APPROVE", note="x", expected_version=req.row_version
        ),
        lambda pk: pay.submit_pay_request(requester().caller, pk, expected_version=req.row_version),
    )
    for call in calls:
        told = []
        for pk in (req.pk, uuid.uuid4()):
            with pytest.raises(NotFound) as info:
                call(pk)
            told.append(info.value.to_problem(uuid.UUID(int=0)))
        assert told[0] == told[1]
    # about himself: his own refusal, not the state of the entry
    own = inactive(user=maker.user)
    refused(H10.OWN_RECORD, propose_pay, maker, own)


# ------------------------------------------------------------------------------------------------ HTTP
@tx
def test_over_http_the_refusal_is_a_409_with_its_name(http: None) -> None:
    maker, head = Session.of(role_holder("hr_officer")), Session.of(role_holder("production_manager"))
    member = inactive()
    body = {"member_id": str(member.pk), "proposed_salary_value": "5", "effective_from": "2020-01-01",
            "reason": "synthetic"}  # fmt: skip
    maker.fail("createPayChangeRequest", body, status=409, reason=INACTIVE)
    turn(member, "ACTIVE")
    req = maker.do("createPayChangeRequest", body)
    turn(member, "INACTIVE")
    maker.fail(
        "submitPayChangeRequest", status=409, reason=INACTIVE, target=req["id"], version=req["row_version"]
    )
    turn(member, "ACTIVE")
    req = maker.do("submitPayChangeRequest", target=req["id"], version=req["row_version"])
    turn(member, "INACTIVE")
    ask: dict[str, Any] = {"target": req["id"], "version": req["row_version"]}
    head.fail(
        "decidePayChangeRequest", {"decision": "APPROVE", "note": "x"}, status=409, reason=INACTIVE, **ask
    )
    done = head.do("decidePayChangeRequest", {"decision": "REJECT", "note": "x"}, **ask)
    assert done["stage"] == "REJECTED"


# ------------------------------------------------------------------------------------------------ database
def _denied(rule: str, fn: Callable[[], Any]) -> None:
    with pytest.raises(IntegrityError) as info, transaction.atomic():
        fn()
    assert str(info.value).startswith(RULE % rule), info.value


@pytest.mark.django_db
def test_the_database_refuses_the_same_without_the_engine() -> None:
    member = f5.member()
    draft, at_hr, waiting = (f.pay_request(member) for _ in range(3))
    for req in (at_hr, waiting):
        f.submit_pay(req)
    f.pay_decision(at_hr, "PERFORMANCE_REVIEW")
    turn(member, "INACTIVE")
    _denied("request", lambda: f.pay_request(member))
    _denied("request", lambda: f.submit_pay(draft))
    _denied("decision", lambda: f.pay_decision(waiting, "PERFORMANCE_REVIEW"))
    _denied("decision", lambda: f.pay_decision(at_hr, "HR_REVIEW"))
    # nothing hangs
    f.pay_decision(waiting, "PERFORMANCE_REVIEW", decision="REJECT")
    f.pay_decision(at_hr, "HR_REVIEW", decision="REJECT")
    PayChangeRequest.objects.filter(pk=draft.pk).update(stage="WITHDRAWN")
    assert set(PayChangeRequest.objects.values_list("stage", flat=True)) == {"REJECTED", "WITHDRAWN"}


@pytest.mark.django_db
def test_an_engine_without_its_check_is_stopped_by_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    maker, member = requester(), inactive()
    monkeypatch.setattr(pay, "_active", lambda _member: None)
    with pytest.raises(EngineContractError, match=RULE % "request"):
        propose_pay(maker, member)


# ------------------------------------------------------------------------------------------------ races
@tx
@pytest.mark.usefixtures("audit_cleanup")
@pytest.mark.parametrize("step", ["create", "submit", "approve"])
def test_a_deactivation_first_refuses_the_step_that_waited(step: str) -> None:
    clerk, maker, first, member = w.holder(roster.MANAGE), requester(), deciders()[0], f5.member()
    req = None if step == "create" else propose_pay(maker, member)
    if req is not None and step == "approve":
        submit(maker, req)

    def late() -> Any:
        if req is None:
            return propose_pay(maker, member)
        return submit(maker, req) if step == "submit" else judge(first, req)

    got = _second_session_waits_for_first(late, lambda: deactivate(clerk, member))
    assert isinstance(got, AleekhanError) and [e.code for e in got.errors] == [INACTIVE], got
    assert not PayChangeDecision.objects.exists()


@tx
@pytest.mark.usefixtures("audit_cleanup")
def test_an_approval_first_stays_and_the_next_one_is_refused() -> None:
    clerk, maker, people, member = w.holder(roster.MANAGE), requester(), deciders(), f5.member()
    req = submit(maker, propose_pay(maker, member))
    assert _second_session_waits_for_first(
        lambda: deactivate(clerk, member), lambda: judge(people[0], req)
    ) is None  # fmt: skip
    req.refresh_from_db()
    assert req.stage == "HR_REVIEW" and WorkforceMember.objects.get(pk=member.pk).status == "INACTIVE"
    refused(INACTIVE, judge, people[1], req)


@tx
def test_the_database_alone_also_waits_for_a_deactivation() -> None:
    """Without the lock of the engine: the row lock of the trigger."""
    member = f5.member()
    req = f.pay_request(member)
    f.submit_pay(req)
    for late in (lambda: f.pay_decision(req, "PERFORMANCE_REVIEW"), lambda: f.pay_request(member)):
        turn(member, "ACTIVE")
        got = _second_session_waits_for_first(late, lambda: turn(member, "INACTIVE"))
        assert isinstance(got, IntegrityError) and "_member_active" in str(got), got


# ------------------------------------------------------------------------------------------------ audit
@tx
@pytest.mark.usefixtures("audit_cleanup")
def test_a_pay_refusal_and_its_audit_row_are_stored_together(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1462, the same gap on the pay side."""
    maker = requester()
    own = f5.member(user=maker.user)
    send: dict[str, Any] = {"key": uuid.uuid4(), "operation": "createPayChangeRequest", "body": {
        "member_id": str(own.pk), "proposed_salary_value": "5", "effective_from": "2020-01-01", "reason": "x",
    }}  # fmt: skip
    rows = AuditEvent.objects.filter(action="hr.pay_change_request.write", outcome="DENIED")

    def fails(*_: Any, **__: Any) -> None:
        raise RuntimeError("synthetic")

    with monkeypatch.context() as broken:
        broken.setattr(UnitOfWork, "audit", fails)
        with pytest.raises(RuntimeError, match="synthetic"):
            commands.run(maker.caller, **send)
    assert not rows.exists() and IdempotencyRecord.objects.get().state == "FAILED_RETRYABLE"
    refused(H10.OWN_RECORD, commands.run, maker.caller, **send)
    assert commands.run(maker.caller, **send).replayed
    assert [(r.after or {}).get("member_id") for r in rows] == [str(own.pk)]


# ------------------------------------------------------------------------------------------------ migration
@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1009_goes_down_and_up_with_a_waiting_request() -> None:
    drop_all_added_kind_counters()
    schema, name = _snapshot(), "1009_phase10_inactive_member_pay"
    member = f5.member()
    req = f.pay_request(member)
    f.submit_pay(req)
    turn(member, "INACTIVE")
    try:
        _migrate(("platform_core", "1008_phase10_pay_role_approval"))
        assert name not in _applied() and _snapshot() != schema
        f.pay_decision(req, "PERFORMANCE_REVIEW")  # the rule is gone
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema and name in _applied()
    _denied("decision", lambda: f.pay_decision(req, "HR_REVIEW"))
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM pg_trigger WHERE tgfoid = 'phase10_pay_member_active'::regproc")
        assert cur.fetchone()[0] == 3
