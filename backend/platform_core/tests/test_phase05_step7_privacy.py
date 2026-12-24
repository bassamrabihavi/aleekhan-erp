"""PHASE_05 / 05.7 privacy and permission tests (gaps left by the 05.3 engine tests and the 05.4 HTTP grid).
Real session authentication, real PostgreSQL, synthetic users and data only (R-38, DEC-060, DEC-086 (a)).

1. The matrix is the seed: on the migrated database (non-transactional), the grants of every PHASE_05 action
   for every seeded role equal the frozen constant ``0049.GRANTS`` (DEC-084 (a) APPROVED); MFA / BA / SoD
   flags equal ``0049.PERMISSIONS``. Threat rows of docs/security/PHASE_05_SECURITY_CHECKLIST.md pinned here:
   the planning officer approves nothing (it applies an approved run only); a run approval and a schedule
   apply are both needed (two rights, two people by the engine: ``APPROVER_IS_SCENARIO_CREATOR``);
   ``owner_admin`` holds no apply, no estimate approval and no absence right (admin != business approval,
   DEC-003); roster / absence reads exclude ``management_viewer`` and ``maintenance_officer``; the technical /
   audit roles and ``employee`` hold no PHASE_05 permission.
2. Route parity + HTTP allow / deny for the roles the 05.4 grid (``test_api_phase05_contract``, 9 roles) does
   not walk: every implemented PHASE_05 operation (101), 403 ``ACCESS_DENIED`` without the grant, never
   401 / 403 / 5xx with it; responses validated against the contract. Together with 05.4: every seeded role
   x every operation, and every routed PHASE_05 path is a contract operation (no unlisted route).
3. Fresh MFA over HTTP: every MFA-flagged PHASE_05 operation answers 401 ``MFA_REQUIRED`` to every holder role
   whose session has no fresh MFA verification.
4. REV-0538 (least privilege): ``getAvailableCapacity`` lists per-person daily minutes only for the lines on
   which the caller also holds ``resource.workforce.read``; ``management_viewer`` / ``maintenance_officer``
   get the line and machine totals, no ``persons`` entry and a WARNING ``PERSONS_NOT_VISIBLE``; a LINE-scoped
   line supervisor sees the persons of its own line only.
5. Roster minimisation (DEC-086 (a), INV-05-14): no HR / contact / salary column in the roster tables, no
   reason column on an absence, no such property in any PHASE_05 response schema; no export operation.
"""

from __future__ import annotations

import re
from importlib import import_module
from typing import Any

import pytest

from platform_core.devtools import phase01_factories as f1
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase02_engine import holder
from platform_core.identity.models import Permission, RolePermission
from platform_core.workforce.models import ShiftAssignment

from . import openapi_contract as oc
from . import phase05_world as w5
from .authz_urls import production_routes
from .phase01_api import code, get, session_client, with_roles
from .test_api_phase05_contract import (
    ALL_OPS,
    GRID_ROLES,
    KEPT_PLANNED,
    _probe,
    _template,
    all_phase05_operations,
)
from .test_phase04_step7_privacy import _properties

_SEED = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
_V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
_V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
_V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")

ROLES: tuple[str, ...] = tuple(sorted({*_SEED.ROLES, *_V20.ROLES, *_V30.ROLES, *_V40.ROLES, *_V50.ROLES}))
ACTIONS = frozenset(_V50.PERMISSIONS)
MFA_ACTIONS = frozenset(a for a, (_d, mfa, _ba, _sod) in _V50.PERMISSIONS.items() if mfa)
MATRIX: dict[str, frozenset[str]] = {
    r: frozenset(a for a, codes in _V50.GRANTS.items() if r in codes) for r in ROLES
}
GAP_ROLES: tuple[str, ...] = tuple(r for r in ROLES if r not in GRID_ROLES)
PERSON_FIELD = re.compile(
    r"(^|_)(salary|wage|phone|mobile|email|national|address|birth|contract|personnel|performance|"
    r"absence_reason|gender|religion|health)(_|$)",
    re.IGNORECASE,
)


# ------------------------------------------------------------------------------- 1. matrix == the seed
def test_scope_every_role_and_every_phase05_operation() -> None:
    assert len(ROLES) == 25, ROLES
    assert set(GRID_ROLES) <= set(ROLES) and len(GAP_ROLES) == 16, GAP_ROLES
    assert {op["x-aleekhan-permission"] for _p, _m, op in ALL_OPS} == ACTIONS
    assert len(ALL_OPS) == len(all_phase05_operations()) - len(KEPT_PLANNED) == 101


@pytest.mark.django_db
def test_migrated_phase05_grants_and_flags_equal_the_seed_constant() -> None:
    rows = RolePermission.objects.filter(permission__action__in=ACTIONS).values_list(
        "role__code", "permission__action"
    )
    db: dict[str, set[str]] = {r: set() for r in ROLES}
    for role, action in rows:
        db[role].add(action)
    assert {r: frozenset(a) for r, a in db.items()} == MATRIX
    flags = {
        p.action: (p.mfa_step_up, p.business_approval, p.maker_checker)
        for p in Permission.objects.filter(action__in=ACTIONS)
    }
    assert flags == {a: (mfa, ba, sod) for a, (_d, mfa, ba, sod) in _V50.PERMISSIONS.items()}
    holders = {a: {r for r, held in MATRIX.items() if a in held} for a in ACTIONS}
    # the planner never approves; apply needs an approved run (two rights; the engine refuses the creator)
    assert not {a for a in MATRIX["planning_officer"] if a.endswith(".approve")}
    assert holders["planning.schedule.apply"] == {"planning_officer", "planning_manager"}
    assert holders["planning.scenario.approve"] == {"owner_admin", "planning_manager"}
    assert holders["planning.scenario.manage"] & holders["planning.scenario.approve"] == {"planning_manager"}
    # admin rights != business approval (DEC-003): no apply, no estimate, no absence
    owner = MATRIX["owner_admin"]
    for action in (
        "planning.schedule.apply",
        "planning.estimate.approve",
        "planning.scenario.manage",
        "resource.absence.read",
        "resource.absence.manage",
        "resource.workforce.manage",
    ):
        assert action not in owner, action
    # roster / absence data only for the roles that plan or supervise people
    for action in ("resource.workforce.read", "resource.absence.read"):
        assert not holders[action] & {"management_viewer", "maintenance_officer", "commercial_manager"}, (
            action
        )
    assert all(a.endswith(".read") for a in MATRIX["management_viewer"]), MATRIX["management_viewer"]
    for role in ("it_ops", "security_auditor", "employee"):
        assert MATRIX[role] == frozenset(), role
    # every approval carries MFA + business approval + maker-checker; apply carries MFA only
    for a, (_d, mfa, ba, sod) in _V50.PERMISSIONS.items():
        if a.endswith(".approve"):
            assert (mfa, ba, sod) == (True, True, True), a
    assert _V50.PERMISSIONS["planning.schedule.apply"][1:] == (True, False, False)


# ------------------------------------------------------------ 2. route parity + the roles 05.4 does not walk
def test_every_routed_phase05_path_and_method_is_an_implemented_contract_operation() -> None:
    """Reverse of the 05.4 parity test (contract -> route): no PHASE_05 route or HTTP method exists that the
    contract does not list (an unlisted endpoint would skip the grid, the MFA and the schema checks)."""
    contract = {(p, m) for p, m, _op in ALL_OPS}
    routed: set[tuple[str, str]] = set()
    for route, view in production_routes():
        path = _template(route).removeprefix("api/v1")
        if not path.startswith(("/planning/", "/resources/", "/maintenance/")):
            continue
        if path in oc.work_ahead_paths("07"):  # PHASE_07 (07.4) has its own contract and its own parity test
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            if hasattr(view, method):
                routed.add((path, method))
    assert len(routed) == len(contract) == 101
    assert routed == contract, (sorted(routed - contract), sorted(contract - routed))


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GAP_ROLES)
def test_every_other_role_gets_exactly_the_phase05_operations_the_matrix_grants(role: str) -> None:
    c = session_client(with_roles(role))
    held = MATRIX[role]
    allowed = refused = 0
    for path, method, op in ALL_OPS:
        r = _probe(c, path, method)
        assert r.status_code < 500, (role, op["operationId"], r.content[:300])
        oc.validate_response(path, method, r)
        if op["x-aleekhan-permission"] in held:
            assert r.status_code not in (401, 403), (role, op["operationId"], r.status_code)
            allowed += 1
        else:
            assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (
                role,
                op["operationId"],
                r.status_code,
            )
            refused += 1
    assert allowed + refused == len(ALL_OPS)
    assert (allowed > 0) is bool(held), role


# ------------------------------------------------------------------------------- 3. fresh MFA over HTTP
MFA_CASES = [
    (path, method, op, role)
    for path, method, op in ALL_OPS
    if op["x-aleekhan-permission"] in MFA_ACTIONS
    for role in ROLES
    if op["x-aleekhan-permission"] in MATRIX[role]
]
MFA_HOLDERS = sorted({h for *_x, h in MFA_CASES})


def test_every_mfa_operation_has_holders_and_the_contract_flag() -> None:
    assert MFA_HOLDERS == ["owner_admin", "planning_manager", "planning_officer", "production_manager"]
    ops = {op["operationId"] for _p, _m, op, _h in MFA_CASES}
    assert ops == {op["operationId"] for _p, _m, op in ALL_OPS if op["x-aleekhan-permission"] in MFA_ACTIONS}
    for _p, _m, op, _h in MFA_CASES:
        assert op.get("x-aleekhan-mfa-step-up") is True, op["operationId"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("holder_role", MFA_HOLDERS)
def test_mfa_operations_need_a_fresh_step_up_over_http(holder_role: str) -> None:
    stale = session_client(with_roles(holder_role), mfa=False)
    checked = 0
    for path, method, op, h in MFA_CASES:
        if h != holder_role:
            continue
        r = _probe(stale, path, method)
        assert r.status_code == 401 and code(r) == "MFA_REQUIRED", (
            holder_role,
            op["operationId"],
            r.status_code,
        )
        oc.validate_response(path, method, r)
        checked += 1
    assert checked > 0


# ---------------------------------------------------- 4. REV-0538: per-person capacity, least privilege
CAPACITY = "/planning/capacity/available"
CAPACITY_HOLDERS = sorted(r for r in ROLES if "planning.capacity.read" in MATRIX[r])


def _two_lines() -> tuple[Any, Any, Any, Any, Any]:
    """Two lines with an APPROVED synthetic calendar (08:00-12:00 local) and one roster entry each; line 1
    belongs to its own org unit (the line supervisor's scope)."""
    maker, approver = holder("production_manager").user, holder("production_manager").user
    unit = f1.org_unit()
    out = []
    for org in (unit, f1.org_unit()):
        cal, _rev = w5.approved_calendar(maker, approver)
        line = f5.line(calendar=cal, org_unit=org)
        m = f5.member(home_line=line)
        ShiftAssignment.objects.create(
            member=m, line=line, calendar=cal, valid_from=w5.CAL_FROM, created_by=maker
        )
        out.append((line, m))
    (l1, m1), (l2, m2) = out
    return unit, l1, m1, l2, m2


def _capacity(c: Any) -> dict[str, Any]:
    r = get(c, CAPACITY, {"first_day": "2030-03-04", "last_day": "2030-03-05"})
    assert r.status_code == 200, (r.status_code, r.content[:300])
    oc.validate_response(CAPACITY, "get", r)
    body: dict[str, Any] = r.json()
    return body


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_per_person_capacity_only_with_the_roster_read_right() -> None:
    assert CAPACITY_HOLDERS == sorted(
        [
            "owner_admin",
            "management_viewer",
            "planning_officer",
            "planning_manager",
            "production_manager",
            "maintenance_officer",
            "line_supervisor",
        ]
    )
    unit, l1, m1, l2, m2 = _two_lines()
    mine = {str(l1.pk), str(l2.pk)}
    for role in CAPACITY_HOLDERS:
        if role == "line_supervisor":
            continue  # LINE scope below
        body = _capacity(session_client(with_roles(role)))
        lines = {x["line_id"] for x in body["lines"]} & mine
        persons = {x["member_id"] for x in body["persons"] if x["line_id"] in mine}
        hidden = [p for p in body["problems"] if p["code"] == "PERSONS_NOT_VISIBLE"]
        assert lines == mine, role  # line totals are capacity data, visible to every capacity reader
        if "resource.workforce.read" in MATRIX[role]:
            assert persons == {str(m1.pk), str(m2.pk)} and not hidden, role
            day = next(x for x in body["persons"] if x["member_id"] == str(m1.pk))["days"][0]
            assert day["minutes"] == "240", day  # synthetic 08:00-12:00 shift, Asia/Tehran
        else:
            assert role in ("management_viewer", "maintenance_officer"), role
            assert body["persons"] == [] and len(hidden) == 1, (role, body["persons"], body["problems"])
            assert hidden[0]["severity"] == "WARNING" and hidden[0]["ref_id"] is None
    # a LINE-scoped line supervisor: its line, and only its line's persons
    lsup = person()
    give_role(lsup, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
    body = _capacity(session_client(lsup))
    assert {x["line_id"] for x in body["lines"]} == {str(l1.pk)}
    assert {x["member_id"] for x in body["persons"]} == {str(m1.pk)}
    assert not [p for p in body["problems"] if p["code"] == "PERSONS_NOT_VISIBLE"]
    # a person entry carries ids and minutes only (no label, no absence reason)
    assert set(body["persons"][0]) == {"member_id", "line_id", "assignment_id", "days"}


# ----------------------------------------------------------------------- 5. roster minimisation, no export
@pytest.mark.django_db
def test_no_hr_contact_or_reason_column_in_the_roster_tables() -> None:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name IN ('workforce_member', 'workforce_planned_absence', "
            "'workforce_shift_assignment', 'workforce_skill_validity', 'maintenance_downtime', "
            "'planning_resource_transfer_member')"
        )
        cols = cur.fetchall()
    assert len({t for t, _c in cols}) == 6
    bad = [(t, c) for t, c in cols if PERSON_FIELD.search(c)]
    assert bad == []
    absence = {c for t, c in cols if t == "workforce_planned_absence"}
    assert not {c for c in absence if "reason" in c or "note" in c or "text" in c}, absence


def test_no_personal_property_and_no_export_in_phase05_responses() -> None:
    props: set[str] = set()
    for _path, _method, op in ALL_OPS:
        for resp in op.get("responses", {}).values():
            for media, content in resp.get("content", {}).items():
                assert "csv" not in media and "spreadsheet" not in media, (op["operationId"], media)
                props |= _properties(content.get("schema", {}), set())
    assert len(props) > 80
    assert not {p for p in props if PERSON_FIELD.search(p)}, sorted(
        p for p in props if PERSON_FIELD.search(p)
    )
    # the only person-facing text is the roster display label (may be a pseudonym, DEC-086 (a))
    assert "display_label" in props
    assert not {p for p in props if p in ("first_name", "last_name", "full_name", "national_id")}


def test_capacity_window_and_scenario_horizon_are_bounded() -> None:
    """Solver / read-model DoS bounds stay TECHNICAL DEFAULTS of 92 days (API window = snapshot horizon)."""
    from platform_core.api.phase05.common import MAX_WINDOW_DAYS
    from platform_core.planning.snapshot import MAX_HORIZON_DAYS, TECHNICAL_DEFAULT_RULE_SET

    assert MAX_WINDOW_DAYS == MAX_HORIZON_DAYS == 92
    assert TECHNICAL_DEFAULT_RULE_SET["max_time_limit_seconds"] == 300
    assert TECHNICAL_DEFAULT_RULE_SET["default_time_limit_seconds"] == 30
