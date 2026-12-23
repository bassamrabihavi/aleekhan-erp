"""PHASE_06 / 06.2 migrations 0051-0054 (+ 06.3 R1 0055, + 06.4 0056 DEC-095 (c), 0057 REV-0641): reverse
to 0050 (the PHASE_05 head) and forward again on the test database. Reverse leaves no PHASE_06 table, view,
function or trigger and keeps every
PHASE_05 object and the catalogue except the matrix v6.0 rows of 0054 (0053 seeds nothing; the reverse of
0054 is pinned by test_phase06_matrix.py); forward restores a schema and catalogue identical to
the one before (columns, constraint / index / FK definitions and names, triggers, function bodies). A reverse
with a PHASE_06 row is refused and the database stays at the head. The database is always migrated back to the
leaf migration (finally block). Synthetic data only."""

from __future__ import annotations

from importlib import import_module

import pytest
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase07_factories as f7
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import (
    drop_all_added_kind_counters as _drop_synthetic_new_kind_counters,
)
from platform_core.tests.test_phase04_migrations import (
    APP,
    _applied,
    _catalogue,
    _leaf,
    _migrate,
    _rows,
    _snapshot,
)
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase05_migrations import without_v60

P05_HEAD = (APP, "0050_phase05_integration")
HEAD = (APP, f7.migration_name("phase07_matrix_v70"))  # PHASE_07 (07.2) sits on top
GUARDS06 = import_module("platform_core.migrations.0052_phase06_db_guards")
SEED06 = import_module("platform_core.migrations.0053_phase06_rollback_guard")
GUARDS05 = import_module("platform_core.migrations.0047_phase05_db_guards")
INTEG05 = import_module("platform_core.migrations.0050_phase05_integration")
P06_MIGRATIONS = {
    "0051_phase06_schema",
    "0052_phase06_db_guards",
    "0053_phase06_rollback_guard",
    "0054_dec094_matrix_v60",
    "0055_phase06_snapshot_same_as_of",
    "0056_phase06_unlotted_opening",
    "0057_phase06_count_entry_mark",
}

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def _tables() -> set[str]:
    return {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}


def test_0051_0054_reverse_to_0050_and_forward_restore_the_same_schema_and_catalogue() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    assert set(GUARDS06.PHASE06_TABLES) <= _tables()
    try:
        _migrate(P05_HEAD)
        assert not P06_MIGRATIONS & _applied()
        tables = _tables()
        assert not tables & set(GUARDS06.PHASE06_TABLES)
        assert set(GUARDS05.PHASE05_TABLES) | set(INTEG05.TABLES) <= tables  # PHASE_05 untouched
        assert (
            "supply_supplier_promise" in tables and "supply_fabrication_follow_up" in tables
        )  # PHASE_03 supply
        assert not _rows("SELECT 1 FROM pg_views WHERE viewname = 'supply_order_line_received_v'")
        assert not _rows("SELECT proname FROM pg_proc WHERE proname LIKE 'phase06%%'")
        assert (
            _rows(
                "SELECT count(*) FROM pg_proc "
                "WHERE proname IN ('phase03_state_guard', 'phase05_child_of_open')"
            )[0][0]
            == 2
        )
        assert _catalogue() == without_v60(catalogue_before)  # 0053 seeds nothing; 0054 = matrix v6.0
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before


def test_reverse_is_refused_while_a_phase06_row_exists_and_the_database_stays_at_the_head() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    with connection.cursor() as cur:
        cur.execute(
            "INSERT INTO supply_supplier (id, code, name_fa) VALUES (gen_random_uuid(), 'SYN-RB', 'ساختگی')"
        )
    try:
        with pytest.raises(RuntimeError, match=r"PHASE06_ROLLBACK_REFUSED: .*supply_supplier"):
            _migrate(P05_HEAD)
        # 0057, 0056, 0055 and 0054 (no v6.0 role holder, no UNLOTTED lot) reverse first, then 0053 refuses
        assert (
            P06_MIGRATIONS
            - {
                "0054_dec094_matrix_v60",
                "0055_phase06_snapshot_same_as_of",
                "0056_phase06_unlotted_opening",
                "0057_phase06_count_entry_mark",
            }
            <= _applied()
        )
        assert _rows("SELECT count(*) FROM supply_supplier WHERE code = 'SYN-RB'") == [(1,)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE supply_supplier DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM supply_supplier WHERE code = 'SYN-RB'")
            finally:
                cur.execute("ALTER TABLE supply_supplier ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == HEAD


def test_the_rollback_guard_covers_every_phase06_table() -> None:
    assert set(SEED06.DATA_TABLES) == set(GUARDS06.PHASE06_TABLES)
    assert len(SEED06.DATA_TABLES) == 27


U56_BEFORE = (APP, "0055_phase06_snapshot_same_as_of")


def test_0056_reverse_restores_0055_and_forward_restores_the_unlotted_schema() -> None:
    """DEC-095 (c): 0056 reverses cleanly while no UNLOTTED lot exists (constraints, trigger and function go,
    the 0051 lot-kind CHECK is back) and forward restores the identical schema."""
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before = _snapshot()
    try:
        _migrate(U56_BEFORE)
        assert "0056_phase06_unlotted_opening" not in _applied()
        assert not _rows("SELECT 1 FROM pg_proc WHERE proname = 'phase06_ledger_unlotted_guard'")
        assert not _rows(
            "SELECT 1 FROM pg_constraint WHERE conname IN "
            "('uq_warehouse_material_lot_one_unlotted', 'ck_warehouse_material_lot_unlotted_shape')"
        )
        ((src,),) = _rows(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'ck_warehouse_material_lot_lot_kind'"
        )
        assert "UNLOTTED" not in src and "REMNANT" in src
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before


def test_0056_reverse_is_refused_while_an_unlotted_lot_exists() -> None:
    from platform_core.devtools import phase06_factories as f6
    from platform_core.devtools.phase01_factories import user

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    f6.ensure_phase06_catalogue()
    mat, _unit = f6.material()
    lt = f6.lot(mat, user(), quality="QUARANTINE", lot_kind="UNLOTTED", lot_no="UNLOTTED")
    try:
        with pytest.raises(Exception, match=r"PHASE06_UNLOTTED_ROLLBACK_REFUSED"):
            _migrate(U56_BEFORE)
        assert "0056_phase06_unlotted_opening" in _applied()
        assert _rows("SELECT lot_kind FROM warehouse_material_lot WHERE id = %s", [str(lt.pk)]) == [
            ("UNLOTTED",)
        ]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic lot (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE warehouse_material_lot DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM warehouse_material_lot WHERE id = %s", [str(lt.pk)])
            finally:
                cur.execute("ALTER TABLE warehouse_material_lot ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == HEAD


U57_BEFORE = (APP, "0056_phase06_unlotted_opening")


def test_0057_reverse_drops_the_count_entry_mark_and_forward_restores_it() -> None:
    """REV-0641: 0057 only adds ``warehouse_cycle_count.scope_entry_mark`` and its CHECK; reverse drops both
    (0056 stays applied), forward restores the identical schema."""
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before = _snapshot()
    try:
        _migrate(U57_BEFORE)
        applied = _applied()
        assert "0057_phase06_count_entry_mark" not in applied and "0056_phase06_unlotted_opening" in applied
        assert not _rows(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'warehouse_cycle_count' AND column_name = 'scope_entry_mark'"
        )
        assert not _rows(
            "SELECT 1 FROM pg_constraint WHERE conname = 'ck_warehouse_cycle_count_scope_entry_mark'"
        )
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    ((src,),) = _rows(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname = 'ck_warehouse_cycle_count_scope_entry_mark'"
    )
    assert "scope_entry_mark" in src and "submitted_at" in src
