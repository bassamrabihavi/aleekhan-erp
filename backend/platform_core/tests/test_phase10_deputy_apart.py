"""PHASE_10 / 10.3p (REV-1566): a deputy for pay holds none of the three approval stages. Otherwise he decides
one stage and blocks the other, in the very request he was named for. Refused where the second role is given,
in both orders, by the engine and the database. SYNTHETIC people and roles only."""

from __future__ import annotations

from datetime import timedelta
from itertools import product
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.errors import StateTransitionNotAllowed
from platform_core.hr import pay
from platform_core.identity import roles
from platform_core.identity.models import Role, RoleAssignment, RolePermission, User
from platform_core.models import AuditEvent
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase01_api import idem, post, session_client
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase05_db_races import phase05_race as phase05_race  # pytest fixture
from platform_core.workflow import approvals

tx = pytest.mark.django_db(transaction=True)
db = pytest.mark.django_db
STAGES = ("production_manager", "hr_manager", "owner_admin")
DEPUTIES = ("pay_deputy_production", "pay_deputy_hr", "pay_deputy_owner")
RULE = "ck_role_assignment_pay_deputy_holds_stage"
BEFORE = ("platform_core", "1014_phase10_group_time")
NAME = "1015_phase10_deputy_apart"


@pytest.fixture
def owner() -> User:
    who = person()
    give_role(who, "owner_admin")
    return who


def grant(by: User, to: User, role: str, **more: Any) -> RoleAssignment:
    return roles.grant_role(caller(by), user_id=to.pk, role_code=role, reason="synthetic", **more)


def refused(by: User, to: User, role: str, **more: Any) -> None:
    before = (RoleAssignment.objects.count(), AuditEvent.objects.count())
    with pytest.raises(StateTransitionNotAllowed) as e:
        grant(by, to, role, **more)
    assert [(x.field, x.code) for x in e.value.errors] == [("role_code", "PAY_DEPUTY_HOLDS_STAGE")]
    assert (RoleAssignment.objects.count(), AuditEvent.objects.count()) == before


def synthetic_role(*actions: str) -> str:
    code = f"syn_{'_'.join(a.split('.')[1] + a[-3:] for a in actions)}"
    role = Role.objects.create(code=code, name_fa="synthetic", kind="BUSINESS", status="DRAFT")
    for action in actions:
        RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
    Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="99.0")
    return code


# ------------------------------------------------------------------------------------------------- the rule
@db
@pytest.mark.parametrize(("stage", "deputy"), list(product(STAGES, DEPUTIES)))
def test_nobody_gets_both_in_either_order(owner: User, stage: str, deputy: str) -> None:
    for first, second in ((stage, deputy), (deputy, stage)):
        somebody = person()
        give_role(somebody, first)
        refused(owner, somebody, second)
        with pytest.raises(IntegrityError, match=RULE), transaction.atomic():  # past the engine
            give_role(somebody, second)
        grant(owner, somebody, "employee")  # any other role as before
        grant(owner, somebody, "hr_officer")


@db
def test_the_owner_does_not_name_himself(owner: User) -> None:
    refused(owner, owner, "pay_deputy_hr", allow_self=True)


@db
def test_an_assignment_that_waits_counts_and_one_that_ended_does_not(owner: User) -> None:
    somebody = person()
    waits = grant(owner, somebody, "pay_deputy_hr")
    assert waits.status == "PENDING_APPROVAL"
    refused(owner, somebody, "production_manager")
    assert waits.approval_request_id is not None
    third = person()
    give_role(third, "workflow_approver")
    approvals.approve(caller(third), waits.approval_request_id, note="synthetic")
    waits.refresh_from_db()
    assert waits.status == "ACTIVE"
    refused(owner, somebody, "production_manager")
    roles.revoke_assignment(caller(owner), waits.pk, reason="synthetic")
    grant(owner, somebody, "production_manager")
    refused(owner, somebody, "pay_deputy_hr")

    other = person()
    give_role(other, "hr_manager", valid_to=timezone.now() + timedelta(hours=1))
    refused(owner, other, "pay_deputy_owner")
    with connection.cursor() as cur:  # an hour later: the start and the end lie in the past
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute(
            "UPDATE platform_role_assignment SET valid_from = valid_from - interval '2 hours', "
            "valid_to = valid_to - interval '2 hours' WHERE user_id = %s",
            [other.pk],
        )
        cur.execute("SET LOCAL session_replication_role = origin")
    grant(owner, other, "pay_deputy_owner")
    # and the ended one does not come back behind the rule
    with pytest.raises(IntegrityError), transaction.atomic():
        RoleAssignment.objects.filter(user=other, role__code="hr_manager").update(valid_to=None)


@db
def test_a_role_for_one_unit_gives_no_stage_and_does_not_count(owner: User) -> None:
    unit = org_unit()
    somebody = person()
    grant(owner, somebody, "production_manager", scope_kind="ORG_UNIT", scope_unit_id=unit.pk)
    grant(owner, somebody, "pay_deputy_hr")
    other = person()
    give_role(other, "pay_deputy_hr")
    grant(owner, other, "production_manager", scope_kind="ORG_UNIT", scope_unit_id=unit.pk)
    refused(owner, other, "production_manager")


@db
def test_one_person_may_be_deputy_for_all_three(owner: User) -> None:
    somebody = person()
    for code in DEPUTIES:
        grant(owner, somebody, code)
    boss = person()
    for code in STAGES:  # two stages in one hand: as before
        grant(owner, boss, code)


@db
def test_the_rule_asks_for_the_right_and_not_for_the_name_of_the_role(owner: User) -> None:
    stage, deputy = synthetic_role("hr.payroll_hr.decide"), synthetic_role("hr.payroll_management.deputise")
    for first, second in (
        (stage, deputy),
        (deputy, stage),
        ("owner_admin", deputy),
        ("pay_deputy_hr", stage),
    ):
        somebody = person()
        give_role(somebody, first)
        refused(owner, somebody, second)
    both = synthetic_role("hr.payroll_hr.decide", "hr.payroll_performance.deputise")
    refused(owner, person(), both)  # one role with both rights


@db
def test_the_lists_of_the_rule_are_the_lists_of_the_engine() -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT prosrc FROM pg_proc WHERE proname = 'phase10_pay_deputy_clash'")
        ((src,),) = cur.fetchall()
    for action in (*pay.DEPUTY_PERMISSION.values(), *pay.STAGE_PERMISSION.values()):
        assert f"'{action}'" in src


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_the_role_page_gets_the_reason(settings: Any) -> None:
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")
    boss, somebody = person(), person()
    give_role(boss, "owner_admin")
    give_role(somebody, "hr_manager")
    c = session_client(boss)
    role = Role.objects.get(code="pay_deputy_owner")
    r = post(
        c,
        "/admin/role-assignments",
        {
            "reason": "synthetic",
            "user_id": str(somebody.pk),
            "role_id": str(role.pk),
            "scope": {"kind": "GLOBAL"},
        },
        **idem(),
    )
    body = r.json()
    assert (r.status_code, body["code"]) == (409, "STATE_TRANSITION_NOT_ALLOWED")
    assert [e["code"] for e in body["errors"]] == ["PAY_DEPUTY_HOLDS_STAGE"]


@tx
@pytest.mark.usefixtures("phase05_race")
@pytest.mark.parametrize("order", [("hr_manager", "pay_deputy_owner"), ("pay_deputy_owner", "hr_manager")])
def test_two_sessions_at_once_do_not_make_somebody_both(order: tuple[str, str]) -> None:
    somebody, by = person(), person()

    def assign(code: str) -> None:
        role = Role.objects.get(code=code)
        waits = roles.role_needs_second_approval(role.pk)
        RoleAssignment.objects.create(
            user=somebody, role=role, scope_kind="GLOBAL", granted_by=by,
            status="PENDING_APPROVAL" if waits else "ACTIVE",
            reason="synthetic",
        )  # fmt: skip

    result = _second_session_waits_for_first(lambda: assign(order[0]), lambda: assign(order[1]))
    assert isinstance(result, IntegrityError) and RULE in str(result)
    assert RoleAssignment.objects.filter(user=somebody).count() == 1


# ------------------------------------------------------------------------------------------------ migration
@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1015_goes_down_and_up_and_not_forward_while_somebody_is_both() -> None:
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()
    try:
        _migrate(BEFORE)
        assert NAME not in _applied() and _catalogue() == catalogue
        both = holder("owner_admin", "pay_deputy_hr")
        with pytest.raises(
            RuntimeError, match=r"PHASE10_DEPUTY_HOLDS_STAGE: .*owner_admin, pay_deputy_hr;"
        ) as e:
            _migrate(_leaf())
        assert both.user.username not in str(e.value) and str(both.pk) not in str(e.value)
        assert NAME not in _applied()
        w.narrow(both, to_unit=False)
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
