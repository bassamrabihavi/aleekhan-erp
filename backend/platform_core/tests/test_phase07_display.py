"""DEC-121 with its exception to DEC-052 (employer, 2026-12-24): the account of the hall screen. It is no
person, reads one board from the factory network and can do nothing else. Synthetic data only."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import F
from django.test import Client

from platform_core.authz.policy import Caller
from platform_core.devtools import phase01_factories as f1
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import (
    EXTERNAL_IP,
    INTERNAL_IP,
    PASSWORD,
    VPN_IP,
    network,
    with_role,
)
from platform_core.engine.errors import AccessDenied, AleekhanError, ValidationFailed
from platform_core.identity import roles, sessions, users
from platform_core.identity.models import (
    Permission,
    Role,
    RoleAssignment,
    RolePermission,
    Session,
    User,
)
from platform_core.models import AuditEvent
from platform_core.org import service as org
from platform_core.org.models import PositionAssignment
from platform_core.workflow import tasks
from platform_core.workforce import roster
from platform_core.workforce.models import WorkforceMember

from .authz_urls import production_routes
from .phase01_api import body, code, get, post, session_client
from .phase07_api import WHY, Hall
from .phase07_floor import Doubles, doubles
from .test_phase07_floor_services import CHAIN, open_shift
from .test_phase07_guards import LINE

__all__ = ["doubles"]
assert LINE  # the route of CHAIN stands on it
pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
BOARD = "/production/public-board"
NEW_PW = "Synthetic-Hall-Screen-42!"
OPEN_TO_IT = {  # every operation the account reaches, and why the browser needs it
    ("production/public-board", "get"),
    ("auth/session", "get"),
    ("me", "get"),
    ("me/permissions", "get"),
    ("auth/logout", "post"),
    ("auth/password/change", "post"),
}


@pytest.fixture(autouse=True)
def _matrix(api_db: None, settings: Any) -> None:
    network(settings)
    f7.ensure_phase07_catalogue()


def the_owner() -> Caller:
    return with_role("owner_admin")[1]


def screen(owner: Caller, name: str = "syn.hall.1", **over: Any) -> User:
    given = {"display_name": "نمایشگر ساختگی", "account_kind": "DISPLAY", "reason": WHY, **over}
    return users.create_user(owner, username=name, initial_password=PASSWORD, **given)


def grant(owner: Caller, who: User, role: str = "hall_display", **over: Any) -> RoleAssignment:
    given = {"scope_kind": "GLOBAL", "reason": WHY, **over}
    return roles.grant_role(owner, user_id=who.pk, role_code=role, **given)


def at_work(owner: Caller, **over: Any) -> User:
    """The screen as it stands in the hall: role given, one-time password replaced."""
    who = screen(owner, **over)
    grant(owner, who)
    who.credential.__class__.objects.filter(user=who).update(
        must_change=False, is_one_time=False, one_time_expires_at=None
    )
    User.objects.filter(pk=who.pk).update(status="ACTIVE")
    who.refresh_from_db()
    return who


def test_the_owner_makes_it_and_it_opens_its_board(doubles: Doubles) -> None:
    """The whole way of the employer: account, role, first sign-in with a new password, the board."""
    h, owner = Hall(CHAIN).running(6), the_owner()
    open_shift(h.p)
    who = screen(owner, network_policy="ANY_WITH_MFA_OUTSIDE")
    assert (who.account_kind, who.network_policy, who.status) == ("DISPLAY", "INTERNAL_ONLY", "CREATED")
    given = grant(owner, who)
    assert given.status == "ACTIVE"
    for resource in (str(who.pk), str(given.pk)):  # both steps are in the audit, with the owner
        assert AuditEvent.objects.filter(resource_id=resource, actor_id=str(owner.user_id)).exists()

    c = Client(REMOTE_ADDR=INTERNAL_IP)
    login = {"username": who.username, "password": PASSWORD}
    assert post(c, "/auth/login", login).status_code == 200
    r = get(c, BOARD)
    assert (r.status_code, code(r)) == (403, "PASSWORD_CHANGE_REQUIRED")  # the first password is for once
    r = post(c, "/auth/password/change", {"current_password": PASSWORD, "new_password": NEW_PW})
    assert r.status_code in (200, 204), r.content
    c = Client(REMOTE_ADDR=INTERNAL_IP)
    assert post(c, "/auth/login", {**login, "password": NEW_PW}).status_code == 200
    r = get(c, BOARD)
    assert r.status_code == 200 and h.line.code in {x["line_code"] for x in body(r)["lines"]}
    me = body(get(c, "/me"))
    assert me["user"]["account_kind"] == "DISPLAY" and me["positions"] == []
    mine = body(get(c, "/me/permissions"))
    assert set(re.findall(r"[a-z_]+\.[a-z_]+\.[a-z_]+", str(mine))) == {"production.public_board.read"}
    assert post(c, "/auth/logout").status_code in (200, 204)
    assert get(c, BOARD).status_code == 401


def test_every_other_operation_is_closed_also_with_more_rights() -> None:
    """The account is refused by its kind, before any permission is asked: nothing here is granted to it, and
    nothing would help. A new view is closed until somebody opens it on purpose."""
    c = session_client(at_work(the_owner()))
    seen, reached = 0, set()
    for route, view in production_routes():
        if view is None or not route.startswith("api/v1/"):
            continue
        path = re.sub(r"<uuid:[^>]+>", str(uuid.uuid4()), route)
        path = re.sub(r"<[^>]+>", "x", re.sub(r"<int:[^>]+>", "1", path))
        for method in ("get", "post", "put", "patch", "delete"):
            if not hasattr(view, method):
                continue
            name = route.removeprefix("api/v1/")
            if (name, method) in OPEN_TO_IT:
                reached.add((name, method))
                continue
            if name.startswith(("auth/login", "health", "version", "schema", "access-gate")):
                continue  # before any session: the same for everybody
            cache.clear()  # the rate limit is not the point here
            r = getattr(c, method)(f"/{path}", content_type="application/json")
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (method, route, r.status_code)
            seen += 1
    assert reached == OPEN_TO_IT and seen > 400


def test_only_from_the_network_of_the_factory(doubles: Doubles) -> None:
    owner = the_owner()
    who = at_work(owner)
    login = {"username": who.username, "password": PASSWORD}
    for ip in (EXTERNAL_IP, VPN_IP):
        r = post(Client(REMOTE_ADDR=ip), "/auth/login", login)
        assert (r.status_code, code(r)) == (403, "NETWORK_POLICY_DENIED")
        r = get(session_client(who, ip=ip), BOARD)  # a session taken out of the hall
        assert (r.status_code, code(r)) == (403, "NETWORK_POLICY_DENIED")
        # also with a fresh second factor, which lets a person work from outside
        r = get(session_client(who, mfa=True, ip=ip), "/me")
        assert (r.status_code, code(r)) == (403, "NETWORK_POLICY_DENIED")
    with pytest.raises(ValidationFailed) as e:
        users.update_user(
            owner,
            who.pk,
            network_policy="ANY_WITH_MFA_OUTSIDE",
            reason=WHY,
        )
    assert e.value.errors[0].code == "DISPLAY_INTERNAL_ONLY"
    assert get(session_client(who), BOARD).status_code == 200


def test_switched_off_at_once(doubles: Doubles) -> None:
    owner = the_owner()
    who = at_work(owner)
    c = session_client(who)
    assert get(c, BOARD).status_code == 200
    users.disable_user(owner, who.pk, reason=WHY)
    assert get(c, BOARD).status_code == 401
    assert not Session.objects.filter(user=who, state__in=("ACTIVE", "MFA_PENDING")).exists()
    r = post(Client(REMOTE_ADDR=INTERNAL_IP), "/auth/login", {"username": who.username, "password": PASSWORD})
    assert r.status_code == 401
    users.enable_user(owner, who.pk, reason=WHY)
    c = session_client(who)
    given = RoleAssignment.objects.get(user=who)
    roles.revoke_assignment(owner, given.pk, reason=WHY)  # the other way: the role is taken
    assert get(c, BOARD).status_code == 403


def test_the_session_limits_are_those_of_everybody() -> None:
    owner = the_owner()
    who, someone = at_work(owner), f1.user()
    assert sessions.Timeouts.for_user(who) == sessions.Timeouts.for_user(someone)
    c = session_client(who)
    begun = F("created_at") + dt.timedelta(microseconds=1)
    Session.objects.filter(user=who).update(absolute_expires_at=begun, idle_expires_at=begun)
    assert get(c, BOARD).status_code == 401  # after 12 hours somebody signs it in again


def test_one_role_and_only_for_the_screen() -> None:
    owner = the_owner()
    who, person = screen(owner), with_role("line_supervisor")[0]
    for user_, role in ((who, "line_supervisor"), (who, "owner_admin"), (person, "hall_display")):
        with pytest.raises(ValidationFailed) as e:
            grant(owner, user_, role)
        assert e.value.errors[0].code == "ROLE_NOT_FOR_ACCOUNT_KIND"
    with pytest.raises(AccessDenied):  # only who gives rights to people gives this one
        grant(with_role("it_ops")[1], who)
    with pytest.raises(AccessDenied):
        screen(with_role("production_manager")[1], "syn.hall.2")


def assignment(who: User, role: str) -> RoleAssignment:
    return RoleAssignment.objects.create(
        user=who,
        role=Role.objects.get(code=role),
        scope_kind="GLOBAL",
        status="ACTIVE",
        granted_by=f1.user(),
        reason=WHY,
    )


def test_the_database_holds_the_same_without_a_service() -> None:
    owner = the_owner()
    who, person = screen(owner), f1.user()
    unit = f1.org_unit()
    place = f1.position(unit, primary_capacity=2)
    f1.position_assignment(place, person)
    member = WorkforceMember.objects.create(display_label="ساختگی", user=person, created_by=person)
    draft = Role.objects.create(code="syn_display_x", name_fa="ساختگی", kind="TECHNICAL", status="DRAFT")
    other = Permission.objects.get(action="production.batch.read")

    def more_rights() -> None:
        with connection.cursor() as cur:  # as a careless migration would do it
            cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        RolePermission.objects.create(
            role=Role.objects.get(code="hall_display"), permission=other, grant_mode="SCOPE"
        )

    RolePermission.objects.create(role=draft, permission=other, grant_mode="SCOPE")  # any other role may
    for rule, act in (
        ("ck_user_display_fixed", lambda: User.objects.filter(pk=who.pk).update(account_kind="PERSON")),
        ("ck_user_display_fixed", lambda: User.objects.filter(pk=person.pk).update(account_kind="DISPLAY")),
        (
            "ck_user_display_internal_only",
            lambda: User.objects.filter(pk=who.pk).update(network_policy="ANY_WITH_MFA_OUTSIDE"),
        ),
        ("ck_role_assignment_display", lambda: assignment(who, "line_supervisor")),
        ("ck_role_assignment_display", lambda: assignment(person, "hall_display")),
        ("ck_role_permission_display", more_rights),
        ("ck_position_assignment_person", lambda: f1.position_assignment(place, who)),
        (
            "ck_workforce_member_person",
            lambda: WorkforceMember.objects.create(display_label="ساختگی ۲", user=who, created_by=person),
        ),
        (
            "ck_workforce_member_person",
            lambda: WorkforceMember.objects.filter(pk=member.pk).update(user=who),
        ),
    ):
        with pytest.raises(Exception, match=rule), transaction.atomic():
            act()


def test_it_is_nobody_in_the_factory() -> None:
    owner = the_owner()
    who, unit = screen(owner), f1.org_unit()
    place = f1.position(unit)
    planner = with_role("planning_manager")[1]
    for act in (
        lambda: org.assign_position(owner, position_id=place.pk, user_id=who.pk, kind="PRIMARY", reason=WHY),
        lambda: tasks.create_task(owner, subject="ساختگی", assignee_kind="USER", assignee_user_id=who.pk),
        lambda: roster.create_member(planner, display_label="ساختگی", user_id=who.pk),
    ):
        with pytest.raises(AleekhanError) as e:
            act()
        assert "hall screen" in str(e.value) or "PERSON" in str(e.value.errors)
    assert not WorkforceMember.objects.filter(user=who).exists()
    assert not PositionAssignment.objects.filter(user=who).exists()


def test_the_network_check_is_the_existing_one() -> None:
    who = at_work(the_owner())
    assert sessions.operator_zone_refused(who, "EXTERNAL") and not sessions.operator_zone_refused(
        who, "INTERNAL"
    )
    who.network_policy = "ANY_WITH_MFA_OUTSIDE"  # whatever a row might say
    assert sessions.operator_zone_refused(who, "EXTERNAL")
