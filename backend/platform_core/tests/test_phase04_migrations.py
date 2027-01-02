"""PHASE_04 / 04.2 + 04.3 migrations 0039-0044 (+ 04.6: 0045): reverse to 0038 (the reviewed PHASE_03 head)
and forward again on the test database. Reverse leaves no PHASE_04 table, function, trigger, source or
seeded role and keeps every PHASE_03 object; forward restores a schema identical to the one before
(snapshot of columns, constraint and index definitions, triggers and function bodies). A reverse with
PHASE_04 rows is refused and the database stays at the head. The database is always migrated back to the
leaf migration (finally block). Synthetic data only."""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import (
    drop_all_added_kind_counters as _drop_synthetic_new_kind_counters,
)

APP = "platform_core"
BEFORE = (APP, "0038_dec073_dxf_run_retry")
# PHASE_05 0046-0049 (05.2) sit on top: empty in these tests, they reverse first (and refuse while
# PHASE_05 data or a v5.0 role holder exists - test_phase05_migrations.py)
# PHASE_06 0051-0054 (06.2) sit on top too: empty here, they reverse first (refused while PHASE_06 data
# or a v6.0 role holder exists - test_phase06_migrations.py / test_phase06_matrix.py)
# 06.4: 0056 DEC-095 (c) + 0057 REV-0641; 06.6: 0058 + 0059; 06.8: 0060 matrix v6.1 (DEC-015 (a)) + 0061
# matrix v6.2 (DEC-017 (b)); DEC-011 signed sheet: 0062 matrix v6.3 + 0063 time method columns; DEC-011
# item 6: 0064 style time groups (matrix v6.4); PHASE_10 (temporary numbers) 1001-1015 on top of 0064
HEAD = (APP, "1015_phase10_deputy_apart")
P04_SEED = (APP, "0041_phase04_seed_catalogue")
GUARDS = import_module("platform_core.migrations.0040_phase04_db_guards")
SEED = import_module("platform_core.migrations.0041_phase04_seed_catalogue")
V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
V62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")  # + warehouse.gap.cancel (DEC-098 (a))
V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")  # DEC-011 item 6: matrix v6.4
V100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
V103 = import_module("platform_core.migrations.1010_phase10_pay_deputies")
V104 = import_module("platform_core.migrations.1013_phase10_hr_deputy")
P03 = import_module("platform_core.migrations.0031_phase03_db_guards")


@pytest.fixture
def phase04_tx(audit_cleanup: None) -> None:
    ensure_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def _migrate(target: tuple[str, str]) -> None:
    ex = MigrationExecutor(connection)
    ex.loader.build_graph()
    ex.migrate([target])


def _leaf() -> tuple[str, str]:
    ex = MigrationExecutor(connection)
    (leaf,) = ex.loader.graph.leaf_nodes(APP)
    return (str(leaf[0]), str(leaf[1]))


def _applied() -> set[str]:
    return {r[0] for r in _rows("SELECT name FROM django_migrations WHERE app = %s", [APP])}


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _snapshot() -> dict[str, list[tuple[Any, ...]]]:
    """The public schema as text: columns, constraints, indexes, triggers and function bodies."""
    return {
        "columns": _rows(
            "SELECT table_name, column_name, data_type, character_maximum_length, numeric_precision, "
            "numeric_scale, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_schema = 'public' ORDER BY 1, 2"
        ),
        "constraints": _rows(
            "SELECT t.relname, c.conname, pg_get_constraintdef(c.oid), c.condeferrable, c.condeferred "
            "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_namespace n ON n.oid = t.relnamespace "
            "WHERE n.nspname = 'public' ORDER BY 1, 2"
        ),
        "indexes": _rows(
            "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1, 2"
        ),
        "triggers": _rows(
            "SELECT c.relname, tg.tgname, pg_get_triggerdef(tg.oid) FROM pg_trigger tg "
            "JOIN pg_class c ON c.oid = tg.tgrelid WHERE NOT tg.tgisinternal ORDER BY 1, 2"
        ),
        "functions": _rows(
            "SELECT p.proname, md5(p.prosrc), coalesce(array_to_string(p.proconfig, ','), '') FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' ORDER BY 1, 2"
        ),
    }


def _catalogue() -> dict[str, list[tuple[Any, ...]]]:
    return {
        "sources": _rows(
            "SELECT code, kind, direction, policy_decision_id, is_enabled FROM platform_integration_source "
            "ORDER BY 1"
        ),
        "permissions": _rows(
            "SELECT action, matrix_version, decision_id FROM platform_permission ORDER BY 1"
        ),
        "roles": _rows("SELECT code, kind, status, matrix_version FROM platform_role ORDER BY 1"),
    }


def test_0039_0041_reverse_to_0038_and_forward_restore_the_same_schema() -> None:
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    try:
        _migrate(BEFORE)
        tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
        assert not tables & set(GUARDS.PHASE04_TABLES)
        assert not [t for t in tables if t.startswith("material_")]
        assert set(P03.PHASE03_TABLES) <= tables  # PHASE_03 untouched
        assert not _rows("SELECT proname FROM pg_proc WHERE proname LIKE 'phase04%%'")
        assert (
            _rows(
                "SELECT count(*) FROM pg_proc "
                "WHERE proname IN ('phase03_state_guard', 'phase03_frozen_content')"
            )[0][0]
            == 2
        )
        assert not _rows(
            "SELECT 1 FROM platform_integration_source WHERE code = ANY(%s)",
            [[s["code"] for s in SEED.SOURCES]],
        )
        assert (
            not {"0039_phase04_schema", "0040_phase04_db_guards", "0041_phase04_seed_catalogue"} & _applied()
        )
        # the PHASE_03 catalogue (sources, permissions, roles) is exactly what it was
        after = _catalogue()
        phase04_sources = {s["code"] for s in SEED.SOURCES}
        v40_roles = set(V40.ROLES) | set(V50.ROLES) | set(V60.ROLES) | set(V100.ROLES)
        v40_roles |= {*V103.ROLES, *V104.ROLES}
        assert after["permissions"] == [
            p
            for p in catalogue_before["permissions"]
            if not any(p[0] in v.PERMISSIONS for v in (V40, V50, V60, V100, V103, V104))
            and p[0] not in V62.NEW_PERMISSIONS
            and p[0] not in V64.NEW_PERMISSIONS
        ]
        assert after["roles"] == [
            (
                code,
                kind,
                status,
                V40.PREVIOUS_VERSIONS.get(
                    code,
                    V50.PREVIOUS_VERSIONS.get(
                        code, V60.PREVIOUS_VERSIONS.get(code, V100.PREVIOUS_VERSIONS.get(code, version))
                    ),
                ),
            )
            for code, kind, status, version in catalogue_before["roles"]
            if code not in v40_roles
        ]
        assert after["sources"] == [s for s in catalogue_before["sources"] if s[0] not in phase04_sources]
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before
    assert [r[0] for r in _rows("SELECT code FROM engineering_material_role ORDER BY sort_order")] == [
        code for code, *_ in SEED.ROLES
    ]


def test_reverse_is_refused_while_phase04_rows_exist_and_the_database_stays_at_the_head() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    with connection.cursor() as cur:
        cur.execute(
            "INSERT INTO material_uom (code, label_fa, unit_group, provenance) "
            "VALUES ('SYN_ROLLBACK', 'واحد ساختگی', 'COUNT', 'SEED_SYNTHETIC')"
        )
    try:
        with pytest.raises(RuntimeError, match=r"PHASE04_ROLLBACK_REFUSED: .*material_uom"):
            _migrate(BEFORE)
        assert {"0039_phase04_schema", "0040_phase04_db_guards", "0041_phase04_seed_catalogue"} <= _applied()
        assert _rows("SELECT count(*) FROM material_uom WHERE code = 'SYN_ROLLBACK'") == [(1,)]
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic row (no-delete trigger by design)
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE material_uom DISABLE TRIGGER trg_material_uom_no_delete")
            try:
                cur.execute("DELETE FROM material_uom WHERE code = 'SYN_ROLLBACK'")
            finally:
                cur.execute("ALTER TABLE material_uom ENABLE TRIGGER trg_material_uom_no_delete")
        _migrate(_leaf())
    assert _leaf() == HEAD


# ------------------------------------------------------------------------------------- 04.3: 0042 / 0043
def test_0042_0043_reverse_to_0041_and_forward_restore_the_same_schema_and_matrix() -> None:
    """Matrix v4.0 (DEC-074 (a) APPROVED) and the 04.3 guards (DEC-075 release guard, counter kinds) are
    reversible: at 0041 no v4.0 permission / role exists, the re-used roles carry their previous version and
    the 0031 package guard refuses RELEASED again; forward restores the identical schema and catalogue."""
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    try:
        _migrate(P04_SEED)
        cat = _catalogue()
        assert not {p[0] for p in cat["permissions"]} & set(V40.PERMISSIONS)
        assert not {r[0] for r in cat["roles"]} & set(V40.ROLES)
        versions = {r[0]: r[3] for r in cat["roles"]}
        for code, version in V40.PREVIOUS_VERSIONS.items():
            assert versions[code] == version
        src = _rows("SELECT prosrc FROM pg_proc WHERE proname = 'engineering_package_guard'")[0][0]
        assert "ck_engineering_package_release_bom_opc" not in src
        check = _rows(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_number_counter_kind'"
        )
        assert check and "prod_sheet" not in check[0][0]
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before
    owner = {r[0]: r[3] for r in _catalogue()["roles"]}
    # v4.0 (0042) moved on by v5.0 (0049), v6.0 (0054), v6.1 (0060), v10.0 (1004), then 1005 and 1007
    assert owner["owner_admin"] == "10.2"


def test_0042_reverse_is_refused_while_a_user_holds_a_v40_role() -> None:
    from platform_core.devtools.phase02_engine import holder

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    holder("production_manager")
    try:
        with pytest.raises(RuntimeError, match=r"PHASE04_MATRIX_ROLLBACK_REFUSED: .*production_manager"):
            _migrate(P04_SEED)
        assert "0042_dec074_matrix_v40" in _applied()
    finally:
        _migrate(_leaf())
    assert _leaf() == HEAD


# ------------------------------------------------------------------------------------- 04.3 rework: 0044
P0043 = (APP, "0043_phase04_engine_guards")
PINS = import_module("platform_core.migrations.0044_package_release_pins")
G43 = import_module("platform_core.migrations.0043_phase04_engine_guards")


def _package_columns() -> set[str]:
    return {
        r[0]
        for r in _rows(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'engineering_technical_package'"
        )
    }


def _frozen_def() -> str:
    return str(
        _rows(
            "SELECT pg_get_triggerdef(oid) FROM pg_trigger "
            "WHERE tgname = 'trg_engineering_technical_package_d_frozen'"
        )[0][0]
    )


def test_0044_reverse_to_0043_and_forward_restore_the_same_schema() -> None:
    """REV-0431: the release pins (columns, CHECKs, indexes, ``fk_`` names), the write-once package guard, the
    pinned-revision sheet guard and the widened frozen trigger are reversible: at 0043 the 0043 package guard,
    the 0040 sheet guard and the 0031 frozen-trigger arguments are back byte-identically; forward restores the
    identical schema."""
    assert _leaf() == HEAD
    schema_before = _snapshot()
    assert {"released_bom_revision_id", "released_opc_revision_id"} <= _package_columns()
    cons = {
        r[0]
        for r in _rows("SELECT conname FROM pg_constraint WHERE conname LIKE 'fk_engineering_technical%%'")
    }
    assert {
        "fk_engineering_technical_package__released_bom_revision_id",
        "fk_engineering_technical_package__released_opc_revision_id",
    } <= cons
    assert "released_bom_revision_id" in _frozen_def()
    try:
        _migrate(P0043)
        assert "0044_package_release_pins" not in _applied()
        assert not {"released_bom_revision_id", "released_opc_revision_id"} & _package_columns()
        assert not _rows(
            "SELECT 1 FROM pg_constraint WHERE conname LIKE 'ck_engineering_package_release_pin%%'"
        )
        assert not _rows(
            "SELECT 1 FROM pg_class WHERE relname IN ('ix_etpk_released_bom', 'ix_etpk_released_opc')"
        )
        pkg_src = _rows("SELECT prosrc FROM pg_proc WHERE proname = 'engineering_package_guard'")[0][0]
        assert "ck_engineering_package_release_bom_opc" in pkg_src and "release_pin_immutable" not in pkg_src
        assert pkg_src.strip() in G43.FORWARD_SQL
        sheet_src = _rows("SELECT prosrc FROM pg_proc WHERE proname = 'phase04_production_sheet_guard'")[0][0]
        assert "b.status = 'APPROVED'" in sheet_src and "released_bom_revision_id" not in sheet_src
        assert "released_bom_revision_id" not in _frozen_def()
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before


# api_db: the transactional flush of an earlier test removed the DEC-053 upload types (re-seeded here)
@pytest.mark.usefixtures("api_db")
def test_0044_backfills_the_pins_of_a_package_released_before_it_from_its_release_event() -> None:
    """A package RELEASED under 0043 (no pin columns yet) gets exactly the BOM / OPC its release event
    named."""
    from platform_core.devtools.phase02_engine import chain, holder
    from platform_core.engineering import release
    from platform_core.engineering.models import TechnicalPackage
    from platform_core.tests.test_phase04_engine_services import (
        _approve_opc,
        _approved_bom,
        _approved_package,
        _opc_with_ops,
    )

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    ppl = {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
    }
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    b1 = _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    o1 = _approve_opc(ppl, r)
    pkg = release.release_technical_package(
        ppl["enga"].caller, pkg.pk, expected_version=TechnicalPackage.objects.get(pk=pkg.pk).row_version
    )
    try:
        _migrate(P0043)  # the pins are dropped, the package stays RELEASED (the event keeps the ids)
        assert _rows("SELECT status FROM engineering_technical_package WHERE id = %s", [pkg.pk]) == [
            ("RELEASED",)
        ]
    finally:
        _migrate(_leaf())
    assert _rows(
        "SELECT released_bom_revision_id, released_opc_revision_id FROM engineering_technical_package "
        "WHERE id = %s",
        [pkg.pk],
    ) == [(b1.pk, o1.pk)]


# ------------------------------------------------------------------------------------- 04.6: 0045
P0044 = (APP, "0044_package_release_pins")
M45 = import_module("platform_core.migrations.0045_phase04_integration")


def test_0045_reverse_to_0044_and_forward_restore_the_same_schema_and_sources() -> None:
    """04.6: the column-map table (``fk_`` names, triggers), the two enabled sources and the dry-run job type
    are reversible: at 0044 the table and the job type are gone and both sources are disabled again (0041
    state); forward restores the identical schema and catalogue."""
    assert _leaf() == HEAD
    _drop_synthetic_new_kind_counters()
    schema_before, catalogue_before = _snapshot(), _catalogue()
    assert {r[0]: r[4] for r in catalogue_before["sources"]}["rahkaran_item_list_xlsx"] is True
    try:
        _migrate(P0044)
        assert "0045_phase04_integration" not in _applied()
        assert not _rows("SELECT 1 FROM pg_class WHERE relname = %s", [M45.TABLE])
        assert not _rows("SELECT 1 FROM platform_job_definition WHERE job_type = %s", [M45.JOB_TYPE])
        enabled = dict(
            _rows(
                "SELECT code, is_enabled FROM platform_integration_source WHERE code = ANY(%s)",
                [list(M45.SOURCES)],
            )
        )
        assert enabled == {"rahkaran_item_list_xlsx": False, "legacy_bom_xlsx": False}
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _catalogue() == catalogue_before


@pytest.mark.usefixtures("api_db")
def test_0045_reverse_is_refused_while_a_column_map_exists() -> None:
    from platform_core.devtools.phase02_engine import holder
    from platform_core.devtools.phase04_workbooks import bom_book
    from platform_core.engineering import bom_workbook_import
    from platform_core.tests.test_phase04_integration import _loader, _staged, seed_phase04_integration

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    seed_phase04_integration()
    data = bom_book()
    imp = _staged(holder("engineering_approver"), data)
    bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data))
    try:
        with pytest.raises(
            RuntimeError, match=r"PHASE04_ROLLBACK_REFUSED: .*engineering_bom_import_column_map"
        ):
            _migrate(P0044)
        assert "0045_phase04_integration" in _applied()
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic rows (no-delete triggers by design)
        with connection.cursor() as cur:
            for table, trigger in (
                (M45.TABLE, f"trg_{M45.TABLE}_no_delete"),
                ("engineering_bom_import", "trg_engineering_bom_import_no_delete"),
            ):
                cur.execute(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
                try:
                    cur.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
                finally:
                    cur.execute(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")
        _migrate(_leaf())
    assert _leaf() == HEAD


@pytest.mark.usefixtures("api_db")
def test_0045_reverse_is_refused_while_a_dry_run_job_run_exists() -> None:
    """REV-0461: the reverse of 0045 used to delete the ``bom_import_dry_run`` job runs (the operator's
    dry-run history on page 36) silently. It is now refused with ``PHASE04_ROLLBACK_REFUSED`` while such a
    run exists; the run, the job type, the sources and the table all stay (the database stays at the head)."""
    import uuid

    from platform_core.jobs.models import JobRun
    from platform_core.tests.test_phase04_integration import seed_phase04_integration

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    _drop_synthetic_new_kind_counters()
    seed_phase04_integration()
    assert not _rows(f"SELECT 1 FROM {M45.TABLE}")  # noqa: S608 - fixed name: only the job run blocks
    run = JobRun.objects.create(job_type_id=M45.JOB_TYPE, task_key=f"syn-rev0461-{uuid.uuid4()}")
    try:
        refusal = r"PHASE04_ROLLBACK_REFUSED: platform_job_run rows of job type bom_import_dry_run"
        with pytest.raises(RuntimeError, match=refusal):
            _migrate(P0044)
        assert "0045_phase04_integration" in _applied()
        assert _rows("SELECT 1 FROM platform_job_run WHERE id = %s", [run.pk]) == [(1,)]
        assert _rows("SELECT 1 FROM platform_job_definition WHERE job_type = %s", [M45.JOB_TYPE]) == [(1,)]
        assert _rows("SELECT 1 FROM pg_class WHERE relname = %s", [M45.TABLE]) == [(1,)]
        enabled = dict(
            _rows(
                "SELECT code, is_enabled FROM platform_integration_source WHERE code = ANY(%s)",
                [list(M45.SOURCES)],
            )
        )
        assert enabled == {"rahkaran_item_list_xlsx": True, "legacy_bom_xlsx": True}
    finally:
        # TEST-ONLY: the throw-away test DB owner removes the synthetic run (no trigger forbids it)
        with connection.cursor() as cur:
            cur.execute("DELETE FROM platform_job_run WHERE id = %s", [run.pk])
        _migrate(_leaf())
    assert _leaf() == HEAD
