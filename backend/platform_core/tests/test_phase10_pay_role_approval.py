"""P10-D17 (a), migration 1008: whoever gets a role that reads individual pay waits for a second person. The
rule asks for the permission, not for the name of the role. Synthetic people and values only."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, OperationalError, connection, transaction

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import assignment, user
from platform_core.engine.errors import AccessDenied, SelfApprovalForbidden
from platform_core.hr import pay
from platform_core.identity import roles
from platform_core.identity.models import Role, RoleAssignment, RolePermission
from platform_core.models import AuditEvent
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.workflow import approvals

M = import_module("platform_core.migrations.1008_phase10_pay_role_approval")
BEFORE = ("platform_core", "1007_phase10_owner_review")
NAME = "1008_phase10_pay_role_approval"
tx = pytest.mark.django_db(transaction=True)


def new_role(*actions: str, status: str = "ACTIVE") -> Role:
    role = Role.objects.create(
        code=f"syn_{secrets.token_hex(4)}", name_fa="ساختگی", kind="BUSINESS", status="DRAFT"
    )
    for action in actions:
        RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
    Role.objects.filter(pk=role.pk).update(status=status, matrix_version="99.0")
    return role


@contextmanager
def as_a_matrix_migration() -> Iterator[None]:
    """TEST-ONLY: what 0054 to 1007 do to change the grants of an ACTIVE role."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        yield
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")


def add(role: Role, action: str = pay.PAY_READ) -> None:
    RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")


@pytest.mark.django_db
def test_the_permission_decides_and_not_the_name_of_the_role() -> None:
    assert M.PAY_READS == (pay.PAY_READ,)
    waits = {r.code for r in Role.objects.all() if roles.role_needs_second_approval(r.pk)}
    readers = set(Role.objects.filter(grants__permission=pay.PAY_READ).values_list("code", flat=True))
    decide = set(
        Role.objects.filter(grants__permission__business_approval=True).values_list("code", flat=True)
    )
    assert readers == {"owner_admin", "hr_officer", "hr_manager"} and waits == readers | decide
    assert readers - decide == {"hr_officer"} and not waits & {"employee", "cost_officer"}
    assert roles.role_needs_second_approval(new_role("hr.skill.read", pay.PAY_READ).pk)
    assert not roles.role_needs_second_approval(new_role("hr.skill.read", "hr.payroll_request.read").pk)


@pytest.mark.django_db
@pytest.mark.parametrize("named", [True, False])
def test_the_role_opens_pay_only_after_a_third_person_approved(named: bool) -> None:
    owner, target, third = person(), person(), person()
    give_role(owner, "owner_admin")
    code = "hr_officer" if named else new_role(pay.PAY_READ).code
    member = f5.member()

    def reads() -> None:
        pay.get_member_pay(caller(target), member.pk, purpose="synthetic")

    ra = roles.grant_role(caller(owner), user_id=target.pk, role_code=code, reason="synthetic")
    assert (ra.status, ra.requires_second_approval) == ("PENDING_APPROVAL", True)
    assert ra.approval_request_id is not None
    with pytest.raises(AccessDenied):
        reads()
    for who in (owner, target):  # grantor and grantee, also with the right to decide
        give_role(who, "workflow_approver")
        with pytest.raises(SelfApprovalForbidden):
            approvals.approve(caller(who), ra.approval_request_id)
    with pytest.raises(SelfApprovalForbidden):  # DEC-055, first holder: for business approvals only
        approvals.bootstrap_self_approve(caller(owner), ra.approval_request_id, reason="synthetic")
    give_role(third, "workflow_approver")
    approvals.approve(caller(third), ra.approval_request_id, note="synthetic")
    ra.refresh_from_db()
    assert ra.status == "ACTIVE"
    reads()
    done = (
        AuditEvent.objects.filter(resource_id=str(ra.pk))
        .order_by("chain_seq")
        .values_list("action", flat=True)
    )
    assert list(done) == ["platform.identity.assignment.grant", "platform.identity.assignment.activate"]


@pytest.mark.django_db
def test_a_refusal_ends_the_assignment() -> None:
    owner, third = person(), person()
    give_role(owner, "owner_admin")
    give_role(third, "workflow_approver")
    ra = roles.grant_role(caller(owner), user_id=person().pk, role_code="hr_officer", reason="synthetic")
    assert ra.approval_request_id is not None
    approvals.reject(caller(third), ra.approval_request_id, note="synthetic")
    ra.refresh_from_db()
    assert ra.status == "REVOKED"


@pytest.mark.django_db
def test_the_database_refuses_the_short_way() -> None:
    by = user()
    with pytest.raises(IntegrityError, match="ck_role_assignment_second_approval"), transaction.atomic():
        assignment(user(), "hr_officer", by)
    ra = assignment(user(), "hr_officer", by, status="PENDING_APPROVAL", requires_second_approval=False)
    ra.refresh_from_db()
    assert ra.requires_second_approval
    with pytest.raises(IntegrityError, match="ck_role_assignment_second_approval"), transaction.atomic():
        RoleAssignment.objects.filter(pk=ra.pk).update(status="ACTIVE", requires_second_approval=False)


@pytest.mark.django_db
@pytest.mark.parametrize("held", ["employee", "workflow_approver"])
@pytest.mark.parametrize("waiting", [False, True])
def test_a_role_that_somebody_has_does_not_get_the_pay_permission(held: str, waiting: bool) -> None:
    """Also when its holders were approved: for another role, one that did not read pay."""
    role = Role.objects.get(code=held)
    if waiting:
        ra = assignment(user(), held, user(), status="PENDING_APPROVAL")
    else:
        ra = give_role(person(), held)
    with pytest.raises(IntegrityError, match="ck_role_permission_pay_read_held"), as_a_matrix_migration():
        add(role)
    with as_a_matrix_migration():
        add(role, "hr.skill.read")  # any other permission: as before
        row = RolePermission.objects.filter(role=role, permission_id="hr.skill.read")
    with pytest.raises(IntegrityError, match="ck_role_permission_pay_read_held"), as_a_matrix_migration():
        row.update(permission_id=pay.PAY_READ)

    by = person()
    give_role(by, "owner_admin")
    roles.revoke_assignment(caller(by), ra.pk, reason="synthetic")
    with as_a_matrix_migration():
        add(role)
    again = roles.grant_role(caller(by), user_id=person().pk, role_code=held, reason="synthetic")
    assert again.status == "PENDING_APPROVAL"


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_an_assignment_in_progress_blocks_the_grant() -> None:
    """The permission waits for the open transaction of an assignment, so neither misses the other."""
    role, seen = new_role(), []

    def grant() -> None:
        try:
            with as_a_matrix_migration(), connection.cursor() as cur:
                cur.execute("SET LOCAL lock_timeout = '500ms'")
                add(role)
        except OperationalError as exc:
            seen.append(str(exc))
        finally:
            connection.close()

    with transaction.atomic():
        assignment(user(), role.code, user())
        t = threading.Thread(target=grant)
        t.start()
        t.join()
    assert len(seen) == 1 and "lock timeout" in seen[0]


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_down_and_up_and_refused_while_somebody_got_the_role_without_approval() -> None:
    drop_all_added_kind_counters()
    schema = _snapshot()
    by = user()
    bootstrap = assignment(
        user(), "owner_admin", None
    )  # the first owner, from the console: nobody could approve
    waiting = assignment(user(), "hr_officer", by, status="PENDING_APPROVAL")
    approved = give_role(person(), "hr_officer")

    def state(ra: RoleAssignment) -> tuple[Any, ...]:
        ra.refresh_from_db()
        return ra.status, ra.requires_second_approval

    kept = [state(x) for x in (bootstrap, waiting, approved)]
    assert kept == [("ACTIVE", False), ("PENDING_APPROVAL", True), ("ACTIVE", True)]
    try:
        _migrate(BEFORE)
        assert NAME not in _applied() and _snapshot() != schema
        assert [state(x) for x in (bootstrap, waiting, approved)] == kept
        short = assignment(user(), "hr_officer", by)  # the old rule: active at once
        assert state(short) == ("ACTIVE", False)
        with pytest.raises(RuntimeError, match=r"PHASE10_PAY_ROLE_NOT_APPROVED: .*: hr_officer\."):
            _migrate(_leaf())
        assert NAME not in _applied() and state(short) == ("ACTIVE", False)
        assert short.user.username not in M.UNAPPROVED
        RoleAssignment.objects.filter(pk=short.pk).update(
            status="REVOKED", revoked_at=short.created_at, revoked_by=by, revoke_reason="synthetic"
        )
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema and [state(x) for x in (bootstrap, waiting, approved)] == kept
