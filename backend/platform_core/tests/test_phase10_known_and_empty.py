"""PHASE_10 / 10.4 rework: records that do not exist yet, a replay after the caller lost the permission or the
scope, and a pay request the caller does not know (REV-1121, -1122, -1123), through the service and over HTTP.
SYNTHETIC data only."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any

import pytest

from platform_core.analytics import commands as metric_commands
from platform_core.analytics import metrics
from platform_core.analytics.pure import Computation
from platform_core.costing import commands as cost_commands
from platform_core.costing import read
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import give_role
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import AccessDenied, AleekhanError, NotFound
from platform_core.hr import commands as hr_commands
from platform_core.hr import labour_runs, pay, skills
from platform_core.hr.models import PayAccessLog, PayChangeRequest
from platform_core.identity.models import RoleAssignment
from platform_core.models import AuditEvent, IdempotencyRecord
from platform_core.tests import phase01_api as api
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_metrics_engine as metrics_test
from platform_core.tests.phase10_api import OPS, PAY, Session, call, names_of
from platform_core.tests.test_phase10_hr_services import READER, REQUEST, STAGES

pytestmark = pytest.mark.django_db(transaction=True)
WHY: dict[str, Any] = {"purpose": "synthetic purpose"}
YES: dict[str, Any] = {"decision": "APPROVE", "note": "synthetic"}


@pytest.fixture(autouse=True)
def http(api_db: None, clear_cache: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()


def _draft(member: Any = None) -> dict[str, Any]:
    return {
        "member_id": str((member or f5.member()).pk), "proposed_salary_value": "321.5",
        "effective_from": "2020-01-01", "reason": "synthetic",
    }  # fmt: skip


# ------------------------------------------------------------------------------------------------ REV-1121
@pytest.mark.parametrize("through", ["service", "http"])
@pytest.mark.parametrize("draft", [False, True])
def test_a_person_without_a_pay_record_has_an_empty_logged_answer(through: str, draft: bool) -> None:
    reader, member = Session.of(w.holder(*READER)), f5.member()
    if draft:
        f.pay_request(member)

    def read_pay(member_id: uuid.UUID) -> Any:
        if through == "http":
            return reader.ask("getMemberPay", WHY, target=member_id)
        return pay.get_member_pay(reader.who.caller, member_id, **WHY)

    shown = read_pay(member.pk)
    log = PayAccessLog.objects.get()
    assert shown == {"member_id": str(member.pk), "records": [], "access_log_id": str(log.pk)}
    assert (log.actor_id, log.member_id, log.purpose) == (reader.who.pk, member.pk, WHY["purpose"])
    row = AuditEvent.objects.get(action="hr.pay.read", actor_id=reader.who.pk)
    assert (row.outcome, row.resource_id) == ("SUCCESS", str(member.pk))

    # an unknown person stays unknown, and the attempt is audited
    nobody = uuid.uuid4()
    if through == "http":
        reader.fail("getMemberPay", WHY, status=404, reason="NOT_FOUND", target=nobody)
    else:
        with pytest.raises(NotFound):
            read_pay(nobody)
    denied = AuditEvent.objects.get(outcome="DENIED", actor_id=reader.who.pk)
    assert (denied.resource_id, PayAccessLog.objects.count()) == (str(nobody), 1)


def test_every_other_read_answers_when_there_is_nothing() -> None:
    who = Session.of(w.holder(*w.PERMISSIONS))
    lists = [i for i, (_m, path, op) in OPS.items() if "Cursor" in names_of(op) and "{" not in path]
    assert len(lists) == 14
    for op_id in lists:
        got = who.ask(op_id)
        assert got["items"] == [] and got["page"]["next_cursor"] is None, op_id
    me = who.who.caller
    services: list[Callable[..., Any]] = [
        read.list_rate_cards, read.list_material_prices, read.list_estimates, read.list_quotes,
        skills.list_assessments, skills.list_certificates, skills.list_trainings,
        pay.list_pay_requests, metrics.list_metrics, labour_runs.list_labour_rate_runs,
        skills.list_members, skills.list_skill_groups, read.list_skill_groups, read.list_estimate_bases,
    ]  # fmt: skip
    assert len(services) == len(lists) and all(fn(me) == [] for fn in services)
    # records without the rows below them
    card = f.rate_card("MACHINE")
    assert read.list_rate_revisions(me, card.pk) == []
    assert who.ask("listCostRateRevisions", target=card.pk)["items"] == []
    req = f.pay_request()
    assert pay.get_pay_request(me, req.pk, **WHY)["decisions"] == []
    assert who.ask("getPayChangeRequest", WHY, target=req.pk)["decisions"] == []


def test_a_snapshot_without_a_source_row_has_an_empty_lineage(monkeypatch: pytest.MonkeyPatch) -> None:
    w.approve_metric_names(monkeypatch)
    maker, checker = w.holder(*metrics_test.METRIC), w.holder(*metrics_test.METRIC)
    rev = metrics_test.publish(checker, metrics_test.decide(checker, metrics_test.propose(maker)))
    snap, _ = metrics_test.store(rev, Computation((), (0, 0), ()))
    assert snap.state == "UNAVAILABLE"
    assert metrics.get_lineage(maker.caller, snap.pk)["rows"] == []
    shown = Session.of(maker).ask("getMetricLineage", target=snap.pk)
    assert (shown["rows"], shown["hidden_row_count"], shown["page"]["next_cursor"]) == ([], 0, None)


# ------------------------------------------------------------------------------------------------ REV-1122
def _card() -> dict[str, Any]:
    cls = f5.resource_class("MACHINE_CLASS")
    return {"code": "SYN-REPLAY", "name_fa": "کارت", "kind": "MACHINE", "resource_class_id": str(cls.pk)}


def _training() -> dict[str, Any]:
    return {
        "member_id": str(f5.member().pk), "title": "دوره", "started_on": "2020-01-01",
        "result": "IN_PROGRESS",
    }  # fmt: skip


CASES: Mapping[str, tuple[Any, str, Callable[[], dict[str, Any]], tuple[str, ...]]] = {
    "costing": (cost_commands, "createCostRateCard", _card, ("costing.rate.propose",)),
    "hr": (hr_commands, "createTrainingRecord", _training, ("hr.skill.manage",)),
    "metrics": (metric_commands, "proposeMetricRevision", lambda: metrics_test.BODY, metrics_test.METRIC),
    "pay": (hr_commands, "createPayChangeRequest", _draft, REQUEST),
}


@pytest.mark.parametrize("through", ["service", "http"])
@pytest.mark.parametrize("module", CASES)
def test_a_replay_needs_the_present_permission_and_scope(
    module: str, through: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    w.approve_metric_names(monkeypatch)
    commands, operation, make, permissions = CASES[module]
    who, body, key = Session.of(w.holder(*permissions)), make(), str(uuid.uuid4())

    def send(key: str) -> tuple[int, bool]:
        if through == "http":
            got = call(who.client, operation, body, key=key)
            return got.status_code, bool(got.get("Idempotent-Replayed"))
        try:
            done = commands.run(who.who.caller, key=uuid.UUID(key), operation=operation, body=body)
        except AleekhanError as exc:
            return exc.http_status, False
        return 201, done.replayed

    assert (send(key), send(key)) == ((201, False), (201, True))
    w.narrow(who.who)  # the same role for one organisation unit
    assert send(key) == send(str(uuid.uuid4())) == (404, False)
    w.narrow(who.who, to_unit=False)
    assert send(key) == send(str(uuid.uuid4())) == (403, False)
    assert IdempotencyRecord.objects.count() == 1  # a refusal is not stored in place of the answer
    audited = AuditEvent.objects.filter(outcome="DENIED", actor_id=who.who.pk).count()
    assert audited == (4 if operation in PAY else 0)


def test_every_command_names_the_permission_of_the_contract() -> None:
    for module in (cost_commands, hr_commands, metric_commands):
        for operation, (_service, _view, permission) in module._COMMANDS.items():
            assert permission == OPS[operation][2]["x-aleekhan-permission"], operation


@pytest.mark.parametrize("through", ["service", "http"])
def test_a_decision_is_replayed_only_with_the_permission_of_its_stage(through: str) -> None:
    decider = Session.of(w.holder(pay.DECIDE, STAGES[0]))
    req = _at("PERFORMANCE_REVIEW")
    send = _sender(through, decider, req, 2, str(uuid.uuid4()))
    assert send()[0] == 200
    assert send()[0] == 200  # the request has left the stage and the list, the own decision is known
    assert IdempotencyRecord.objects.count() == 1
    w.narrow(decider.who, to_unit=False)  # the permission of the stage goes, the general one comes back
    give_role(decider.who.user, RoleAssignment.objects.get(user=w.holder(pay.DECIDE).user).role.code)
    assert send() == (404, "NOT_FOUND", "")
    # who still sees the request in the list learns that the permission is missing
    give_role(decider.who.user, RoleAssignment.objects.get(user=w.holder(*READER).user).role.code)
    assert send()[:2] == (403, "ACCESS_DENIED")


# ------------------------------------------------------------------------------------------------ REV-1123
def _at(stage: str) -> PayChangeRequest:
    req = f.pay_request(created_by=user())  # a decision needs a known writer
    if stage != "DRAFT":
        f.submit_pay(req)
    if stage == "HR_REVIEW":
        f.pay_decision(req, "PERFORMANCE_REVIEW")
    req.refresh_from_db()
    assert req.stage == stage
    return req


def _sender(
    through: str, who: Session, req: PayChangeRequest | uuid.UUID, version: int, key: str | None = None
) -> Callable[[], tuple[int, str, str]]:
    """Sends a decision; the status, the code and the text of the refusal."""
    target = req if isinstance(req, uuid.UUID) else req.pk

    def send() -> tuple[int, str, str]:
        sent = key or str(uuid.uuid4())
        if through == "http":
            got = call(who.client, "decidePayChangeRequest", YES, target=target, version=version, key=sent)
            text = api.body(got)
            return got.status_code, text.get("code", ""), text.get("detail", "")
        try:
            hr_commands.run(
                who.who.caller, key=uuid.UUID(sent), operation="decidePayChangeRequest", body=YES,
                target=target, expected_version=version,
            )  # fmt: skip
        except AleekhanError as exc:
            return exc.http_status, exc.code.value, exc.detail or ""
        return 200, "", ""

    return send


@pytest.mark.parametrize("through", ["service", "http"])
@pytest.mark.parametrize("extra", [(), (pay.READ,), (pay.READ, STAGES[2])], ids=["none", "read", "stage"])
def test_a_request_that_the_list_hides_is_an_unknown_one(through: str, extra: tuple[str, ...]) -> None:
    who = Session.of(w.holder(pay.DECIDE, *extra))
    unknown = _sender(through, who, uuid.uuid4(), 1)()
    assert unknown[:2] == (404, "NOT_FOUND")
    asked = 1
    for stage in ("DRAFT", "PERFORMANCE_REVIEW", "HR_REVIEW"):
        req = _at(stage)
        for version in (req.row_version, req.row_version + 5):
            assert _sender(through, who, req, version)() == unknown, (stage, version)
            asked += 1
    if pay.READ in extra:
        assert pay.list_pay_requests(who.who.caller) == []
    rows = AuditEvent.objects.filter(outcome="DENIED", actor_id=who.who.pk)
    assert rows.count() == asked and {(r.after or {})["code"] for r in rows} == {"NOT_FOUND"}
    assert not IdempotencyRecord.objects.exists()


@pytest.mark.parametrize("through", ["service", "http"])
def test_who_knows_the_request_but_not_the_stage_is_refused_without_its_name(through: str) -> None:
    who = Session.of(w.holder(pay.DECIDE, *READER))  # the list shows every request
    for stage in ("PERFORMANCE_REVIEW", "HR_REVIEW"):
        req = _at(stage)
        status, code, text = _sender(through, who, req, req.row_version)()
        assert (status, code) == (403, "ACCESS_DENIED") and "payroll" not in text and stage not in text
        assert _sender(through, who, req, req.row_version + 5)()[:2] == (412, "VERSION_CONFLICT")


def test_the_use_case_itself_does_not_tell_either() -> None:
    who: Who = w.holder(pay.DECIDE)
    told = []
    for pk, version in ((uuid.uuid4(), 1), (_at("DRAFT").pk, 9), (_at("HR_REVIEW").pk, 9)):
        with pytest.raises(NotFound) as info:
            pay.decide_pay_request(who.caller, pk, **YES, expected_version=version)
        told.append(info.value.detail)
    assert len(set(told)) == 1
    with pytest.raises(AccessDenied):
        pay.check_decider(w.holder(*REQUEST).caller, uuid.uuid4())
