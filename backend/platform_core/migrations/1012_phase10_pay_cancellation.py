"""PHASE_10 / 10.3m: an approved pay change can be cancelled before its start date (P10-D11 (a), the employer
2026-12-30). TEMPORARY NUMBER, see 1001.

``hr_pay_change_cancellation``: who asked, why, and who decided. A request can have several, at most one is open. The
reason and the note are texts of pay: S4, closed to the read-only role (``ops/db/grants.sql``).

* ``hr_pay_change_request`` gets the end state CANCELLED. It is entered only from APPROVED and only through an APPROVED
  cancellation: inserting no row and writing no state by hand leads there.
* Asking and deciding need the change to be APPROVED and its start date to be later than today in Tehran, by the clock
  of the database after the row of the change is locked. A pay record is written on the start date or later (1002), so a
  change never has both; whoever comes second is refused.
* Deciding: nobody who asked for the cancellation or for the change, or wrote one of them, and nobody about himself; a
  deputy (1010) only about a holder of the management stage. That the decider holds the stage is checked by the engine.
* A cancellation that nobody decided becomes LAPSED when the change takes effect.
* No rule about inactive persons (1009): a cancellation writes no pay.

No permission is added (matrix stays 10.3). Forward: changes no row. Reverse: **refused**
(``PHASE10_CANCELLATION_ROLLBACK_REFUSED``) while a cancellation exists: a cancelled change has no state before this
migration, and as APPROVED it would take effect. Frozen: no application code (only helpers of 0040).
"""

import uuid
from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import F, Q
from django.db.models.functions import Length, Now
from django.db.models.lookups import GreaterThanOrEqual

G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
TABLE = "hr_pay_change_cancellation"
REQUEST = "hr_pay_change_request"
STAGES = [
    ("DRAFT", "Draft"),
    ("PERFORMANCE_REVIEW", "Line manager's performance review"),
    ("HR_REVIEW", "HR review"),
    ("MANAGEMENT_APPROVAL", "Management approval"),
    ("APPROVED", "Approved, not effective yet"),
    ("EFFECTIVE", "Effective (pay record written)"),
    ("REJECTED", "Rejected"),
    ("WITHDRAWN", "Withdrawn by the requester"),
]
CANCELLED = ("CANCELLED", "Approved, then cancelled before its start date")
STATUSES = [
    ("REQUESTED", "Requested, waits for the management approval"),
    ("APPROVED", "Approved: the change is cancelled"),
    ("REJECTED", "Rejected: the change stays approved"),
    ("LAPSED", "Not decided before the change took effect"),
]
DECIDED = ["APPROVED", "REJECTED"]
# the edges and end states of 1002 (frozen copy)
EDGES = (
    ">DRAFT",
    "DRAFT>PERFORMANCE_REVIEW",
    "DRAFT>WITHDRAWN",
    "PERFORMANCE_REVIEW>HR_REVIEW",
    "HR_REVIEW>MANAGEMENT_APPROVAL",
    "MANAGEMENT_APPROVAL>APPROVED",
    "APPROVED>EFFECTIVE",
    "PERFORMANCE_REVIEW>REJECTED",
    "HR_REVIEW>REJECTED",
    "MANAGEMENT_APPROVAL>REJECTED",
)
TERMINAL = ("EFFECTIVE", "REJECTED", "WITHDRAWN")
NEW_EDGE = "APPROVED>CANCELLED"
CANCELLATION_EDGES = (">REQUESTED", "REQUESTED>APPROVED", "REQUESTED>REJECTED", "REQUESTED>LAPSED")
IMMUTABLE = ("id", "request_id", "reason", "requested_by_id", "created_by_id")
STAMPED = ("decided_by_id", "decided_at", "decision_note")


def _args(*values: str) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _trigger(name: str, when: str, call: str, table: str = TABLE) -> str:
    return f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};"


def _request_states(edges: tuple[str, ...], terminal: tuple[str, ...]) -> str:
    """The two triggers of 1002 that know the states of a pay change request."""
    return "\n".join(
        (
            f"DROP TRIGGER trg_{REQUEST}_a_terminal ON public.{REQUEST};",
            f"DROP TRIGGER trg_{REQUEST}_c_lifecycle ON public.{REQUEST};",
            _trigger(
                f"trg_{REQUEST}_a_terminal",
                "BEFORE UPDATE",
                f"platform_reject_terminal_update({_args('stage', *terminal)})",
                REQUEST,
            ),
            _trigger(
                f"trg_{REQUEST}_c_lifecycle",
                "BEFORE INSERT OR UPDATE",
                f"phase03_state_guard({_args('stage', *edges)})",
                REQUEST,
            ),
        )
    )


TRIGGERS_SQL = "\n".join(
    (
        _trigger(f"trg_{TABLE}_touch", "BEFORE UPDATE", "platform_touch_row()"),
        _trigger(f"trg_{TABLE}_no_delete", "BEFORE DELETE", "platform_reject_mutation()"),
        _trigger(
            f"trg_{TABLE}_a_terminal",
            "BEFORE UPDATE",
            f"platform_reject_terminal_update({_args('status', *DECIDED, 'LAPSED')})",
        ),
        _trigger(
            f"trg_{TABLE}_b_immutable", "BEFORE UPDATE", f"platform_immutable_columns({_args(*IMMUTABLE)})"
        ),
        _trigger(
            f"trg_{TABLE}_c_lifecycle",
            "BEFORE INSERT OR UPDATE",
            f"phase03_state_guard({_args('status', *CANCELLATION_EDGES)})",
        ),
        _trigger(
            f"trg_{TABLE}_d_stamped",
            "BEFORE UPDATE",
            f"phase10_stamped_columns({_args('status', ','.join(DECIDED), *STAMPED)})",
        ),
        _trigger(
            f"trg_{TABLE}_e_clock",
            "BEFORE INSERT",
            f"phase10_insert_clock({_args('created_at', 'updated_at')})",
        ),
        _trigger(
            f"trg_{TABLE}_e_decided",
            "BEFORE UPDATE",
            f"phase10_entry_clock({_args('status', ','.join(DECIDED), 'decided_at')})",
        ),
    )
)
FUNCTIONS_SQL = """
-- messages never contain a value, a text or a person
CREATE FUNCTION phase10_pay_cancellation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    q record;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    SELECT r.stage, r.effective_from, r.requested_by_id, r.created_by_id, m.user_id AS subject INTO q
      FROM public.hr_pay_change_request r JOIN public.workforce_member m ON m.id = r.member_id
     WHERE r.id = NEW.request_id FOR UPDATE OF r;
    IF NEW.status = 'LAPSED' THEN
        IF q.stage IS DISTINCT FROM 'EFFECTIVE' THEN
            RAISE EXCEPTION 'ck_hr_pay_change_cancellation_lapsed: a cancellation lapses only when the change takes effect'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- the clock after the wait for the row, not the one of the statement
    IF q.stage IS DISTINCT FROM 'APPROVED'
       OR q.effective_from <= (clock_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_hr_pay_change_cancellation_before_start: PAY_CANCEL_TOO_LATE, only an approved change before its start date is cancelled'
            USING ERRCODE = 'check_violation';
    END IF;
    IF q.subject = (CASE TG_OP WHEN 'INSERT' THEN NEW.requested_by_id ELSE NEW.decided_by_id END) THEN
        RAISE EXCEPTION 'ck_hr_pay_change_cancellation_not_subject: OWN_RECORD, nobody cancels his own pay change'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
        RETURN NEW;
    END IF;
    IF NEW.decided_by_id = q.requested_by_id OR NEW.decided_by_id IS NOT DISTINCT FROM q.created_by_id THEN
        RAISE EXCEPTION 'ck_hr_pay_change_cancellation_not_requester: SELF_APPROVAL_FORBIDDEN, who asked for the change does not decide its cancellation'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.decided_by_id IN (SELECT public.phase10_holders_of('hr.payroll_management.deputise'))
       AND NEW.decided_by_id NOT IN (SELECT public.phase10_holders_of('hr.payroll_management.decide'))
       AND NOT EXISTS (SELECT 1 FROM public.phase10_holders_of('hr.payroll_management.decide') h WHERE h = q.subject) THEN
        RAISE EXCEPTION 'ck_hr_pay_change_cancellation_deputy: a deputy decides only about the person he stands in for'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_cancellation_guard BEFORE INSERT OR UPDATE ON public.hr_pay_change_cancellation
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_cancellation_guard();

CREATE FUNCTION phase10_pay_cancellation_apply() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.hr_pay_change_request SET stage = 'CANCELLED', updated_by_id = NEW.decided_by_id
     WHERE id = NEW.request_id;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_cancellation_apply AFTER UPDATE ON public.hr_pay_change_cancellation
    FOR EACH ROW WHEN (NEW.status = 'APPROVED' AND OLD.status <> 'APPROVED')
    EXECUTE FUNCTION phase10_pay_cancellation_apply();

CREATE FUNCTION phase10_pay_request_cancelled() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.hr_pay_change_cancellation
                    WHERE request_id = NEW.id AND status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_hr_pay_change_request_cancelled_by_row: a change is CANCELLED only through its approved cancellation'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_request_cancelled BEFORE UPDATE ON public.hr_pay_change_request
    FOR EACH ROW WHEN (NEW.stage = 'CANCELLED' AND OLD.stage <> 'CANCELLED')
    EXECUTE FUNCTION phase10_pay_request_cancelled();

CREATE FUNCTION phase10_pay_cancellation_lapse() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.hr_pay_change_cancellation SET status = 'LAPSED', updated_by_id = NEW.updated_by_id
     WHERE request_id = NEW.id AND status = 'REQUESTED';
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_request_lapse AFTER UPDATE ON public.hr_pay_change_request
    FOR EACH ROW WHEN (NEW.stage = 'EFFECTIVE' AND OLD.stage <> 'EFFECTIVE')
    EXECUTE FUNCTION phase10_pay_cancellation_lapse();
"""
# the triggers of the new table go with it
REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_hr_pay_change_request_lapse ON public.hr_pay_change_request;
DROP FUNCTION IF EXISTS phase10_pay_cancellation_lapse();
DROP TRIGGER IF EXISTS trg_hr_pay_change_request_cancelled ON public.hr_pay_change_request;
DROP FUNCTION IF EXISTS phase10_pay_request_cancelled();
DROP TRIGGER IF EXISTS trg_hr_pay_change_cancellation_apply ON public.hr_pay_change_cancellation;
DROP FUNCTION IF EXISTS phase10_pay_cancellation_apply();
DROP TRIGGER IF EXISTS trg_hr_pay_change_cancellation_guard ON public.hr_pay_change_cancellation;
DROP FUNCTION IF EXISTS phase10_pay_cancellation_guard();
"""


def name_foreign_keys(apps: Any, schema_editor: Any) -> None:
    """``fk_<table>__<column>``, as 0058: the deferred constraints of this table are created first."""
    for sql in [s for s in schema_editor.deferred_sql if f'"{TABLE}"' in str(s)]:
        schema_editor.execute(sql)
        schema_editor.deferred_sql.remove(sql)
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if contype == "f" and not conname.startswith("fk_"):
                new = G40._conventional("fk", table, list(cols))
                cur.execute(
                    f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(new)}"
                )


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of the reverse."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{TABLE})")  # noqa: S608 - fixed table name
        if cur.fetchone()[0]:
            raise RuntimeError(
                "PHASE10_CANCELLATION_ROLLBACK_REFUSED: cancellations of pay changes exist; without them a cancelled "
                "change would take effect"
            )


def _user(*, null: bool = True) -> Any:
    return models.ForeignKey(
        blank=null,
        db_index=False,
        null=null,
        on_delete=django.db.models.deletion.PROTECT,
        related_name="+",
        to="platform_core.user",
    )


def _stage_check(stages: list[tuple[str, str]]) -> models.CheckConstraint:
    return models.CheckConstraint(
        condition=Q(("stage__in", [s for s, _label in stages])), name=f"ck_{REQUEST}_stage"
    )


def _not_by(author: str) -> models.CheckConstraint:
    return models.CheckConstraint(
        condition=Q(
            ("decided_by__isnull", True),
            (f"{author}_by__isnull", True),
            Q(("decided_by", F(f"{author}_by")), _negated=True),
            _connector="OR",
        ),
        name=f"ck_{TABLE}_decided_by_not_{author}",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1011_phase10_estimated_time"),
    ]

    operations = [
        migrations.CreateModel(
            name="PayChangeCancellation",
            fields=[
                ("created_at", models.DateTimeField(db_default=Now())),
                ("updated_at", models.DateTimeField(db_default=Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("reason", models.TextField()),
                ("status", models.CharField(choices=STATUSES, db_default="REQUESTED", max_length=10)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True, db_default="")),
                ("created_by", _user()),
                ("updated_by", _user()),
                ("requested_by", _user(null=False)),
                ("decided_by", _user()),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.paychangerequest",
                    ),
                ),
            ],
            options={
                "db_table": TABLE,
                "constraints": [
                    models.UniqueConstraint(
                        condition=Q(("status", "REQUESTED")), fields=("request",), name=f"uq_{TABLE}_one_open"
                    ),
                    models.CheckConstraint(
                        condition=Q(GreaterThanOrEqual(Length("reason"), 1)), name=f"ck_{TABLE}_reason"
                    ),
                    models.CheckConstraint(
                        condition=Q(("status__in", [s for s, _label in STATUSES])), name=f"ck_{TABLE}_status"
                    ),
                    models.CheckConstraint(
                        condition=Q(
                            Q(
                                ("status__in", DECIDED),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                            ),
                            Q(
                                Q(("status__in", DECIDED), _negated=True),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name=f"ck_{TABLE}_decided_pair",
                    ),
                    _not_by("requested"),
                    _not_by("created"),
                    models.CheckConstraint(
                        condition=Q(
                            Q(("status__in", DECIDED), _negated=True),
                            GreaterThanOrEqual(Length("decision_note"), 1),
                            _connector="OR",
                        ),
                        name=f"ck_{TABLE}_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=Q(("row_version__gte", 1)), name=f"ck_{TABLE}_row_version_pos"
                    ),
                ],
                "indexes": [
                    models.Index(fields=["request", "status"], name="ix_hrpcan_request"),
                    models.Index(fields=["requested_by"], name="ix_hrpcan_requested_by"),
                    models.Index(fields=["decided_by"], name="ix_hrpcan_decided_by"),
                    models.Index(fields=["created_by"], name="ix_hrpcan_created_by"),
                    models.Index(fields=["updated_by"], name="ix_hrpcan_updated_by"),
                ],
            },
        ),
        migrations.RunPython(name_foreign_keys, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="paychangerequest", name=f"ck_{REQUEST}_stage"),
        migrations.AlterField(
            model_name="paychangerequest",
            name="stage",
            field=models.CharField(choices=[*STAGES, CANCELLED], db_default="DRAFT", max_length=20),
        ),
        migrations.AlterField(
            model_name="paychangedecision",
            name="stage",
            field=models.CharField(choices=[*STAGES, CANCELLED], max_length=20),
        ),
        migrations.AddConstraint(
            model_name="paychangerequest", constraint=_stage_check([*STAGES, CANCELLED])
        ),
        migrations.RunSQL(
            sql=_request_states((*EDGES, NEW_EDGE), (*TERMINAL, CANCELLED[0])),
            reverse_sql=_request_states(EDGES, TERMINAL),
        ),
        migrations.RunSQL(sql=TRIGGERS_SQL, reverse_sql=migrations.RunSQL.noop),
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(migrations.RunPython.noop, refuse_while_used),
    ]
