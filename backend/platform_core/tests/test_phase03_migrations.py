"""PHASE_03 / 03.2-03.6 migrations 0030-0038: reverse to 0029 (the reviewed PHASE_02 head) and forward again
on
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
from platform_core.tests.migration_helpers import ALL_ADDED_COUNTER_KINDS, drop_all_added_kind_counters

APP = "platform_core"
BEFORE = (APP, "0029_dec059_cr_open_expiry")
GUARDS = import_module("platform_core.migrations.0031_phase03_db_guards")
SEED32 = import_module("platform_core.migrations.0032_phase03_seed_sources")
V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
V31 = import_module("platform_core.migrations.0036_dec062_engineering_read_rights")
V32 = import_module("platform_core.migrations.0038_dec073_dxf_run_retry")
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


# 0034 (03.3) + 0043 (04.3) kinds: reversing either CHECK is refused while a row of its kinds exists
NEW_COUNTER_KINDS = ALL_ADDED_COUNTER_KINDS


def _drop_synthetic_new_kind_counters() -> None:
    """TEST-ONLY: earlier engine tests of this run committed EC- / TP- / TF- (and 04.3 BM- / OP- / TS- / ST- /
    PS-) counter rows; reversing 0034 / 0043 is refused while such a row exists (by design), so the throw-away
    test database owner removes those rows first (shared helper, ``migration_helpers``)."""
    drop_all_added_kind_counters()


def _function_source(name: str) -> str:
    ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [name])
    return str(src)


def test_0030_0033_reverse_to_0029_and_forward_restore_the_same_schema_and_matrix() -> None:
    leaf = _leaf()
    # PHASE_04 0039-0045 (04.2 / 04.3 / 04.6), PHASE_05 0046-0050 (05.2 / 05.6) and PHASE_06 0051-0054 (06.2)
    # + 0055 (06.3 R1) + 0056 (06.4, DEC-095 (c)) + 0057 (06.4 REV-0641) + 0058 + 0059 (06.6) + 0060 (06.8,
    # matrix v6.1) + 0061 (06.8 final wiring, matrix v6.2) + 0062 / 0063 (DEC-011 signed sheet: matrix v6.3,
    # time method columns) + 0064 (DEC-011 item 6: style time groups, matrix v6.4) + PHASE_10 1001-1015
    assert leaf == (APP, "1015_phase10_deputy_apart")
    _drop_synthetic_new_kind_counters()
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


def _counter_kinds() -> str:
    ((definition,),) = _rows(
        "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c WHERE c.conname = 'ck_number_counter_kind'"
    )
    return str(definition)


def test_0034_widens_the_counter_kinds_and_reverses_cleanly() -> None:
    """03.3: EC- / TP- / TF- numbering kinds; reverse restores the 0025 CHECK (no counter row of a new
    kind)."""
    leaf = _leaf()
    _drop_synthetic_new_kind_counters()
    schema_before = _snapshot()
    for kind in ("eng_change", "tech_package", "fab_request"):
        assert f"'{kind}'" in _counter_kinds()
    try:
        assert not _rows("SELECT 1 FROM platform_number_counter WHERE kind = ANY(%s)", [NEW_COUNTER_KINDS])
        _migrate((APP, "0033_dec062_matrix_v30"))
        kinds = _counter_kinds()
        assert "'change_request'" in kinds and "eng_change" not in kinds and "fab_request" not in kinds
        _migrate(leaf)
        assert _snapshot() == schema_before
    finally:
        _migrate(leaf)


def _die_code_constraints() -> dict[str, str]:
    """Constraint definitions and (partial unique) index definitions of ``engineering_die_code``."""
    out = dict(
        _rows(
            "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = 'engineering_die_code'"
        )
    )
    out.update(_rows("SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'engineering_die_code'"))
    return out


def test_0035_reissue_columns_guard_and_reverse() -> None:
    """03.4 / DEC-008 amendment (REV-0335): re-issue link + reason, conditional code uniqueness, the guard
    extension and the immutable trigger; reverse restores the 0031 guard body and the unconditional unique."""
    leaf = _leaf()
    _drop_synthetic_new_kind_counters()
    schema_before = _snapshot()
    cons = _die_code_constraints()
    assert (
        "WHERE" in cons["uq_engineering_die_code_ns_code"]
        and "CANCELLED" in cons["uq_engineering_die_code_ns_code"]
    )
    assert "ck_engineering_die_code_reissue" in cons
    assert "reissue_of_id" in _function_source("engineering_die_code_guard")
    try:
        _migrate((APP, "0034_phase03_engine_numbers"))
        cons = _die_code_constraints()
        assert "WHERE" not in cons["uq_engineering_die_code_ns_code"]
        assert "ck_engineering_die_code_reissue" not in cons
        src = _function_source("engineering_die_code_guard")
        assert "reissue_of_id" not in src and "ck_engineering_die_code_die_set_once" in src
        cols = {
            r[0]
            for r in _rows(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'engineering_die_code'"
            )
        }
        assert not cols & {"reissue_of_id", "reissue_reason"}
        assert not _rows(
            "SELECT 1 FROM pg_trigger WHERE tgname = 'trg_engineering_die_code_b_immutable_reissue'"
        )
        _migrate(leaf)
        assert _snapshot() == schema_before
    finally:
        _migrate(leaf)


def _grants_with_cap() -> set[tuple[str, str, str, str]]:
    return set(
        _rows(
            "SELECT r.code, rp.permission_action, rp.grant_mode, rp.max_sensitivity "
            "FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id"
        )
    )


def _versions(roles: list[str]) -> dict[str, str]:
    return dict(_rows("SELECT code, matrix_version FROM platform_role WHERE code = ANY(%s)", [roles]))


def test_0036_adds_exactly_four_read_grants_and_reverses_cleanly() -> None:
    """03.5 / DEC-062 amendment 2026-12-15: engineering_officer and engineering_approver read documents
    (S2 cap) and products; reverse removes exactly those four grants and puts both roles back to 3.0.
    No write, approve, release or issue cell comes with it (before / after sets)."""
    leaf = _leaf()
    _drop_synthetic_new_kind_counters()
    schema_before, grants_leaf = _snapshot(), _grants_with_cap()
    roles = list(V31.ROLES)
    try:
        _migrate((APP, "0035_dec008_die_code_reissue"))
        grants_before = _grants_with_cap()
        assert _versions(roles) == dict.fromkeys(roles, "3.0")
        _migrate((APP, "0036_dec062_engineering_read_rights"))
        grants_after = _grants_with_cap()
        added = grants_after - grants_before
        assert grants_before - grants_after == set()
        assert added == {
            ("engineering_officer", "platform.document.read", "SCOPE", "S2"),
            ("engineering_approver", "platform.document.read", "SCOPE", "S2"),
            ("engineering_officer", "identity.product.read", "SCOPE", ""),
            ("engineering_approver", "identity.product.read", "SCOPE", ""),
        }
        flags = _rows(
            "SELECT action, mfa_step_up, business_approval, maker_checker FROM platform_permission "
            "WHERE action = ANY(%s)",
            [sorted({a for _r, a, _m, _c in added})],
        )
        assert len(flags) == 2
        assert all(a.endswith(".read") and not (mfa or ba or sod) for a, mfa, ba, sod in flags)
        assert _versions(roles) == dict.fromkeys(roles, "3.1")
        _migrate(leaf)
        assert _grants_with_cap() == grants_leaf
        assert _snapshot() == schema_before
    finally:
        _migrate(leaf)


def _run_constraints() -> dict[str, str]:
    return dict(
        _rows(
            "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t "
            "ON t.oid = c.conrelid WHERE t.relname = 'engineering_dxf_extraction_run'"
        )
    )


def test_0038_attempt_columns_guard_and_matrix_v32_reverse_cleanly() -> None:
    """03.6 / DEC-073 (a) PROVISIONAL: attempt number + predecessor, the four-column input key, the attempt
    guard and exactly one new grant (engineering_approver, no MFA / BA / SoD flag); reverse restores the
    three-column key, drops the guard and the columns, removes the permission and puts the role back to
    3.1."""
    leaf = _leaf()
    _drop_synthetic_new_kind_counters()
    schema_before, matrix_before, grants_leaf = _snapshot(), _matrix(), _grants_with_cap()
    cons = _run_constraints()
    assert "attempt_no" in cons["uq_engineering_dxf_run_input"]
    assert {"ck_engineering_dxf_run_attempt_range", "ck_engineering_dxf_run_attempt_chain"} <= set(cons)
    assert "fk_engineering_dxf_extraction_run__retry_of_id" in cons
    v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")  # 04.3, on top of 0038
    # 0064 (DEC-011 item 6, matrix v6.4) moved the engineering approver from 4.0 on to 6.4
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    assert V32.ROLE in v64.ROLES and v64.PREVIOUS_VERSIONS[V32.ROLE] == v40.MATRIX_VERSION
    assert _versions([V32.ROLE]) == {V32.ROLE: v64.MATRIX_VERSION}
    v40_grants = {(role, a, "SCOPE", "") for a, roles in v40.GRANTS.items() for role in roles}
    v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")  # 05.2, on top of 0042
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v50.GRANTS.items() for role in roles}
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")  # 06.2, on top of 0049
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v60.GRANTS.items() for role in roles}
    v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")  # 06.8, on top of 0054
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v61.GRANTS.items() for role in roles}
    v62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")  # 06.8 final, on top of 0060
    v40_grants |= {
        (role, a, "SCOPE", "") for a, roles in {**v62.GRANTS, **v62.NEW_GRANTS}.items() for role in roles
    }
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")  # DEC-011, on top of 0061
    v40_grants -= {(role, a, "SCOPE", "") for a, roles in v63.REVOKES.items() for role in roles}
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v63.GRANTS.items() for role in roles}
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")  # DEC-011 item 6
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v64.GRANTS.items() for role in roles}
    v100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")  # on top of all of them
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v100.GRANTS.items() for role in roles}
    v101 = import_module("platform_core.migrations.1005_phase10_labour_overhead")
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v101.GRANTS.items() for role in roles}
    v102 = import_module("platform_core.migrations.1007_phase10_owner_review")
    v40_grants |= {(role, a, "SCOPE", "") for a, roles in v102.GRANTS.items() for role in roles}
    for name in ("1010_phase10_pay_deputies", "1013_phase10_hr_deputy"):
        later = import_module(f"platform_core.migrations.{name}")
        v40_grants |= {(role, a, "SCOPE", "") for a, roles in later.GRANTS.items() for role in roles}
    try:
        _migrate((APP, "0037_phase03_integration"))
        cons = _run_constraints()
        assert "attempt_no" not in cons["uq_engineering_dxf_run_input"]
        assert not {c for c in cons if "attempt" in c or "retry_of" in c}
        cols = {
            r[0]
            for r in _rows(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'engineering_dxf_extraction_run'"
            )
        }
        assert not cols & {"attempt_no", "retry_of_id"}
        assert not _rows("SELECT 1 FROM pg_proc WHERE proname = 'engineering_dxf_run_attempt_guard'")
        assert not _rows("SELECT 1 FROM platform_permission WHERE action = %s", [V32.ACTION])
        assert grants_leaf - _grants_with_cap() == {(V32.ROLE, V32.ACTION, "SCOPE", "")} | v40_grants
        assert _grants_with_cap() - grants_leaf == set()
        assert _versions([V32.ROLE]) == {V32.ROLE: "3.1"}
        _migrate(leaf)
        assert _snapshot() == schema_before
        assert _matrix() == matrix_before
        flags = _rows(
            "SELECT mfa_step_up, business_approval, maker_checker, matrix_version, decision_id "
            "FROM platform_permission WHERE action = %s",
            [V32.ACTION],
        )
        assert flags == [(False, False, False, "3.2", "DEC-073")]
    finally:
        _migrate(leaf)
