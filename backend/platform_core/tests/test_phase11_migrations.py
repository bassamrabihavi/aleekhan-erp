"""PHASE_11 / 11.2 migrations 1101-1104 (temporary numbers): reverse to 0064 and forward again on the test
database. Without data the reverse leaves nothing of PHASE_11 and gives back the PHASE_01 draft-only CHECK,
and forward restores an identical schema and catalogue; with data it is refused and nothing changes.
The database is always migrated back to the leaf. Preparatory; synthetic data only."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.ops.models import RunnerHeartbeat
from platform_core.params.models import DynamicFieldDefinition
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
from platform_core.tests.test_phase11_schema import _run as _job_run

BEFORE = (APP, "0064_dec011_style_time_groups")
HEAD = (APP, "1104_phase11_two_people")
GUARDS = import_module("platform_core.migrations.1102_phase11_db_guards")
SEED = import_module("platform_core.migrations.1103_phase11_seed_rollback_guard")
P11 = {"1101_phase11_schema", "1102_phase11_db_guards", "1103_phase11_seed_rollback_guard"}
TWO = import_module("platform_core.migrations.1104_phase11_two_people")
GATEWAY = "SELECT id, state, provider_kind, provider_key, row_version FROM platform_ai_gateway"

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase04_tx")]


def _tables() -> set[str]:
    return {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}


def test_reverse_without_data_and_forward_restore_the_same_schema_and_keep_the_phase01_drafts() -> None:
    assert _leaf() == HEAD
    drop_all_added_kind_counters()
    draft = f.dynamic_field(published=False)
    DynamicFieldDefinition.objects.filter(pk=draft.pk).update(label_fa="برچسب دوم", updated_by=user())
    RunnerHeartbeat.objects.create(runner_key="run_capacity_solves")  # operational state: no obstacle (11.3)
    schema, catalogue = _snapshot(), _catalogue()
    try:
        _migrate(BEFORE)
        assert not {*P11, HEAD[1]} & _applied()
        assert not _tables() & {*GUARDS.PHASE11_TABLES, TWO.TABLE}
        assert not _rows("SELECT proname FROM pg_proc WHERE proname LIKE 'phase11%%'")
        assert not _rows("SELECT 1 FROM pg_trigger WHERE tgname = 'trg_platform_job_run_retry'")
        assert not _rows(
            "SELECT 1 FROM information_schema.columns WHERE (table_name, column_name) IN "
            "(('platform_job_run', 'retry_of_id'), ('platform_dynamic_field_definition', 'allowed_values'), "
            "('platform_dynamic_field_definition', 'author_ids'))"
        )
        checks = _rows("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = %s", [
            "ck_dynamic_field_draft_only"
        ])  # fmt: skip
        assert len(checks) == 1 and "DRAFT" in checks[0][0]
        assert _rows("SELECT field_key, status, label_fa FROM platform_dynamic_field_definition") == [
            (draft.field_key, "DRAFT", "برچسب دوم")
        ]
        assert _catalogue() == catalogue  # PHASE_11 grants nothing
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema
    assert _catalogue() == catalogue
    assert _rows(GATEWAY) == [(1, "OFF", "NONE", None, 1)]
    # creator and last editor of before the round trip are still kept away from the publication
    draft.refresh_from_db()
    for who in (draft.created_by, draft.updated_by):
        with pytest.raises(IntegrityError, match="ck_dynamic_field_published_by_other"), transaction.atomic():
            DynamicFieldDefinition.objects.filter(pk=draft.pk).update(
                status="PUBLISHED", published_by=who, published_at=Now()
            )


def _change_gateway() -> None:
    f.gateway_on()
    f.gateway_stop()
    with connection.cursor() as cur:  # only the gateway is left as evidence
        cur.execute("ALTER TABLE platform_ai_budget DISABLE TRIGGER USER")
        cur.execute("DELETE FROM platform_ai_budget")
        cur.execute("ALTER TABLE platform_ai_budget ENABLE TRIGGER USER")


def _retry_run() -> None:
    kind = _rows("SELECT job_type FROM platform_job_definition WHERE NOT protected ORDER BY 1 LIMIT 1")[0][0]
    _job_run(kind, "QUEUED", retry_of=_job_run(kind))


def _draft_with_an_earlier_editor() -> None:
    """REV-1125: PHASE_01 knows creator and last editor only; the one between would be forgotten."""
    draft = f.dynamic_field(published=False)
    for label in ("برچسب دوم", "برچسب سوم"):
        DynamicFieldDefinition.objects.filter(pk=draft.pk).update(label_fa=label, updated_by=user())


@pytest.mark.parametrize(
    ("table", "use"),
    [
        ("platform_dynamic_field_definition", _draft_with_an_earlier_editor),
        ("platform_rule_definition", f.rule),
        ("platform_form_layout", f.layout),
        ("platform_ai_gateway", _change_gateway),
        ("platform_dynamic_field_definition", f.dynamic_field),
        ("platform_job_run", _retry_run),
        ("platform_dynamic_field_retirement", lambda: f.retirement(f.dynamic_field())),
    ],
)
def test_reverse_is_refused_while_phase11_is_used(table: str, use: Callable[[], Any]) -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    drop_all_added_kind_counters()
    f2.ensure_phase02_catalogue()
    use()
    with pytest.raises(RuntimeError, match=rf"^PHASE11_ROLLBACK_REFUSED: PHASE_11 data exists in {table} \("):
        _migrate(BEFORE)
    assert {*P11, HEAD[1]} <= _applied()  # all or nothing: the guards of 1104 stay too
    assert {*GUARDS.PHASE11_TABLES, TWO.TABLE} <= _tables()


def test_the_rollback_guard_covers_every_phase11_table_and_change() -> None:
    assert {*SEED.DATA_TABLES, "platform_ai_gateway", "platform_runner_heartbeat"} == set(
        GUARDS.PHASE11_TABLES
    )
    assert len(GUARDS.PHASE11_TABLES) == 20
    assert set(SEED.OTHER_USE) - set(GUARDS.PHASE11_TABLES) == {
        "platform_dynamic_field_definition",
        "platform_job_run",
    }
