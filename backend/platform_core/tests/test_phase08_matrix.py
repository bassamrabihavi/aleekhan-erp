"""PHASE_08 (WORK-AHEAD): permission matrix of the routed quality operations (N8-1, employer card 2026-12-23
06:06 UTC; version 8.0 and DEC-999 are temporary labels until integration).

* the 28 permissions are exactly those of the routed operations of ``docs/api/planned/phase-08.yaml``, with
  the same MFA flag; the permissions of all other planned operations are listed as ``LATER`` and not seeded;
* :data:`GRID` is written out here a second time, independently of the migration;
* no role both prepares and decides; one person with both roles still never decides on his own record;
* the owner reads and decides nothing (DEC-003); no user is assigned; the v6.0 grants do not change;
* every role x every routed operation over HTTP: allowed, 403, and 401 without fresh MFA;
* the reverse restores the state of 0057 and is refused while a new role has an assignment.

Synthetic data only."""

from __future__ import annotations

import uuid
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.authz import policy
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.engine_fixtures import INTERNAL_CIDRS
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.errors import AleekhanError
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.quality.services import defects, grades, permits, reads

from . import openapi_contract as oc
from . import phase08_names as names
from .conftest import assert_throwaway_test_db
from .phase01_api import code, if_match, session_client, with_roles
from .phase08_world import planned_block
from .test_api_phase08_contract import OPS, _call
from .test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _rows, _snapshot
from .test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

M = names.V80
V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
OWNER, QAI, QCI, QM = "owner_admin", "qa_inspector", "qc_inspector", "quality_manager"
CM, OPERATOR = "commercial_manager", "operator_terminal"
P06_HEAD = (names.APP, names.BEFORE)

# permission (without "quality.") -> roles; "*" = own records only. Pinned independently of the migration.
GRID: dict[str, str] = {
    "grade.read": "owner_admin qa_inspector qc_inspector quality_manager commercial_manager",
    "grade.manage": "qa_inspector",
    "grade.approve": "quality_manager",
    "spec.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "spec.manage": "qa_inspector",
    "spec.approve": "quality_manager",
    "sample_plan.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "sample_plan.manage": "qa_inspector",
    "sample_plan.approve": "quality_manager",
    "defect.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "defect.manage": "qa_inspector qc_inspector",
    "defect.approve": "quality_manager",
    "defect_report.read": "owner_admin qa_inspector qc_inspector quality_manager operator_terminal*",
    "defect_report.create": "qa_inspector qc_inspector operator_terminal*",
    "defect_report.triage": "quality_manager",
    "ncr.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "ncr.create": "qa_inspector qc_inspector",
    "ncr.manage": "qa_inspector qc_inspector",
    "ncr.approve_action": "quality_manager",
    "ncr.verify": "quality_manager",
    "ncr.close": "quality_manager",
    "capa.manage": "qa_inspector qc_inspector",
    "capa.complete": "qa_inspector* qc_inspector*",
    "capa.verify_effectiveness": "quality_manager",
    "deviation.read": "owner_admin qc_inspector quality_manager commercial_manager",
    "deviation.request": "qc_inspector",
    "deviation.approve": "quality_manager commercial_manager",
    "deviation.revoke": "quality_manager",
}
CELLS = {(f"quality.{a}", r.rstrip("*"), "OWN" if r[-1] == "*" else "SCOPE")
         for a, roles in GRID.items() for r in roles.split()}  # fmt: skip
HELD: dict[str, set[str]] = {
    role: {a for a, r, _mode in CELLS if r == role} for role in (OWNER, QAI, QCI, QM, CM, OPERATOR)
}
DECIDES = {a for a, v in M.PERMISSIONS.items() if v[2]} | {"quality.defect_report.triage"}
PREPARES = {a for a in M.PERMISSIONS if a.endswith((".manage", ".create", ".request", ".complete"))}


# --------------------------------------------------------------------------- constants vs contract (no DB)
def test_the_permissions_are_those_of_the_routed_operations_with_the_same_mfa_flag() -> None:
    routed: dict[str, set[bool]] = {}
    for _p, _m, op in OPS:
        routed.setdefault(op["x-aleekhan-permission"], set()).add(bool(op.get("x-aleekhan-mfa-step-up")))
    assert routed == {a: {v[1]} for a, v in M.PERMISSIONS.items()} and len(routed) == 28
    block = planned_block()
    assert set(M.LATER) == set(block["permissions"]) - set(routed) and len(M.LATER) == 13
    assert {a for a, v in M.PERMISSIONS.items() if v[1]} == set(block["mfa_permissions"]) - set(M.LATER)
    # MFA, business approval and maker != checker come together or not at all (DB CHECK, DEC-032)
    assert {v[1:] for v in M.PERMISSIONS.values()} == {(True, True, True), (False, False, False)}


def test_no_role_prepares_and_decides_and_the_quality_manager_decides_everything() -> None:
    assert {a for a in M.PERMISSIONS if not a.endswith(".read")} == DECIDES | PREPARES
    assert not DECIDES & PREPARES
    for role, held in HELD.items():
        assert not (held & DECIDES and held & PREPARES), role
        # nobody works with a record that he cannot open
        for action in held - {"quality.capa.manage", "quality.capa.complete",
                              "quality.capa.verify_effectiveness"}:  # fmt: skip
            assert action.rsplit(".", 1)[0] + ".read" in held, (role, action)
        if {a for a in held if a.startswith("quality.capa.")}:
            assert "quality.ncr.read" in held, role
    assert HELD[QM] & DECIDES == DECIDES
    assert HELD[CM] & DECIDES == {"quality.deviation.approve"}
    assert HELD[OWNER] == {a for a in M.PERMISSIONS if a.endswith(".read")}
    for capacity in ("QA", "COMMERCIAL"):  # DEC-019 Q6: both capacities can really act
        assert all("quality.deviation.approve" in HELD[r] for r in permits.CAPACITY_ROLES[capacity])


# ------------------------------------------------------------------------------------ DB (as migrated)
@pytest.mark.django_db
def test_the_migrated_rows_equal_the_grid_and_nobody_is_assigned() -> None:
    rows = Permission.objects.filter(action__startswith="quality.")
    seeded = {p.action: (p.description_fa, p.mfa_step_up, p.business_approval, p.maker_checker) for p in rows}
    assert seeded == M.PERMISSIONS
    assert {(p.module, p.matrix_version, p.decision_id) for p in rows} == {("quality", "8.0", "DEC-999")}
    grants = RolePermission.objects.filter(permission__action__startswith="quality.")
    assert set(grants.values_list("permission_id", "role__code", "grant_mode")) == CELLS
    assert set(grants.values_list("max_sensitivity", flat=True)) == {""}
    new = Role.objects.filter(code__in=(QCI, QM))
    assert {(r.code, r.name_fa, r.kind, r.status, r.matrix_version, r.provenance) for r in new} == {
        (c, n, "BUSINESS", "ACTIVE", "8.0", "MIGRATION_SEED") for c, n in M.ROLES.items()
    }
    # the two new roles hold nothing outside quality; no user holds them (DEC-003)
    assert (
        not RolePermission.objects.filter(role__in=new)
        .exclude(permission__action__startswith="quality.")
        .exists()
    )
    assert not RoleAssignment.objects.filter(role__in=new).exists()
    assert dict(
        Role.objects.filter(code__in=M.PREVIOUS_VERSIONS).values_list("code", "matrix_version")
    ) == dict.fromkeys((OWNER, QAI, CM, OPERATOR), "8.0")


@pytest.mark.django_db
def test_the_v60_grants_of_the_material_inspector_are_unchanged() -> None:
    held = RolePermission.objects.filter(role__code=QAI).exclude(permission__action__startswith="quality.")
    assert set(held.values_list("permission_id", flat=True)) == {
        a for a, roles in V60.GRANTS.items() if QAI in roles
    }


@pytest.mark.django_db
def test_the_owner_gets_no_quality_decision_and_an_active_role_is_frozen() -> None:
    assert not {a for a in policy.OWNER_BA_ACTIONS if a.startswith("quality.")}
    tech = Role.objects.create(code="syn_tech_role8", name_fa="نقش فنی ساختگی", kind="TECHNICAL")
    for role, action, rule in (
        (tech, "quality.ncr.close", "ck_role_technical_no_business_approval"),
        (Role.objects.get(code=OWNER), "quality.grade.approve", "ck_role_permission_draft_only"),
        (Role.objects.get(code=QCI), "quality.defect.approve", "ck_role_permission_draft_only"),
    ):
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")


# ------------------------------------------------------------------------------------------- HTTP grid
ALL_ROLES = (*M.PREVIOUS_VERSIONS, *M.ROLES)
# roles of the earlier phases that got nothing here: one user with all of them
NO_CELL = "every other role"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", [*ALL_ROLES, NO_CELL])
def test_every_role_reaches_exactly_the_operations_of_its_cells(role: str, settings: Any) -> None:
    settings.ALEEKHAN_INTERNAL_CIDRS = INTERNAL_CIDRS  # inside the network only the step-up asks for MFA
    if role == NO_CELL:
        others = Role.objects.filter(status="ACTIVE").exclude(code__in=ALL_ROLES)
        assert others.count() >= 20
        codes, held = tuple(others.values_list("code", flat=True)), set()
    else:
        codes, held = (role,), HELD[role]
    user = with_roles(*codes)
    fresh, stale = session_client(user), session_client(user, mfa=False)
    allowed = 0
    for path, method, op in OPS:
        op_id, mine = op["operationId"], op["x-aleekhan-permission"] in held
        r = _call(fresh, path, method, **if_match(1))
        if mine:
            assert r.status_code not in (401, 403, 500), (op_id, r.content)
        else:
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (op_id, r.content)
        oc.validate_response(path, method, r)
        allowed += mine
        r = _call(stale, path, method, **if_match(1))
        if mine and op.get("x-aleekhan-mfa-step-up"):
            assert (r.status_code, code(r)) == (401, "MFA_REQUIRED"), (op_id, r.content)
        elif mine:
            assert r.status_code not in (401, 403, 500), (op_id, r.content)
        else:
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (op_id, r.content)
        oc.validate_response(path, method, r)
    assert allowed == sum(op["x-aleekhan-permission"] in held for _p, _m, op in OPS)
    assert (allowed > 0) is (role != NO_CELL)


# --------------------------------------------------------------------------------- people, not only roles
def _refusal(fn: Any) -> tuple[str, list[str]]:
    with pytest.raises(AleekhanError) as exc:
        fn()
    return str(exc.value.code), [e.code for e in exc.value.errors]


@pytest.mark.django_db
def test_one_person_with_both_roles_never_decides_on_his_own_record() -> None:
    both, manager = holder(QAI, QM), holder(QM)
    out = grades.propose_grade(
        both.caller,
        code="A",
        name_fa=f8.NOTE,
        applies_to="PRODUCT",
        rank=2,
        idempotency_key=uuid.uuid4(),
    )
    body = out.as_body()
    args = {"note": f8.NOTE, "expected_version": body["row_version"]}

    def approve(who: Any) -> Any:
        return grades.approve_grade(who.caller, uuid.UUID(body["id"]), **args, idempotency_key=uuid.uuid4())

    assert _refusal(lambda: approve(both)) == ("SELF_APPROVAL_FORBIDDEN", ["APPROVER_IS_MAKER"])
    assert _refusal(lambda: approve(holder(QAI))) == ("ACCESS_DENIED", [])
    assert approve(manager).as_body()["state"] == "APPROVED"


@pytest.mark.django_db
def test_an_operator_reports_and_sees_only_his_own_reports() -> None:
    one, two, inspector = holder(OPERATOR), holder(OPERATOR), holder(QCI)
    mine = defects.create_defect_report(
        one.caller, description_fa=f8.NOTE, idempotency_key=uuid.uuid4()
    ).as_body()["id"]
    assert [str(r.pk) for r in reads.list_records(one.caller, "defect_report")] == [mine]
    assert list(reads.list_records(two.caller, "defect_report")) == []
    assert [str(r.pk) for r in reads.list_records(inspector.caller, "defect_report")] == [mine]
    assert _refusal(lambda: reads.list_records(one.caller, "ncr"))[0] == "ACCESS_DENIED"


# ------------------------------------------------------------------------------------------- reverse
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_the_reverse_restores_matrix_v60_and_forward_the_same_rows() -> None:
    def cells() -> set[tuple[Any, ...]]:
        return set(
            _rows(
                "SELECT r.code, g.permission_action, g.grant_mode, g.max_sensitivity "
                "FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id"
            )
        )

    assert _leaf() == names.HEAD
    schema, catalogue, before = _snapshot(), _catalogue(), cells()
    try:
        _migrate((names.APP, names.ROLLBACK_GUARD))
        assert names.MATRIX not in _applied() and names.ROLLBACK_GUARD in _applied()
        assert _catalogue() == names.without_v80(catalogue)
        assert cells() == {c for c in before if not c[1].startswith("quality.")}
        versions = {c: v for c, _k, _s, v in _catalogue()["roles"] if c in M.PREVIOUS_VERSIONS}
        assert versions == {OWNER: "6.0", QAI: "6.0", CM: "6.0", OPERATOR: "1.0"}
        # the guards are on again
        assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), cells()) == (schema, catalogue, before)
    assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
@pytest.mark.parametrize(("role", "ended"), [(QCI, False), (QM, False), (QM, True)])
def test_the_reverse_is_refused_while_a_new_role_has_an_assignment(role: str, ended: bool) -> None:
    assert_throwaway_test_db(connection.settings_dict, django_settings.ALEEKHAN_ENV)
    who = holder(role)
    if ended:
        RoleAssignment.objects.filter(role__code=role, user=who.user).update(
            status="REVOKED", revoked_at=Now(), revoked_by=who.user, revoke_reason=f8.NOTE
        )
    try:
        with pytest.raises(RuntimeError, match=rf"PHASE08_MATRIX_ROLLBACK_REFUSED: .*{role}"):
            _migrate(P06_HEAD)
        assert set(names.MIGRATIONS) <= _applied()
        assert set(Role.objects.filter(code__in=M.ROLES).values_list("code", flat=True)) == {QCI, QM}
        assert RoleAssignment.objects.filter(role__code=role, user=who.user).count() == 1
    finally:
        _migrate(_leaf())
    assert _leaf() == names.HEAD
