"""PHASE_05 / 05.2 migrations 0046-0049: reverse to 0045 (the PHASE_04 head) and forward again on the test
database. Reverse leaves no PHASE_05 table, view, function, trigger, job type, v5.0 permission or v5.0 role,
puts the re-used roles back on their previous matrix version and keeps every PHASE_04 object; forward
restores a schema and catalogue identical to the ones before. A reverse with a PHASE_05 row, or while a user
holds a v5.0 role, is refused and the database stays at the head. The database is always migrated back to
the leaf migration (finally block). Synthetic data only."""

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

P04_HEAD = (APP, "0045_phase04_integration")
P05_SEED = (APP, "0048_phase05_seed_catalogue")
HEAD = (APP, "0049_dec084_matrix_v50")
GUARDS05 = import_module("platform_core.migrations.0047_phase05_db_guards")
SEED05 = import_module("platform_core.migrations.0048_phase05_seed_catalogue")
V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
GUARDS04 = import_module("platform_core.migrations.0040_phase04_db_guards")
P05_MIGRATIONS = {
    "0046_phase05_schema",
    "0047_phase05_db_guards",
    "0048_phase05_seed_catalogue",
    "0049_dec084_matrix_v50",
}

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
            p for p in catalogue_before["permissions"] if p[0] not in V50.PERMISSIONS
        ]
        assert after["roles"] == [
            (code, kind, status, V50.PREVIOUS_VERSIONS.get(code, version))
            for code, kind, status, version in catalogue_before["roles"]
            if code not in V50.ROLES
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
        assert P05_MIGRATIONS - {"0049_dec084_matrix_v50"} <= _applied()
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
