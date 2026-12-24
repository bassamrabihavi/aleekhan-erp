"""PHASE_10 / 10.3 HR and metrics concurrency on PostgreSQL: the second call runs on its own connection, is
proven to WAIT for the first and then decides on the committed result. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from django.db import connections
from django.db.models.functions import Now

from platform_core.analytics import metrics
from platform_core.analytics.models import MetricLineage, MetricSnapshot
from platform_core.costing import p10common
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError, ErrorCode, VersionConflict
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.opc_models import ResourceClass
from platform_core.hr import commands, labour_runs, pay, policy, skills
from platform_core.hr.models import (
    LabourRateRun,
    PayChangeDecision,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
)
from platform_core.hr.refusals import H10
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.resources.models import CalendarRevision, ResourceCalendar
from platform_core.tests import phase06_world
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_labour as labour
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase10_hr_services import approve, judge, propose_pay, submit
from platform_core.tests.test_phase10_metrics_engine import (
    METRIC,
    PERIOD,
    computed,
    decide,
    propose,
    publish,
    rows,
)
from platform_core.workforce.models import SkillValidity, WorkforceMember

pytestmark = pytest.mark.django_db(transaction=True)
STAGES = tuple(pay.STAGE_PERMISSION.values())


@pytest.fixture(autouse=True)
def catalogue(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> None:
    phase06_world.catalogue()
    w.approve_metric_names(monkeypatch)


def requester() -> Who:
    return w.holder("hr.payroll_request.create")


def deciders() -> list[Who]:
    return [w.holder("hr.payroll_request.decide", *STAGES) for _ in range(3)]


def _refused(result: Any, reason: H10) -> None:
    assert isinstance(result, AleekhanError), result
    assert reason.value in [e.code for e in result.errors], (result.code, result.errors)


def test_one_stage_is_decided_once() -> None:
    maker, (a, b, _c) = requester(), deciders()
    req = submit(maker, propose_pay(maker))

    def late() -> Any:  # with the version it had read before
        return pay.decide_pay_request(
            b.caller, req.pk, decision="APPROVE", note="x", expected_version=req.row_version
        )

    result = _second_session_waits_for_first(late, lambda: pay.decide_pay_request(
        a.caller, req.pk, decision="APPROVE", note="x", expected_version=req.row_version))  # fmt: skip
    assert isinstance(result, VersionConflict), result
    assert PayChangeDecision.objects.get().decided_by_id == a.pk
    assert PayChangeRequest.objects.get().stage == "HR_REVIEW"


def test_two_changes_with_one_start_date_give_one_record() -> None:
    maker, people = requester(), deciders()
    member = f5.member()
    one, two = (submit(maker, propose_pay(maker, member)) for _ in range(2))
    for who in people[:2]:
        judge(who, one)
        judge(who, two)
    last = people[2]
    result = _second_session_waits_for_first(lambda: judge(last, two), lambda: judge(last, one))
    _refused(result, H10.PAY_START_NOT_AFTER_LATEST)
    assert PayRecord.objects.get().source_request_id == one.pk
    two.refresh_from_db()
    assert two.stage == "MANAGEMENT_APPROVAL"


def test_two_sweeps_write_one_record(monkeypatch: pytest.MonkeyPatch) -> None:
    today = p10common.today()
    monkeypatch.setattr(pay, "today", lambda: today - dt.timedelta(days=30))
    maker = requester()
    assert approve(maker, deciders(), propose_pay(maker, None, today)).stage == "APPROVED"
    monkeypatch.setattr(pay, "today", lambda: today)
    assert _second_session_waits_for_first(pay.apply_due_pay, pay.apply_due_pay) == 0
    assert PayRecord.objects.count() == 1


def test_the_same_pay_request_sent_twice_at_once_makes_one() -> None:
    maker, key = requester(), uuid.uuid4()
    body = {
        "member_id": str(f5.member().pk), "proposed_salary_value": "5",
        "effective_from": "2020-01-01", "reason": "x",
    }  # fmt: skip
    start = threading.Barrier(2)

    def send(_n: int) -> Any:
        try:
            start.wait(timeout=20)
            return commands.run(maker.caller, key=key, operation="createPayChangeRequest", body=body)
        except AleekhanError as exc:  # the first one is still running
            return exc
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, range(2)))
    assert all(r.code == ErrorCode.IDEMPOTENCY_IN_PROGRESS for r in results if isinstance(r, AleekhanError))
    assert [r.replayed for r in results if not isinstance(r, AleekhanError)].count(False) == 1
    assert PayChangeRequest.objects.count() == 1


def test_two_levels_of_one_skill_leave_one_approved(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "SKILL_LEVELS", frozenset(range(1, 6)))  # TEST-ONLY, P10-D6 is open
    maker, checker = w.holder("hr.skill.manage"), w.holder("hr.skill.approve")
    old = f.assessment()
    one, two = (
        skills.propose_assessment(
            maker.caller, skill_validity_id=old.skill_validity_id, level=n, assessed_on="2020-01-01"
        )
        for n in (1, 2)
    )

    def yes(a: SkillAssessment) -> SkillAssessment:
        return skills.decide_assessment(
            checker.caller, a.pk, decision="APPROVE", note="x", expected_version=a.row_version
        )

    result = _second_session_waits_for_first(lambda: yes(two), lambda: yes(one))
    assert isinstance(result, SkillAssessment), result
    one.refresh_from_db()
    assert (one.status, result.status) == ("SUPERSEDED", "APPROVED")


@pytest.mark.parametrize("newer_second", [True, False])
def test_two_metric_revisions_published_together_leave_one(newer_second: bool) -> None:
    maker, checker = w.holder(*METRIC), w.holder(*METRIC)
    one, two = (decide(checker, propose(maker)) for _ in range(2))
    first, second = (one, two) if newer_second else (two, one)
    result = _second_session_waits_for_first(
        lambda: publish(checker, second), lambda: publish(checker, first)
    )
    assert isinstance(result, AleekhanError) is (not newer_second), result
    one.refresh_from_db()
    two.refresh_from_db()
    assert (one.status, two.status) == ("RETIRED" if newer_second else "APPROVED", "PUBLISHED")


def test_two_jobs_with_the_same_inputs_store_one_snapshot() -> None:
    maker, checker = w.holder(*METRIC), w.holder(*METRIC)
    rev = publish(checker, decide(checker, propose(maker)))
    c = computed(*rows("1", "2"))

    def job() -> bool:
        return metrics.store_snapshot(rev.pk, dimensions={}, computation=c, **PERIOD)[1]

    assert _second_session_waits_for_first(job, job) is False
    assert (MetricSnapshot.objects.count(), MetricLineage.objects.count()) == (1, 2)


# --------------------------------------------------------------------- labour rate runs (REV-1336)
def two_groups() -> tuple[ResourceClass, ResourceClass, list[WorkforceMember], ResourceCalendar]:
    """The second group has one person more. Alone each rate would be visible."""
    cal = labour.calendar()
    one, members = labour.group("1000", "2000", "3000", cal=cal)
    two = f5.resource_class("SKILL")
    for m in members:
        labour.skilled(m, two)
    labour.person(two, cal, "4000")
    return one, two, members, cal


def ready(who: Who, cls: ResourceClass) -> labour_runs.Store:
    return labour_runs.prepare_labour_rate_run(who.caller, resource_class_id=cls.pk, as_of=labour.ON)


def not_stored(store: labour_runs.Store, reason: H10 = H10.LABOUR_DATA_CHANGED) -> None:
    before = LabourRateRun.objects.count(), AuditEvent.objects.count(), OutboxEvent.objects.count()
    with pytest.raises(AleekhanError) as info:
        store(None)
    _refused(info.value, reason)
    assert before == (LabourRateRun.objects.count(), AuditEvent.objects.count(), OutboxEvent.objects.count())


def test_two_runs_at_once_are_not_both_judged_visible() -> None:
    """Both were calculated without the other. The later one is refused, and sees the first when repeated."""
    one, two, _members, _cal = two_groups()
    a, b = labour.hr(), labour.hr()
    late, soon = ready(b, two), ready(a, one)
    first = soon(None)
    not_stored(late)
    second = labour.run(b, two)
    assert (first.reveals_pay, second.reveals_pay, second.small_group) == (False, True, False)


def test_a_store_waits_for_another_one_and_then_sees_it() -> None:
    one, two, _members, _cal = two_groups()
    late, soon = ready(labour.hr(), two), ready(labour.hr(), one)
    _refused(_second_session_waits_for_first(lambda: late(None), lambda: soon(None)), H10.LABOUR_DATA_CHANGED)
    assert LabourRateRun.objects.get().resource_class == one


def test_a_hidden_run_meanwhile_changes_nothing() -> None:
    one, _two, _members, cal = two_groups()
    small, _ = labour.group("1000", "2000", cal=cal)
    store = ready(labour.hr(), one)
    assert labour.run(labour.hr(), small).small_group
    assert store(None).reveals_pay is False


@pytest.mark.parametrize(
    "what", ["pay", "due", "joiner", "left", "revoked", "crew", "calendar", "same_class"]
)
def test_whatever_a_run_has_read_is_checked_under_the_lock(what: str) -> None:
    one, two, members, cal = two_groups()
    who = labour.hr()
    store = ready(who, one)
    reason = H10.LABOUR_DATA_CHANGED
    if what == "pay":  # with the same amount: the record counts, never the value
        labour.raise_pay(members[0], "1000", labour.ON)
    elif what == "due":
        f.approved_pay_request(members[0], labour.ON, "1000")
        reason = H10.LABOUR_DATA_PENDING
    elif what == "joiner":
        labour.person(one, cal, "4000")
    elif what == "left":
        WorkforceMember.objects.filter(pk=members[0].pk).update(status="INACTIVE")
    elif what == "revoked":
        with w.unguarded():
            SkillValidity.objects.filter(member=members[0], resource_class=one).update(
                status="REVOKED", revoked_by=who.pk, revoked_at=Now()
            )
    elif what == "crew":
        labour.rewrite(members[0], valid_to=labour.ON)
        labour.assign(members[0], labour.calendar(exceptions=[(labour.ON, "HOLIDAY")]), valid_from=labour.ON)
    elif what == "calendar":
        with w.unguarded():
            CalendarRevision.objects.filter(calendar=cal).update(status="SUPERSEDED")
        reason = H10.LABOUR_CALENDAR_NOT_APPROVED
    else:
        labour.run(labour.hr(), one)
    not_stored(store, reason)
    assert not LabourRateRun.objects.filter(resource_class=two).exists()


def test_another_write_does_not_wait_for_the_calculation_and_a_second_run_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one, two, _members, _cal = two_groups()
    a, b = labour.hr(), labour.hr()
    calculating, go_on = threading.Event(), threading.Event()
    original = labour_runs._calculate

    def slow(*args: Any) -> Any:
        calculating.set()
        assert go_on.wait(timeout=30)
        return original(*args)

    def send(who: Who, cls: ResourceClass, key: uuid.UUID) -> Any:
        body = {"resource_class_id": str(cls.pk), "as_of": labour.ON.isoformat()}
        return commands.run(who.caller, key=key, operation="createLabourRateRun", body=body)

    def first() -> Any:
        try:
            return send(a, one, uuid.uuid4())
        finally:
            connections.close_all()

    key = uuid.uuid4()
    monkeypatch.setattr(labour_runs, "_calculate", slow)
    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(first)
        try:
            assert calculating.wait(timeout=30)
            with connections["default"].cursor() as cur:  # a wait would fail and not only be slow
                cur.execute("SET lock_timeout = '2s'")
            with unit_of_work(RequestContext(Actor.system()), require_event=False) as uow:
                uow.audit(action="platform.synthetic.race", resource_type="platform.synthetic")
            with pytest.raises(AleekhanError) as info:
                send(b, two, key)
            _refused(info.value, H10.LABOUR_RUN_BUSY)
            assert info.value.http_status == 409
        finally:
            go_on.set()
            with connections["default"].cursor() as cur:
                cur.execute("RESET lock_timeout")
        assert running.result(timeout=30).response.status == 200
    again = send(b, two, key)  # the refusal is not kept for the key
    assert not again.replayed and again.response.body["hidden_reason"] == "COMPARISON"


def test_a_run_over_the_time_limit_stores_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    one, _two, _members, _cal = two_groups()
    who, key = labour.hr(), uuid.uuid4()
    body = {"resource_class_id": str(one.pk), "as_of": labour.ON.isoformat()}

    def send() -> Any:
        return commands.run(who.caller, key=key, operation="createLabourRateRun", body=body)

    with monkeypatch.context() as limit:
        limit.setattr(policy, "RUN_TIME_LIMIT_S", -1.0)
        with pytest.raises(AleekhanError) as info:
            send()
    _refused(info.value, H10.LABOUR_RUN_TIME_LIMIT)
    assert not LabourRateRun.objects.exists()
    assert not send().replayed and LabourRateRun.objects.count() == 1
