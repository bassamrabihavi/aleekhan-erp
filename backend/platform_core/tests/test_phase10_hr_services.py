"""PHASE_10 / 10.3 HR use cases on PostgreSQL: permissions, levels, certificates, training, the stages of a
pay change, the logged reads of pay and a search of the whole database for a leaked value. SYNTHETIC data
only: every pay value, person and date is invented."""

from __future__ import annotations

import datetime as dt
import functools
import json
import logging
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from platform_core.costing import p10common
from platform_core.costing.refusals import R10
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.engine import idempotency
from platform_core.engine.context import db_now
from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    DependencyUnavailable,
    EngineContractError,
    ErrorCode,
    MfaRequired,
    NotFound,
    VersionConflict,
)
from platform_core.engine.events import CATALOGUE
from platform_core.hr import commands, pay, policy, skills, vault, views
from platform_core.hr.models import (
    Certificate,
    LabourRateRun,
    PayAccessLog,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
    TrainingRecord,
)
from platform_core.hr.refusals import H10
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import phase10_world as w
from platform_core.tests import test_api_contract_planned_phase10 as contract
from platform_core.tests.test_phase10_engine_services import matches
from platform_core.workforce.models import SkillValidity, WorkforceMember

pytestmark = pytest.mark.django_db
D = Decimal
SECRET = "synthetic secret 987654"
VALUE = "987654321.1234"  # SYNTHETIC pay value, easy to find when it leaks
HR = ("hr.skill.read", "hr.skill.manage", "hr.skill.approve")
REQUEST = ("hr.payroll_request.create", "hr.payroll_request.read")
STAGES = tuple(pay.STAGE_PERMISSION.values())
READER = ("hr.payroll.read", "hr.payroll_request.read")


def refused(reason: R10 | H10, fn: Callable[..., Any], /, *args: Any, **kw: Any) -> AleekhanError:
    with pytest.raises(AleekhanError) as info:
        fn(*args, **kw)
    assert reason.value in [e.code for e in info.value.errors], (info.value.code, info.value.errors)
    return info.value


@pytest.fixture
def maker() -> Who:
    return w.holder(*HR, *REQUEST)


@pytest.fixture
def checker() -> Who:
    return w.holder(*HR)


@pytest.fixture
def deciders() -> list[Who]:
    """One person per stage, in the order of the stages."""
    return [w.holder("hr.payroll_request.decide", p) for p in STAGES]


@pytest.fixture
def reader() -> Who:
    return w.holder(*READER)


@pytest.fixture
def scale(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "SKILL_LEVELS", frozenset(range(1, 6)))  # TEST-ONLY, P10-D6 is open


def own_member(who: Who) -> WorkforceMember:
    return f5.member(user=who.user)


def validity(**over: Any) -> SkillValidity:
    data: dict[str, Any] = {"skill_status": "LEARNER", "valid_from": f.D0, "proposed_by": user()}
    data.update(over)
    data.setdefault("member", f5.member())
    return SkillValidity.objects.create(resource_class=f5.resource_class("SKILL"), **data)


# ------------------------------------------------------------------------------------------------ permission
def test_without_the_permission_every_use_case_is_403() -> None:
    nobody = w.holder().caller
    pk = uuid.uuid4()
    v: dict[str, Any] = {"expected_version": 1}
    calls: list[Callable[[], Any]] = [
        lambda: skills.propose_assessment(nobody, skill_validity_id=pk, level=1, assessed_on="2020-01-01"),
        lambda: skills.decide_assessment(nobody, pk, decision="APPROVE", note="x", **v),
        lambda: skills.create_certificate(
            nobody, member_id=pk, resource_class_id=pk, title="x", issued_on="2020-01-01"
        ),
        lambda: skills.revoke_certificate(nobody, pk, reason="x", **v),
        lambda: skills.create_training(
            nobody, member_id=pk, title="x", started_on="2020-01-01", result="PASSED"
        ),
        lambda: skills.complete_training(nobody, pk, result="PASSED", ended_on="2020-01-01", **v),
        lambda: skills.list_assessments(nobody),
        lambda: skills.list_certificates(nobody),
        lambda: skills.list_trainings(nobody),
        lambda: pay.create_pay_request(
            nobody, member_id=pk, proposed_salary_value="1", effective_from="2020-01-01", reason="x"
        ),
        lambda: pay.submit_pay_request(nobody, pk, reason="x", **v),
        lambda: pay.withdraw_pay_request(nobody, pk, reason="x", **v),
        lambda: pay.decide_pay_request(nobody, pk, decision="APPROVE", note="x", **v),
        lambda: pay.list_pay_requests(nobody),
        lambda: pay.get_member_pay(nobody, pk, purpose="x"),
        lambda: pay.get_pay_request(nobody, pk, purpose="x"),
    ]
    events = OutboxEvent.objects.count()
    for call in calls:
        with pytest.raises(AccessDenied):
            call()
    assert OutboxEvent.objects.count() == events
    # the three reads of pay leave a DENIED audit row (TC20, INV-10-08) and no access log
    denied = AuditEvent.objects.filter(action__startswith="hr.pay", outcome="DENIED", actor_id=nobody.user_id)
    assert denied.count() == 3 and not PayAccessLog.objects.exists()


def test_operations_and_permissions_are_those_of_the_contract() -> None:
    ids = {op["operationId"]: op for _p, _m, op in contract._operations()}
    assert commands.OPERATIONS - set(ids) == {"completeTrainingRecord"}
    for name, action in {
        "proposeSkillAssessment": skills.MANAGE, "decideSkillAssessment": skills.APPROVE,
        "createCertificate": skills.MANAGE, "revokeCertificate": skills.APPROVE,
        "createTrainingRecord": skills.MANAGE, "createPayChangeRequest": pay.CREATE,
        "submitPayChangeRequest": pay.CREATE, "withdrawPayChangeRequest": pay.CREATE,
        "decidePayChangeRequest": pay.DECIDE, "getMemberPay": pay.PAY_READ, "getPayChangeRequest": pay.READ,
        "listPayChangeRequests": pay.READ, "listSkillAssessments": skills.READ,
    }.items():  # fmt: skip
        assert ids[name]["x-aleekhan-permission"] == action, name
    declared = {op["x-aleekhan-permission"] for op in ids.values()}
    assert not declared & set(STAGES)  # still a gap of the contract; drop this line when 10.4 closes it


# ---------------------------------------------------------------------------------------------- skill levels
def _propose(who: Who, sv: SkillValidity, level: Any = 3, on: str = "2020-01-01", **kw: Any) -> Any:
    return skills.propose_assessment(who.caller, skill_validity_id=sv.pk, level=level, assessed_on=on, **kw)


def _decide(who: Who, a: SkillAssessment, decision: str = "APPROVE") -> SkillAssessment:
    return skills.decide_assessment(
        who.caller, a.pk, decision=decision, note=SECRET, expected_version=a.row_version
    )


def test_without_an_approved_scale_no_level_is_proposed_or_approved(maker: Who, checker: Who) -> None:
    exc = refused(H10.SKILL_LEVEL_NOT_APPROVED, _propose, maker, validity())
    assert exc.code == ErrorCode.RULE_NOT_APPROVED and not SkillAssessment.objects.exists()
    old = f.assessment(created_by=user())
    old.refresh_from_db()
    refused(H10.SKILL_LEVEL_NOT_APPROVED, _decide, checker, old)
    assert _decide(checker, old, "REJECT").status == "REJECTED"


def test_a_level_is_approved_by_another_person_and_replaces_the_one_before(
    maker: Who, checker: Who, scale: None
) -> None:
    sv = validity()
    first = _propose(maker, sv, review_due="2021-01-01")
    refused(R10.APPROVER_IS_MAKER, _decide, maker, first)
    with pytest.raises(VersionConflict):
        skills.decide_assessment(checker.caller, first.pk, decision="REJECT", note="x", expected_version=9)
    with pytest.raises(MfaRequired):
        _decide(Who(checker.user, caller(checker.user, mfa=False)), first)
    first = _decide(checker, first)
    second = _decide(checker, _propose(maker, sv, 4, "2020-06-01"))
    first.refresh_from_db()
    assert (first.status, second.status, second.level) == ("SUPERSEDED", "APPROVED", 4)
    refused(R10.STATE_NOT_ALLOWED, _decide, checker, _propose(maker, sv, 2, "2020-05-31"))  # older
    refused(R10.STATE_NOT_ALLOWED, _decide, checker, second)
    shown = skills.list_assessments(maker.caller, member_id=sv.member_id)
    assert len(shown) == 3 and all(a["schedulable"] is False for a in shown)  # LEARNER, whatever the level
    for a in shown:
        matches("SkillAssessment", a)
    assert skills.list_assessments(maker.caller, member_id=uuid.uuid4()) == []


def test_a_level_needs_the_scale_the_dates_and_a_living_validity(maker: Who, scale: None) -> None:
    sv = validity()
    for level in (0, 6, "3", 3.0, True, None):
        refused(R10.INVALID, _propose, maker, sv, level)
    refused(R10.INVALID, _propose, maker, sv, review_due="2019-12-31")
    dead = validity(status="PROPOSED")
    SkillValidity.objects.filter(pk=dead.pk).update(
        status="REJECTED", decided_by=user(), decided_at=db_now(), decision_reason="synthetic"
    )
    refused(R10.INVALID, _propose, maker, dead)


def test_nobody_writes_or_decides_a_record_about_oneself(maker: Who, checker: Who, scale: None) -> None:
    me, other = own_member(maker), own_member(checker)
    body: dict[str, Any] = {"title": "x", "member_id": me.pk}
    refused(H10.OWN_RECORD, _propose, maker, validity(member=me))
    exc = refused(
        H10.OWN_RECORD, skills.create_certificate, maker.caller,
        resource_class_id=f5.resource_class().pk, issued_on="2020-01-01", **body,
    )  # fmt: skip
    assert exc.code == ErrorCode.SELF_APPROVAL_FORBIDDEN
    refused(
        H10.OWN_RECORD, skills.create_training, maker.caller, started_on="2020-01-01", result="PASSED", **body
    )
    refused(H10.OWN_RECORD, _decide, checker, _propose(maker, validity(member=other)))
    refused(H10.OWN_RECORD, propose_pay, maker, me)


# ---------------------------------------------------------------------------------------------- certificates
def _certificate(who: Who, **over: Any) -> Certificate:
    data: dict[str, Any] = {"title": "گواهی ساختگی", "issued_on": "2020-01-01", **over}
    data.setdefault("member_id", f5.member().pk)
    return skills.create_certificate(who.caller, resource_class_id=f5.resource_class().pk, **data)


def test_the_life_of_a_certificate(maker: Who, checker: Who) -> None:
    refused(H10.CERTIFICATE_DATES_INVALID, _certificate, maker, valid_until="2019-12-31")
    refused(R10.INVALID, _certificate, maker, document_id=str(uuid.uuid4()))
    refused(R10.INVALID, _certificate, maker, title="x" * 129)
    today = p10common.today()
    past = _certificate(maker, valid_until=today - dt.timedelta(days=1))
    last_day = _certificate(maker, valid_until=today)
    endless = _certificate(maker)
    shown = {c["id"]: c["status"] for c in skills.list_certificates(maker.caller)}
    # shown as expired before the sweep has run
    assert (past.status, shown[str(past.pk)], shown[str(last_day.pk)]) == ("VALID", "EXPIRED", "VALID")
    assert (skills.expire_certificates(), skills.expire_certificates()) == (1, 0)
    past.refresh_from_db()
    assert past.status == "EXPIRED"
    gone = skills.revoke_certificate(checker.caller, endless.pk, reason=SECRET, expected_version=1)
    assert (gone.status, gone.revoke_reason, gone.revoked_by_id) == ("REVOKED", SECRET, checker.pk)
    refused(
        R10.STATE_NOT_ALLOWED, skills.revoke_certificate, checker.caller, past.pk,
        reason="x", expected_version=past.row_version,
    )  # fmt: skip
    for c in skills.list_certificates(maker.caller, member_id=past.member_id):
        matches("Certificate", c)


# ------------------------------------------------------------------------------------------------ training
def test_a_training_is_completed_once(maker: Who) -> None:
    body: dict[str, Any] = {"member_id": f5.member().pk, "title": "دوره ساختگی", "started_on": "2020-02-01"}
    new = functools.partial(skills.create_training, maker.caller, **body)
    refused(R10.INVALID, new, result="IN_PROGRESS", ended_on="2020-03-01")
    refused(R10.INVALID, new, result="PASSED", ended_on="2020-01-31")
    refused(R10.INVALID, new, result="MAYBE")
    row = new(result="IN_PROGRESS")
    done = functools.partial(skills.complete_training, maker.caller, row.pk)
    refused(R10.INVALID, done, result="IN_PROGRESS", ended_on="2020-03-01", expected_version=1)
    refused(R10.INVALID, done, result="PASSED", ended_on="2020-01-31", expected_version=1)
    row = done(result="PASSED", ended_on="2020-03-01", expected_version=1)
    assert (row.result, row.ended_on, row.row_version) == ("PASSED", dt.date(2020, 3, 1), 2)
    refused(R10.STATE_NOT_ALLOWED, done, result="NOT_PASSED", ended_on="2020-03-01", expected_version=2)
    matches("TrainingRecord", skills.list_trainings(maker.caller)[0])
    assert TrainingRecord.objects.count() == 1


# ------------------------------------------------------------------------------------------------ pay stages
def propose_pay(
    who: Who, member: WorkforceMember | None = None, start: Any = "2020-01-01", value: str = VALUE
) -> PayChangeRequest:
    return pay.create_pay_request(
        who.caller, member_id=(member or f5.member()).pk, proposed_salary_value=value,
        effective_from=start, reason=SECRET,
    )  # fmt: skip


def submit(who: Who, req: PayChangeRequest) -> PayChangeRequest:
    return pay.submit_pay_request(who.caller, req.pk, reason=SECRET, expected_version=req.row_version)


def judge(who: Who, req: PayChangeRequest, decision: str = "APPROVE") -> PayChangeRequest:
    req.refresh_from_db()
    return pay.decide_pay_request(
        who.caller, req.pk, decision=decision, note=SECRET, expected_version=req.row_version
    )


def approve(maker: Who, deciders: list[Who], req: PayChangeRequest) -> PayChangeRequest:
    submit(maker, req)
    for who in deciders:
        req = judge(who, req)
    return req


def test_a_pay_change_takes_effect_after_three_decisions(
    maker: Who, deciders: list[Who], reader: Who
) -> None:
    member = f5.member()
    req = propose_pay(maker, member)
    assert req.stage == "DRAFT" and req.requested_by_id == maker.pk
    seen = [submit(maker, req).stage]
    for who in deciders:
        seen.append(judge(who, req).stage)
    assert seen == ["PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL", "EFFECTIVE"]
    rec = PayRecord.objects.get(source_request=req)
    assert (rec.member_id, rec.created_by_id) == (member.pk, deciders[-1].pk)
    approve(maker, deciders, propose_pay(maker, member, "2020-03-01", "5.5"))
    shown = pay.get_member_pay(reader.caller, member.pk, purpose=SECRET)
    matches("MemberPay", shown)
    assert [(r["salary_value"], r["effective_from"], r["effective_to"]) for r in shown["records"]] == [
        (VALUE, "2020-01-01", "2020-03-01"),
        ("5.5", "2020-03-01", None),
    ]


def test_each_stage_has_its_own_permission_and_person(maker: Who, deciders: list[Who]) -> None:
    line, _hr, management = deciders
    everything = w.holder("hr.payroll_request.decide", *STAGES)
    general = w.holder("hr.payroll_request.decide")
    req = propose_pay(maker)
    refused(H10.PAY_REQUEST_STAGE_ORDER, judge, line, req)  # still a draft
    submit(maker, req)
    for who in (management, general):  # not the stage of this person
        with pytest.raises(AccessDenied):
            judge(who, req)
    judge(everything, req)
    exc = refused(H10.PAY_STAGE_ALREADY_DECIDED, judge, everything, req)
    assert exc.code == ErrorCode.SELF_APPROVAL_FORBIDDEN
    req.refresh_from_db()
    assert req.stage == "HR_REVIEW"
    with pytest.raises(MfaRequired):
        judge(Who(general.user, caller(general.user, mfa=False)), req)


def test_requester_writer_and_the_person_concerned_never_decide(maker: Who) -> None:
    both = w.holder(*REQUEST, "hr.payroll_request.decide", *STAGES)
    refused(R10.APPROVER_IS_MAKER, judge, both, submit(both, propose_pay(both)))
    written = f.pay_request(requested_by=user(), created_by=both.user)
    f.submit_pay(written)
    refused(R10.APPROVER_IS_MAKER, judge, both, written)
    about = submit(maker, propose_pay(maker, own_member(both)))
    refused(H10.OWN_RECORD, judge, both, about, "REJECT")


def test_a_rejected_or_withdrawn_request_ends(maker: Who, deciders: list[Who]) -> None:
    req = submit(maker, propose_pay(maker))
    end = functools.partial(pay.withdraw_pay_request, reason=SECRET)
    refused(R10.STATE_NOT_ALLOWED, end, maker.caller, req.pk, expected_version=req.row_version)
    assert judge(deciders[0], req, "REJECT").stage == "REJECTED"
    refused(H10.PAY_REQUEST_STAGE_ORDER, judge, deciders[1], req)
    draft = propose_pay(maker)
    other = w.holder(*REQUEST)
    for call in (end, functools.partial(pay.submit_pay_request, reason="x")):
        with pytest.raises(NotFound):  # not the own draft
            call(other.caller, draft.pk, expected_version=1)
    assert end(maker.caller, draft.pk, expected_version=1).stage == "WITHDRAWN"
    assert not PayRecord.objects.exists()


def test_a_request_that_could_never_take_effect_is_refused(maker: Who, deciders: list[Who]) -> None:
    member = f5.member()
    late = [propose_pay(maker, member, d) for d in ("2020-01-15", "2020-02-01")]
    waiting = submit(maker, propose_pay(maker, member, "2020-02-01"))
    approve(maker, deciders, propose_pay(maker, member, "2020-02-01"))
    for start in ("2020-01-31", "2020-02-01"):
        refused(H10.PAY_START_NOT_AFTER_LATEST, propose_pay, maker, member, start)
    for req in late:
        refused(H10.PAY_START_NOT_AFTER_LATEST, submit, maker, req)
    refused(H10.PAY_START_NOT_AFTER_LATEST, judge, deciders[0], waiting)
    assert judge(deciders[0], waiting, "REJECT").stage == "REJECTED"
    propose_pay(maker, member, "2020-02-02")


def test_a_future_change_waits_for_its_day_and_the_order_of_the_start_dates(
    maker: Who, deciders: list[Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    member, today = f5.member(), p10common.today()
    # a clock that is behind makes the approved requests wait, although the database could take them
    monkeypatch.setattr(pay, "today", lambda: today - dt.timedelta(days=30))
    second = approve(maker, deciders, propose_pay(maker, member, today))
    refused(H10.PAY_START_NOT_AFTER_LATEST, propose_pay, maker, member, today)  # same start, approved
    first = approve(maker, deciders, propose_pay(maker, member, today - dt.timedelta(days=5)))
    assert (first.stage, second.stage, pay.apply_due_pay()) == ("APPROVED", "APPROVED", 0)
    monkeypatch.setattr(pay, "today", lambda: today)
    assert (pay.apply_due_pay(), pay.apply_due_pay()) == (2, 0)
    starts = PayRecord.objects.filter(member=member).order_by("created_at", "effective_from")
    assert [r.source_request_id for r in starts] == [first.pk, second.pk]
    assert set(starts.values_list("created_by_id", flat=True)) == {deciders[-1].pk}
    future = approve(maker, deciders, propose_pay(maker, f5.member(), today + dt.timedelta(days=1)))
    assert (future.stage, pay.apply_due_pay()) == ("APPROVED", 0)


def test_a_pay_value_is_decimal_text(maker: Who) -> None:
    for bad in ("-1", "1e3", "1.00001", 1.5, "1" * 19, "NaN", True):
        exc = refused(R10.INVALID, propose_pay, maker, None, "2020-01-01", bad)
        assert str(bad) not in str(exc.errors) and "1.00001" not in (exc.detail or "")
    refused(R10.REQUIRED, propose_pay, maker, None, "2020-01-01", None)


# ------------------------------------------------------------------------------------------------ pay reads
def test_a_request_is_read_with_both_permissions_and_logged(
    maker: Who, deciders: list[Who], reader: Who
) -> None:
    req = submit(maker, propose_pay(maker))
    judge(deciders[0], req)
    for who in (maker, w.holder("hr.payroll.read")):
        with pytest.raises(AccessDenied):
            pay.get_pay_request(who.caller, req.pk, purpose="x")
    stale = caller(reader.user, mfa=False)
    for call in (
        lambda: pay.get_pay_request(stale, req.pk, purpose="x"),
        lambda: pay.get_member_pay(stale, req.member_id, purpose="x"),
        lambda: pay.list_pay_requests(stale),
    ):
        with pytest.raises(MfaRequired):
            call()
    for missing in (None, "", "  "):
        refused(R10.REQUIRED, pay.get_pay_request, reader.caller, req.pk, purpose=missing)
    with pytest.raises(NotFound):
        pay.get_member_pay(reader.caller, uuid.uuid4(), purpose="x")
    assert not PayAccessLog.objects.exists()
    assert AuditEvent.objects.filter(action="hr.pay.read", outcome="DENIED").count() == 5
    http = uuid.uuid4()
    shown = pay.get_pay_request(reader.caller, req.pk, purpose=SECRET, request_id=http)
    matches("PayChangeRequest", shown)
    assert (shown["proposed_salary_value"], len(shown["decisions"])) == (VALUE, 1)
    log = PayAccessLog.objects.get()
    assert (log.actor_id, log.member_id, log.pay_change_request_id, log.purpose, log.request_id) == (
        reader.pk, req.member_id, req.pk, SECRET, http,
    )  # fmt: skip
    assert shown["access_log_id"] == str(log.pk)


def test_without_the_log_row_there_is_no_answer(
    maker: Who, deciders: list[Who], reader: Who, monkeypatch: pytest.MonkeyPatch
) -> None:
    req = approve(maker, deciders, propose_pay(maker))

    def broken(**_kw: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(PayAccessLog.objects, "create", broken)
    with pytest.raises(RuntimeError):
        pay.get_member_pay(reader.caller, req.member_id, purpose="x")
    with pytest.raises(RuntimeError):
        pay.get_pay_request(reader.caller, req.pk, purpose="x")


def test_a_value_that_cannot_be_decrypted_is_an_error_not_a_guess(
    maker: Who, deciders: list[Who], reader: Who, settings: Any
) -> None:
    req = approve(maker, deciders, propose_pay(maker))
    old_ref, old = settings.ALEEKHAN_DATA_KEY_CURRENT, dict(settings.ALEEKHAN_DATA_KEYS)
    # rotation: the old key stays configured and old rows stay readable
    settings.ALEEKHAN_DATA_KEYS = {**old, "test-key-2": b"n" * 32}
    settings.ALEEKHAN_DATA_KEY_CURRENT = "test-key-2"
    newer = approve(maker, deciders, propose_pay(maker, WorkforceMember.objects.get(pk=req.member_id),
                                                 "2020-02-01", "7"))  # fmt: skip
    assert newer.proposed_salary_value_key_ref == "test-key-2"
    shown = pay.get_member_pay(reader.caller, req.member_id, purpose="x")
    assert [r["salary_value"] for r in shown["records"]] == [VALUE, "7"]
    logs = PayAccessLog.objects.count()
    settings.ALEEKHAN_DATA_KEYS = {"test-key-2": b"n" * 32}
    with pytest.raises(DependencyUnavailable):
        pay.get_member_pay(reader.caller, req.member_id, purpose="x")
    settings.ALEEKHAN_DATA_KEYS = {old_ref: b"w" * 32, "test-key-2": b"n" * 32}
    with pytest.raises(EngineContractError):
        pay.get_member_pay(reader.caller, req.member_id, purpose="x")
    assert PayAccessLog.objects.count() == logs


def test_the_list_shows_the_own_stage_without_values(maker: Who, deciders: list[Who], reader: Who) -> None:
    waiting, draft = submit(maker, propose_pay(maker)), propose_pay(maker)
    line = w.holder("hr.payroll_request.read", "hr.payroll_performance.decide")
    management = w.holder("hr.payroll_request.read", "hr.payroll_management.decide")

    def ids(who: Who) -> set[str]:
        rows = pay.list_pay_requests(who.caller)
        for r in rows:
            matches("PayChangeRequestSummary", r)
        return {r["id"] for r in rows}

    assert ids(maker) == ids(reader) == {str(waiting.pk), str(draft.pk)}
    assert ids(line) == {str(waiting.pk)} and ids(management) == set()
    assert not PayAccessLog.objects.exists()


# ------------------------------------------------------------------------------------------------ labour rate
def test_a_labour_rate_run_is_refused_and_its_summary_has_no_amount() -> None:
    run = f.labour_run()
    count = LabourRateRun.objects.count()
    hr = w.holder("hr.labour_rate.run")
    from platform_core.costing import rates

    exc = refused(
        R10.COSTING_METHOD_NOT_APPROVED, rates.create_labour_rate_run, hr.caller,
        resource_class_id=run.resource_class_id, as_of="2020-01-01",
    )  # fmt: skip
    assert exc.code == ErrorCode.RULE_NOT_APPROVED and LabourRateRun.objects.count() == count
    matches("LabourRateRunSummary", views.labour_rate_run(run))


# ------------------------------------------------------------------------------------------------ leaks
def _tables_with(*needles: str) -> dict[str, int]:
    """Every table of the database whose rows contain a needle in any column, bytea as hex."""
    out: dict[str, int] = {}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
        )
        for (table,) in cur.fetchall():
            for needle in needles:
                cur.execute(
                    f'SELECT count(*) FROM public."{table}" t WHERE t::text LIKE %s',  # noqa: S608
                    [f"%{needle}%"],
                )
                n = cur.fetchone()[0]
                if n:
                    out[table] = out.get(table, 0) + n
    return out


DIGITS = VALUE.split(".")[0]


@pytest.mark.django_db(transaction=True)
def test_a_pay_value_leaves_no_trace_in_the_database_or_the_logs(
    audit_cleanup: None, caplog: pytest.LogCaptureFixture
) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()
    caplog.set_level(logging.DEBUG)
    maker, reader = w.holder(*REQUEST), w.holder(*READER)
    people = [w.holder("hr.payroll_request.decide", p) for p in STAGES]
    member = f5.member()
    body = {
        "member_id": str(member.pk), "proposed_salary_value": VALUE,
        "effective_from": "2020-01-01", "reason": "synthetic",
    }  # fmt: skip
    key = uuid.uuid4()
    send = functools.partial(commands.run, maker.caller, key=key, operation="createPayChangeRequest")
    made = send(body=body)
    again = send(body=dict(reversed(body.items())))
    assert (made.replayed, again.replayed, again.response.body) == (False, True, made.response.body)
    matches("PayChangeRequestSummary", made.response.body)
    with pytest.raises(AleekhanError) as info:  # another value is another request
        send(body={**body, "proposed_salary_value": "5"})
    assert info.value.code == ErrorCode.IDEMPOTENCY_KEY_REUSED
    pk = uuid.UUID(made.response.body["id"])
    step = functools.partial(commands.run, key=None, target=pk)
    steps: list[tuple[Who, str, dict[str, Any]]] = [
        (maker, "submitPayChangeRequest", {"reason": "synthetic"}),
        *((p, "decidePayChangeRequest", {"decision": "APPROVE", "note": "synthetic"}) for p in people),
    ]
    for version, (who, operation, text) in enumerate(steps, 1):
        done = step(who.caller, operation=operation, body=text, expected_version=version, key=uuid.uuid4())
    assert done.response.body["stage"] == "EFFECTIVE"
    assert pay.get_member_pay(reader.caller, member.pk, purpose="x")["records"][0]["salary_value"] == VALUE
    assert pay.get_pay_request(reader.caller, pk, purpose="x")["proposed_salary_value"] == VALUE

    # refused and failed writes with the value in the request
    with pytest.raises(AleekhanError):
        commands.run(
            maker.caller, key=uuid.uuid4(), operation="createPayChangeRequest", body=body
        )  # start not after the newest record
    assert _tables_with(DIGITS, DIGITS.encode().hex()) == {}
    assert DIGITS not in caplog.text
    assert not OutboxEvent.objects.filter(event_type__contains="pay").exists()
    assert not OutboxEvent.objects.filter(aggregate_id=str(pk)).exists()
    # the record of the key does not hold a hash that could be reversed by trying
    row = IdempotencyRecord.objects.get(key=key)
    plain = {"target": None, "version": None, "body": body}
    endpoint = "command:hr.createPayChangeRequest"
    assert row.endpoint == endpoint
    assert row.request_hash != idempotency.request_hash("POST", endpoint, plain)
    assert VALUE not in repr(PayChangeRequest.objects.get(pk=pk)) + repr(PayRecord.objects.get())


def test_the_search_for_leaks_finds_one(maker: Who) -> None:
    """The needle of the test above is found when it is in a row."""
    f5.member(display_label=f"syn {DIGITS}")
    assert _tables_with(DIGITS) == {"workforce_member": 1}


def test_typed_text_and_values_stay_out_of_audit_and_events(
    maker: Who, checker: Who, deciders: list[Who], reader: Who, scale: None
) -> None:
    before = set(AuditEvent.objects.values_list("pk", flat=True))
    member = f5.member()
    approve(maker, deciders, propose_pay(maker, member))
    pay.get_member_pay(reader.caller, member.pk, purpose=SECRET)
    _decide(checker, _propose(maker, validity(), 5))
    cert = _certificate(maker, title=SECRET)
    skills.revoke_certificate(checker.caller, cert.pk, reason=SECRET, expected_version=1)
    audits = AuditEvent.objects.exclude(pk__in=before)
    actions = list(audits.filter(action__startswith="hr.pay").order_by("occurred_at").values_list("action"))
    assert [a for (a,) in actions].count("hr.pay_change_request.approve") == 3
    assert ("hr.pay_record.create",) in actions and ("hr.pay.read",) in actions
    events = OutboxEvent.objects.filter(event_type__startswith="hr.")
    assert {e.event_type for e in events} == {
        "hr.skill_assessment.proposed", "hr.skill_assessment.approved",
        "hr.certificate.created", "hr.certificate.revoked",
    }  # fmt: skip
    for row in (*audits, *events):
        text = json.dumps({k: str(v) for k, v in vars(row).items() if k != "_state"}, ensure_ascii=False)
        assert "987654" not in text and "synthetic secret" not in text, text


def test_a_database_refusal_names_the_rule_and_not_the_row(
    maker: Who, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vault, "seal", lambda *_a: ("test-key-1", b"987654321"))
    with pytest.raises(EngineContractError) as info:
        propose_pay(maker)
    assert str(info.value).endswith("ck_hr_pay_change_request_ciphertext")
    assert SECRET not in str(info.value) and info.value.__suppress_context__


def test_every_hr_and_metric_event_is_documented_and_none_is_about_pay() -> None:
    from django.conf import settings

    doc = (settings.BASE_DIR.parent / "docs/integration/PHASE_10_EVENTS.md").read_text(encoding="utf-8")
    ours = [n for n in CATALOGUE.event_types if n.startswith(("hr.", "analytics."))]
    assert len(ours) == 15 and [n for n in ours if f"`{n}`" not in doc] == []
    assert not [n for n in ours if "pay" in n or "rate" in n]
