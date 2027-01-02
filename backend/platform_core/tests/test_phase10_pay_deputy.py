"""PHASE_10 / 10.3l and 10.3n (P10-D18 (b), P10-D20 (a)): a named deputy decides a pay change about the
production manager, the HR manager or the owner himself. Real roles, SYNTHETIC people and values only."""

from __future__ import annotations

import uuid
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.errors import AccessDenied, NotFound, SelfApprovalForbidden
from platform_core.hr import commands, pay
from platform_core.hr.models import PayAccessLog, PayChangeRequest
from platform_core.identity import roles
from platform_core.identity.models import Role, RoleAssignment, RolePermission, User
from platform_core.models import AuditEvent
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase10_matrix import WHY, YES, decided, sent
from platform_core.workflow import approvals
from platform_core.workflow.models import ApprovalRequest
from platform_core.workforce.models import WorkforceMember

tx = pytest.mark.django_db(transaction=True)
OF = {
    "production_manager": "pay_deputy_production",
    "hr_manager": "pay_deputy_hr",
    "owner_admin": "pay_deputy_owner",
}
AFTER = {"production_manager": "HR_REVIEW", "hr_manager": "MANAGEMENT_APPROVAL", "owner_admin": "EFFECTIVE"}
VALUE = "987654.5"


@pytest.fixture(autouse=True)
def no_limits(settings: Any) -> None:
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")


def of(*codes: str) -> Session:
    return Session.of(holder(*codes))


def entry(who: Session) -> WorkforceMember:
    """The roster entry of a user."""
    return f5.member(user=who.who.user)


def at_stage_of(role: str, member: WorkforceMember, officer: Session, **by: Session) -> Any:
    """A request about ``member`` that waits at the stage of ``role``; ``by`` = who decided before."""
    req = sent(officer, member, VALUE)
    if role != "production_manager":
        req = decided(by.get("production") or of("production_manager"), req)
    if role == "owner_admin":
        req = decided(by.get("manager") or of("hr_manager"), req)
    return req


def state(who: Session, req: Any) -> Any:
    (item,) = [i for i in who.ask("listPayChangeRequests")["items"] if i["id"] == req["id"]]
    assert "proposed_salary_value" not in item
    return item["waiting_for"]


def end_roles(who: Session) -> None:
    w.narrow(who.who, to_unit=False)


# ------------------------------------------------------------------------------------------------ what he may
@tx
@pytest.mark.parametrize("role", list(OF))
def test_the_deputy_decides_the_request_about_the_person_he_stands_in_for(http: None, role: str) -> None:
    officer, subject = of("hr_officer"), of(role)
    req = at_stage_of(role, entry(subject), officer)
    ask = {"target": req["id"], "version": req["row_version"]}
    assert state(officer, req) == "DEPUTY_MISSING"
    deputy = of(OF[role])
    assert state(officer, req) == state(deputy, req) == "DEPUTY"

    stale = Session.of(deputy.who, mfa=False)
    stale.fail("getPayChangeRequest", WHY, status=401, reason="MFA_REQUIRED", target=req["id"])
    stale.fail("decidePayChangeRequest", YES, status=401, reason="MFA_REQUIRED", **ask)
    assert not PayAccessLog.objects.exists()
    shown = deputy.ask("getPayChangeRequest", WHY, target=req["id"])
    assert (shown["proposed_salary_value"], shown["waiting_for"]) == (VALUE, "DEPUTY")
    log = PayAccessLog.objects.get()
    assert (log.actor_id, str(log.pay_change_request_id)) == (deputy.who.pk, req["id"])

    before = req["stage"]
    req = decided(deputy, req)
    assert req["stage"] == AFTER[role]
    row = AuditEvent.objects.get(action="hr.pay_change_request.approve", actor_id=deputy.who.pk)
    assert (row.after or {})["as_deputy"] is True and (row.before or {})["stage"] == before
    # it is no longer there for him
    assert deputy.ask("listPayChangeRequests")["items"] == []
    deputy.fail("getPayChangeRequest", WHY, status=404, target=req["id"])
    for after in {"production_manager": ("hr_manager", "owner_admin"), "hr_manager": ("owner_admin",)}.get(
        role, ()
    ):
        holder_ = of(after)
        assert state(officer, req) == "STAGE_HOLDER"
        req = decided(holder_, req)
        assert req["stage"] == AFTER[after]
    own = AuditEvent.objects.filter(action="hr.pay_change_request.approve").exclude(actor_id=deputy.who.pk)
    assert own.exists() and not [r for r in own if "as_deputy" in (r.after or {})]


@tx
def test_the_deputy_finds_nothing_else(http: None) -> None:
    officer, hr = of("hr_officer"), of("hr_manager")
    production, owner = of("production_manager"), of("owner_admin")
    of_production, of_hr, of_owner = (of(code) for code in OF.values())
    about = {
        "worker": f5.member(),
        "production": entry(production),
        "hr": entry(hr),
        "owner": entry(owner),
    }
    f.pay_record(f.approved_pay_request(about["production"]))  # present pay of the person he stands in for
    old = PayChangeRequest.objects.get(member=about["production"])
    reqs = {n: sent(officer, m, VALUE, "2020-02-01") for n, m in about.items()}
    draft = officer.do("createPayChangeRequest", {
        "member_id": str(about["production"].pk), "proposed_salary_value": VALUE,
        "effective_from": "2020-03-01", "reason": "synthetic",
    })  # fmt: skip

    def closed(who: Session, req: Any) -> None:
        got = [
            who.fail(op, body, status=404, target=pk, **more)
            for op, body, more in (
                ("getPayChangeRequest", WHY, {}),
                ("decidePayChangeRequest", YES, {"version": req["row_version"]}),
            )
            for pk in (req["id"], uuid.uuid4())
        ]
        for known, unknown in (got[:2], got[2:]):
            assert {**known, "request_id": 0, "instance": 0} == {**unknown, "request_id": 0, "instance": 0}

    # the first stage: only the request about the production manager, for his deputy only
    assert [i["id"] for i in of_production.ask("listPayChangeRequests")["items"]] == [
        reqs["production"]["id"]
    ]
    for name in ("worker", "hr", "owner"):
        closed(of_production, reqs[name])
    for who in (of_hr, of_owner):
        assert who.ask("listPayChangeRequests")["items"] == []
        for req in (*reqs.values(), draft):
            closed(who, req)
    closed(of_production, draft)
    closed(of_production, {"id": str(old.pk), "row_version": old.row_version})
    # the second stage: only the one about the HR manager, who reads it and cannot decide it
    for name in ("worker", "hr", "owner"):
        reqs[name] = decided(production, reqs[name])
    assert [i["id"] for i in of_hr.ask("listPayChangeRequests")["items"]] == [reqs["hr"]["id"]]
    hr.fail("decidePayChangeRequest", YES, status=403, reason="OWN_RECORD", target=reqs["hr"]["id"],
            version=reqs["hr"]["row_version"])  # fmt: skip
    for name in ("worker", "production", "owner"):
        closed(of_hr, reqs[name])
    for who in (of_production, of_owner):
        closed(who, reqs["hr"])
    # the last stage: only the one about the owner
    reqs["hr"] = decided(of_hr, reqs["hr"])
    for name in ("worker", "owner"):
        reqs[name] = decided(hr, reqs[name])
    assert [i["id"] for i in of_owner.ask("listPayChangeRequests")["items"]] == [reqs["owner"]["id"]]
    for name in ("worker", "hr"):
        closed(of_owner, reqs[name])
    for name in ("worker", "hr", "owner"):
        closed(of_hr, reqs[name])
    closed(of_production, reqs["owner"])
    for who in (of_production, of_hr, of_owner):
        who.fail("getMemberPay", WHY, status=403, target=about["production"].pk)
        for op in ("listLabourRateRuns", "listCostRateCards", "listEstimates", "listQuotes", "listHrMembers"):
            who.ask(op, status=403)
        who.fail("createPayChangeRequest", {}, status=403)
        who.fail("createLabourRateRun", {}, status=403)
    assert not PayAccessLog.objects.exists()


@tx
def test_one_person_decides_one_stage_and_never_his_own(http: None) -> None:
    officer = of("hr_officer")
    # deputy for both: he decided the first stage of a person with both roles
    subject, both = of("production_manager", "owner_admin"), of(OF["production_manager"], OF["owner_admin"])
    req = decided(both, at_stage_of("production_manager", entry(subject), officer))
    req = decided(of("hr_manager"), req)
    assert state(officer, req) == "DEPUTY_MISSING"
    both.fail("decidePayChangeRequest", YES, status=403, reason="PAY_STAGE_ALREADY_DECIDED",
              target=req["id"], version=req["row_version"])  # fmt: skip
    of(OF["owner_admin"])
    assert state(officer, req) == "DEPUTY"

    # a request about the deputy is one like any other
    req = sent(officer, entry(both))
    assert state(officer, req) == "STAGE_HOLDER"
    both.fail("decidePayChangeRequest", YES, status=404, target=req["id"], version=req["row_version"])

    end_roles(both)
    end_roles(subject)

    # the requester
    maker = of("hr_officer", OF["production_manager"])
    himself = of("production_manager")
    req = sent(maker, entry(himself))
    assert state(maker, req) == "DEPUTY_MISSING"
    maker.fail("decidePayChangeRequest", YES, status=403, reason="APPROVER_IS_MAKER", target=req["id"],
               version=req["row_version"])  # fmt: skip
    # the person himself, who is his own deputy by mistake
    end_roles(himself)
    end_roles(maker)
    odd = of("production_manager", OF["production_manager"])
    req = sent(officer, entry(odd))
    assert state(officer, req) == "DEPUTY_MISSING"
    assert req["id"] not in str(odd.ask("listPayChangeRequests"))
    odd.fail("decidePayChangeRequest", YES, status=404, target=req["id"], version=req["row_version"])


@tx
def test_two_holders_a_deputy_who_leaves_and_a_subject_who_loses_the_role(http: None) -> None:
    officer, first, second = of("hr_officer"), of("production_manager"), of("production_manager")
    req = sent(officer, entry(first))
    assert state(officer, req) == state(second, req) == "STAGE_HOLDER"  # the other one decides, as before
    deputy = of(OF["production_manager"])
    assert state(officer, req) == "DEPUTY" and state(second, req) == "DEPUTY"  # either of them
    other = sent(officer, entry(second))
    assert {i["id"] for i in deputy.ask("listPayChangeRequests")["items"]} == {req["id"], other["id"]}
    req = decided(second, req)
    # he leaves: nothing hangs on his name, and the next one finds the request
    end_roles(second)
    end_roles(first)
    third = of("production_manager")
    assert state(officer, other) == "STAGE_HOLDER"  # its subject is no holder any more
    assert deputy.ask("listPayChangeRequests")["items"] == []
    req = sent(officer, entry(third))
    assert state(officer, req) == "DEPUTY"
    User.objects.filter(pk=deputy.who.pk).update(status="DISABLED")
    assert state(officer, req) == "DEPUTY_MISSING"
    end_roles(deputy)
    assert state(officer, req) == "DEPUTY_MISSING"
    assert state(of(OF["production_manager"]), req) == "DEPUTY"
    # the stage of HR, before and after another HR manager is there
    hr = of("hr_manager")
    req = decided(third, sent(officer, entry(hr)))
    assert state(officer, req) == "DEPUTY_MISSING"
    another = of("hr_manager")
    assert state(another, req) == "STAGE_HOLDER"
    end_roles(hr)
    end_roles(another)
    assert state(officer, req) == "STAGE_HOLDER_MISSING"  # about no holder any more


@tx
def test_the_deputy_of_hr_with_a_second_task_decides_one_stage_and_reads_no_pay(http: None) -> None:
    officer = of("hr_officer")
    subject, both = of("production_manager", "hr_manager"), of(OF["production_manager"], OF["hr_manager"])
    req = decided(both, at_stage_of("production_manager", entry(subject), officer))
    assert state(officer, req) == "DEPUTY_MISSING"
    both.fail("decidePayChangeRequest", YES, status=403, reason="PAY_STAGE_ALREADY_DECIDED",
              target=req["id"], version=req["row_version"])  # fmt: skip
    other = of(OF["hr_manager"])
    assert decided(other, req)["stage"] == "MANAGEMENT_APPROVAL"
    # the requester as deputy of the HR manager
    end_roles(subject)
    end_roles(both)
    end_roles(other)
    maker, chief, production = of("hr_officer", OF["hr_manager"]), of("hr_manager"), of("production_manager")
    req = decided(production, sent(maker, entry(chief)))
    assert state(maker, req) == "DEPUTY_MISSING"
    maker.fail("decidePayChangeRequest", YES, status=403, reason="APPROVER_IS_MAKER", target=req["id"],
               version=req["row_version"])  # fmt: skip
    # a unit scope gives nothing: the list is 404, as for every pay operation
    deputy = holder(OF["hr_manager"])
    w.narrow(deputy)
    assert state(maker, req) == "DEPUTY_MISSING"
    Session.of(deputy).fail("listPayChangeRequests", status=404)


@tx
def test_the_deputy_of_hr_has_no_part_in_a_cancellation(http: None) -> None:
    """It is decided at the management stage, also for a change that he approved."""
    officer, chief, production, owner = (
        of(r) for r in ("hr_officer", "hr_manager", "production_manager", "owner_admin")
    )
    deputy = of(OF["hr_manager"])
    req = decided(production, sent(officer, entry(chief), VALUE, "2099-01-01"))
    req = decided(owner, decided(deputy, req))
    assert req["stage"] == "APPROVED"
    ask = {"target": req["id"], "version": req["row_version"]}
    chief.fail("requestPayChangeCancellation", {"reason": "synthetic"}, status=403, **ask)
    req = officer.do("requestPayChangeCancellation", {"reason": "synthetic"}, **ask)
    assert state(officer, req) == "STAGE_HOLDER"
    ask["version"] = req["row_version"]
    assert deputy.ask("listPayChangeRequests")["items"] == []
    deputy.fail("getPayChangeRequest", WHY, status=404, target=req["id"])
    # he knows the change by his own decision, and still may not decide here
    deputy.fail("decidePayChangeCancellation", YES, status=404, **ask)
    assert owner.do("decidePayChangeCancellation", YES, **ask)["stage"] == "CANCELLED"


@pytest.mark.django_db
def test_the_list_costs_the_same_for_many_requests() -> None:
    officer = holder("hr_officer")
    subject = holder("production_manager")
    counts: list[tuple[int, int]] = []
    for _ in range(2):
        for member in (f5.member(), f5.member()):
            f.submit_pay(f.pay_request(member))
        if not counts:
            f.submit_pay(f.pay_request(f5.member(user=subject.user)))
        with CaptureQueriesContext(
            connection,
        ) as seen:
            rows = pay.list_pay_requests(officer.caller)
        counts.append((len(seen), len(rows)))
    assert counts[0][0] == counts[1][0] and counts[0][1] < counts[1][1], counts


@tx
@pytest.mark.usefixtures("http")
def test_a_deputy_whose_role_is_revoked_meanwhile_is_refused() -> None:
    officer, subject, deputy = (
        holder(r) for r in ("hr_officer", "production_manager", OF["production_manager"])
    )
    owner = holder("owner_admin")
    req = _submitted(officer, f5.member(user=subject.user))
    ra = RoleAssignment.objects.get(user=deputy.user, role__code=OF["production_manager"])

    def late() -> Any:
        return pay.decide_pay_request(
            deputy.caller, req.pk, decision="APPROVE", note="x", expected_version=req.row_version
        )

    got = _second_session_waits_for_first(
        late, lambda: roles.revoke_assignment(owner.caller, ra.pk, reason="synthetic")
    )
    assert isinstance(got, (AccessDenied, NotFound)), got
    assert PayChangeRequest.objects.get(pk=req.pk).stage == "PERFORMANCE_REVIEW"


def _submitted(officer: Who, member: WorkforceMember) -> PayChangeRequest:
    req = pay.create_pay_request(
        officer.caller, member_id=str(member.pk), proposed_salary_value="5", effective_from="2020-01-01",
        reason="synthetic",
    )  # fmt: skip
    return pay.submit_pay_request(officer.caller, req.pk, expected_version=req.row_version)


@tx
@pytest.mark.usefixtures("http")
def test_a_repetition_gives_the_stored_answer_only_while_he_is_the_deputy() -> None:
    officer, subject, deputy = (
        holder(r) for r in ("hr_officer", "production_manager", OF["production_manager"])
    )
    req = _submitted(officer, f5.member(user=subject.user))
    send: dict[str, Any] = {"key": uuid.uuid4(), "operation": "decidePayChangeRequest", "body": YES,
                            "target": req.pk, "expected_version": req.row_version}  # fmt: skip
    assert not commands.run(deputy.caller, **send).replayed
    assert commands.run(deputy.caller, **send).replayed
    w.narrow(deputy, to_unit=False)
    give_role(deputy.user, "production_manager", scope_kind="ORG_UNIT", scope_unit=org_unit())
    with pytest.raises((AccessDenied, NotFound)):
        commands.run(deputy.caller, **send)


# ------------------------------------------------------------------------------------------------ naming
@pytest.mark.django_db
@pytest.mark.parametrize("code", list(OF.values()))
def test_naming_a_deputy_needs_a_second_person_also_the_first_time(code: str) -> None:
    owner, target, third = person(), person(), person()
    give_role(owner, "owner_admin")
    ra = roles.grant_role(caller(owner), user_id=target.pk, role_code=code, reason="synthetic")
    assert ra.status == "PENDING_APPROVAL" and ra.approval_request_id is not None
    with pytest.raises(SelfApprovalForbidden, match="second person"):  # not DEC-055
        approvals.bootstrap_self_approve(caller(owner), ra.approval_request_id, reason="synthetic")
    with pytest.raises(IntegrityError, match="ck_approval_request_pay_deputy"), transaction.atomic():
        ApprovalRequest.objects.filter(pk=ra.approval_request_id).update(
            status="APPROVED", decided_by=owner, decision_note="synthetic", bootstrap_self_approval=True
        )
    give_role(third, "workflow_approver")
    approvals.approve(caller(third), ra.approval_request_id, note="synthetic")
    ra.refresh_from_db()
    assert ra.status == "ACTIVE"
    roles.revoke_assignment(caller(owner), ra.pk, reason="synthetic")
    actions = AuditEvent.objects.filter(resource_id=str(ra.pk)).order_by("chain_seq")
    assert [a.rsplit(".", 1)[1] for a in actions.values_list("action", flat=True)] == [
        "grant", "activate", "revoke",
    ]  # fmt: skip


@pytest.mark.django_db
def test_dec_055_is_as_before_for_another_role() -> None:
    owner = person()
    give_role(owner, "owner_admin")
    ra = roles.grant_role(caller(owner), user_id=person().pk, role_code="hr_manager", reason="synthetic")
    assert ra.approval_request_id is not None
    approvals.bootstrap_self_approve(caller(owner), ra.approval_request_id, reason="synthetic")
    ra.refresh_from_db()
    assert ra.status == "ACTIVE"


# ------------------------------------------------------------------------------------------------ database
@pytest.mark.django_db
@pytest.mark.parametrize("role", ["production_manager", "hr_manager"])
def test_the_database_refuses_a_deputy_for_anybody_else_and_the_person_himself(role: str) -> None:
    subject, deputy = holder(role), holder(OF[role])
    stage = {"production_manager": "PERFORMANCE_REVIEW", "hr_manager": "HR_REVIEW"}[role]
    about_him, about_other = f.pay_request(f5.member(user=subject.user)), f.pay_request(f5.member())
    own = f.pay_request(f5.member(user=deputy.user))
    for req in (about_him, about_other, own):
        f.submit_pay(req)
        if role == "hr_manager":
            f.pay_decision(req, "PERFORMANCE_REVIEW")
    for req, rule in ((about_other, "deputy"), (own, "not_subject")):
        with pytest.raises(IntegrityError, match=f"ck_hr_pay_change_decision_{rule}"), transaction.atomic():
            f.pay_decision(req, stage, deputy.user)
    f.pay_decision(about_him, stage, deputy.user)
    f.pay_decision(about_other, stage, subject.user)


@pytest.mark.django_db
def test_only_a_live_role_in_the_whole_factory_counts() -> None:
    def holders() -> set[uuid.UUID]:
        with connection.cursor() as cur:
            cur.execute("SELECT phase10_holders_of('hr.payroll_performance.decide')")
            return {pk for (pk,) in cur.fetchall()}

    one, unit = holder("production_manager"), holder("production_manager")
    w.narrow(unit)
    assert holders() == {one.pk}
    User.objects.filter(pk=one.pk).update(status="DISABLED")
    assert holders() == {one.pk}  # an account that is switched off: still the person of his own request
    w.narrow(one, to_unit=False)
    assert holders() == set()


# ------------------------------------------------------------------------------------------------ migration
@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1010_goes_down_and_up_and_not_while_somebody_was_named() -> None:
    drop_all_added_kind_counters()
    schema, catalogue, name = _snapshot(), _catalogue(), "1010_phase10_pay_deputies"
    before = ("platform_core", "1009_phase10_inactive_member_pay")
    try:
        _migrate(before)
        assert name not in _applied()
        codes = {r[0] for r in _catalogue()["roles"]}
        assert {r[0] for r in catalogue["roles"]} - codes == set(OF.values())
        assert {p[0] for p in catalogue["permissions"]} - {p[0] for p in _catalogue()["permissions"]} == set(
            pay.DEPUTY_PERMISSION.values()
        )
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
    deputy = holder(OF["owner_admin"])
    w.narrow(deputy, to_unit=False)  # also an ended one: it says why he could decide
    try:
        with pytest.raises(RuntimeError, match=r"PHASE10_DEPUTY_ROLLBACK_REFUSED: .*pay_deputy_owner"):
            _migrate(before)
        assert name in _applied()
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1013_goes_down_and_up_and_not_while_somebody_was_named() -> None:
    drop_all_added_kind_counters()
    schema, catalogue, name = _snapshot(), _catalogue(), "1013_phase10_hr_deputy"
    before = ("platform_core", "1012_phase10_pay_cancellation")
    code = OF["hr_manager"]

    def body(function: str) -> str:
        with connection.cursor() as cur:
            cur.execute("SELECT prosrc FROM pg_proc WHERE proname = %s", [function])
            ((src,),) = cur.fetchall()
            return str(src)

    changed = ("phase10_role_is_pay_deputy", "phase10_pay_decision_deputy")
    same = ("phase10_holders_of", "phase10_pay_deputy_bootstrap", "phase10_pay_cancellation_guard")
    up = {n: body(n) for n in (*changed, *same)}
    try:
        _migrate(before)
        assert name not in _applied()
        assert {r[0] for r in catalogue["roles"]} - {r[0] for r in _catalogue()["roles"]} == {code}
        gone = {p[0] for p in catalogue["permissions"]} - {p[0] for p in _catalogue()["permissions"]}
        assert gone == {"hr.payroll_hr.deputise"}
        m1010 = import_module("platform_core.migrations.1010_phase10_pay_deputies")
        for n in changed:  # byte for byte the functions of 1010
            assert body(n) != up[n] and f"AS $fn${body(n)}$fn$;" in m1010.FORWARD_SQL
        assert {n: body(n) for n in same} == {n: up[n] for n in same}
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
    w.narrow(holder(code), to_unit=False)  # also an ended one
    try:
        with pytest.raises(RuntimeError, match=rf"PHASE10_DEPUTY_ROLLBACK_REFUSED: assignments .*{code}"):
            _migrate(before)
        assert name in _applied() and _catalogue() == catalogue
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema


@tx
@pytest.mark.usefixtures("phase04_tx")
@pytest.mark.parametrize("action", sorted(pay.DEPUTY_PERMISSION.values()))
def test_going_back_names_another_role_with_the_right_of_a_deputy_before_a_deputy_right_is_undone(
    action: str,
) -> None:
    """REV-1526: a draft of the role page. 1010 would stop with a bare foreign key error, too late."""
    drop_all_added_kind_counters()
    draft = Role.objects.create(code="synthetic_draft", name_fa="synthetic", kind="BUSINESS", status="DRAFT")
    RolePermission.objects.create(role=draft, permission_id=action, grant_mode="SCOPE", max_sensitivity="")
    applied, schema, catalogue = _applied(), _snapshot(), _catalogue()
    try:
        with pytest.raises(
            RuntimeError, match=r"PHASE10_DEPUTY_ROLLBACK_REFUSED: the right .*synthetic_draft$"
        ):
            _migrate(("platform_core", "1009_phase10_inactive_member_pay"))
        assert applied - _applied() == {"1014_phase10_group_time"} and _catalogue() == catalogue
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema
    RolePermission.objects.filter(role=draft).delete()
    try:
        _migrate(("platform_core", "1009_phase10_inactive_member_pay"))
        assert Role.objects.filter(code="synthetic_draft").exists()
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema
