"""PHASE_07 / 07.2: the reasons of a line stop and of a pause the employer decided, and the rollback guard of the schema.

THE NUMBERS 0700 - 0703 ARE TEMPORARY (see ``phase07_schema``): renumbering = rename + ``dependencies``.

Forward: the six reasons of a line stop (F-3, part of DEC-119; employer card of 2026-12-24 08:26:36 UTC), ACTIVE, in his
words. They name the decision instead of two people. ``outside_operator_control`` is his second answer to F-3 (DEC-165,
APPROVED, employer card of 2026-12-30 13:48:34 UTC): all of the six except
"مشکل کیفیت" are outside the control of the operator; the minutes of a stop for quality stay in his own figures. A
database made before that answer has NULL there and is made anew. ``needs_machine`` is no answer of the employer but rule P07-INV-12: the minutes of a machine that
stands come from its record in Maintenance, so the reason that says "the machine failed" names that record.

And the five reasons of a pause by the operator (F-3, part of DEC-119; employer card of 2027-01-02 07:19:37 UTC), in his
words. Whether a pause counts in the figures of the person was not asked: ``outside_operator_control`` is NULL. A pause
names no machine stop (``ck_production_reason_code_machine_stop``), so ``needs_machine`` is false for all five.

Nothing else is seeded: reasons for scrap, rework and waste (still undecided), stations, devices, instruments, limits and numbers
are entered by the factory. No job type and no number counter: ``*_no`` values are made as in PHASE_06. The rights
follow in ``phase07_matrix_v70``.

Undo in the application: a reason is retired (``retireReasonCode``); records that used it keep it. Undo of the migration:
the eleven rows go while nobody touched them.

Reverse: **refused** (``PHASE07_ROLLBACK_REFUSED``) while any PHASE_07 table has another row, or one of the eleven was
changed; a used schema needs an export or a compensation plan, never a silent delete. Frozen data: this file must not
import application code.
"""

from importlib import import_module
from typing import Any

from django.db import migrations

DEPENDENCY = "0701_phase07_db_guards"
DATA_TABLES: tuple[str, ...] = import_module(f"platform_core.migrations.{DEPENDENCY}").PHASE07_TABLES

REASONS_TABLE = "production_reason_code"
DECISION = "DEC-119"
DECIDED_AT = "2026-12-24 08:26:36+00"
# code -> (words of the employer, outside the control of the operator, names the stop of a machine)
LINE_STOP_REASONS: dict[str, tuple[str, bool, bool]] = {
    "MACHINE_FAILURE": ("خرابی دستگاه", True, True),
    "MATERIAL_NOT_ARRIVED": ("نرسیدن مواد", True, False),
    "POWER_CUT": ("قطع برق", True, False),
    "NO_STAFF": ("نبود نیرو", True, False),
    "QUALITY_PROBLEM": ("مشکل کیفیت", False, False),
    "MOULD_OR_MODEL_CHANGE": ("تعویض قالب یا مدل", True, False),
}
PAUSES_DECIDED_AT = "2027-01-02 07:19:37+00"
# code -> words of the employer
PAUSE_REASONS: dict[str, str] = {
    "PREVIOUS_STEP_NOT_ARRIVED": "نرسیدن کار از مرحله قبل",
    "NO_MATERIAL": "نبود مواد",
    "MACHINE_FAILURE": "خرابی دستگاه",
    "OTHER_WORK": "کار دیگر",
    "PERSONAL": "کار شخصی",
}
SEEDED = [
    ("LINE_STOP", code, title, outside, machine, DECIDED_AT)
    for code, (title, outside, machine) in LINE_STOP_REASONS.items()
] + [("PAUSE", code, title, None, False, PAUSES_DECIDED_AT) for code, title in PAUSE_REASONS.items()]
_UNTOUCHED = "decision_id = %s AND kind || ':' || code = ANY(%s) AND status = 'ACTIVE' AND row_version = 1"


def seed_reasons(cur: Any) -> None:
    """The application can only propose a reason (lifecycle trigger): the owner of the schema writes these."""
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    cur.execute(f"ALTER TABLE public.{REASONS_TABLE} DISABLE TRIGGER trg_{REASONS_TABLE}_c_lifecycle")
    for kind, code, title, outside, machine, decided_at in SEEDED:
        cur.execute(
            f"INSERT INTO public.{REASONS_TABLE} "  # noqa: S608 - fixed name
            "(id, kind, code, title_fa, outside_operator_control, needs_machine, status, decision_id, approved_at) "
            "VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, 'ACTIVE', %s, %s)",
            [kind, code, title, outside, machine, DECISION, decided_at],
        )
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    cur.execute(f"ALTER TABLE public.{REASONS_TABLE} ENABLE TRIGGER trg_{REASONS_TABLE}_c_lifecycle")


def forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        seed_reasons(cur)


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    used = []
    ours = [DECISION, [f"{kind}:{code}" for kind, code, *_ in SEEDED]]
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            but, values = (f" WHERE NOT ({_UNTOUCHED})", ours) if table == REASONS_TABLE else ("", None)
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table}{but})", values)  # noqa: S608 - fixed names
            if cur.fetchone()[0]:
                used.append(table)
        if used:
            raise RuntimeError(
                "PHASE07_ROLLBACK_REFUSED: PHASE_07 rows exist in "
                + ", ".join(sorted(used))
                + " (reversing the schema would drop them)"
            )
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(f"ALTER TABLE public.{REASONS_TABLE} DISABLE TRIGGER trg_{REASONS_TABLE}_no_delete")
        cur.execute(f"DELETE FROM public.{REASONS_TABLE} WHERE {_UNTOUCHED}", ours)  # noqa: S608 - fixed names
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(f"ALTER TABLE public.{REASONS_TABLE} ENABLE TRIGGER trg_{REASONS_TABLE}_no_delete")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", DEPENDENCY),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
