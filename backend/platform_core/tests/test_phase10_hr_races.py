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

from platform_core.analytics import metrics
from platform_core.analytics.models import MetricLineage, MetricSnapshot
from platform_core.costing import p10common
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import AleekhanError, ErrorCode, VersionConflict
from platform_core.hr import commands, pay, policy, skills
from platform_core.hr.models import (
    LabourRateRun,
    PayChangeDecision,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
)
from platform_core.hr.refusals import H10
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


def test_two_runs_at_once_are_not_both_judged_visible() -> None:
    """The second run has one person more. Alone each would be visible; it waits, and sees the first."""
    cal = labour.calendar()
    one, members = labour.group("1000", "2000", "3000", cal=cal)
    two = f5.resource_class("SKILL")
    for m in members:
        labour.skilled(m, two)
    labour.person(two, cal, "4000")
    a, b = labour.hr(), labour.hr()
    second = _second_session_waits_for_first(lambda: labour.run(b, two), lambda: labour.run(a, one))
    assert isinstance(second, LabourRateRun), second
    first = LabourRateRun.objects.get(resource_class=one)
    assert (first.reveals_pay, second.reveals_pay, second.small_group) == (False, True, False)
