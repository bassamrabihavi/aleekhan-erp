"""PHASE_04 / 04.2 schema contract: tables, names, CHECK / UNIQUE / FK / trigger guards and the
non-sensitive seed of migrations 0039-0041. Synthetic data only (``phase04_factories``): no real Rahkaran item
code, material name, unit list, colour, waste rate, route, template or time.

Acceptance touched at DB level: BOM-01 (unbounded rows per role), BOM-02 (tree, one root, no cycle), OPC-01
(self loop and cycle refused), TIME-02 (separate durations), INV-04-01..16 (docs/discovery/DATA_TABLE.md
PHASE_04 section 8). The engine / API of 04.3 / 04.4 add the use cases, audit and outbox on top of these
guards.
"""

from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, connection, connections, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.engineering.bom_models import (
    BomLine,
    BomNode,
    BomRevision,
    MaterialRole,
    WasteRule,
    WasteRuleRevision,
)
from platform_core.engineering.models import DieRevision, JigRevision
from platform_core.engineering.opc_models import (
    OpcDependency,
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    ResourceClass,
)
from platform_core.engineering.time_models import (
    TimeObservation,
    TimeObservationCorrection,
    TimePolicy,
    TimeStandard,
    TimeStudy,
)
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission, User
from platform_core.integration.models import IntegrationSource
from platform_core.material.models import MaterialAlias, MaterialItem, MaterialUom, MaterialUomConversion

pytestmark = pytest.mark.django_db
GUARDS = import_module("platform_core.migrations.0040_phase04_db_guards")
SEED = import_module("platform_core.migrations.0041_phase04_seed_catalogue")
PHASE04_TABLES = list(GUARDS.PHASE04_TABLES)
TIME_TABLES = [t for t in PHASE04_TABLES if t.startswith("engineering_time_")]


@pytest.fixture
def phase04_tx(audit_cleanup: None) -> None:
    """Transactional tests: an earlier transactional test of the run may have flushed the migration seeds."""
    ensure_catalogue()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement (or the deferred check at the end of the block) is refused naming ``rule``."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


@contextmanager
def restricted(rule: str) -> Iterator[None]:
    """Refused by a trigger with SQLSTATE 23001 (restrict_violation), surfaced by Django as IntegrityError."""
    with refused(rule):
        yield


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _exec(sql: str, params: list[Any] | None = None) -> None:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])


def _style_rev(uom: str = "PIECE") -> Any:
    return f2.styled(uom=uom)[4]


def _people(n: int = 3) -> list[User]:
    return [user() for _ in range(n)]


# ---------------------------------------------------------------------------------------- structure
def test_phase04_tables_exist_with_owning_module_prefix() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert set(PHASE04_TABLES) <= tables
    assert all(t.startswith(("engineering_", "material_")) for t in PHASE04_TABLES)
    assert len(PHASE04_TABLES) == len(set(PHASE04_TABLES)) == 26


def test_phase04_constraint_and_index_names_follow_convention() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        (t, n)
        for n, t, k in _rows(
            "SELECT c.conname, t.relname, c.contype FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
            [PHASE04_TABLES],
        )
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [PHASE04_TABLES],
        )
        if not str(n).startswith(("ix_", "uq_"))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [PHASE04_TABLES],
        )
        if not str(n).startswith("trg_")
    ]
    assert bad == []


def test_phase04_every_fk_is_indexed_and_quantities_are_numeric() -> None:
    unindexed = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [PHASE04_TABLES],
    )
    assert unindexed == []
    types = _rows(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND column_name !~ '_uom_id$' AND column_name ~ "
        "'(qty|seconds|_min_per_|_calendar_min$|^quantity_|^waste_rate$|^factor$|^batch_size$)'",
        [PHASE04_TABLES],
    )
    assert types
    # never float; per-person seconds are an unnamed jsonb list (DEC-080), counts are integers
    assert {r[2] for r in types} <= {"numeric", "jsonb", "integer"}
    stamps = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND (column_name LIKE '%%\\_at' OR column_name LIKE '%%\\_utc' OR column_name = 'as_of')",
        [PHASE04_TABLES],
    )
    assert stamps == [("timestamp with time zone",)]


def test_inv_04_16_no_cost_price_or_salary_column_and_dec080_no_operator_identity() -> None:
    cols = _rows(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_name = ANY(%s)",
        [PHASE04_TABLES],
    )
    money = [
        c for c in cols if re.search(r"(^|_)(cost|price|salary|wage|rial|amount|tariff)(_|$)", str(c[1]))
    ]
    assert money == []
    # DEC-080 recommendation: count only - no operator / worker / person / employee reference in time tables
    identity = [
        c
        for c in cols
        if c[0] in TIME_TABLES
        and any(w in str(c[1]) for w in ("operator_id", "worker", "employee", "person_id"))
    ]
    assert identity == []
    obs_fks = _rows(
        "SELECT a.attname FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid "
        "AND a.attnum = ANY(c.conkey) WHERE c.contype = 'f' "
        "AND c.conrelid = 'engineering_time_observation'::regclass "
        "AND c.confrelid = 'platform_user'::regclass ORDER BY 1"
    )
    # only the platform users who record / request / decide - never the measured operator
    assert [r[0] for r in obs_fks] == [
        "created_by_id",
        "exclusion_decided_by_id",
        "exclusion_requested_by_id",
        "observer_id",
        "updated_by_id",
    ]


def test_material_codes_are_text_and_no_code14_column_in_phase04() -> None:
    rows = _rows(
        "SELECT table_name, column_name, data_type, character_maximum_length FROM information_schema.columns "
        "WHERE table_name = 'material_item' AND column_name IN ('code', 'code_namespace')"
    )
    assert {(r[1], r[2], r[3]) for r in rows} == {
        ("code", "character varying", 32),
        ("code_namespace", "character varying", 32),
    }


# ---------------------------------------------------------------------------------------- seed / matrix
def test_seed_is_the_seven_handoff_roles_and_two_disabled_sources() -> None:
    roles = list(MaterialRole.objects.order_by("sort_order").values_list("code", "provenance"))
    assert roles == [(code, "MIGRATION_SEED") for code, *_ in SEED.ROLES]
    assert [r[0] for r in roles] == [
        "MAIN_LEATHER",
        "EXTRA_LEATHER",
        "LINING",
        "BACKING",
        "HARDWARE",
        "ADHESIVE",
        "THREAD",
    ]
    sources = IntegrationSource.objects.filter(code__in=["legacy_bom_xlsx", "rahkaran_item_list_xlsx"])
    # seeded disabled by 0041; 04.6 (migration 0045) enables both: DEC-076 (a) item list import, DEC-031 (a)
    # legacy BOM dry run only (no apply policy) - still READ_ONLY
    assert {(s.code, s.policy_decision_id, s.is_enabled, s.direction) for s in sources} == {
        ("legacy_bom_xlsx", "DEC-031", True, "READ_ONLY"),
        ("rahkaran_item_list_xlsx", "DEC-076", True, "READ_ONLY"),
    }
    # nothing real is seeded: no unit, material, colour, waste rule, template, policy or standard
    for table in (
        "material_uom",
        "material_item",
        "engineering_colour",
        "engineering_waste_rule",
        "engineering_operation_template",
        "engineering_time_policy",
        "engineering_time_standard",
    ):
        assert _rows(f"SELECT count(*) FROM {table}") == [(0,)], table  # noqa: S608 - fixed table names


def test_dec074_matrix_v40_is_seeded_as_approved() -> None:
    """0042 (04.3): DEC-074 (a), APPROVED by the employer 2026-12-17 - the 25 PHASE_04 permissions with the
    section-12 flags, two new BUSINESS roles (no user, DEC-003), the grants exactly as the seed constants; the
    owner decides the six PHASE_04 approvals but never publishes a standard; nobody else TECHNICAL holds a
    PHASE_04 permission."""
    v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
    assert len(v40.PERMISSIONS) == 25
    for action, (_desc, mfa, ba, sod) in v40.PERMISSIONS.items():
        p = Permission.objects.get(action=action)
        assert (p.mfa_step_up, p.business_approval, p.maker_checker) == (mfa, ba, sod), action
        assert (p.matrix_version, p.decision_id) == ("4.0", "DEC-074"), action
        assert action.startswith(("material.", "engineering.")), action
    approvals = {a for a in v40.PERMISSIONS if a.endswith((".approve", ".publish"))}
    for a in approvals:
        assert v40.PERMISSIONS[a][1:] == (True, True, True), a  # MFA + BA + SoD
    assert v40.PERMISSIONS["engineering.time_observation.review"][1:] == (False, False, True)
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v40.ROLES))}
    # 0049 (DEC-084 = N5-1 (a) APPROVED) moved the re-used production_manager on to 5.0
    # and 0054 (DEC-094 = N6-1 (a) APPROVED) on to 6.0
    v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    # and 0062 (DEC-011 signed sheet, matrix v6.3) on to 6.3, 07.2 (DEC-112) on to 7.0
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
    # and 0064 (DEC-011 item 6, style time groups, matrix v6.4) on to 6.4
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    later = (
        {c: "5.0" for c in v50.PREVIOUS_VERSIONS}
        | {c: "6.0" for c in v60.PREVIOUS_VERSIONS}
        | dict.fromkeys(v63.ROLES, "6.3")
        | dict.fromkeys(v64.ROLES, "6.4")
        | dict.fromkeys(f7.migration("phase07_matrix_v70").PREVIOUS_VERSIONS, "7.0")
    )
    assert {c: (r.kind, r.status, r.matrix_version, r.decision_id) for c, r in roles.items()} == {
        c: ("BUSINESS", "ACTIVE", later.get(c, "4.0"), "DEC-074") for c in v40.ROLES
    }
    seeded: dict[str, set[str]] = {}
    for role, action in RolePermission.objects.filter(permission_id__in=list(v40.PERMISSIONS)).values_list(
        "role__code", "permission_id"
    ):
        seeded.setdefault(action, set()).add(role)
    # 0062 (matrix v6.3, DEC-011 item 5): the publication moved to planning_manager, who also reads
    effective = {a: set(codes) for a, codes in v40.GRANTS.items() if codes}
    for a, codes in v63.REVOKES.items():
        effective[a] -= set(codes)
    for a, codes in v63.GRANTS.items():
        effective[a] |= set(codes)
    assert seeded == effective
    owner = {a for a, codes in v40.GRANTS.items() if "owner_admin" in codes}
    assert "engineering.time_standard.publish" not in owner  # DEC-074 (a) APPROVED: owner never publishes
    assert seeded["engineering.time_standard.publish"] == {"planning_manager"}
    assert seeded["engineering.production_sheet.issue"] == {"planning_officer"}
    assert {a for a in owner if v40.PERMISSIONS[a][2]} == {
        "material.alias.approve",
        "material.uom_conversion.approve",
        "engineering.bom.approve",
        "engineering.opc.approve",
        "engineering.time_standard.approve",
        "engineering.time_policy.approve",
    }
    assert not RolePermission.objects.filter(
        role__code__in=["it_ops", "security_auditor", "employee"], permission_id__in=list(v40.PERMISSIONS)
    ).exists()
    assert not RoleAssignment.objects.filter(role__code__in=list(v40.ROLES)).exists()


# ---------------------------------------------------------------------------------------- BOM revision
def test_bom_revision_lineage_output_unit_and_one_approved_per_style_revision() -> None:
    maker, approver, _ = _people()
    sr = _style_rev()
    with refused("ck_engineering_bom_revision_output_uom"):  # DEC-058: a PIECE type never counts in PAIR
        f.bom_revision(sr, maker, output_uom_id="PAIR")
    shoe = _style_rev("PAIR")
    assert f.bom_revision(shoe, maker, output_uom_id="PAIR").output_uom_id == "PAIR"
    r1 = f.decide(BomRevision, f.bom_revision(sr, maker), maker, approver)
    with refused("ck_engineering_bom_revision_copy_source"):
        f.bom_revision(sr, maker, revision_no=2, origin="COPY", change_reason="synthetic copy")
    with refused("ck_engineering_bom_revision_import_source"):
        f.bom_revision(sr, maker, revision_no=2, origin="LEGACY_IMPORT", change_reason="synthetic import")
    other = f.bom_revision(_style_rev(), maker)
    with refused("ck_engineering_bom_revision_parent_same_style"):
        f.bom_revision(sr, maker, revision_no=2, parent_revision=other, change_reason="wrong parent")
    # DEC-078 rec.: a copy of a product base (another style's revision) keeps its lineage
    r2 = f.bom_revision(
        sr,
        maker,
        revision_no=2,
        parent_revision=r1,
        origin="COPY",
        copied_from_bom_revision=other,
        change_reason="synthetic change",
    )
    with refused("uq_engineering_bom_revision_one_approved"):
        f.decide(BomRevision, r2, maker, approver)
    with restricted("immutable_column"):
        BomRevision.objects.filter(pk=r2.pk).update(copied_from_bom_revision=r1)
    with restricted("immutable_column"):
        BomRevision.objects.filter(pk=r2.pk).update(style_revision=other.style_revision)
    with refused("ck_engineering_bom_revision_decided_by_other"):
        f.decide(BomRevision, f.bom_revision(_style_rev(), maker), maker, maker)


def test_inv_04_05_decided_bom_revision_and_its_children_are_frozen() -> None:
    maker, approver, _ = _people()
    unit = f.uom()
    rev = f.bom_revision(_style_rev(), maker, note="draft note")
    top = f.root(rev)
    part = f.node(top, unit)
    ln = f.line(part)
    f.decide(BomRevision, rev, maker, approver)
    with restricted("ck_engineering_bom_revision_frozen"):
        BomRevision.objects.filter(pk=rev.pk).update(note="changed after approval")
    with restricted("ck_engineering_bom_line_draft_only"):
        BomLine.objects.filter(pk=ln.pk).update(usage_location="changed")
    with restricted("ck_engineering_bom_line_draft_only"):
        f.line(part, order=2)
    with restricted("ck_engineering_bom_node_draft_only"):
        _exec("DELETE FROM engineering_bom_node WHERE id = %s", [part.pk])
    with restricted("is append-only: DELETE"):
        _exec("DELETE FROM engineering_bom_revision WHERE id = %s", [rev.pk])
    BomRevision.objects.filter(pk=rev.pk).update(status="SUPERSEDED")
    with restricted("terminal_immutable"):
        BomRevision.objects.filter(pk=rev.pk).update(status="APPROVED")


def test_draft_children_can_be_edited_and_deleted() -> None:
    maker = user()
    unit = f.uom()
    rev = f.bom_revision(_style_rev(), maker)
    part = f.node(f.root(rev), unit)
    ln = f.line(part)
    BomLine.objects.filter(pk=ln.pk).update(usage_location="synthetic usage")
    BomLine.objects.filter(pk=ln.pk).delete()
    BomNode.objects.filter(pk=part.pk).delete()
    assert not BomNode.objects.filter(pk=part.pk).exists()


# ---------------------------------------------------------------------------------------- BOM tree (BOM-02)
def test_bom_02_one_root_parent_in_same_revision_parts_are_leaves() -> None:
    maker = user()
    unit = f.uom()
    rev = f.bom_revision(_style_rev(), maker)
    top = f.root(rev)
    with refused("uq_engineering_bom_node_one_root"):
        f.root(rev, name_fa="ریشه دوم ساختگی")
    with refused("ck_engineering_bom_node_root"):  # the root is one output unit
        f.root(f.bom_revision(_style_rev(), maker), qty_per_parent=Decimal(2))
    with refused("ck_engineering_bom_node_root"):  # only a PRODUCT has no parent
        BomNode.objects.create(
            bom_revision=rev, node_kind="ASSEMBLY", name_fa="بی‌والد", qty_per_parent=1, qty_uom=unit
        )
    asm = f.node(top, unit, kind="ASSEMBLY", qty="2")
    part = f.node(asm, unit, qty="3")
    with refused("ck_engineering_bom_node_parent_not_part"):
        f.node(part, unit)
    other_top = f.root(f.bom_revision(_style_rev(), maker))
    with refused("ck_engineering_bom_node_parent_same_revision"):
        BomNode.objects.create(
            bom_revision=rev,
            parent_node=other_top,
            node_kind="PART",
            name_fa="x",
            qty_per_parent=1,
            qty_uom=unit,
        )
    with refused("ck_engineering_bom_node_qty_pos"):
        f.node(asm, unit, qty="0")
    with refused("ck_engineering_bom_node_part_fields"):
        f.node(top, unit, kind="ASSEMBLY", cut_qty_per_unit=2)
    with refused("uq_engineering_bom_node_sibling_name"):
        f.node(asm, unit, name_fa=part.name_fa)
    with restricted("immutable_column"):  # re-parenting would allow a cycle: the parent never changes
        BomNode.objects.filter(pk=asm.pk).update(parent_node=part)
    with refused("ck_engineering_bom_node_pattern_dxf"):
        f.node(asm, unit, pattern_dxf_artifact=f3.dxf_artifact(maker, purpose="DIE"))
    assert (
        f.node(asm, unit, pattern_dxf_artifact=f3.dxf_artifact(maker, purpose="PATTERN")).node_kind == "PART"
    )


# ---------------------------------------------------------------------------------------- BOM lines (BOM-01)
@pytest.mark.parametrize("count", [0, 1, 5, 10, 12])
def test_bom_01_any_number_of_lines_per_role(count: int) -> None:
    maker = user()
    part = f.node(f.root(f.bom_revision(_style_rev(), maker)), f.uom())
    for i in range(1, count + 1):
        f.line(part, "EXTRA_LEATHER", i)
    assert BomLine.objects.filter(node=part, role_id="EXTRA_LEATHER").count() == count


def test_bom_line_slot_unique_deferrable_and_same_material_twice_allowed() -> None:
    maker = user()
    unit = f.uom("AREA")
    mat = f.material(unit)
    part = f.node(f.root(f.bom_revision(_style_rev(), maker)), f.uom())
    a = f.line(part, "LINING", 1, material=mat, resolution="RESOLVED", usage_location="بدنه")
    b = f.line(part, "LINING", 2, material=mat, resolution="RESOLVED", usage_location="جیب")  # C-128 / QA 4
    with refused("uq_engineering_bom_line_slot"):
        f.line(part, "LINING", 1)
    with transaction.atomic():  # re-order: swap two display orders inside one transaction (deferred UNIQUE)
        BomLine.objects.filter(pk=a.pk).update(display_order=2)
        BomLine.objects.filter(pk=b.pk).update(display_order=1)
    assert BomLine.objects.get(pk=a.pk).display_order == 2


def test_bom_line_quantities_waste_source_and_resolution_checks() -> None:
    maker, approver, _ = _people()
    unit = f.uom("AREA")
    mat = f.material(unit)
    part = f.node(f.root(f.bom_revision(_style_rev(), maker)), f.uom())
    # INV-04-03: NULL = unknown, 0 = a real value; every quantity carries its unit
    assert f.line(part, order=1).net_qty is None
    assert f.line(part, order=2, net_qty=Decimal(0), qty_uom=unit).net_qty == 0
    with refused("ck_engineering_bom_line_net_qty_nonneg"):
        f.line(part, order=3, net_qty=Decimal("-0.1"), qty_uom=unit)
    with refused("ck_engineering_bom_line_qty_unit"):
        f.line(part, order=3, net_qty=Decimal("1.5"))
    # DEC-031 (a): waste has a source; no default; LINE needs a reason; UNKNOWN carries no value
    with refused("ck_engineering_bom_line_waste_source"):
        f.line(part, order=3, waste_rate=Decimal("0.05"))
    with refused("ck_engineering_bom_line_waste_source"):
        f.line(part, order=3, waste_rate=Decimal("0.05"), waste_source="LINE")
    with refused("ck_engineering_bom_line_waste_nonneg"):
        f.line(
            part, order=3, waste_rate=Decimal("-0.01"), waste_source="LINE", waste_reason="synthetic reason"
        )
    assert (
        f.line(part, order=3, waste_rate=Decimal(0), waste_source="LINE", waste_reason="synthetic").waste_rate
        == 0
    )
    role_rule = WasteRule.objects.create(scope_kind="ROLE", role_id="LINING", created_by=maker)
    draft_rule = WasteRuleRevision.objects.create(
        waste_rule=role_rule, revision_no=1, waste_rate=Decimal("0.08"), reason="synthetic", created_by=maker
    )
    with refused("ck_engineering_bom_line_waste_rule_approved"):
        f.line(part, order=4, waste_rule_revision=draft_rule, waste_rate=Decimal("0.08"), waste_source="RULE")
    f.decide(WasteRuleRevision, draft_rule, maker, approver)
    f.line(part, order=4, waste_rule_revision=draft_rule, waste_rate=Decimal("0.08"), waste_source="RULE")
    # INV-04-06: RESOLVED <=> material; a disputed material never resolves a line
    with refused("ck_engineering_bom_line_resolution_material"):
        f.line(part, order=5, resolution="RESOLVED")
    with refused("ck_engineering_bom_line_resolution_material"):
        f.line(part, order=5, material=mat, resolution="UNRESOLVED")
    with refused("ck_engineering_bom_line_material_evidence"):
        f.line(part, order=5, material_text_raw="")
    disputed = f.material(unit, status="DISPUTED")
    with refused("ck_engineering_bom_line_material_live"):
        f.line(part, order=5, material=disputed, resolution="RESOLVED")
    with refused("ck_engineering_bom_line_dxf_origin"):
        f.line(part, order=5, origin="PROPOSED_DXF")
    with refused("ck_engineering_bom_line_import_origin"):
        f.line(part, order=5, origin="PROPOSED_IMPORT")
    other_part = f.node(f.root(f.bom_revision(_style_rev(), maker)), f.uom())
    with refused("ck_engineering_bom_line_node_same_revision"):
        BomLine.objects.create(
            bom_revision_id=part.bom_revision_id,
            node=other_part,
            role_id="LINING",
            display_order=9,
            material_text_raw="x",
        )
    with restricted("immutable_column"):
        BomLine.objects.filter(bom_revision_id=part.bom_revision_id, display_order=1).update(
            origin="PROPOSED_DXF"
        )


def test_waste_rule_scope_reference_and_one_active_per_scope() -> None:
    maker = user()
    with refused("ck_engineering_waste_rule_scope_ref"):
        WasteRule.objects.create(scope_kind="ROLE", material_kind="LEATHER", created_by=maker)
    WasteRule.objects.create(scope_kind="MATERIAL_KIND", material_kind="LEATHER", created_by=maker)
    with refused("uq_engineering_waste_rule_scope_active"):
        WasteRule.objects.create(scope_kind="MATERIAL_KIND", material_kind="LEATHER", created_by=maker)
    with refused("ck_engineering_waste_rule_material_kind"):
        WasteRule.objects.create(scope_kind="MATERIAL_KIND", material_kind="GOLD", created_by=maker)


# ---------------------------------------------------------------------------------------- material master
def test_material_code_unique_among_live_items_disputed_duplicates_kept() -> None:
    unit = f.uom()
    a = f.material(unit, code="SYN-0001")
    with refused("uq_material_item_code_live"):
        f.material(unit, code="SYN-0001")
    f.material(unit, code="SYN-0001", status="DISPUTED")  # C-127: never merged
    with refused("ck_material_item_namespace"):
        f.material(unit, code_namespace="code14")
    with restricted("immutable_column"):
        MaterialItem.objects.filter(pk=a.pk).update(code="SYN-0002")
    with refused("ck_material_item_lifecycle"):
        f.material(unit, status="ACTIVE", code="SYN-0003")  # imports start unverified (or disputed)
    with restricted("is append-only: DELETE"):
        _exec("DELETE FROM material_item WHERE id = %s", [a.pk])


def test_material_alias_one_approved_meaning_decided_by_another_user() -> None:
    proposer, steward, _ = _people()
    unit = f.uom()
    m1, m2 = f.material(unit), f.material(unit)
    a1 = MaterialAlias.objects.create(
        alias_text_raw="سرزیپ \u06f5", alias_folded="سرزیپ 5", material=m1, created_by=proposer
    )
    with refused("ck_material_alias_decided_by_other"):
        MaterialAlias.objects.filter(pk=a1.pk).update(
            status="APPROVED", decided_by=proposer, decided_at=Now()
        )
    MaterialAlias.objects.filter(pk=a1.pk).update(status="APPROVED", decided_by=steward, decided_at=Now())
    a2 = MaterialAlias.objects.create(
        alias_text_raw="سرزیپ5", alias_folded="سرزیپ 5", material=m2, created_by=proposer
    )
    with refused("uq_material_alias_one_approved"):
        MaterialAlias.objects.filter(pk=a2.pk).update(status="APPROVED", decided_by=steward, decided_at=Now())
    with restricted("terminal_immutable"):
        MaterialAlias.objects.filter(pk=a1.pk).update(reason="later edit")


def test_inv_04_08_uom_conversion_groups_copied_cross_group_needs_material() -> None:
    proposer, steward, _ = _people()
    kg, ft2, g = f.uom("WEIGHT"), f.uom("AREA"), f.uom("WEIGHT")
    leather = f.material(ft2)

    def conv(frm: MaterialUom, to: MaterialUom, **over: Any) -> MaterialUomConversion:
        data: dict[str, Any] = {
            "from_uom": frm,
            "to_uom": to,
            "factor": Decimal("1000"),
            "basis_note": "synthetic factor",
            "created_by": proposer,
            "from_group": "COUNT",
            "to_group": "COUNT",  # faked: the trigger copies
        }
        data.update(over)
        return MaterialUomConversion.objects.create(**data)

    same = conv(kg, g)
    same.refresh_from_db()
    assert (same.from_group, same.to_group) == ("WEIGHT", "WEIGHT")
    with refused("ck_material_uom_conversion_cross_group_material"):
        conv(kg, ft2)
    cross = conv(kg, ft2, material=leather, factor=Decimal("12.5"))
    with refused("ck_material_uom_conversion_distinct"):
        conv(kg, kg)
    with refused("ck_material_uom_conversion_factor_pos"):
        conv(g, kg, factor=Decimal(0))
    with refused("ck_material_uom_conversion_decided_by_other"):
        MaterialUomConversion.objects.filter(pk=cross.pk).update(
            status="APPROVED", decided_by=proposer, decided_at=Now()
        )
    MaterialUomConversion.objects.filter(pk=cross.pk).update(
        status="APPROVED", decided_by=steward, decided_at=Now()
    )
    second = conv(kg, ft2, material=leather, factor=Decimal("13"))
    with refused("uq_material_uom_conversion_one_approved"):
        MaterialUomConversion.objects.filter(pk=second.pk).update(
            status="APPROVED", decided_by=steward, decided_at=Now()
        )
    with restricted("immutable_column"):
        MaterialUomConversion.objects.filter(pk=cross.pk).update(factor=Decimal("14"))
    with restricted("immutable_column"):  # the group of a unit never changes
        MaterialUom.objects.filter(pk=kg.pk).update(unit_group="AREA")


# ---------------------------------------------------------------------------------------- OPC DAG (OPC-01)
def test_opc_01_self_loop_cycle_and_cross_revision_edges_are_refused() -> None:
    maker = user()
    rev = f.opc_revision(_style_rev(), maker)
    a, b, c, d = (f.operation(rev, s) for s in ("10", "20", "30", "40"))
    with refused("ck_engineering_opc_dependency_no_self"):
        f.edge(a, a)
    f.edge(a, b)
    f.edge(b, c)
    f.edge(a, d)  # parallel branch: no edge between c and d
    with refused("ck_engineering_opc_dependency_acyclic"):
        f.edge(c, a)
    with refused("OPC_DEPENDENCY_CYCLE"):
        f.edge(b, a)
    with refused("uq_engineering_opc_dependency_edge"):
        f.edge(a, b)
    f.edge(d, c)  # a diamond is not a cycle
    other = f.operation(f.opc_revision(_style_rev(), maker), "10")
    with refused("ck_engineering_opc_dependency_same_revision"):
        OpcDependency.objects.create(opc_revision=rev, predecessor=a, successor=other)
    e = OpcDependency.objects.get(predecessor=a, successor=b)
    with restricted("immutable_column"):  # endpoints never move: INSERT is the only way to add a path
        OpcDependency.objects.filter(pk=e.pk).update(successor=c)


def test_opc_children_frozen_after_submit_and_resource_requirements() -> None:
    maker, approver, _ = _people()
    rev = f.opc_revision(_style_rev(), maker)
    op = f.operation(rev, "10", kind="MACHINE")
    machine = ResourceClass.objects.create(kind="MACHINE_CLASS", code="SYN_PRESS", label_fa="پرس ساختگی")
    with refused("uq_engineering_resource_class_code"):
        ResourceClass.objects.create(kind="MACHINE_CLASS", code="SYN_PRESS", label_fa="تکراری")
    die, die_rev = f3.approved_die(maker, approver)
    draft_die_rev = DieRevision.objects.create(
        die=die, revision_no=2, created_by=maker, change_reason="synthetic"
    )
    jig_rev = f3.approve_revision(
        JigRevision,
        f3.jig_revision(
            f3.jig(rev.style_revision, maker),
            maker,
            dxf_artifact=f3.dxf_artifact(maker, purpose="JIG"),
            pattern_dxf_artifact=f3.dxf_artifact(maker, purpose="PATTERN"),
        ),
        maker,
        approver,
    )
    with refused("ck_engineering_opc_resource_requirement_one_tool"):
        OpcResourceRequirement.objects.create(
            opc_revision=rev, operation=op, resource_class=machine, die_revision=die_rev, jig_revision=jig_rev
        )
    with refused("ck_engineering_opc_resource_requirement_tool_approved"):
        OpcResourceRequirement.objects.create(
            opc_revision=rev, operation=op, resource_class=machine, die_revision=draft_die_rev
        )
    OpcResourceRequirement.objects.create(
        opc_revision=rev, operation=op, resource_class=machine, die_revision=die_rev
    )
    other_rev = f.opc_revision(_style_rev(), maker)
    with refused("ck_engineering_opc_resource_requirement_same_revision"):
        OpcResourceRequirement.objects.create(opc_revision=other_rev, operation=op, resource_class=machine)
    with refused("ck_engineering_opc_operation_persons"):
        f.operation(rev, "20", min_persons=2, max_persons=1)
    f.decide(OpcRevision, rev, maker, approver, status="REJECTED")
    with restricted("ck_engineering_opc_operation_draft_only"):
        f.operation(rev, "30")
    with restricted("ck_engineering_opc_operation_draft_only"):
        OpcOperation.objects.filter(pk=op.pk).update(title_fa="changed")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_opc_01_two_concurrent_edges_cannot_close_a_cycle() -> None:
    maker = user()
    rev = f.opc_revision(_style_rev(), maker)
    a, b = f.operation(rev, "10"), f.operation(rev, "20")
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def insert(pred: OpcOperation, succ: OpcOperation) -> None:
        try:
            with transaction.atomic():
                barrier.wait(timeout=10)
                f.edge(pred, succ)
            outcomes.append("ok")
        except IntegrityError as exc:
            outcomes.append("cycle" if "OPC_DEPENDENCY_CYCLE" in str(exc) else f"other: {exc}")
        finally:
            connections.close_all()

    threads = [threading.Thread(target=insert, args=pair) for pair in ((a, b), (b, a))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(outcomes) == ["cycle", "ok"]
    assert OpcDependency.objects.filter(opc_revision=rev).count() == 1


# ------------------------------------------------------------------------------- time study / observation
def _collecting(owner: User, observers: list[User]) -> tuple[OpcOperation, TimeStudy]:
    op = f.operation(f.opc_revision(_style_rev(), owner), "10")
    st = f.study(op, owner, observers)
    TimeStudy.objects.filter(pk=st.pk).update(status="COLLECTING")
    st.refresh_from_db()
    return op, st


def test_time_study_scope_observers_and_lifecycle() -> None:
    owner, approver, observer = _people()
    rev = f.opc_revision(_style_rev(), owner)
    op = f.operation(rev, "10")
    f.decide(OpcRevision, rev, owner, approver, status="REJECTED")
    with refused("ck_engineering_time_study_operation"):
        f.study(op, owner)
    op2 = f.operation(f.opc_revision(_style_rev(), owner), "10")
    with refused("ck_engineering_time_study_observer_users"):
        TimeStudy.objects.create(
            study_no=f"TS-SYN-{uuid.uuid4().hex[:6]}",
            opc_operation=op2,
            opc_revision_id=op2.opc_revision_id,
            style_revision_id=OpcRevision.objects.get(pk=op2.opc_revision_id).style_revision_id,
            purpose="synthetic",
            observation_type="BATCH",
            owner=owner,
            observer_ids=[str(uuid.uuid4())],
        )
    st = f.study(op2, owner, [observer])
    with refused("ck_engineering_time_study_lifecycle"):
        TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    with refused("ck_engineering_time_study_cancel_reason"):
        TimeStudy.objects.filter(pk=st.pk).update(status="CANCELLED")
    with restricted("is append-only: DELETE"):
        _exec("DELETE FROM engineering_time_study WHERE id = %s", [st.pk])


def test_observation_recorded_only_while_collecting_by_owner_or_listed_observer() -> None:
    owner, observer, stranger = _people()
    op = f.operation(f.opc_revision(_style_rev(), owner), "10")
    st = f.study(op, owner, [observer])
    with refused("ck_engineering_time_observation_collecting"):
        f.observation(st, observer)
    TimeStudy.objects.filter(pk=st.pk).update(status="COLLECTING")
    f.observation(st, observer)
    f.observation(st, owner)
    with refused("ck_engineering_time_observation_observer"):
        f.observation(st, stranger)
    key = uuid.uuid4()
    f.observation(st, observer, idempotency_key=key)
    with refused("uq_engineering_time_observation_key"):
        f.observation(st, observer, idempotency_key=key)
    TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    with refused("ck_engineering_time_observation_collecting"):
        f.observation(st, observer)


def test_tc02_step4_observation_validation_and_time02_separate_durations() -> None:
    owner, observer, _ = _people()
    _, st = _collecting(owner, [observer])
    obs = f.observation(
        st,
        observer,
        persons=["30", "25.5"],
        machine_busy_seconds=Decimal("12.5"),
        waiting_seconds=Decimal(600),
        setup_seconds=Decimal(0),
    )
    obs.refresh_from_db()
    assert obs.operator_count == 2 and obs.person_active_seconds == [30.0, 25.5]
    assert (obs.machine_busy_seconds, obs.waiting_seconds, obs.setup_seconds) == (
        Decimal("12.500"),
        Decimal("600.000"),
        Decimal("0.000"),
    )
    with refused("ck_engineering_time_observation_operator_count"):
        f.observation(st, observer, persons=["30"], operator_count=2)
    with refused("ck_engineering_time_observation_person_seconds"):
        f.observation(st, observer, persons=["-1"])
    with refused("ck_engineering_time_observation_person_seconds"):
        f.observation(st, observer, person_active_seconds=["named"], operator_count=1)
    with refused("ck_engineering_time_observation_end_after_start"):
        f.observation(st, observer, end_utc="2026-12-17T06:00:00+00:00")
    with refused("ck_engineering_time_observation_quantities"):
        f.observation(
            st, observer, quantity_input=Decimal(1), quantity_good=Decimal(1), quantity_scrap=Decimal(1)
        )
    with refused("ck_engineering_time_observation_seconds"):
        f.observation(st, observer, waiting_seconds=Decimal(-1))
    with refused("ck_engineering_time_observation_reason_code"):
        f.observation(st, observer, observation_kind="DOWNTIME")
    # a WAIT observation has no person time at all (zero persons is valid)
    assert f.observation(st, observer, persons=[], observation_kind="WAIT").operator_count == 0


def test_inv_04_11_observation_append_only_exclusion_and_corrections() -> None:
    owner, observer, reviewer = _people()
    _, st = _collecting(owner, [observer])
    obs = f.observation(st, observer)
    with restricted("ck_engineering_time_observation_frozen"):
        TimeObservation.objects.filter(pk=obs.pk).update(elapsed_seconds=Decimal(1))
    with restricted("is append-only: DELETE"):
        _exec("DELETE FROM engineering_time_observation WHERE id = %s", [obs.pk])
    with refused("ck_engineering_time_observation_exclusion_requested"):
        TimeObservation.objects.filter(pk=obs.pk).update(exclusion="REQUESTED")
    TimeObservation.objects.filter(pk=obs.pk).update(
        anomaly_flag=True,
        anomaly_reason="synthetic anomaly",
        exclusion="REQUESTED",
        exclusion_requested_by=observer,
        exclusion_requested_at=Now(),
    )
    with refused("ck_engineering_time_observation_exclusion_decided"):  # the observer never decides
        TimeObservation.objects.filter(pk=obs.pk).update(
            exclusion="APPROVED",
            exclusion_decided_by=observer,
            exclusion_decided_at=Now(),
            exclusion_reason="self",
        )
    TimeObservation.objects.filter(pk=obs.pk).update(
        exclusion="APPROVED",
        exclusion_decided_by=reviewer,
        exclusion_decided_at=Now(),
        exclusion_reason="outlier",
    )
    with refused("exclusion APPROVED -> NONE is not allowed"):
        TimeObservation.objects.filter(pk=obs.pk).update(exclusion="NONE")
    with refused("anomaly_flag true -> false is not allowed"):
        TimeObservation.objects.filter(pk=obs.pk).update(anomaly_flag=False)
    assert TimeObservation.objects.filter(pk=obs.pk).exists()  # an excluded observation stays stored

    def correct(seq: int) -> TimeObservationCorrection:
        return TimeObservationCorrection.objects.create(
            observation=obs,
            sequence_no=seq,
            corrected_payload={"quantity_good": "1"},
            reason="synthetic fix",
            idempotency_key=uuid.uuid4(),
            created_by=reviewer,
        )

    with refused("ck_engineering_time_obs_correction_contiguous"):
        correct(2)
    c1 = correct(1)
    correct(2)
    with restricted("is append-only: UPDATE"):
        TimeObservationCorrection.objects.filter(pk=c1.pk).update(reason="rewritten")
    with restricted("is append-only: DELETE"):
        TimeObservationCorrection.objects.filter(pk=c1.pk).delete()
    obs.refresh_from_db()
    assert obs.elapsed_seconds == Decimal("60.000")  # the original never changes


# ---------------------------------------------------------------------------------------- standards / policy
def _closed_study(owner: User) -> tuple[OpcOperation, TimeStudy]:
    op, st = _collecting(owner, [])
    TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    st.refresh_from_db()
    return op, st


def _standard(op: OpcOperation, st: TimeStudy, maker: User, **over: Any) -> TimeStandard:
    data: dict[str, Any] = {
        "standard_no": f"STD-SYN-{uuid.uuid4().hex[:8]}",
        "revision_no": 1,
        "style_revision_id": st.style_revision_id,
        "opc_operation": op,
        "method_key": "SYN_METHOD",
        "resource_config_hash": f.sha("synthetic config"),
        "study": st,
        "std_person_min_per_unit": Decimal("1.2500"),
        "wait_calendar_min": Decimal("20.0000"),
        "created_by": maker,
    }
    data.update(over)
    return TimeStandard.objects.create(**data)


def _policy(maker: User, **over: Any) -> TimePolicy:
    data: dict[str, Any] = {"revision_no": 1, "created_by": maker}
    data.update(over)
    return TimePolicy.objects.create(**data)


def test_standard_only_from_a_closed_study_never_starts_approved() -> None:
    owner = user()
    op, st = _collecting(owner, [])
    with refused("ck_engineering_time_standard_from_closed_study"):
        _standard(op, st, owner)
    TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    with refused("ck_engineering_time_standard_lifecycle"):  # never automatic
        _standard(op, st, owner, status="PUBLISHED")
    with refused("ck_engineering_time_standard_durations"):
        _standard(op, st, owner, std_machine_min_per_unit=Decimal(-1))
    std = _standard(op, st, owner)
    assert std.std_machine_min_per_unit is None  # not measured = NULL, never 0


def test_dec011_standard_approval_needs_an_approved_policy_and_separate_people() -> None:
    maker, approver, publisher = _people()
    op, st = _closed_study(maker)
    std = _standard(op, st, maker)
    TimeStandard.objects.filter(pk=std.pk).update(
        status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now()
    )
    with refused("ck_engineering_time_standard_policy"):
        TimeStandard.objects.filter(pk=std.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
    draft_policy = _policy(maker)
    with refused("RULE_NOT_APPROVED"):
        TimeStandard.objects.filter(pk=std.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=draft_policy
        )
    with refused("ck_engineering_time_policy_complete"):  # a sheet is submitted only complete, citing DEC-011
        TimePolicy.objects.filter(pk=draft_policy.pk).update(
            status="SUBMITTED", submitted_by=maker, submitted_at=Now()
        )
    TimePolicy.objects.filter(pk=draft_policy.pk).update(
        decision_id="DEC-011", centre_method="MEDIAN", rating_method="UNRATED", allowance_basis="PCT_OF_BASIC"
    )
    f.decide(TimePolicy, draft_policy, maker, approver)
    with refused("ck_engineering_time_standard_decided_by_other"):
        TimeStandard.objects.filter(pk=std.pk).update(
            status="APPROVED", decided_by=maker, decided_at=Now(), policy_revision=draft_policy
        )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=draft_policy
    )
    with restricted("ck_engineering_time_standard_frozen"):
        TimeStandard.objects.filter(pk=std.pk).update(std_person_min_per_unit=Decimal("0.5"))
    publish = {"status": "PUBLISHED", "published_at": Now(), "effective_from_utc": Now()}
    with refused("ck_engineering_time_standard_opc_approved"):  # the OPC revision is still DRAFT
        TimeStandard.objects.filter(pk=std.pk).update(published_by=publisher, **publish)
    f.decide(OpcRevision, OpcRevision.objects.get(pk=op.opc_revision_id), maker, approver)
    with refused("ck_engineering_time_standard_published_by_other"):
        TimeStandard.objects.filter(pk=std.pk).update(published_by=approver, **publish)
    TimeStandard.objects.filter(pk=std.pk).update(published_by=publisher, **publish)
    with refused("ck_engineering_time_standard_revalidation"):
        TimeStandard.objects.filter(pk=std.pk).update(revalidation_required=True)
    TimeStandard.objects.filter(pk=std.pk).update(
        revalidation_required=True, revalidation_reason="ECR synthetic"
    )
    with refused("revalidation_required true -> false is not allowed"):
        TimeStandard.objects.filter(pk=std.pk).update(revalidation_required=False)
    with restricted("ck_engineering_time_policy_frozen"):
        TimePolicy.objects.filter(pk=draft_policy.pk).update(allowance_basis="PCT_OF_STANDARD")


def test_one_published_standard_per_exact_scope() -> None:
    maker, approver, publisher = _people()
    op, st = _closed_study(maker)
    f.decide(OpcRevision, OpcRevision.objects.get(pk=op.opc_revision_id), maker, approver)
    policy = _policy(
        maker,
        decision_id="DEC-011",
        centre_method="MEDIAN",
        rating_method="UNRATED",
        allowance_basis="PCT_OF_BASIC",
    )
    f.decide(TimePolicy, policy, maker, approver)

    def published(rev_no: int, **over: Any) -> TimeStandard:
        std = _standard(op, st, maker, revision_no=rev_no, change_reason="synthetic change", **over)
        TimeStandard.objects.filter(pk=std.pk).update(
            status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now()
        )
        TimeStandard.objects.filter(pk=std.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=policy
        )
        TimeStandard.objects.filter(pk=std.pk).update(
            status="PUBLISHED", published_by=publisher, published_at=Now(), effective_from_utc=Now()
        )
        return std

    first = published(1)
    with refused("uq_engineering_time_standard_one_published"):
        published(2, parent_revision=first)
    published(2, method_key="SYN_OTHER_METHOD")  # another method is another scope
    with refused("ck_engineering_time_standard_parent_same_scope"):
        _standard(
            op, st, maker, revision_no=3, change_reason="x-scope", method_key="SYN_X", parent_revision=first
        )


# ---------------------------------------------------------------------------------------- production sheet
def test_production_sheet_cannot_be_issued_without_a_released_package() -> None:
    maker = user()
    sr = _style_rev()
    with refused("ck_engineering_production_sheet_released"), connection.cursor() as cur:
        cur.execute(
            "INSERT INTO engineering_production_sheet (id, sheet_no, serial_id, sheet_revision,"
            " technical_package_id, bom_revision_id, opc_revision_id, serial_snapshot_id, form_code, header,"
            " material_rows, cut_rows,"
            " aggregate, content_sha256, issued_by_id) VALUES (%s, 'PS-SYN-1', %s, 1, %s, %s, %s, %s, 'SYN',"
            " '{}', '[]', '[]', '{}', %s, %s)",
            [
                uuid.uuid4(),
                uuid.uuid4(),
                uuid.uuid4(),
                f.bom_revision(sr, maker).pk,
                f.opc_revision(sr, maker).pk,
                uuid.uuid4(),
                f.sha("synthetic sheet"),
                maker.pk,
            ],
        )
