"""PHASE_05 / 05.2 migrations 0046-0049 (+ 05.6 0050): reverse to 0045 (the PHASE_04 head) and forward
again on the test database. Reverse leaves no PHASE_05 table, view, function, trigger, job type, v5.0
permission or v5.0 role,
puts the re-used roles back on their previous matrix version and keeps every PHASE_04 object; forward
restores a schema and catalogue identical to the ones before. A reverse with a PHASE_05 row, or while a user
holds a v5.0 role, is refused and the database stays at the head. The database is always migrated back to
the leaf migration (finally block). Synthetic data only."""

from __future__ import annotations

from importlib import import_module
from typing import Any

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

P04_HEAD = (APP, "0045_phase04_integration")
P05_SEED = (APP, "0048_phase05_seed_catalogue")
# PHASE_06 0051-0054 (06.2) sit on top: empty in these tests, they reverse first (refused while PHASE_06 data
# or a v6.0 role holder exists - test_phase06_migrations.py)
# 06.4: 0056 DEC-095 (c) + 0057 REV-0641; 06.6: 0058 + 0059; 06.8: 0060 matrix v6.1 (DEC-015 (a)) + 0061
# matrix v6.2 (DEC-017 (b)); DEC-011 signed sheet: 0062 matrix v6.3 + 0063 time method columns; DEC-011
# item 6: 0064 style time groups (matrix v6.4); PHASE_10 (temporary numbers) 1001-1015 on top of 0064
HEAD = (APP, "1015_phase10_deputy_apart")
GUARDS05 = import_module("platform_core.migrations.0047_phase05_db_guards")
SEED05 = import_module("platform_core.migrations.0048_phase05_seed_catalogue")
V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
V62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")  # + warehouse.gap.cancel (DEC-098 (a))
V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")  # PM / PLM -> 6.3 (DEC-011 item 5)
V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")  # DEC-011 item 6: matrix v6.4
V100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
V103 = import_module("platform_core.migrations.1010_phase10_pay_deputies")
V104 = import_module("platform_core.migrations.1013_phase10_hr_deputy")
GUARDS04 = import_module("platform_core.migrations.0040_phase04_db_guards")
P05_MIGRATIONS = {
    "0046_phase05_schema",
    "0047_phase05_db_guards",
    "0048_phase05_seed_catalogue",
    "0049_dec084_matrix_v50",
    "0050_phase05_integration",
}
P05_MATRIX = (APP, "0049_dec084_matrix_v50")
INTEG05 = import_module("platform_core.migrations.0050_phase05_integration")

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def _tables() -> set[str]:
    return {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}


def test_0046_0049_reverse_to_0045_and_forward_restore_the_same_schema_and_catalogue() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    assert set(GUARDS05.PHASE05_TABLES) <= _tables()
    try:
        _migrate(P04_HEAD)
        assert not P05_MIGRATIONS & _applied()
        tables = _tables()
        assert not tables & set(GUARDS05.PHASE05_TABLES)
        assert set(GUARDS04.PHASE04_TABLES) <= tables  # PHASE_04 untouched
        assert not _rows("SELECT 1 FROM pg_views WHERE viewname = 'planning_demand_v'")
        assert not _rows("SELECT proname FROM pg_proc WHERE proname LIKE 'phase05%%'")
        assert (
            _rows(
                "SELECT count(*) FROM pg_proc WHERE proname IN "
                "('phase03_state_guard', 'phase03_frozen_content', 'phase04_child_of_draft')"
            )[0][0]
            == 3
        )
        assert not _rows("SELECT 1 FROM platform_job_definition WHERE job_type = %s", [SEED05.JOB_TYPE])
        after = _catalogue()
        assert after["permissions"] == [
            p
            for p in catalogue_before["permissions"]
            if not any(p[0] in v.PERMISSIONS for v in (V50, V60, V100, V103, V104))
            and p[0] not in V62.NEW_PERMISSIONS
            and p[0] not in V64.NEW_PERMISSIONS
        ]
        # 0054 (v6.0) reverses first, then 0049 (v5.0)
        assert after["roles"] == [
            (
                code,
                kind,
                status,
                V50.PREVIOUS_VERSIONS.get(
                    code,
                    {**V100.PREVIOUS_VERSIONS, **V64.PREVIOUS_VERSIONS, **V60.PREVIOUS_VERSIONS}.get(
                        code, version
                    ),
                ),
            )
            for code, kind, status, version in catalogue_before["roles"]
            if not any(code in v.ROLES for v in (V50, V60, V100, V103, V104))
        ]
        assert after["sources"] == catalogue_before["sources"]
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before
    assert _rows(
        "SELECT cancellable, protected, decision_id FROM platform_job_definition WHERE job_type = %s",
        [SEED05.JOB_TYPE],
    ) == [(True, False, "DEC-088")]


def test_reverse_is_refused_while_phase05_rows_exist_and_the_database_stays_at_the_head() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    with connection.cursor() as cur:
        cur.execute("INSERT INTO workforce_member (id, display_label) VALUES (gen_random_uuid(), 'SYN-RB')")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE05_ROLLBACK_REFUSED: .*workforce_member"):
            _migrate(P04_HEAD)
        # 0049 (no v5.0 role holder) reverses first, then 0048 refuses: the PHASE_05 tables stay
        assert P05_MIGRATIONS - {"0049_dec084_matrix_v50", "0050_phase05_integration"} <= _applied()
        assert _rows("SELECT count(*) FROM workforce_member WHERE display_label = 'SYN-RB'") == [(1,)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE workforce_member DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM workforce_member WHERE display_label = 'SYN-RB'")
            finally:
                cur.execute("ALTER TABLE workforce_member ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == HEAD


def test_0049_reverse_is_refused_while_a_user_holds_a_v50_role() -> None:
    from platform_core.devtools.phase02_engine import holder

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    holder("planning_manager")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE05_MATRIX_ROLLBACK_REFUSED: .*planning_manager"):
            _migrate(P05_SEED)
        assert "0049_dec084_matrix_v50" in _applied()
    finally:
        _migrate(_leaf())
    assert _leaf() == HEAD


def without_v60(catalogue: dict[str, list[tuple[Any, ...]]]) -> dict[str, list[tuple[Any, ...]]]:
    """The catalogue as the reverse of 0054 (matrix v6.0, DEC-094) leaves it (after 1004, 0064, 0062 and 0061
    reversed first): no v10.0 and v6.0 permission or role, no v6.2 row (``warehouse.gap.cancel``), the re-used
    roles back on their previous version (``planning_manager`` back from v6.3 to 5.0 by the 0062 reverse)."""
    gone = {
        *V60.PERMISSIONS,
        *V62.NEW_PERMISSIONS,
        *V64.NEW_PERMISSIONS,
        *V100.PERMISSIONS,
        *V103.PERMISSIONS,
    }
    gone |= set(V104.PERMISSIONS)
    before = {
        **V100.PREVIOUS_VERSIONS,
        **V64.PREVIOUS_VERSIONS,
        **V63.PREVIOUS_VERSIONS,
        **V60.PREVIOUS_VERSIONS,
    }
    return {
        "sources": catalogue["sources"],
        "permissions": [p for p in catalogue["permissions"] if p[0] not in gone],
        "roles": [
            (code, kind, status, before.get(code, version))
            for code, kind, status, version in catalogue["roles"]
            if not any(code in v.ROLES for v in (V60, V100, V103, V104))
        ],
    }


def test_0050_reverse_to_0049_and_forward_restore_the_same_schema_and_catalogue() -> None:
    """05.6: 0050 drops only the two planning integration tables (and their triggers); forward restores
    an identical schema (constraint / index / FK names included) and catalogue."""
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    assert set(INTEG05.TABLES) <= _tables()
    try:
        _migrate(P05_MATRIX)
        assert "0050_phase05_integration" not in _applied()
        tables = _tables()
        assert not tables & set(INTEG05.TABLES)
        assert set(GUARDS05.PHASE05_TABLES) <= tables  # the rest of PHASE_05 untouched
        assert not _rows(
            "SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_planning_input_signal%%' "
            "OR tgname LIKE 'trg_planning_repair_need%%'"
        )
        assert _catalogue() == without_v60(catalogue_before)  # 0054 (matrix v6.0) reversed first
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before


def test_0050_reverse_is_refused_while_a_planning_signal_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    with connection.cursor() as cur:
        cur.execute(
            "INSERT INTO planning_input_signal (id, source_event_id, delivery, event_type, aggregate_type, "
            "aggregate_id, kind, scope, serial_ids, committed_impact, occurred_at, received_at) VALUES "
            "(gen_random_uuid(), gen_random_uuid(), 'PROCESSED', 'commercial.order.changed', 'sales_order', "
            "gen_random_uuid()::text, 'ORDER_CHANGED', 'GLOBAL', '[]'::jsonb, false, now(), now())"
        )
    try:
        with pytest.raises(RuntimeError, match=r"PHASE05_INTEGRATION_ROLLBACK_REFUSED: .*planning_input"):
            _migrate(P05_MATRIX)
        assert "0050_phase05_integration" in _applied()
        assert _rows("SELECT count(*) FROM planning_input_signal") == [(1,)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (append-only trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE planning_input_signal DISABLE TRIGGER USER")
            try:
                cur.execute("DELETE FROM planning_input_signal")
            finally:
                cur.execute("ALTER TABLE planning_input_signal ENABLE TRIGGER USER")
        _migrate(_leaf())
    assert _leaf() == HEAD
