"""PHASE_09 / 09.2 part B1 (WORK-AHEAD): database guards of the finished goods stock (reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5, 6 and 7.4;
chosen readings: docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 27. Conventions and helpers of 0901.

1. **Receipt** (INV-09-02, -03, -13). Order of the writes in ONE transaction: Production's receipt first
   (``apply_fg_receipt``, table ``production_fg_receipt``), then ``fg_receipt`` with the same id, then its RECEIPT entry.
   So the row of Production is proved here when ours is written, and phase08_record_balance counts this receipt already:
   the guard compares the sums *including* it and never adds it again. Refused: a release that is not ACTIVE, goods of a
   return, another serial, batch or unit, a place that is not ACTIVE STORAGE, more than the release still has.
   At commit: the RECEIPT entry exists, Production has not taken the receipt back, and a final count that leaves
   pieces missing has an OPEN discrepancy (DEC-126).
2. **Discrepancy**: its quantities are those of the release and its receipts, resolved by somebody who counted none of
   them. RECEIPT_RETURNED is closed until part B2.
3. **Ledger**: append-only. **Part B1 refuses every kind that needs a pick, a departure, a return or an issue**
   (``phase09_unproven_ledger_kind_closed``). An INSERT locks the release, checks its origin and writes the balance.
4. **Balance**: only the ledger trigger writes it, only with the exact sum of the ledger. ``picked_qty`` stays 0 until
   part B2 (``phase09_unproven_pick_closed``).
5. **INV-09-02**: ``phase09_entered`` (receipts + count surplus - count shortages) stays within the quantity of the
   release without the part closed for receipt. A surplus only puts back what counts took out before (REV-0971).
6. **Count**: blind; the submit writes the expected quantities; decided by a person who neither started, submitted nor
   counted it; not approved when the stock changed since the submit; at commit every difference is posted.
7. **Location**: not retired while it holds stock.

Part B2 replaces with CREATE OR REPLACE: the three ``phase09_unproven_*_closed`` functions, ``phase09_entered``
(returned goods), ``phase09_stock_ledger_guard`` / ``_post`` (goods under a return, the pick) and
``phase09_receipt_discrepancy_guard`` (returned receipts).

Lock order: work order, batch, QC release, deviation permit, location, stock balance; several rows of one kind in id order.
Work order and batch are locked by Production's receipt. A command over several releases locks them first in id order;
otherwise a deadlock error is possible, never a wrong sum. Sums need READ COMMITTED; other levels are refused.

Tables of other phases are read and locked, never written. Frozen data: this file must not import application code
(only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

APPEND_ONLY = ("fg_stock_ledger",)
NO_DELETE = ("fg_receipt", "fg_receipt_discrepancy", "fg_count", "fg_count_line", "fg_stock_balance")
STOCK_TABLES = (*NO_DELETE, *APPEND_ONLY)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("fg_receipt_discrepancy", "state"): (">OPEN", "OPEN>RESOLVED"),
    ("fg_count", "state"): (">OPEN", "OPEN>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED"),
}
TERMINAL = {
    "fg_receipt_discrepancy": ("state", "RESOLVED"),
    "fg_count": ("state", "APPROVED", "REJECTED"),
}
IMMUTABLE = {
    "fg_receipt": (
        "id",
        "receipt_no",
        "qc_release_id",
        "serial_id",
        "work_batch_id",
        "counted_qty",
        "final_count",
        "location_id",
        "counted_by_id",
        "counted_at",
        "created_by_id",
    ),
    "fg_receipt_discrepancy": (
        "id",
        "qc_release_id",
        "released_qty",
        "counted_qty",
        "counted_by_id",
        "created_by_id",
    ),
    "fg_count": ("id", "count_no", "location_id", "blind", "created_by_id"),
    "fg_count_line": ("id", "count_id", "qc_release_id", "serial_id", "counted_by_id", "created_by_id"),
    "fg_stock_balance": ("id", "serial_id", "qc_release_id", "location_id", "created_by_id"),
}
# table -> (state column, {column of a step: target states that may write it})
STEPS: dict[str, tuple[str, dict[str, str]]] = {
    "fg_receipt_discrepancy": (
        "state",
        {c: "RESOLVED" for c in ("resolution", "reason", "resolved_by_id", "resolved_at")},
    ),
    "fg_count": (
        "state",
        {
            "submitted_by_id": "SUBMITTED",
            "submitted_at": "SUBMITTED",
            "decided_by_id": "APPROVED,REJECTED",
            "decided_at": "APPROVED,REJECTED",
            "decision_reason": "APPROVED,REJECTED",
        },
    ),
}


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    def args(*values: str) -> str:
        return ", ".join(f"'{v}'" for v in values)

    for t in NO_DELETE:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
        add(f"trg_{t}_a_actor", t, "BEFORE UPDATE", "phase09_actor_named()")
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    for t, (col, *states) in TERMINAL.items():
        call = f"platform_reject_terminal_update({args(col, *states)})"
        add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", call)
    for t, cols in IMMUTABLE.items():
        add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({args(*cols)})")
    for (t, col), edges in LIFECYCLES.items():
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args(col, *edges)})")
    for t, (col, steps) in STEPS.items():
        pairs = args(col, *(v for item in steps.items() for v in item))
        add(f"trg_{t}_d_step_columns", t, "BEFORE UPDATE", f"phase09_set_on_transition({pairs})")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ sums
-- What lies in a location under a release: the exact sum of the ledger.
CREATE FUNCTION phase09_on_hand(p_release uuid, p_location uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE qc_release_id = p_release AND to_location_id = p_location)::bigint
         - (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE qc_release_id = p_release AND from_location_id = p_location)::bigint
$fn$;

-- INV-09-02: what ever entered stock under a release. Part B2 adds what closeReturn puts back and subtracts, of a receipt
-- that was sent back, the part that was not there.
CREATE FUNCTION phase09_entered(p_release uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(CASE kind WHEN 'RECEIPT' THEN qty WHEN 'COUNT_IN' THEN qty WHEN 'COUNT_OUT' THEN -qty ELSE 0 END), 0)::bigint
      FROM public.fg_stock_ledger WHERE qc_release_id = p_release
$fn$;

-- ------------------------------------------------------------------------------------------ part B1 stops
-- PART B2 REPLACES THESE THREE FUNCTIONS (CREATE OR REPLACE) by the proof of what they refuse now. What is open is
-- listed, so an unknown value is refused too.
CREATE FUNCTION phase09_unproven_ledger_kind_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.kind NOT IN ('RECEIPT', 'MOVE', 'COUNT_IN', 'COUNT_OUT') THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_kind_closed: % is not posted before pick, departure, return and issue exist (PHASE_09 part B2)', NEW.kind
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_stock_ledger_a_closed BEFORE INSERT ON public.fg_stock_ledger
    FOR EACH ROW EXECUTE FUNCTION phase09_unproven_ledger_kind_closed();

CREATE FUNCTION phase09_unproven_pick_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.picked_qty <> 0 THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_pick_closed: nothing is picked before the pick exists (PHASE_09 part B2)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_stock_balance_a_closed BEFORE INSERT OR UPDATE ON public.fg_stock_balance
    FOR EACH ROW EXECUTE FUNCTION phase09_unproven_pick_closed();

CREATE FUNCTION phase09_unproven_resolution_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.resolution = 'RECEIPT_RETURNED' THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_return_closed: no receipt is sent back before the return exists (PHASE_09 part B2)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_receipt_discrepancy_a_closed BEFORE INSERT OR UPDATE ON public.fg_receipt_discrepancy
    FOR EACH ROW EXECUTE FUNCTION phase09_unproven_resolution_closed();

-- ------------------------------------------------------------------------------------------ locations
-- The UPDATE holds the row; a posting takes it FOR SHARE. So one waits for the other and sees its result.
CREATE FUNCTION phase09_location_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'RETIRED' AND OLD.status <> 'RETIRED' THEN
        PERFORM public.phase09_require_read_committed();
        IF EXISTS (SELECT 1 FROM public.fg_stock_balance WHERE location_id = NEW.id AND on_hand_qty > 0) THEN
            RAISE EXCEPTION 'ck_fg_location_empty_to_retire: a location that holds goods is not retired'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_location_g_guard BEFORE UPDATE ON public.fg_location
    FOR EACH ROW EXECUTE FUNCTION phase09_location_guard();

-- ------------------------------------------------------------------------------------------ receipt
CREATE FUNCTION phase09_receipt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    b record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (NEW.erp_document_ref, NEW.erp_matched_by_id, NEW.erp_matched_at)
           IS NOT DISTINCT FROM (OLD.erp_document_ref, OLD.erp_matched_by_id, OLD.erp_matched_at) THEN
            RETURN NEW;
        END IF;
        IF OLD.erp_document_ref IS NOT NULL THEN
            RAISE EXCEPTION 'ck_fg_receipt_erp_once: the Rahkaran receipt number is recorded once' USING ERRCODE = 'restrict_violation';
        END IF;
        IF NEW.erp_matched_by_id IS DISTINCT FROM NEW.updated_by_id THEN
            RAISE EXCEPTION 'ck_fg_receipt_erp_by_actor: who records the Rahkaran number is the person who takes the step'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    PERFORM public.phase09_require_read_committed();
    IF NEW.erp_document_ref IS NOT NULL THEN
        RAISE EXCEPTION 'ck_fg_receipt_erp_later: the Rahkaran receipt number is recorded by its own step' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO r FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    IF r.state IS DISTINCT FROM 'ACTIVE' THEN
        RAISE EXCEPTION 'ck_fg_receipt_release_active: QC_RELEASE_NOT_ACTIVE, goods are received only under an ACTIVE release (it is %)', r.state
            USING ERRCODE = 'check_violation';
    END IF;
    -- set for every release that came from a return, also for its corrections (ck_quality_release_record_origin_refs, 0805)
    IF r.customer_return_id IS NOT NULL THEN
        RAISE EXCEPTION 'ck_fg_receipt_not_from_return: goods of a return enter stock only when the return is closed (INV-09-10)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (r.serial_id, r.work_batch_id) IS DISTINCT FROM (NEW.serial_id, NEW.work_batch_id) THEN
        RAISE EXCEPTION 'ck_fg_receipt_of_release: serial and batch are those of the release' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.commercial_customer_order_line WHERE serial_id = r.serial_id AND uom_code = r.uom_code) THEN
        RAISE EXCEPTION 'ck_fg_receipt_unit: the unit of the release is not the unit of the order line' USING ERRCODE = 'check_violation';
    END IF;
    PERFORM 1 FROM public.fg_location WHERE id = NEW.location_id AND status = 'ACTIVE' AND kind = 'STORAGE' FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ck_fg_receipt_location: goods are received into an ACTIVE location of kind STORAGE' USING ERRCODE = 'check_violation';
    END IF;
    -- INV-09-13: Production wrote its receipt before ours, in this transaction (xact_id is written by its trigger); so
    -- the locks of work order and batch are held
    IF NOT EXISTS (
        SELECT 1 FROM public.production_fg_receipt m JOIN public.production_posting p ON p.id = m.transaction_id
         WHERE m.receipt_id = NEW.id AND m.reversal_id IS NULL AND p.xact_id = pg_current_xact_id()::text::bigint
           AND (m.qc_release_id, m.work_batch_id, m.qc_submission_id, m.disposition_id, m.qty)
             = (r.id, r.work_batch_id, r.qc_submission_id, r.disposition_id, NEW.counted_qty)) THEN
        RAISE EXCEPTION 'ck_fg_receipt_booked_in_production: Production books the same receipt first, in the same transaction (INV-09-13)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- The rule of phase08_receivable, read after Production counted this receipt: "received" contains it, "gone" does not.
    SELECT * INTO b FROM public.phase08_record_balance(r.id, NULL);
    IF greatest(b.received, b.gone + NEW.counted_qty) + b.not_here > r.quantity - r.closed_for_receipt_quantity THEN
        RAISE EXCEPTION 'ck_fg_receipt_within_receivable: RECEIPT_EXCEEDS_RELEASE, more than can still be received under the release (INV-09-02, -13)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase09_entered(r.id) + NEW.counted_qty > r.quantity - r.closed_for_receipt_quantity THEN
        RAISE EXCEPTION 'ck_fg_receipt_within_release: RECEIPT_EXCEEDS_RELEASE, more would have entered stock than QC released (INV-09-02)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_receipt_g_guard BEFORE INSERT OR UPDATE ON public.fg_receipt
    FOR EACH ROW EXECUTE FUNCTION phase09_receipt_guard();

-- at COMMIT
CREATE FUNCTION phase09_receipt_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- the ledger guard compares release, serial, quantity, location and person
    IF NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE receipt_id = NEW.id AND kind = 'RECEIPT') THEN
        RAISE EXCEPTION 'ck_fg_receipt_in_ledger: a receipt is posted to the stock ledger in its transaction (INV-09-03)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.production_fg_receipt WHERE receipt_id = NEW.id AND reversal_id IS NULL) THEN
        RAISE EXCEPTION 'ck_fg_receipt_stands_in_production: Production took the receipt back in the same transaction (INV-09-13)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.final_count AND public.phase08_receivable(NEW.qc_release_id) > 0
       AND NOT EXISTS (SELECT 1 FROM public.fg_receipt_discrepancy WHERE qc_release_id = NEW.qc_release_id AND state = 'OPEN') THEN
        RAISE EXCEPTION 'ck_fg_receipt_shortfall_open: the final count is below what QC released, that opens a discrepancy (DEC-126)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_fg_receipt_complete AFTER INSERT ON public.fg_receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_receipt_complete();

-- ------------------------------------------------------------------------------------------ discrepancy
CREATE FUNCTION phase09_receipt_discrepancy_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.state = OLD.state THEN
            RETURN NEW;
        END IF;
        IF NEW.resolved_by_id IS DISTINCT FROM NEW.updated_by_id THEN
            RAISE EXCEPTION 'ck_fg_receipt_discrepancy_resolver_is_actor: the resolver is the person who takes the step'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.fg_receipt WHERE qc_release_id = NEW.qc_release_id AND counted_by_id = NEW.resolved_by_id) THEN
            RAISE EXCEPTION 'ck_fg_receipt_discrepancy_resolver_not_counter: who counted goods of the release does not resolve its discrepancy'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    SELECT id, quantity - closed_for_receipt_quantity AS released INTO r
      FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    IF NOT EXISTS (SELECT 1 FROM public.fg_receipt WHERE qc_release_id = r.id AND counted_by_id = NEW.counted_by_id AND final_count) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_of_receipt: a discrepancy follows a final count of the same person' USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.released_qty, NEW.counted_qty) IS DISTINCT FROM
       (r.released, (SELECT sum(counted_qty) FROM public.fg_receipt WHERE qc_release_id = r.id)) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_facts: the quantities are those of the release and of its receipts' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_receivable(r.id) = 0 THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_needed: nothing of the release is still to be received' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_receipt_discrepancy_g_guard BEFORE INSERT OR UPDATE ON public.fg_receipt_discrepancy
    FOR EACH ROW EXECUTE FUNCTION phase09_receipt_discrepancy_guard();

-- ------------------------------------------------------------------------------------------ ledger
CREATE FUNCTION phase09_stock_ledger_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    PERFORM public.phase09_require_read_committed();
    SELECT id, state, serial_id INTO r FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    IF coalesce(r.state, '') NOT IN ('ACTIVE', 'ON_HOLD') THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_release_in_force: QC_RELEASE_NOT_ACTIVE, stock is posted under a release that stands (it is %)', r.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF r.serial_id <> NEW.serial_id THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_serial: the serial is that of the release' USING ERRCODE = 'check_violation';
    END IF;
    PERFORM 1 FROM public.fg_location WHERE id IN (NEW.from_location_id, NEW.to_location_id) ORDER BY id FOR SHARE;
    IF EXISTS (SELECT 1 FROM public.fg_location WHERE id = NEW.to_location_id AND status <> 'ACTIVE') THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_to_location_active: goods go only into an ACTIVE location' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'RECEIPT' AND NOT EXISTS (
        SELECT 1 FROM public.fg_receipt WHERE id = NEW.receipt_id
           AND (qc_release_id, serial_id, counted_qty, location_id, counted_by_id)
             = (NEW.qc_release_id, NEW.serial_id, NEW.qty, NEW.to_location_id, NEW.recorded_by_id)) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_receipt_fits: the entry repeats release, serial, quantity, location and person of its receipt'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'MOVE' AND r.state <> 'ACTIVE' AND EXISTS (
        SELECT 1 FROM public.fg_location WHERE id = NEW.from_location_id AND kind = 'QUARANTINE') THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_quarantine_kept: goods leave QUARANTINE only while their release is ACTIVE' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind IN ('COUNT_IN', 'COUNT_OUT') AND NOT EXISTS (
        SELECT 1 FROM public.fg_count_line l JOIN public.fg_count c ON c.id = l.count_id
         WHERE l.id = NEW.count_line_id AND c.state = 'APPROVED'
           AND (l.qc_release_id, l.serial_id, l.variance_qty, c.location_id, c.decided_by_id)
             = (NEW.qc_release_id, NEW.serial_id, CASE NEW.kind WHEN 'COUNT_IN' THEN NEW.qty ELSE -NEW.qty END,
                coalesce(NEW.to_location_id, NEW.from_location_id), NEW.recorded_by_id)) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_count_fits: the entry posts exactly the difference of a line of an APPROVED count, by its approver'
            USING ERRCODE = 'check_violation';
    END IF;
    -- Production and PHASE_08 do not see a count, so it never adds goods that they do not know: a surplus only puts back
    -- what counts of the release took out before. Everything else is received (REV-0971)
    IF NEW.kind = 'COUNT_IN' AND NEW.qty + (SELECT coalesce(sum(CASE kind WHEN 'COUNT_IN' THEN qty ELSE -qty END), 0) FROM public.fg_stock_ledger
                                             WHERE qc_release_id = NEW.qc_release_id AND kind IN ('COUNT_IN', 'COUNT_OUT')) > 0 THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_surplus_restores: more is found than counts took out before, these pieces are received with a receipt (INV-09-03)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_stock_ledger_g_guard BEFORE INSERT ON public.fg_stock_ledger
    FOR EACH ROW EXECUTE FUNCTION phase09_stock_ledger_guard();

-- after the entry, under the lock of its release: the limit, then the balance of each location in id order
CREATE FUNCTION phase09_stock_ledger_post() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    place uuid;
BEGIN
    IF NEW.kind IN ('RECEIPT', 'COUNT_IN') AND public.phase09_entered(NEW.qc_release_id) > (
        SELECT quantity - closed_for_receipt_quantity FROM public.quality_release_record WHERE id = NEW.qc_release_id) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_within_release: RECEIPT_EXCEEDS_RELEASE, more would have entered stock than QC released (INV-09-02)'
            USING ERRCODE = 'check_violation';
    END IF;
    FOR place IN SELECT x FROM unnest(ARRAY[NEW.from_location_id, NEW.to_location_id]) x WHERE x IS NOT NULL ORDER BY x LOOP
        INSERT INTO public.fg_stock_balance (id, serial_id, qc_release_id, location_id, on_hand_qty, created_by_id, updated_by_id)
        VALUES (gen_random_uuid(), NEW.serial_id, NEW.qc_release_id, place, public.phase09_on_hand(NEW.qc_release_id, place),
                NEW.recorded_by_id, NEW.recorded_by_id)
        ON CONFLICT (qc_release_id, location_id)
        DO UPDATE SET on_hand_qty = EXCLUDED.on_hand_qty, updated_by_id = EXCLUDED.updated_by_id;
    END LOOP;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_fg_stock_ledger_post AFTER INSERT ON public.fg_stock_ledger
    FOR EACH ROW EXECUTE FUNCTION phase09_stock_ledger_post();

-- ------------------------------------------------------------------------------------------ balance
CREATE FUNCTION phase09_stock_balance_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_ledger_only: a balance is written only by the stock ledger (INV-09-01)' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.on_hand_qty <> public.phase09_on_hand(NEW.qc_release_id, NEW.location_id) THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_exact: a balance is the exact sum of its ledger entries (INV-09-01)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_stock_balance_g_guard BEFORE INSERT OR UPDATE ON public.fg_stock_balance
    FOR EACH ROW EXECUTE FUNCTION phase09_stock_balance_guard();

-- ------------------------------------------------------------------------------------------ counts
CREATE FUNCTION phase09_count_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM 1 FROM public.fg_location WHERE id = NEW.location_id AND status = 'ACTIVE' FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'ck_fg_count_location: an ACTIVE location is counted' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    IF NOT EXISTS (SELECT 1 FROM public.fg_count_line WHERE count_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_fg_count_has_lines: a count without lines is not submitted' USING ERRCODE = 'check_violation';
    END IF;
    IF (CASE NEW.state WHEN 'SUBMITTED' THEN NEW.submitted_by_id ELSE NEW.decided_by_id END) IS DISTINCT FROM NEW.updated_by_id THEN
        RAISE EXCEPTION 'ck_fg_count_step_by_actor: who submits or decides is the person who takes the step' USING ERRCODE = 'check_violation';
    END IF;
    -- all releases first, in id order; the postings of the same transaction lock them again
    PERFORM 1 FROM public.quality_release_record WHERE id IN (SELECT qc_release_id FROM public.fg_count_line WHERE count_id = NEW.id)
      ORDER BY id FOR NO KEY UPDATE;
    IF NEW.state = 'SUBMITTED' THEN
        RETURN NEW;
    END IF;
    IF EXISTS (SELECT 1 FROM public.fg_count_line WHERE count_id = NEW.id AND counted_by_id = NEW.decided_by_id) THEN
        RAISE EXCEPTION 'ck_fg_count_decided_by_outsider: who counted a line does not decide the count (DEC-131)' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'APPROVED' THEN
        IF EXISTS (SELECT 1 FROM public.fg_count_line WHERE count_id = NEW.id
                      AND expected_qty IS DISTINCT FROM public.phase09_on_hand(qc_release_id, NEW.location_id)) THEN
            RAISE EXCEPTION 'ck_fg_count_stale: the stock changed since the submit, the location is counted again' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.decision_reason IS NULL AND EXISTS (SELECT 1 FROM public.fg_count_line WHERE count_id = NEW.id AND variance_qty <> 0) THEN
            RAISE EXCEPTION 'ck_fg_count_difference_needs_reason: a difference is posted with a reason (DEC-131)' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_count_g_guard BEFORE INSERT OR UPDATE ON public.fg_count
    FOR EACH ROW EXECUTE FUNCTION phase09_count_guard();

-- the submit writes the expected quantities, under the locks that the guard took
CREATE FUNCTION phase09_count_expect() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.fg_count_line SET expected_qty = public.phase09_on_hand(qc_release_id, NEW.location_id),
           variance_qty = counted_qty - public.phase09_on_hand(qc_release_id, NEW.location_id), updated_by_id = NEW.updated_by_id
     WHERE count_id = NEW.id;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_fg_count_expect AFTER UPDATE ON public.fg_count
    FOR EACH ROW WHEN (OLD.state = 'OPEN' AND NEW.state = 'SUBMITTED') EXECUTE FUNCTION phase09_count_expect();

-- at COMMIT
CREATE FUNCTION phase09_count_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.fg_count_line l WHERE l.count_id = NEW.id AND l.variance_qty <> 0
                  AND NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE count_line_id = l.id)) THEN
        RAISE EXCEPTION 'ck_fg_count_posted: an approved count posts all its differences in its transaction' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_fg_count_complete AFTER UPDATE ON public.fg_count
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.state = 'APPROVED') EXECUTE FUNCTION phase09_count_complete();

CREATE FUNCTION phase09_count_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    -- the submit (phase09_count_expect); the count is SUBMITTED already
    IF TG_OP = 'UPDATE' AND pg_trigger_depth() >= 2 AND NEW.counted_qty = OLD.counted_qty THEN
        RETURN NEW;
    END IF;
    SELECT state INTO st FROM public.fg_count WHERE id = NEW.count_id FOR NO KEY UPDATE;
    IF st IS DISTINCT FROM 'OPEN' THEN
        RAISE EXCEPTION 'ck_fg_count_line_open_only: lines are written while the count is OPEN (it is %)', st USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.expected_qty IS NOT NULL THEN
        RAISE EXCEPTION 'ck_fg_count_line_expected_by_submit: the expected quantity is written by the submit, the count is blind (DEC-131)'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.updated_by_id IS DISTINCT FROM NEW.counted_by_id THEN
            RAISE EXCEPTION 'ck_fg_count_line_counter_only: only the person who counted a line corrects it' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM public.quality_release_record WHERE id = NEW.qc_release_id AND serial_id = NEW.serial_id) THEN
        RAISE EXCEPTION 'ck_fg_count_line_serial: the serial is that of the release' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_fg_count_line_g_guard BEFORE INSERT OR UPDATE ON public.fg_count_line
    FOR EACH ROW EXECUTE FUNCTION phase09_count_line_guard();
"""


def _reverse_functions() -> str:
    """Every trigger and function of FUNCTIONS_SQL, dropped in the opposite order."""
    drops = []
    for line in FUNCTIONS_SQL.splitlines():
        words = line.split()
        if line.startswith("CREATE FUNCTION"):
            name = words[2].split("(")[0]
            args = line.split("(", 1)[1].split(")")[0]
            types = [a.split()[1] for a in args.split(", ") if a]
            drops.append(f"DROP FUNCTION IF EXISTS {name}({', '.join(types)});")
        elif line.startswith(("CREATE TRIGGER", "CREATE CONSTRAINT TRIGGER")):
            name = words[words.index("TRIGGER") + 1]
            drops.append(f"DROP TRIGGER IF EXISTS {name} ON {words[words.index('ON') + 1]};")
    return "\n".join(reversed(drops))


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(STOCK_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(STOCK_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0903_phase09_fg_stock"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=_reverse_functions()),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
