"""PHASE_06 / 06.2: permission matrix v6.0 of migration 0054 (DEC-094 = N6-1 (a), APPROVED 2026-12-22) and
06.8: matrix v6.1 of migration 0060 (DEC-015 (a) APPROVED 2026-12-23) and matrix v6.2 of migration 0061
(DEC-017 (b) APPROVED 2026-12-24).

Pins, against docs/security/PERMISSION_MATRIX_DRAFT.md section 14 and the planned PHASE_06 operations of
docs/api/openapi-draft.yaml:

* the 37 permissions are exactly the ``x-aleekhan-permission`` values of the planned PHASE_06
  operations, with the same MFA flag; every business approval is MFA + maker != checker (DB CHECK,
  DEC-032);
* five new BUSINESS roles ACTIVE at 6.0, the six re-used roles moved on to 6.0, **no user assigned**
  (DEC-003);
* the DB grants equal the section-14 cells minus ``WITHHELD`` (0054) plus the v6.1 grants (0060):
  ``warehouse.issue.post`` and ``warehouse.opening.post`` (withheld only for DEC-015, now APPROVED) and the
  v6.2 grant (0061): ``warehouse.receipt.post`` (DEC-017 (b) APPROVED) to their section-14 holders; still
  granted to nobody: ``supply.requirement.run`` (its only operation stays PLANNED) and
  ``qa.material_hold.release`` (DEC-143: the PHASE_08 quality_manager role receives it); owner_admin is on
  6.1, the two warehouse roles on 6.2;
* separation of duty: Supply never posts a physical receipt / move / issue (Gate d); Warehouse never
  releases a QA hold; nobody holds both receipt posting and QA release; supply_manager approves
  requisitions but does not create them; the data-integration officer holds no business approval; the
  owner decides exactly the six PHASE_06 rows of ``authz.policy.OWNER_BA_ACTIONS`` (v6.1: + the opening
  balance);
* v6.2 (0061) also splits ``warehouse.gap.cancel`` (DEC-098 (a), warehouse_manager only) off
  ``warehouse.gap.close`` and relabels the close;
* the reverse of 0061 restores matrix v6.1 exactly (grants, versions, the cancel row gone, the v6.0 close
  label); the reverse of 0060 restores matrix
  v6.0 exactly (grants, versions, the 0054 guard bodies); the reverse
  of 0054 restores matrix v5.0 (no v6.0 row, the re-used roles back on their version, the 0049 guard
  bodies) and is refused while a user holds a v6.0 role.

Synthetic data only.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.tests import test_api_phase06_contract as c06
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import (
    drop_all_added_kind_counters as _drop_synthetic_new_kind_counters,
)
from platform_core.tests.phase08_names import MOVED_ON
from platform_core.tests.phase08_names import holders as holders_on_top
from platform_core.tests.phase09_names import HEAD as P09_HEAD
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
V61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
V62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")
V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")  # PHASE_04 DEC-011: PM -> 6.3
V70 = f7.migration("phase07_matrix_v70")
V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
APP = "platform_core"
# 06.4: 0056 DEC-095 (c) + 0057 REV-0641; 06.6: 0058 + 0059; 06.8: 0060 matrix v6.1 (DEC-015 (a)) + 0061
# matrix v6.2 (DEC-017 (b)); DEC-011 signed sheet: 0062 matrix v6.3 + 0063 time method columns
HEAD = P09_HEAD  # PHASE_07, PHASE_08 and PHASE_09 sit on top
BEFORE = (APP, "0053_phase06_rollback_guard")
V61_BEFORE = (APP, "0059_phase06_profile_revision_decision_guard")
V62_BEFORE = (APP, "0060_dec015_matrix_v61")
OWNER_GUARDS = ("platform_role_permission_guard", "platform_role_kind_guard", "platform_permission_ba_guard")

SUPPLY_ROLES = ("supply_officer", "supply_manager")
WAREHOUSE_ROLES = ("warehouse_officer", "warehouse_manager")
STOCK_POSTINGS = (
    "warehouse.receipt.post",
    "warehouse.stock.move",
    "warehouse.issue.post",
    "warehouse.opening.post",
)
OWNER_PHASE06_BA_V60 = {
    "warehouse.snapshot.account",
    "integration.import_profile.approve",
    "integration.reconciliation.signoff",
    "warehouse.count.approve",
    "supply.requisition.approve",
}
OWNER_PHASE06_BA = OWNER_PHASE06_BA_V60 | {"warehouse.opening.post"}  # v6.1 (0060)
# the effective grants after 0061: v6.0 grants + the two v6.1 grants + the v6.2 receipt grant
EFFECTIVE: dict[str, tuple[str, ...]] = {**V60.GRANTS, **V61.GRANTS, **V62.GRANTS}
STILL_WITHHELD = {"supply.requirement.run", "qa.material_hold.release"}


def _version(code: str) -> str:
    """matrix_version of a PHASE_06 role now: 0060, 0061, 0062 (v6.3, production_manager, DEC-011 item 5),
    v7.0 (07.2), v8.0 and v8.1 moved some of them on."""
    if code in MOVED_ON:
        return MOVED_ON[code]
    if code in V70.PREVIOUS_VERSIONS:
        return str(V70.MATRIX_VERSION)
    if code in V63.ROLES:
        return "6.3"
    return "6.2" if code in V62.ROLES else "6.1" if code in V61.ROLES else "6.0"


def _planned() -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for _p, _m, op in c06.all_phase06_operations():  # the 81 operations (63 routed + 18 planned)
        out.setdefault(op["x-aleekhan-permission"], []).append(op)
    return out


def _held(matrix: dict[str, tuple[str, ...]], role: str) -> set[str]:
    return {a for a, codes in matrix.items() if role in codes}


def _db_grants() -> dict[str, set[str]]:
    grants: dict[str, set[str]] = {}
    for action, code in RolePermission.objects.filter(permission__decision_id="DEC-094").values_list(
        "permission_id", "role__code"
    ):
        grants.setdefault(action, set()).add(code)
    return grants


@contextmanager
def refused(rule: str) -> Iterator[None]:
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


# --------------------------------------------------------------------------- constants vs contract (no DB)
def test_v60_permissions_are_the_planned_phase06_permissions_with_the_same_mfa_flag() -> None:
    planned = _planned()
    assert len(V60.PERMISSIONS) == 37
    assert set(V60.PERMISSIONS) == set(V60.MATRIX)
    # v6.2 (0061, DEC-098 (a)): cancelGapCase moved to the new warehouse.gap.cancel row
    assert set(planned) == set(V60.PERMISSIONS) | set(V62.NEW_PERMISSIONS)
    catalogue = {**V60.PERMISSIONS, **V62.NEW_PERMISSIONS}
    for action, ops in planned.items():
        assert {bool(op.get("x-aleekhan-mfa-step-up", False)) for op in ops} == {catalogue[action][1]}, action
    mfa = {a for a, (_d, m, _b, _s) in V60.PERMISSIONS.items() if m}
    # 06.4: supply.requisition.approve is used only by PLANNED operations (not in the routed MFA set)
    assert mfa == c06.MFA_PERMISSIONS | {"supply.requisition.approve"} and len(mfa) == 8
    # every approval / sign-off / posting with a business decision: MFA + BA + SoD (DB CHECK, DEC-032)
    ba = {a for a, (_d, _m, b, _s) in V60.PERMISSIONS.items() if b}
    assert ba == mfa
    assert all(v[1:] == (True, True, True) for a, v in V60.PERMISSIONS.items() if a in ba)
    assert all(v[1:] == (False, False, False) for a, v in V60.PERMISSIONS.items() if a not in ba)
    assert {a for a in V60.PERMISSIONS if a.endswith((".approve", ".account", ".signoff"))} <= mfa


# 0054 (06.2) withheld a permission when every operation of it was blocked by one of the decisions the 06.1
# contract named (DEC-015 / 016 / 017); the per-operation gates of DEC-095 .. DEC-101 came into the contract
# in 06.3 / 06.4 and were never a withholding reason (those permissions are granted; the engine gate refuses).
MATRIX_ERA_GATES = {"DEC-015", "DEC-016", "DEC-017"}


def test_withheld_permissions_are_exactly_those_whose_every_operation_is_blocked_by_an_open_decision() -> (
    None
):
    """0054 withheld five permissions for DEC-015 / DEC-017 (pinned as history); 06.8: DEC-015 (a) is
    APPROVED, so matrix v6.1 (0060) granted the two withheld only for DEC-015; 06.8 final wiring: DEC-017 (b)
    is APPROVED, so matrix v6.2 (0061) grants ``warehouse.receipt.post``. No matrix-era decision blocks an
    operation any more; ``supply.requirement.run`` stays withheld because its only operation is PLANNED (not
    routed) and ``qa.material_hold.release`` for its own reason (DEC-143), both recorded in 0061."""
    status = c06._decision_status()
    assert all(status[d] == "APPROVED" for d in MATRIX_ERA_GATES)
    for _action, ops in _planned().items():
        for op in ops:
            assert not set(op.get("x-aleekhan-blocked-by", [])) & MATRIX_ERA_GATES, op["operationId"]
    # history: what 0054 withheld and why (unchanged; a later matrix version never edits 0054)
    assert {a: set(d) for a, d in V60.WITHHELD.items()} == {
        "warehouse.receipt.post": {"DEC-015", "DEC-017"},
        "warehouse.issue.post": {"DEC-015"},
        "warehouse.opening.post": {"DEC-015"},
        "qa.material_hold.release": {"DEC-015"},
        "supply.requirement.run": {"DEC-015", "DEC-017"},
    }
    assert V60.GRANTS == {a: c for a, c in V60.MATRIX.items() if a not in V60.WITHHELD}
    # v6.1: granted = withheld only for DEC-015 (minus QA release), with the section-14 holders
    assert set(V61.GRANTS) == {a for a, d in V60.WITHHELD.items() if d == ("DEC-015",)} - {
        "qa.material_hold.release"
    }
    assert V61.GRANTS == {
        "warehouse.issue.post": ("warehouse_officer", "warehouse_manager"),
        "warehouse.opening.post": ("owner_admin", "warehouse_manager"),
    }
    assert all(set(V61.GRANTS[a]) == set(V60.MATRIX[a]) for a in V61.GRANTS)
    # v6.2: the receipt (DEC-017 (b) APPROVED) with its section-14 holders
    assert V62.GRANTS == {"warehouse.receipt.post": ("warehouse_officer", "warehouse_manager")}
    assert all(set(V62.GRANTS[a]) == set(V60.MATRIX[a]) for a in V62.GRANTS)
    assert set(V62.GRANTS) | set(V62.STILL_WITHHELD) == set(V61.STILL_WITHHELD)
    assert set(V62.STILL_WITHHELD) == STILL_WITHHELD
    # the requirement run: every operation of the permission is PLANNED (not routed), so nothing to grant
    run_ops = {op["operationId"] for op in _planned()["supply.requirement.run"]}
    assert run_ops == {"startRequirementRun"} and run_ops <= c06.KEPT_PLANNED
    assert "PLANNED" in V62.STILL_WITHHELD["supply.requirement.run"]
    reason = V62.STILL_WITHHELD["qa.material_hold.release"]
    assert "DEC-143" in reason and "quality_manager" in reason and "PHASE_08" in reason
    assert set(EFFECTIVE) | STILL_WITHHELD == set(V60.MATRIX)


@pytest.mark.parametrize("matrix_name", ["MATRIX", "GRANTS", "EFFECTIVE"])
def test_separation_of_duty_pairs_hold_in_the_section_14_cells_and_the_grants(matrix_name: str) -> None:
    matrix: dict[str, tuple[str, ...]] = (
        EFFECTIVE if matrix_name == "EFFECTIVE" else getattr(V60, matrix_name)
    )
    roles = set().union(*matrix.values())
    for role in roles:
        held = _held(matrix, role)
        assert not {"warehouse.receipt.post", "qa.material_hold.release"} <= held, role
        assert not {"supply.requisition.manage", "supply.requisition.approve"} <= held, role
    for role in SUPPLY_ROLES:  # Gate d: Supply never records a physical receipt / stock movement
        assert not _held(matrix, role) & set(STOCK_POSTINGS), role
    for role in WAREHOUSE_ROLES:  # STATE_EVENT l.26: Warehouse never releases a QA hold nor grades a lot
        assert not _held(matrix, role) & {"qa.material_hold.release", "qa.material_grade.set"}, role
    ba = {a for a, v in V60.PERMISSIONS.items() if v[2]}
    assert not _held(matrix, "data_integration_officer") & ba  # uploads, never approves
    assert matrix.get("supply.requisition.approve", ()) in {("owner_admin", "supply_manager")}
    owner = _held(matrix, "owner_admin")
    assert not owner & {*STOCK_POSTINGS[:3], "qa.material_hold.release", "qa.material_grade.set"}


# ------------------------------------------------------------------------------------ DB (as migrated)
@pytest.mark.django_db
def test_migrated_v60_rows_roles_and_grants_equal_the_seed_constants() -> None:
    seeded = {
        p.action: (p.description_fa, p.mfa_step_up, p.business_approval, p.maker_checker)
        for p in Permission.objects.filter(decision_id="DEC-094")
    }
    # the v6.0 rows; 0061 relabels warehouse.gap.close ("یا لغو" is gone, DEC-098 (a)) and keeps its flags
    assert seeded == {
        a: (V62.RELABEL[a][1], *v[1:]) if a in V62.RELABEL else v for a, v in V60.PERMISSIONS.items()
    }
    assert seeded["warehouse.gap.close"][0] == "بستن پرونده GAP"
    assert set(
        Permission.objects.filter(decision_id="DEC-094").values_list("matrix_version", "module").distinct()
    ) == {("6.0", m) for m in ("warehouse", "integration", "qa", "supply")}
    grants = _db_grants()
    # v6.0 + v6.1 (0060) + v6.2 (0061), then v8.0 (08.2): the quality manager
    # grades and releases a lot
    expected = {**{a: set(codes) for a, codes in EFFECTIVE.items()}, "qa.material_hold.release": set()}
    assert grants == holders_on_top(expected)
    assert grants["qa.material_grade.set"] == grants["qa.material_hold.release"] == {"quality_manager"}
    assert not set(grants) & (STILL_WITHHELD - {"qa.material_hold.release"})
    assert set(
        RolePermission.objects.filter(permission__decision_id="DEC-094").values_list(
            "grant_mode", "max_sensitivity"
        )
    ) == {("SCOPE", "")}
    new = {r.code: r for r in Role.objects.filter(code__in=list(V60.ROLES))}
    assert set(new) == set(V60.ROLES) and len(new) == 5
    assert {c: (r.kind, r.status, r.matrix_version, r.decision_id, r.provenance) for c, r in new.items()} == {
        c: ("BUSINESS", "ACTIVE", _version(c), "DEC-094", "MIGRATION_SEED") for c in V60.ROLES
    }
    assert not RoleAssignment.objects.filter(role__code__in=list(V60.ROLES)).exists()  # DEC-003
    versions = dict(
        Role.objects.filter(code__in=list(V60.PREVIOUS_VERSIONS)).values_list("code", "matrix_version")
    )
    assert versions == {c: _version(c) for c in V60.PREVIOUS_VERSIONS}
    # nobody else holds a PHASE_06 permission (employee, it_ops, security_auditor, toolroom_keeper, ...)
    assert set().union(*grants.values()) == {*V60.ROLES, *V60.PREVIOUS_VERSIONS, "quality_manager"}
    for role in ("employee", "it_ops", "security_auditor", "toolroom_keeper"):
        assert not RolePermission.objects.filter(role__code=role, permission__decision_id="DEC-094").exists()


@pytest.mark.django_db
def test_owner_decides_exactly_the_six_phase06_approvals_and_no_other_technical_role_can() -> None:
    from platform_core.authz import policy as P

    phase06 = {
        a for a in P.OWNER_BA_ACTIONS if a.split(".")[0] in ("warehouse", "integration", "qa", "supply")
    }
    assert phase06 == OWNER_PHASE06_BA
    assert phase06 == {
        a for a, codes in EFFECTIVE.items() if "owner_admin" in codes and V60.PERMISSIONS[a][2]
    }
    assert OWNER_PHASE06_BA_V60 == {
        a for a, codes in V60.GRANTS.items() if "owner_admin" in codes and V60.PERMISSIONS[a][2]
    }
    assert len(P.OWNER_BA_ACTIONS) == 32  # 31 of v6.0 + the opening balance of v6.1 (v6.2 adds none)
    ba_technical = set(
        RolePermission.objects.filter(role__kind="TECHNICAL", permission__business_approval=True).values_list(
            "role__code", "permission_id"
        )
    )
    assert ba_technical == {("owner_admin", a) for a in P.OWNER_BA_ACTIONS}
    for fn in OWNER_GUARDS:
        ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [fn])
        assert "'supply.requisition.approve'" in src and "'warehouse.opening.post'" in src, fn
        assert "'qa.material_hold.release'" not in src, fn
    ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", ["platform_role_permission_guard"])
    assert "owner_admin holds exactly these 32" in src and "six PHASE_06 decisions only" in src
    tech = Role.objects.create(code="syn_tech_role6", name_fa="نقش فنی ساختگی", kind="TECHNICAL")
    for action in ("warehouse.count.approve", "qa.material_hold.release"):
        with refused("ck_role_technical_no_business_approval"):
            RolePermission.objects.create(role=tech, permission_id=action, grant_mode="SCOPE")
    # ACTIVE roles are frozen: a withheld cell is granted only by a new matrix version
    supo = Role.objects.get(code="supply_officer")
    with refused("ck_role_permission_draft_only"):
        RolePermission.objects.create(role=supo, permission_id="supply.requirement.run", grant_mode="SCOPE")
    qai = Role.objects.get(code="qa_inspector")
    with refused("ck_role_permission_draft_only"):  # DEC-143: not the inspector's (PHASE_08 quality_manager)
        RolePermission.objects.create(role=qai, permission_id="qa.material_hold.release", grant_mode="SCOPE")


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


# ------------------------------------------------------------------- DEC-098 (a): GAP cancel split (0061)
def test_v62_splits_the_gap_cancel_off_the_close_for_the_warehouse_manager_only() -> None:
    assert V62.MATRIX_VERSION == "6.2" and V62.NEW_PERMISSION_DECISION == "DEC-098"
    assert V62.NEW_PERMISSIONS == {"warehouse.gap.cancel": ("لغو پرونده GAP", False, False, False)}
    assert V62.NEW_GRANTS == {"warehouse.gap.cancel": ("warehouse_manager",)}
    assert V62.RELABEL == {"warehouse.gap.close": ("بستن یا لغو پرونده GAP", "بستن پرونده GAP")}
    assert "لغو" not in V62.RELABEL["warehouse.gap.close"][1]
    # close keeps its section-14 holders (officer + manager); only the manager cancels
    assert set(EFFECTIVE["warehouse.gap.close"]) == {"warehouse_officer", "warehouse_manager"}
    ops = {op["operationId"]: a for a, opl in _planned().items() for op in opl}
    assert ops["cancelGapCase"] == "warehouse.gap.cancel" and ops["closeGapCase"] == "warehouse.gap.close"


@pytest.mark.django_db
def test_migrated_v62_gap_cancel_row_and_grant() -> None:
    row = Permission.objects.get(action="warehouse.gap.cancel")
    assert (
        row.description_fa,
        row.module,
        row.mfa_step_up,
        row.business_approval,
        row.maker_checker,
        row.matrix_version,
        row.decision_id,
    ) == ("لغو پرونده GAP", "warehouse", False, False, False, "6.2", "DEC-098")
    assert set(
        RolePermission.objects.filter(permission_id="warehouse.gap.cancel").values_list(
            "role__code", "grant_mode", "max_sensitivity"
        )
    ) == {("warehouse_manager", "SCOPE", "")}
    assert Permission.objects.get(action="warehouse.gap.close").description_fa == "بستن پرونده GAP"
    who = Role.objects.get(code="warehouse_officer")
    with refused("ck_role_permission_draft_only"):  # ACTIVE role: only a new matrix version grants it
        RolePermission.objects.create(role=who, permission_id="warehouse.gap.cancel", grant_mode="SCOPE")


# ----------------------------------------------------------------------------------- reverse of 0061
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0061_reverse_restores_matrix_v61_and_forward_restores_v62() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before, grants_before = _snapshot(), _catalogue(), _db_grants()
    assert {a: grants_before[a] for a in V62.GRANTS} == {a: set(c) for a, c in V62.GRANTS.items()}
    try:
        _migrate(V62_BEFORE)
        assert "0061_dec017_matrix_v62" not in _applied() and "0060_dec015_matrix_v61" in _applied()
        assert _db_grants() == {a: set(codes) for a, codes in {**V60.GRANTS, **V61.GRANTS}.items()}
        assert not RolePermission.objects.filter(permission_id="warehouse.receipt.post").exists()
        versions = dict(
            Role.objects.filter(code__in=[*V60.ROLES, *V60.PREVIOUS_VERSIONS]).values_list(
                "code", "matrix_version"
            )
        )
        assert versions == {c: "6.1" if c in V61.ROLES else "6.0" for c in versions}
        assert Permission.objects.filter(decision_id="DEC-094").count() == 37  # 0061 adds no v6.0 row
        # DEC-098 (a) split undone: no cancel row / grant, the v6.0 label of the close is back
        assert not Permission.objects.filter(action__in=list(V62.NEW_PERMISSIONS)).exists()
        assert Permission.objects.get(action="warehouse.gap.close").description_fa == "بستن یا لغو پرونده GAP"
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before
    assert _db_grants() == grants_before
    assert set(
        RolePermission.objects.filter(permission_id="warehouse.gap.cancel").values_list(
            "role__code", flat=True
        )
    ) == {"warehouse_manager"}
    assert Permission.objects.get(action="warehouse.gap.close").description_fa == "بستن پرونده GAP"


# ----------------------------------------------------------------------------------- reverse of 0060
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0060_reverse_restores_matrix_v60_and_forward_restores_v61() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before, grants_before = _snapshot(), _catalogue(), _db_grants()
    assert {a: grants_before[a] for a in V61.GRANTS} == {a: set(c) for a, c in V61.GRANTS.items()}
    try:
        _migrate(V61_BEFORE)
        assert "0060_dec015_matrix_v61" not in _applied()
        assert _db_grants() == {a: set(codes) for a, codes in V60.GRANTS.items()}  # exactly v6.0
        versions = dict(
            Role.objects.filter(code__in=[*V60.ROLES, *V60.PREVIOUS_VERSIONS]).values_list(
                "code", "matrix_version"
            )
        )
        assert set(versions.values()) == {"6.0"}
        for fn in OWNER_GUARDS:  # the 0054 exception list (31 pairs) is back, byte-identical
            ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [fn])
            assert "'warehouse.opening.post'" not in src, fn
            assert src.strip() in V60.FORWARD_SQL, fn
        # the catalogue rows are untouched (0060 adds no permission and no role)
        assert Permission.objects.filter(decision_id="DEC-094").count() == 37
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before
    assert _db_grants() == grants_before


# ----------------------------------------------------------------------------------- reverse of 0054
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0054_reverse_restores_matrix_v50_and_forward_restores_v60() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    try:
        _migrate(BEFORE)
        assert not Permission.objects.filter(action__in=list(V60.PERMISSIONS)).exists()
        assert not Role.objects.filter(code__in=list(V60.ROLES)).exists()
        versions = dict(
            Role.objects.filter(code__in=list(V60.PREVIOUS_VERSIONS)).values_list("code", "matrix_version")
        )
        assert versions == V60.PREVIOUS_VERSIONS
        assert versions["owner_admin"] == V50.MATRIX_VERSION
        for fn in OWNER_GUARDS:  # the 0049 exception list (26 pairs) is back, byte-identical
            ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [fn])
            assert "warehouse." not in src and "supply." not in src, fn
            assert src.strip() in V50.FORWARD_SQL, fn
        # v5.0 grants untouched
        held = set(
            RolePermission.objects.filter(permission_id__in=list(V50.PERMISSIONS)).values_list(
                "permission_id", "role__code"
            )
        )
        assert held == {(a, r) for a, codes in V50.GRANTS.items() for r in codes}
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0054_reverse_is_refused_while_a_user_holds_a_v60_role() -> None:
    from platform_core.devtools.phase02_engine import holder

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    holder("qa_inspector")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE06_MATRIX_ROLLBACK_REFUSED: .*qa_inspector"):
            _migrate(BEFORE)
        assert "0054_dec094_matrix_v60" in _applied()
        assert Role.objects.filter(code__in=list(V60.ROLES)).count() == 5
    finally:
        _migrate(_leaf())
    assert _leaf() == HEAD
