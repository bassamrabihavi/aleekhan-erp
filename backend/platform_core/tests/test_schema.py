"""Schema-level checks: seed row, named constraints, timestamptz, no out-of-scope tables, no drift."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.models import SchemaMeta
from platform_core.tests import phase08_names, phase09_names

PLATFORM_TABLES = [
    "platform_audit_event",
    "platform_outbox_event",
    "platform_idempotency_record",
    "platform_schema_meta",
    # 00.6 integration framework
    "platform_inbox_event",
    "platform_compensation_record",
    "platform_integration_source",
    "platform_import_batch",
    "platform_import_staging_row",
    "platform_conflict_item",
]
# PHASE_01 / 01.2 platform tables (identity, org, workflow, documents, params, jobs). No business entity.
PHASE01_TABLES = [
    "platform_user",
    "platform_credential",
    "platform_password_history",
    "platform_mfa_factor",
    "platform_recovery_code",
    "platform_session",
    "platform_login_attempt",
    "platform_permission",
    "platform_role",
    "platform_role_permission",
    "platform_role_assignment",
    "platform_break_glass_usage",
    "platform_org_unit_type",
    "platform_org_unit",
    "platform_org_unit_history",
    "platform_position",
    "platform_position_history",
    "platform_position_assignment",
    "platform_workflow_definition",
    "platform_workflow_instance",
    "platform_workflow_step_event",
    "platform_approval_request",
    "platform_work_task",
    "platform_upload_type",
    "platform_stored_object",
    "platform_document",
    "platform_document_revision",
    "platform_parameter_definition",
    "platform_parameter_value",
    "platform_dynamic_field_definition",
    "platform_job_definition",
    "platform_job_run",
    "platform_audit_integrity_run",
]


@pytest.mark.django_db
def test_seed_row_present_and_singleton() -> None:
    meta = SchemaMeta.objects.get()
    assert meta.id == 1
    # 0010 (PHASE_01 / 01.2) moves the marker forward; its reverse restores the 0003 values
    assert meta.schema_contract == "PHASE_01.2"
    assert meta.seeded_by_migration == "platform_core.0010_seed_phase01_catalogue"
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        SchemaMeta.objects.create(id=2, schema_contract="x", seeded_by_migration="x")
    assert "ck_schema_meta_singleton" in str(exc.value)


@pytest.mark.django_db
def test_all_check_constraints_are_explicitly_named() -> None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT conrelid::regclass::text, conname FROM pg_constraint "
            "WHERE contype = 'c' AND conrelid::regclass::text = ANY(%s)",
            [PLATFORM_TABLES + PHASE01_TABLES],
        )
        rows = cur.fetchall()
    assert len(rows) >= 200
    unnamed = [r for r in rows if not r[1].startswith("ck_")]
    assert unnamed == []


@pytest.mark.django_db
def test_timestamps_are_timestamptz() -> None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_name = ANY(%s) AND right(column_name, 3) = '_at'",
            [PLATFORM_TABLES + PHASE01_TABLES],
        )
        rows = cur.fetchall()
    assert len(rows) >= 80
    assert {r[2] for r in rows} == {"timestamp with time zone"}


@pytest.mark.django_db
def test_only_platform_tables_no_business_or_django_auth_tables() -> None:
    """PHASE_01 adds platform tables only; PHASE_02 / 02.2 adds exactly the Identity and Commercial tables of
    migration 0019 (``identity_*`` / ``commercial_*``). No django.contrib.auth/session tables."""
    from importlib import import_module

    phase02 = import_module("platform_core.migrations.0020_phase02_db_guards").PHASE02_TABLES
    # PHASE_03 / 03.2 (migration 0030): engineering_* / supply_* / toolroom_* + the Commercial artwork record
    phase03 = import_module("platform_core.migrations.0031_phase03_db_guards").PHASE03_TABLES
    # PHASE_04 / 04.2 (migration 0039): engineering_* (BOM, OPC, time, production sheet) + material_* master
    phase04 = import_module("platform_core.migrations.0040_phase04_db_guards").PHASE04_TABLES
    # PHASE_04 / 04.6 (migration 0045): the legacy BOM column-map table
    phase04_integration = (import_module("platform_core.migrations.0045_phase04_integration").TABLE,)
    # PHASE_05 / 05.2 (migration 0046): planning_* / resource_* / workforce_* / maintenance_*
    phase05 = import_module("platform_core.migrations.0047_phase05_db_guards").PHASE05_TABLES
    # PHASE_05 / 05.6 (migration 0050): planning input signals + repair needs
    phase05_integration = import_module("platform_core.migrations.0050_phase05_integration").TABLES
    # PHASE_06 / 06.2 (migration 0051): warehouse_* / supply_* (material purchasing) / integration_*
    phase06 = import_module("platform_core.migrations.0052_phase06_db_guards").PHASE06_TABLES
    # PHASE_06 / 06.6 (migration 0058): the warehouse input-need queue
    phase06_integration = import_module("platform_core.migrations.0058_phase06_integration").TABLES
    # PHASE_07 / 07.2 part A: production_* and the maintenance work of the shop floor
    phase07 = f7.migration("phase07_db_guards").PHASE07_TABLES
    # PHASE_08 / 08.2 (work-ahead): quality_* (the part without PHASE_07 / PHASE_09 references)
    phase08 = import_module(f"platform_core.migrations.{phase08_names.GUARDS}").PHASE08_TABLES
    phase08b = phase08_names.PRODUCT_TABLES
    # PHASE_09 / 09.2 part A (work-ahead): fg_location + dispatch_* (the part that needs PHASE_02 only)
    phase09 = import_module(f"platform_core.migrations.{phase09_names.GUARDS}").PHASE09_TABLES
    with connection.cursor() as cur:
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        tables = {r[0] for r in cur.fetchall()}
    # 02.4 (migration 0025): the technical number counter (SQL table, no Django model)
    assert tables == {
        *PLATFORM_TABLES,
        *PHASE01_TABLES,
        *phase02,
        *phase03,
        *phase04,
        *phase04_integration,
        *phase05,
        *phase05_integration,
        *phase06,
        *phase06_integration,
        *phase07,
        *phase08,
        *phase08b,
        *phase09,
        "platform_number_counter",
        "django_migrations",
    }


@pytest.mark.django_db
def test_no_missing_migrations() -> None:
    out = StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=out)
    assert "No changes detected" in out.getvalue()
