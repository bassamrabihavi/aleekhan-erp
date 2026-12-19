"""PHASE_05 / 05.2: non-sensitive seed - the PHASE_01 job type of the capacity solver (page 36: health and
safe
cancel, STATE_TRANSITIONS 8.5). Metadata only.

* ``capacity_solve``: cancellable (``cancelScenarioRun`` / ``requestJobCancel``, Gate d), not protected. Its
  time
  limit is a rule-set parameter (DEC-088 = N5-5 (a), PROVISIONAL): **no value is seeded** - runs carry a
  labelled
  TECHNICAL DEFAULT set by IT for server load until the owner approves the rule set.
* Nothing else is seeded: no line, calendar, shift time, break, holiday, crew, headcount, roster entry, skill,
  machine, slot count, downtime, program, forecast, scenario or SWU value (DEC-013 / DEC-034 / DEC-086 /
  DEC-087 (a),
  DEC-012 (b)). Every such row is entered by its owner after the decisions.

Reverse: **refused** (``PHASE05_ROLLBACK_REFUSED``) while any PHASE_05 row or any ``capacity_solve`` job run
exists
(the reverse of 0046 would drop the rows; a used schema needs an export / compensation plan, never a silent
delete);
otherwise removes the job type.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

JOB_TYPE = "capacity_solve"
JOB_NAME_FA = "محاسبه سناریوی ظرفیت و زمان‌بندی"
JOB_DECISION = "DEC-088"

# every PHASE_05 table (0047 PHASE05_TABLES, frozen copy)
DATA_TABLES = (
    "resource_line",
    "resource_line_product_type",
    "resource_calendar",
    "resource_calendar_revision",
    "resource_calendar_shift",
    "resource_calendar_break",
    "resource_calendar_week_day",
    "resource_calendar_rotation_day",
    "resource_calendar_exception",
    "workforce_member",
    "workforce_skill_validity",
    "workforce_planned_absence",
    "workforce_shift_assignment",
    "maintenance_machine",
    "maintenance_downtime",
    "planning_program",
    "planning_program_version",
    "planning_forecast_line",
    "planning_forecast_consumption",
    "planning_capacity_scenario",
    "planning_scenario_order_line",
    "planning_resource_transfer",
    "planning_resource_transfer_member",
    "planning_resource_transfer_machine",
    "planning_estimate",
    "planning_scenario_run",
    "planning_resource_allocation",
    "planning_constraint_violation",
    "planning_schedule_version",
    "planning_operation_instance",
    "planning_committed_allocation",
    "planning_commitment",
    "planning_fasttrack_request",
)


def seed(apps: Any, schema_editor: Any) -> None:
    job_definition = apps.get_model("platform_core", "JobDefinition")
    job_definition.objects.using(schema_editor.connection.alias).get_or_create(
        job_type=JOB_TYPE,
        defaults={
            "name_fa": JOB_NAME_FA,
            "cancellable": True,
            "protected": False,
            "decision_id": JOB_DECISION,
        },
    )


def unseed(apps: Any, schema_editor: Any) -> None:
    """The first step of a PHASE_05 rollback: refused while any PHASE_05 row or solver job run exists."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
        cur.execute("SELECT EXISTS (SELECT 1 FROM public.platform_job_run WHERE job_type = %s)", [JOB_TYPE])
        if cur.fetchone()[0]:
            used.append(f"platform_job_run ({JOB_TYPE})")
    if used:
        raise RuntimeError(
            "PHASE05_ROLLBACK_REFUSED: PHASE_05 rows exist in "
            + ", ".join(used)
            + " (reversing 0046 would drop them)"
        )
    schema_editor.execute("DELETE FROM platform_job_definition WHERE job_type = %s", [JOB_TYPE])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0047_phase05_db_guards"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
