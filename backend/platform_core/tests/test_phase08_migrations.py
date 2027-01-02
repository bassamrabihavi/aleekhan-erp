"""PHASE_08 / 08.2 (WORK-AHEAD) migrations: reverse to the PHASE_07 head and forward again on the test
database. The reverse leaves no quality table, function or trigger and changes nothing else but the matrix
rows of part d; forward restores the identical schema; it is refused while a row exists.
The migration names live in ``phase08_names`` only. Synthetic data only."""

from __future__ import annotations

import re
from importlib import import_module

import pytest
from django.conf import settings
from django.db import connection, transaction

from platform_core.devtools import phase08_factories as f
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools import phase08_product_factories as p
from platform_core.tests import phase08_names as names
from platform_core.tests import phase09_names as p09
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.test_phase04_migrations import (
    _applied,
    _catalogue,
    _leaf,
    _migrate,
    _rows,
    _snapshot,
)
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

GUARDS = import_module(f"platform_core.migrations.{names.GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.ROLLBACK_GUARD}")
PRODUCT_SEED = import_module(f"platform_core.migrations.{names.PRODUCT_ROLLBACK_GUARD}")
P07_HEAD = (names.APP, names.BEFORE)

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def test_reverse_to_the_phase07_head_and_forward_restore_the_same_schema() -> None:
    assert _leaf() == p09.HEAD
    whole, catalogue = _snapshot(), _catalogue()
    try:
        # 0909 replaces functions of earlier phases; ``test_phase09_migrations`` proves its reverse on its own
        _migrate((p09.APP, p09.DELIVERY_ROLLBACK_GUARD))
        before = _snapshot()
        _migrate(P07_HEAD)
        applied = _applied()
        assert not set(names.MIGRATIONS) & applied and names.BEFORE in applied
        assert not _rows("SELECT 1 FROM pg_tables WHERE tablename LIKE 'quality\\_%%'", [])
        assert not _rows("SELECT 1 FROM pg_proc WHERE proname LIKE 'phase08%%'", [])
        rest = _snapshot()
        for part, rows in before.items():  # nothing outside the quality and the later tables changed
            own = [
                r
                for r in rows
                if not str(r[0]).startswith(("quality_", "phase08", "dispatch_", "fg_", "phase09"))
                and not any("_p08_" in str(v) for v in r)  # 0807: the release guard of DEC-151
                # 0907, agreed with PHASE_07: a trigger of PHASE_09 on production_fg_receipt
                and not any("trg_dispatch_return_follows_reversal" in str(v) for v in r)
            ]
            assert rest[part] == own, part
        assert _catalogue() == names.without_v80(catalogue)
    finally:
        _migrate(_leaf())
    assert _snapshot() == whole
    assert _catalogue() == catalogue


def test_reverse_is_refused_while_a_quality_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    g = f.grade("A+")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE08_ROLLBACK_REFUSED: .*quality_grade"):
            _migrate(P07_HEAD)
        # the empty product tables and the matrix (nobody holds a new role) go first, then the guard refuses
        assert {names.CORE, names.GUARDS, names.ROLLBACK_GUARD} <= _applied()
        assert _rows("SELECT code FROM quality_grade") == [("A+",)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE quality_grade DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM quality_grade WHERE id = %s", [str(g.pk)])
            finally:
                cur.execute("ALTER TABLE quality_grade ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == p09.HEAD


def test_reverse_of_the_product_tables_alone_is_refused_while_a_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    row = p.Goods()
    insp = row.inspection(row.submission(2))
    with pytest.raises(RuntimeError, match=r"PHASE08_PRODUCT_ROLLBACK_REFUSED: .*quality_inspection"):
        _migrate((names.APP, names.MATRIX))
    # the rights of 8.1 and the empty tables of the lot inspection went first, then the guard refused
    assert set(names.MIGRATIONS) - _applied() == {
        names.INCOMING,
        names.MATRIX_V81,
        names.COUNT_RAISE,
        names.REMNANTS,
        names.MATRIX_V82,
    }
    assert _rows("SELECT id FROM quality_inspection") == [(insp.pk,)]
    _migrate(_leaf())  # also the empty tables of PHASE_09


def test_reverse_of_the_lot_inspection_is_refused_while_a_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    before = _snapshot()
    _migrate((names.APP, names.PRODUCT_ROLLBACK_GUARD))
    assert not _rows("SELECT 1 FROM pg_tables WHERE tablename LIKE 'quality\\_lot\\_%%'", [])
    assert not _rows("SELECT 1 FROM pg_trigger WHERE tgname LIKE '%%\\_p08\\_%%'", [])
    _migrate(_leaf())
    assert _snapshot() == before
    with transaction.atomic():
        lt, _hold = lf.quarantined()
        row = lf.draft(lt)
    with pytest.raises(RuntimeError, match="PHASE08_LOT_INSPECTION_ROLLBACK_REFUSED"):
        _migrate((names.APP, names.PRODUCT_ROLLBACK_GUARD))
    assert set(names.MIGRATIONS) - _applied() == {
        names.MATRIX_V81,
        names.COUNT_RAISE,
        names.REMNANTS,
        names.MATRIX_V82,
    }
    assert _rows("SELECT id FROM quality_lot_inspection") == [(row.pk,)]
    _migrate(_leaf())  # the empty tables of PHASE_09 above it are gone already


def test_the_rollback_guard_covers_every_table_and_the_names_fit_the_outbox_format() -> None:
    assert SEED.DATA_TABLES == GUARDS.PHASE08_TABLES
    assert PRODUCT_SEED.DATA_TABLES == names.PRODUCT_TABLES
    for name in names.MIGRATIONS:  # ck_outbox_event_schema_migration_fmt
        assert re.fullmatch(r"[a-z][a-z0-9_]*\.[0-9]{4}_[a-z0-9_]+", f"{names.APP}.{name}")
