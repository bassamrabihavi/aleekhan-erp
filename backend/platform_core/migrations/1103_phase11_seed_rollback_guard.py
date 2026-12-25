"""PHASE_11 / 11.2: the AI gateway row (**OFF**) and the rollback guard (temporary number).

Seeded: one row in ``platform_ai_gateway`` with state OFF and every other column empty. Nothing else: no permission,
role or grant (N11-1), rule or golden case (N11-2 / N11-3), layout or field (N11-4), retention period (N11-6),
provider, budget, tariff or ceiling (N11-9), tool permission, monitoring limit.

Reverse: **refused** (``PHASE11_ROLLBACK_REFUSED``) while the reverse of 1101 would lose data: any row of a PHASE_11
table except the untouched gateway row and the runner heartbeats (operational state), a dynamic field that is not a plain PHASE_01 draft
or has an editor between its creator and its last editor, or a job run that is a
retry. Otherwise it does nothing: the gateway row disappears with its table.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every PHASE_11 table (1102 PHASE11_TABLES, frozen copy) except the gateway and the runner heartbeats: those
# are operational state that every runner writes on each pass, and losing them loses nothing
DATA_TABLES = (
    "platform_rule_definition",
    "platform_rule_revision",
    "platform_rule_golden_case",
    "platform_rule_simulation",
    "platform_form_layout",
    "platform_form_layout_revision",
    "platform_dynamic_field_value_set",
    "platform_dynamic_field_value",
    "platform_health_sample",
    "platform_ai_budget",
    "platform_ai_conversation",
    "platform_ai_request",
    "platform_ai_tool_call",
    "platform_ai_source_reference",
    "platform_ai_pseudonym",
    "platform_ai_tool_permission",
    "platform_ai_action_proposal",
    "platform_ai_usage",
)
# changes the reverse of 1101 would lose without dropping a used table
OTHER_USE = {
    "platform_ai_gateway": "row_version > 1 OR state <> 'OFF' OR provider_kind <> 'NONE'",
    "platform_dynamic_field_definition": (
        "status <> 'DRAFT' OR allowed_values IS NOT NULL OR reference_scope IS NOT NULL"
        # an earlier editor of a draft: PHASE_01 keeps creator and last editor only, he could publish it afterwards
        " OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(author_ids) a"
        " WHERE a IS DISTINCT FROM created_by_id::text AND a IS DISTINCT FROM updated_by_id::text)"
    ),
    "platform_job_run": "retry_of_id IS NOT NULL",
}


def seed(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "INSERT INTO public.platform_ai_gateway (id, state) VALUES (1, 'OFF') ON CONFLICT (id) DO NOTHING"
        )


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    checks = {**dict.fromkeys(DATA_TABLES, "true"), **OTHER_USE}
    used = []
    with schema_editor.connection.cursor() as cur:
        for table, condition in checks.items():
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table} WHERE {condition})")  # noqa: S608 - fixed text
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE11_ROLLBACK_REFUSED: PHASE_11 data exists in "
            + ", ".join(used)
            + " (reversing 1101 would lose it)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1102_phase11_db_guards"),
    ]

    operations = [
        migrations.RunPython(seed, refuse_while_used),
    ]
