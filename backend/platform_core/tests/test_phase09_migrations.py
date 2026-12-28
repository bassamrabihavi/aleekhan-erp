"""PHASE_09 / 09.2 (parts A, B1 and B2, WORK-AHEAD) migrations: reverse to the PHASE_08 head and forward again
on the test database. The reverse leaves no dispatch table, function or trigger and changes nothing else;
forward restores the identical schema; it is refused while a row exists. The migration names live in
``phase09_names`` only. Synthetic data only."""

from __future__ import annotations

import re
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.db import connection, transaction
from django.db.migrations import RunSQL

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
STATUS = import_module(f"platform_core.migrations.{names.DELIVERY_STATUS}")
PART_A = (names.CORE, names.GUARDS, names.ROLLBACK_GUARD)
PART_B1 = (names.STOCK, names.STOCK_GUARDS, names.STOCK_ROLLBACK_GUARD)
P08_HEAD = (names.APP, names.BEFORE)

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def test_reverse_to_the_phase08_head_and_forward_restore_the_same_schema() -> None:
    assert _leaf() == names.HEAD
    whole, catalogue = _snapshot(), _catalogue()
    _migrate((names.APP, names.DELIVERY_ROLLBACK_GUARD))  # 0909 has its own test below
    before = _snapshot()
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
    assert _snapshot() == whole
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


def _views() -> list[tuple[Any, ...]]:
    return _rows("SELECT viewname, definition FROM pg_views WHERE schemaname = 'public' ORDER BY 1")


def test_the_delivery_states_replace_named_things_only_and_return_them_word_for_word() -> None:
    """0909: eight functions, one view, one CHECK; three new triggers and four new functions."""
    whole, views = _snapshot(), _views()
    try:
        _migrate((names.APP, names.DELIVERY_ROLLBACK_GUARD))
        old, old_views = _snapshot(), _views()
        texts = dict(_rows("SELECT proname, prosrc FROM pg_proc WHERE proname = ANY(%s)", [[*STATUS.BEFORE]]))
        assert texts == {name: sql.split("$fn$")[1] for name, sql in STATUS.BEFORE.items()}
        # the view is the one of 0047: the same text under another name gives the same definition
        copy = STATUS.VIEW_BEFORE.replace("OR REPLACE VIEW public.planning_demand_v", "TEMP VIEW syn_copy")
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute(copy)
            cur.execute("SELECT pg_get_viewdef('syn_copy'::regclass)")
            assert dict(old_views)["planning_demand_v"] == cur.fetchone()[0]
            transaction.set_rollback(True)
        changed = {part: {r[:2] for r in set(whole[part]) ^ set(old[part])} for part in whole}
        assert {n for n, _hash in changed.pop("functions")} == {
            *STATUS.BEFORE,
            "phase09_delivery_status",
            "phase09_order_delivery",
            "phase09_check_order",
            "phase09_delivery_state_follows",
        }
        triggers = {
            ("identity_serial", "trg_dispatch_serial_status_follows"),
            ("commercial_customer_order", "trg_dispatch_order_status_follows"),
            ("commercial_customer_order_line", "trg_dispatch_line_quantity_follows"),
        }
        hold = ("commercial_customer_order", "ck_commercial_order_hold_consistent")
        assert changed == {  # a constraint trigger is also a row of pg_constraint
            "columns": set(),
            "indexes": set(),
            "constraints": {hold, *triggers},
            "triggers": triggers,
        }
        assert {n for n, _text in set(views) ^ set(old_views)} == {"planning_demand_v"}
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _views()) == (whole, views)


def test_the_replaced_texts_are_the_newest_ones() -> None:
    """No migration between the source of a text and 0909 defines the function (or the view) again."""
    sources = {
        "identity_serial_guard": "0701",
        "commercial_order_guard": "0023",
        "commercial_line_guard": "0020",
        "commercial_change_request_guard": "0025",
        "phase06_separation_guard": "0052",
        "phase09_lock_order_lines": "0907",
        "phase09_lock_shipment_facts": "0907",
        "phase09_check_serial": "0907",
    }
    assert set(sources) == set(STATUS.BEFORE)
    folder = Path(__file__).parents[1] / "migrations"
    earlier = sorted(f.stem for f in folder.glob("0*.py") if f.stem < names.DELIVERY_STATUS)
    sql = {n[:4]: _forward_sql(n) for n in earlier}
    for name, source in {**sources, "planning_demand_v": "0047"}.items():
        made = re.compile(rf"CREATE (OR REPLACE )?(FUNCTION|VIEW) (public\.)?{name}\b")
        assert max(n for n, text in sql.items() if made.search(text)) == source, name


def _forward_sql(name: str) -> str:
    operations = import_module(f"platform_core.migrations.{name}").Migration.operations
    return "\n".join(str(op.sql) for op in operations if isinstance(op, RunSQL))


def test_the_delivery_states_do_not_lose_a_state_on_the_way_back() -> None:
    """A serial or an order in a state that the old guards do not know keeps 0909 in place."""
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    (ln,) = f.order_lines(1)
    cases = (
        ("identity_serial", ln.serial_id, "CLOSED"),
        ("commercial_customer_order", ln.order_id, "PARTIAL_FULFILLED"),
    )
    for table, pk, state in cases:
        ((was,),) = _rows(f"SELECT status FROM {table} WHERE id = %s", [pk])  # noqa: S608 - fixed names
        _raw_status(table, pk, state)
        try:
            with pytest.raises(RuntimeError, match=rf"PHASE09_ROLLBACK_REFUSED: .*{table}"):
                _migrate((names.APP, names.DELIVERY_ROLLBACK_GUARD))
            assert _leaf()[1] in _applied()
        finally:
            _raw_status(table, pk, str(was))
    try:
        _migrate((names.APP, names.DELIVERY_ROLLBACK_GUARD))
        assert names.DELIVERY_STATUS not in _applied()
    finally:
        _migrate(_leaf())


def _raw_status(table: str, pk: Any, state: str) -> None:
    """TEST-ONLY: a state without its goods, written with the guards off."""
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(f"UPDATE {table} SET status = %s WHERE id = %s", [state, pk])  # noqa: S608 - fixed names
        cur.execute("SET session_replication_role = origin")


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
        # 0909 went first: this row stands alone, no serial and no order is in a state of the delivery
        assert set(names.MIGRATIONS) - {names.DELIVERY_STATUS} <= _applied()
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
