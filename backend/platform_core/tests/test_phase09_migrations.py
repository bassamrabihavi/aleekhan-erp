"""PHASE_09 / 09.2 (parts A, B1 and B2, WORK-AHEAD) migrations: reverse to the PHASE_08 head and forward again
on the test database. The reverse leaves no dispatch table, function or trigger and changes nothing else;
forward restores the identical schema; it is refused while a row exists. The migration names live in
``phase09_names`` only. Synthetic data only."""

from __future__ import annotations

import re
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase09_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.tests import phase09_names as names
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
STOCK_SEED = import_module(f"platform_core.migrations.{names.STOCK_ROLLBACK_GUARD}")
STOCK_GUARDS = import_module(f"platform_core.migrations.{names.STOCK_GUARDS}")
DELIVERY_SEED = import_module(f"platform_core.migrations.{names.DELIVERY_ROLLBACK_GUARD}")
PART_A = (names.CORE, names.GUARDS, names.ROLLBACK_GUARD)
PART_B1 = (names.STOCK, names.STOCK_GUARDS, names.STOCK_ROLLBACK_GUARD)
P08_HEAD = (names.APP, names.BEFORE)

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def test_reverse_to_the_phase08_head_and_forward_restore_the_same_schema() -> None:
    assert _leaf() == names.HEAD
    before, catalogue = _snapshot(), _catalogue()
    ours = [
        r for r in before["triggers"] if r[1].startswith("trg_dispatch_") and not r[0].startswith("dispatch_")
    ]
    assert [r[:2] for r in ours] == [("production_fg_receipt", "trg_dispatch_return_follows_reversal")]
    try:
        _migrate(P08_HEAD)
        applied = _applied()
        assert not set(names.MIGRATIONS) & applied and names.BEFORE in applied
        assert not _rows("SELECT 1 FROM pg_tables WHERE tablename LIKE 'dispatch\\_%%'", [])
        assert not _rows("SELECT 1 FROM pg_proc WHERE proname LIKE 'phase09%%'", [])
        rest = _snapshot()
        for part, rows in before.items():  # nothing outside the dispatch tables changed
            own = [r for r in rows if not str(r[0]).startswith(("dispatch_", "fg_", "phase09"))]
            assert rest[part] == [r for r in own if r[1] != ours[0][1]], part
        assert _catalogue() == catalogue
    finally:
        _migrate(_leaf())
    assert _snapshot() == before
    assert _catalogue() == catalogue


def test_reverse_of_the_stock_tables_leaves_part_a_as_it_was() -> None:
    before = _snapshot()
    try:
        _migrate((names.APP, names.ROLLBACK_GUARD))
        assert set(names.MIGRATIONS) & _applied() == set(PART_A)
        left = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE tablename LIKE 'fg\\_%%'", [])}
        assert left == {"fg_location"}
        guards = _rows("SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_fg_location_g_guard'", [])
        assert guards == [(0,)]
        functions = _rows("SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase09%%'", [])
        assert functions == [(GUARDS.FUNCTIONS_SQL.count("CREATE FUNCTION"),)]
    finally:
        _migrate(_leaf())
    assert _snapshot() == before


def _bodies() -> dict[str, str]:
    """The text of every function of the phase."""
    return {
        str(n): str(b)
        for n, b in _rows("SELECT proname, prosrc FROM pg_proc WHERE proname LIKE 'phase09%%'", [])
    }


def _frozen(module: Any) -> dict[str, str]:
    found = re.findall(r"CREATE FUNCTION (\w+)\(.*?AS \$fn\$(.*?)\$fn\$;", module.FUNCTIONS_SQL, re.DOTALL)
    return dict(found)


def test_reverse_of_the_delivery_brings_the_stock_side_back_as_it_was() -> None:
    """The replaced functions, columns, checks and trigger lists of 0903 / 0904 return word for word."""
    before = _snapshot()
    try:
        _migrate((names.APP, names.STOCK_ROLLBACK_GUARD))
        assert set(names.MIGRATIONS) & _applied() == {*PART_A, *PART_B1}
        assert _bodies() == {**_frozen(GUARDS), **_frozen(STOCK_GUARDS)}
        gone = list(names.DELIVERY_TABLES)
        assert not _rows("SELECT 1 FROM pg_tables WHERE tablename = ANY(%s)", [gone])
        columns = _rows(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_name = ANY(%s) AND column_name = ANY(%s)",
            [list(names.STOCK_TABLES), ["return_id", "pick_id", "return_outcome_id"]],
        )
        assert columns == [(0,)]
        required = _rows(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name = 'fg_stock_balance' AND column_name = 'qc_release_id'",
            [],
        )
        assert required == [("NO",)]
    finally:
        _migrate(_leaf())
    assert _snapshot() == before


def test_reverse_is_refused_while_a_delivery_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    who = user().pk
    # TEST-ONLY: no row of the delivery side stands alone, so this one is written with guards and keys off
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(
            "INSERT INTO dispatch_serial_closeout (id, serial_id, seq, action, cause, ordered_qty,"
            " in_transit_qty, delivered_qty, open_returns, triggered_by_id, recorded_at)"
            " VALUES (%s, %s, 1, 'CLOSE', 'DISPATCHED', 1, 1, 0, 0, %s, now())",
            [who, who, who],
        )
        cur.execute("SET session_replication_role = origin")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE09_ROLLBACK_REFUSED: .*dispatch_serial_closeout"):
            _migrate((names.APP, names.STOCK_ROLLBACK_GUARD))
        assert set(names.MIGRATIONS) <= _applied()
    finally:
        with connection.cursor() as cur:
            cur.execute("SET session_replication_role = replica")
            cur.execute("DELETE FROM dispatch_serial_closeout")
            cur.execute("SET session_replication_role = origin")
        _migrate(_leaf())


def test_reverse_is_refused_while_a_stock_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    c = f.count(f.location(code="SYN-RB"))
    try:
        with pytest.raises(RuntimeError, match=r"PHASE09_ROLLBACK_REFUSED: .*fg_count"):
            _migrate((names.APP, names.ROLLBACK_GUARD))
        assert {*PART_A, *PART_B1} <= _applied()  # the empty delivery tables above went first
        assert _rows("SELECT id FROM fg_count") == [(c.pk,)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic rows (no-delete triggers by design)
        with connection.cursor() as cur:
            for table in ("fg_count", "fg_location"):
                cur.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")
                cur.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names
                cur.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER")
        _migrate(_leaf())


def test_reverse_is_refused_while_a_dispatch_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    loc = f.location(code="SYN-RB")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE09_ROLLBACK_REFUSED: .*fg_location"):
            _migrate(P08_HEAD)
        assert set(PART_A) <= _applied()  # the empty stock tables above went first
        assert _rows("SELECT code FROM fg_location") == [("SYN-RB",)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE fg_location DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM fg_location WHERE id = %s", [str(loc.pk)])
            finally:
                cur.execute("ALTER TABLE fg_location ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == names.HEAD


def test_the_rollback_guard_covers_every_table_and_the_names_fit_the_outbox_format() -> None:
    assert SEED.DATA_TABLES == names.CORE_TABLES and STOCK_SEED.DATA_TABLES == names.STOCK_TABLES
    assert DELIVERY_SEED.DATA_TABLES == names.DELIVERY_TABLES
    for name in names.MIGRATIONS:  # ck_outbox_event_schema_migration_fmt
        assert re.fullmatch(r"[a-z][a-z0-9_]*\.[0-9]{4}_[a-z0-9_]+", f"{names.APP}.{name}")
