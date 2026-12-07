"""PHASE_03 / 03.2 migrations 0030-0033: reverse to 0029 (the reviewed PHASE_02 head) and forward again on
the test database. Reverse leaves no PHASE_03 table, function, source, permission or role and puts the matrix
back to v2.2 with the 0022 guard bodies; forward restores a schema identical to the one before (snapshot of
columns, constraint and index definitions, triggers and function bodies). The database is always migrated back
to the leaf migration (finally block). Synthetic data only."""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from platform_core.devtools.engine_fixtures import ensure_catalogue

APP = "platform_core"
BEFORE = (APP, "0029_dec059_cr_open_expiry")
GUARDS = import_module("platform_core.migrations.0031_phase03_db_guards")
SEED32 = import_module("platform_core.migrations.0032_phase03_seed_sources")
V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
PHASE03_FUNCTIONS = ("engineering_%", "phase03_%", "toolroom_%", "supply_%", "commercial_artwork_%")
OWNER_GUARDS = ("platform_role_permission_guard", "platform_role_kind_guard", "platform_permission_ba_guard")


@pytest.fixture
def phase03_tx(audit_cleanup: None) -> None:
    ensure_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase03_tx")]


def _migrate(target: tuple[str, str]) -> None:
    ex = MigrationExecutor(connection)
    ex.loader.build_graph()
    ex.migrate([target])


def _leaf() -> tuple[str, str]:
    ex = MigrationExecutor(connection)
    (leaf,) = ex.loader.graph.leaf_nodes(APP)
    return (str(leaf[0]), str(leaf[1]))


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


def _matrix() -> dict[str, Any]:
    return {
        "permissions": _rows(
            "SELECT action, mfa_step_up, business_approval, maker_checker, matrix_version, decision_id "
            "FROM platform_permission ORDER BY 1"
        ),
        "grants": _rows(
            "SELECT r.code, rp.permission_action, rp.grant_mode FROM platform_role_permission rp "
            "JOIN platform_role r ON r.id = rp.role_id ORDER BY 1, 2"
        ),
        "roles": _rows("SELECT code, kind, status, matrix_version FROM platform_role ORDER BY 1"),
        "sources": _rows(
            "SELECT code, kind, direction, policy_decision_id FROM platform_integration_source ORDER BY 1"
        ),
    }


def _function_source(name: str) -> str:
    ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [name])
    return str(src)


def test_0030_0033_reverse_to_0029_and_forward_restore_the_same_schema_and_matrix() -> None:
    leaf = _leaf()
    assert leaf == (APP, "0033_dec062_matrix_v30")
    schema_before, matrix_before = _snapshot(), _matrix()
    try:
        _migrate(BEFORE)
        tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
        assert not tables & set(GUARDS.PHASE03_TABLES)
        assert not _rows("SELECT proname FROM pg_proc WHERE proname LIKE ANY(%s)", [list(PHASE03_FUNCTIONS)])
        assert not _rows("SELECT 1 FROM platform_permission WHERE decision_id = 'DEC-062'")
        assert not _rows("SELECT 1 FROM platform_role WHERE code = ANY(%s)", [list(V30.ROLES)])
        assert not _rows(
            "SELECT 1 FROM platform_integration_source WHERE code = ANY(%s)",
            [[s["code"] for s in SEED32.SOURCES]],
        )
        versions = dict(
            _rows(
                "SELECT code, matrix_version FROM platform_role WHERE code = ANY(%s)",
                [list(V30.PREVIOUS_VERSIONS)],
            )
        )
        assert versions == V30.PREVIOUS_VERSIONS
        for fn in OWNER_GUARDS:  # the 0022 exception list (six pairs) is back
            src = _function_source(fn)
            assert "engineering." not in src and V20.FORWARD_SQL.count(V30.V20_OWNER_BA) == 3, fn
        _migrate(leaf)
        assert _snapshot() == schema_before
        assert _matrix() == matrix_before
        for fn in OWNER_GUARDS:
            assert "engineering.tool_fabrication.approve" in _function_source(fn), fn
    finally:
        _migrate(leaf)
