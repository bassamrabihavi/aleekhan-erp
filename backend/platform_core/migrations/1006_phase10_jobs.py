"""PHASE_10 / 10.6: the types of the three scheduled jobs (``jobs/phase10.py``). TEMPORARY NUMBER, see 1001.

A job run refers to a job type, and job types are only seeded by migrations (0007). No schema change.
Reverse, as in 0018 and 0029: the types go with their runs. These are records of operation; the audit rows of
the runs and everything the jobs wrote stay. Frozen data: no application code is imported.
"""

from typing import Any

from django.db import migrations

JOBS = {
    "pay_effect_sweep": "اعمال تغییرات تأییدشده حقوق در روز شروع",
    "certificate_expiry_sweep": "انقضای گواهی مهارت پس از آخرین روز اعتبار",
    "quote_expiry_sweep": "انقضای پیشنهادهای قیمت پس از آخرین روز اعتبار",
}


def seed_jobs(apps: Any, schema_editor: Any) -> None:
    definitions = apps.get_model("platform_core", "JobDefinition").objects.using(
        schema_editor.connection.alias
    )
    for job_type, name_fa in JOBS.items():
        definitions.get_or_create(
            job_type=job_type, defaults={"name_fa": name_fa, "cancellable": True, "protected": False}
        )


def unseed_jobs(apps: Any, schema_editor: Any) -> None:
    for job_type in JOBS:  # plain SQL, as 0018
        schema_editor.execute("DELETE FROM platform_job_run WHERE job_type = %s", [job_type])
        schema_editor.execute("DELETE FROM platform_job_definition WHERE job_type = %s", [job_type])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1005_phase10_labour_overhead"),
    ]

    operations = [migrations.RunPython(seed_jobs, unseed_jobs)]
