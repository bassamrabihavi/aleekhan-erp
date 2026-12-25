"""07.2: the PHASE_07 migrations back to the PHASE_06 head and forward again, empty and used."""

from __future__ import annotations

import time
from typing import Any

import pytest
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import PASSWORD, with_role
from platform_core.identity import users
from platform_core.tests import phase09_names as p09
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase07_floor import as_owner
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
    assert _leaf() == p09.HEAD  # PHASE_08 and PHASE_09 stand on top
    drop_all_added_kind_counters()
    f6.serial_with_package()  # rows of the earlier phases stay
    earlier = "SELECT id, xmin::text FROM engineering_technical_package"
    whole, rows_before = (_snapshot(), _catalogue()), _rows(earlier)
    assert rows_before
    try:
        _migrate((APP, MATRIX))  # what later phases put on top is theirs: neither timed nor compared here
        schema, catalogue = _snapshot(), _catalogue()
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
        # 0700 lets this one CHECK of PHASE_01 know the account of the hall screen (DEC-121)
        kinds = [r for r in left["constraints"] if r[1] == "ck_user_account_kind"]
        assert len(kinds) == 1 and kinds[0] not in schema["constraints"] and "DISPLAY" not in kinds[0][2]
        left["constraints"] = [r for r in left["constraints"] if r not in kinds]
        for part, rows in left.items():  # everything else is untouched, byte by byte
            assert set(rows) <= set(schema[part]), part
        gone = {r[0] for r in schema["columns"]} - {r[0] for r in left["columns"]}
        assert gone == set(TABLES)
        assert not [r for r in left["functions"] if r[0].startswith("phase07")]
        assert not [r for r in left["triggers"] if r[0] in TABLES]
        before = _catalogue()
        assert before["permissions"] == [p for p in catalogue["permissions"] if p[0] not in V70.PERMISSIONS]
        assert before["roles"] == [
            (code, kind, state, V70.PREVIOUS_VERSIONS.get(code, version))
            for code, kind, state, version in catalogue["roles"]
            if code not in V70.ROLES
        ]
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), _rows(earlier)) == (*whole, rows_before)
    assert took < 40, (
        f"the rollback took {took:.0f} s (4 s on 2026-12-24, 43 s before 0700 was one operation)"
    )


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


def test_a_screen_in_use_and_a_changed_reason_are_not_dropped() -> None:
    """DEC-121 and F-3: what is in use is refused by name, not deleted; untouched seeds go and come."""
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()
    owner = with_role("owner_admin")[1]
    given: dict[str, Any] = {
        "username": "syn.hall.9",
        "display_name": "نمایشگر ساختگی",
        "reason": "synthetic",
    }
    users.create_user(owner, account_kind="DISPLAY", initial_password=PASSWORD, **given)
    try:
        with pytest.raises(RuntimeError, match="PHASE07_MATRIX_ROLLBACK_REFUSED"):
            _migrate(BEFORE)
        assert MATRIX in _applied()
        with as_owner(), connection.cursor() as cur:  # no account is ever deleted; only this test does it
            cur.execute("DELETE FROM platform_credential WHERE user_id IN (SELECT id FROM platform_user "
                        "WHERE account_kind = 'DISPLAY')")  # fmt: skip
            cur.execute("DELETE FROM platform_user WHERE account_kind = 'DISPLAY'")
            cur.execute(
                "UPDATE production_reason_code SET row_version = 2, status = 'RETIRED' "
                "WHERE title_fa = 'قطع برق'"
            )
        with pytest.raises(RuntimeError, match=r"PHASE07_ROLLBACK_REFUSED: .*production_reason_code"):
            _migrate(BEFORE)
        assert ROLLBACK in _applied() and _rows("SELECT count(*) FROM production_reason_code") == [(6,)]
        with as_owner(), connection.cursor() as cur:
            cur.execute("DELETE FROM production_reason_code WHERE row_version = 2")
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
