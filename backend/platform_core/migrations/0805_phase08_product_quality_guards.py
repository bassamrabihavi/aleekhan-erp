"""PHASE_08 / 08.2b (WORK-AHEAD): database guards of product inspection, QC decision, release and returns (reversible).
Temporary number, see ``0800_phase08_quality_core``. Design: docs/discovery/PHASE_08_DISCOVERY.md sections 4 - 6.

Same conventions as 0801 (its helpers and those of 0002 / 0008 / 0031 are reused): fixed ``search_path``, tables
qualified with ``public.``, immutability -> SQLSTATE 23001, invariant -> 23514, the rule name in the message.

1. **Inspection.** Serial, standard, sampling table and required grade are pinned and compared with the order when it
   starts. DEC-145: without an APPROVED sampling table the whole open quantity is inspected (submitted quantity; at a
   later inspection of the same submission what is still undecided or held); a table that names no number for the
   quantity means the same. Values, defects and files are added only while it is DRAFT.
   A final grade needs a value for every characteristic and none outside its limits (*, REV-1297).
2. **Nobody decides on his own inspection** (``phase08_worked_on_inspection``: who started, edited the draft, submitted,
   measured, noted a defect, added a file or proposed a grade): decision, reversal, withdrawal, correction, blocked
   goods, lifting the hold (*).
3. **QC decision** (P08-INV-06): per submission undecided + released + rework + scrap + held = submitted; a line takes at
   most what its source holds, a decision at most what was open when its inspection was submitted. A decision is written whole in one transaction (``decided_at`` = its start) and is taken
   back whole, not while held pieces of it were decided later; its release records are withdrawn with it. Production
   books the decision, and its reversal under the same id, in the same transaction (P08-INV-31, REV-1310). So nothing is
   taken back here that Production cannot take back: pieces reworked, passed on, packed, received or replaced.
4. **Release record** (P08-INV-17 / -18 / -20 / -22 / -23): exactly one for every RELEASED line of a final gate and for
   every RELEASED part of a return, with the same grade, quantity and permit; the grade is named by the pinned standard
   of the customer. A grade lower than the one the order requires now needs a matching permit (4.2a) whose remaining
   quantity covers the whole record (4.2b), read under the row lock of the permit. No withdrawal while goods are
   received or a return holds the record, and never once a returned part, a permit use or a blocked-goods decision names
   it; never for goods that a customer sent back (*). A correction never raises the grade (*). ON_HOLD <=> an ACTIVE hold.
5. **Wrong grade, a part not received yet**: ``closed_for_receipt_quantity`` grows while the record is held; correction records
   replace exactly the closed part.
6. **Permit use**: the same match rule as at the release, with the grade that the order requires now; when that grade needs
   no permit any more, the shipment of the record is still booked (REV-1313). Given back only by our decision on a wrong entry, exactly the counted pieces of the record.
7. **Return**: notice, request after the count, one inspection at a time, one decision whose parts sum to the counted
   quantity. Never more than the notice says (*); one receipt is corrected by one return. The shipped quantities are GROSS:
   all returns of one shipment line together never bring back more than left on it (REV-1360, ``phase08_line_exceeded``).
8. **Blocked goods**: only under an ACTIVE hold of the same record; the hold does not end while a decision is OPEN.
9. **One sum per record** (P08-INV-29, ``phase08_record_balance``), read under its row lock: blocked, returned, shipped
   under a permit, wrongly received and closed pieces never exceed its quantity.

(*) An interim cautious choice of this step, not an employer decision (integration notes, section 25).

Lock order: work order, work batch, (shipment line of a return,) QC release record, deviation permit (then the stock balance of PHASE_09). The
triggers take these locks again; a command takes them first itself, in this order, several rows of a kind in ascending
id, all orders before the first batch. A raw UPDATE of a record takes the row before its batch and may meet a deadlock, never a wrong sum. The triggers
rely on READ COMMITTED, the project default. Tables without UPDATE right (ops/db/grants.sql) are never row-locked here.

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

NO_DELETE = (
    "quality_inspection",
    "quality_release_record",
    "quality_product_hold",
    "quality_return_notice",
    "quality_return_reinspection",
    "quality_blocked_goods_disposition",
)
APPEND_ONLY = (
    "quality_measurement",
    "quality_inspection_defect",
    "quality_grade_result",
    "quality_disposition",
    "quality_disposition_line",
    "quality_disposition_reversal",
    "quality_deviation_permit_use",
    "quality_return_notice_record",
    "quality_return_disposition",
    "quality_return_disposition_part",
    "quality_product_evidence",
)
PRODUCT_TABLES = (*NO_DELETE, *APPEND_ONLY)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("quality_inspection", "status"): (
        ">DRAFT",
        "DRAFT>SUBMITTED",
        "SUBMITTED>DECIDED",
        "DRAFT>CANCELLED",
        "SUBMITTED>CANCELLED",
    ),
    ("quality_release_record", "state"): (
        ">ACTIVE",
        "ACTIVE>ON_HOLD",
        "ON_HOLD>ACTIVE",
        "ACTIVE>WITHDRAWN",
        "ON_HOLD>WITHDRAWN",
    ),
    ("quality_product_hold", "status"): (">ACTIVE", "ACTIVE>RELEASED", "ACTIVE>RECORD_WITHDRAWN"),
    ("quality_return_reinspection", "state"): (
        ">REQUESTED",
        "REQUESTED>IN_INSPECTION",
        "IN_INSPECTION>REQUESTED",
        "IN_INSPECTION>DECIDED",
    ),
    ("quality_blocked_goods_disposition", "state"): (">OPEN", "OPEN>ISSUED", "OPEN>ENDED"),
}
TERMINAL = {
    "quality_inspection": ("status", "DECIDED", "CANCELLED"),
    "quality_release_record": ("state", "WITHDRAWN"),
    "quality_product_hold": ("status", "RELEASED", "RECORD_WITHDRAWN"),
    "quality_return_reinspection": ("state", "DECIDED"),
    "quality_blocked_goods_disposition": ("state", "ISSUED", "ENDED"),
}
IMMUTABLE = {
    "quality_inspection": (
        "id",
        "inspection_no",
        "kind",
        "qc_submission_id",
        "return_reinspection_id",
        "serial_id",
        "spec_revision_id",
        "sample_plan_revision_id",
        "required_grade_text",
        "required_grade_id",
        "required_grade_mapping",
        "required_order_version",
        "required_captured_at",
        "created_by_id",
    ),
    "quality_release_record": (
        "id",
        "origin",
        "work_batch_id",
        "serial_id",
        "qc_submission_id",
        "inspection_id",
        "disposition_id",
        "disposition_line_id",
        "return_part_id",
        "replaces_id",
        "customer_return_id",
        "grade_id",
        "deviation_permit_id",
        "quantity",
        "uom_code",
        "released_by_id",
        "released_at",
        "created_by_id",
    ),
    "quality_product_hold": (
        "id",
        "release_record_id",
        "ncr_id",
        "reason",
        "applied_by_id",
        "applied_at",
        "created_by_id",
    ),
    "quality_return_notice": (
        "id",
        "return_id",
        "receipt_id",
        "serial_id",
        "received_quantity",
        "uom_code",
        "created_by_id",
    ),
    "quality_return_reinspection": (
        "id",
        "notice_id",
        "return_id",
        "origin",
        "shipment_line_id",
        "receipt_id",
        "graded_release_record_id",
        "serial_id",
        "counted_quantity",
        "shipped_quantities",
        "uom_code",
        "reason",
        "received_at",
        "created_by_id",
    ),
    "quality_blocked_goods_disposition": (
        "id",
        "release_record_id",
        "product_hold_id",
        "kind",
        "quantity",
        "defect_id",
        "ncr_id",
        "reason",
        "scrap_confirmed",
        "decided_by_id",
        "decided_at",
        "created_by_id",
    ),
}
# table -> (state column, open state, {column of a step: target states that may write it})
STEPS: dict[str, tuple[str, str, dict[str, str]]] = {
    "quality_inspection": (
        "status",
        "DRAFT",
        {
            "inspected_by_id": "SUBMITTED",
            "submitted_at": "SUBMITTED",
            "open_quantity": "SUBMITTED",
            "decided_by_id": "DECIDED",
            "decided_at": "DECIDED",
            "cancelled_by_id": "CANCELLED",
            "cancelled_at": "CANCELLED",
            "cancel_reason": "CANCELLED",
        },
    ),
}
_VOL = ("updated_at", "updated_by_id", "row_version")


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    def args(*values: str) -> str:
        return ", ".join(f"'{v}'" for v in values)

    for t in NO_DELETE:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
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
        frozen = args(col, open_state, col, *steps, *_VOL)
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", f"phase08_frozen_content({frozen})")
        pairs = args(col, *(v for item in steps.items() for v in item))
        add(f"trg_{t}_d_step_columns", t, "BEFORE UPDATE", f"phase08_set_on_transition({pairs})")
    add(
        "trg_quality_inspection_e_editors",
        "quality_inspection",
        "BEFORE INSERT OR UPDATE",
        "phase08_editors('status', 'DRAFT', '')",
    )
    t = "quality_product_evidence"
    add(f"trg_{t}_f_clean_file", t, "BEFORE INSERT", "phase08_clean_file('document_revision_id')")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ reads and locks
-- the first two locks of the agreed order (P08-INV-27; PHASE_07 locks the order before its batches)
-- all orders first, then all batches, each ascending (REV-1298)
CREATE FUNCTION phase08_lock_batches(p_batches uuid[]) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM 1 FROM public.production_work_order
      WHERE id IN (SELECT work_order_id FROM public.production_work_batch WHERE id = ANY (p_batches)) ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.production_work_batch WHERE id = ANY (p_batches) ORDER BY id FOR NO KEY UPDATE;
END;
$fn$;

CREATE FUNCTION phase08_lock_batch(p_batch uuid) RETURNS void
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT public.phase08_lock_batches(ARRAY[p_batch])
$fn$;

CREATE FUNCTION phase08_worked_on_inspection(p_inspection uuid, p_person uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_inspection WHERE id = p_inspection
                    AND (p_person IN (created_by_id, inspected_by_id) OR p_person = ANY (content_editors)))
        OR EXISTS (SELECT 1 FROM public.quality_measurement WHERE inspection_id = p_inspection AND recorded_by_id = p_person)
        OR EXISTS (SELECT 1 FROM public.quality_inspection_defect WHERE inspection_id = p_inspection AND recorded_by_id = p_person)
        OR EXISTS (SELECT 1 FROM public.quality_grade_result
                    WHERE inspection_id = p_inspection AND stage = 'PROPOSED' AND recorded_by_id = p_person)
        OR EXISTS (SELECT 1 FROM public.quality_product_evidence e
                    WHERE e.added_by_id = p_person
                      AND (e.inspection_id = p_inspection OR e.inspection_defect_id IN (
                           SELECT id FROM public.quality_inspection_defect WHERE inspection_id = p_inspection)))
$fn$;

-- DEC-153 (employer card 2026-12-24 11:33 UTC, option (a)): a critical defect makes a case (NCR) compulsory.
-- Until one is opened, no decision on those goods is recorded; it need not be closed. An entry that its inspector replaced
-- counts too (INTERIM): only a decision confirms the replacement.
CREATE FUNCTION phase08_case_covers(p_ncr uuid, p_serial uuid, p_lot uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_ncr WHERE id = p_ncr AND state <> 'CLOSED' AND (serial_id = p_serial OR material_lot_id = p_lot))
$fn$;

-- in this inspection, or in another one of the same submitted pieces
CREATE FUNCTION phase08_critical_seen(p_inspection uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_inspection i JOIN public.quality_inspection o ON o.id = i.id OR o.qc_submission_id = i.qc_submission_id
                     JOIN public.quality_inspection_defect f ON f.inspection_id = o.id
                    WHERE i.id = p_inspection AND o.status <> 'CANCELLED' AND f.severity = 'CRITICAL')
$fn$;

CREATE FUNCTION phase08_critical_code(p_defect uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_defect WHERE id = p_defect AND severity = 'CRITICAL')
$fn$;

-- what the order asks for now: text exactly as written, version, the approved product grade with this code (or none)
CREATE FUNCTION phase08_required_grade(p_serial uuid, OUT grade_text varchar, OUT order_version integer, OUT grade_id uuid)
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT nullif(o.required_quality_requirement, ''), o.current_version, g.id
      FROM public.commercial_customer_order_line l JOIN public.commercial_customer_order o ON o.id = l.order_id
      LEFT JOIN public.quality_grade g ON g.applies_to = 'PRODUCT' AND g.status = 'APPROVED' AND g.code = o.required_quality_requirement
     WHERE l.serial_id = p_serial
$fn$;

-- undecided and held pieces of a submission after every decision that was not taken back
CREATE FUNCTION phase08_open_quantity(p_submission uuid, OUT undecided bigint, OUT held bigint)
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT s.submitted_qty - coalesce(sum(l.quantity) FILTER (WHERE l.source = 'UNDECIDED'), 0),
           coalesce(sum(l.quantity) FILTER (WHERE l.kind = 'HOLD'), 0) - coalesce(sum(l.quantity) FILTER (WHERE l.source = 'HELD'), 0)
      FROM public.production_qc_submission s
      LEFT JOIN public.quality_disposition d ON d.qc_submission_id = s.id
       AND NOT EXISTS (SELECT 1 FROM public.quality_disposition_reversal WHERE disposition_id = d.id)
      LEFT JOIN public.quality_disposition_line l ON l.disposition_id = d.id
     WHERE s.id = p_submission GROUP BY s.submitted_qty
$fn$;

-- net received quantity under a release record, from the receipts that PHASE_07 keeps
CREATE FUNCTION phase08_net_received(p_record uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(qty), 0) FROM public.production_fg_receipt WHERE qc_release_id = p_record AND reversal_id IS NULL
$fn$;

-- P08-INV-23: a notice that has not ended names the record
CREATE FUNCTION phase08_return_holds(p_record uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_return_notice_record r JOIN public.quality_return_notice n ON n.id = r.notice_id
                    WHERE r.release_record_id = p_record AND n.ended_at IS NULL)
$fn$;

-- A return for a wrong grade is open. The notice has no origin, the request has. Without a request it is one exactly when
-- it names no receipt: PHASE_09 announces shipped goods in the transaction that also requests their inspection.
CREATE FUNCTION phase08_wrong_grade_open(p_record uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_return_notice_record r JOIN public.quality_return_notice n ON n.id = r.notice_id
                     LEFT JOIN public.quality_return_reinspection q ON q.notice_id = n.id
                    WHERE r.release_record_id = p_record AND n.ended_at IS NULL AND n.receipt_id IS NULL
                      AND coalesce(q.origin, 'GRADE_ERROR') = 'GRADE_ERROR')
$fn$;

-- Where the pieces of a record went; read under its row lock (REV-1290, -1291, -1292). An undecided return counts with
-- its whole count (a wrong receipt from its notice on), so the room it needs is still there when it is decided.
--   gone     left the good stock: blocked goods, wrong grade, shipped (known only under a permit) or sent back
--   not_here belong to a wrong receipt that came back as a return
--   received net, from Production; NULL = not visible (goods that a customer sent back; the stock ledger is PHASE_09)
CREATE FUNCTION phase08_record_balance(p_record uuid, p_except_notice uuid, OUT received bigint, OUT shipped bigint, OUT sent_back bigint, OUT gone bigint, OUT not_here bigint)
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH back AS (
        SELECT q.origin, x.quantity FROM public.quality_return_disposition_part x
          JOIN public.quality_return_disposition d ON d.id = x.return_disposition_id
          JOIN public.quality_return_reinspection q ON q.id = d.return_reinspection_id
         WHERE x.original_release_record_id = p_record
        UNION ALL
        SELECT coalesce(q.origin, 'RECEIPT_ENTRY_ERROR'), coalesce(q.counted_quantity, n.received_quantity)
          FROM public.quality_return_notice_record r JOIN public.quality_return_notice n ON n.id = r.notice_id
          LEFT JOIN public.quality_return_reinspection q ON q.notice_id = n.id
         WHERE r.release_record_id = p_record AND n.ended_at IS NULL AND n.id IS DISTINCT FROM p_except_notice
           AND (q.id IS NOT NULL OR n.receipt_id IS NOT NULL)
    ), s AS (
        SELECT coalesce(sum(quantity) FILTER (WHERE origin = 'GRADE_ERROR'), 0) AS graded,
               coalesce(sum(quantity) FILTER (WHERE origin = 'RECEIPT_ENTRY_ERROR'), 0) AS receipt,
               coalesce(sum(quantity) FILTER (WHERE origin NOT IN ('GRADE_ERROR', 'RECEIPT_ENTRY_ERROR')), 0) AS customer,
               (SELECT coalesce(sum(CASE WHEN state = 'ENDED' THEN issued_quantity ELSE quantity END), 0)
                  FROM public.quality_blocked_goods_disposition WHERE release_record_id = p_record) AS blocked,
               (SELECT coalesce(sum(quantity), 0) FROM public.quality_deviation_permit_use WHERE release_record_id = p_record AND entry_kind = 'USE') AS used
          FROM back
    )
    SELECT CASE WHEN r.disposition_id IS NOT NULL THEN public.phase08_net_received(r.id) END, s.used, s.customer,
           s.blocked + s.graded + greatest(s.used, s.customer), s.receipt
      FROM public.quality_release_record r, s WHERE r.id = p_record
$fn$;

-- pieces that Production may still receive under the record; the port of Production and PHASE_09 read it (REV-1300)
CREATE FUNCTION phase08_receivable(p_record uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN r.state = 'ACTIVE' AND r.disposition_id IS NOT NULL
                THEN greatest(0, r.quantity - r.closed_for_receipt_quantity - b.not_here - greatest(b.received, b.gone)) ELSE 0 END
      FROM public.quality_release_record r, public.phase08_record_balance(p_record, NULL) b WHERE r.id = p_record
$fn$;

-- How many pieces of the record a return of this origin can still bring back. p_counted_at: when the return was counted;
-- a receipt that was taken back after that still counts, because its pieces lie in quarantine already (REV-1313).
CREATE FUNCTION phase08_returnable(p_record uuid, p_origin text, p_except_notice uuid, p_counted_at timestamptz) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT greatest(0, CASE
        WHEN p_origin = 'RECEIPT_ENTRY_ERROR' THEN r.quantity - r.closed_for_receipt_quantity - b.not_here - greatest(b.received, b.gone)
        WHEN p_origin = 'GRADE_ERROR' THEN least(r.quantity - r.closed_for_receipt_quantity - b.not_here, c.received) - b.gone
        ELSE least(least(r.quantity - r.closed_for_receipt_quantity - b.not_here, c.received) - b.gone + greatest(b.shipped - b.sent_back, 0),
                   CASE WHEN r.deviation_permit_id IS NOT NULL THEN b.shipped - b.sent_back END) END)
      FROM public.quality_release_record r, public.phase08_record_balance(p_record, p_except_notice) b,
           LATERAL (SELECT b.received + coalesce(sum(qty), 0) AS received FROM public.production_fg_receipt
                     WHERE qc_release_id = p_record AND reversed_at > p_counted_at) c
     WHERE r.id = p_record
$fn$;

-- a decision that went on with the goods names the record: it is never withdrawn (REV-1290)
CREATE FUNCTION phase08_record_named(p_record uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_return_disposition_part WHERE original_release_record_id = p_record)
        OR EXISTS (SELECT 1 FROM public.quality_deviation_permit_use WHERE release_record_id = p_record)
        OR EXISTS (SELECT 1 FROM public.quality_blocked_goods_disposition WHERE release_record_id = p_record)
$fn$;

-- the match rule of a permit (discovery 4.2a), the same at release and at dispatch (REV-1293). The caller holds the
-- row of the permit.
CREATE FUNCTION phase08_permit_fits(p_rec public.quality_release_record) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (
        SELECT 1 FROM public.quality_deviation_permit p, public.phase08_required_grade(p_rec.serial_id) o
         WHERE p.id = p_rec.deviation_permit_id AND p.kind = 'GRADE_DIFFERENCE' AND p.state = 'APPROVED'
           AND p.valid_from <= statement_timestamp() AND p.valid_to > statement_timestamp()
           AND p.serial_id = p_rec.serial_id AND p.uom_code = p_rec.uom_code
           AND p.required_grade_id = o.grade_id AND p.accepted_grade_id = p_rec.grade_id
           AND (p.spec_revision_id IS NULL
                OR p.spec_revision_id = (SELECT spec_revision_id FROM public.quality_inspection WHERE id = p_rec.inspection_id))
           AND (p.technical_package_id IS NULL OR p.technical_package_id = (
                SELECT w.technical_package_id FROM public.production_work_batch b JOIN public.production_work_order w ON w.id = b.work_order_id
                 WHERE b.id = p_rec.work_batch_id)))
$fn$;

-- the same answer as production/calibration.py (REV-0920): PASS and FAIL on one day = FAILED, the shorter validity counts
CREATE FUNCTION phase08_calibration_state(p_instrument uuid, p_day date) RETURNS text
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN count(*) = 0 THEN 'NEVER_CALIBRATED' WHEN bool_or(valid_until IS NULL) THEN 'FAILED'
                WHEN p_day <= min(valid_until) THEN 'VALID' ELSE 'EXPIRED' END
      FROM public.maintenance_calibration_record
     WHERE instrument_id = p_instrument AND calibrated_on = (
           SELECT max(calibrated_on) FROM public.maintenance_calibration_record WHERE instrument_id = p_instrument AND calibrated_on <= p_day)
$fn$;

-- ------------------------------------------------------------------------------------------ inspection
CREATE FUNCTION phase08_inspection_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    serial uuid;
    req record;
    plan uuid;
    open_qty bigint;
    needed bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.kind = 'PRODUCT' THEN
            SELECT b.serial_id INTO serial FROM public.production_qc_submission s JOIN public.production_work_batch b ON b.id = s.work_batch_id
             WHERE s.id = NEW.qc_submission_id;
        ELSE
            SELECT serial_id INTO serial FROM public.quality_return_reinspection
             WHERE id = NEW.return_reinspection_id AND state = 'REQUESTED' FOR NO KEY UPDATE;
        END IF;
        IF serial IS DISTINCT FROM NEW.serial_id THEN
            RAISE EXCEPTION 'ck_quality_inspection_serial: the inspection names the serial of its submission or of its REQUESTED return'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT * INTO req FROM public.phase08_required_grade(NEW.serial_id);
        IF (NEW.required_grade_text, NEW.required_order_version, NEW.required_grade_id) IS DISTINCT FROM (req.grade_text, req.order_version, req.grade_id) THEN
            RAISE EXCEPTION 'ck_quality_inspection_required_as_ordered: the required grade is the copy of the order, Quality never edits it (P08-INV-01)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.spec_revision_id IS NOT NULL THEN
            SELECT r.sample_plan_revision_id INTO plan FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
              JOIN public.commercial_customer_order o ON o.customer_id = s.customer_id
              JOIN public.commercial_customer_order_line l ON l.order_id = o.id AND l.serial_id = NEW.serial_id
              JOIN public.identity_serial i ON i.id = l.serial_id
              JOIN public.identity_style_revision v ON v.id = i.style_revision_id
              JOIN public.identity_style y ON y.id = v.style_id
              JOIN public.identity_product p ON p.id = y.product_id
             WHERE r.id = NEW.spec_revision_id AND s.subject = 'PRODUCT' AND r.status = 'APPROVED'
               AND r.effective_from <= statement_timestamp() AND (r.effective_to IS NULL OR r.effective_to > statement_timestamp())
               AND (s.product_class_id IS NULL OR s.product_class_id = p.product_type_id)
               FOR SHARE OF r;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'ck_quality_inspection_standard_in_force: the standard is the APPROVED one of the customer of the order, in force now and for this product (DEC-019 Q3)'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        IF NEW.sample_plan_revision_id IS NOT NULL AND (NEW.sample_plan_revision_id IS DISTINCT FROM plan OR NOT EXISTS (
            SELECT 1 FROM public.quality_sample_plan_revision WHERE id = NEW.sample_plan_revision_id AND status = 'APPROVED' FOR SHARE)) THEN
            RAISE EXCEPTION 'ck_quality_inspection_sample_plan_of_standard: the sampling table is the APPROVED one that the standard names'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'SUBMITTED' AND OLD.status = 'DRAFT' THEN
        IF NEW.kind = 'PRODUCT' THEN
            PERFORM public.phase08_lock_batch((SELECT work_batch_id FROM public.production_qc_submission WHERE id = NEW.qc_submission_id));
            SELECT undecided + held INTO open_qty FROM public.phase08_open_quantity(NEW.qc_submission_id);
        ELSE
            SELECT counted_quantity INTO open_qty FROM public.quality_return_reinspection WHERE id = NEW.return_reinspection_id;
        END IF;
        needed := open_qty;
        IF NEW.sample_plan_revision_id IS NOT NULL THEN
            SELECT CASE WHEN count(*) > 0 AND count(*) = count(sample_size) THEN least(max(sample_size), open_qty) ELSE open_qty END INTO needed
              FROM public.quality_sample_plan_rule
             WHERE sample_plan_revision_id = NEW.sample_plan_revision_id AND open_qty >= quantity_from AND (quantity_to IS NULL OR open_qty <= quantity_to);
        END IF;
        IF open_qty < 1 OR NEW.inspected_quantity IS NULL OR NEW.inspected_quantity < needed OR NEW.inspected_quantity > open_qty THEN
            RAISE EXCEPTION 'ck_quality_inspection_quantity: % of % open pieces are inspected, % are needed; without an approved sampling table every piece (DEC-145)',
                NEW.inspected_quantity, open_qty, needed USING ERRCODE = 'check_violation';
        END IF;
        NEW.open_quantity := open_qty;  -- the decision covers at most these pieces (REV-1294)
    END IF;
    IF NEW.status = 'DECIDED' AND public.phase08_worked_on_inspection(NEW.id, NEW.decided_by_id) THEN
        RAISE EXCEPTION 'ck_quality_inspection_decided_by_outsider: nobody decides on an inspection he worked on (P08-INV-11, DEC-143)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_inspection_guard BEFORE INSERT OR UPDATE ON public.quality_inspection
    FOR EACH ROW EXECUTE FUNCTION phase08_inspection_guard();

-- at commit: a decided inspection has its decision, and the state of a return follows its inspections
CREATE FUNCTION phase08_inspection_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    ret uuid := CASE TG_TABLE_NAME WHEN 'quality_inspection' THEN (to_jsonb(NEW) ->> 'return_reinspection_id')::uuid ELSE NEW.id END;
    r record;
    is_open boolean;
    decided boolean;
BEGIN
    IF ret IS NULL THEN
        IF EXISTS (SELECT 1 FROM public.quality_inspection i WHERE i.id = NEW.id AND i.status = 'DECIDED'
                    AND NOT EXISTS (SELECT 1 FROM public.quality_disposition WHERE inspection_id = i.id)) THEN
            RAISE EXCEPTION 'ck_quality_inspection_has_disposition: a decided inspection has exactly one QC decision (P08-INV-05)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NULL;
    END IF;
    SELECT q.state, n.end_kind INTO r FROM public.quality_return_reinspection q JOIN public.quality_return_notice n ON n.id = q.notice_id WHERE q.id = ret;
    is_open := EXISTS (SELECT 1 FROM public.quality_inspection WHERE return_reinspection_id = ret AND status IN ('DRAFT', 'SUBMITTED'));
    decided := EXISTS (SELECT 1 FROM public.quality_return_disposition WHERE return_reinspection_id = ret);
    IF r.state <> (CASE WHEN decided THEN 'DECIDED' WHEN is_open THEN 'IN_INSPECTION' ELSE 'REQUESTED' END)
       OR (is_open AND decided) OR (r.end_kind IS NOT NULL) <> decided
       OR (NOT decided AND EXISTS (SELECT 1 FROM public.quality_inspection WHERE return_reinspection_id = ret AND status = 'DECIDED')) THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_follows_inspection: the state of a return (%) and the end of its notice follow its inspection and its decision', r.state
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_inspection_complete AFTER INSERT OR UPDATE ON public.quality_inspection
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_inspection_complete();
CREATE CONSTRAINT TRIGGER trg_quality_return_reinspection_complete AFTER INSERT OR UPDATE ON public.quality_return_reinspection
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_inspection_complete();

CREATE FUNCTION phase08_measurement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i record;
    c record;
    judged text;
BEGIN
    SELECT status, spec_revision_id INTO i FROM public.quality_inspection WHERE id = NEW.inspection_id FOR SHARE;
    IF i.status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_quality_measurement_draft_only: values are recorded while the inspection is DRAFT (it is %)', i.status
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO c FROM public.quality_spec_characteristic WHERE id = NEW.characteristic_id AND spec_revision_id = i.spec_revision_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ck_quality_measurement_characteristic: the characteristic belongs to the standard of the inspection'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (c.kind = 'MEASURED') <> (NEW.value IS NOT NULL) OR NEW.uom IS DISTINCT FROM c.uom THEN
        RAISE EXCEPTION 'ck_quality_measurement_kind_unit: a % characteristic in % gets that kind of result in that unit', c.kind, c.uom
            USING ERRCODE = 'check_violation';
    END IF;
    judged := CASE WHEN c.kind = 'VISUAL' THEN CASE NEW.visual_result WHEN 'CONFORMING' THEN 'WITHIN' ELSE 'OUTSIDE' END
                   WHEN c.lower IS NULL AND c.upper IS NULL THEN 'NOT_JUDGED'
                   WHEN NEW.value < c.lower OR NEW.value > c.upper THEN 'OUTSIDE' ELSE 'WITHIN' END;
    -- NOT_JUDGED only where the standard gives no limit (REV-1297)
    IF NEW.judgement <> judged THEN
        RAISE EXCEPTION 'ck_quality_measurement_judgement: the judgement follows the limits of the standard (%)', judged
            USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.instrument_calibration = 'NOT_REQUIRED' AND c.instrument_required) OR (
        NEW.instrument_calibration NOT IN ('NOT_REQUIRED', 'NOT_VERIFIED') AND NEW.instrument_calibration <>
            public.phase08_calibration_state(NEW.instrument_id, (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date)) THEN
        RAISE EXCEPTION 'ck_quality_measurement_calibration_true: the calibration state is the one of the register, or NOT_VERIFIED (P08-INV-14)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.supersedes_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_measurement WHERE id = NEW.supersedes_id AND inspection_id = NEW.inspection_id
           AND characteristic_id = NEW.characteristic_id AND sample_no = NEW.sample_no) THEN
        RAISE EXCEPTION 'ck_quality_measurement_supersedes_same: a value replaces one of the same inspection, characteristic and piece'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_measurement_guard BEFORE INSERT ON public.quality_measurement
    FOR EACH ROW EXECUTE FUNCTION phase08_measurement_guard();

CREATE FUNCTION phase08_inspection_defect_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_inspection WHERE id = NEW.inspection_id AND status = 'DRAFT' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_inspection_defect_draft_only: defects are recorded while the inspection is DRAFT'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_defect
                    WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH') AND severity = NEW.severity) THEN
        RAISE EXCEPTION 'ck_quality_inspection_defect_code: an APPROVED defect code for products, with its own severity (N8-2)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.supersedes_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_inspection_defect WHERE id = NEW.supersedes_id AND inspection_id = NEW.inspection_id) THEN
        RAISE EXCEPTION 'ck_quality_inspection_defect_supersedes_same: a row replaces one of the same inspection'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_inspection_defect_guard BEFORE INSERT ON public.quality_inspection_defect
    FOR EACH ROW EXECUTE FUNCTION phase08_inspection_defect_guard();

CREATE FUNCTION phase08_grade_result_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i record;
    whole bigint;
BEGIN
    SELECT n.*, s.is_final_gate, s.submitted_qty, r.counted_quantity INTO i FROM public.quality_inspection n
      LEFT JOIN public.production_qc_submission s ON s.id = n.qc_submission_id
      LEFT JOIN public.quality_return_reinspection r ON r.id = n.return_reinspection_id
     WHERE n.id = NEW.inspection_id FOR NO KEY UPDATE OF n;
    IF (NEW.stage = 'PROPOSED' AND i.status NOT IN ('DRAFT', 'SUBMITTED'))
       OR (NEW.stage = 'FINAL' AND (i.status <> 'DECIDED' OR NEW.recorded_by_id <> i.decided_by_id
            OR EXISTS (SELECT 1 FROM public.quality_disposition WHERE inspection_id = i.id)
            OR EXISTS (SELECT 1 FROM public.quality_return_disposition WHERE inspection_id = i.id))) THEN
        RAISE EXCEPTION 'ck_quality_grade_result_stage: grades are proposed before the decision, and final ones are written by the decider with it (inspection is %)', i.status
            USING ERRCODE = 'check_violation';
    END IF;
    IF i.is_final_gate IS FALSE THEN
        RAISE EXCEPTION 'ck_quality_grade_result_final_gate: only the final gate gives a grade'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.quality_spec_grade_criterion c JOIN public.quality_grade g ON g.id = c.grade_id
         WHERE c.spec_revision_id = i.spec_revision_id AND g.id = NEW.grade_id AND g.status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_quality_grade_result_standard: NO_APPROVED_SPEC, a grade is given only by a criterion of the pinned standard of the customer (DEC-019 Q3)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- REV-1297, interim cautious choice, not an employer decision: one value for every characteristic of the standard, and
    -- no value outside its limits that was not replaced. How many values a characteristic needs is not decided.
    IF NEW.stage = 'FINAL' AND EXISTS (
        SELECT 1 FROM public.quality_spec_characteristic c WHERE c.spec_revision_id = i.spec_revision_id
           AND NOT EXISTS (SELECT 1 FROM public.quality_measurement WHERE inspection_id = i.id AND characteristic_id = c.id)) THEN
        RAISE EXCEPTION 'ck_quality_grade_result_values_complete: a final grade needs a value for every characteristic of the standard'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.stage = 'FINAL' AND EXISTS (
        SELECT 1 FROM public.quality_measurement m WHERE m.inspection_id = i.id AND m.judgement = 'OUTSIDE'
           AND NOT EXISTS (SELECT 1 FROM public.quality_measurement WHERE supersedes_id = m.id)) THEN
        RAISE EXCEPTION 'ck_quality_grade_result_conforming: no final grade while a value is outside the limits; hold the pieces and inspect again'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(quantity), 0) + NEW.quantity INTO whole FROM public.quality_grade_result
     WHERE inspection_id = NEW.inspection_id AND stage = NEW.stage AND proposal_no = NEW.proposal_no;
    IF whole > coalesce(i.submitted_qty, i.counted_quantity) THEN
        RAISE EXCEPTION 'ck_quality_grade_result_quantity: more pieces are graded (%) than there are', whole
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_grade_result_guard BEFORE INSERT ON public.quality_grade_result
    FOR EACH ROW EXECUTE FUNCTION phase08_grade_result_guard();

CREATE FUNCTION phase08_product_evidence_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    insp uuid := coalesce(NEW.inspection_id, (SELECT inspection_id FROM public.quality_inspection_defect WHERE id = NEW.inspection_defect_id));
BEGIN
    IF insp IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.quality_inspection WHERE id = insp AND status = 'DRAFT' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_product_evidence_draft_only: files are added to an inspection while it is DRAFT'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_product_evidence_guard BEFORE INSERT ON public.quality_product_evidence
    FOR EACH ROW EXECUTE FUNCTION phase08_product_evidence_guard();

-- ------------------------------------------------------------------------------------------ QC decision
CREATE FUNCTION phase08_disposition_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    NEW.decided_at := transaction_timestamp();  -- marks the one transaction that writes the decision
    IF NOT EXISTS (SELECT 1 FROM public.quality_inspection WHERE id = NEW.inspection_id AND kind = 'PRODUCT' AND status = 'DECIDED'
                      AND qc_submission_id = NEW.qc_submission_id AND decided_by_id = NEW.decided_by_id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_of_inspection: a decision belongs to a DECIDED product inspection of the submission, by the same person'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM public.phase08_lock_batch((SELECT work_batch_id FROM public.production_qc_submission WHERE id = NEW.qc_submission_id));
    IF NEW.sequence_no <> 1 + (SELECT coalesce(max(sequence_no), 0) FROM public.quality_disposition WHERE qc_submission_id = NEW.qc_submission_id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_next_number: the decisions of a submission are numbered without a gap'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_disposition_guard BEFORE INSERT ON public.quality_disposition
    FOR EACH ROW EXECUTE FUNCTION phase08_disposition_guard();

CREATE FUNCTION phase08_disposition_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d record;
    q record;
    own record;
BEGIN
    -- the insert of the decision holds the order and the batch until the end of this transaction
    SELECT x.*, s.is_final_gate, i.open_quantity, i.serial_id INTO d FROM public.quality_disposition x
      JOIN public.production_qc_submission s ON s.id = x.qc_submission_id JOIN public.quality_inspection i ON i.id = x.inspection_id
     WHERE x.id = NEW.disposition_id;
    IF d.decided_at IS DISTINCT FROM transaction_timestamp() THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_whole: a decision is written whole, in one transaction'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.kind = 'RELEASED' AND (NEW.grade_id IS NOT NULL) <> d.is_final_gate THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_grade_final_gate: a released line has one grade at the final gate and none before it'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.defect_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH')) THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_defect: an APPROVED defect code for products (N8-2)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (public.phase08_critical_seen(d.inspection_id) OR public.phase08_critical_code(NEW.defect_id))
       AND NOT public.phase08_case_covers(NEW.ncr_id, d.serial_id, NULL) THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_case: after a critical defect every line names an open case of this serial (DEC-153)'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO q FROM public.phase08_open_quantity(d.qc_submission_id);
    SELECT coalesce(sum(quantity), 0) AS lines, coalesce(sum(quantity) FILTER (WHERE kind = 'HOLD'), 0) AS held_now,
           coalesce(sum(quantity) FILTER (WHERE grade_id = NEW.grade_id), 0) AS graded
      INTO own FROM public.quality_disposition_line WHERE disposition_id = d.id;
    -- pieces held by this very decision are not a source of it
    IF NEW.quantity > (CASE NEW.source WHEN 'HELD' THEN q.held - own.held_now ELSE q.undecided END) THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_quantity: % pieces, more than its source (%) still has (P08-INV-06)', NEW.quantity, NEW.source
            USING ERRCODE = 'check_violation';
    END IF;
    -- without an approved sampling table every open piece is inspected, so this is DEC-145 as well (REV-1294)
    IF own.lines + NEW.quantity > d.open_quantity THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_inspected: a decision covers at most the pieces that were open when its inspection was submitted (DEC-145)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.grade_id IS NOT NULL AND own.graded + NEW.quantity > (
        SELECT coalesce(sum(quantity), 0) FROM public.quality_grade_result
         WHERE inspection_id = d.inspection_id AND stage = 'FINAL' AND grade_id = NEW.grade_id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_line_final_grade: more pieces are released with this grade than got it'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_disposition_line_guard BEFORE INSERT ON public.quality_disposition_line
    FOR EACH ROW EXECUTE FUNCTION phase08_disposition_line_guard();

CREATE FUNCTION phase08_disposition_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_disposition_line WHERE disposition_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_has_lines: a decision has at least one line' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_disposition_line l WHERE l.disposition_id = NEW.id AND l.grade_id IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM public.quality_release_record WHERE disposition_line_id = l.id)) THEN
        RAISE EXCEPTION 'ck_quality_disposition_released_has_record: every released line of the final gate has its release record (P08-INV-18)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- booked now or never: a decision that was taken back here must not be booked afterwards (REV-1310)
    IF EXISTS (
        SELECT 1 FROM (SELECT kind AS outcome, source, sum(quantity) AS n FROM public.quality_disposition_line WHERE disposition_id = NEW.id GROUP BY 1, 2) a
          FULL JOIN (SELECT outcome, source, sum(qty) AS n FROM public.production_qc_disposition_entry
                      WHERE disposition_id = NEW.id AND qc_submission_id = NEW.qc_submission_id GROUP BY 1, 2) b USING (outcome, source)
         WHERE a.n IS DISTINCT FROM b.n) THEN
        RAISE EXCEPTION 'ck_quality_disposition_booked: Production books the same decision in the same transaction (P08-INV-31)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- a booking that Production took back already is none (REV-1320); together with our own reversal it is
    IF EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal p WHERE p.disposition_id = NEW.id
                  AND NOT EXISTS (SELECT 1 FROM public.quality_disposition_reversal WHERE id = p.reversal_id AND disposition_id = NEW.id)) THEN
        RAISE EXCEPTION 'ck_quality_disposition_booked: Production has taken this decision back already (P08-INV-31)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_disposition_complete AFTER INSERT ON public.quality_disposition
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_disposition_complete();

CREATE FUNCTION phase08_disposition_reversal_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d record;
    own_hold bigint;
    own_held bigint;
BEGIN
    SELECT x.qc_submission_id, x.inspection_id, s.work_batch_id INTO d FROM public.quality_disposition x
      JOIN public.production_qc_submission s ON s.id = x.qc_submission_id WHERE x.id = NEW.disposition_id;
    PERFORM public.phase08_lock_batch(d.work_batch_id);
    IF public.phase08_worked_on_inspection(d.inspection_id, NEW.reversed_by_id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_reversal_by_outsider: who inspected the goods does not take the decision back (P08-INV-11)'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(quantity) FILTER (WHERE kind = 'HOLD'), 0), coalesce(sum(quantity) FILTER (WHERE source = 'HELD'), 0)
      INTO own_hold, own_held FROM public.quality_disposition_line WHERE disposition_id = NEW.disposition_id;
    IF (SELECT held FROM public.phase08_open_quantity(d.qc_submission_id)) - own_hold + own_held < 0 THEN
        RAISE EXCEPTION 'ck_quality_disposition_reversal_held_decided: pieces that this decision held were decided later'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_disposition_reversal_guard BEFORE INSERT ON public.quality_disposition_reversal
    FOR EACH ROW EXECUTE FUNCTION phase08_disposition_reversal_guard();

CREATE FUNCTION phase08_disposition_reversal_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.quality_release_record WHERE disposition_id = NEW.disposition_id AND state <> 'WITHDRAWN') THEN
        RAISE EXCEPTION 'ck_quality_disposition_reversal_withdraws: every release record of the decision is withdrawn with it (P08-INV-24)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_product_evidence WHERE disposition_reversal_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_reversal_evidence: a reversal has evidence' USING ERRCODE = 'check_violation';
    END IF;
    -- Production refuses once the pieces moved on: rework started, next operation, received, replaced (REV-1310)
    IF NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE disposition_id = NEW.disposition_id AND reversal_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_disposition_reversal_booked: Production takes the same decision back in the same transaction, under the id of this reversal (P08-INV-31)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_disposition_reversal_complete AFTER INSERT ON public.quality_disposition_reversal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_disposition_reversal_complete();

-- ------------------------------------------------------------------------------------------ release record
CREATE FUNCTION phase08_release_record_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    src record;
    old_rec record;
    bal record;
    p record;
    spec uuid;
    req uuid;
    used bigint;
BEGIN
    PERFORM public.phase08_lock_batch(NEW.work_batch_id);
    IF TG_OP = 'UPDATE' THEN
        IF NEW.state = 'WITHDRAWN' THEN
            NEW.withdrawn_at := transaction_timestamp();
            IF public.phase08_net_received(NEW.id) <> 0 OR public.phase08_return_holds(NEW.id) THEN
                RAISE EXCEPTION 'ck_quality_release_record_in_use: a record is withdrawn only while nothing is received under it and no return holds it (P08-INV-23)'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF public.phase08_record_named(NEW.id) THEN
                RAISE EXCEPTION 'ck_quality_release_record_named: a returned part, a shipment or a decision on blocked goods names the record, it is not withdrawn (P08-INV-23)'
                    USING ERRCODE = 'check_violation';
            END IF;
            -- interim cautious choice, not an employer decision, until PHASE_09 shows the stock (REV-1290)
            IF NEW.disposition_id IS NULL THEN
                RAISE EXCEPTION 'ck_quality_release_record_receipt_unseen: goods that came back are in the store already, their record is not withdrawn'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF public.phase08_worked_on_inspection(NEW.inspection_id, NEW.withdrawn_by_id) THEN
                RAISE EXCEPTION 'ck_quality_release_record_by_outsider: who inspected the goods does not withdraw their release (P08-INV-11)'
                    USING ERRCODE = 'check_violation';
            END IF;
        ELSIF (NEW.withdrawn_by_id, NEW.withdrawn_at, NEW.withdrawal_reason) IS DISTINCT FROM (NULL, NULL, NULL) THEN
            RAISE EXCEPTION 'ck_quality_release_record_step_columns: the withdrawal is written only by its step' USING ERRCODE = 'restrict_violation';
        END IF;
        IF NEW.closed_for_receipt_quantity <> OLD.closed_for_receipt_quantity THEN
            SELECT * INTO bal FROM public.phase08_record_balance(NEW.id, NULL);
            used := greatest(bal.received, bal.gone) + bal.not_here;
            IF OLD.state <> 'ON_HOLD' OR NEW.state <> 'ON_HOLD' OR NEW.closed_for_receipt_quantity < OLD.closed_for_receipt_quantity
               OR coalesce(bal.received, 0) < 1 OR used + NEW.closed_for_receipt_quantity > NEW.quantity OR public.phase08_return_holds(NEW.id) THEN
                RAISE EXCEPTION 'ck_quality_release_record_closed_for_receipt: only the part of a held record that is not received is closed (% are gone already), and never opened again', used
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        RETURN NEW;
    END IF;

    SELECT w.serial_id, s.work_batch_id, s.uom_id, s.is_final_gate INTO b
      FROM public.production_qc_submission s JOIN public.production_work_batch w ON w.id = s.work_batch_id
      WHERE s.id = NEW.qc_submission_id;
    IF (b.work_batch_id, b.serial_id, b.uom_id, NEW.closed_for_receipt_quantity) IS DISTINCT FROM (NEW.work_batch_id, NEW.serial_id, NEW.uom_code, 0) THEN
        RAISE EXCEPTION 'ck_quality_release_record_batch: batch, serial and unit are those of the submission' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT b.is_final_gate THEN
        RAISE EXCEPTION 'ck_quality_release_record_final_gate: a release record comes only from the final gate (P08-INV-22)' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_worked_on_inspection(NEW.inspection_id, NEW.released_by_id) THEN
        RAISE EXCEPTION 'ck_quality_release_record_by_outsider: who inspected the goods does not release them (P08-INV-11)' USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.origin = 'QC_DISPOSITION' THEN
        SELECT l.kind, l.grade_id, l.quantity, l.deviation_permit_id, d.id, d.inspection_id, d.qc_submission_id, d.decided_by_id INTO src
          FROM public.quality_disposition_line l JOIN public.quality_disposition d ON d.id = l.disposition_id
         WHERE l.id = NEW.disposition_line_id AND d.decided_at = transaction_timestamp();
        IF (src.kind, src.grade_id, src.quantity, src.deviation_permit_id, src.id, src.inspection_id, src.qc_submission_id, src.decided_by_id)
           IS DISTINCT FROM ('RELEASED'::varchar, NEW.grade_id, NEW.quantity, NEW.deviation_permit_id, NEW.disposition_id, NEW.inspection_id, NEW.qc_submission_id, NEW.released_by_id) THEN
            RAISE EXCEPTION 'ck_quality_release_record_as_decided: a record repeats its released line, in the transaction of the decision (P08-INV-18)'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.origin = 'CUSTOMER_RETURN' THEN
        SELECT x.outcome, x.grade_id, x.quantity, x.deviation_permit_id, d.inspection_id, d.decided_by_id, q.return_id, o.work_batch_id, o.qc_submission_id,
               CASE q.origin WHEN 'RECEIPT_ENTRY_ERROR' THEN o.disposition_id END AS disposition_id INTO src
          FROM public.quality_return_disposition_part x JOIN public.quality_return_disposition d ON d.id = x.return_disposition_id
          JOIN public.quality_return_reinspection q ON q.id = d.return_reinspection_id JOIN public.quality_release_record o ON o.id = x.original_release_record_id
         WHERE x.id = NEW.return_part_id AND d.decided_at = transaction_timestamp();
        IF (src.outcome, src.grade_id, src.quantity, src.deviation_permit_id, src.inspection_id, src.decided_by_id, src.return_id, src.work_batch_id, src.qc_submission_id, src.disposition_id)
           IS DISTINCT FROM ('RELEASED'::varchar, NEW.grade_id, NEW.quantity, NEW.deviation_permit_id, NEW.inspection_id, NEW.released_by_id, NEW.customer_return_id, NEW.work_batch_id, NEW.qc_submission_id, NEW.disposition_id) THEN
            RAISE EXCEPTION 'ck_quality_release_record_as_decided: a record repeats its released part and the batch of the original record; the original decision only after a wrong receipt (discovery 4.2c)'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSE
        SELECT * INTO old_rec FROM public.quality_release_record WHERE id = NEW.replaces_id FOR NO KEY UPDATE;
        IF (old_rec.work_batch_id, old_rec.qc_submission_id, old_rec.inspection_id, old_rec.disposition_id, old_rec.customer_return_id)
           IS DISTINCT FROM (NEW.work_batch_id, NEW.qc_submission_id, NEW.inspection_id, NEW.disposition_id, NEW.customer_return_id)
           OR EXISTS (SELECT 1 FROM public.quality_disposition_reversal WHERE disposition_id = NEW.disposition_id) THEN
            RAISE EXCEPTION 'ck_quality_release_record_correction_same_goods: a correction keeps batch, submission, inspection, decision and return of the record it replaces, and the decision stands'
                USING ERRCODE = 'check_violation';
        END IF;
        -- interim cautious choice, not an employer decision: a higher grade needs a new inspection
        IF (SELECT rank FROM public.quality_grade WHERE id = NEW.grade_id) < (SELECT rank FROM public.quality_grade WHERE id = old_rec.grade_id) THEN
            RAISE EXCEPTION 'ck_quality_release_record_correction_not_higher: a correction never gives a higher grade; the goods are inspected again'
                USING ERRCODE = 'check_violation';
        END IF;
        -- a record withdrawn alone is corrected later, whole (REV-1299)
        SELECT coalesce(sum(quantity), 0) + NEW.quantity INTO used FROM public.quality_release_record WHERE replaces_id = NEW.replaces_id;
        IF used > (CASE WHEN old_rec.state = 'WITHDRAWN' THEN old_rec.quantity
                       WHEN old_rec.state = 'ON_HOLD' THEN old_rec.closed_for_receipt_quantity ELSE 0 END) THEN
            RAISE EXCEPTION 'ck_quality_release_record_correction_quantity: a correction covers what is withdrawn or closed for receipt, never more (P08-INV-17)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    SELECT spec_revision_id INTO spec FROM public.quality_inspection WHERE id = NEW.inspection_id;
    IF NOT EXISTS (SELECT 1 FROM public.quality_spec_grade_criterion c JOIN public.quality_grade g ON g.id = c.grade_id
                    WHERE c.spec_revision_id = spec AND g.id = NEW.grade_id AND g.applies_to = 'PRODUCT' AND g.status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_quality_release_record_standard: NO_APPROVED_SPEC, the grade is an APPROVED one that the pinned standard of the customer names (DEC-019 Q3)'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT grade_id INTO req FROM public.phase08_required_grade(NEW.serial_id);
    IF req IS NULL THEN
        RAISE EXCEPTION 'ck_quality_release_record_required_grade: the order requires no approved product grade, so nothing can be compared (P08-INV-04)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (SELECT rank FROM public.quality_grade WHERE id = NEW.grade_id) <= (SELECT rank FROM public.quality_grade WHERE id = req) THEN
        IF NEW.deviation_permit_id IS NOT NULL THEN
            RAISE EXCEPTION 'ck_quality_release_record_permit_not_needed: the same or a higher grade names no permit (DEC-019 Q1)' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.deviation_permit_id IS NULL THEN
        RAISE EXCEPTION 'ck_quality_release_record_permit_named: DEVIATION_PERMIT_NOT_NAMED, a lower grade names its permit (DEC-019 Q6)' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO p FROM public.quality_deviation_permit WHERE id = NEW.deviation_permit_id FOR NO KEY UPDATE;
    IF NOT public.phase08_permit_fits(NEW) THEN
        RAISE EXCEPTION 'ck_quality_release_record_permit_matches: the permit is in force and names exactly this serial, unit, required and actual grade, standard and package (P08-INV-12)'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(r.quantity - (SELECT coalesce(sum(u.quantity), 0) FROM public.quality_deviation_permit_use u
                                       WHERE u.release_record_id = r.id AND u.entry_kind = 'GIVE_BACK')), 0) INTO used
      FROM public.quality_release_record r WHERE r.deviation_permit_id = p.id AND r.state <> 'WITHDRAWN';
    IF used + NEW.quantity > p.quantity THEN
        RAISE EXCEPTION 'ck_quality_release_record_permit_quantity: DEVIATION_QUANTITY_EXCEEDED, % pieces are left on the permit (P08-INV-20)', p.quantity - used
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_release_record_guard BEFORE INSERT OR UPDATE ON public.quality_release_record
    FOR EACH ROW EXECUTE FUNCTION phase08_release_record_guard();

-- at commit. ON_HOLD <=> an ACTIVE hold; corrections replace exactly what was withdrawn or closed, with evidence
CREATE FUNCTION phase08_release_record_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    -- a correction that is written later completes the record it replaces (REV-1299)
    recs uuid[] := CASE TG_TABLE_NAME WHEN 'quality_product_hold' THEN ARRAY[(to_jsonb(NEW) ->> 'release_record_id')::uuid]
                                      ELSE ARRAY[NEW.id, (to_jsonb(NEW) ->> 'replaces_id')::uuid] END;
    r record;
    replaced bigint;
BEGIN
    FOR r IN SELECT * FROM public.quality_release_record WHERE id = ANY (recs) LOOP
        IF (r.state = 'ON_HOLD') <> EXISTS (SELECT 1 FROM public.quality_product_hold WHERE release_record_id = r.id AND status = 'ACTIVE') THEN
            RAISE EXCEPTION 'ck_quality_release_record_hold_matches: a record is ON_HOLD exactly while it has an ACTIVE hold (it is %)', r.state
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT coalesce(sum(quantity), 0) INTO replaced FROM public.quality_release_record WHERE replaces_id = r.id;
        IF (CASE WHEN r.state = 'WITHDRAWN' THEN replaced NOT IN (0, r.quantity) ELSE replaced <> r.closed_for_receipt_quantity END) THEN
            RAISE EXCEPTION 'ck_quality_release_record_correction_whole: the corrections (%) replace the whole withdrawn or closed quantity (P08-INV-17)', replaced
                USING ERRCODE = 'check_violation';
        END IF;
        IF replaced > 0 AND NOT EXISTS (SELECT 1 FROM public.quality_product_evidence WHERE release_record_id = r.id) THEN
            RAISE EXCEPTION 'ck_quality_release_record_correction_evidence: a correction has evidence' USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_release_record_complete AFTER INSERT OR UPDATE ON public.quality_release_record
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_release_record_complete();
CREATE CONSTRAINT TRIGGER trg_quality_product_hold_complete AFTER INSERT OR UPDATE ON public.quality_product_hold
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_release_record_complete();

CREATE FUNCTION phase08_product_hold_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
    insp uuid;
BEGIN
    SELECT state, inspection_id INTO st, insp FROM public.quality_release_record WHERE id = NEW.release_record_id FOR NO KEY UPDATE;
    IF TG_OP = 'INSERT' THEN
        IF st = 'WITHDRAWN' THEN
            RAISE EXCEPTION 'ck_quality_product_hold_record_open: a withdrawn record is not held' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- interim cautious choice, not an employer decision (REV-1296)
    IF NEW.status = 'RELEASED' AND public.phase08_worked_on_inspection(insp, NEW.released_by_id) THEN
        RAISE EXCEPTION 'ck_quality_product_hold_released_by_outsider: who inspected the goods does not lift their hold (P08-INV-11)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- interim cautious choice (REV-1341): one person alone never makes blocked pieces usable again
    IF NEW.status = 'RELEASED' AND EXISTS (
        SELECT 1 FROM public.quality_blocked_goods_disposition WHERE product_hold_id = NEW.id AND ended_by_id = NEW.released_by_id) THEN
        RAISE EXCEPTION 'ck_quality_product_hold_released_by_ender: who ended a decision on blocked goods does not lift their hold (P08-INV-25)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status <> 'ACTIVE' AND EXISTS (
        SELECT 1 FROM public.quality_blocked_goods_disposition WHERE release_record_id = NEW.release_record_id AND state = 'OPEN') THEN
        RAISE EXCEPTION 'ck_quality_product_hold_blocked_open: BLOCKED_GOODS_STILL_OPEN, the hold stays while blocked goods are not posted out (P08-INV-25)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- the wrongly graded goods are counted and decided while their release is held (P08-INV-23)
    IF NEW.status = 'RELEASED' AND public.phase08_wrong_grade_open(NEW.release_record_id) THEN
        RAISE EXCEPTION 'ck_quality_product_hold_graded_return_open: GRADED_RETURN_STILL_OPEN, the hold stays until the return for a wrong grade is decided'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status <> 'ACTIVE' AND (NEW.status = 'RECORD_WITHDRAWN') <> (st = 'WITHDRAWN') THEN
        RAISE EXCEPTION 'ck_quality_product_hold_end_kind: a hold ends with its record exactly when that is withdrawn' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_product_hold_guard BEFORE INSERT OR UPDATE ON public.quality_product_hold
    FOR EACH ROW EXECUTE FUNCTION phase08_product_hold_guard();

-- ------------------------------------------------------------------------------------------ permit use
CREATE FUNCTION phase08_permit_use_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r public.quality_release_record;
    bal record;
    source text;
    counted bigint;
    no_permit_needed boolean;
BEGIN
    SELECT * INTO r FROM public.quality_release_record WHERE id = NEW.release_record_id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.quality_deviation_permit WHERE id = NEW.permit_id FOR NO KEY UPDATE;
    IF r.deviation_permit_id IS DISTINCT FROM NEW.permit_id THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_use_named: a record uses only the permit it names' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.entry_kind = 'USE' THEN
        -- The order may ask for a lower grade by now. The shipment is booked all the same: it is the only trace of the
        -- shipped pieces of this record, and without it they could never come back (REV-1313).
        SELECT EXISTS (SELECT 1 FROM public.phase08_required_grade(r.serial_id) o JOIN public.quality_grade w ON w.id = o.grade_id
                         JOIN public.quality_grade g ON g.id = r.grade_id WHERE g.rank <= w.rank) INTO no_permit_needed;
        IF r.state <> 'ACTIVE' OR NOT (no_permit_needed OR public.phase08_permit_fits(r)) THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_use_in_force: only an ACTIVE record is shipped, under a permit that is in force and fits what the order requires now, or the grade needs none any more (P08-INV-08, -12)'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT * INTO bal FROM public.phase08_record_balance(r.id, NULL);
        IF bal.gone - greatest(bal.shipped, bal.sent_back) + bal.shipped + NEW.quantity + bal.not_here > r.quantity - r.closed_for_receipt_quantity THEN
            RAISE EXCEPTION 'ck_quality_deviation_permit_use_quantity: more is shipped than the record still has (P08-INV-20)' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- the parts themselves are limited by phase08_return_part_guard
    SELECT origin INTO source FROM public.quality_return_reinspection WHERE id = NEW.return_reinspection_id;
    SELECT sum(t.quantity) INTO counted FROM public.quality_return_disposition d JOIN public.quality_return_disposition_part t ON t.return_disposition_id = d.id
     WHERE d.return_reinspection_id = NEW.return_reinspection_id AND t.original_release_record_id = r.id AND d.decided_at = transaction_timestamp();
    IF source NOT IN ('DISPATCH_ENTRY_ERROR', 'RECEIPT_ENTRY_ERROR', 'GRADE_ERROR') OR NEW.quantity IS DISTINCT FROM counted THEN
        RAISE EXCEPTION 'ck_quality_deviation_permit_use_give_back: given back is exactly what our decision on a wrong entry counted under the record (discovery 4.2b)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_deviation_permit_use_guard BEFORE INSERT ON public.quality_deviation_permit_use
    FOR EACH ROW EXECUTE FUNCTION phase08_permit_use_guard();

-- ------------------------------------------------------------------------------------------ returns
CREATE FUNCTION phase08_return_notice_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.ended_at IS NOT NULL THEN
            RAISE EXCEPTION 'ck_quality_return_notice_starts_open: a notice starts open' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.ended_at IS NOT NULL THEN
        RAISE EXCEPTION 'ck_quality_return_notice_ends_once: an ended notice does not change' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.end_kind = 'COUNT_ZERO' AND EXISTS (SELECT 1 FROM public.quality_return_reinspection WHERE notice_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_return_notice_count_zero: a notice with a request ends with our decision' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.end_kind = 'DECIDED' AND NOT EXISTS (SELECT 1 FROM public.quality_return_reinspection q JOIN public.quality_return_disposition d
           ON d.return_reinspection_id = q.id WHERE q.notice_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_return_notice_decided: our decision is not there yet' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_return_notice_guard BEFORE INSERT OR UPDATE ON public.quality_return_notice
    FOR EACH ROW EXECUTE FUNCTION phase08_return_notice_guard();

CREATE FUNCTION phase08_return_notice_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_return_notice_record WHERE notice_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_quality_return_notice_has_record: a notice names at least one release record' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_return_notice_complete AFTER INSERT ON public.quality_return_notice
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_return_notice_complete();

CREATE FUNCTION phase08_return_notice_record_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n record;
BEGIN
    -- the row lock of the record: a withdrawal that waits sees this notice, and the other way round (P08-INV-23)
    SELECT serial_id, uom_code, ended_at INTO n FROM public.quality_return_notice WHERE id = NEW.notice_id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.quality_release_record
      WHERE id = NEW.release_record_id AND serial_id = n.serial_id AND uom_code = n.uom_code AND state <> 'WITHDRAWN' FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ck_quality_return_notice_record_fits: a record of the same serial and unit that is not withdrawn' USING ERRCODE = 'check_violation';
    END IF;
    IF n.ended_at IS NOT NULL OR EXISTS (SELECT 1 FROM public.quality_return_reinspection WHERE notice_id = NEW.notice_id) THEN
        RAISE EXCEPTION 'ck_quality_return_notice_record_before_request: the records are named before the request' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_return_notice_record_guard BEFORE INSERT ON public.quality_return_notice_record
    FOR EACH ROW EXECUTE FUNCTION phase08_return_notice_record_guard();

-- The returns of one shipment line are counted one after the other (REV-1360). After the batches and the notice, before
-- the release records and permits.
CREATE FUNCTION phase08_lock_shipment_line(p_line uuid) RETURNS void
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT pg_advisory_xact_lock(hashtextextended('phase08:shipment_line:' || p_line::text, 0)) WHERE p_line IS NOT NULL
$fn$;

-- REV-1360, the one place of this rule, read by the services too: do the returns of the line ask for more than left on it?
-- A list says GROSS what left under each record. An undecided return is its whole count, somewhere in the records of its
-- list; a decided one is its parts, each under its record. For the records of every list, and for all of them together:
-- what must lie there never exceeds what left there. p_own and p_counted: a request that is not written yet. p_return
-- and p_parts ({record: pieces}): a decision that is not written yet.
CREATE FUNCTION phase08_line_exceeded(p_line uuid, p_own jsonb, p_counted integer, p_return uuid, p_parts jsonb) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH q AS (
        SELECT r.id, r.shipped_quantities AS list, r.counted_quantity AS n, d.id AS decision
          FROM public.quality_return_reinspection r LEFT JOIN public.quality_return_disposition d ON d.return_reinspection_id = r.id
         WHERE r.shipment_line_id = p_line
        UNION ALL SELECT NULL, p_own, p_counted, NULL WHERE p_own IS NOT NULL
    ), gross AS (
        SELECT e.key, max(e.value::int) AS n FROM q, jsonb_each_text(q.list) e GROUP BY e.key
    ), sets AS (
        SELECT ARRAY(SELECT jsonb_object_keys(q.list)) AS keys FROM q
        UNION SELECT array_agg(key) FROM gross
    ), items AS (
        SELECT ARRAY(SELECT jsonb_object_keys(q.list)) AS keys, q.n FROM q WHERE q.decision IS NULL AND (p_return IS NULL OR q.id IS DISTINCT FROM p_return)
        UNION ALL SELECT ARRAY[x.original_release_record_id::text], x.quantity
          FROM q JOIN public.quality_return_disposition_part x ON x.return_disposition_id = q.decision
        UNION ALL SELECT ARRAY[e.key], e.value::int FROM jsonb_each_text(p_parts) e
    )
    SELECT EXISTS (SELECT 1 FROM sets s WHERE (SELECT coalesce(sum(i.n), 0) FROM items i WHERE i.keys <@ s.keys)
                                            > (SELECT coalesce(sum(g.n), 0) FROM gross g WHERE g.key = ANY (s.keys)))
$fn$;

CREATE FUNCTION phase08_return_reinspection_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n record;
    named uuid[];
BEGIN
    -- the batches first: a receipt that is being taken back is over before the count, or comes after it (REV-1313)
    PERFORM public.phase08_lock_batches(ARRAY(
        SELECT r.work_batch_id FROM public.quality_return_notice_record x JOIN public.quality_release_record r ON r.id = x.release_record_id
         WHERE x.notice_id = NEW.notice_id));
    SELECT * INTO n FROM public.quality_return_notice WHERE id = NEW.notice_id FOR NO KEY UPDATE;
    IF n.ended_at IS NOT NULL OR (n.return_id, n.serial_id, n.uom_code, n.receipt_id) IS DISTINCT FROM (NEW.return_id, NEW.serial_id, NEW.uom_code, NEW.receipt_id) THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_as_noticed: return, serial, unit and receipt are those of its open notice' USING ERRCODE = 'check_violation';
    END IF;
    named := ARRAY(SELECT release_record_id FROM public.quality_return_notice_record WHERE notice_id = NEW.notice_id ORDER BY 1);
    PERFORM public.phase08_lock_shipment_line(NEW.shipment_line_id);
    PERFORM 1 FROM public.quality_release_record WHERE id = ANY (named) ORDER BY id FOR NO KEY UPDATE;
    -- interim cautious choice, not an employer decision: refused until the difference is settled (REV-1291)
    IF NEW.counted_quantity > n.received_quantity THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_noticed: more is counted than the notice says' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.origin = 'GRADE_ERROR' AND (named <> ARRAY[NEW.graded_release_record_id] OR NOT EXISTS (
        SELECT 1 FROM public.quality_release_record WHERE id = NEW.graded_release_record_id AND state = 'ON_HOLD')) THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_grade_error: the wrongly graded record is the only one and is held' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.origin = 'RECEIPT_ENTRY_ERROR' AND (cardinality(named) <> 1 OR NOT EXISTS (
        SELECT 1 FROM public.production_fg_receipt
         WHERE receipt_id = NEW.receipt_id AND qc_release_id = named[1] AND reversal_id IS NOT NULL AND qty >= NEW.counted_quantity)) THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_receipt: the receipt of the only named record is taken back, and covers the counted pieces' USING ERRCODE = 'check_violation';
    END IF;
    -- what was shipped under each record, fixed by PHASE_09 with the request; a record that is not listed shipped nothing
    IF NEW.shipped_quantities IS NOT NULL THEN
        IF jsonb_typeof(NEW.shipped_quantities) <> 'object' THEN
            RAISE EXCEPTION 'ck_quality_return_reinspection_shipped: a list of release records with their shipped quantity' USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM jsonb_each_text(NEW.shipped_quantities) e LEFT JOIN public.quality_release_record r ON r.id = ANY (named) AND r.id::text = e.key
                    WHERE CASE WHEN r.id IS NOT NULL AND e.value ~ '^[1-9][0-9]{0,8}$' THEN e.value::int > r.quantity ELSE true END) THEN
            RAISE EXCEPTION 'ck_quality_return_reinspection_shipped: whole pieces under a record of the notice, at most those of the record' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.counted_quantity > (SELECT coalesce(sum(e.value::int), 0) FROM jsonb_each_text(NEW.shipped_quantities) e) THEN
            RAISE EXCEPTION 'ck_quality_return_reinspection_shipped_sum: more is counted than was shipped' USING ERRCODE = 'check_violation';
        END IF;
        -- the numbers are GROSS and belong to the line, not to the return (REV-1360)
        IF EXISTS (SELECT 1 FROM public.quality_return_reinspection o, jsonb_each_text(NEW.shipped_quantities) e
                    WHERE o.shipment_line_id = NEW.shipment_line_id AND o.shipped_quantities ->> e.key <> e.value) THEN
            RAISE EXCEPTION 'ck_quality_return_reinspection_line_gross: an earlier return of this shipment line says another gross number for the same record' USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase08_line_exceeded(NEW.shipment_line_id, NEW.shipped_quantities, NEW.counted_quantity, NULL, NULL) THEN
            RAISE EXCEPTION 'ck_quality_return_reinspection_line_sum: all returns of this shipment line together count more than was shipped' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.counted_quantity > (SELECT sum(public.phase08_returnable(x, NEW.origin, NEW.notice_id, NULL)) FROM unnest(named) x) THEN
        RAISE EXCEPTION 'ck_quality_return_reinspection_counted: more is counted than can come back under the named records' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_return_reinspection_guard BEFORE INSERT ON public.quality_return_reinspection
    FOR EACH ROW EXECUTE FUNCTION phase08_return_reinspection_guard();

CREATE FUNCTION phase08_return_disposition_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    NEW.decided_at := transaction_timestamp();  -- marks the one transaction that writes the decision
    IF NOT EXISTS (SELECT 1 FROM public.quality_inspection WHERE id = NEW.inspection_id AND kind = 'RETURN' AND status = 'DECIDED'
                      AND return_reinspection_id = NEW.return_reinspection_id AND decided_by_id = NEW.decided_by_id) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_of_inspection: a decision belongs to the DECIDED inspection of its return, by the same person'
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_critical_seen(NEW.inspection_id) AND NOT public.phase08_case_covers(
        NEW.ncr_id, (SELECT serial_id FROM public.quality_inspection WHERE id = NEW.inspection_id), NULL) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_case: after a critical defect the decision names an open case of this serial (DEC-153)'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM public.phase08_lock_batches(ARRAY(
        SELECT DISTINCT r.work_batch_id FROM public.quality_return_reinspection q JOIN public.quality_return_notice_record x ON x.notice_id = q.notice_id
          JOIN public.quality_release_record r ON r.id = x.release_record_id WHERE q.id = NEW.return_reinspection_id));
    PERFORM public.phase08_lock_shipment_line((SELECT shipment_line_id FROM public.quality_return_reinspection WHERE id = NEW.return_reinspection_id));
    PERFORM 1 FROM public.quality_release_record WHERE id IN (
        SELECT x.release_record_id FROM public.quality_return_reinspection q JOIN public.quality_return_notice_record x ON x.notice_id = q.notice_id
         WHERE q.id = NEW.return_reinspection_id) ORDER BY id FOR NO KEY UPDATE;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_return_disposition_guard BEFORE INSERT ON public.quality_return_disposition
    FOR EACH ROW EXECUTE FUNCTION phase08_return_disposition_guard();

CREATE FUNCTION phase08_return_part_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d record;
BEGIN
    SELECT x.id, x.decided_at, x.inspection_id, x.ncr_id, q.serial_id, q.notice_id, q.origin, q.shipment_line_id, q.shipped_quantities, q.created_at AS counted_at INTO d FROM public.quality_return_disposition x
      JOIN public.quality_return_reinspection q ON q.id = x.return_reinspection_id WHERE x.id = NEW.return_disposition_id;
    IF d.decided_at IS DISTINCT FROM transaction_timestamp() THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_whole: a decision is written whole, in one transaction' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_return_notice_record WHERE notice_id = d.notice_id AND release_record_id = NEW.original_release_record_id) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_original: a part names a record of its return' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.defect_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH')) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_defect: an APPROVED defect code for products (N8-2)' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_critical_code(NEW.defect_id) AND NOT public.phase08_case_covers(d.ncr_id, d.serial_id, NULL) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_case: after a critical defect the decision names an open case of this serial (DEC-153)' USING ERRCODE = 'check_violation';
    END IF;
    -- a piece leaves a record once: it comes back under another record or not at all
    IF NEW.quantity > public.phase08_returnable(NEW.original_release_record_id, d.origin, d.notice_id, d.counted_at) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_of_record: a record gets back at most what was received or shipped under it and is not gone already' USING ERRCODE = 'check_violation';
    END IF;
    -- over every return of the shipment line, because the number is GROSS (REV-1360)
    IF d.shipped_quantities IS NOT NULL AND NEW.quantity + (
        SELECT coalesce(sum(x.quantity), 0) FROM public.quality_return_disposition_part x
          JOIN public.quality_return_disposition o ON o.id = x.return_disposition_id
          JOIN public.quality_return_reinspection q ON q.id = o.return_reinspection_id
         WHERE q.shipment_line_id = d.shipment_line_id AND x.original_release_record_id = NEW.original_release_record_id)
        > coalesce((d.shipped_quantities ->> NEW.original_release_record_id::text)::int, 0) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_shipped: a record gets back at most what was shipped under it' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.grade_id IS NOT NULL AND NEW.quantity + (
        SELECT coalesce(sum(quantity), 0) FROM public.quality_return_disposition_part WHERE return_disposition_id = d.id AND grade_id = NEW.grade_id) > (
        SELECT coalesce(sum(quantity), 0) FROM public.quality_grade_result WHERE inspection_id = d.inspection_id AND stage = 'FINAL' AND grade_id = NEW.grade_id) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_part_final_grade: more pieces are released with this grade than got it' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_return_disposition_part_guard BEFORE INSERT ON public.quality_return_disposition_part
    FOR EACH ROW EXECUTE FUNCTION phase08_return_part_guard();

CREATE FUNCTION phase08_return_disposition_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    q record;
BEGIN
    SELECT * INTO q FROM public.quality_return_reinspection WHERE id = NEW.return_reinspection_id;
    IF (SELECT coalesce(sum(quantity), 0) FROM public.quality_return_disposition_part WHERE return_disposition_id = NEW.id) <> q.counted_quantity THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_sum: the parts sum to the counted quantity (P08-INV-21)' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_line_exceeded(q.shipment_line_id, NULL, NULL, NULL, NULL) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_line_sum: an open return of this shipment line needs pieces that this decision gives away' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_return_disposition_part x WHERE x.return_disposition_id = NEW.id AND x.outcome = 'RELEASED'
                  AND NOT EXISTS (SELECT 1 FROM public.quality_release_record WHERE return_part_id = x.id)) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_released_has_record: every released part has its release record (P08-INV-18)' USING ERRCODE = 'check_violation';
    END IF;
    IF q.origin IN ('DISPATCH_ENTRY_ERROR', 'RECEIPT_ENTRY_ERROR', 'GRADE_ERROR') AND EXISTS (
        SELECT 1 FROM public.quality_return_disposition_part x JOIN public.quality_release_record r ON r.id = x.original_release_record_id
         WHERE x.return_disposition_id = NEW.id AND r.deviation_permit_id IS NOT NULL AND NOT EXISTS (
               SELECT 1 FROM public.quality_deviation_permit_use WHERE release_record_id = r.id AND return_reinspection_id = q.id)) THEN
        RAISE EXCEPTION 'ck_quality_return_disposition_gives_back: a wrong entry gives the counted pieces back to the permit of the record (discovery 4.2b)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_return_disposition_complete AFTER INSERT ON public.quality_return_disposition
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_return_disposition_complete();

-- ------------------------------------------------------------------------------------------ blocked goods
CREATE FUNCTION phase08_blocked_goods_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.issued_quantity < OLD.issued_quantity THEN
            RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_issued_grows: posted goods are not taken back here' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state = 'ENDED' THEN  -- REV-1341: ends the rest, books nothing
            IF NEW.issued_quantity <> OLD.issued_quantity THEN
                RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_ended_books_nothing: the end of a decision posts no goods' USING ERRCODE = 'check_violation';
            END IF;
            IF public.phase08_worked_on_inspection((SELECT inspection_id FROM public.quality_release_record WHERE id = NEW.release_record_id), NEW.ended_by_id) THEN
                RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_by_outsider: who inspected the goods does not decide on them (P08-INV-11)' USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        RETURN NEW;
    END IF;
    SELECT * INTO r FROM public.quality_release_record WHERE id = NEW.release_record_id FOR NO KEY UPDATE;
    IF NOT EXISTS (SELECT 1 FROM public.quality_product_hold WHERE id = NEW.product_hold_id AND release_record_id = NEW.release_record_id AND status = 'ACTIVE') THEN
        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_held: the goods are under an ACTIVE hold of the same record (P08-INV-25)' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_worked_on_inspection(r.inspection_id, NEW.decided_by_id) THEN
        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_by_outsider: who inspected the goods does not decide on them (P08-INV-11)' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.defect_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH')) THEN
        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_defect: an APPROVED defect code for products (N8-2)' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_critical_code(NEW.defect_id) AND NOT public.phase08_case_covers(NEW.ncr_id, r.serial_id, NULL) THEN
        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_case: after a critical defect the decision names an open case of this serial (DEC-153)' USING ERRCODE = 'check_violation';
    END IF;
    -- received and not gone, as after a wrong grade: pieces that are not in the store cannot leave it (REV-1332)
    IF NEW.quantity > public.phase08_returnable(r.id, 'GRADE_ERROR', NULL, statement_timestamp()) THEN
        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_quantity: at most the received pieces that are not blocked, returned or shipped already' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_blocked_goods_disposition_guard BEFORE INSERT OR UPDATE ON public.quality_blocked_goods_disposition
    FOR EACH ROW EXECUTE FUNCTION phase08_blocked_goods_guard();
"""


def _reverse_functions() -> str:
    """Every trigger and function of FUNCTIONS_SQL, dropped in the opposite order."""
    drops = []
    for line in FUNCTIONS_SQL.splitlines():
        words = line.split()
        if line.startswith("CREATE FUNCTION"):
            name = words[2].split("(")[0]
            args = line.split("(", 1)[1].split(")")[0]
            types = [a.split()[1] for a in args.split(", ") if a and not a.startswith("OUT ")]
            drops.append(f"DROP FUNCTION IF EXISTS {name}({', '.join(types)});")
        elif line.startswith(("CREATE TRIGGER", "CREATE CONSTRAINT TRIGGER")):
            name = words[words.index("TRIGGER") + 1]
            drops.append(f"DROP TRIGGER IF EXISTS {name} ON {words[words.index('ON') + 1]};")
    return "\n".join(reversed(drops))


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PRODUCT_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PRODUCT_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0804_phase08_product_quality"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=_reverse_functions()),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
