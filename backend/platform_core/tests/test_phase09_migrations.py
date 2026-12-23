"""PHASE_09 / 09.2 part A (WORK-AHEAD) migrations: reverse to the PHASE_06 head and forward again on the test
database. The reverse leaves no dispatch table, function or trigger and changes nothing else; forward restores
the identical schema; it is refused while a row exists. The migration names live in ``phase09_names`` only.
Synthetic data only."""

from __future__ import annotations

import re
from importlib import import_module

import pytest
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase09_factories as f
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
P06_HEAD = (names.APP, names.BEFORE)

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def test_reverse_to_the_phase06_head_and_forward_restore_the_same_schema() -> None:
    assert _leaf() == names.HEAD
    before, catalogue = _snapshot(), _catalogue()
    try:
        _migrate(P06_HEAD)
        applied = _applied()
        assert not set(names.MIGRATIONS) & applied and names.BEFORE in applied
        assert not _rows("SELECT 1 FROM pg_tables WHERE tablename LIKE 'dispatch\\_%%'", [])
        assert not _rows("SELECT 1 FROM pg_proc WHERE proname LIKE 'phase09%%'", [])
        rest = _snapshot()
        for part, rows in before.items():  # nothing outside the dispatch tables changed
            own = [r for r in rows if not str(r[0]).startswith(("dispatch_", "fg_", "phase09"))]
            assert rest[part] == own, part
        assert _catalogue() == catalogue
    finally:
        _migrate(_leaf())
    assert _snapshot() == before
    assert _catalogue() == catalogue


def test_reverse_is_refused_while_a_dispatch_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    loc = f.location(code="SYN-RB")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE09_ROLLBACK_REFUSED: .*fg_location"):
            _migrate(P06_HEAD)
        assert set(names.MIGRATIONS) <= _applied()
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
    assert SEED.DATA_TABLES == GUARDS.PHASE09_TABLES
    for name in names.MIGRATIONS:  # ck_outbox_event_schema_migration_fmt
        assert re.fullmatch(r"[a-z][a-z0-9_]*\.[0-9]{4}_[a-z0-9_]+", f"{names.APP}.{name}")
