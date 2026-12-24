"""07.2: the PHASE_07 migrations back to the PHASE_06 head and forward again, empty and used."""

from __future__ import annotations

import time

import pytest
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase07_factories as f7
from platform_core.tests import phase08_names as p08
from platform_core.tests import phase09_names as p09
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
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
from platform_core.tests.test_phase07_guards import Shop

SCHEMA, GUARD_FILE, ROLLBACK, MATRIX = (
    f7.migration_name(s)
    for s in ("phase07_schema", "phase07_db_guards", "phase07_rollback_guard", "phase07_matrix_v70")
)
BEFORE = (APP, f7.BEFORE)
TABLES = f7.migration("phase07_db_guards").PHASE07_TABLES
V70 = f7.migration("phase07_matrix_v70")

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def test_reverse_leaves_nothing_and_forward_restores_everything() -> None:
    assert _leaf() == p09.HEAD  # PHASE_08 and PHASE_09 stand on top and are reversed first
    drop_all_added_kind_counters()
    f6.serial_with_package()  # rows of the earlier phases stay
    earlier = "SELECT id, xmin::text FROM engineering_technical_package"
    schema, catalogue, rows_before = _snapshot(), _catalogue(), _rows(earlier)
    assert rows_before
    try:
        began = time.monotonic()
        _migrate(BEFORE)
        took = time.monotonic() - began
        assert not {SCHEMA, GUARD_FILE, ROLLBACK, MATRIX} & _applied()
        left = _snapshot()
        # the serial guard of 0020 has its own text again (0701 adds one step to it)
        serial = [r for r in left["functions"] if r[0] == "identity_serial_guard"]
        assert len(serial) == 1 and serial[0] not in schema["functions"]
        with connection.cursor() as cur:
            cur.execute("SELECT prosrc FROM pg_proc WHERE proname = 'identity_serial_guard'")
            assert cur.fetchone()[0] in f7.migration("phase07_db_guards")._p02.GUARDS_SQL
        left["functions"] = [r for r in left["functions"] if r not in serial]
        for part, rows in left.items():  # everything else is untouched, byte by byte
            assert set(rows) <= set(schema[part]), part
        gone = {r[0] for r in schema["columns"]} - {r[0] for r in left["columns"]}
        assert gone == {*TABLES, *p08.TABLES, *p08.PRODUCT_TABLES, *p09.TABLES}
        assert not [r for r in left["functions"] if r[0].startswith(("phase07", "phase08", "phase09"))]
        assert not [r for r in left["triggers"] if r[0] in TABLES]
        before, catalogue_v70 = _catalogue(), p08.without_v80(catalogue)
        assert before["permissions"] == [
            p for p in catalogue_v70["permissions"] if p[0] not in V70.PERMISSIONS
        ]
        assert before["roles"] == [
            (code, kind, state, V70.PREVIOUS_VERSIONS.get(code, version))
            for code, kind, state, version in catalogue_v70["roles"]
        ]
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), _rows(earlier)) == (schema, catalogue, rows_before)
    assert took < 90, f"the rollback took {took:.0f} s (about 15 s on 2026-12-23)"


def test_a_used_schema_is_not_reversed_and_is_complete_after_the_refusal() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()
    Shop(4).receive(2)
    count = "SELECT (SELECT count(*) FROM production_quantity_ledger), sum(qty) FROM production_wip_balance"
    used = _rows(count)
    assert used[0][0]
    try:
        with pytest.raises(RuntimeError, match=r"PHASE07_ROLLBACK_REFUSED: .*production_work_order"):
            _migrate(BEFORE)
        assert {SCHEMA, GUARD_FILE, ROLLBACK} <= _applied() and MATRIX not in _applied()
        assert _rows(count) == used
        _migrate(_leaf())  # up again with the data in place
        assert _rows(count) == used
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
