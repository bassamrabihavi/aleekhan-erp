"""07.2 part A: the PHASE_07 schema as migrated - names, indexes, comments, and what must not be there."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import connection

from platform_core.devtools import phase07_factories as f7
from platform_core.identity.models import RoleAssignment
from platform_core.production import models as m

pytestmark = pytest.mark.django_db

GUARDS = f7.migration("phase07_db_guards")
TABLES = list(GUARDS.PHASE07_TABLES)
FILES = ("phase07_schema", "phase07_db_guards", "phase07_rollback_guard", "phase07_matrix_v70")
# warehouse links: part B, since PHASE_06 is accepted
PART_B = {
    "production_material_receipt",
    "production_material_count_correction",
    "production_material_consumption",
    "production_material_return_request",
}


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _models() -> list[Any]:
    return [x for x in apps.get_app_config("platform_core").get_models() if x.__module__ == m.__name__]


def test_the_tables_are_the_models_and_the_rollback_guard_covers_them() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert len(TABLES) == len(set(TABLES)) == 51
    assert set(TABLES) == {x._meta.db_table for x in _models()} <= tables
    assert set(f7.migration("phase07_rollback_guard").DATA_TABLES) == set(TABLES)
    assert all(t.startswith(("production_", "maintenance_")) for t in TABLES)
    assert {t for t in tables if t.startswith("production_")} <= set(TABLES)
    assert PART_B <= tables


def test_only_the_material_part_points_to_the_warehouse() -> None:
    targets = {
        (r[0], r[1])
        for r in _rows(
            "SELECT DISTINCT t.relname, r.relname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_class r ON r.oid = c.confrelid WHERE c.contype = 'f' AND t.relname = ANY(%s)",
            [TABLES],
        )
    }
    there = {(a, b) for a, b in targets if b.startswith(("warehouse_", "supply_"))}
    assert there == {
        ("production_material_receipt", "warehouse_stock_ledger"),
        ("production_material_return_request", "warehouse_stock_ledger"),
    }


def test_names_follow_the_convention_and_none_is_cut() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    named = [
        (n, "" if k == "p" else prefix[k])
        for n, k in _rows(
            "SELECT c.conname, c.contype::text FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "WHERE t.relname = ANY(%s)",
            [TABLES],
        )
    ]
    named += [
        (n, "uq_" if unique else "ix_")
        for n, unique in _rows(
            "SELECT ic.relname, i.indisunique FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [TABLES],
        )
    ]
    named += [
        (n, "trg_")
        for (n,) in _rows(
            "SELECT g.tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
    ]
    assert [n for n, start in named if not n.startswith(start)] == []
    declared = {c.name for x in _models() for c in (*x._meta.constraints, *x._meta.indexes)}
    assert declared <= {n for n, _ in named}  # PostgreSQL cuts a name at 63 characters without an error


def test_every_foreign_key_has_an_index() -> None:
    missing = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        " SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = ANY(c.conkey)"
        " AND i.indpred IS NULL)",
        [TABLES],
    )
    assert missing == []


def test_functions_have_a_fixed_search_path() -> None:
    rows = _rows("SELECT proname, proconfig FROM pg_proc WHERE proname LIKE 'phase07%%'")
    assert rows and [n for n, c in rows if c != ["search_path=pg_catalog, pg_temp"]] == []


def test_ids_of_later_phases_are_plain_and_say_so() -> None:
    linked = {
        (t, c)
        for t, c in _rows(
            "SELECT t.relname, a.attname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey) "
            "WHERE c.contype IN ('f', 'p') AND t.relname = ANY(%s)",
            [TABLES],
        )
    }
    plain = {
        (t, c): note
        for t, c, note in _rows(
            "SELECT t.relname, a.attname, col_description(t.oid, a.attnum) FROM pg_attribute a "
            "JOIN pg_class t ON t.oid = a.attrelid JOIN pg_type y ON y.oid = a.atttypid "
            "WHERE t.relname = ANY(%s) AND a.attnum > 0 AND NOT a.attisdropped AND y.typname = 'uuid'",
            [TABLES],
        )
        if (t, c) not in linked
    }
    own = {
        ("production_offline_event", "device_event_id"),  # made by the device
        ("maintenance_posting", "record_id"),  # one of five tables, by the command; checked by a trigger
    }
    assert own < set(plain)
    assert {k: v for k, v in plain.items() if k not in own and not re.search("PHASE_0[89]", v or "")} == {}


def test_nothing_about_the_factory_is_seeded_but_the_six_decided_reasons() -> None:
    assert {t for t in TABLES if _rows(f"SELECT 1 FROM {t} LIMIT 1")} == {  # noqa: S608
        "production_reason_code"
    }
    v70 = f7.migration("phase07_matrix_v70")
    roles = [*v70.PREVIOUS_VERSIONS, *v70.ROLES]
    assert not RoleAssignment.objects.filter(role__code__in=roles).exists()


def test_the_temporary_numbers_can_be_changed_by_a_rename() -> None:
    """A PHASE_07 file names another one only as its dependency, and the docstring says it is temporary."""
    for stem in FILES:
        module = f7.migration(stem)
        text = Path(str(module.__file__)).read_text(encoding="utf-8")
        assert "NUMBERS 0700 - 0703 ARE TEMPORARY" in text, stem
        code = text.split('"""', 2)[2]
        named = re.findall(r"\b\d{4}_phase07\w+", code)
        needed = [n for _a, n in module.Migration.dependencies if "phase07" in n]
        assert named == needed, stem
