"""PHASE_06 / 06.2 migrations 0051-0054 (+ 06.3 R1 0055): reverse to 0050 (the PHASE_05 head) and forward
again on the test database. Reverse leaves no PHASE_06 table, view, function or trigger and keeps every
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
HEAD = (APP, "0055_phase06_snapshot_same_as_of")  # 06.3 R1: 0055 on top of 0054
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
        # 0055 and 0054 (no v6.0 role holder) reverse first, then 0053 refuses: the PHASE_06 tables stay
        assert P06_MIGRATIONS - {"0054_dec094_matrix_v60", "0055_phase06_snapshot_same_as_of"} <= _applied()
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
