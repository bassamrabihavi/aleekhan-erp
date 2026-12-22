"""PHASE_10 / 10.2 database guards (reversible). Design: docs/db/PHASE_10_TABLES.md. TEMPORARY NUMBER, see 1001.

Same conventions as 0031 / 0040 / 0047 / 0052: fixed ``search_path``, tables qualified with ``public.``,
immutability -> SQLSTATE 23001 restrict_violation, invariant -> 23514 check_violation, the rule name in the
message. Reused functions: ``platform_touch_row``, ``platform_reject_mutation``,
``platform_reject_terminal_update``, ``platform_immutable_columns``, ``phase03_state_guard``,
``phase05_resource_class_kind``.

1. No DELETE of any PHASE_10 row. Append-only: estimate lines, metrics, metric snapshots and lineage, pay
   records, pay decisions, pay access log, labour rate runs and their inputs.
2. Every column of a mutable table is either immutable from the insert (``IMMUTABLE``), written only by the
   statement that enters a named state (``STAMPED``, ``phase10_stamped_columns``) or bookkeeping. So a proposed
   amount is the decided amount, a decision is never rewritten and an issued quote never changes (INV-10-05).
3. Rates and prices: no overlapping period per card / (material, unit, basis) over APPROVED and SUPERSEDED rows
   (exclusion constraints); at commit a superseded revision is followed without a gap by its successor
   (INV-10-02). The engine therefore ends the old revision first, then approves the new one, in one transaction.
   A revision does not end on a past day from which an estimate line already uses it.
4. Estimate (INV-10-03 / -06, FIN-01): BOM and OPC revisions are approved ones of the style revision; lines only
   while DRAFT, with an existing source, a rate of the right kind and a rate / price valid on ``as_of``; a time
   standard is of the style and OPC revision of the estimate; the step to CALCULATED needs lines for every BOM
   line and operation (exceptions in the design), COMPLETE <=> no problem line, total = sum of the lines.
5. Quote: a margin only on a COMPLETE estimate; issued only on a REVIEWED one and not after its last valid day.
   Every time stamp of every table is the clock of the database, whatever the caller sends.
6. Pay (INV-10-07, discovery 6.4): values are ciphertext of the ``identity.crypto`` format; a stage changes only
   through a decision row of the current stage by a person who is neither the requester nor an earlier decider;
   a pay record needs the APPROVED request of the same member, copies its ciphertext and start date, is not
   written before that date and starts after the member's newest record (so periods never overlap).
7. Labour rates (DEC-021 (c), INV-10-16): a LABOUR revision names a run of the class of its card, any other kind
   names none. A run is of a SKILL class and of a past or present date; each input is the pay record of its member
   in force on ``pay_as_of``; at commit there are ``member_count`` inputs and their minutes add up to the total.
   No formula and no small-group size is fixed here. Pay = full cost to the employer (P10-D9 (a)); the minutes it
   is divided by and P10-D8 are open.
8. Metrics: a snapshot belongs to a PUBLISHED revision and uses its dimensions; lineage names an existing row of a
   table that the revision declares and that is no pay, labour rate run, rate, estimate or quote table (P10-D8);
   it is complete at commit and closed afterwards.
9. No number is NaN or infinite: NaN passes ``>= 0`` in PostgreSQL.

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE10_TABLES = (
    "costing_rate_card",
    "costing_rate_revision",
    "costing_material_price_revision",
    "costing_estimate",
    "costing_estimate_line",
    "costing_quote",
    "costing_quote_revision",
    "hr_skill_assessment",
    "hr_certificate",
    "hr_training_record",
    "hr_pay_change_request",
    "hr_pay_change_decision",
    "hr_pay_record",
    "hr_pay_access_log",
    "hr_labour_rate_run",
    "hr_labour_rate_run_input",
    "analytics_metric",
    "analytics_metric_revision",
    "analytics_metric_snapshot",
    "analytics_metric_lineage",
)
APPEND_ONLY = (
    "costing_estimate_line",
    "hr_pay_change_decision",
    "hr_pay_record",
    "hr_pay_access_log",
    "hr_labour_rate_run",
    "hr_labour_rate_run_input",
    "analytics_metric",
    "analytics_metric_snapshot",
    "analytics_metric_lineage",
)
MUTABLE = tuple(t for t in PHASE10_TABLES if t not in APPEND_ONLY)
BOOKKEEPING = ("created_at", "updated_at", "updated_by_id", "row_version")
_PERIOD = (
    "id",
    "revision_no",
    "amount_rial",
    "effective_from",
    "reason",
    "proposed_by_id",
    "created_by_id",
)
IMMUTABLE = {
    "costing_rate_card": (
        "id",
        "code",
        "kind",
        "rate_unit",
        "resource_class_id",
        "overhead_driver",
        "created_by_id",
    ),
    "costing_rate_revision": (*_PERIOD, "card_id", "labour_rate_run_id"),
    "costing_material_price_revision": (
        *_PERIOD,
        "material_id",
        "uom_id",
        "basis",
        "valid_until",
        "supplier_id",
    ),
    "costing_estimate": (
        "id",
        "estimate_no",
        "style_revision_id",
        "bom_revision_id",
        "opc_revision_id",
        "quantity",
        "as_of",
        "created_by_id",
    ),
    "costing_quote": ("id", "quote_no", "customer_id", "created_by_id"),
    "costing_quote_revision": (
        "id",
        "quote_id",
        "revision_no",
        "estimate_id",
        "unit_price_rial",
        "margin_amount_rial",
        "margin_basis",
        "created_by_id",
    ),
    "hr_skill_assessment": (
        "id",
        "skill_validity_id",
        "level",
        "assessed_on",
        "review_due",
        "proposed_by_id",
        "created_by_id",
    ),
    "hr_certificate": (
        "id",
        "member_id",
        "resource_class_id",
        "title",
        "issued_on",
        "valid_until",
        "document_id",
        "created_by_id",
    ),
    "hr_training_record": ("id", "member_id", "title", "started_on", "created_by_id"),
    "hr_pay_change_request": (
        "id",
        "request_no",
        "member_id",
        "proposed_salary_value_encrypted",
        "proposed_salary_value_key_ref",
        "effective_from",
        "reason",
        "requested_by_id",
        "created_by_id",
    ),
    "analytics_metric_revision": (
        "id",
        "metric_id",
        "revision_no",
        "name_fa",
        "formula_key",
        "formula_text",
        "unit",
        "required_sources",
        "allowed_dimensions",
        "owner_unit",
        "proposed_by_id",
        "created_by_id",
    ),
}
# columns nobody guards beyond their CHECK (a label may be corrected)
FREE = {"costing_rate_card": ("name_fa",)}
# table -> state column
STATE = {
    "costing_rate_revision": "status",
    "costing_material_price_revision": "status",
    "costing_estimate": "status",
    "costing_quote_revision": "status",
    "hr_skill_assessment": "status",
    "hr_certificate": "status",
    "hr_training_record": "result",
    "hr_pay_change_request": "stage",
    "analytics_metric_revision": "status",
}
_DECIDED = ("APPROVED,REJECTED", ("decided_by_id", "decided_at", "decision_note"))
# table -> ((comma list of entered states, columns written by that statement), ...)
STAMPED: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "costing_rate_revision": (_DECIDED, ("SUPERSEDED", ("effective_to",))),
    "costing_material_price_revision": (_DECIDED, ("SUPERSEDED", ("effective_to",))),
    "costing_estimate": (
        ("CALCULATED", ("completeness", "input_hash", "rule_version", "total_amount_rial")),
        ("REVIEWED", ("reviewed_by_id", "reviewed_at", "review_note")),
    ),
    "costing_quote_revision": (
        ("REVIEWED", ("reviewed_by_id", "reviewed_at", "review_note")),
        ("ISSUED", ("valid_until", "issued_by_id", "issued_at", "issue_note")),
        ("EXPIRED,REVISED,WITHDRAWN", ("closed_at", "close_reason")),
    ),
    "hr_skill_assessment": (_DECIDED,),
    "hr_certificate": (("REVOKED", ("revoked_by_id", "revoked_at", "revoke_reason")),),
    "hr_training_record": (("PASSED,NOT_PASSED", ("ended_on", "document_id")),),
    "analytics_metric_revision": (
        _DECIDED,
        ("PUBLISHED", ("published_by_id", "published_at")),
        ("RETIRED", ("retired_by_id", "retired_at")),
    ),
}
TERMINAL = {
    "costing_rate_revision": ("REJECTED", "SUPERSEDED"),
    "costing_material_price_revision": ("REJECTED", "SUPERSEDED"),
    "costing_estimate": ("SUPERSEDED",),
    "costing_quote_revision": ("EXPIRED", "REVISED", "WITHDRAWN"),
    "hr_skill_assessment": ("REJECTED", "SUPERSEDED"),
    "hr_certificate": ("EXPIRED", "REVOKED"),
    "hr_training_record": ("PASSED", "NOT_PASSED"),
    "hr_pay_change_request": ("EFFECTIVE", "REJECTED", "WITHDRAWN"),
    "analytics_metric_revision": ("REJECTED", "RETIRED"),
}
_PROPOSED_EDGES = (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED", "APPROVED>SUPERSEDED")
LIFECYCLES = {
    "costing_rate_revision": _PROPOSED_EDGES,
    "costing_material_price_revision": _PROPOSED_EDGES,
    "costing_estimate": (">DRAFT", "DRAFT>CALCULATED", "CALCULATED>REVIEWED", "REVIEWED>SUPERSEDED"),
    "costing_quote_revision": (
        ">DRAFT",
        "DRAFT>REVIEWED",
        "REVIEWED>ISSUED",
        "ISSUED>EXPIRED",
        "ISSUED>REVISED",
        "ISSUED>WITHDRAWN",
    ),
    "hr_skill_assessment": _PROPOSED_EDGES,
    "hr_certificate": (">VALID", "VALID>EXPIRED", "VALID>REVOKED"),
    "hr_training_record": (
        ">IN_PROGRESS",
        ">PASSED",
        ">NOT_PASSED",
        "IN_PROGRESS>PASSED",
        "IN_PROGRESS>NOT_PASSED",
    ),
    "hr_pay_change_request": (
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
    ),
    "analytics_metric_revision": (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "APPROVED>PUBLISHED",
        "PUBLISHED>RETIRED",
    ),
}

# stamped at INSERT with the database clock, whatever the caller sends
INSERT_CLOCK = {
    "hr_pay_change_decision": ("decided_at",),
    "hr_pay_access_log": ("accessed_at",),
    "hr_labour_rate_run_input": (),
    "analytics_metric_snapshot": ("computed_at",),
    "analytics_metric_lineage": (),
}
NUMERIC = (
    ("costing_rate_revision", "amount_rial"),
    ("costing_material_price_revision", "amount_rial"),
    ("costing_estimate", "quantity"),
    ("costing_estimate", "total_amount_rial"),
    ("costing_estimate_line", "input_qty"),
    ("costing_estimate_line", "amount_rial"),
    ("costing_quote_revision", "unit_price_rial"),
    ("costing_quote_revision", "margin_amount_rial"),
    ("hr_labour_rate_run", "total_minutes"),
    ("hr_labour_rate_run_input", "minutes"),
    ("analytics_metric_snapshot", "value"),
    ("analytics_metric_lineage", "contribution"),
)


def _args(*values: str) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    for t in MUTABLE:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
        add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({_args(*IMMUTABLE[t])})")
    for t, states in TERMINAL.items():
        call = f"platform_reject_terminal_update({_args(STATE[t], *states)})"
        add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", call)
    for t, edges in LIFECYCLES.items():
        call = f"phase03_state_guard({_args(STATE[t], *edges)})"
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", call)
    for t, groups in STAMPED.items():
        for n, (states_entered, cols) in enumerate(groups, 1):
            call = f"phase10_stamped_columns({_args(STATE[t], states_entered, *cols)})"
            add(f"trg_{t}_d_stamped_{n}", t, "BEFORE UPDATE", call)
            for col in (c for c in cols if c.endswith("_at")):
                call = f"phase10_entry_clock({_args(STATE[t], states_entered, col)})"
                add(f"trg_{t}_e_clock_{n}", t, "BEFORE UPDATE", call)
    for t in PHASE10_TABLES:
        clock = INSERT_CLOCK.get(t, ("created_at", "updated_at") if t in MUTABLE else ("created_at",))
        if clock:
            add(f"trg_{t}_e_clock", t, "BEFORE INSERT", f"phase10_insert_clock({_args(*clock)})")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()
FINITE_FWD = "\n".join(
    f"ALTER TABLE public.{t} ADD CONSTRAINT ck_{t}_{c}_finite "
    f"CHECK ({c} NOT IN ('NaN', 'Infinity', '-Infinity'));"
    for t, c in NUMERIC
)
FINITE_REV = "\n".join(
    f"ALTER TABLE public.{t} DROP CONSTRAINT IF EXISTS ck_{t}_{c}_finite;" for t, c in NUMERIC
)

CONSTRAINTS_FWD = r"""
ALTER TABLE public.costing_rate_revision ADD CONSTRAINT ex_costing_rate_revision_period
    EXCLUDE USING gist (card_id WITH =, daterange(effective_from, effective_to, '[)') WITH &&)
    WHERE (status IN ('APPROVED', 'SUPERSEDED'));
ALTER TABLE public.costing_material_price_revision ADD CONSTRAINT ex_costing_material_price_revision_period
    EXCLUDE USING gist (material_id WITH =, uom_id WITH =, basis WITH =,
        daterange(effective_from, effective_to, '[)') WITH &&)
    WHERE (status IN ('APPROVED', 'SUPERSEDED'));
-- identity.crypto format 1: "AKE1" || nonce(12) || ciphertext || tag(16). The plaintext is padded to exactly 32
-- bytes (PHASE_10_TABLES.md, "Pay"): AES-GCM keeps the length, which would show the number of digits of a pay value
ALTER TABLE public.hr_pay_change_request ADD CONSTRAINT ck_hr_pay_change_request_ciphertext
    CHECK (octet_length(proposed_salary_value_encrypted) = 64
           AND substring(proposed_salary_value_encrypted from 1 for 4) = '\x414b4531'::bytea);
ALTER TABLE public.hr_pay_record ADD CONSTRAINT ck_hr_pay_record_ciphertext
    CHECK (octet_length(salary_value_encrypted) = 64
           AND substring(salary_value_encrypted from 1 for 4) = '\x414b4531'::bytea);
"""
CONSTRAINTS_REV = r"""
ALTER TABLE public.hr_pay_record DROP CONSTRAINT IF EXISTS ck_hr_pay_record_ciphertext;
ALTER TABLE public.hr_pay_change_request DROP CONSTRAINT IF EXISTS ck_hr_pay_change_request_ciphertext;
ALTER TABLE public.costing_material_price_revision
    DROP CONSTRAINT IF EXISTS ex_costing_material_price_revision_period;
ALTER TABLE public.costing_rate_revision DROP CONSTRAINT IF EXISTS ex_costing_rate_revision_period;
"""

FUNCTIONS_SQL = r"""
-- TG_ARGV[0] = state column, TG_ARGV[1] = comma list of states, then columns: they change only in the
-- statement that enters one of these states
CREATE FUNCTION phase10_stamped_columns() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    o jsonb := to_jsonb(OLD);
    n jsonb := to_jsonb(NEW);
    col text;
BEGIN
    IF n ->> TG_ARGV[0] IS DISTINCT FROM o ->> TG_ARGV[0]
       AND n ->> TG_ARGV[0] = ANY (string_to_array(TG_ARGV[1], ',')) THEN
        RETURN NEW;
    END IF;
    FOREACH col IN ARRAY TG_ARGV[2:TG_NARGS - 1] LOOP
        IF (n -> col) IS DISTINCT FROM (o -> col) THEN
            RAISE EXCEPTION 'ck_%_stamped: %.% is written only on entering %', TG_TABLE_NAME, TG_TABLE_NAME, col, TG_ARGV[1]
                USING ERRCODE = 'restrict_violation';
        END IF;
    END LOOP;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV = columns set to the clock of the database at INSERT
CREATE FUNCTION phase10_insert_clock() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    col text;
BEGIN
    FOREACH col IN ARRAY TG_ARGV[0:TG_NARGS - 1] LOOP
        NEW := jsonb_populate_record(NEW, jsonb_build_object(col, statement_timestamp()));
    END LOOP;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV[0] = state column, TG_ARGV[1] = comma list of states, TG_ARGV[2] = time column: set to the clock of the
-- database by the statement that enters one of these states
CREATE FUNCTION phase10_entry_clock() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    entered text := to_jsonb(NEW) ->> TG_ARGV[0];
BEGIN
    IF entered IS DISTINCT FROM to_jsonb(OLD) ->> TG_ARGV[0]
       AND entered = ANY (string_to_array(TG_ARGV[1], ',')) THEN
        NEW := jsonb_populate_record(NEW, jsonb_build_object(TG_ARGV[2], statement_timestamp()));
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ rates / prices
CREATE TRIGGER trg_costing_rate_card_labour_class BEFORE INSERT ON public.costing_rate_card
    FOR EACH ROW WHEN (NEW.kind = 'LABOUR') EXECUTE FUNCTION phase05_resource_class_kind('SKILL');
CREATE TRIGGER trg_costing_rate_card_machine_class BEFORE INSERT ON public.costing_rate_card
    FOR EACH ROW WHEN (NEW.kind = 'MACHINE') EXECUTE FUNCTION phase05_resource_class_kind('MACHINE_CLASS');

-- INV-10-16: a labour rate is never typed in by hand
CREATE FUNCTION phase10_rate_run_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    c record;
BEGIN
    SELECT kind, resource_class_id INTO c FROM public.costing_rate_card WHERE id = NEW.card_id;
    IF c.kind = 'LABOUR' AND NOT EXISTS (
        SELECT 1 FROM public.hr_labour_rate_run
         WHERE id = NEW.labour_rate_run_id AND resource_class_id = c.resource_class_id) THEN
        RAISE EXCEPTION 'ck_costing_rate_revision_labour_run: a LABOUR rate names a labour rate run of the class of its card'
            USING ERRCODE = 'check_violation';
    END IF;
    IF c.kind <> 'LABOUR' AND NEW.labour_rate_run_id IS NOT NULL THEN
        RAISE EXCEPTION 'ck_costing_rate_revision_no_run: a % rate names no labour rate run', c.kind
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_rate_revision_run BEFORE INSERT ON public.costing_rate_revision
    FOR EACH ROW EXECUTE FUNCTION phase10_rate_run_guard();

-- deferred: the superseding revision starts on the day the superseded one ends
CREATE FUNCTION phase10_period_successor() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    found_next boolean;
BEGIN
    IF TG_TABLE_NAME = 'costing_rate_revision' THEN
        SELECT EXISTS (
            SELECT 1 FROM public.costing_rate_revision s
              JOIN public.costing_rate_revision o ON o.id = NEW.id
             WHERE s.card_id = o.card_id AND s.effective_from = o.effective_to
               AND s.status IN ('APPROVED', 'SUPERSEDED')) INTO found_next;
    ELSE
        SELECT EXISTS (
            SELECT 1 FROM public.costing_material_price_revision s
              JOIN public.costing_material_price_revision o ON o.id = NEW.id
             WHERE s.material_id = o.material_id AND s.uom_id = o.uom_id AND s.basis = o.basis
               AND s.effective_from = o.effective_to AND s.status IN ('APPROVED', 'SUPERSEDED')) INTO found_next;
    END IF;
    IF NOT found_next THEN
        RAISE EXCEPTION 'ck_%_successor: a revision is superseded only by an approved one that starts on its end date', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_costing_rate_revision_successor AFTER UPDATE ON public.costing_rate_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED') EXECUTE FUNCTION phase10_period_successor();
CREATE CONSTRAINT TRIGGER trg_costing_material_price_revision_successor
    AFTER UPDATE ON public.costing_material_price_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED') EXECUTE FUNCTION phase10_period_successor();

-- a line and a supersession of its revision serialise: the line locks the revision FOR SHARE
CREATE FUNCTION phase10_period_backdated() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.effective_to < (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date AND EXISTS (
        SELECT 1 FROM public.costing_estimate_line l JOIN public.costing_estimate e ON e.id = l.estimate_id
         WHERE (l.rate_revision_id = NEW.id OR l.price_revision_id = NEW.id)
           AND e.as_of >= NEW.effective_to) THEN
        RAISE EXCEPTION 'ck_%_backdated: an estimate already uses the revision on or after this past end date', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_rate_revision_backdated BEFORE UPDATE ON public.costing_rate_revision
    FOR EACH ROW WHEN (NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED') EXECUTE FUNCTION phase10_period_backdated();
CREATE TRIGGER trg_costing_material_price_revision_backdated BEFORE UPDATE ON public.costing_material_price_revision
    FOR EACH ROW WHEN (NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED') EXECUTE FUNCTION phase10_period_backdated();

-- ------------------------------------------------------------------------------------------ estimates
CREATE FUNCTION phase10_estimate_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n_lines bigint;
    n_problems bigint;
    n_missing bigint;
    n_unnamed bigint;
    total numeric;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM public.engineering_bom_revision
                        WHERE id = NEW.bom_revision_id AND style_revision_id = NEW.style_revision_id
                          AND status IN ('APPROVED', 'SUPERSEDED') FOR SHARE)
           OR NOT EXISTS (SELECT 1 FROM public.engineering_opc_revision
                        WHERE id = NEW.opc_revision_id AND style_revision_id = NEW.style_revision_id
                          AND status IN ('APPROVED', 'SUPERSEDED') FOR SHARE) THEN
            RAISE EXCEPTION 'ck_costing_estimate_approved_inputs: an estimate uses approved BOM and OPC revisions of its style revision (FIN-01)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'CALCULATED' AND OLD.status = 'DRAFT' THEN
        SELECT count(*), count(problem), sum(amount_rial) INTO n_lines, n_problems, total
          FROM public.costing_estimate_line WHERE estimate_id = NEW.id;
        IF n_lines = 0 OR (NEW.completeness = 'COMPLETE') <> (n_problems = 0) THEN
            RAISE EXCEPTION 'ck_costing_estimate_completeness: COMPLETE needs lines and no problem line, INCOMPLETE at least one problem line (% lines, % problems)',
                n_lines, n_problems USING ERRCODE = 'check_violation';
        END IF;
        -- every BOM line has its MATERIAL line; of an alternative set at least one
        SELECT count(*) INTO n_missing
          FROM public.engineering_bom_line b
         WHERE b.bom_revision_id = NEW.bom_revision_id AND NOT EXISTS (
               SELECT 1 FROM public.costing_estimate_line l JOIN public.engineering_bom_line c ON c.id = l.source_id
                WHERE l.estimate_id = NEW.id AND l.component = 'MATERIAL' AND l.source_kind = 'BOM_LINE'
                  AND (c.id = b.id OR (b.alternative_set_label <> '' AND c.bom_revision_id = b.bom_revision_id
                                       AND c.alternative_set_label = b.alternative_set_label)));
        IF n_missing > 0 THEN
            RAISE EXCEPTION 'ck_costing_estimate_bom_covered: % BOM lines have no material line (INV-10-06)', n_missing
                USING ERRCODE = 'check_violation';
        END IF;
        -- every operation that is not optional and no waiting time has its labour line (a machine without a person:
        -- labour or machine), of an alternative group at least one; a missing standard is a line without a source,
        -- so such operations can only be counted
        SELECT count(DISTINCT coalesce(nullif(o.alternative_group, ''), o.id::text)) INTO n_missing
          FROM public.engineering_opc_operation o
         WHERE o.opc_revision_id = NEW.opc_revision_id AND NOT o.optional AND o.op_kind <> 'WAIT' AND NOT EXISTS (
               SELECT 1 FROM public.costing_estimate_line l
                 JOIN public.engineering_time_standard s ON s.id = l.source_id
                 JOIN public.engineering_opc_operation c ON c.id = s.opc_operation_id
                WHERE l.estimate_id = NEW.id AND l.source_kind = 'TIME_STANDARD'
                  AND (l.component = 'LABOUR' OR (l.component = 'SETUP_LABOUR' AND c.op_kind = 'SETUP')
                       OR (l.component = 'MACHINE' AND c.op_kind = 'MACHINE' AND c.min_persons = 0))
                  AND (c.id = o.id OR (o.alternative_group <> '' AND c.opc_revision_id = o.opc_revision_id
                                       AND c.alternative_group = o.alternative_group)));
        SELECT count(*) INTO n_unnamed FROM public.costing_estimate_line
         WHERE estimate_id = NEW.id AND source_kind = 'TIME_STANDARD' AND source_id IS NULL;
        IF n_missing > n_unnamed THEN
            RAISE EXCEPTION 'ck_costing_estimate_opc_covered: % operations have no labour line and only % lines say that a time standard is missing (INV-10-06)',
                n_missing, n_unnamed USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.total_amount_rial IS NOT NULL AND NEW.total_amount_rial <> total THEN
            RAISE EXCEPTION 'ck_costing_estimate_total_is_sum: the total is the sum of the lines'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_estimate_guard BEFORE INSERT OR UPDATE ON public.costing_estimate
    FOR EACH ROW EXECUTE FUNCTION phase10_estimate_guard();

CREATE FUNCTION phase10_estimate_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
    r record;
    p record;
    src_material uuid;
    src_no integer;
BEGIN
    SELECT status, as_of, bom_revision_id, opc_revision_id, style_revision_id INTO e
      FROM public.costing_estimate WHERE id = NEW.estimate_id FOR SHARE;
    IF e.status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_costing_estimate_line_draft_only: lines are written only while the estimate is DRAFT (it is %)',
            coalesce(e.status, 'missing') USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.source_id IS NOT NULL AND NEW.source_kind IN ('BOM_LINE', 'TIME_STANDARD') THEN
        IF NEW.source_kind = 'BOM_LINE' THEN
            SELECT l.material_id, v.revision_no INTO src_material, src_no
              FROM public.engineering_bom_line l JOIN public.engineering_bom_revision v ON v.id = l.bom_revision_id
             WHERE l.id = NEW.source_id AND l.bom_revision_id = e.bom_revision_id;
        ELSE
            -- equivalence_scope is not read: a standard of another style is refused until its rule exists
            SELECT s.revision_no INTO src_no
              FROM public.engineering_time_standard s JOIN public.engineering_opc_operation o ON o.id = s.opc_operation_id
             WHERE s.id = NEW.source_id AND s.status IN ('PUBLISHED', 'SUPERSEDED')
               AND s.style_revision_id = e.style_revision_id AND o.opc_revision_id = e.opc_revision_id;
        END IF;
        IF src_no IS DISTINCT FROM NEW.source_revision_no THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_source_exists: the source is a line of the estimate''s BOM revision or a published time standard of its style and OPC revision, with its revision number'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.rate_revision_id IS NOT NULL THEN
        SELECT c.kind, v.status, v.effective_from, v.effective_to INTO r
          FROM public.costing_rate_revision v JOIN public.costing_rate_card c ON c.id = v.card_id
         WHERE v.id = NEW.rate_revision_id FOR SHARE OF v;
        IF (NEW.component IN ('LABOUR', 'SETUP_LABOUR') AND r.kind <> 'LABOUR')
           OR (NEW.component IN ('MACHINE', 'SETUP_MACHINE') AND r.kind <> 'MACHINE')
           OR (NEW.component = 'OVERHEAD' AND r.kind <> 'OVERHEAD') THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_rate_kind: RATE_CLASS_MISMATCH, % is not priced with a % rate (INV-10-01)',
                NEW.component, r.kind USING ERRCODE = 'check_violation';
        END IF;
        IF r.status NOT IN ('APPROVED', 'SUPERSEDED') OR e.as_of < r.effective_from
           OR (r.effective_to IS NOT NULL AND e.as_of >= r.effective_to) THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_rate_valid: the rate is approved and valid on the estimate date'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.price_revision_id IS NOT NULL THEN
        SELECT material_id, status, effective_from, effective_to, valid_until INTO p
          FROM public.costing_material_price_revision WHERE id = NEW.price_revision_id FOR SHARE;
        IF p.status NOT IN ('APPROVED', 'SUPERSEDED') OR e.as_of < p.effective_from
           OR (p.effective_to IS NOT NULL AND e.as_of >= p.effective_to) THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_price_valid: the price is approved and valid on the estimate date'
                USING ERRCODE = 'check_violation';
        END IF;
        IF (NEW.problem IS NOT DISTINCT FROM 'MATERIAL_PRICE_EXPIRED')
           <> (p.valid_until IS NOT NULL AND p.valid_until < e.as_of) THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_price_expired: an expired price gives the problem MATERIAL_PRICE_EXPIRED and no amount (INV-10-06)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.component = 'MATERIAL' AND NEW.source_id IS NOT NULL AND src_material IS DISTINCT FROM p.material_id THEN
            RAISE EXCEPTION 'ck_costing_estimate_line_price_material: the price is of the material of the BOM line'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_estimate_line_guard BEFORE INSERT ON public.costing_estimate_line
    FOR EACH ROW EXECUTE FUNCTION phase10_estimate_line_guard();

-- ------------------------------------------------------------------------------------------ quotes
CREATE FUNCTION phase10_quote_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
BEGIN
    IF TG_OP = 'INSERT' OR (NEW.status = 'ISSUED' AND OLD.status <> 'ISSUED') THEN
        SELECT status, completeness INTO e FROM public.costing_estimate WHERE id = NEW.estimate_id FOR SHARE;
        IF NEW.margin_amount_rial IS NOT NULL AND e.completeness IS DISTINCT FROM 'COMPLETE' THEN
            RAISE EXCEPTION 'ck_costing_quote_revision_margin_estimate: no margin on an INCOMPLETE estimate (INV-10-06)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.status = 'ISSUED' AND e.status IS DISTINCT FROM 'REVIEWED' THEN
            RAISE EXCEPTION 'ck_costing_quote_revision_estimate_reviewed: ESTIMATE_NOT_REVIEWED, a quote is issued on a REVIEWED estimate (it is %)', e.status
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.status = 'ISSUED' AND NEW.valid_until < (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
            RAISE EXCEPTION 'ck_costing_quote_revision_not_expired: QUOTE_EXPIRED, the last valid day is before the issue'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.status = 'EXPIRED' AND OLD.status <> 'EXPIRED'
       AND NEW.valid_until >= (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_costing_quote_revision_expired_after: a quote expires after its last valid day'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_quote_revision_guard BEFORE INSERT OR UPDATE ON public.costing_quote_revision
    FOR EACH ROW EXECUTE FUNCTION phase10_quote_revision_guard();

-- ------------------------------------------------------------------------------------------ certificates
CREATE FUNCTION phase10_certificate_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'EXPIRED' AND OLD.status <> 'EXPIRED'
       AND NEW.valid_until >= (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_hr_certificate_expired_after: a certificate expires after its last valid day'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_certificate_guard BEFORE UPDATE ON public.hr_certificate
    FOR EACH ROW EXECUTE FUNCTION phase10_certificate_guard();

-- ------------------------------------------------------------------------------------------ pay (S4)
-- messages never contain a value, a ciphertext or a person
CREATE FUNCTION phase10_pay_request_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.stage = OLD.stage THEN
        RETURN NEW;
    END IF;
    IF OLD.stage IN ('PERFORMANCE_REVIEW', 'HR_REVIEW', 'MANAGEMENT_APPROVAL') AND NOT EXISTS (
        SELECT 1 FROM public.hr_pay_change_decision
         WHERE request_id = NEW.id AND stage = OLD.stage
           AND decision = CASE NEW.stage WHEN 'REJECTED' THEN 'REJECT' ELSE 'APPROVE' END) THEN
        RAISE EXCEPTION 'ck_hr_pay_change_request_by_decision: a review stage ends only with its decision row'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.stage = 'EFFECTIVE' AND NOT EXISTS (
        SELECT 1 FROM public.hr_pay_record WHERE source_request_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_hr_pay_change_request_effective_by_record: a request is EFFECTIVE only through its pay record'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_request_guard BEFORE UPDATE ON public.hr_pay_change_request
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_request_guard();

-- the request row is locked first, so two concurrent decisions serialise
CREATE FUNCTION phase10_pay_decision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    q record;
BEGIN
    SELECT stage, requested_by_id, created_by_id INTO q
      FROM public.hr_pay_change_request WHERE id = NEW.request_id FOR UPDATE;
    IF q.stage IS DISTINCT FROM NEW.stage THEN
        RAISE EXCEPTION 'ck_hr_pay_change_decision_stage_order: PAY_REQUEST_STAGE_ORDER, the request is at % and not at %', q.stage, NEW.stage
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.decided_by_id = q.requested_by_id OR NEW.decided_by_id IS NOT DISTINCT FROM q.created_by_id THEN
        RAISE EXCEPTION 'ck_hr_pay_change_decision_not_requester: SELF_APPROVAL_FORBIDDEN, the requester never decides'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_decision_guard BEFORE INSERT ON public.hr_pay_change_decision
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_decision_guard();

CREATE FUNCTION phase10_pay_decision_apply() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.hr_pay_change_request
       SET stage = CASE WHEN NEW.decision = 'REJECT' THEN 'REJECTED'
                        WHEN NEW.stage = 'PERFORMANCE_REVIEW' THEN 'HR_REVIEW'
                        WHEN NEW.stage = 'HR_REVIEW' THEN 'MANAGEMENT_APPROVAL'
                        ELSE 'APPROVED' END,
           updated_by_id = NEW.decided_by_id
     WHERE id = NEW.request_id;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_decision_apply AFTER INSERT ON public.hr_pay_change_decision
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_decision_apply();

-- the member row is locked (no write), so two records of one member serialise
CREATE FUNCTION phase10_pay_record_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    q record;
BEGIN
    PERFORM 1 FROM public.workforce_member WHERE id = NEW.member_id FOR NO KEY UPDATE;
    SELECT * INTO q FROM public.hr_pay_change_request WHERE id = NEW.source_request_id FOR UPDATE;
    IF q.stage IS DISTINCT FROM 'APPROVED' OR q.member_id IS DISTINCT FROM NEW.member_id THEN
        RAISE EXCEPTION 'ck_hr_pay_record_approved_request: a pay record needs the APPROVED request of the same member'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.salary_value_encrypted IS DISTINCT FROM q.proposed_salary_value_encrypted
       OR NEW.salary_value_key_ref IS DISTINCT FROM q.proposed_salary_value_key_ref
       OR NEW.effective_from IS DISTINCT FROM q.effective_from THEN
        RAISE EXCEPTION 'ck_hr_pay_record_as_approved: the record carries exactly the approved value and start date'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.effective_from > (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_hr_pay_record_not_early: a pay record is written on its effective date, not before'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.hr_pay_record
                WHERE member_id = NEW.member_id AND effective_from >= NEW.effective_from) THEN
        RAISE EXCEPTION 'ck_hr_pay_record_no_overlap: a record starts after the newest record of the member'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_record_guard BEFORE INSERT ON public.hr_pay_record
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_record_guard();

CREATE FUNCTION phase10_pay_record_apply() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.hr_pay_change_request SET stage = 'EFFECTIVE', updated_by_id = NEW.created_by_id
     WHERE id = NEW.source_request_id;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_record_apply AFTER INSERT ON public.hr_pay_record
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_record_apply();

CREATE FUNCTION phase10_pay_access_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.pay_change_request_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.hr_pay_change_request
         WHERE id = NEW.pay_change_request_id AND member_id = NEW.member_id) THEN
        RAISE EXCEPTION 'ck_hr_pay_access_log_member: the request that was read is of the logged member'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_access_log_guard BEFORE INSERT ON public.hr_pay_access_log
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_access_guard();

-- periods without any value: a record ends on the day the next one starts (half-open, NULL = current)
CREATE VIEW public.hr_pay_record_period_v AS
SELECT id AS pay_record_id, member_id, effective_from,
       lead(effective_from) OVER (PARTITION BY member_id ORDER BY effective_from) AS effective_to
  FROM public.hr_pay_record;

-- ------------------------------------------------------------------------------------------ labour rate runs (S4)
CREATE TRIGGER trg_hr_labour_rate_run_class BEFORE INSERT ON public.hr_labour_rate_run
    FOR EACH ROW EXECUTE FUNCTION phase05_resource_class_kind('SKILL');

CREATE FUNCTION phase10_labour_run_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.pay_as_of > (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_hr_labour_rate_run_not_future: a run uses real pay, not pay of a future date'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_labour_rate_run_guard BEFORE INSERT ON public.hr_labour_rate_run
    FOR EACH ROW EXECUTE FUNCTION phase10_labour_run_guard();

-- the member row is share-locked: a pay record written at the same time waits or is seen
CREATE FUNCTION phase10_labour_run_input_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    SELECT pay_as_of, member_count INTO r FROM public.hr_labour_rate_run WHERE id = NEW.run_id;
    IF NEW.seq > r.member_count THEN
        RAISE EXCEPTION 'ck_hr_labour_rate_run_input_closed: the run declared fewer members'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM 1 FROM public.workforce_member WHERE id = NEW.member_id FOR SHARE;
    IF NEW.pay_record_id IS DISTINCT FROM (
        SELECT id FROM public.hr_pay_record
         WHERE member_id = NEW.member_id AND effective_from <= r.pay_as_of
         ORDER BY effective_from DESC LIMIT 1) THEN
        RAISE EXCEPTION 'ck_hr_labour_rate_run_input_in_force: the input is the pay record of the member in force on the date of the run'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_labour_rate_run_input_guard BEFORE INSERT ON public.hr_labour_rate_run_input
    FOR EACH ROW EXECUTE FUNCTION phase10_labour_run_input_guard();

CREATE FUNCTION phase10_labour_run_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n bigint;
    total numeric;
BEGIN
    SELECT count(*), sum(minutes) INTO n, total FROM public.hr_labour_rate_run_input WHERE run_id = NEW.id;
    IF n <> NEW.member_count OR total IS DISTINCT FROM NEW.total_minutes THEN
        RAISE EXCEPTION 'ck_hr_labour_rate_run_complete: member_count and total_minutes are the count and the sum of the inputs'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_hr_labour_rate_run_complete AFTER INSERT ON public.hr_labour_rate_run
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase10_labour_run_complete();

-- ------------------------------------------------------------------------------------------ metrics
CREATE FUNCTION phase10_metric_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF jsonb_typeof(NEW.required_sources) <> 'array' OR jsonb_typeof(NEW.allowed_dimensions) <> 'array' THEN
        RETURN NEW;  -- refused by ck_analytics_metric_revision_arrays
    END IF;
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.required_sources || NEW.allowed_dimensions) x
                WHERE jsonb_typeof(x) <> 'string' OR btrim(x #>> '{}') = '') THEN
        RAISE EXCEPTION 'ck_analytics_metric_revision_names: sources and dimensions are lists of names'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM jsonb_array_elements_text(NEW.required_sources) x WHERE lower(x) ~ '(hr_(pay|labour_rate)|costing_(rate_revision|estimate|quote))') THEN
        RAISE EXCEPTION 'ck_analytics_metric_revision_no_pay_source: no pay, rate, estimate or quote table is a source of a metric (INV-10-07, P10-D8)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_analytics_metric_revision_guard BEFORE INSERT ON public.analytics_metric_revision
    FOR EACH ROW EXECUTE FUNCTION phase10_metric_revision_guard();

CREATE FUNCTION phase10_metric_snapshot_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v record;
BEGIN
    SELECT status, allowed_dimensions INTO v
      FROM public.analytics_metric_revision WHERE id = NEW.metric_revision_id FOR SHARE;
    IF v.status IS DISTINCT FROM 'PUBLISHED' THEN
        RAISE EXCEPTION 'ck_analytics_metric_snapshot_published: a snapshot belongs to a PUBLISHED revision'
            USING ERRCODE = 'check_violation';
    END IF;
    IF jsonb_typeof(NEW.dimensions) = 'object' AND EXISTS (
        SELECT 1 FROM jsonb_object_keys(NEW.dimensions) k WHERE NOT (v.allowed_dimensions ? k)) THEN
        RAISE EXCEPTION 'ck_analytics_metric_snapshot_dimension_allowed: METRIC_DIMENSION_NOT_ALLOWED'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_analytics_metric_snapshot_guard BEFORE INSERT ON public.analytics_metric_snapshot
    FOR EACH ROW EXECUTE FUNCTION phase10_metric_snapshot_guard();

CREATE FUNCTION phase10_metric_lineage_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    snap record;
    source_table name;
    row_exists boolean;
BEGIN
    IF NEW.source_type ~ '^(hr_(pay|labour_rate)|costing_(rate_revision|estimate|quote))' THEN
        RAISE EXCEPTION 'ck_analytics_metric_lineage_no_pay: no pay, rate, estimate or quote table is a source of a metric (INV-10-07, P10-D8)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- an ordinary table (no index, view or sequence) with a uuid id
    SELECT c.relname INTO source_table
      FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
      JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'id' AND a.atttypid = 'uuid'::regtype
     WHERE n.nspname = 'public' AND c.relname = NEW.source_type AND c.relkind = 'r';
    IF source_table IS NULL THEN
        RAISE EXCEPTION 'ck_analytics_metric_lineage_source_table: % is not a table of the platform', NEW.source_type
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT s.lineage_count, v.required_sources INTO snap
      FROM public.analytics_metric_snapshot s JOIN public.analytics_metric_revision v ON v.id = s.metric_revision_id
     WHERE s.id = NEW.snapshot_id;
    IF NOT (snap.required_sources ? NEW.source_type) THEN
        RAISE EXCEPTION 'ck_analytics_metric_lineage_source_declared: % is no required source of the metric revision', NEW.source_type
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.seq > snap.lineage_count THEN
        RAISE EXCEPTION 'ck_analytics_metric_lineage_closed: the snapshot declared fewer lineage rows'
            USING ERRCODE = 'check_violation';
    END IF;
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM public.%I WHERE id = $1)', source_table) INTO row_exists USING NEW.source_id;
    IF NOT row_exists THEN
        RAISE EXCEPTION 'ck_analytics_metric_lineage_source_row: the source row does not exist in %', source_table
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_analytics_metric_lineage_guard BEFORE INSERT ON public.analytics_metric_lineage
    FOR EACH ROW EXECUTE FUNCTION phase10_metric_lineage_guard();

CREATE FUNCTION phase10_metric_lineage_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF (SELECT count(*) FROM public.analytics_metric_lineage WHERE snapshot_id = NEW.id) <> NEW.lineage_count THEN
        RAISE EXCEPTION 'ck_analytics_metric_snapshot_lineage_complete: the declared lineage rows are written with the snapshot (INV-10-14)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_analytics_metric_snapshot_lineage AFTER INSERT ON public.analytics_metric_snapshot
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase10_metric_lineage_complete();
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_analytics_metric_snapshot_lineage ON public.analytics_metric_snapshot;
DROP FUNCTION IF EXISTS phase10_metric_lineage_complete();
DROP TRIGGER IF EXISTS trg_analytics_metric_lineage_guard ON public.analytics_metric_lineage;
DROP FUNCTION IF EXISTS phase10_metric_lineage_guard();
DROP TRIGGER IF EXISTS trg_analytics_metric_snapshot_guard ON public.analytics_metric_snapshot;
DROP FUNCTION IF EXISTS phase10_metric_snapshot_guard();
DROP TRIGGER IF EXISTS trg_analytics_metric_revision_guard ON public.analytics_metric_revision;
DROP FUNCTION IF EXISTS phase10_metric_revision_guard();
DROP TRIGGER IF EXISTS trg_hr_labour_rate_run_complete ON public.hr_labour_rate_run;
DROP FUNCTION IF EXISTS phase10_labour_run_complete();
DROP TRIGGER IF EXISTS trg_hr_labour_rate_run_input_guard ON public.hr_labour_rate_run_input;
DROP FUNCTION IF EXISTS phase10_labour_run_input_guard();
DROP TRIGGER IF EXISTS trg_hr_labour_rate_run_guard ON public.hr_labour_rate_run;
DROP FUNCTION IF EXISTS phase10_labour_run_guard();
DROP TRIGGER IF EXISTS trg_hr_labour_rate_run_class ON public.hr_labour_rate_run;
DROP VIEW IF EXISTS public.hr_pay_record_period_v;
DROP TRIGGER IF EXISTS trg_hr_pay_access_log_guard ON public.hr_pay_access_log;
DROP FUNCTION IF EXISTS phase10_pay_access_guard();
DROP TRIGGER IF EXISTS trg_hr_pay_record_apply ON public.hr_pay_record;
DROP FUNCTION IF EXISTS phase10_pay_record_apply();
DROP TRIGGER IF EXISTS trg_hr_pay_record_guard ON public.hr_pay_record;
DROP FUNCTION IF EXISTS phase10_pay_record_guard();
DROP TRIGGER IF EXISTS trg_hr_pay_change_decision_apply ON public.hr_pay_change_decision;
DROP FUNCTION IF EXISTS phase10_pay_decision_apply();
DROP TRIGGER IF EXISTS trg_hr_pay_change_decision_guard ON public.hr_pay_change_decision;
DROP FUNCTION IF EXISTS phase10_pay_decision_guard();
DROP TRIGGER IF EXISTS trg_hr_pay_change_request_guard ON public.hr_pay_change_request;
DROP FUNCTION IF EXISTS phase10_pay_request_guard();
DROP TRIGGER IF EXISTS trg_hr_certificate_guard ON public.hr_certificate;
DROP FUNCTION IF EXISTS phase10_certificate_guard();
DROP TRIGGER IF EXISTS trg_costing_quote_revision_guard ON public.costing_quote_revision;
DROP FUNCTION IF EXISTS phase10_quote_revision_guard();
DROP TRIGGER IF EXISTS trg_costing_estimate_line_guard ON public.costing_estimate_line;
DROP FUNCTION IF EXISTS phase10_estimate_line_guard();
DROP TRIGGER IF EXISTS trg_costing_estimate_guard ON public.costing_estimate;
DROP FUNCTION IF EXISTS phase10_estimate_guard();
DROP TRIGGER IF EXISTS trg_costing_material_price_revision_backdated ON public.costing_material_price_revision;
DROP TRIGGER IF EXISTS trg_costing_rate_revision_backdated ON public.costing_rate_revision;
DROP FUNCTION IF EXISTS phase10_period_backdated();
DROP TRIGGER IF EXISTS trg_costing_material_price_revision_successor ON public.costing_material_price_revision;
DROP TRIGGER IF EXISTS trg_costing_rate_revision_successor ON public.costing_rate_revision;
DROP FUNCTION IF EXISTS phase10_period_successor();
DROP TRIGGER IF EXISTS trg_costing_rate_revision_run ON public.costing_rate_revision;
DROP FUNCTION IF EXISTS phase10_rate_run_guard();
DROP TRIGGER IF EXISTS trg_costing_rate_card_machine_class ON public.costing_rate_card;
DROP TRIGGER IF EXISTS trg_costing_rate_card_labour_class ON public.costing_rate_card;
DROP FUNCTION IF EXISTS phase10_entry_clock();
DROP FUNCTION IF EXISTS phase10_insert_clock();
DROP FUNCTION IF EXISTS phase10_stamped_columns();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE10_TABLES)])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = _p04._conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(new)}"
            )
            cur.execute(
                f"COMMENT ON CONSTRAINT {_p04._q(new)} ON public.{_p04._q(table)} "
                f"IS {_p04._lit(_p04.COMMENT_PREFIX + conname)}"
            )


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE10_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1001_phase10_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=CONSTRAINTS_FWD, reverse_sql=CONSTRAINTS_REV),
        migrations.RunSQL(sql=FINITE_FWD, reverse_sql=FINITE_REV),
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
