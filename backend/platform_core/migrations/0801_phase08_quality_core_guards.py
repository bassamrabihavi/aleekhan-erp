"""PHASE_08 / 08.2 (WORK-AHEAD), part b: database guards of the quality core (reversible).
Temporary number, see ``0800_phase08_quality_core``. Design: docs/discovery/PHASE_08_DISCOVERY.md sections 5 / 6.

Defence in depth under the 08.3 engine, same conventions as 0031 / 0040 / 0047 / 0052 (fixed ``search_path``, tables
qualified with ``public.``, immutability / append-only -> SQLSTATE 23001, invariant -> 23514, the rule name always in
the message). Reused: ``platform_touch_row``, ``platform_reject_mutation``, ``platform_reject_terminal_update``,
``platform_immutable_columns`` (0002 / 0008), ``phase03_state_guard`` (0031), ``phase04_child_of_draft`` (0040).

1. Row version / ``updated_at`` on every mutable table; no DELETE, except the rows of a DRAFT revision and the
   defects of an OPEN case. Append-only: evidence, case history, effectiveness checks, permit approvals.
2. Life cycles (section 6). ``phase08_frozen_content``: content changes only in its open state **and not in the same
   statement as a transition**. ``phase08_editors``: everybody who wrote the content (row or child rows) is kept in
   ``content_editors`` by the database, and none of them decides it (REV-1220: grade, defect, sampling plan, standard,
   permit, action plan). A DELETE of a child row carries no person, so the parent is touched first in the same
   transaction. The database knows only the person that a statement names (``created_by`` / ``updated_by``).
   ``phase08_set_on_transition``: who / when / note columns of a step are written by that step only, never rewritten.
3. A product standard belongs to one customer (DEC-019 Q3, employer 2026-12-22 19:55 UTC); a material standard to the
   factory, one per material, the same for all customers (employer, 2026-12-23 04:32 UTC). An optional product type
   narrows it (our proposal): a customer never has APPROVED revisions on the standard for all products and on one per
   product type at the same time, so none is a fallback for another. A criterion names a grade of the same subject and
   a characteristic of the same revision; an APPROVED standard rests on APPROVED grades and an APPROVED sampling plan.
   Windows (effective_from, effective_to) of one standard never overlap; a successor with a later start leaves the
   revision before it in force until then. Ranges of one sampling table never overlap within a class, and a row for
   every class never overlaps a row for one class (REV-1224). The four decided product grades are never retired, any
   other grade not while an APPROVED standard that is not over uses it (REV-1241).
4. NCR (6.6, P08-INV-10 / -11 / -26; guards proposed as N8-6): containment by an ACTIVE hold of the same lot or a
   reason; plan approval needs a PLANNED action and an approver who is not author, planner or owner; the way back only
   when an action failed or was cancelled after approval; VERIFIED only when every action is EFFECTIVE, CANCELLED or
   answered by an EFFECTIVE one, at least one is EFFECTIVE, with evidence; CLOSED only with closure evidence and
   without a linked ACTIVE hold. Nobody who worked on the case or did an action of it checks, verifies or closes
   (REV-1281). The history row is written by the database.
5. CAPA (6.7): planned only while the case is INVESTIGATED; an answer names a NOT_EFFECTIVE action of the same case;
   DONE needs evidence; a result needs a check by somebody who neither owned nor did the action.
6. Permit (6.8, section 4.2a): both grades APPROVED product grades, the accepted one lower than the required one;
   APPROVED needs an approval by nobody who wrote or submitted it, an open window, a standard revision that is APPROVED
   for the customer of the serial's order, for all products or the product type of the serial, whose period overlaps
   the window (REV-1240), and a package of the serial (REV-1222). "Used up" is derived from the release records that
   name the permit, never stored (REV-1208 / -1209); they and the use ledger wait for PHASE_07 and PHASE_09.
7. Evidence, source and consent files are CLEAN document revisions (P08-INV-13).

Lock order: these triggers share-lock the case (or permit / report) from a child row. A command that also changes the
case must lock the case row first (08.3). They rely on READ COMMITTED, the project default.

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE08_TABLES = (
    "quality_grade",
    "quality_defect",
    "quality_sample_plan",
    "quality_sample_plan_revision",
    "quality_sample_plan_rule",
    "quality_spec",
    "quality_spec_revision",
    "quality_spec_characteristic",
    "quality_spec_grade_criterion",
    "quality_ncr",
    "quality_ncr_defect",
    "quality_ncr_transition",
    "quality_ncr_evidence",
    "quality_capa_action",
    "quality_capa_check",
    "quality_defect_report",
    "quality_defect_report_evidence",
    "quality_deviation_permit",
    "quality_deviation_permit_approval",
)
APPEND_ONLY = (
    "quality_ncr_transition",
    "quality_ncr_evidence",
    "quality_capa_check",
    "quality_defect_report_evidence",
    "quality_deviation_permit_approval",
)
# child -> (parent revision, FK column): inserted, changed and deleted only while the revision is DRAFT
# table -> (state column, open state, column of the person who decides the content; "" = ruled elsewhere)
EDITORS = {
    "quality_grade": ("status", "PROPOSED", "approved_by_id"),
    "quality_defect": ("status", "PROPOSED", "approved_by_id"),
    "quality_sample_plan_revision": ("status", "DRAFT", "decided_by_id"),
    "quality_spec_revision": ("status", "DRAFT", "decided_by_id"),
    "quality_ncr": ("state", "OPEN", ""),
    "quality_capa_action": ("state", "PLANNED", "approved_by_id"),
    "quality_deviation_permit": ("state", "DRAFT", ""),
}
DRAFT_CHILDREN = {
    "quality_sample_plan_rule": ("quality_sample_plan_revision", "sample_plan_revision_id"),
    "quality_spec_characteristic": ("quality_spec_revision", "spec_revision_id"),
    "quality_spec_grade_criterion": ("quality_spec_revision", "spec_revision_id"),
}
LINK_ROWS = ("quality_ncr_defect",)  # added / removed while the case is OPEN, never edited
NO_DELETE = tuple(t for t in PHASE08_TABLES if t not in (*APPEND_ONLY, *DRAFT_CHILDREN, *LINK_ROWS))
TOUCH = (*NO_DELETE, *DRAFT_CHILDREN)
_CATALOGUE_EDGES = (">PROPOSED", "PROPOSED>APPROVED", "APPROVED>RETIRED")
_REVISION_EDGES = (
    ">DRAFT",
    "DRAFT>IN_REVIEW",
    "IN_REVIEW>APPROVED",
    "IN_REVIEW>REJECTED",
    "APPROVED>SUPERSEDED",
    "APPROVED>RETIRED",
)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("quality_grade", "status"): _CATALOGUE_EDGES,
    ("quality_defect", "status"): _CATALOGUE_EDGES,
    ("quality_sample_plan_revision", "status"): _REVISION_EDGES,
    ("quality_spec_revision", "status"): _REVISION_EDGES,
    ("quality_ncr", "state"): (
        ">OPEN",
        "OPEN>CONTAINED",
        "CONTAINED>INVESTIGATED",
        "INVESTIGATED>ACTION_APPROVED",
        "ACTION_APPROVED>INVESTIGATED",
        "ACTION_APPROVED>VERIFIED",
        "VERIFIED>CLOSED",
    ),
    ("quality_capa_action", "state"): (
        ">PLANNED",
        "PLANNED>APPROVED",
        "PLANNED>CANCELLED",
        "APPROVED>DONE",
        "APPROVED>CANCELLED",
        "DONE>EFFECTIVE",
        "DONE>NOT_EFFECTIVE",
    ),
    ("quality_defect_report", "status"): (">REPORTED", "REPORTED>LINKED_TO_NCR", "REPORTED>DISMISSED"),
    # "used up" is no state: it is derived (REV-1208)
    ("quality_deviation_permit", "state"): (
        ">DRAFT",
        "DRAFT>SUBMITTED",
        "SUBMITTED>APPROVED",
        "SUBMITTED>REJECTED",
        "APPROVED>EXPIRED",
        "APPROVED>REVOKED",
    ),
}
TERMINAL = {
    "quality_grade": ("status", "RETIRED"),
    "quality_defect": ("status", "RETIRED"),
    "quality_sample_plan_revision": ("status", "REJECTED", "SUPERSEDED", "RETIRED"),
    "quality_spec_revision": ("status", "REJECTED", "SUPERSEDED", "RETIRED"),
    "quality_ncr": ("state", "CLOSED"),
    "quality_capa_action": ("state", "EFFECTIVE", "NOT_EFFECTIVE", "CANCELLED"),
    "quality_defect_report": ("status", "LINKED_TO_NCR", "DISMISSED"),
    "quality_deviation_permit": ("state", "REJECTED", "EXPIRED", "REVOKED"),
}
IMMUTABLE = {
    "quality_grade": ("id", "applies_to", "created_by_id"),
    "quality_defect": ("id", "created_by_id"),
    "quality_sample_plan": ("id", "code", "created_by_id"),
    "quality_sample_plan_revision": ("id", "sample_plan_id", "revision_no", "created_by_id"),
    "quality_sample_plan_rule": ("id", "sample_plan_revision_id", "created_by_id"),
    "quality_spec": (
        "id",
        "code",
        "subject",
        "customer_id",
        "product_class_id",
        "material_id",
        "created_by_id",
    ),
    "quality_spec_revision": ("id", "spec_id", "revision_no", "created_by_id"),
    "quality_spec_characteristic": ("id", "spec_revision_id", "created_by_id"),
    "quality_spec_grade_criterion": ("id", "spec_revision_id", "created_by_id"),
    "quality_ncr": (
        "id",
        "ncr_no",
        "subject_kind",
        "material_lot_id",
        "serial_id",
        "required_grade_text",
        "created_by_id",
    ),
    "quality_ncr_defect": ("id", "ncr_id", "defect_id", "created_by_id", "created_at"),
    "quality_capa_action": ("id", "ncr_id", "action_no", "supersedes_id", "created_by_id"),
    "quality_defect_report": ("id", "serial_id", "description_fa", "created_by_id"),
    "quality_deviation_permit": ("id", "permit_no", "kind", "serial_id", "created_by_id"),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
_REV_STEPS = {
    "submitted_by_id": "IN_REVIEW",
    "submitted_at": "IN_REVIEW",
    "decided_by_id": "APPROVED,REJECTED",
    "decided_at": "APPROVED,REJECTED",
    "decision_reason": "APPROVED,REJECTED",
}
# table -> (state column, open state, {column of a step: target states that may write it})
STEPS: dict[str, tuple[str, str, dict[str, str]]] = {
    "quality_grade": ("status", "PROPOSED", {"approved_by_id": "APPROVED", "approved_at": "APPROVED"}),
    "quality_defect": ("status", "PROPOSED", {"approved_by_id": "APPROVED", "approved_at": "APPROVED"}),
    "quality_sample_plan_revision": ("status", "DRAFT", _REV_STEPS),
    "quality_spec_revision": ("status", "DRAFT", {**_REV_STEPS, "effective_from": "APPROVED"}),
    "quality_ncr": (
        "state",
        "OPEN",
        {
            "containment_note": "CONTAINED",
            "quality_hold_id": "CONTAINED",
            "no_hold_reason": "CONTAINED",
            "contained_by_id": "CONTAINED",
            "contained_at": "CONTAINED",
            "root_cause_fa": "INVESTIGATED",
            "investigated_by_id": "INVESTIGATED",
            "investigated_at": "INVESTIGATED",
            "action_plan_approved_by_id": "ACTION_APPROVED,INVESTIGATED",  # cleared on the way back
            "action_plan_approved_at": "ACTION_APPROVED,INVESTIGATED",
            "verified_by_id": "VERIFIED",
            "verified_at": "VERIFIED",
            "verification_note": "VERIFIED",
            "closed_by_id": "CLOSED",
            "closed_at": "CLOSED",
            "closure_note": "CLOSED",
        },
    ),
    "quality_capa_action": (
        "state",
        "PLANNED",
        {
            "approved_by_id": "APPROVED",
            "approved_at": "APPROVED",
            "completed_by_id": "DONE",
            "completed_at": "DONE",
            "completion_note": "DONE",
            "cancelled_by_id": "CANCELLED",
            "cancelled_at": "CANCELLED",
            "cancel_reason": "CANCELLED",
        },
    ),
    "quality_deviation_permit": (
        "state",
        "DRAFT",
        {
            "submitted_by_id": "SUBMITTED",
            "submitted_at": "SUBMITTED",
            "approved_at": "APPROVED",
            "rejected_by_id": "REJECTED",
            "rejected_at": "REJECTED",
            "reject_reason": "REJECTED",
            "revoked_by_id": "REVOKED",
            "revoked_at": "REVOKED",
            "revoke_reason": "REVOKED",
        },
    ),
}
# window of a standard: ruled by phase08_spec_revision_guard, not by the frozen content
FREE = {"quality_spec_revision": ("effective_to", "planned_effective_to")}
# table -> document columns that must name a CLEAN revision
CLEAN_FILES = {
    "quality_spec_revision": "source_document_revision_id",
    "quality_ncr_evidence": "document_revision_id",
    "quality_defect_report_evidence": "document_revision_id",
    "quality_deviation_permit": "customer_consent_document_revision_id",
}


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    def args(*values: str) -> str:
        return ", ".join(f"'{v}'" for v in values)

    for t in TOUCH:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
    for t in NO_DELETE:
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    for t, (col, *states) in TERMINAL.items():
        add(
            f"trg_{t}_a_terminal",
            t,
            "BEFORE UPDATE",
            f"platform_reject_terminal_update({args(col, *states)})",
        )
    for t, cols in IMMUTABLE.items():
        add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({args(*cols)})")
    for (t, col), edges in LIFECYCLES.items():
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args(col, *edges)})")
    for t, (col, open_state, steps) in STEPS.items():
        frozen = args(col, open_state, col, *steps, *FREE.get(t, ()), *_VOL)
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", f"phase08_frozen_content({frozen})")
        pairs = args(col, *(v for item in steps.items() for v in item))
        add(f"trg_{t}_d_step_columns", t, "BEFORE UPDATE", f"phase08_set_on_transition({pairs})")
    for t, (col, open_state, decider) in EDITORS.items():
        call = f"phase08_editors({args(col, open_state, decider)})"
        add(f"trg_{t}_g_editors", t, "BEFORE INSERT OR UPDATE", call)
    for t, (parent, fk) in DRAFT_CHILDREN.items():
        # before e_draft_only: it takes the stronger lock of the parent row first
        call = f"phase08_child_editor({args(parent, fk, 'status', 'DRAFT')})"
        add(f"trg_{t}_d_editor", t, "BEFORE INSERT OR UPDATE OR DELETE", call)
        add(
            f"trg_{t}_e_draft_only",
            t,
            "BEFORE INSERT OR UPDATE OR DELETE",
            f"phase04_child_of_draft({args(parent, fk)})",
        )
    for t, col in CLEAN_FILES.items():
        add(f"trg_{t}_f_clean_file", t, "BEFORE INSERT OR UPDATE", f"phase08_clean_file({args(col)})")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ generic
-- TG_ARGV[0] = state column, [1] = the open state, [2..] = columns ruled elsewhere: every other column changes only
-- while the row is and stays in the open state (never together with a transition).
CREATE FUNCTION phase08_frozen_content() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    other_cols text[] := TG_ARGV[2:TG_NARGS - 1];
    o text := to_jsonb(OLD) ->> TG_ARGV[0];
    n text := to_jsonb(NEW) ->> TG_ARGV[0];
BEGIN
    IF o = TG_ARGV[1] AND n = o THEN
        RETURN NEW;
    END IF;
    IF (to_jsonb(NEW) - other_cols) IS DISTINCT FROM (to_jsonb(OLD) - other_cols) THEN
        RAISE EXCEPTION 'ck_%_frozen: the content changes only while the row is % and not together with a transition (it is %, becomes %)',
            TG_TABLE_NAME, TG_ARGV[1], o, n USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV[0] = state column, then pairs (column, comma list of target states): the column changes only in a
-- transition into one of these states.
CREATE FUNCTION phase08_set_on_transition() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    o jsonb := to_jsonb(OLD);
    n jsonb := to_jsonb(NEW);
    moved boolean := (o ->> TG_ARGV[0]) IS DISTINCT FROM (n ->> TG_ARGV[0]);
    i int := 1;
BEGIN
    WHILE i < TG_NARGS LOOP
        IF (n -> TG_ARGV[i]) IS DISTINCT FROM (o -> TG_ARGV[i])
           AND NOT (moved AND (n ->> TG_ARGV[0]) = ANY (string_to_array(TG_ARGV[i + 1], ','))) THEN
            RAISE EXCEPTION 'ck_%_step_columns: %.% is written only by the step to %', TG_TABLE_NAME, TG_TABLE_NAME,
                TG_ARGV[i], TG_ARGV[i + 1] USING ERRCODE = 'restrict_violation';
        END IF;
        i := i + 2;
    END LOOP;
    RETURN NEW;
END;
$fn$;

-- REV-1220. TG_ARGV[0] = state column, [1] = the open state, [2] = column of the decider ('' = ruled elsewhere).
-- Every write of a row that is and stays open counts as an edit by its updated_by.
CREATE FUNCTION phase08_editors() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    decider uuid;
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.content_editors := array_remove(ARRAY[NEW.created_by_id], NULL);
        RETURN NEW;
    END IF;
    IF NEW.content_editors IS DISTINCT FROM OLD.content_editors THEN
        RAISE EXCEPTION 'ck_%_editors_database_only: the editors of a row are recorded by the database', TG_TABLE_NAME
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF to_jsonb(OLD) ->> TG_ARGV[0] = TG_ARGV[1] AND to_jsonb(NEW) ->> TG_ARGV[0] = TG_ARGV[1] THEN
        IF NEW.updated_by_id IS NULL THEN
            RAISE EXCEPTION 'ck_%_editor_named: an edit names its person (updated_by)', TG_TABLE_NAME
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.updated_by_id <> ALL (OLD.content_editors) THEN
            NEW.content_editors := OLD.content_editors || NEW.updated_by_id;
        END IF;
    ELSIF TG_ARGV[2] <> '' THEN
        decider := (to_jsonb(NEW) ->> TG_ARGV[2])::uuid;
        IF decider IS DISTINCT FROM (to_jsonb(OLD) ->> TG_ARGV[2])::uuid AND decider = ANY (OLD.content_editors)
           AND decider <> OLD.created_by_id THEN  -- the author has his own CHECK
            RAISE EXCEPTION 'ck_%_decided_by_editor: who edited the content does not decide it', TG_TABLE_NAME
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;

-- REV-1220, rows below an open row. TG_ARGV = parent table, FK column, state column of the parent, its open state.
CREATE FUNCTION phase08_child_editor() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r jsonb := CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
    pid uuid := (r ->> TG_ARGV[1])::uuid;
    who uuid := (r ->> CASE WHEN TG_OP = 'UPDATE' THEN 'updated_by_id' ELSE 'created_by_id' END)::uuid;
    is_open boolean;
    touched timestamptz;
    editors uuid[];
BEGIN
    EXECUTE format('SELECT %I = $2, updated_at, content_editors FROM public.%I WHERE id = $1 FOR NO KEY UPDATE', TG_ARGV[2], TG_ARGV[0])
        INTO is_open, touched, editors USING pid, TG_ARGV[3];
    IF is_open IS TRUE AND TG_OP = 'DELETE' THEN
        IF touched < transaction_timestamp() THEN
            RAISE EXCEPTION 'ck_%_delete_names_editor: a row is removed after its % was written in the same transaction (updated_by = who removes)',
                TG_TABLE_NAME, TG_ARGV[0] USING ERRCODE = 'check_violation';
        END IF;
    ELSIF is_open IS TRUE THEN
        IF who IS NULL THEN
            RAISE EXCEPTION 'ck_%_editor_named: a row names the person who writes it', TG_TABLE_NAME
                USING ERRCODE = 'check_violation';
        END IF;
        IF who <> ALL (editors) THEN
            EXECUTE format('UPDATE public.%I SET updated_by_id = $2 WHERE id = $1', TG_ARGV[0]) USING pid, who;
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$fn$;

-- P08-INV-13: a referenced file passed the scan (SEC-03, DEC-053)
CREATE FUNCTION phase08_clean_file() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    ref uuid := (to_jsonb(NEW) ->> TG_ARGV[0])::uuid;
BEGIN
    IF ref IS NOT NULL AND (TG_OP = 'INSERT' OR (to_jsonb(OLD) ->> TG_ARGV[0]) IS DISTINCT FROM ref::text)
       AND NOT EXISTS (SELECT 1 FROM public.platform_document_revision WHERE id = ref AND scan_status = 'CLEAN') THEN
        RAISE EXCEPTION 'ck_%_clean_file: FILE_NOT_RELEASED, % names a file that is not CLEAN', TG_TABLE_NAME, TG_ARGV[0]
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ standards
-- one rule per quantity and defect class. A row for every class (NULL) covers all three, so it never overlaps a row
-- for one class either (REV-1224)
ALTER TABLE public.quality_sample_plan_rule ADD CONSTRAINT ex_quality_sample_plan_rule_range
    EXCLUDE USING gist (sample_plan_revision_id WITH =,
                        (CASE severity WHEN 'CRITICAL' THEN int4range(1, 2) WHEN 'MAJOR' THEN int4range(2, 3)
                                       WHEN 'MINOR' THEN int4range(3, 4) ELSE int4range(1, 4) END) WITH &&,
                        int8range(quantity_from, quantity_to, '[]') WITH &&);

-- at every moment at most one revision of a standard is (or was) in force; an empty window was never in force
ALTER TABLE public.quality_spec_revision ADD CONSTRAINT ex_quality_spec_revision_in_force
    EXCLUDE USING gist (spec_id WITH =, tstzrange(effective_from, effective_to) WITH &&)
    WHERE (effective_from IS NOT NULL);

-- REV-1241. The UPDATE holds the row lock of the grade, an approval of a standard share-locks its grades: whoever comes
-- second sees the other.
CREATE FUNCTION phase08_grade_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF OLD.applies_to = 'PRODUCT' AND OLD.code IN ('A+', 'A', 'B', 'C') THEN
        RAISE EXCEPTION 'ck_quality_grade_decided_not_retired: a decided product grade is not retired (DEC-019 Q2; needs a new decision of the employer)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_spec_grade_criterion c JOIN public.quality_spec_revision r ON r.id = c.spec_revision_id
                WHERE c.grade_id = NEW.id AND r.status = 'APPROVED'
                  AND (r.effective_to IS NULL OR r.effective_to > statement_timestamp())) THEN
        RAISE EXCEPTION 'ck_quality_grade_not_in_use: an approved standard uses this grade' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_grade_guard BEFORE UPDATE ON public.quality_grade
    FOR EACH ROW WHEN (NEW.status = 'RETIRED' AND OLD.status = 'APPROVED') EXECUTE FUNCTION phase08_grade_guard();

CREATE FUNCTION phase08_spec_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.product_class_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.identity_product_class WHERE id = NEW.product_class_id AND level_key = 'product_type') THEN
        RAISE EXCEPTION 'ck_quality_spec_product_type: a customer standard is narrowed by a product type only (proposal)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_spec_guard BEFORE INSERT ON public.quality_spec
    FOR EACH ROW EXECUTE FUNCTION phase08_spec_guard();

CREATE FUNCTION phase08_criterion_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
          JOIN public.quality_grade g ON g.applies_to = s.subject
         WHERE r.id = NEW.spec_revision_id AND g.id = NEW.grade_id) THEN
        RAISE EXCEPTION 'ck_quality_spec_grade_criterion_grade_subject: the grade belongs to the subject of the standard'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.characteristic_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_spec_characteristic
         WHERE id = NEW.characteristic_id AND spec_revision_id = NEW.spec_revision_id) THEN
        RAISE EXCEPTION 'ck_quality_spec_grade_criterion_characteristic: the characteristic belongs to the same revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_spec_grade_criterion_guard BEFORE INSERT OR UPDATE ON public.quality_spec_grade_criterion
    FOR EACH ROW EXECUTE FUNCTION phase08_criterion_guard();

CREATE FUNCTION phase08_spec_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
BEGIN
    IF NEW.effective_to < NEW.effective_from THEN  -- the CHECK of the same name, before the ranges below are built
        RAISE EXCEPTION 'ck_quality_spec_revision_effective_window: a window does not end before it starts'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.planned_effective_to IS DISTINCT FROM OLD.planned_effective_to AND OLD.status <> 'APPROVED' THEN
        RAISE EXCEPTION 'ck_quality_spec_revision_window_not_rewritten: only an APPROVED revision gets a planned end'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.effective_to IS DISTINCT FROM OLD.effective_to AND (
        OLD.status <> 'APPROVED' OR OLD.effective_to < transaction_timestamp() OR NEW.effective_to < transaction_timestamp()) IS TRUE THEN
        RAISE EXCEPTION 'ck_quality_spec_revision_window_not_rewritten: only an APPROVED revision gets an end, and never one in the past'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.status = 'APPROVED' AND (OLD.status <> 'APPROVED' OR NEW.effective_to IS DISTINCT FROM OLD.effective_to) THEN
        SELECT customer_id, subject, product_class_id INTO s FROM public.quality_spec WHERE id = NEW.spec_id;
        IF s.subject = 'PRODUCT' THEN
            -- approvals of one customer run one after the other (two different standards share no other row)
            PERFORM 1 FROM public.identity_customer WHERE id = s.customer_id FOR NO KEY UPDATE;
            IF EXISTS (SELECT 1 FROM public.quality_spec_revision r JOIN public.quality_spec o ON o.id = r.spec_id
                        WHERE o.customer_id = s.customer_id AND o.subject = 'PRODUCT' AND r.effective_from IS NOT NULL
                          AND tstzrange(r.effective_from, r.effective_to) && tstzrange(NEW.effective_from, NEW.effective_to)
                          AND (o.product_class_id IS NULL) <> (s.product_class_id IS NULL)) THEN
                RAISE EXCEPTION 'ck_quality_spec_revision_one_level: this customer has an approved standard for all products or per product type, never both at one time (no fallback, DEC-019 Q3)'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
    END IF;
    IF NEW.status = 'APPROVED' AND OLD.status <> 'APPROVED' THEN
        IF NEW.sample_plan_revision_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.quality_sample_plan_revision
             WHERE id = NEW.sample_plan_revision_id AND status = 'APPROVED' FOR SHARE) THEN
            RAISE EXCEPTION 'ck_quality_spec_revision_sample_plan_approved: an approved standard names an APPROVED sampling plan'
                USING ERRCODE = 'check_violation';
        END IF;
        PERFORM 1 FROM public.quality_grade
          WHERE id IN (SELECT grade_id FROM public.quality_spec_grade_criterion WHERE spec_revision_id = NEW.id)
          ORDER BY id FOR SHARE;
        IF EXISTS (SELECT 1 FROM public.quality_spec_grade_criterion c JOIN public.quality_grade g ON g.id = c.grade_id
                    WHERE c.spec_revision_id = NEW.id AND g.status <> 'APPROVED') THEN
            RAISE EXCEPTION 'ck_quality_spec_revision_grades_approved: every grade of an approved standard is APPROVED'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_spec_revision_guard BEFORE UPDATE ON public.quality_spec_revision
    FOR EACH ROW EXECUTE FUNCTION phase08_spec_revision_guard();

-- ------------------------------------------------------------------------------------------ NCR
-- REV-1281. The columns read here do not change in the step to VERIFIED or CLOSED (frozen content, step columns).
CREATE FUNCTION phase08_worked_on_case(p_case uuid, p_person uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_ncr
                    WHERE id = p_case AND (p_person = ANY (content_editors) OR p_person IN (created_by_id, contained_by_id, investigated_by_id)))
        OR EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = p_case AND p_person IN (owner_id, completed_by_id))
$fn$;

CREATE FUNCTION phase08_ncr_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    step_by uuid;
BEGIN
    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    -- the person of the step is the person who writes the row (and the actor of the history row)
    step_by := CASE NEW.state WHEN 'CONTAINED' THEN NEW.contained_by_id WHEN 'ACTION_APPROVED' THEN NEW.action_plan_approved_by_id
        WHEN 'VERIFIED' THEN NEW.verified_by_id WHEN 'CLOSED' THEN NEW.closed_by_id
        WHEN 'INVESTIGATED' THEN CASE OLD.state WHEN 'CONTAINED' THEN NEW.investigated_by_id ELSE NEW.updated_by_id END END;
    IF NEW.updated_by_id IS NULL OR step_by IS DISTINCT FROM NEW.updated_by_id THEN
        RAISE EXCEPTION 'ck_quality_ncr_step_actor: the step to % names its actor (updated_by)', NEW.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'CONTAINED' AND NEW.quality_hold_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.warehouse_quality_hold
         WHERE id = NEW.quality_hold_id AND lot_id = NEW.material_lot_id AND status = 'ACTIVE' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_ncr_hold_active_same_lot: containment names an ACTIVE hold of the same lot'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'INVESTIGATED' AND OLD.state = 'ACTION_APPROVED' AND NOT EXISTS (
        SELECT 1 FROM public.quality_capa_action a
         WHERE a.ncr_id = NEW.id
           AND ((a.state = 'CANCELLED' AND a.approved_at IS NOT NULL)
             OR (a.state = 'NOT_EFFECTIVE' AND NOT EXISTS (
                    SELECT 1 FROM public.quality_capa_action b WHERE b.supersedes_id = a.id AND b.state <> 'CANCELLED')))) THEN
        RAISE EXCEPTION 'ck_quality_ncr_back_needs_failed_action: a case goes back only when an action was NOT_EFFECTIVE or cancelled after approval (N8-6)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'ACTION_APPROVED' THEN
        IF NOT EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = NEW.id AND state = 'PLANNED') THEN
            RAISE EXCEPTION 'ck_quality_ncr_plan_has_action: the plan needs at least one PLANNED action (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = NEW.id AND kind = 'CORRECTIVE'
                          AND state NOT IN ('CANCELLED', 'NOT_EFFECTIVE')) THEN
            RAISE EXCEPTION 'ck_quality_ncr_corrective_action: the plan has a corrective action that can still work (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF step_by = ANY (NEW.content_editors) OR EXISTS (
            SELECT 1 FROM public.quality_capa_action
             WHERE ncr_id = NEW.id AND state = 'PLANNED' AND (step_by = owner_id OR step_by = ANY (content_editors))) THEN
            RAISE EXCEPTION 'ck_quality_ncr_plan_approved_by_other: the approver neither wrote the case or the plan nor owns an action (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.state = 'VERIFIED' THEN
        IF NOT EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = NEW.id AND state = 'EFFECTIVE')
           OR EXISTS (
            WITH RECURSIVE settled AS (
                SELECT id, supersedes_id FROM public.quality_capa_action WHERE ncr_id = NEW.id AND state = 'EFFECTIVE'
                UNION
                SELECT a.id, a.supersedes_id FROM public.quality_capa_action a JOIN settled s ON s.supersedes_id = a.id
            )
            SELECT 1 FROM public.quality_capa_action
             WHERE ncr_id = NEW.id AND state <> 'CANCELLED' AND id NOT IN (SELECT id FROM settled)) THEN
            RAISE EXCEPTION 'ck_quality_ncr_actions_effective: every action is EFFECTIVE, CANCELLED or answered by an EFFECTIVE one, and at least one is EFFECTIVE (P08-INV-26)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = NEW.id AND state = 'EFFECTIVE' AND kind = 'CORRECTIVE') THEN
            RAISE EXCEPTION 'ck_quality_ncr_corrective_action: at least one corrective action was done and worked (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.quality_capa_action WHERE ncr_id = NEW.id AND step_by IN (owner_id, completed_by_id)) THEN
            RAISE EXCEPTION 'ck_quality_ncr_verified_by_other: the verifier owns and did no action of the case (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    -- REV-1281: whatever roles he holds; the plan approval above has its own rule
    IF NEW.state IN ('VERIFIED', 'CLOSED') AND public.phase08_worked_on_case(NEW.id, step_by) THEN
        RAISE EXCEPTION 'ck_quality_ncr_decided_by_outsider: who opened, edited, contained or analysed the case, or owned or did an action of it, neither verifies nor closes it (DEC-143, DEC-147)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.state = 'VERIFIED' AND NOT EXISTS (
            -- of this round: added after the plan that is verified was approved (REV-1221)
            SELECT 1 FROM public.quality_ncr_evidence WHERE ncr_id = NEW.id AND stage = 'VERIFICATION' AND added_at > (
                SELECT max(at) FROM public.quality_ncr_transition WHERE ncr_id = NEW.id AND to_state = 'ACTION_APPROVED')))
       OR (NEW.state = 'CLOSED' AND NOT EXISTS (
            SELECT 1 FROM public.quality_ncr_evidence WHERE ncr_id = NEW.id AND stage = 'CLOSURE')) THEN
        RAISE EXCEPTION 'ck_quality_ncr_evidence_required: % needs its evidence (QC-03, P08-INV-10)', NEW.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'CLOSED' AND EXISTS (
        SELECT 1 FROM public.warehouse_quality_hold WHERE id = NEW.quality_hold_id AND status = 'ACTIVE') THEN
        RAISE EXCEPTION 'ck_quality_ncr_hold_released: a case is not closed while its hold is ACTIVE'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_ncr_guard BEFORE UPDATE ON public.quality_ncr
    FOR EACH ROW EXECUTE FUNCTION phase08_ncr_guard();

-- after a plan approval no action is left PLANNED (checked at commit: the actions are approved after the case)
CREATE FUNCTION phase08_ncr_plan_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.quality_capa_action a JOIN public.quality_ncr n ON n.id = a.ncr_id
                WHERE n.id = NEW.id AND n.state = 'ACTION_APPROVED' AND a.state = 'PLANNED') THEN
        RAISE EXCEPTION 'ck_quality_ncr_plan_complete: a plan approval approves every PLANNED action of the case'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_ncr_plan_complete AFTER UPDATE ON public.quality_ncr
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_ncr_plan_complete();

-- SECURITY DEFINER (owner): the runtime role has no INSERT on the history table (ops/db/grants.sql)
CREATE FUNCTION phase08_ncr_history_writer() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO public.quality_ncr_transition (ncr_id, from_state, to_state, actor_id, at)
        VALUES (NEW.id, NULL, NEW.state, NEW.created_by_id, statement_timestamp());
    ELSIF NEW.state <> OLD.state THEN
        INSERT INTO public.quality_ncr_transition (ncr_id, from_state, to_state, actor_id, at)
        VALUES (NEW.id, OLD.state, NEW.state, NEW.updated_by_id, statement_timestamp());
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_quality_ncr_history AFTER INSERT OR UPDATE ON public.quality_ncr
    FOR EACH ROW EXECUTE FUNCTION phase08_ncr_history_writer();

CREATE FUNCTION phase08_ncr_history_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_quality_ncr_transition_database_only: the history of a case is written by the database'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_ncr_transition_guard BEFORE INSERT ON public.quality_ncr_transition
    FOR EACH ROW EXECUTE FUNCTION phase08_ncr_history_guard();

CREATE FUNCTION phase08_ncr_defect_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
    subject text;
BEGIN
    SELECT state, CASE subject_kind WHEN 'MATERIAL_LOT' THEN 'MATERIAL' ELSE 'PRODUCT' END INTO st, subject FROM public.quality_ncr
     WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.ncr_id ELSE NEW.ncr_id END FOR SHARE;
    IF st IS DISTINCT FROM 'OPEN' THEN
        RAISE EXCEPTION 'ck_quality_ncr_defect_open_only: the defects of a case change only while it is OPEN (it is %)', st
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_quality_ncr_defect_approved: only an APPROVED defect code is recorded (N8-2)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND applies_to IN (subject, 'BOTH')) THEN
        RAISE EXCEPTION 'ck_quality_ncr_defect_subject: the defect code is not for the subject of the case (%)', subject
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_ncr_defect_editor BEFORE INSERT OR DELETE ON public.quality_ncr_defect
    FOR EACH ROW EXECUTE FUNCTION phase08_child_editor('quality_ncr', 'ncr_id', 'state', 'OPEN');
CREATE TRIGGER trg_quality_ncr_defect_guard BEFORE INSERT OR DELETE ON public.quality_ncr_defect
    FOR EACH ROW EXECUTE FUNCTION phase08_ncr_defect_guard();

-- ------------------------------------------------------------------------------------------ CAPA
CREATE FUNCTION phase08_capa_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n record;
BEGIN
    SELECT state, action_plan_approved_by_id INTO n FROM public.quality_ncr WHERE id = NEW.ncr_id FOR SHARE;
    IF TG_OP = 'INSERT' THEN
        IF n.state IS DISTINCT FROM 'INVESTIGATED' THEN
            RAISE EXCEPTION 'ck_quality_capa_action_case_investigated: an action is planned while the case is INVESTIGATED (it is %)', n.state
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.supersedes_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.quality_capa_action
             WHERE id = NEW.supersedes_id AND ncr_id = NEW.ncr_id AND state = 'NOT_EFFECTIVE') THEN
            RAISE EXCEPTION 'ck_quality_capa_action_answers_failed: an answer names a NOT_EFFECTIVE action of the same case (N8-6)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.state = 'PLANNED' AND NEW.state = 'APPROVED' THEN
        IF n.state <> 'ACTION_APPROVED' OR NEW.approved_by_id IS DISTINCT FROM n.action_plan_approved_by_id THEN
            RAISE EXCEPTION 'ck_quality_capa_action_approved_with_plan: an action is approved with the plan of its case, by the same person'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF (OLD.state = 'PLANNED' AND n.state <> 'INVESTIGATED')
       OR (OLD.state <> 'PLANNED' AND n.state NOT IN ('INVESTIGATED', 'ACTION_APPROVED')) THEN
        RAISE EXCEPTION 'ck_quality_capa_action_case_state: a % action does not change while the case is %', OLD.state, n.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'DONE' AND OLD.state <> 'DONE' AND NOT EXISTS (
        SELECT 1 FROM public.quality_ncr_evidence WHERE capa_action_id = NEW.id AND stage = 'ACTION_COMPLETION') THEN
        RAISE EXCEPTION 'ck_quality_capa_action_done_has_evidence: a done action has evidence'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state IN ('EFFECTIVE', 'NOT_EFFECTIVE') AND NOT EXISTS (
        SELECT 1 FROM public.quality_capa_check WHERE capa_action_id = NEW.id AND result = NEW.state) THEN
        RAISE EXCEPTION 'ck_quality_capa_action_result_checked: % needs an effectiveness check with that result (QC-03)', NEW.state
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_capa_action_guard BEFORE INSERT OR UPDATE ON public.quality_capa_action
    FOR EACH ROW EXECUTE FUNCTION phase08_capa_guard();

CREATE FUNCTION phase08_capa_check_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    a record;
BEGIN
    SELECT state, owner_id, completed_by_id, ncr_id INTO a FROM public.quality_capa_action WHERE id = NEW.capa_action_id FOR UPDATE;
    IF a.state IS DISTINCT FROM 'DONE' THEN
        RAISE EXCEPTION 'ck_quality_capa_check_action_done: only a DONE action is checked (it is %)', a.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.checked_by_id IN (a.owner_id, a.completed_by_id) THEN
        RAISE EXCEPTION 'ck_quality_capa_check_by_other: the checker neither owns nor did the action (P08-INV-11)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_worked_on_case(a.ncr_id, NEW.checked_by_id) THEN
        RAISE EXCEPTION 'ck_quality_capa_check_by_outsider: who worked on the case does not check the effect of its actions (REV-1281)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_capa_check_guard BEFORE INSERT ON public.quality_capa_check
    FOR EACH ROW EXECUTE FUNCTION phase08_capa_check_guard();

-- at commit: the check has evidence and the action carries its result
CREATE FUNCTION phase08_capa_check_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_ncr_evidence WHERE capa_check_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_capa_check_has_evidence: an effectiveness check has evidence'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_capa_action WHERE id = NEW.capa_action_id AND state = NEW.result) THEN
        RAISE EXCEPTION 'ck_quality_capa_check_applied: the action takes the result of its check in the same transaction'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_capa_check_complete AFTER INSERT ON public.quality_capa_check
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_capa_check_complete();

-- ------------------------------------------------------------------------------------------ evidence
CREATE FUNCTION phase08_ncr_evidence_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT state INTO st FROM public.quality_ncr WHERE id = NEW.ncr_id FOR SHARE;
    NEW.added_at := statement_timestamp();  -- same clock as the case history; never given by the caller
    IF st = 'CLOSED' OR (NEW.stage = 'VERIFICATION' AND st <> 'ACTION_APPROVED') OR (NEW.stage = 'CLOSURE' AND st <> 'VERIFIED') THEN
        RAISE EXCEPTION 'ck_quality_ncr_evidence_stage_state: % evidence is not added while the case is %', NEW.stage, st
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.capa_action_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_capa_action
         WHERE id = NEW.capa_action_id AND ncr_id = NEW.ncr_id AND state = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_quality_ncr_evidence_action: completion evidence is for an APPROVED action of the same case'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.capa_check_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_capa_check c JOIN public.quality_capa_action a ON a.id = c.capa_action_id
         WHERE c.id = NEW.capa_check_id AND a.ncr_id = NEW.ncr_id AND a.state = 'DONE') THEN
        RAISE EXCEPTION 'ck_quality_ncr_evidence_check: check evidence is for a check of a DONE action of the same case'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_ncr_evidence_guard BEFORE INSERT ON public.quality_ncr_evidence
    FOR EACH ROW EXECUTE FUNCTION phase08_ncr_evidence_guard();

CREATE FUNCTION phase08_defect_report_evidence_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_defect_report
                    WHERE id = NEW.defect_report_id AND status = 'REPORTED' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_defect_report_evidence_open_only: files are added before the triage'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_defect_report_evidence_guard BEFORE INSERT ON public.quality_defect_report_evidence
    FOR EACH ROW EXECUTE FUNCTION phase08_defect_report_evidence_guard();

-- ------------------------------------------------------------------------------------------ deviation permit
CREATE FUNCTION phase08_permit_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    req record;
    acc record;
BEGIN
    IF NEW.kind = 'GRADE_DIFFERENCE' AND NEW.state IN ('DRAFT', 'SUBMITTED', 'APPROVED') THEN
        SELECT applies_to, status, rank INTO req FROM public.quality_grade WHERE id = NEW.required_grade_id;
        SELECT applies_to, status, rank INTO acc FROM public.quality_grade WHERE id = NEW.accepted_grade_id;
        IF (req.applies_to, req.status, acc.applies_to, acc.status)
           IS DISTINCT FROM ('PRODUCT'::varchar, 'APPROVED'::varchar, 'PRODUCT'::varchar, 'APPROVED'::varchar)
           OR (acc.rank > req.rank) IS NOT TRUE THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_lower_grade: the accepted grade is lower than the required one, both APPROVED product grades (DEC-019 Q1)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.state = 'APPROVED' AND OLD.state <> 'APPROVED' AND NOT EXISTS (
        SELECT 1 FROM public.quality_deviation_permit_approval WHERE permit_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_has_approval: APPROVED needs a recorded approval (the set of the other kinds is N8-8)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.state = 'APPROVED' AND OLD.state <> 'APPROVED' AND NEW.kind = 'GRADE_DIFFERENCE' THEN
        IF NEW.customer_consent_document_revision_id IS NULL THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_consent: a permit for a lower grade carries the written consent of the customer (DEC-019 Q6)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM public.quality_deviation_permit_approval q
              JOIN public.quality_deviation_permit_approval c ON c.permit_id = q.permit_id AND c.approved_by_id <> q.approved_by_id
             WHERE q.permit_id = NEW.id AND q.capacity = 'QA' AND c.capacity = 'COMMERCIAL') THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_two_approvers: a permit for a lower grade is approved by quality and by commercial, two different people (DEC-019 Q6)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.state = 'APPROVED' AND OLD.state <> 'APPROVED' THEN
        IF NEW.valid_to <= statement_timestamp() THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_window_open: a permit is not approved after its window'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.spec_revision_id IS NOT NULL THEN
            PERFORM 1 FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
              JOIN public.commercial_customer_order o ON o.customer_id = s.customer_id
              JOIN public.commercial_customer_order_line l ON l.order_id = o.id
              JOIN public.identity_serial i ON i.id = l.serial_id
              JOIN public.identity_style_revision v ON v.id = i.style_revision_id
              JOIN public.identity_style y ON y.id = v.style_id
              JOIN public.identity_product p ON p.id = y.product_id
             WHERE r.id = NEW.spec_revision_id AND l.serial_id = NEW.serial_id AND s.subject = 'PRODUCT'
               AND r.status = 'APPROVED' AND (r.effective_to IS NULL OR r.effective_to > statement_timestamp())
               AND (s.product_class_id IS NULL OR s.product_class_id = p.product_type_id)
               AND tstzrange(r.effective_from, r.effective_to) && tstzrange(NEW.valid_from, NEW.valid_to)
               FOR SHARE OF r;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'ck_quality_deviation_permit_standard_usable: the permit names an APPROVED standard revision of the customer of the order, for the product type of the serial and in force within the window'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        IF NEW.technical_package_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.engineering_technical_package p JOIN public.identity_serial i ON i.style_revision_id = p.style_revision_id
             WHERE p.id = NEW.technical_package_id AND i.id = NEW.serial_id) THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_package_of_serial: the permit names a package of its serial'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.state = 'EXPIRED' AND statement_timestamp() < NEW.valid_to THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_window_over: a permit expires only after its window'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_deviation_permit_guard BEFORE INSERT OR UPDATE ON public.quality_deviation_permit
    FOR EACH ROW EXECUTE FUNCTION phase08_permit_guard();

CREATE FUNCTION phase08_permit_approval_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    SELECT state, kind, submitted_by_id, content_editors INTO p FROM public.quality_deviation_permit WHERE id = NEW.permit_id FOR SHARE;
    IF p.state IS DISTINCT FROM 'SUBMITTED' THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_approval_submitted: only a SUBMITTED permit is approved (it is %)', p.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.approved_by_id = p.submitted_by_id OR NEW.approved_by_id = ANY (p.content_editors) THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_approval_by_other: who wrote or submitted the permit does not approve it'
            USING ERRCODE = 'check_violation';
    END IF;
    IF p.kind = 'GRADE_DIFFERENCE' AND EXISTS (
        SELECT 1 FROM public.quality_deviation_permit_approval WHERE permit_id = NEW.permit_id AND approved_by_id = NEW.approved_by_id) THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_approval_two_people: one person approves a permit for a lower grade once (DEC-019 Q6)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_deviation_permit_approval_guard BEFORE INSERT ON public.quality_deviation_permit_approval
    FOR EACH ROW EXECUTE FUNCTION phase08_permit_approval_guard();
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_quality_deviation_permit_approval_guard ON public.quality_deviation_permit_approval;
DROP FUNCTION IF EXISTS phase08_permit_approval_guard();
DROP TRIGGER IF EXISTS trg_quality_deviation_permit_guard ON public.quality_deviation_permit;
DROP FUNCTION IF EXISTS phase08_permit_guard();
DROP TRIGGER IF EXISTS trg_quality_defect_report_evidence_guard ON public.quality_defect_report_evidence;
DROP FUNCTION IF EXISTS phase08_defect_report_evidence_guard();
DROP TRIGGER IF EXISTS trg_quality_ncr_evidence_guard ON public.quality_ncr_evidence;
DROP FUNCTION IF EXISTS phase08_ncr_evidence_guard();
DROP TRIGGER IF EXISTS trg_quality_capa_check_complete ON public.quality_capa_check;
DROP FUNCTION IF EXISTS phase08_capa_check_complete();
DROP TRIGGER IF EXISTS trg_quality_capa_check_guard ON public.quality_capa_check;
DROP FUNCTION IF EXISTS phase08_capa_check_guard();
DROP TRIGGER IF EXISTS trg_quality_capa_action_guard ON public.quality_capa_action;
DROP FUNCTION IF EXISTS phase08_capa_guard();
DROP TRIGGER IF EXISTS trg_quality_ncr_defect_editor ON public.quality_ncr_defect;
DROP TRIGGER IF EXISTS trg_quality_ncr_defect_guard ON public.quality_ncr_defect;
DROP FUNCTION IF EXISTS phase08_ncr_defect_guard();
DROP TRIGGER IF EXISTS trg_quality_ncr_transition_guard ON public.quality_ncr_transition;
DROP FUNCTION IF EXISTS phase08_ncr_history_guard();
DROP TRIGGER IF EXISTS trg_quality_ncr_history ON public.quality_ncr;
DROP FUNCTION IF EXISTS phase08_ncr_history_writer();
DROP TRIGGER IF EXISTS trg_quality_ncr_plan_complete ON public.quality_ncr;
DROP FUNCTION IF EXISTS phase08_ncr_plan_complete();
DROP TRIGGER IF EXISTS trg_quality_ncr_guard ON public.quality_ncr;
DROP FUNCTION IF EXISTS phase08_ncr_guard();
DROP FUNCTION IF EXISTS phase08_worked_on_case(uuid, uuid);
DROP TRIGGER IF EXISTS trg_quality_spec_revision_guard ON public.quality_spec_revision;
DROP FUNCTION IF EXISTS phase08_spec_revision_guard();
DROP TRIGGER IF EXISTS trg_quality_spec_grade_criterion_guard ON public.quality_spec_grade_criterion;
DROP FUNCTION IF EXISTS phase08_criterion_guard();
DROP TRIGGER IF EXISTS trg_quality_spec_guard ON public.quality_spec;
DROP FUNCTION IF EXISTS phase08_spec_guard();
DROP TRIGGER IF EXISTS trg_quality_grade_guard ON public.quality_grade;
DROP FUNCTION IF EXISTS phase08_grade_guard();
ALTER TABLE public.quality_sample_plan_rule DROP CONSTRAINT IF EXISTS ex_quality_sample_plan_rule_range;
ALTER TABLE public.quality_spec_revision DROP CONSTRAINT IF EXISTS ex_quality_spec_revision_in_force;
DROP FUNCTION IF EXISTS phase08_clean_file();
DROP FUNCTION IF EXISTS phase08_child_editor();
DROP FUNCTION IF EXISTS phase08_editors();
DROP FUNCTION IF EXISTS phase08_set_on_transition();
DROP FUNCTION IF EXISTS phase08_frozen_content();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE08_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE08_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0800_phase08_quality_core"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
