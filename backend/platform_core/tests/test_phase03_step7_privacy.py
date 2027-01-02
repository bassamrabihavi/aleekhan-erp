"""PHASE_03 / 03.7 privacy and permission tests, driven by the SEEDED permission matrix v3.2 and the OpenAPI
contract (0.10.0-draft). Real session authentication, real PostgreSQL, synthetic users and data only (R-38,
DEC-060). Same shape as the PHASE_02 test (``test_phase02_step7_privacy``).

1. The matrix is the seed: on the migrated database (non-transactional test), the grants of every PHASE_03
   action (``engineering.*`` / ``supply.*`` / ``toolroom.*`` / ``commercial.cliche_artwork.approve``), for
   every seeded role, equal the frozen migration constants 0033 (v3.0, DEC-062) + 0038 (v3.2, DEC-073 (a)
   APPROVED); 0036 (v3.1) adds only two read grants outside this scope and is pinned separately; every
   role carries the matrix version of the last migration that touched it. The HTTP walk below uses exactly
   that union - no hand-written role or permission list.
2. Allow / deny exactly per matrix, every seeded role x every PHASE_03 operation (112): a holder of only that
   role (fresh MFA) gets 403 ``ACCESS_DENIED`` on every operation whose permission the role lacks, and never
   401 / 403 ``ACCESS_DENIED`` on an operation it holds (the request then fails later - 400 / 404 / 409 /
   422 on a synthetic empty body or an unknown id - or succeeds; the authorization layer let it through).
3. Fresh MFA: every MFA-flagged PHASE_03 operation answers 401 ``MFA_REQUIRED`` to every holder role whose
   session has no fresh MFA verification (DEC-062: every engineering business approval, the current-DXF
   approval, the die-code issue incl. the DEC-071 (b) rule writes, the Commercial artwork approval).
   ``engineering.extraction_run.retry`` (DEC-073 (a)) has NO MFA flag - the decision text says "audited";
   whether it should need MFA is an open employer question (03.6 report, risk 3), pinned here so a change
   is a visible matrix bump.
"""

from __future__ import annotations

import re
import uuid
from importlib import import_module
from typing import Any

import pytest
from django.test import Client

from platform_core.identity.models import Permission, Role, RolePermission

from . import openapi_contract as oc
from .phase01_api import code, session_client, with_roles
from .test_api_phase03_contract import MFA_PERMISSIONS, phase03_operations

MUTATING = {"post", "put", "patch", "delete"}

_SEED = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
_V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
_V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
_V31 = import_module("platform_core.migrations.0036_dec062_engineering_read_rights")
_V32 = import_module("platform_core.migrations.0038_dec073_dxf_run_retry")
_V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")  # PHASE_04 (DEC-074 (a) APPROVED)

# every seeded role: PHASE_01 (0010) + PHASE_02 business roles (0022) + PHASE_03 business roles (0033)
ROLES: tuple[str, ...] = tuple(sorted({*_SEED.ROLES, *_V20.ROLES, *_V30.ROLES}))
PHASE03_ACTIONS = frozenset({*_V30.PERMISSIONS, _V32.ACTION})


def seeded_phase03_matrix() -> dict[str, frozenset[str]]:
    """Role -> PHASE_03 actions of matrix v3.2, from the frozen seed constants only."""
    out: dict[str, set[str]] = {r: set() for r in ROLES}
    for action, codes in _V30.GRANTS.items():
        for role in codes:
            out[role].add(action)
    out[_V32.ROLE].add(_V32.ACTION)
    return {r: frozenset(a) for r, a in out.items()}


MATRIX = seeded_phase03_matrix()
# the HTTP grid also walks the two PHASE_04 business roles of 0042 (04.3 gap 8); they hold no PHASE_03 grant
GRID_ROLES: tuple[str, ...] = (*ROLES, *sorted(_V40.ROLES))
GRID_MATRIX: dict[str, frozenset[str]] = {**MATRIX, **{r: frozenset() for r in _V40.ROLES}}
MFA_ACTIONS = frozenset(a for a, (_d, mfa, *_rest) in _V30.PERMISSIONS.items() if mfa)
OPS = [(p, m, op) for p, m, op in phase03_operations() if op.get("x-aleekhan-permission")]


def expected_matrix_versions() -> dict[str, str]:
    """The ``matrix_version`` each role carries after 0042 (roles touched by a PHASE_03 / 04 matrix)."""
    out = dict.fromkeys(_V30.ROLES, _V30.MATRIX_VERSION)
    out.update(dict.fromkeys(_V30.PREVIOUS_VERSIONS, _V30.MATRIX_VERSION))
    out.update(dict.fromkeys(_V31.ROLES, _V31.MATRIX_VERSION))
    out[_V32.ROLE] = _V32.MATRIX_VERSION
    # 0042 (04.3, DEC-074 (a) APPROVED) moved the PHASE_04 re-used roles on to 4.0 and added two roles
    out.update(dict.fromkeys(_V40.PREVIOUS_VERSIONS, _V40.MATRIX_VERSION))
    out.update(dict.fromkeys(_V40.ROLES, _V40.MATRIX_VERSION))
    # 0049 (05.2, DEC-084 (a) APPROVED) moved the PHASE_05 re-used roles on to 5.0 (its new roles are not
    # PHASE_03 / 04 roles and are checked by the PHASE_05 schema tests)
    v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
    out.update(dict.fromkeys(v50.PREVIOUS_VERSIONS, v50.MATRIX_VERSION))
    # 0054 (06.2, DEC-094 (a) APPROVED) moved the PHASE_06 re-used roles on to 6.0 (its new roles are not
    # PHASE_03 / 04 roles and are checked by the PHASE_06 matrix tests)
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    out.update(dict.fromkeys(v60.PREVIOUS_VERSIONS, v60.MATRIX_VERSION))
    # 0060 (06.8, DEC-015 (a) APPROVED) moved owner_admin (and the two PHASE_06 warehouse roles) on to 6.1
    v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
    out.update({r: v61.MATRIX_VERSION for r in v61.ROLES if r in out})
    # 0061 (06.8 final wiring, DEC-017 (b) APPROVED) moved the two PHASE_06 warehouse roles on to 6.2
    v62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")
    out.update({r: v62.MATRIX_VERSION for r in v62.ROLES if r in out})
    # 0062 (DEC-011 signed sheet, matrix v6.3) moved production_manager (and planning_manager) on to 6.3
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
    out.update({r: v63.MATRIX_VERSION for r in v63.ROLES if r in out})
    # 0064 (DEC-011 item 6, style time groups, matrix v6.4) moved the two engineering roles,
    # production_manager and planning_manager on to 6.4
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    out.update({r: v64.MATRIX_VERSION for r in v64.ROLES if r in out})
    # 1004 (P10-D1 (a) PROVISIONAL) moved some of them on to 10.0; only roles that are already listed here
    v100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
    out.update({r: v100.MATRIX_VERSION for r in v100.PREVIOUS_VERSIONS if r in out})
    v101 = import_module("platform_core.migrations.1005_phase10_labour_overhead")
    out.update({r: v101.MATRIX_VERSION for r in v101.PREVIOUS_VERSIONS if r in out})
    v102 = import_module("platform_core.migrations.1007_phase10_owner_review")
    out.update({r: v102.MATRIX_VERSION for r in v102.PREVIOUS_VERSIONS if r in out})
    return out


def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{([a-z_]+)\}", lambda _m: str(uuid.uuid4()), path)


def _call(c: Client, method: str, path: str) -> Any:
    if method == "get":
        return c.get(_url(path))
    return getattr(c, method)(
        _url(path),
        "{}",
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        HTTP_IF_MATCH='"1"',
    )


# ------------------------------------------------------------------------------- 1. matrix == the seed
def test_scope_covers_every_phase03_operation() -> None:
    assert len(ROLES) == 20, ROLES  # 11 PHASE_01 + 5 PHASE_02 + 4 PHASE_03 roles
    assert set(GRID_ROLES) - set(ROLES) == {"time_study_observer", "production_manager"}
    assert len(OPS) == 112
    perms = {op["x-aleekhan-permission"] for _p, _m, op in OPS}
    assert perms == PHASE03_ACTIONS  # every seeded PHASE_03 permission has an operation, and only those
    assert MFA_ACTIONS == MFA_PERMISSIONS
    assert len(MFA_ACTIONS) == 11
    # DEC-073 (a) PROVISIONAL: the re-queue is audited, not MFA-protected
    # (open employer question "retry requires MFA?")
    assert _V32.ACTION not in MFA_ACTIONS
    retry = [op for _p, _m, op in OPS if op["x-aleekhan-permission"] == _V32.ACTION]
    assert [op["operationId"] for op in retry] == ["retryExtractionRun"]
    assert retry[0].get("x-aleekhan-mfa-step-up", False) is False


@pytest.mark.django_db
def test_migrated_grants_equal_the_seed_constants() -> None:
    """Non-transactional: the database as the migrations left it (0001-0043), not a test re-creation."""
    rows = RolePermission.objects.filter(permission__action__in=PHASE03_ACTIONS).values_list(
        "role__code", "permission__action"
    )
    db: dict[str, set[str]] = {r: set() for r in ROLES}
    for role, action in rows:
        db[role].add(action)
    assert {r: frozenset(a) for r, a in db.items()} == MATRIX
    # the two PHASE_04 roles of 0042 hold no PHASE_03 permission (checked by the matrix above)
    # the three PHASE_05 roles of 0049 (matrix v5.0, DEC-084) exist too
    v50_roles = set(import_module("platform_core.migrations.0049_dec084_matrix_v50").ROLES)
    # and the five PHASE_06 roles of 0054 (matrix v6.0, DEC-094)
    v60_roles = set(import_module("platform_core.migrations.0054_dec094_matrix_v60").ROLES)
    v100_roles = set(import_module("platform_core.migrations.1004_phase10_matrix_v100").ROLES)
    v100_roles |= set(import_module("platform_core.migrations.1010_phase10_pay_deputies").ROLES)
    v100_roles |= set(import_module("platform_core.migrations.1013_phase10_hr_deputy").ROLES)
    assert (
        set(Role.objects.values_list("code", flat=True))
        == set(ROLES) | set(_V40.ROLES) | v50_roles | v60_roles | v100_roles
    )
    assert not RolePermission.objects.filter(
        role__code__in=list(_V40.ROLES), permission__action__in=PHASE03_ACTIONS
    ).exists()
    flagged = set(
        Permission.objects.filter(action__in=PHASE03_ACTIONS, mfa_step_up=True).values_list(
            "action", flat=True
        )
    )
    assert flagged == MFA_ACTIONS
    assert set(Permission.objects.filter(action__in=PHASE03_ACTIONS).values_list("action", flat=True)) == (
        PHASE03_ACTIONS
    )
    # v3.1 (0036): exactly the four read grants outside the PHASE_03 scope, for the two engineering roles
    v31 = set(
        RolePermission.objects.filter(
            role__code__in=_V31.ROLES, permission__action__in=list(_V31.ADDED_GRANTS)
        ).values_list("role__code", "permission__action", "max_sensitivity")
    )
    assert v31 == {(r, a, cap) for r in _V31.ROLES for a, cap in _V31.ADDED_GRANTS.items()}
    versions = dict(
        Role.objects.filter(code__in=list(expected_matrix_versions())).values_list("code", "matrix_version")
    )
    assert versions == expected_matrix_versions()
    # DEC-062: employee and the technical / audit roles hold no PHASE_03 permission
    for role in ("employee", "it_ops", "security_auditor"):
        assert MATRIX[role] == frozenset(), role
    # DEC-062 answers ("only"): the issue, the artwork approval and the release have exactly one holder
    holders = {a: {r for r, held in MATRIX.items() if a in held} for a in PHASE03_ACTIONS}
    assert holders["engineering.die_code.issue"] == {"engineering_approver"}
    assert holders["commercial.cliche_artwork.approve"] == {"commercial_manager"}
    assert holders["engineering.package.release"] == {"engineering_approver"}
    assert holders[_V32.ACTION] == {"engineering_approver"}
    # management_viewer reads only
    assert all(a.endswith(".read") for a in MATRIX["management_viewer"]), MATRIX["management_viewer"]


# --------------------------------------------------------------------- 2. allow / deny, every role x op
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GRID_ROLES)
def test_every_role_gets_exactly_the_operations_the_matrix_grants(role: str) -> None:
    c = session_client(with_roles(role))
    held = GRID_MATRIX[role]
    refused = allowed = 0
    for path, method, op in OPS:
        perm = op["x-aleekhan-permission"]
        r = _call(c, method, path)
        assert r.status_code != 500, (role, op["operationId"], r.content[:300])
        oc.validate_response(path, method, r)
        if perm in held:
            assert r.status_code != 401, (role, op["operationId"], r.status_code)
            assert not (r.status_code == 403 and code(r) == "ACCESS_DENIED"), (role, op["operationId"])
            allowed += 1
        else:
            assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (
                role,
                op["operationId"],
                r.status_code,
            )
            refused += 1
    assert allowed + refused == len(OPS)
    held_ops = {op["x-aleekhan-permission"] for _p, _m, op in OPS} & held
    assert (allowed > 0) is bool(held_ops), role


# ------------------------------------------------------------------------------------- 3. fresh MFA
def _mfa_cases() -> list[tuple[str, str, dict[str, Any], str]]:
    out = []
    for path, method, op in OPS:
        perm = op["x-aleekhan-permission"]
        if perm not in MFA_ACTIONS:
            continue
        assert op.get("x-aleekhan-mfa-step-up") is True, op["operationId"]
        for role in ROLES:
            if perm in MATRIX[role]:
                out.append((path, method, op, role))
    return out


MFA_CASES = _mfa_cases()
MFA_HOLDERS = sorted({h for *_x, h in MFA_CASES})


def test_every_mfa_operation_has_holders() -> None:
    assert MFA_HOLDERS == ["commercial_manager", "engineering_approver", "owner_admin"]
    ops = {op["operationId"] for _p, _m, op, _h in MFA_CASES}
    # every operation of an MFA permission has at least one holder role
    assert ops == {op["operationId"] for _p, _m, op in OPS if op["x-aleekhan-permission"] in MFA_ACTIONS}
    # DEC-071 (b) PROVISIONAL: the three die-code rule writes are among them
    assert {"createDieCodeRule", "recordDieCodeRuleGoldenRun", "activateDieCodeRule"} <= ops
    assert "retryExtractionRun" not in ops


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("holder", MFA_HOLDERS)
def test_mfa_operations_need_a_fresh_step_up_for_every_holder_role(holder: str) -> None:
    stale = session_client(with_roles(holder), mfa=False)
    checked = 0
    for path, method, op, h in MFA_CASES:
        if h != holder:
            continue
        r = _call(stale, method, path)
        assert r.status_code == 401 and code(r) == "MFA_REQUIRED", (holder, op["operationId"], r.status_code)
        oc.validate_response(path, method, r)
        checked += 1
    assert checked > 0
