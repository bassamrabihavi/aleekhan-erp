"""PHASE_06 / 06.2 schema contract: tables, names, CHECK / UNIQUE / FK / trigger guards and the empty seed
(0053; the matrix v6.0 of 0054, DEC-094 APPROVED, is pinned by ``test_phase06_matrix.py``). Synthetic data
only (``phase06_factories``): no real location, lot, quantity, unit, grade, supplier, Rahkaran code or
snapshot figure.

Acceptance touched at DB level (docs/discovery/PHASE_06_DISCOVERY.md sections 1 / 7 / 12): WH-01 one accounted
snapshot per batch, WH-02 no overbooking (single-session part; concurrency in ``test_phase06_db_races.py``),
WH-03 hold / quarantine block reserve and issue, WH-04 GAP only closed by warehouse receipts, WH-05 raw cell
and formula kept, Gate (c) negative stock refused, Gate (e) no price / tax column; INV-06-01 .. -13 (schema
side). The 06.3 engine adds permissions, use cases, audit and outbox on top.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
import yaml
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.identity.models import Permission, Role, RoleAssignment
from platform_core.integration.models import ImportBatch, StagingRow
from platform_core.integration.phase06_models import (
    ErpReconciliation,
    ImportProfile,
    ImportProfileRevision,
    ReconciliationFinding,
    SourceCell,
)
from platform_core.material.models import MaterialUomConversion
from platform_core.supply.material_models import (
    EtaRevision,
    PurchaseRequisition,
    Supplier,
    SupplyOrder,
    SupplyOrderLine,
)
from platform_core.warehouse.models import (
    CycleCount,
    CycleCountLine,
    GapCase,
    LotBalance,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    Separation,
    SourceSnapshot,
    SourceSnapshotLine,
    StockLedgerEntry,
    WarehouseLocation,
)

pytestmark = pytest.mark.django_db
GUARDS = import_module("platform_core.migrations.0052_phase06_db_guards")
SEED = import_module("platform_core.migrations.0053_phase06_rollback_guard")
TABLES = list(GUARDS.PHASE06_TABLES)
D = Decimal


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    f.ensure_phase06_catalogue()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement is refused naming ``rule`` (CHECK / trigger / UNIQUE)."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _bal(lt: MaterialLot, where: WarehouseLocation) -> tuple[Decimal, Decimal]:
    b = LotBalance.objects.get(lot=lt, location=where)
    return b.on_hand_qty, b.reserved_qty


# ======================================================================================== structure
def test_phase06_tables_exist_with_owning_module_prefix_and_rollback_guard_covers_all() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert set(TABLES) <= tables
    assert all(t.startswith(("warehouse_", "supply_", "integration_")) for t in TABLES)
    assert len(TABLES) == len(set(TABLES)) == 27
    assert set(SEED.DATA_TABLES) == set(TABLES)


def test_phase06_constraint_index_and_trigger_names_follow_convention() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        (t, n)
        for n, t, k in _rows(
            "SELECT c.conname, t.relname, c.contype FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
            [TABLES],
        )
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [TABLES],
        )
        if not str(n).startswith(("ix_", "uq_"))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
        if not str(n).startswith("trg_")
    ]
    assert bad == []
    funcs = {r[0] for r in _rows("SELECT proname FROM pg_proc WHERE proname LIKE 'phase06%%'")}
    assert funcs and all(
        r[0] == ["search_path=pg_catalog, pg_temp"]
        for r in _rows("SELECT proconfig FROM pg_proc WHERE proname = ANY(%s)", [list(funcs)])
    )


def test_every_fk_indexed_protect_quantities_exact_codes_text_and_stamps_utc() -> None:
    unindexed = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [TABLES],
    )
    assert unindexed == []
    fks = _rows(
        "SELECT DISTINCT c.confdeltype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)",
        [TABLES],
    )
    assert fks == [("a",)]  # NO ACTION (Django PROTECT): never a cascade
    floats = _rows(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND data_type IN ('real', 'double precision', 'money')",
        [TABLES],
    )
    assert floats == []  # INV-06-04: no float anywhere
    qty = _rows(
        "SELECT DISTINCT data_type, numeric_precision, numeric_scale FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND (column_name ~ '(^|_)qty$' OR column_name IN ('erp_value', "
        "'operational_value', 'difference'))",
        [TABLES],
    )
    assert qty == [("numeric", 24, 6)]
    stamps = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND (column_name LIKE '%%\\_at' OR column_name IN ('as_of', 'demand_as_of', 'stock_as_of', "
        "'snapshot_as_of', 'operational_as_of'))",
        [TABLES],
    )
    assert stamps == [("timestamp with time zone",)]
    codes = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND column_name IN ('code', 'lot_no', 'receipt_no', 'count_no', 'separation_no', 'gap_no', "
        "'requisition_no', 'order_no', 'item_code_text', 'store_code_text', 'external_ref', "
        "'rahkaran_po_ref', 'rahkaran_party_ref', 'grade_text', 'required_grade_text', 'physical_tag', "
        "'cell_ref')",
        [TABLES],
    )
    assert {r[0] for r in codes} == {"character varying"}  # codes / numbers / references are text


def test_inv_06_12_no_price_cost_tax_value_salary_or_contact_column() -> None:
    cols = _rows(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_name = ANY(%s)",
        [TABLES],
    )
    money = [
        c
        for c in cols
        if re.search(
            r"(^|_)(cost|price|tax|vat|value_rial|amount|salary|wage|rial|toman|discount|payment|bank|iban|"
            r"phone|mobile|email|address|contact)(_|$)",
            str(c[1]),
        )
    ]
    assert money == []
    # Supply never writes stock: no received quantity column on supply tables (INV-06-08)
    assert not [c for c in cols if c[0].startswith("supply_") and "received" in str(c[1])]


def test_no_phase06_data_is_seeded_and_the_v60_roles_are_held_by_nobody() -> None:
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names
    spec = yaml.safe_load(open(f"{_repo()}/docs/api/openapi-draft.yaml", encoding="utf-8"))
    # 06.4: implemented operations carry no x-aleekhan-step marker any more; the PHASE_06 tags of the
    # implemented_phase06 convention name them (routed and still-planned alike)
    tags = set(spec["x-aleekhan-conventions"]["implemented_phase06"]["tags"])
    perms = {
        op["x-aleekhan-permission"]
        for item in spec["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and op.get("x-aleekhan-permission") and tags & set(op.get("tags", []))
    }
    assert len(perms) >= 20
    # DEC-094 APPROVED: the PHASE_06 permissions are the 0054 matrix v6.0 rows; no user holds a v6.0 role
    # (DEC-003), so every PHASE_06 action is still denied to everybody until the owner assigns one
    phase06_only = {p for p in perms if p.split(".")[0] in ("warehouse", "qa", "supply", "integration")}
    assert phase06_only
    # 06.8 final wiring: matrix v6.2 (0061) adds one row, warehouse.gap.cancel, for DEC-098 (a)
    assert set(
        Permission.objects.filter(action__in=sorted(phase06_only)).values_list("action", "decision_id")
    ) == {(p, "DEC-098" if p == "warehouse.gap.cancel" else "DEC-094") for p in phase06_only}
    new_roles = [
        "warehouse_officer",
        "warehouse_manager",
        "qa_inspector",
        "supply_manager",
        "data_integration_officer",
    ]
    assert Role.objects.filter(code__in=new_roles).count() == len(new_roles)
    assert not RoleAssignment.objects.filter(role__code__in=new_roles).exists()
    # the Rahkaran sources stay READ_ONLY and keep the technical default
    assert _rows(
        "SELECT code, direction, threshold_basis FROM platform_integration_source "
        "WHERE code IN ('rahkaran_excel', 'legacy_wh_xlsm') ORDER BY code"
    ) == [
        ("legacy_wh_xlsm", "READ_ONLY", "TECHNICAL_DEFAULT"),
        ("rahkaran_excel", "READ_ONLY", "TECHNICAL_DEFAULT"),
    ]


def _repo() -> str:
    from pathlib import Path

    return str(Path(__file__).resolve().parents[3])


def test_every_table_refuses_delete_and_ledgers_are_append_only() -> None:
    trig = {
        (r[1], r[0])
        for r in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
    }
    for t in GUARDS.NO_DELETE:
        assert (t, f"trg_{t}_no_delete") in trig, t
    for t in GUARDS.APPEND_ONLY:
        assert (t, f"trg_{t}_append_only") in trig, t
    assert set(GUARDS.NO_DELETE) | set(GUARDS.APPEND_ONLY) == set(TABLES)
    by = user()
    lt, _where, entry = f.received_lot("5", by=by)
    with refused("append-only"), connection.cursor() as cur:
        cur.execute("UPDATE warehouse_stock_ledger SET qty = 1 WHERE id = %s", [entry.pk])
    with refused("append-only"), connection.cursor() as cur:
        cur.execute("DELETE FROM warehouse_stock_ledger WHERE id = %s", [entry.pk])
    with refused("append-only"), connection.cursor() as cur:
        cur.execute("UPDATE warehouse_receipt SET note = 'x' WHERE id = %s", [entry.receipt_id])
    with refused("append-only"), connection.cursor() as cur:
        cur.execute("DELETE FROM warehouse_material_lot WHERE id = %s", [lt.pk])


# ======================================================================================== ledger / balances
def test_receipt_creates_the_balance_and_balances_change_only_through_the_ledger() -> None:
    by = user()
    lt, where, _e = f.received_lot("12.5", by=by)
    assert _bal(lt, where) == (D("12.5"), D("0"))
    b = LotBalance.objects.get(lot=lt, location=where)
    with refused("ck_warehouse_lot_balance_ledger_only"):
        LotBalance.objects.filter(pk=b.pk).update(on_hand_qty=D("1000"))
    with refused("ck_warehouse_lot_balance_ledger_only"):
        LotBalance.objects.create(lot=lt, location=f.bin_location(), on_hand_qty=D("1"), reserved_qty=D("0"))
    with refused("ck_warehouse_lot_balance_ledger_only"), connection.cursor() as cur:
        cur.execute("DELETE FROM warehouse_lot_balance WHERE id = %s", [b.pk])
    assert _bal(lt, where) == (D("12.5"), D("0"))


def test_gate_c_negative_stock_is_refused_on_move_and_count_out_and_nothing_changes() -> None:
    by = user()
    lt, a, _e = f.received_lot("10", by=by)
    b = f.bin_location()
    f.move(lt, a, b, "4", by)
    assert _bal(lt, a) == (D("6"), D("0"))
    assert _bal(lt, b) == (D("4"), D("0"))
    with refused("NEGATIVE_STOCK_REFUSED"):
        f.move(lt, a, b, "6.000001", by)
    with refused("NEGATIVE_STOCK_REFUSED"):  # no balance at all at a third location
        f.move(lt, f.bin_location(), b, "1", by)
    assert _bal(lt, a) == (D("6"), D("0"))
    assert StockLedgerEntry.objects.filter(lot=lt).count() == 2


def test_ledger_kind_shape_qty_and_lot_unit_checks() -> None:
    by = user()
    lt, a, _e = f.received_lot("10", by=by)
    with refused("ck_warehouse_stock_ledger_qty_pos"):
        f.move(lt, a, f.bin_location(), "0", by)
    with refused("ck_warehouse_stock_ledger_from_ne_to"):
        f.move(lt, a, a, "1", by)
    with refused("ck_warehouse_stock_ledger_kind_shape"):  # RECEIPT needs its receipt
        f.post("RECEIPT", f.lot(MaterialLot.objects.get(pk=lt.pk).material, by), "1", by, to_location=a)
    with refused("ck_warehouse_stock_ledger_issue_of_reservation"):  # ISSUE only out of a reservation
        f.post("ISSUE", lt, "1", by, from_location=a)
    with refused("ck_warehouse_stock_ledger_receipt_of_lot"):
        f.post("RECEIPT", lt, "1", by, to_location=a, receipt=f.receipt(by))
    other_unit = f4.uom("AREA")
    with refused("ck_warehouse_stock_ledger_lot_material_unit"):
        f.post("RETURN", lt, "1", by, to_location=a, uom_id=other_unit.pk)
    with refused("ck_warehouse_stock_ledger_count_approved"):
        cc = CycleCount.objects.create(count_no=f"SYN-CC-{f._n()}", kind="CYCLE", created_by=by)
        f.post("COUNT_ADJUSTMENT_IN", lt, "1", by, to_location=a, cycle_count=cc)


def test_inv_06_02_balances_are_the_exact_sum_of_random_postings() -> None:
    rnd = random.Random(6062)  # noqa: S311 - deterministic synthetic test sequence, not security
    by = user()
    locs = [f.bin_location() for _ in range(3)]
    lots = [f.received_lot("50", locs[0], by=by)[0] for _ in range(2)]
    for _ in range(60):
        lt = rnd.choice(lots)
        frm, to = rnd.sample(locs, 2)
        q = D(rnd.randint(1, 30)) / 4
        kind = rnd.choice(["MOVE", "RETURN"])
        try:
            with transaction.atomic():
                if kind == "MOVE":
                    f.move(lt, frm, to, str(q), by)
                else:
                    f.post("RETURN", lt, str(q), by, to_location=to)
        except IntegrityError as exc:
            assert "NEGATIVE_STOCK_REFUSED" in str(exc)
    sums = dict(
        ((r[0], r[1]), r[2])
        for r in _rows(
            "SELECT lot_id, loc, sum(q) FROM ("
            " SELECT lot_id, to_location_id AS loc, qty AS q FROM warehouse_stock_ledger"
            " WHERE to_location_id IS NOT NULL"
            " UNION ALL SELECT lot_id, from_location_id, -qty FROM warehouse_stock_ledger"
            " WHERE from_location_id IS NOT NULL"
            ") s WHERE lot_id = ANY(%s) GROUP BY lot_id, loc",
            [[lt.pk for lt in lots]],
        )
    )
    balances = {(b.lot_id, b.location_id): b.on_hand_qty for b in LotBalance.objects.filter(lot__in=lots)}
    assert balances == sums
    assert all(v >= 0 for v in balances.values())


def test_reversal_mirrors_its_entry_once_and_never_an_issue_or_a_reversal() -> None:
    by = user()
    lt, a, rcv = f.received_lot("10", by=by)
    b = f.bin_location()
    mv = f.move(lt, a, b, "3", by)
    with refused("ck_warehouse_stock_ledger_reversal_mirror"):
        f.post("REVERSAL", lt, "2", by, from_location=b, to_location=a, reverses_entry=mv, reason="wrong qty")
    with refused("ck_warehouse_stock_ledger_reversal_mirror"):
        f.post("REVERSAL", lt, "3", by, from_location=a, to_location=b, reverses_entry=mv, reason="wrong way")
    rev = f.post(
        "REVERSAL", lt, "3", by, from_location=b, to_location=a, reverses_entry=mv, reason="synthetic"
    )
    assert _bal(lt, a) == (D("10"), D("0")) and _bal(lt, b) == (D("0"), D("0"))
    f.post("RETURN", lt, "3", by, to_location=b)  # stock at b again: the second reversal fails on uniqueness
    with refused("uq_warehouse_stock_ledger_one_reversal"):
        f.post("REVERSAL", lt, "3", by, from_location=b, to_location=a, reverses_entry=mv, reason="twice")
    with refused("ck_warehouse_stock_ledger_reversal_kind"):
        f.post("REVERSAL", lt, "3", by, from_location=a, to_location=b, reverses_entry=rev, reason="again")
    # a receipt reversal cannot take stock that is no longer there
    f.move(lt, a, b, "8", by)
    assert _bal(lt, a) == (D("2"), D("0")) and _bal(lt, b) == (D("11"), D("0"))
    with refused("NEGATIVE_STOCK_REFUSED"):
        f.post("REVERSAL", lt, "10", by, from_location=a, reverses_entry=rcv, reason="wrong receipt")


# ======================================================================================== locations / lots
def test_location_kind_order_and_retire_only_when_empty() -> None:
    wh = f.location("WAREHOUSE")
    with refused("ck_warehouse_location_root_is_warehouse"):
        f.location("ZONE")
    with refused("ck_warehouse_location_kind_order"):
        f.location("WAREHOUSE", wh)
    with refused("ck_warehouse_location_kind_order"):
        f.location("BIN", wh)
    with refused("ck_warehouse_location_code"):
        f.location("WAREHOUSE", code="bad code")
    by = user()
    lt, where, _e = f.received_lot("2", by=by)
    with refused("ck_warehouse_location_retire_empty"):
        WarehouseLocation.objects.filter(pk=where.pk).update(status="RETIRED")
    other = f.bin_location()
    f.move(lt, where, other, "2", by)
    WarehouseLocation.objects.filter(pk=where.pk).update(status="RETIRED")
    with refused("ck_warehouse_stock_ledger_to_location_active"):
        f.move(lt, other, where, "1", by)
    zone = f.location("ZONE", wh)
    f.location("RACK", zone)
    with refused("ck_warehouse_location_retire_children"):
        WarehouseLocation.objects.filter(pk=zone.pk).update(status="RETIRED")


def test_lot_unit_owner_remnant_and_quality_lifecycle() -> None:
    by = user()
    mat, _unit = f.material()
    with refused("ck_warehouse_material_lot_uom_base"):
        f.lot(mat, by, uom_id=f4.uom("AREA").pk)
    with refused("ck_warehouse_material_lot_owner_customer"):
        f.lot(mat, by, owner_kind="CUSTOMER_SUPPLIED")
    f.lot(mat, by, owner_kind="CUSTOMER_SUPPLIED", owner_customer=f2.customer())
    with refused("ck_warehouse_material_lot_remnant_parent"):
        f.lot(mat, by, lot_kind="REMNANT")
    parent = f.lot(mat, by, lot_kind="ROLL")
    with refused("ck_warehouse_material_lot_remnant_same_material"):
        other, _u = f.material()
        f.lot(other, by, lot_kind="REMNANT", parent_lot=parent)
    f.lot(mat, by, lot_kind="REMNANT", parent_lot=parent)
    came = f.receipt(by)
    q = f.lot(mat, by, quality="QUARANTINE", receipt=came)
    with refused("ck_warehouse_material_lot_lifecycle"):
        MaterialLot.objects.filter(pk=q.pk).update(quality_status="ON_HOLD")
    hold = QualityHold.objects.create(
        lot=q, kind="INCOMING_QUARANTINE", reason="synthetic incoming", applied_by=by
    )
    with refused("ck_warehouse_material_lot_release_no_active_hold"):
        MaterialLot.objects.filter(pk=q.pk).update(quality_status="RELEASED")
    with refused("uq_warehouse_quality_hold_one_active"):
        QualityHold.objects.create(lot=q, kind="INCOMING_QUARANTINE", reason="twice", applied_by=by)
    free = QualityHold.objects.create(
        lot=parent, kind="QUALITY_HOLD", reason="never in quarantine", applied_by=by
    )
    with refused("ck_warehouse_quality_hold_released_pair"):
        QualityHold.objects.filter(pk=free.pk).update(status="RELEASED")
    with refused("ck_warehouse_quality_hold_inspected"):  # 0807 (DEC-151)
        QualityHold.objects.filter(pk=hold.pk).update(
            status="RELEASED", released_by=user(), released_at=Now(), release_note="not inspected"
        )
    f.post("RECEIPT", q, "1", by, to_location=f.bin_location(), receipt=came)
    checked = lf.inspected(q)
    releaser = user()
    lf.decide(checked, hold, releaser)
    QualityHold.objects.filter(pk=hold.pk).update(
        status="RELEASED", released_by=releaser, released_at=Now(), release_note="synthetic QA release"
    )
    MaterialLot.objects.filter(pk=q.pk).update(quality_status="RELEASED", updated_by=releaser)
    MaterialLot.objects.filter(pk=q.pk).update(quality_status="ON_HOLD")
    MaterialLot.objects.filter(pk=q.pk).update(quality_status="REJECTED")
    with refused("terminal_immutable"):
        MaterialLot.objects.filter(pk=q.pk).update(grade_text="A")
    with refused("ck_warehouse_quality_hold_lot_not_rejected"):
        QualityHold.objects.create(lot=q, kind="QUALITY_HOLD", reason="after reject", applied_by=by)


# ======================================================================================== separation /
# reservation
def test_separation_follows_the_released_package_one_open_per_serial_and_line_units() -> None:
    by = user()
    ser, pkg = f.serial_with_package()
    other_ser, _p = f.serial_with_package()
    with refused("ck_warehouse_separation_released_package"):
        f.separation(other_ser, pkg, by)  # package of another style revision
    with refused("ck_warehouse_separation_released_package"):
        f.separation(
            ser,
            pkg,
            by,
            bom_revision_id=f4.bom_revision(
                ser.style_revision, by, revision_no=2, change_reason="synthetic"
            ).pk,
        )
    sep = f.separation(ser, pkg, by)
    with refused("uq_warehouse_separation_one_open"):
        f.separation(ser, pkg, by)
    mat, unit = f.material()
    bom_unit = f4.uom("AREA")
    with refused("ck_warehouse_separation_line_conversion"):
        f.separation_line(sep, mat, bom_uom_id=bom_unit.pk, conversion_check="NOT_NEEDED")
    with refused("ck_warehouse_separation_line_uom_base"):
        f.separation_line(sep, mat, uom_id=bom_unit.pk)
    proposed = MaterialUomConversion.objects.create(
        from_uom=bom_unit, to_uom=unit, factor=D("2"), basis_note="synthetic factor", created_by=by
    )
    with refused("ck_warehouse_separation_line_conversion_approved"):
        f.separation_line(
            sep, mat, bom_uom_id=bom_unit.pk, conversion=proposed, conversion_check="APPROVED", bom_qty=D("5")
        )
    ln = f.separation_line(sep, mat, bom_uom_id=bom_unit.pk, conversion_check="MISSING", bom_qty=D("5"))
    with refused("uq_warehouse_separation_line_key"):
        f.separation_line(sep, mat, bom_uom_id=bom_unit.pk, conversion_check="MISSING", bom_qty=D("5"))
    lt, where, _e = f.received_lot("10", material=mat, by=by)
    with refused("ck_warehouse_reservation_line_match"):  # MISSING conversion -> not reservable
        f.reserve(ln, lt, where, "1")
    Separation.objects.filter(pk=sep.pk).update(status="CANCELLED", cancel_reason="synthetic cancel")
    with refused("ck_warehouse_separation_line_open_only"):
        f.separation_line(sep, f.material()[0])


def test_wh02_reservation_never_exceeds_free_stock_or_the_requirement() -> None:
    by = user()
    mat, _u = f.material()
    lt, where, _e = f.received_lot("10", material=mat, by=by)
    _s1, ln1 = f.demand(mat, "8")
    _s2, ln2 = f.demand(mat, "8")
    r1 = f.reserve(ln1, lt, where, "6")
    assert _bal(lt, where) == (D("10"), D("6"))
    with refused("RESERVATION_EXCEEDS_FREE_STOCK"):
        f.reserve(ln2, lt, where, "4.5")
    with refused("RESERVATION_EXCEEDS_REQUIREMENT"):
        f.reserve(ln1, lt, where, "2.5")
    f.reserve(ln2, lt, where, "4")
    assert _bal(lt, where) == (D("10"), D("10"))
    with refused("RESERVED_STOCK_NOT_FREE"):  # a move may not uncover a reservation
        f.move(lt, where, f.bin_location(), "1", by)
    MaterialReservation.objects.filter(pk=r1.pk).update(
        state="RELEASED", released_by=by, released_at=Now(), release_reason="synthetic release"
    )
    assert _bal(lt, where) == (D("10"), D("4"))
    with refused("terminal_immutable"):
        MaterialReservation.objects.filter(pk=r1.pk).update(state="RESERVED")
    with refused("ck_warehouse_reservation_issued_by_ledger"):
        MaterialReservation.objects.filter(separation_line=ln2).update(
            issued_qty=D("1"), state="PARTIALLY_ISSUED"
        )


def test_issue_only_out_of_an_active_reservation_and_within_it() -> None:
    by = user()
    mat, _u = f.material()
    lt, where, _e = f.received_lot("10", material=mat, by=by)
    _s, ln = f.demand(mat, "10")
    res = f.reserve(ln, lt, where, "6")
    f.issue(res, "2", by)
    res.refresh_from_db()
    assert (res.state, res.issued_qty) == ("PARTIALLY_ISSUED", D("2"))
    assert _bal(lt, where) == (D("8"), D("4"))
    with refused("ISSUE_EXCEEDS_RESERVATION"):
        f.issue(res, "4.000001", by)
    with refused("ck_warehouse_stock_ledger_issue_of_reservation"):
        f.post("ISSUE", lt, "1", by, from_location=f.bin_location(), reservation=res, serial_id=res.serial_id)
    f.issue(res, "4", by)
    res.refresh_from_db()
    assert (res.state, res.issued_qty) == ("ISSUED", D("6"))
    assert _bal(lt, where) == (D("4"), D("0"))
    with refused("ck_warehouse_stock_ledger_issue_reservation_active"):
        f.issue(res, "1", by)
    with refused("ck_warehouse_stock_ledger_reversal_kind"):  # an issue is corrected by a RETURN
        f.post(
            "REVERSAL", lt, "4", by, to_location=where,
            reverses_entry=StockLedgerEntry.objects.filter(reservation=res).first(), reason="undo",
        )  # fmt: skip


def test_wh03_held_or_quarantined_lot_is_never_reserved_or_issued_and_a_hold_suspends_first() -> None:
    by = user()
    mat, _u = f.material()
    q, where_q, _e = f.received_lot("5", material=mat, by=by, quality="QUARANTINE")
    _s, ln = f.demand(mat, "10")
    with refused("LOT_IN_QUARANTINE"):
        f.reserve(ln, q, where_q, "1")
    lt, where, _e2 = f.received_lot("5", material=mat, by=by)
    res = f.reserve(ln, lt, where, "3")
    with refused("ck_warehouse_material_lot_hold_suspends_reservations"):
        MaterialLot.objects.filter(pk=lt.pk).update(quality_status="ON_HOLD")
    hold = QualityHold.objects.create(lot=lt, kind="QUALITY_HOLD", reason="synthetic hold", applied_by=by)
    MaterialReservation.objects.filter(pk=res.pk).update(suspended_at=Now(), suspended_by_hold=hold)
    MaterialLot.objects.filter(pk=lt.pk).update(quality_status="ON_HOLD")
    assert _bal(lt, where) == (D("5"), D("3"))  # suspended, not deleted (INV-06-05)
    with refused("LOT_ON_QUALITY_HOLD"):
        f.issue(res, "1", by)
    with refused("LOT_ON_QUALITY_HOLD"):
        f.reserve(ln, lt, where, "1")
    with refused("ck_warehouse_reservation_resume_lot_released"):
        MaterialReservation.objects.filter(pk=res.pk).update(suspended_at=None, suspended_by_hold=None)
    with refused("ck_warehouse_reservation_suspended_active_only"):
        MaterialReservation.objects.filter(pk=res.pk).update(
            state="RELEASED", released_by=by, released_at=Now(), release_reason="synthetic release"
        )


# ======================================================================================== GAP
def test_wh04_gap_falls_only_by_warehouse_receipts_and_closes_at_zero() -> None:
    by = user()
    mat, _u = f.material()
    sep, ln = f.demand(mat, "10")
    with refused("ck_warehouse_gap_case_opens_full"):
        GapCase.objects.create(
            gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, qty_original=D("6"),
            qty_open=D("1"), uom_id=mat.base_uom_id, raised_by=by,
        )  # fmt: skip
    gap = GapCase.objects.create(
        gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, separation_line=ln,
        qty_original=D("6"), qty_open=D("6"), uom_id=mat.base_uom_id, raised_by=by,
    )  # fmt: skip
    with refused("GAP_UNCONFIRMED_RECEIPT"):  # Supply (or anyone) cannot lower it directly
        GapCase.objects.filter(pk=gap.pk).update(qty_open=D("0"))
    GapCase.objects.filter(pk=gap.pk).update(state="REFERRED_TO_SUPPLY")
    GapCase.objects.filter(pk=gap.pk).update(state="SUPPLY_ANNOUNCED")
    with refused("ck_warehouse_gap_case_closed_zero"):  # an announcement never closes (WH-04)
        GapCase.objects.filter(pk=gap.pk).update(state="CLOSED", closed_by=by, closed_at=Now())
    _lt, _where, entry = f.received_lot("4", material=mat, by=by)
    with refused("ck_warehouse_gap_receipt_allocation_within_receipt"):
        f.allocate(gap, entry, "5", by)
    f.allocate(gap, entry, "4", by)
    gap.refresh_from_db()
    assert gap.qty_open == D("2")
    _lt2, _w2, entry2 = f.received_lot("5", material=mat, by=by)
    with refused("ck_warehouse_gap_receipt_allocation_within_gap"):
        f.allocate(gap, entry2, "3", by)
    other, _u2 = f.material()
    _lt3, _w3, wrong = f.received_lot("5", material=other, by=by)
    with refused("ck_warehouse_gap_receipt_allocation_entry"):
        f.allocate(gap, wrong, "1", by)
    f.allocate(gap, entry2, "2", by)
    GapCase.objects.filter(pk=gap.pk).update(state="CLOSED", closed_by=by, closed_at=Now())
    with refused("ck_warehouse_gap_receipt_allocation_gap_open"):
        f.allocate(gap, entry2, "1", by)


def test_rev0611_receipt_allocated_to_a_gap_is_never_reversed_and_the_gap_stays_unchanged() -> None:
    """REV-0611 (WH-04 / INV-06-07): a RECEIPT entry with a GAP allocation cannot be reversed, so a GAP is
    never closed by a receipt declared wrong. Re-opening the GAP on reversal is DEC-098 (open): not built."""
    by = user()
    mat, _u = f.material()
    sep, ln = f.demand(mat, "10")
    gap = GapCase.objects.create(
        gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, separation_line=ln,
        qty_original=D("6"), qty_open=D("6"), uom_id=mat.base_uom_id, raised_by=by,
    )  # fmt: skip
    lt, where, entry = f.received_lot("6", material=mat, by=by)
    f.allocate(gap, entry, "6", by)
    with refused("RECEIPT_ALLOCATED_TO_GAP"):
        f.post("REVERSAL", lt, "6", by, from_location=where, reverses_entry=entry, reason="synthetic")
    gap.refresh_from_db()
    assert gap.qty_open == D("0")
    assert not StockLedgerEntry.objects.filter(reverses_entry=entry).exists()
    assert _bal(lt, where) == (D("6"), D("0"))
    # a not allocated receipt is still reversible, and a reversed receipt is never allocated afterwards
    gap2 = GapCase.objects.create(
        gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, qty_original=D("2"),
        qty_open=D("2"), uom_id=mat.base_uom_id, raised_by=by,
    )  # fmt: skip
    lt2, w2, entry2 = f.received_lot("2", material=mat, by=by)
    f.post("REVERSAL", lt2, "2", by, from_location=w2, reverses_entry=entry2, reason="synthetic")
    with refused("ck_warehouse_gap_receipt_allocation_entry"):
        f.allocate(gap2, entry2, "1", by)
    gap2.refresh_from_db()
    assert gap2.qty_open == D("2")


# ======================================================================================== snapshot / raw
# cells
def test_wh01_one_snapshot_per_rahkaran_batch_accounted_by_another_person_never_older() -> None:
    uploader, manager = user(), user()
    batch, row = f.rahkaran_batch(uploader, status="STAGED")
    snap = f.snapshot(batch)
    with refused("uq_warehouse_source_snapshot_batch"):
        f.snapshot(batch)
    other_batch, _r = f2.staging()
    with refused("ck_warehouse_source_snapshot_rahkaran_batch"):
        f.snapshot(other_batch, source_id=batch.source_id)
    mat, unit = f.material()
    SourceSnapshotLine.objects.create(
        snapshot=snap,
        staging_row=row,
        source_cell_ref="A2",
        material=mat,
        item_code_text="SYN-1",
        uom_label="syn",
        uom=unit,
        opening_qty=D("-2"),
        inbound_qty=D("5"),
        outbound_qty=D("1"),
        closing_qty=D("2"),
        balance_check="OK",
        match_status="MATCHED",
    )  # fmt: skip  (signed evidence: a negative opening is kept as it is)
    row2 = StagingRow.objects.create(
        batch=batch, sheet_name="SyntheticSheet", row_number=2, payload={"synthetic": True},
        payload_sha256=row.payload_sha256,
    )  # fmt: skip
    with refused("ck_warehouse_snapshot_line_balance_check"):
        SourceSnapshotLine.objects.create(
            snapshot=snap, staging_row=row2, source_cell_ref="A3", item_code_text="SYN-2",
            uom_label="syn", opening_qty=D("1"), inbound_qty=D("1"), outbound_qty=D("0"), closing_qty=D("5"),
            balance_check="OK", match_status="UNMATCHED",
        )  # fmt: skip
    with refused("ck_warehouse_source_snapshot_batch_validated"):
        SourceSnapshot.objects.filter(pk=snap.pk).update(
            status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
        )
    ImportBatch.objects.filter(pk=batch.pk).update(status="VALIDATED", validated_at=Now())
    with refused("ck_warehouse_source_snapshot_accounted_not_uploader"):
        SourceSnapshot.objects.filter(pk=snap.pk).update(
            status="ACCOUNTED", accounted_by=uploader, accounted_at=Now()
        )
    SourceSnapshot.objects.filter(pk=snap.pk).update(
        status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
    )
    with refused("ck_warehouse_source_snapshot_frozen"):  # content frozen after STAGED
        SourceSnapshot.objects.filter(pk=snap.pk).update(line_count=5)
    with refused("ck_warehouse_source_snapshot_line_open_only"):
        SourceSnapshotLine.objects.create(
            snapshot=snap, staging_row=row, source_cell_ref="A4", item_code_text="SYN-3", uom_label="syn",
            balance_check="INCOMPLETE", match_status="UNMATCHED",
        )  # fmt: skip
    with refused("append-only"):
        SourceSnapshotLine.objects.filter(snapshot=snap).update(closing_qty=D("9"))
    older_batch, _r2 = f.rahkaran_batch(uploader, status="VALIDATED")
    older = f.snapshot(older_batch, as_of=f.T0.replace(day=1, month=3))
    with refused("SNAPSHOT_OLDER_THAN_CURRENT"):
        SourceSnapshot.objects.filter(pk=older.pk).update(
            status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
        )
    newer = f.snapshot(f.rahkaran_batch(uploader, status="VALIDATED")[0], as_of=f.T0.replace(month=5))
    with refused("uq_warehouse_source_snapshot_one_current"):
        SourceSnapshot.objects.filter(pk=newer.pk).update(
            status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
        )
    SourceSnapshot.objects.filter(pk=snap.pk).update(status="SUPERSEDED", superseded_by=newer)
    SourceSnapshot.objects.filter(pk=newer.pk).update(
        status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
    )
    assert SourceSnapshot.objects.filter(source_id=batch.source_id, status="ACCOUNTED").count() == 1


def test_wh05_raw_cells_keep_value_type_and_formula_exactly_and_never_change() -> None:
    batch, _row = f.rahkaran_batch(status="STAGED")
    formula = "=SUM(B2:B9)*1"  # synthetic formula text (never evaluated)
    cell = SourceCell.objects.create(
        batch=batch, sheet_name="SyntheticSheet", cell_ref="C10", cell_type="FORMULA", raw_value=None,
        formula_text=formula, cached_value="  0012.50 ", normalized_value="12.5",
        transform_rule_version="syn-v1",
    )  # fmt: skip
    cell.refresh_from_db()
    assert (cell.formula_text, cell.cached_value) == (formula, "  0012.50 ")  # never trimmed / re-typed
    SourceCell.objects.create(
        batch=batch, sheet_name="SyntheticSheet", cell_ref="A1", cell_type="STRING",
        raw_value="00012345678901", transform_rule_version="syn-v1",
    )  # fmt: skip
    assert (
        SourceCell.objects.get(batch=batch, cell_ref="A1").raw_value == "00012345678901"
    )  # leading zeros kept
    with refused("ck_integration_source_cell_formula"):
        SourceCell.objects.create(
            batch=batch, sheet_name="SyntheticSheet", cell_ref="D1", cell_type="NUMBER", raw_value="1",
            formula_text="=1", transform_rule_version="syn-v1",
        )  # fmt: skip
    with refused("ck_integration_source_cell_ref"):
        SourceCell.objects.create(
            batch=batch,
            sheet_name="SyntheticSheet",
            cell_ref="a1",
            cell_type="EMPTY",
            transform_rule_version="v1",
        )
    with refused("uq_integration_source_cell_ref"):
        SourceCell.objects.create(
            batch=batch,
            sheet_name="SyntheticSheet",
            cell_ref="C10",
            cell_type="EMPTY",
            transform_rule_version="v1",
        )
    with refused("append-only"):
        SourceCell.objects.filter(pk=cell.pk).update(normalized_value="13")
    ImportBatch.objects.filter(pk=batch.pk).update(status="VALIDATED", validated_at=Now())
    with refused("ck_integration_source_cell_batch_staging"):
        SourceCell.objects.create(
            batch=batch,
            sheet_name="SyntheticSheet",
            cell_ref="E1",
            cell_type="EMPTY",
            transform_rule_version="v1",
        )


def test_import_profile_revision_maker_checker_one_approved_and_current_is_approved() -> None:
    maker, checker = user(), user()
    batch, _r = f.rahkaran_batch()
    prof = ImportProfile.objects.create(
        code=f"syn_profile_{f._n()}", name_fa=f"پروفایل ساختگی {f.SYN}", source_id=batch.source_id,
        target="RAHKARAN_STOCK_SNAPSHOT", created_by=maker,
    )  # fmt: skip
    with refused("ck_integration_import_profile_active_has_revision"):
        ImportProfile.objects.filter(pk=prof.pk).update(status="ACTIVE")

    def rev(no: int) -> ImportProfileRevision:
        return ImportProfileRevision.objects.create(
            profile=prof, revision_no=no, sheet_name="SyntheticSheet", header_row=1,
            header_mappings=[{"source_header": "SYN-H1", "target_field": "item_code"}],
            change_reason="synthetic mapping", proposed_by=maker, created_by=maker,
        )  # fmt: skip

    r1, r2 = rev(1), rev(2)
    with refused("ck_integration_import_profile_current_revision"):
        ImportProfile.objects.filter(pk=prof.pk).update(current_revision=r1)
    with refused("ck_integration_profile_revision_decided_by_other"):
        ImportProfileRevision.objects.filter(pk=r1.pk).update(
            status="APPROVED", decided_by=maker, decided_at=Now()
        )
    ImportProfileRevision.objects.filter(pk=r1.pk).update(
        status="APPROVED", decided_by=checker, decided_at=Now()
    )
    with refused("uq_integration_profile_revision_one_approved"):
        ImportProfileRevision.objects.filter(pk=r2.pk).update(
            status="APPROVED", decided_by=checker, decided_at=Now()
        )
    with refused("ck_integration_import_profile_revision_frozen"):
        ImportProfileRevision.objects.filter(pk=r1.pk).update(header_row=2)
    ImportProfile.objects.filter(pk=prof.pk).update(current_revision=r1, status="ACTIVE")


def test_import_profile_revision_decision_changes_only_the_decision() -> None:
    """0059 (06.6): an UPDATE that approves / rejects a revision and rewrites its content in the same
    statement is refused; approving with a decision reason and editing a PROPOSED revision stay allowed."""
    maker, checker = user(), user()
    batch, _r = f.rahkaran_batch()
    prof = ImportProfile.objects.create(
        code=f"syn_profile_{f._n()}", name_fa=f"پروفایل ساختگی {f.SYN}", source_id=batch.source_id,
        target="RAHKARAN_STOCK_SNAPSHOT", created_by=maker,
    )  # fmt: skip

    def rev(no: int) -> ImportProfileRevision:
        return ImportProfileRevision.objects.create(
            profile=prof, revision_no=no, sheet_name="SyntheticSheet", header_row=1,
            header_mappings=[{"source_header": "SYN-H1", "target_field": "item_code"}],
            change_reason="synthetic mapping", proposed_by=maker, created_by=maker,
        )  # fmt: skip

    r1, r2 = rev(1), rev(2)
    sneaky: list[dict[str, Any]] = [
        {"header_row": 2},
        {"sheet_name": "OtherSheet"},
        {"header_mappings": [{"source_header": "SYN-H9", "target_field": "item_code"}]},
        {"unit_declarations": [{"source_label": "SYN-U", "uom": "PCS"}]},
        {"change_reason": "rewritten by the approver"},
    ]
    for change in sneaky:
        with refused("ck_integration_import_profile_revision_decision_only"):
            ImportProfileRevision.objects.filter(pk=r1.pk).update(
                status="APPROVED", decided_by=checker, decided_at=Now(), **change
            )
    with refused("ck_integration_import_profile_revision_decision_only"):
        ImportProfileRevision.objects.filter(pk=r2.pk).update(
            status="REJECTED",
            decided_by=checker,
            decided_at=Now(),
            decision_reason="synthetic no",
            header_row=3,
        )
    ImportProfileRevision.objects.filter(pk=r2.pk).update(header_row=4)  # PROPOSED: content may still change
    ImportProfileRevision.objects.filter(pk=r1.pk).update(
        status="APPROVED", decided_by=checker, decided_at=Now(), decision_reason="synthetic ok"
    )
    r1.refresh_from_db()
    assert (r1.status, r1.header_row, r1.sheet_name, r1.decision_reason) == (
        "APPROVED",
        1,
        "SyntheticSheet",
        "synthetic ok",
    )
    with refused("ck_integration_import_profile_revision_decision_only"):
        ImportProfileRevision.objects.filter(pk=r1.pk).update(status="RETIRED", header_row=5)


def test_reconciliation_on_accounted_snapshot_signed_off_by_other_without_open_findings() -> None:
    uploader, manager, officer = user(), user(), user()
    batch, _row = f.rahkaran_batch(uploader, status="VALIDATED")
    snap = f.snapshot(batch)
    with refused("ck_integration_reconciliation_snapshot_accounted"):
        ErpReconciliation.objects.create(source_snapshot=snap, operational_as_of=f.T0, created_by=officer)
    SourceSnapshot.objects.filter(pk=snap.pk).update(
        status="ACCOUNTED", accounted_by=manager, accounted_at=Now()
    )
    rec = ErpReconciliation.objects.create(source_snapshot=snap, operational_as_of=f.T0, created_by=officer)
    fnd = ReconciliationFinding.objects.create(
        reconciliation=rec, entity_reference="SYN-ITEM", erp_value=D("-1"), operational_value=D("2"),
        difference=D("-3"), created_by=officer,
    )  # fmt: skip
    with refused("ck_integration_finding_difference"):
        ReconciliationFinding.objects.create(
            reconciliation=rec, entity_reference="SYN-ITEM-2", erp_value=D("1"), operational_value=D("2"),
            difference=D("5"), created_by=officer,
        )  # fmt: skip
    with refused("ck_integration_reconciliation_no_open_finding"):
        ErpReconciliation.objects.filter(pk=rec.pk).update(
            status="SIGNED_OFF", signed_off_by=manager, signed_off_at=Now()
        )
    with refused("ck_integration_finding_erp_adjustment_task"):
        ReconciliationFinding.objects.filter(pk=fnd.pk).update(
            status="DECIDED", resolution_type="ERP_ADJUSTMENT_REQUESTED", decided_by=manager,
            decided_at=Now(), note="synthetic decision",
        )  # fmt: skip
    ReconciliationFinding.objects.filter(pk=fnd.pk).update(
        status="DECIDED",
        resolution_type="EXPLAINED",
        decided_by=manager,
        decided_at=Now(),
        note="synthetic note",
    )
    with refused("ck_integration_reconciliation_signed_off_by_other"):
        ErpReconciliation.objects.filter(pk=rec.pk).update(
            status="SIGNED_OFF", signed_off_by=officer, signed_off_at=Now()
        )
    ErpReconciliation.objects.filter(pk=rec.pk).update(
        status="SIGNED_OFF", signed_off_by=manager, signed_off_at=Now()
    )
    with refused("ck_integration_reconciliation_finding_open_only"):
        ReconciliationFinding.objects.create(
            reconciliation=rec, entity_reference="SYN-LATE", created_by=officer
        )


# ======================================================================================== counts / supply
def test_count_adjustment_needs_an_approved_count_whose_approver_counted_nothing() -> None:
    creator, counter, approver = user(), user(), user()
    lt, where, _e = f.received_lot("10", by=creator)
    cc = CycleCount.objects.create(count_no=f"SYN-CC-{f._n()}", kind="CYCLE", created_by=creator)
    CycleCountLine.objects.create(
        cycle_count=cc, material_id=lt.material_id, lot=lt, location=where, uom_id=lt.uom_id,
        counted_qty=D("9"), expected_qty=D("10"), variance_qty=D("-1"), counted_by=counter,
        created_by=counter,
    )  # fmt: skip
    with refused("ck_warehouse_cycle_count_line_variance"):
        CycleCountLine.objects.create(
            cycle_count=cc, material_id=lt.material_id, location=f.bin_location(), uom_id=lt.uom_id,
            counted_qty=D("9"), expected_qty=D("10"), variance_qty=D("1"), counted_by=counter,
        )  # fmt: skip
    CycleCount.objects.filter(pk=cc.pk).update(status="SUBMITTED", submitted_at=Now())
    with refused("ck_warehouse_cycle_count_line_open_only"):
        CycleCountLine.objects.filter(cycle_count=cc).update(counted_qty=D("8"), variance_qty=D("-2"))
    with refused("ck_warehouse_cycle_count_approver_not_counter"):
        CycleCount.objects.filter(pk=cc.pk).update(status="APPROVED", approved_by=counter, approved_at=Now())
    with refused("ck_warehouse_cycle_count_decided_by_other"):
        CycleCount.objects.filter(pk=cc.pk).update(status="APPROVED", approved_by=creator, approved_at=Now())
    CycleCount.objects.filter(pk=cc.pk).update(status="APPROVED", approved_by=approver, approved_at=Now())
    f.post("COUNT_ADJUSTMENT_OUT", lt, "1", approver, from_location=where, cycle_count=cc)
    assert _bal(lt, where) == (D("9"), D("0"))


def test_supply_requisition_maker_checker_order_line_eta_history_and_received_view() -> None:
    req_by, mgr, wh = user(), user(), user()
    mat, unit = f.material()
    pr = PurchaseRequisition.objects.create(
        requisition_no=f"SYN-PR-{f._n()}", material=mat, qty=D("10"), uom=unit, origin="MANUAL",
        requested_by=req_by, created_by=req_by,
    )  # fmt: skip
    with refused("ck_supply_requisition_origin_ref"):
        PurchaseRequisition.objects.create(
            requisition_no=f"SYN-PR-{f._n()}",
            material=mat,
            qty=D("1"),
            uom=unit,
            origin="GAP",
            requested_by=req_by,
        )
    sup = Supplier.objects.create(code=f"SYN-{f._n().upper()}", name_fa=f"تأمین‌کننده ساختگی {f.SYN}")
    order = SupplyOrder.objects.create(
        order_no=f"SYN-PO-{f._n()}", supplier=sup, rahkaran_po_ref="SYN-000123"
    )
    with refused("ck_supply_order_line_requisition_approved"):
        SupplyOrderLine.objects.create(
            supply_order=order,
            line_no=1,
            purchase_requisition=pr,
            material=mat,
            ordered_qty=D("10"),
            uom=unit,
        )
    with refused("ck_supply_requisition_decided_by_other"):
        PurchaseRequisition.objects.filter(pk=pr.pk).update(
            status="APPROVED", approved_by=req_by, approved_at=Now()
        )
    PurchaseRequisition.objects.filter(pk=pr.pk).update(status="APPROVED", approved_by=mgr, approved_at=Now())
    line = SupplyOrderLine.objects.create(
        supply_order=order, line_no=1, purchase_requisition=pr, material=mat, ordered_qty=D("10"), uom=unit,
        announced_qty=D("10"),
    )  # fmt: skip
    e1 = EtaRevision.objects.create(
        supply_order=order, supply_order_line=line, seq=1, eta=f.T0.date(), basis="SUPPLY_ESTIMATE",
        reason="synthetic eta", recorded_by=mgr,
    )  # fmt: skip
    with refused("ck_supply_eta_revision_supersedes"):
        EtaRevision.objects.create(
            supply_order=order, supply_order_line=line, seq=2, eta=f.T0.date(), basis="SUPPLIER_CONFIRMED",
            reason="synthetic eta", recorded_by=mgr,
        )  # fmt: skip
    EtaRevision.objects.create(
        supply_order=order, supply_order_line=line, seq=2, eta=f.T0.date(), basis="SUPPLIER_CONFIRMED",
        reason="synthetic eta 2", supersedes=e1, recorded_by=mgr,
    )  # fmt: skip
    with refused("append-only"):
        EtaRevision.objects.filter(pk=e1.pk).update(reason="rewritten")

    def received() -> Decimal:
        return D(
            _rows(
                "SELECT received_qty FROM supply_order_line_received_v WHERE supply_order_line_id = %s",
                [line.pk],
            )[0][0]
        )

    assert received() == D("0")  # an announcement is not a receipt (WH-04)
    rc = f.receipt(wh, supply_order=order)
    where = f.bin_location()
    lt = f.lot(mat, wh, receipt=rc, supply_order_line=line)
    entry = f.post("RECEIPT", lt, "7", wh, to_location=where, receipt=rc)
    assert received() == D("7")
    f.post(
        "REVERSAL", lt, "7", wh, from_location=where, reverses_entry=entry, reason="synthetic wrong receipt"
    )
    assert received() == D("0")
    SupplyOrder.objects.filter(pk=order.pk).update(status="CANCELLED", cancel_reason="synthetic cancel")
    with refused("ck_warehouse_receipt_supply_order_open"):
        f.receipt(wh, supply_order=order)
