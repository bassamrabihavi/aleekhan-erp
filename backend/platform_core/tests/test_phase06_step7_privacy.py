"""PHASE_06 / 06.7 privacy and permission tests (gaps left by the 06.2 matrix tests and the 06.4 HTTP grid).
Real session authentication, real PostgreSQL, synthetic users and data only («داده ساختگی»; DEC-046,
DEC-060).

1. Matrix v6.0 (DEC-094 APPROVED) is the seed: on the migrated database every seeded role holds exactly its
   section-14 column of the 37 PHASE_06 permissions minus the WITHHELD ones (06.8: matrix v6.1 = 0060 granted
   warehouse.issue.post / warehouse.opening.post, matrix v6.2 = 0061 warehouse.receipt.post and the new
   38th row warehouse.gap.cancel for warehouse_manager only, DEC-098 (a); two stay WITHHELD); each of the
   five roles
   created by v6.0 (``warehouse_officer``, ``warehouse_manager``, ``qa_inspector``, ``supply_manager``,
   ``data_integration_officer``) is pinned independently of migration 0054; MFA / BA / SoD flags equal
   ``0054.PERMISSIONS``.
2. Route parity (reverse of the 06.4 test): every routed path / method under ``/warehouse/``, ``/qa/``,
   ``/supply/``, ``/integration/`` is an implemented contract operation (no unlisted route skips the grid).
3. HTTP allow / deny for the roles the 06.4 grid (12 roles) does not walk: every implemented PHASE_06
   operation answers 403 ``ACCESS_DENIED`` (no other role holds a PHASE_06 permission); together with 06.4:
   every seeded role x every operation.
4. WITHHELD: every operation behind the two still WITHHELD permissions of matrix v6.2 answers 403 to every
   role of its section-14 cell (QA release: DEC-143, the PHASE_08 quality_manager role; the requirement run
   has no routed operation - startRequirementRun stays PLANNED).
5. Fresh MFA over HTTP: every MFA-flagged operation answers 401 ``MFA_REQUIRED`` to every holder whose session
   has no fresh MFA verification.
6. Four eyes over HTTP, by one person who holds both duties: the proposer of an import-profile revision who
   also holds the approval (``data_integration_officer`` + ``warehouse_manager``) is refused
   ``APPROVER_IS_MAKER``; the counter of a cycle count who also holds the approval is refused
   ``COUNT_APPROVER_IS_COUNTER``. Nothing changes.
7. Field-level privacy: the expected / variance figures of a blind count are null for every reader without
   ``warehouse.count.approve``; raw cells (formula text) only for ``integration.raw_cell.read`` holders while
   every other import reader sees the staging rows without a formula; the ``IGNORED_SENSITIVE`` price column
   of a Rahkaran workbook is never stored anywhere (every public table, every response, the log records).
"""

from __future__ import annotations

import hashlib
import logging
from importlib import import_module
from typing import Any

import pytest
from django.db.models.functions import Now

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import holder
from platform_core.documents.models import DocumentRevision
from platform_core.identity.models import Permission, RolePermission
from platform_core.integration.phase06_models import ImportProfileRevision
from platform_core.warehouse.models import CycleCount, StockLedgerEntry

from . import openapi_contract as oc
from . import phase06_world as w
from .authz_urls import production_routes
from .phase01_api import body, code, get, idem, if_match, post, session_client, with_roles
from .phase06_world import People
from .phase08_names import V80
from .phase08_names import holders as holders_on_top
from .test_api_phase06_contract import (
    ALL_OPS,
    GRANTS,
    GRID_ROLES,
    MFA_PERMISSIONS,
    PREFIXES,
    _probe,
    _template,
)
from .test_phase03_step7_pii import _tables

_SEED = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
_V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
_V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
_V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
_V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
_V62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")

ROLES: tuple[str, ...] = tuple(
    sorted({*_SEED.ROLES, *_V20.ROLES, *_V30.ROLES, *_V40.ROLES, *_V50.ROLES, *_V60.ROLES, *V80.ROLES})
)
# 06.8 final wiring: matrix v6.2 (0061) adds warehouse.gap.cancel (DEC-098 (a), warehouse_manager only)
ACTIONS = frozenset(_V60.PERMISSIONS) | frozenset(_V62.NEW_PERMISSIONS)
WITHHELD = frozenset(_V62.STILL_WITHHELD)  # 06.8: v6.1 (0060) + v6.2 (0061, receipt) granted the others
GAP_ROLES: tuple[str, ...] = tuple(r for r in ROLES if r not in GRID_ROLES)
WH = "/warehouse"
IN = "/integration"

# section 14 of docs/security/PERMISSION_MATRIX_DRAFT.md, the five roles created by matrix v6.0, pinned by
# hand
# (WITHHELD cells included: the column, not the grant)
_WH_COMMON = {
    "warehouse.snapshot.read",
    "integration.import.read",
    "integration.reconciliation.read",
    "integration.reconciliation.manage",
    "warehouse.stock.read",
    "warehouse.location.manage",
    "warehouse.receipt.post",
    "warehouse.stock.move",
    "warehouse.issue.post",
    "warehouse.count.manage",
    "qa.material_hold.read",
    "qa.material_hold.apply",
    "warehouse.reservation.read",
    "warehouse.reservation.request",
    "warehouse.reservation.confirm",
    "warehouse.gap.read",
    "warehouse.gap.manage",
    "warehouse.gap.close",
    "supply.requisition.read",
    "supply.order.read",
}
NEW_ROLE_COLUMNS: dict[str, set[str]] = {
    "warehouse_officer": set(_WH_COMMON),
    "warehouse_manager": _WH_COMMON
    | {
        "warehouse.snapshot.account",
        "integration.import_profile.approve",
        "integration.raw_cell.read",
        "integration.reconciliation.signoff",
        "warehouse.opening.post",
        "warehouse.count.approve",
        "warehouse.gap.cancel",  # v6.2 (0061, DEC-098 (a))
        "supply.supplier.read",
        "supply.requisition.manage",
        "supply.requirement.read",
    },
    "qa_inspector": {
        "integration.reconciliation.read",
        "warehouse.stock.read",
        "qa.material_hold.read",
        "qa.material_hold.apply",
        "qa.material_hold.release",
        "qa.material_grade.set",
    },
    "supply_manager": {
        "warehouse.snapshot.read",
        "warehouse.stock.read",
        "warehouse.gap.read",
        "supply.supplier.read",
        "supply.supplier.manage",
        "supply.requisition.read",
        "supply.requisition.approve",
        "supply.order.read",
        "supply.order.manage",
        "supply.requirement.read",
    },
    "data_integration_officer": {
        "warehouse.snapshot.read",
        "integration.import.read",
        "integration.import.upload",
        "integration.import_profile.manage",
        "integration.raw_cell.read",
        "integration.reconciliation.read",
        "integration.reconciliation.manage",
        "warehouse.stock.read",
    },
}


def _column(role: str) -> set[str]:
    """The section-14 cell of ``role`` (0054) plus the v6.2 catalogue row of 0061 (DEC-098 (a))."""
    return {a for a, codes in {**_V60.MATRIX, **_V62.NEW_GRANTS}.items() if role in codes}


# ------------------------------------------------------------------------------- 1. matrix == the seed
def test_scope_every_role_and_every_phase06_operation() -> None:
    assert len(ROLES) == 32, ROLES  # with the two of matrix v8.0
    assert set(GRID_ROLES) <= set(ROLES) and len(GAP_ROLES) == 19, GAP_ROLES
    assert set(_V60.ROLES) == set(NEW_ROLE_COLUMNS)
    assert len(ALL_OPS) == 69  # 06.8 GAP allocation: + allocateGapReceipt, listGapReceiptCandidates
    assert {op["x-aleekhan-permission"] for _p, _m, op in ALL_OPS} <= ACTIONS


def test_the_five_v60_roles_hold_exactly_their_section_14_column() -> None:
    for role, column in NEW_ROLE_COLUMNS.items():
        assert _column(role) == column, (role, sorted(_column(role) ^ column))
    # separation of duty across the five columns (Gate d, STATE_EVENT l.26, DEC-032)
    assert not NEW_ROLE_COLUMNS["supply_manager"] & {"warehouse.receipt.post", "warehouse.stock.move"}
    assert "qa.material_hold.release" not in NEW_ROLE_COLUMNS["warehouse_manager"]
    assert "integration.import.upload" not in NEW_ROLE_COLUMNS["warehouse_manager"]
    approvals = {a for a, v in _V60.PERMISSIONS.items() if v[2]}
    assert not NEW_ROLE_COLUMNS["data_integration_officer"] & approvals  # uploads, never approves
    assert not NEW_ROLE_COLUMNS["warehouse_officer"] & approvals  # counts / posts, never approves
    # DEC-098 (a): the officer closes a GAP covered by receipts, only the manager cancels one
    assert "warehouse.gap.close" in NEW_ROLE_COLUMNS["warehouse_officer"]
    assert "warehouse.gap.cancel" not in NEW_ROLE_COLUMNS["warehouse_officer"]


@pytest.mark.django_db
def test_migrated_phase06_grants_and_flags_equal_the_seed_constant() -> None:
    rows = RolePermission.objects.filter(permission__action__in=ACTIONS).values_list(
        "role__code", "permission__action"
    )
    db: dict[str, set[str]] = {r: set() for r in ROLES}
    for role, action in rows:
        db[role].add(action)
    cells = holders_on_top({a: {r for r in ROLES if a in _column(r) - WITHHELD} for a in ACTIONS})
    expected = {r: {a for a, held in cells.items() if r in held} for r in ROLES}
    assert db == expected
    for role, column in NEW_ROLE_COLUMNS.items():
        taken = {a for r, a in V80.TAKEN if r == role}  # matrix v8.0: the lot grade
        assert db[role] == column - WITHHELD - taken, role
    extra = {
        (rp.permission_id, rp.role.code) for rp in RolePermission.objects.filter(permission__in=WITHHELD)
    }
    assert extra == {("qa.material_hold.release", "quality_manager")}  # DEC-143, matrix v8.0
    flags = {
        p.action: (p.mfa_step_up, p.business_approval, p.maker_checker)
        for p in Permission.objects.filter(action__in=ACTIONS)
    }
    assert flags == {
        a: (mfa, ba, sod) for a, (_d, mfa, ba, sod) in {**_V60.PERMISSIONS, **_V62.NEW_PERMISSIONS}.items()
    }
    # technical / unrelated roles hold no PHASE_06 permission; the owner posts nothing (DEC-003)
    for role in ("employee", "it_ops", "security_auditor", "toolroom_keeper"):
        assert db[role] == set(), role
    assert not db["owner_admin"] & {
        "warehouse.receipt.post",
        "warehouse.stock.move",
        "warehouse.issue.post",
        "warehouse.count.manage",
        "integration.import.upload",
        "qa.material_hold.release",
        "qa.material_grade.set",
    }


# ------------------------------------------------------------ 2. route parity + the roles 06.4 does not walk
def test_every_routed_phase06_path_and_method_is_an_implemented_contract_operation() -> None:
    planned = oc.planned_paths()
    contract = {(p, m) for p, m, _op in oc.operations() if p.startswith(PREFIXES) and p not in planned}
    routed: set[tuple[str, str]] = set()
    for route, view in production_routes():
        path = _template(route).removeprefix("api/v1")
        if not path.startswith(PREFIXES):
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            if hasattr(view, method):
                routed.add((path, method))
    assert routed == contract, (sorted(routed - contract), sorted(contract - routed))
    assert {(p, m) for p, m, _op in ALL_OPS} <= routed


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GAP_ROLES)
def test_every_other_role_is_refused_every_phase06_operation(role: str) -> None:
    c = session_client(with_roles(role))
    assert not {a for a, roles in GRANTS.items() if role in roles}
    for path, method, op in ALL_OPS:
        r = _probe(c, path, method)
        assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (role, op["operationId"], r.status_code)
        oc.validate_response(path, method, r)


# ------------------------------------------------------------------------------------- 4. WITHHELD
WITHHELD_CASES = [
    (path, method, op, role)
    for path, method, op in ALL_OPS
    if op["x-aleekhan-permission"] in WITHHELD
    for role in sorted(_V60.MATRIX[op["x-aleekhan-permission"]])
]


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_withheld_operations_are_refused_to_every_role_of_their_cell() -> None:
    ops = {op["operationId"] for _p, _m, op, _r in WITHHELD_CASES}
    assert ops == {"releaseQualityHold"}  # the requirement run's only operation is PLANNED (not routed)
    assert not ops & {"postOpeningBalance", "issueSeparation", "postMaterialReturn"}  # granted by v6.1
    assert "postMaterialReceipt" not in ops  # granted by v6.2
    clients: dict[str, Any] = {}
    for path, method, op, role in WITHHELD_CASES:
        c = clients.setdefault(role, session_client(with_roles(role)))
        r = _probe(c, path, method)
        assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (role, op["operationId"], r.status_code)
        oc.validate_response(path, method, r)


# ------------------------------------------------------------------------------- 5. fresh MFA over HTTP
MFA_CASES = [
    (path, method, op, role)
    for path, method, op in ALL_OPS
    if op["x-aleekhan-permission"] in MFA_PERMISSIONS
    for role in sorted(GRANTS[op["x-aleekhan-permission"]])
]
MFA_HOLDERS = sorted({h for *_x, h in MFA_CASES})


def test_every_mfa_operation_has_holders_and_the_contract_flag() -> None:
    assert MFA_HOLDERS == ["owner_admin", "quality_manager", "warehouse_manager"]  # DEC-143
    for _p, _m, op, _h in MFA_CASES:
        assert op.get("x-aleekhan-mfa-step-up") is True, op["operationId"]
    # none is withheld: v6.1 granted the opening, v8.0 the QA release
    assert {
        op["x-aleekhan-permission"]
        for _p, _m, op in ALL_OPS
        if op["x-aleekhan-permission"] in MFA_PERMISSIONS
    } - {op["x-aleekhan-permission"] for _p, _m, op, _h in MFA_CASES} == set()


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


# ------------------------------------------------------------------- 6. four eyes over HTTP, one person
@pytest.fixture
def p() -> People:
    ensure_migration_seeds()
    w.catalogue()
    return w.people()


def _refused(r: Any, tpl: str, status: int, top: str, reason: str) -> None:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:500])
    assert reason in [e["code"] for e in body(r)["errors"]], body(r)
    oc.validate_response(tpl, "post", r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_one_person_with_both_duties_never_approves_his_own_profile_revision_or_count(p: People) -> None:
    _known, unit = w.stock_material()
    both = holder("data_integration_officer", "warehouse_manager")
    c = session_client(both.user)
    PR = f"{IN}/import-profiles"
    prof = post(
        c,
        PR,
        {"code": "syn_both_67", "name_fa": "پروفایل ساختگی", "target": "RAHKARAN_STOCK_SNAPSHOT"},
        **idem(),
    )
    assert prof.status_code == 201, prof.content[:300]
    rev = post(
        c,
        f"{PR}/{body(prof)['import_profile_id']}/revisions",
        {
            "sheet_name": w.SHEET,
            "header_row": 2,
            "header_mappings": w.mapping(),
            "unit_declarations": [{"source_label": w.UNIT_LABEL, "uom": unit.code}],
            "change_reason": "نگاشت ساختگی",
        },
        **idem(),
    )
    assert rev.status_code == 201, rev.content[:300]
    rv = body(rev)
    AP = f"{IN}/import-profile-revisions/{{import_profile_revision_id}}/approve"
    r = post(
        c,
        f"{IN}/import-profile-revisions/{rv['import_profile_revision_id']}/approve",
        {},
        **if_match(rv["row_version"]),
    )
    _refused(r, AP, 403, "SELF_APPROVAL_FORBIDDEN", "APPROVER_IS_MAKER")
    assert ImportProfileRevision.objects.get(pk=rv["import_profile_revision_id"]).status == "PROPOSED"
    # a blind count started by an officer, its line recorded by a manager: the counter never approves it
    lt, loc, _e = f6.received_lot("5", by=p.who.user)
    officer, mgr = session_client(p.who.user), session_client(p.whm.user)
    cc = post(
        officer,
        f"{WH}/cycle-counts",
        {"kind": "CYCLE", "scope_location_id": str(loc.pk), "blind": True},
        **idem(),
    )
    assert cc.status_code == 201, cc.content[:300]
    cid = body(cc)["cycle_count_id"]
    line = {
        "material_id": str(lt.material_id),
        "material_lot_id": str(lt.pk),
        "location_id": str(loc.pk),
        "counted_qty": "4",
        "uom": lt.uom_id,
    }
    r = post(mgr, f"{WH}/cycle-counts/{cid}/lines", line, **idem())
    assert r.status_code == 201, r.content[:300]
    r = post(officer, f"{WH}/cycle-counts/{cid}/submit", None, **if_match(int(r["ETag"].strip('"'))))
    assert r.status_code == 200, r.content[:300]
    before = StockLedgerEntry.objects.count()
    AC = f"{WH}/cycle-counts/{{cycle_count_id}}/approve"
    r = post(mgr, f"{WH}/cycle-counts/{cid}/approve", {}, **if_match(body(r)["row_version"]))
    _refused(r, AC, 403, "SELF_APPROVAL_FORBIDDEN", "COUNT_APPROVER_IS_COUNTER")
    assert CycleCount.objects.get(pk=cid).status == "SUBMITTED"
    assert StockLedgerEntry.objects.count() == before  # no adjustment posted


# ---------------------------------------------------------------------------------- 7. field-level privacy
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_blind_count_figures_only_for_the_count_approvers(p: People) -> None:
    lt, loc, _e = f6.received_lot("5", by=p.who.user)
    c = session_client(p.who.user)
    cc = post(
        c, f"{WH}/cycle-counts", {"kind": "CYCLE", "scope_location_id": str(loc.pk), "blind": True}, **idem()
    )
    cid = body(cc)["cycle_count_id"]
    line = {
        "material_id": str(lt.material_id),
        "material_lot_id": str(lt.pk),
        "location_id": str(loc.pk),
        "counted_qty": "4",
        "uom": lt.uom_id,
    }
    r = post(c, f"{WH}/cycle-counts/{cid}/lines", line, **idem())
    r = post(c, f"{WH}/cycle-counts/{cid}/submit", None, **if_match(int(r["ETag"].strip('"'))))
    assert r.status_code == 200, r.content[:300]
    readers = sorted(GRANTS["warehouse.stock.read"])
    approvers = GRANTS["warehouse.count.approve"]
    assert approvers == {"owner_admin", "warehouse_manager"}
    CG, CC = f"{WH}/cycle-counts/{{cycle_count_id}}", f"{WH}/cycle-counts"
    for role in readers:
        rc = session_client(with_roles(role))
        one = get(rc, f"{WH}/cycle-counts/{cid}")
        assert one.status_code == 200, (role, one.status_code)
        oc.validate_response(CG, "get", one)
        many = get(rc, CC)
        oc.validate_response(CC, "get", many)
        listed = next(x for x in body(many)["items"] if x["cycle_count_id"] == cid)
        for got in (body(one), listed):
            ln = got["lines"][0]
            if role in approvers:
                assert (ln["expected_qty"], ln["variance_qty"]) == ("5", "-1"), (role, ln)
            else:
                assert (ln["expected_qty"], ln["variance_qty"]) == (None, None), (role, ln)
            assert ln["counted_qty"] == "4"


PRICE = "98765.4321"  # a synthetic sentinel in the IGNORED_SENSITIVE price column


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_raw_cells_only_for_raw_readers_and_the_price_column_is_never_stored(
    p: People, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    from platform_core.api.phase06 import import_views

    from .test_phase06_integration import _approved_profile

    caplog.set_level(logging.DEBUG)
    known, unit = w.stock_material()
    _approved_profile(p, unit.code)
    rev = ImportProfileRevision.objects.get(status="APPROVED")
    content = w.synthetic_stock_workbook(
        [[known.code, "نام ساختگی", w.UNIT_LABEL, "SYN-ST", 5, 3, 2, ("=", 6), float(PRICE)]]
    )
    sha = hashlib.sha256(content).hexdigest()
    doc = revision(
        document(p.dio.user),
        p.dio.user,
        obj=stored_object(sha256=sha, size=len(content)),
        upload_type_id="xlsx",
        original_name="syn.xlsx",
    )
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    monkeypatch.setattr(import_views, "load_document_bytes", lambda _rev: content)
    B = f"{IN}/import-batches"
    data = {
        "import_profile_revision_id": str(rev.pk),
        "document_revision_id": str(doc.pk),
        "expected_sha256": sha,
        "source_as_of": "2030-01-05T06:00:00Z",
    }
    r = post(session_client(p.dio.user), B, data, **idem())
    assert r.status_code == 201, r.content[:300]
    bid = body(r)["import_batch_id"]
    sid = body(r)["source_snapshot_id"]
    w.open_rules(monkeypatch, "DEC-015", "DEC-101")
    RC = f"{B}/{{import_batch_id}}/raw-cells"
    SR = f"{B}/{{import_batch_id}}/staging-rows"
    responses: list[str] = []
    for role in sorted(GRANTS["integration.import.read"] | GRANTS["integration.raw_cell.read"]):
        c = session_client(with_roles(role))
        rows = get(c, f"{B}/{bid}/staging-rows")
        assert rows.status_code == 200, (role, rows.status_code)
        oc.validate_response(SR, "get", rows)
        assert "formula" not in rows.content.decode("utf-8"), role
        cells = get(c, f"{B}/{bid}/raw-cells", {"limit": 100})
        oc.validate_response(RC, "get", cells)
        if role in GRANTS["integration.raw_cell.read"]:
            assert cells.status_code == 200, (role, cells.status_code)
            formulas = [x["formula_text"] for x in body(cells)["items"] if x["formula_text"]]
            assert formulas == ["=E3+F3-G3"], (role, formulas)
        else:
            assert cells.status_code == 403 and code(cells) == "ACCESS_DENIED", (role, cells.status_code)
        responses += [rows.content.decode("utf-8"), cells.content.decode("utf-8")]
        for url in (f"{B}/{bid}", f"{WH}/source-snapshots/{sid}/lines", f"{B}/{bid}/findings"):
            got = get(c, url)
            responses.append(got.content.decode("utf-8"))
    assert set(GRANTS["integration.raw_cell.read"]) == {
        "owner_admin",
        "warehouse_manager",
        "data_integration_officer",
    }
    # the price column: no cell, staging field, snapshot line, audit / outbox row, response or log record
    tables = _tables()
    assert any("=E3+F3-G3" in text for text in tables.values())  # the scan reads the stored cells
    found = sorted(t for t, text in tables.items() if PRICE in text)
    assert found == [], found
    assert not any(PRICE in x for x in responses)
    logs = "\n".join(f"{rec.getMessage()} {rec.__dict__}" for rec in caplog.records)
    assert PRICE not in logs
    header = w.HEADERS[-1]
    assert header not in tables["integration_source_cell"]
