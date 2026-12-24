"""PHASE_09 / 09.2 part B2 (WORK-AHEAD): database guards of the delivery side (reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5 - 7;
chosen readings: docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 28. Conventions and helpers of 0901 / 0904.

The four ``phase09_unproven_*_closed`` functions of 0901 and 0904 keep their names and triggers, but no longer close
anything: they now hold the **proof** of what they refused (shipment states, ledger kinds, ``picked_qty``, resolutions).

1. **Pick and departure** (INV-09-04, -05, -06, -11): ``phase09_prove_goods`` checks the whole shipment under lock when
   it becomes PICKED and again when it becomes DISPATCHED: order, order line, serial, MATCHED document of the same customer
   and serial, picks = line quantity, ACTIVE release of the serial, ACTIVE STORAGE place, grade, blocked goods, quantities.
   A departure is complete at commit: one DISPATCH entry per pick, one permit USE of PHASE_08 per line and release that
   names a permit. PHASE_08 has no single function "may this grade ship": ``phase09_grade_allowed`` joins
   ``phase08_required_grade``, the grade ranks and ``phase08_permit_fits`` exactly as ``phase08_permit_use_guard`` does.
2. **Results**: received, refused and lost grow; they fall only with a correcting delivery proof (N9-14), never below what a
   return uses. The old numbers stay on the superseded proof. Refused pieces have a return; a valid delivery proof stands behind
   received and lost pieces. CUSTOMER_RECEIVED, RETURN_PENDING and RECONCILED follow from the quantities.
3. **Return**: limits per origin, a count into QUARANTINE, the request to PHASE_08 in the same transaction, a close that
   repeats PHASE_08's decision and Production's bookings. Goods under a return have a balance of their own.
4. **Sums**: planned, drawn and entered quantities follow the returns; ``drawn_qty`` and ``refused_qty`` of a wrong departure
   are written here, in the transaction of the count.
5. **Closeout**: append-only, CLOSE and REOPEN in turn, proved by the quantities, demanded at commit (INV-09-07). The status
   of the serial belongs to PHASE_02 and is not touched.

Lock order: shipment, return, order, all order lines of the shipment (``phase09_lock_order_lines``), serial, document,
document line, (work order, batch: Production), (notice: PHASE_08), QC release, deviation permit, location, balance; rows of
one kind in id order. A wrong order ends in a deadlock error, never in a wrong sum. Sums need READ COMMITTED.

Tables of other phases are read and locked, never written. Frozen data: this file must not import application code
(only the frozen texts of 0901, 0904 and the helpers of 0040).
"""

import re
from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")
_core = import_module("platform_core.migrations.0901_phase09_dispatch_core_guards")
_stock = import_module("platform_core.migrations.0904_phase09_fg_stock_guards")

APPEND_ONLY = ("dispatch_return_outcome", "dispatch_serial_closeout")
NO_DELETE = ("dispatch_pick", "dispatch_delivery_proof", "dispatch_return")
DELIVERY_TABLES = (*NO_DELETE, *APPEND_ONLY)
# columns that 0906 added to the tables of 0903 (their foreign keys get the agreed names here)
ADDED_COLUMNS = ("return_id", "pick_id", "return_outcome_id")
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("dispatch_return", "state"): (
        ">AUTHORIZED",
        "AUTHORIZED>RECEIVED_IN_QUARANTINE",
        "AUTHORIZED>CANCELLED",
        "RECEIVED_IN_QUARANTINE>REINSPECTED",
        "RECEIVED_IN_QUARANTINE>CLOSED",  # only when nothing was found
        "REINSPECTED>CLOSED",
    ),
}
TERMINAL = {"dispatch_return": ("state", "CLOSED", "CANCELLED")}
IMMUTABLE = {
    "dispatch_pick": ("id", "shipment_line_id", "qc_release_id", "location_id", "qty", "created_by_id"),
    "dispatch_delivery_proof": (
        "id",
        "shipment_id",
        "received_on",
        "document_revision_id",
        "receiver_name_masked",
        "correction_reason",
        "created_at",
        "created_by_id",
    ),
    "dispatch_return": (
        "id",
        "return_no",
        "origin",
        "serial_id",
        "shipment_line_id",
        "receipt_id",
        "graded_release_id",
        "qty",
        "reason",
        "authorized_by_id",
        "authorized_at",
        "created_by_id",
    ),
}
STEPS: dict[str, tuple[str, dict[str, str]]] = {
    "dispatch_return": (
        "state",
        {
            "counted_qty": "RECEIVED_IN_QUARANTINE",
            "received_by_id": "RECEIVED_IN_QUARANTINE",
            "received_at": "RECEIVED_IN_QUARANTINE",
            "cancel_reason": "CANCELLED",
        },
    ),
}
# a corrected result (N9-14) can take back what the state said; nothing else opens these edges
CORRECTION_EDGES = (
    "CUSTOMER_RECEIVED>DISPATCHED",
    "RETURN_PENDING>DISPATCHED",
    "RETURN_PENDING>CUSTOMER_RECEIVED",
)
LATE = "late_entry_reason"  # the column that 0906 added to dispatch_shipment; written with the departure
# tables of 0903 whose list of unchangeable columns grows by the return
WIDER = ("fg_receipt_discrepancy", "fg_stock_balance")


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
    for t in WIDER:
        name, cols = f"trg_{t}_b_immutable", _stock.IMMUTABLE[t]
        drop = f"DROP TRIGGER {name} ON public.{t};"
        create = f"CREATE TRIGGER {name} BEFORE UPDATE ON public.{t} FOR EACH ROW EXECUTE FUNCTION platform_immutable_columns"
        fwd.append(f"{drop}\n{create}({args(*cols, 'return_id')});")
        rev.append(f"{drop}\n{create}({args(*cols)});")
    # the shipment triggers of 0901 again, with the new edges and the new column
    t = "dispatch_shipment"
    col, open_state, steps = _core.STEPS[t]
    edges = _core.LIFECYCLES[t, col]
    flat = [v for item in steps.items() for v in item]
    for name, when, call, old, new in (
        ("c_lifecycle", "BEFORE INSERT OR UPDATE", "phase03_state_guard", (col, *edges), CORRECTION_EDGES),
        (
            "d_frozen",
            "BEFORE UPDATE",
            "phase09_frozen_content",
            (col, open_state, col, *steps, *_core._VOL),
            (LATE,),
        ),
        ("d_step_columns", "BEFORE UPDATE", "phase09_set_on_transition", (col, *flat), (LATE, "DISPATCHED")),
    ):
        drop = f"DROP TRIGGER trg_{t}_{name} ON public.{t};"
        create = f"CREATE TRIGGER trg_{t}_{name} {when} ON public.{t} FOR EACH ROW EXECUTE FUNCTION {call}"
        fwd.append(f"{drop}\n{create}({args(*old, *new)});")
        rev.append(f"{drop}\n{create}({args(*old)});")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()


def _old(module: Any, name: str) -> str:
    """The frozen text of one function of an earlier migration, as CREATE OR REPLACE."""
    found = re.search(rf"CREATE (FUNCTION {name}\(.*?\n\$fn\$;)", module.FUNCTIONS_SQL, re.DOTALL)
    if found is None:
        raise RuntimeError(f"{name} is not in {module.__name__}")
    return "CREATE OR REPLACE " + found[1]


def _changed(module: Any, name: str, *pairs: tuple[str, str]) -> str:
    """Every rule of the earlier text word for word, except the given places."""
    sql = _old(module, name)
    for before, after in pairs:
        if sql.count(before) != 1:
            raise RuntimeError(f"{name} has changed: {before!r}")
        sql = sql.replace(before, after)
    return sql


# earlier function -> the migration that holds its text; the reverse brings that text back
REPLACED: dict[str, Any] = {
    "phase09_document_line_drawn": _core,
    "phase09_serial_planned": _core,
    "phase09_unproven_state_closed": _core,
    "phase09_shipment_line_guard": _core,
    "phase09_shipment_draw": _core,
    "phase09_on_hand": _stock,
    "phase09_entered": _stock,
    "phase09_unproven_ledger_kind_closed": _stock,
    "phase09_unproven_pick_closed": _stock,
    "phase09_unproven_resolution_closed": _stock,
    "phase09_receipt_complete": _stock,
    "phase09_receipt_discrepancy_guard": _stock,
    "phase09_stock_ledger_guard": _stock,
    "phase09_stock_ledger_post": _stock,
    "phase09_stock_balance_guard": _stock,
}

SUMS_SQL = r"""
-- ------------------------------------------------------------------------------------------ sums
-- What live matched lines take from one document line. Only a departure recorded by mistake gives back, by what was
-- counted (DISCOVERY 6.3); returned, refused and lost goods need a further document.
CREATE OR REPLACE FUNCTION phase09_document_line_drawn(p_document_line uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(l.qty - (SELECT coalesce(sum(r.counted_qty), 0) FROM public.dispatch_return r
                                  WHERE r.shipment_line_id = l.id AND r.origin = 'DISPATCH_ENTRY_ERROR')), 0)::bigint
      FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
     WHERE l.document_line_id = p_document_line AND s.state NOT IN ('DRAFT', 'CANCELLED');
$fn$;

-- What all not cancelled shipments of a serial take, drafts included, without the line p_except. Refused, lost and
-- returned goods are owed again (DISCOVERY 6.2). A wrong departure is in refused_qty once it is counted.
CREATE OR REPLACE FUNCTION phase09_serial_planned(p_serial uuid, p_except uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(l.qty - l.refused_qty - l.lost_qty
                        - (SELECT coalesce(sum(r.counted_qty), 0) FROM public.dispatch_return r
                            WHERE r.shipment_line_id = l.id AND r.origin = 'AFTER_ACCEPTANCE')), 0)::bigint
      FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
     WHERE l.serial_id = p_serial AND l.id IS DISTINCT FROM p_except AND s.state <> 'CANCELLED';
$fn$;

-- The quantities of DISCOVERY 6.2 for one serial. outstanding = ordered - in_transit - delivered. The caller holds the
-- order line.
CREATE FUNCTION phase09_serial_facts(p_serial uuid, OUT ordered bigint, OUT in_transit bigint, OUT delivered bigint, OUT open_returns bigint, OUT ever_shipped boolean)
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (SELECT quantity FROM public.commercial_customer_order_line WHERE serial_id = p_serial),
           coalesce(sum(l.qty - l.received_qty - l.refused_qty - l.lost_qty), 0)::bigint,
           coalesce(sum(l.received_qty), 0)::bigint
             - (SELECT coalesce(sum(counted_qty), 0) FROM public.dispatch_return WHERE serial_id = p_serial AND origin = 'AFTER_ACCEPTANCE')::bigint,
           (SELECT count(*) FROM public.dispatch_return
             WHERE serial_id = p_serial AND shipment_line_id IS NOT NULL AND state NOT IN ('CLOSED', 'CANCELLED')),
           count(*) > 0
      FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
     WHERE l.serial_id = p_serial AND s.state IN ('DISPATCHED', 'CUSTOMER_RECEIVED', 'RETURN_PENDING', 'RECONCILED');
$fn$;

-- What lies in a location under a release. RETURN_RELEASED comes out of a return, not out of the release.
CREATE OR REPLACE FUNCTION phase09_on_hand(p_release uuid, p_location uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE qc_release_id = p_release AND to_location_id = p_location)::bigint
         - (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger
             WHERE qc_release_id = p_release AND from_location_id = p_location AND kind <> 'RETURN_RELEASED')::bigint
$fn$;

-- What lies in a location under a return. RECEIPT_RETURN names the return too, but its goods are not counted yet.
CREATE FUNCTION phase09_return_on_hand(p_return uuid, p_location uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(CASE WHEN kind = 'RETURN_IN' AND to_location_id = p_location THEN qty
                             WHEN kind IN ('RETURN_RELEASED', 'RETURN_REWORK', 'RETURN_SCRAP') AND from_location_id = p_location THEN -qty
                             ELSE 0 END), 0)::bigint
      FROM public.fg_stock_ledger WHERE return_id = p_return
$fn$;

-- picks that wait for their departure
CREATE FUNCTION phase09_picked(p_release uuid, p_location uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(p.qty), 0)::bigint FROM public.dispatch_pick p
     WHERE p.qc_release_id = p_release AND p.location_id = p_location AND p.freed_at IS NULL
       AND NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE pick_id = p.id)
$fn$;

-- pieces that nobody picked and QC did not send to rework or scrap; below 0 = QC decided on more than is here
CREATE FUNCTION phase09_free_stock(p_release uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (SELECT coalesce(sum(on_hand_qty - picked_qty), 0) FROM public.fg_stock_balance WHERE qc_release_id = p_release)::bigint
         - (SELECT coalesce(sum(CASE state WHEN 'ENDED' THEN issued_quantity ELSE quantity END), 0)
              FROM public.quality_blocked_goods_disposition WHERE release_record_id = p_release)::bigint
         + (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE qc_release_id = p_release AND kind IN ('ISSUE_REWORK', 'ISSUE_SCRAP'))::bigint
$fn$;

-- receipts of a release that were not sent back as wrong entries
CREATE FUNCTION phase09_standing_receipts(p_release uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(c.counted_qty), 0)::bigint FROM public.fg_receipt c
     WHERE c.qc_release_id = p_release AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = c.id)
$fn$;

-- INV-09-02: what ever entered stock under a release. Of a receipt that was sent back only the part that was not there
-- leaves the sum, once it is counted.
CREATE OR REPLACE FUNCTION phase09_entered(p_release uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (SELECT coalesce(sum(CASE WHEN kind IN ('RECEIPT', 'COUNT_IN', 'RETURN_RELEASED') THEN qty WHEN kind = 'COUNT_OUT' THEN -qty ELSE 0 END), 0)
              FROM public.fg_stock_ledger WHERE qc_release_id = p_release)::bigint
         - (SELECT coalesce(sum(r.qty - r.counted_qty), 0) FROM public.dispatch_return r JOIN public.fg_receipt c ON c.id = r.receipt_id
             WHERE c.qc_release_id = p_release AND r.counted_qty IS NOT NULL)::bigint
$fn$;

-- INV-09-04, DEC-019: the same or a higher grade ships, a lower one only under its permit. The rule of
-- phase08_permit_use_guard; no approved required grade = no. The caller holds the release, its permit and the order.
CREATE FUNCTION phase09_grade_allowed(p_rec public.quality_release_record) RETURNS boolean
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.phase08_required_grade(p_rec.serial_id) o JOIN public.quality_grade w ON w.id = o.grade_id
                     JOIN public.quality_grade g ON g.id = p_rec.grade_id WHERE g.rank <= w.rank)
        OR (p_rec.deviation_permit_id IS NOT NULL AND public.phase08_permit_fits(p_rec))
$fn$;
"""

SHIPMENT_SQL = r"""
-- ------------------------------------------------------------------------------------------ pick and departure
-- the only way in which a command locks the order lines of a shipment: all of them, by their own id (REV-0972)
CREATE FUNCTION phase09_lock_order_lines(p_shipment uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM 1 FROM public.commercial_customer_order_line
     WHERE id IN (SELECT order_line_id FROM public.dispatch_shipment_line WHERE shipment_id = p_shipment) ORDER BY id FOR NO KEY UPDATE;
END;
$fn$;

-- everything of a shipment that stands before the QC release in the lock order; the caller holds the shipment
CREATE FUNCTION phase09_lock_shipment_facts(p_shipment uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM 1 FROM public.commercial_customer_order WHERE id IN (
        SELECT o.order_id FROM public.dispatch_shipment_line l JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
         WHERE l.shipment_id = p_shipment) ORDER BY id FOR SHARE;
    PERFORM public.phase09_lock_order_lines(p_shipment);
    PERFORM 1 FROM public.identity_serial
     WHERE id IN (SELECT serial_id FROM public.dispatch_shipment_line WHERE shipment_id = p_shipment) ORDER BY id FOR SHARE;
    PERFORM 1 FROM public.dispatch_sales_document WHERE id IN (
        SELECT d.sales_document_id FROM public.dispatch_shipment_line l JOIN public.dispatch_sales_document_line d ON d.id = l.document_line_id
         WHERE l.shipment_id = p_shipment) ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.dispatch_sales_document_line
     WHERE id IN (SELECT document_line_id FROM public.dispatch_shipment_line WHERE shipment_id = p_shipment) ORDER BY id FOR NO KEY UPDATE;
END;
$fn$;

-- INV-09-04, -05, -06 for the whole shipment, at the pick and again at the departure (p_leaves)
CREATE FUNCTION phase09_prove_goods(p_shipment uuid, p_customer uuid, p_leaves boolean) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    x record;
    f record;
    rec public.quality_release_record;
BEGIN
    PERFORM public.phase09_lock_shipment_facts(p_shipment);
    PERFORM 1 FROM public.quality_release_record WHERE id IN (
        SELECT p.qc_release_id FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
         WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL) ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.quality_deviation_permit WHERE id IN (
        SELECT r.deviation_permit_id FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
          JOIN public.quality_release_record r ON r.id = p.qc_release_id
         WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL) ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.fg_location WHERE id IN (
        SELECT p.location_id FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
         WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL) ORDER BY id FOR SHARE;

    FOR x IN
        SELECT l.id, l.serial_id, l.qty, i.status AS serial_status, o.status AS line_status, c.status AS order_status,
               o.quantity AS ordered, d.id AS doc_line_id, d.qty AS doc_qty, d.serial_id AS doc_serial_id, h.state AS doc_state, h.customer_id AS doc_customer_id,
               (SELECT coalesce(sum(p.qty), 0) FROM public.dispatch_pick p WHERE p.shipment_line_id = l.id AND p.freed_at IS NULL) AS picked
          FROM public.dispatch_shipment_line l
          JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
          JOIN public.commercial_customer_order c ON c.id = o.order_id
          JOIN public.identity_serial i ON i.id = l.serial_id
          LEFT JOIN public.dispatch_sales_document_line d ON d.id = l.document_line_id
          LEFT JOIN public.dispatch_sales_document h ON h.id = d.sales_document_id
         WHERE l.shipment_id = p_shipment ORDER BY l.line_no
    LOOP
        IF x.order_status NOT IN ('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED') THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_order_released: ORDER_ON_HOLD, goods go only for a released order (it is %)', x.order_status
                USING ERRCODE = 'check_violation';
        END IF;
        IF x.line_status <> 'CONFIRMED' THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_order_line_live: the order line is %', x.line_status USING ERRCODE = 'check_violation';
        END IF;
        IF x.serial_status NOT IN ('IN_PRODUCTION', 'PARTIALLY_DELIVERED') THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_serial_shippable: SERIAL_NOT_SHIPPABLE, the serial is %', x.serial_status USING ERRCODE = 'check_violation';
        END IF;
        IF x.doc_state IS DISTINCT FROM 'MATCHED' THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_document_usable: SALES_DOCUMENT_NOT_VALID, goods go only under a MATCHED sales document (it is %)', x.doc_state
                USING ERRCODE = 'check_violation';
        END IF;
        IF x.doc_serial_id <> x.serial_id OR x.doc_customer_id <> p_customer THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_document_fits: a document line is for another serial or customer than the shipment line'
                USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase09_document_line_drawn(x.doc_line_id) > x.doc_qty THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_document_quantity: more is drawn than a sales document line has (INV-09-06)' USING ERRCODE = 'check_violation';
        END IF;
        IF x.picked <> x.qty THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_pick_whole: PICK_INCOMPLETE, the picks of a line are exactly its quantity (% of %)', x.picked, x.qty
                USING ERRCODE = 'check_violation';
        END IF;
        IF p_leaves THEN  -- the shipment itself is not in the facts yet
            SELECT * INTO f FROM public.phase09_serial_facts(x.serial_id);
            IF f.in_transit + f.delivered + (SELECT sum(qty) FROM public.dispatch_shipment_line WHERE shipment_id = p_shipment AND serial_id = x.serial_id) > x.ordered THEN
                RAISE EXCEPTION 'ck_dispatch_shipment_line_within_outstanding: SHIP_EXCEEDS_ORDER, more would have left than was ordered (INV-09-05)'
                    USING ERRCODE = 'check_violation';
            END IF;
        ELSIF public.phase09_serial_planned(x.serial_id, NULL) > x.ordered THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_within_order: the not cancelled shipment lines of a serial exceed its ordered quantity'
                USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;

    FOR x IN
        SELECT p.qc_release_id, p.location_id, l.serial_id FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
         WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL ORDER BY p.qc_release_id
    LOOP
        SELECT * INTO rec FROM public.quality_release_record WHERE id = x.qc_release_id;
        IF rec.state <> 'ACTIVE' THEN
            RAISE EXCEPTION 'ck_dispatch_pick_release_active: %, only goods of an ACTIVE release go (QC-02)',
                CASE rec.state WHEN 'ON_HOLD' THEN 'QC_HOLD_ACTIVE' ELSE 'QC_RELEASE_NOT_ACTIVE' END USING ERRCODE = 'check_violation';
        END IF;
        IF rec.serial_id <> x.serial_id THEN
            RAISE EXCEPTION 'ck_dispatch_pick_serial: goods made for one serial are not given to another (DEC-130)' USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.fg_location WHERE id = x.location_id AND kind = 'STORAGE' AND status = 'ACTIVE') THEN
            RAISE EXCEPTION 'ck_dispatch_pick_location: LOCATION_IN_QUARANTINE, goods are picked from an ACTIVE location of kind STORAGE'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT public.phase09_grade_allowed(rec) THEN
            RAISE EXCEPTION 'ck_dispatch_pick_grade: GRADE_NOT_ELIGIBLE, the grade is lower than the order requires and no permit covers it, or the order requires no known grade'
                USING ERRCODE = 'check_violation';
        END IF;
        -- whatever booked it: a receipt of ours, or the good part of a returned one, which Production books under the id of the outcome (REV-0977)
        IF EXISTS (SELECT 1 FROM public.production_fg_receipt m
                    WHERE m.qc_release_id = rec.id AND m.reversal_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = m.receipt_id)) THEN
            RAISE EXCEPTION 'ck_dispatch_pick_receipt_stands: STOCK_NOT_AVAILABLE, Production took a receipt of this release back without a return (INV-09-13)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase09_free_stock(rec.id) < 0 THEN
            RAISE EXCEPTION 'ck_dispatch_pick_not_blocked: STOCK_NOT_AVAILABLE, QC sent goods of this release to rework or scrap, they do not go to a customer (INV-09-12)'
                USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;
END;
$fn$;

CREATE FUNCTION phase09_pick_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
BEGIN
    PERFORM public.phase09_require_read_committed();
    SELECT h.id, h.state INTO s FROM public.dispatch_shipment h JOIN public.dispatch_shipment_line l ON l.shipment_id = h.id
     WHERE l.id = NEW.shipment_line_id FOR NO KEY UPDATE OF h;
    IF TG_OP = 'INSERT' THEN
        IF s.state IS DISTINCT FROM 'DOCUMENT_MATCHED' OR NEW.freed_at IS NOT NULL THEN
            RAISE EXCEPTION 'ck_dispatch_pick_matched_only: goods are picked for a shipment that is DOCUMENT_MATCHED (it is %)', s.state
                USING ERRCODE = 'check_violation';
        END IF;
        PERFORM public.phase09_lock_shipment_facts(s.id);
    ELSIF NEW.freed_at IS DISTINCT FROM OLD.freed_at AND (OLD.freed_at IS NOT NULL OR s.state NOT IN ('DRAFT', 'CANCELLED')) THEN
        RAISE EXCEPTION 'ck_dispatch_pick_freed_by_shipment: a pick is freed once, by the way back to DRAFT or the cancellation of its shipment'
            USING ERRCODE = 'restrict_violation';
    END IF;
    PERFORM 1 FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_pick_g_guard BEFORE INSERT OR UPDATE ON public.dispatch_pick
    FOR EACH ROW EXECUTE FUNCTION phase09_pick_guard();

-- the balance follows, under the lock of the release
CREATE FUNCTION phase09_pick_post() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    UPDATE public.fg_stock_balance SET picked_qty = public.phase09_picked(NEW.qc_release_id, NEW.location_id),
           updated_by_id = coalesce(NEW.updated_by_id, NEW.created_by_id)
     WHERE qc_release_id = NEW.qc_release_id AND location_id = NEW.location_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ck_dispatch_pick_in_stock: STOCK_NOT_AVAILABLE, nothing of this release lies there (INV-09-03)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_dispatch_pick_post AFTER INSERT OR UPDATE ON public.dispatch_pick
    FOR EACH ROW EXECUTE FUNCTION phase09_pick_post();

-- back to DRAFT or cancelled: the goods are free again
CREATE FUNCTION phase09_shipment_free_picks() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    x uuid;
BEGIN
    FOR x IN SELECT p.id FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
              WHERE l.shipment_id = NEW.id AND p.freed_at IS NULL ORDER BY p.qc_release_id, p.location_id LOOP
        UPDATE public.dispatch_pick SET freed_at = statement_timestamp(), updated_by_id = NEW.updated_by_id WHERE id = x;
    END LOOP;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_dispatch_shipment_free_picks AFTER UPDATE ON public.dispatch_shipment
    FOR EACH ROW WHEN (OLD.state = 'PICKED' AND NEW.state IN ('DRAFT', 'CANCELLED')) EXECUTE FUNCTION phase09_shipment_free_picks();

-- the proof of every state that part A refused; the edges are in the life cycle list of 0901
CREATE OR REPLACE FUNCTION phase09_unproven_state_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    IF (OLD.state = 'CUSTOMER_RECEIVED' AND NEW.state = 'DISPATCHED') OR (OLD.state = 'RETURN_PENDING' AND NEW.state IN ('DISPATCHED', 'CUSTOMER_RECEIVED')) THEN
        IF NOT public.phase09_correcting(NEW.id, NEW.updated_by_id) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_back_by_correction: a shipment becomes % again only with a corrected delivery result (N9-14)', NEW.state
                USING ERRCODE = 'check_violation';
        END IF;
        IF (NEW.dispatched_by_id, NEW.dispatched_at, NEW.late_entry_reason) IS DISTINCT FROM (OLD.dispatched_by_id, OLD.dispatched_at, OLD.late_entry_reason) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_departure_kept: a corrected delivery result does not change the departure' USING ERRCODE = 'restrict_violation';
        END IF;
        IF NEW.state = 'DISPATCHED' THEN
            RETURN NEW;
        END IF;
    END IF;
    IF NEW.state = 'PICKED' THEN
        PERFORM public.phase09_prove_goods(NEW.id, NEW.customer_id, false);
    ELSIF NEW.state = 'DISPATCHED' THEN
        IF NEW.dispatched_by_id IS DISTINCT FROM NEW.updated_by_id THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_departure_facts: who records a departure is the person who takes the step' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.dispatched_at > statement_timestamp() OR NEW.dispatched_at < NEW.document_matched_at THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_departure_time: goods leave after the match of the document, and a departure is recorded once it happened'
                USING ERRCODE = 'check_violation';
        END IF;
        -- the real time stays; who entered it late and when stand in dispatched_by and in the ledger (REV-0979)
        IF NEW.late_entry_reason IS NULL
           AND (NEW.dispatched_at AT TIME ZONE 'Asia/Tehran')::date <> (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_late_entry_reasoned: a departure of an earlier day is entered with a reason' USING ERRCODE = 'check_violation';
        END IF;
        PERFORM public.phase09_prove_goods(NEW.id, NEW.customer_id, true);
    ELSIF NEW.state = 'CUSTOMER_RECEIVED' THEN
        IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id AND received_qty <> qty) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_all_received: the customer has not accepted every piece' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.state = 'RETURN_PENDING' THEN
        IF NOT EXISTS (SELECT 1 FROM public.dispatch_shipment_line l WHERE l.shipment_id = NEW.id AND (l.lost_qty > 0 OR EXISTS (
                SELECT 1 FROM public.dispatch_return WHERE shipment_line_id = l.id AND state NOT IN ('CLOSED', 'CANCELLED')))) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_return_exists: a return or a loss makes a shipment RETURN_PENDING' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.state = 'RECONCILED' THEN
        IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id AND received_qty + refused_qty + lost_qty <> qty) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_accounted: RECEIPT_QTY_MISMATCH, a shipment is reconciled when every piece is accounted for'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.dispatch_return r JOIN public.dispatch_shipment_line l ON l.id = r.shipment_line_id
                    WHERE l.shipment_id = NEW.id AND r.state NOT IN ('CLOSED', 'CANCELLED')) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_no_open_return: SHIPMENT_HAS_OPEN_RETURN' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
"""

# only the match and the way back change what a shipment draws; later states must not lock the document line (REV-0972)
DRAW_SQL = _changed(
    _core,
    "phase09_shipment_draw",
    (
        "BEGIN\n",
        """BEGIN
    IF NEW.state NOT IN ('DOCUMENT_MATCHED', 'DRAFT', 'CANCELLED') THEN
        RETURN NULL;
    END IF;
""",
    ),
)

LINE_GUARD_SQL = _changed(
    _core,
    "phase09_shipment_line_guard",
    (
        "    IF s.state IS DISTINCT FROM 'DRAFT' THEN\n",
        """    IF TG_OP = 'UPDATE' AND (s.state IN ('DISPATCHED', 'RETURN_PENDING')
                              OR s.state = 'CUSTOMER_RECEIVED' AND public.phase09_correcting(NEW.shipment_id, NEW.updated_by_id)) THEN
        -- the results of the delivery: totals so far, everything else stays. The commit reads the facts of all its serials
        PERFORM public.phase09_require_read_committed();
        PERFORM public.phase09_lock_order_lines(NEW.shipment_id);
        IF (to_jsonb(NEW) - ARRAY['received_qty', 'refused_qty', 'lost_qty', 'updated_at', 'updated_by_id', 'row_version'])
           IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['received_qty', 'refused_qty', 'lost_qty', 'updated_at', 'updated_by_id', 'row_version']) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_only_results: after the departure only received, refused and lost change'
                USING ERRCODE = 'restrict_violation';
        END IF;
        IF (NEW.received_qty < OLD.received_qty OR NEW.refused_qty < OLD.refused_qty OR NEW.lost_qty < OLD.lost_qty)
           AND NOT public.phase09_correcting(NEW.shipment_id, NEW.updated_by_id) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_results_grow: received, refused and lost are totals so far, they fall only with a correcting delivery proof of the same person and transaction (N9-14)'
                USING ERRCODE = 'check_violation';
        END IF;
        -- counted and authorised returns stand; refused_qty also holds the counted wrong departures, which nobody corrects
        IF NEW.received_qty < (SELECT coalesce(sum(coalesce(counted_qty, qty)), 0) FROM public.dispatch_return
                                WHERE shipment_line_id = NEW.id AND origin = 'AFTER_ACCEPTANCE' AND state <> 'CANCELLED')
           OR NEW.refused_qty < (SELECT coalesce(sum(CASE origin WHEN 'REFUSED' THEN qty ELSE counted_qty END), 0) FROM public.dispatch_return
                                  WHERE shipment_line_id = NEW.id AND origin IN ('REFUSED', 'DISPATCH_ENTRY_ERROR') AND state <> 'CANCELLED') THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_used_by_return: RETURN_EXCEEDS_DELIVERED, a result does not fall below what its returns use'
                USING ERRCODE = 'check_violation';
        END IF;
        -- refused and lost pieces are owed again: what replaces them may be planned or gone already (INV-09-05)
        IF (NEW.refused_qty + NEW.lost_qty) < (OLD.refused_qty + OLD.lost_qty)
           AND public.phase09_serial_planned(NEW.serial_id, NEW.id) + NEW.qty - NEW.refused_qty - NEW.lost_qty
               - (SELECT coalesce(sum(counted_qty), 0) FROM public.dispatch_return WHERE shipment_line_id = NEW.id AND origin = 'AFTER_ACCEPTANCE')
               > (SELECT quantity FROM public.commercial_customer_order_line WHERE id = NEW.order_line_id) THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_replaced: SHIP_EXCEEDS_ORDER, other shipments already replace the pieces that were refused or lost'
                USING ERRCODE = 'check_violation';
        END IF;
        -- more results than pieces is the CHECK of the table
        IF greatest(NEW.qty - NEW.received_qty - NEW.refused_qty - NEW.lost_qty, 0) < (
            SELECT coalesce(sum(qty), 0) FROM public.dispatch_return
             WHERE shipment_line_id = NEW.id AND origin = 'DISPATCH_ENTRY_ERROR' AND state = 'AUTHORIZED') THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_waits_for_count: pieces of a departure recorded by mistake are counted first'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF s.state IS DISTINCT FROM 'DRAFT' THEN
""",
    ),
    ("    -- part B: the results of a delivery are written after the departure, by their own rule\n", ""),
)

PROOF_SQL = r"""
-- ------------------------------------------------------------------------------------------ delivery proof
-- This transaction corrects the results of the shipment: its valid proof has a correction_reason, is of this person and
-- was written since the transaction began (the database writes created_at). The caller holds the shipment.
CREATE FUNCTION phase09_correcting(p_shipment uuid, p_person uuid) RETURNS boolean
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.dispatch_delivery_proof
                    WHERE shipment_id = p_shipment AND superseded_at IS NULL AND correction_reason IS NOT NULL
                      AND created_by_id = p_person AND created_at >= transaction_timestamp())
$fn$;

CREATE FUNCTION phase09_delivery_proof_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
BEGIN
    SELECT state, dispatched_at INTO s FROM public.dispatch_shipment WHERE id = NEW.shipment_id FOR NO KEY UPDATE;
    IF TG_OP = 'UPDATE' THEN
        IF OLD.superseded_at IS NOT NULL AND NEW.superseded_at IS DISTINCT FROM OLD.superseded_at THEN
            RAISE EXCEPTION 'ck_dispatch_delivery_proof_superseded_once: a superseded proof does not come back' USING ERRCODE = 'restrict_violation';
        END IF;
        -- the numbers that stood under this proof until now: the lines forget them when they are corrected
        NEW.results_when_superseded := OLD.results_when_superseded;
        IF OLD.superseded_at IS NULL AND NEW.superseded_at IS NOT NULL THEN
            NEW.results_when_superseded := (
                SELECT jsonb_agg(jsonb_build_object('shipment_line_id', id, 'received_qty', received_qty, 'refused_qty', refused_qty, 'lost_qty', lost_qty) ORDER BY line_no)
                  FROM public.dispatch_shipment_line WHERE shipment_id = NEW.shipment_id);
        END IF;
        RETURN NEW;
    END IF;
    NEW.created_at := statement_timestamp();  -- phase09_correcting rests on it
    IF NEW.results_when_superseded IS NOT NULL THEN
        RAISE EXCEPTION 'ck_dispatch_delivery_proof_results_by_database: the old numbers are written when the proof is superseded' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.correction_reason IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.dispatch_delivery_proof WHERE shipment_id = NEW.shipment_id) THEN
        RAISE EXCEPTION 'ck_dispatch_delivery_proof_corrects: a correction follows an earlier proof of the shipment' USING ERRCODE = 'check_violation';
    END IF;
    IF s.state NOT IN ('DISPATCHED', 'CUSTOMER_RECEIVED', 'RETURN_PENDING') OR NEW.superseded_at IS NOT NULL THEN
        RAISE EXCEPTION 'ck_dispatch_delivery_proof_after_departure: a proof belongs to a shipment that has left and is not reconciled (it is %)', s.state
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.received_on < (s.dispatched_at AT TIME ZONE 'Asia/Tehran')::date OR NEW.received_on > (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        RAISE EXCEPTION 'ck_dispatch_delivery_proof_day: the customer received the goods between the departure and today' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.document_revision_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.platform_document_revision v JOIN public.platform_document d ON d.id = v.document_id
         WHERE v.id = NEW.document_revision_id AND v.scan_status = 'CLEAN' AND d.sensitivity <> 'S1') THEN
        RAISE EXCEPTION 'ck_dispatch_delivery_proof_file: the file is scanned CLEAN and kept as personal data, sensitivity S2 or higher (C9-11)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_delivery_proof_g_guard BEFORE INSERT OR UPDATE ON public.dispatch_delivery_proof
    FOR EACH ROW EXECUTE FUNCTION phase09_delivery_proof_guard();
"""

RETURN_SQL = r"""
-- ------------------------------------------------------------------------------------------ return
CREATE FUNCTION phase09_return_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    l record;
    c record;
    rel record;
    taken bigint;
    store bigint;
    decision uuid;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    IF NEW.shipment_line_id IS NOT NULL THEN
        PERFORM 1 FROM public.dispatch_shipment WHERE id = (SELECT shipment_id FROM public.dispatch_shipment_line WHERE id = NEW.shipment_line_id)
           FOR NO KEY UPDATE;
        -- an open return changes what closes the serial (INV-09-07)
        PERFORM public.phase09_lock_order_lines((SELECT shipment_id FROM public.dispatch_shipment_line WHERE id = NEW.shipment_line_id));
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF NEW.state = 'RECEIVED_IN_QUARANTINE' AND NEW.received_by_id IS DISTINCT FROM NEW.updated_by_id THEN
            RAISE EXCEPTION 'ck_dispatch_return_counter_is_actor: who counts is the person who takes the step' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state = 'CANCELLED' AND NEW.origin = 'REFUSED' AND NOT public.phase09_correcting(
            (SELECT shipment_id FROM public.dispatch_shipment_line WHERE id = NEW.shipment_line_id), NEW.updated_by_id) THEN
            RAISE EXCEPTION 'ck_dispatch_return_refusal_corrected: refused goods that are not counted yet are cancelled only with a corrected delivery result (N9-14)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state = 'CLOSED' AND OLD.state = 'RECEIVED_IN_QUARANTINE' THEN
            IF NEW.counted_qty <> 0 THEN
                RAISE EXCEPTION 'ck_dispatch_return_reinspected: RETURN_NOT_REINSPECTED, goods that came back are decided by QC (DEC-125)' USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END IF;
        IF NEW.state NOT IN ('REINSPECTED', 'CLOSED') THEN
            RETURN NEW;
        END IF;
        SELECT d.id INTO decision FROM public.quality_return_reinspection q JOIN public.quality_return_disposition d ON d.return_reinspection_id = q.id
         WHERE q.return_id = NEW.id AND q.state = 'DECIDED';
        IF decision IS NULL THEN
            RAISE EXCEPTION 'ck_dispatch_return_decided: RETURN_NOT_REINSPECTED, QC has not decided on this return' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state = 'REINSPECTED' THEN
            -- PHASE_08 knows shipped pieces only under a permit; the ledger knows what left under each release (REV-0973)
            IF NEW.shipment_line_id IS NOT NULL AND EXISTS (
                SELECT 1 FROM public.quality_return_disposition_part x JOIN public.quality_return_disposition d ON d.id = x.return_disposition_id
                  JOIN public.quality_return_reinspection q ON q.id = d.return_reinspection_id JOIN public.dispatch_return r ON r.id = q.return_id
                 WHERE r.shipment_line_id = NEW.shipment_line_id AND (r.id = NEW.id OR r.state IN ('REINSPECTED', 'CLOSED'))
                 GROUP BY x.original_release_record_id
                HAVING sum(x.quantity) > (SELECT coalesce(sum(e.qty), 0) FROM public.fg_stock_ledger e
                        WHERE e.kind = 'DISPATCH' AND e.shipment_line_id = NEW.shipment_line_id AND e.qc_release_id = x.original_release_record_id)) THEN
                RAISE EXCEPTION 'ck_dispatch_return_within_release: RETURN_EXCEEDS_DELIVERED, more would come back under a release than left under it with this line'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END IF;
        IF EXISTS (
            SELECT 1 FROM (SELECT disposition AS kind, sum(qty) AS qty FROM public.dispatch_return_outcome WHERE return_id = NEW.id GROUP BY 1) ours
              FULL JOIN (SELECT outcome AS kind, sum(quantity) AS qty FROM public.quality_return_disposition_part WHERE return_disposition_id = decision GROUP BY 1) theirs
                USING (kind) WHERE ours.qty IS DISTINCT FROM theirs.qty) THEN
            RAISE EXCEPTION 'ck_dispatch_return_as_decided: DISPOSITION_QTY_EXCEEDED, the outcomes repeat the decision of QC, part by part' USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.dispatch_return_outcome WHERE return_id = NEW.id AND recorded_by_id IS DISTINCT FROM NEW.updated_by_id) THEN
            RAISE EXCEPTION 'ck_dispatch_return_closer_is_actor: who closes the return records its outcomes' USING ERRCODE = 'check_violation';
        END IF;
        -- PHASE_08 opens the batches of the rework and scrap part with its decision (source_id = the return or that decision)
        IF (SELECT coalesce(sum(qty), 0) FROM public.dispatch_return_outcome WHERE return_id = NEW.id AND disposition <> 'RELEASED') <>
           (SELECT coalesce(sum(initial_qty), 0) FROM public.production_work_batch
             WHERE source_id IN (NEW.id, decision) AND source_kind <> 'ORDER' AND serial_id = NEW.serial_id) THEN
            RAISE EXCEPTION 'ck_dispatch_return_booked_in_production: Production has not taken over the rework and scrap part, the goods stay in quarantine (INV-09-13)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.shipment_line_id IS NOT NULL THEN
        SELECT x.*, s.state INTO l FROM public.dispatch_shipment_line x JOIN public.dispatch_shipment s ON s.id = x.shipment_id WHERE x.id = NEW.shipment_line_id;
        IF l.state NOT IN ('DISPATCHED', 'CUSTOMER_RECEIVED', 'RETURN_PENDING', 'RECONCILED') OR l.serial_id <> NEW.serial_id THEN
            RAISE EXCEPTION 'ck_dispatch_return_of_departed_line: goods come back from a line of this serial that has left (it is %)', l.state
                USING ERRCODE = 'check_violation';
        END IF;
        -- counted pieces are in the line already, except accepted ones
        SELECT coalesce(sum(CASE WHEN origin = 'AFTER_ACCEPTANCE' THEN coalesce(counted_qty, qty)
                                 WHEN origin = 'REFUSED' THEN qty WHEN state = 'AUTHORIZED' THEN qty ELSE 0 END), 0) INTO taken
          FROM public.dispatch_return WHERE shipment_line_id = NEW.shipment_line_id AND origin = NEW.origin AND state <> 'CANCELLED';
        IF taken + NEW.qty > (CASE NEW.origin
            WHEN 'AFTER_ACCEPTANCE' THEN l.received_qty
            WHEN 'DISPATCH_ENTRY_ERROR' THEN l.qty - l.received_qty - l.refused_qty - l.lost_qty
            ELSE l.refused_qty - (SELECT coalesce(sum(counted_qty), 0) FROM public.dispatch_return
                                   WHERE shipment_line_id = NEW.shipment_line_id AND origin = 'DISPATCH_ENTRY_ERROR') END) THEN
            RAISE EXCEPTION 'ck_dispatch_return_within_line: RETURN_EXCEEDS_DELIVERED, more than can still come back of the line' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    SELECT * INTO c FROM public.fg_receipt WHERE id = NEW.receipt_id;
    SELECT id, state, serial_id INTO rel FROM public.quality_release_record WHERE id = coalesce(c.qc_release_id, NEW.graded_release_id) FOR NO KEY UPDATE;
    IF rel.serial_id IS DISTINCT FROM NEW.serial_id THEN
        RAISE EXCEPTION 'ck_dispatch_return_serial: the serial is that of the release' USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(on_hand_qty), 0) INTO store FROM public.fg_stock_balance WHERE qc_release_id = rel.id;

    IF NEW.origin = 'GRADE_ERROR' THEN
        IF rel.state <> 'ON_HOLD' THEN
            RAISE EXCEPTION 'ck_dispatch_return_release_held: a wrong grade is taken back while QC holds the release (INV-09-14; it is %)', rel.state
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.fg_receipt WHERE qc_release_id = rel.id AND counted_by_id = NEW.authorized_by_id) THEN
            RAISE EXCEPTION 'ck_dispatch_return_by_other: who counted the goods in does not take them back' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.qty <> store OR public.phase09_free_stock(rel.id) <> store THEN
            RAISE EXCEPTION 'ck_dispatch_return_whole_stock: STOCK_NOT_AVAILABLE, all goods of the release in the store come back, none of them picked or waiting for rework or scrap'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF c.counted_by_id = NEW.authorized_by_id THEN
        RAISE EXCEPTION 'ck_dispatch_return_by_other: who counted the goods in does not take them back' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.qty <> c.counted_qty THEN
        RAISE EXCEPTION 'ck_dispatch_return_whole_receipt: a wrong receipt comes back whole (DEC-129)' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.dispatch_return r JOIN public.fg_stock_ledger e ON e.shipment_line_id = r.shipment_line_id
         WHERE e.qc_release_id = rel.id AND r.state IN ('RECEIVED_IN_QUARANTINE', 'REINSPECTED')) THEN
        RAISE EXCEPTION 'ck_dispatch_return_goods_waiting: STOCK_NOT_AVAILABLE, goods of this release wait in a counted return' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase09_free_stock(rel.id) < NEW.qty THEN
        RAISE EXCEPTION 'ck_dispatch_return_goods_in_stock: STOCK_NOT_AVAILABLE, a receipt comes back only while its goods are in the store and not picked'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.production_fg_receipt m JOIN public.production_posting p ON p.id = m.reversal_transaction_id
         WHERE m.receipt_id = NEW.receipt_id AND p.xact_id <> pg_current_xact_id()::text::bigint) THEN
        RAISE EXCEPTION 'ck_dispatch_return_reversed_alone: Production took this receipt back earlier without a return, the books are reconciled first (INV-09-13)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.production_fg_receipt m JOIN public.production_posting p ON p.id = m.reversal_transaction_id
         WHERE m.receipt_id = NEW.receipt_id AND p.xact_id = pg_current_xact_id()::text::bigint) THEN
        RAISE EXCEPTION 'ck_dispatch_return_reversed_in_production: Production takes the receipt back first, in the same transaction (INV-09-13)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_return_g_guard BEFORE INSERT OR UPDATE ON public.dispatch_return
    FOR EACH ROW EXECUTE FUNCTION phase09_return_guard();

-- the count of a departure recorded by mistake: the pieces did not leave, and the document has them back
CREATE FUNCTION phase09_return_counted() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d uuid;
BEGIN
    UPDATE public.dispatch_shipment_line SET refused_qty = refused_qty + NEW.counted_qty, updated_by_id = NEW.updated_by_id
     WHERE id = NEW.shipment_line_id RETURNING document_line_id INTO d;
    PERFORM 1 FROM public.dispatch_sales_document_line WHERE id = d FOR NO KEY UPDATE;
    UPDATE public.dispatch_sales_document_line SET drawn_qty = public.phase09_document_line_drawn(d), updated_by_id = NEW.updated_by_id WHERE id = d;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_dispatch_return_counted AFTER UPDATE ON public.dispatch_return
    FOR EACH ROW WHEN (NEW.origin = 'DISPATCH_ENTRY_ERROR' AND OLD.counted_qty IS NULL AND NEW.counted_qty > 0)
    EXECUTE FUNCTION phase09_return_counted();

CREATE FUNCTION phase09_return_outcome_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT state INTO st FROM public.dispatch_return WHERE id = NEW.return_id FOR NO KEY UPDATE;
    IF st IS DISTINCT FROM 'REINSPECTED' THEN
        RAISE EXCEPTION 'ck_dispatch_return_outcome_reinspected: RETURN_NOT_REINSPECTED, outcomes are written while the return is REINSPECTED (it is %)', st
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_return_outcome_g_guard BEFORE INSERT ON public.dispatch_return_outcome
    FOR EACH ROW EXECUTE FUNCTION phase09_return_outcome_guard();

-- at COMMIT: every outcome is in the ledger; the ledger takes it only from a CLOSED return
CREATE FUNCTION phase09_return_outcome_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE return_outcome_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_dispatch_return_outcome_posted: the return is closed and its outcomes are posted in one transaction' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_dispatch_return_outcome_complete AFTER INSERT ON public.dispatch_return_outcome
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_return_outcome_complete();
"""

STOCK_SQL = r"""
-- ------------------------------------------------------------------------------------------ discrepancy
-- the proof of the two resolutions that state a fact of the store
CREATE OR REPLACE FUNCTION phase09_unproven_resolution_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF coalesce(NEW.resolution, '') NOT IN ('GOODS_FOUND', 'RECEIPT_RETURNED') THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    PERFORM 1 FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    IF NEW.resolution = 'GOODS_FOUND' AND (NEW.return_id IS NOT NULL OR public.phase09_standing_receipts(NEW.qc_release_id) <= NEW.counted_qty) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_goods_found: found goods are received first, more is received now than when the discrepancy was opened'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.resolution = 'RECEIPT_RETURNED' AND (NEW.return_id IS NOT NULL OR EXISTS (
        SELECT 1 FROM public.fg_receipt c WHERE c.qc_release_id = NEW.qc_release_id AND c.counted_by_id = NEW.counted_by_id AND c.final_count
           AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = c.id))) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_returned: the final receipt that opened the discrepancy was not sent back' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

CREATE OR REPLACE FUNCTION phase09_receipt_discrepancy_guard() RETURNS trigger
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
        -- RECEIPT_RETURNED is written by the system for the person who sent the receipt back
        IF NEW.resolution <> 'RECEIPT_RETURNED' AND EXISTS (
            SELECT 1 FROM public.fg_receipt WHERE qc_release_id = NEW.qc_release_id AND counted_by_id = NEW.resolved_by_id) THEN
            RAISE EXCEPTION 'ck_fg_receipt_discrepancy_resolver_not_counter: who counted goods of the release does not resolve its discrepancy'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    SELECT id, quantity - closed_for_receipt_quantity AS released INTO r
      FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
    IF NEW.return_id IS NOT NULL THEN  -- INV-09-14: fewer pieces than the books said
        IF NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE id = NEW.return_id AND origin = 'GRADE_ERROR'
                          AND (graded_release_id, qty, counted_qty, received_by_id) = (NEW.qc_release_id, NEW.released_qty, NEW.counted_qty, NEW.counted_by_id)) THEN
            RAISE EXCEPTION 'ck_fg_receipt_discrepancy_of_return: the quantities and the counter are those of a counted return with a wrong grade'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.fg_receipt c WHERE c.qc_release_id = r.id AND c.counted_by_id = NEW.counted_by_id AND c.final_count
                      AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = c.id)) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_of_receipt: a discrepancy follows a final count of the same person' USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.released_qty, NEW.counted_qty) IS DISTINCT FROM (r.released, public.phase09_standing_receipts(r.id)) THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_facts: the quantities are those of the release and of its receipts' USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_receivable(r.id) = 0 THEN
        RAISE EXCEPTION 'ck_fg_receipt_discrepancy_needed: nothing of the release is still to be received' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ ledger
-- the proof of every kind that part B1 refused: the entry repeats its pick, decision or return
CREATE OR REPLACE FUNCTION phase09_unproven_ledger_kind_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    o record;
BEGIN
    IF NEW.kind = 'DISPATCH' AND NOT EXISTS (
        SELECT 1 FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id JOIN public.dispatch_shipment s ON s.id = l.shipment_id
         WHERE p.id = NEW.pick_id AND p.freed_at IS NULL AND s.state = 'DISPATCHED'
           AND (l.id, l.serial_id, p.qc_release_id, p.location_id, p.qty, s.dispatched_by_id)
             = (NEW.shipment_line_id, NEW.serial_id, NEW.qc_release_id, NEW.from_location_id, NEW.qty, NEW.recorded_by_id)) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_dispatch_fits: exactly the picked goods leave, with a shipment that is DISPATCHED (INV-09-03)'
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.kind IN ('ISSUE_REWORK', 'ISSUE_SCRAP') THEN
        PERFORM public.phase09_require_read_committed();
        PERFORM 1 FROM public.quality_release_record WHERE id = NEW.qc_release_id FOR NO KEY UPDATE;
        SELECT * INTO o FROM public.quality_blocked_goods_disposition WHERE id = NEW.blocked_disposition_id;
        IF (o.release_record_id, 'ISSUE_' || o.kind) IS DISTINCT FROM (NEW.qc_release_id, NEW.kind::text) THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_issue_fits: blocked goods leave only on a decision of QC on this release, to rework or scrap as it says (INV-09-12)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF o.state = 'ENDED' THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_issue_open: STATE_NOT_ALLOWED, QC ended the rest of this decision' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.qty + (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE blocked_disposition_id = o.id) > o.quantity THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_issue_quantity: DISPOSITION_QTY_EXCEEDED, more than QC decided (INV-09-12)' USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    IF NEW.return_id IS NULL THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    SELECT x.*, coalesce(c.qc_release_id, x.graded_release_id) AS release_id INTO r
      FROM public.dispatch_return x LEFT JOIN public.fg_receipt c ON c.id = x.receipt_id WHERE x.id = NEW.return_id FOR NO KEY UPDATE OF x;
    IF r.serial_id <> NEW.serial_id THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_return_serial: the serial is that of the return' USING ERRCODE = 'check_violation';
    END IF;
    -- whatever the state of the return, and also when the entry comes in a later transaction: out of storage at most the
    -- quantity, into quarantine and out of it at most what was counted (REV-0970)
    IF NEW.qty + (SELECT coalesce(sum(qty), 0) FROM public.fg_stock_ledger WHERE return_id = NEW.return_id
                     AND (kind = NEW.kind OR (kind LIKE 'RETURN\_%' AND NEW.kind LIKE 'RETURN\_%' AND 'RETURN_IN' NOT IN (kind, NEW.kind))))
       > (CASE NEW.kind WHEN 'RECEIPT_RETURN' THEN r.qty ELSE r.counted_qty END) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_within_return: RETURN_EXCEEDS_DELIVERED, the entries of a return never exceed it (INV-09-10)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'RECEIPT_RETURN' THEN
        IF (r.state, r.release_id, r.receipt_id, r.authorized_by_id) IS DISTINCT FROM ('AUTHORIZED'::varchar, NEW.qc_release_id, NEW.receipt_id, NEW.recorded_by_id) THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_sent_back_fits: goods leave the storage for a return of this release that is not counted yet, by who sends them back'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.kind = 'RETURN_IN' THEN
        IF (r.state, r.counted_qty, r.received_by_id) IS DISTINCT FROM ('RECEIVED_IN_QUARANTINE'::varchar, NEW.qty, NEW.recorded_by_id)
           OR NOT EXISTS (SELECT 1 FROM public.fg_location WHERE id = NEW.to_location_id AND kind = 'QUARANTINE') THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_return_in_fits: what was counted goes into a location of kind QUARANTINE, by who counted it (INV-09-10)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    SELECT * INTO o FROM public.dispatch_return_outcome WHERE id = NEW.return_outcome_id;
    IF r.state <> 'CLOSED' OR (o.return_id, 'RETURN_' || o.disposition, o.qty, o.recorded_by_id, o.new_qc_release_id, o.to_location_id)
       IS DISTINCT FROM (NEW.return_id, NEW.kind::text, NEW.qty, NEW.recorded_by_id, NEW.qc_release_id, NEW.to_location_id) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_outcome_fits: goods leave quarantine only as an outcome of their CLOSED return says (INV-09-10)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'RETURN_RELEASED' THEN
        PERFORM 1 FROM public.quality_release_record WHERE id = NEW.qc_release_id AND customer_return_id = NEW.return_id AND state = 'ACTIVE' FOR NO KEY UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_released_again: QC_RELEASE_NOT_ACTIVE, returned goods go back under an ACTIVE release that names the return (INV-09-10)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.fg_location WHERE id = NEW.to_location_id AND kind = 'STORAGE') THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_released_location: released goods go into a location of kind STORAGE' USING ERRCODE = 'check_violation';
        END IF;
        IF r.origin = 'RECEIPT_ENTRY_ERROR' AND NOT EXISTS (
            SELECT 1 FROM public.production_fg_receipt m JOIN public.production_posting p ON p.id = m.transaction_id
             WHERE m.receipt_id = o.id AND m.reversal_id IS NULL AND (m.qc_release_id, m.qty) = (NEW.qc_release_id, NEW.qty)
               AND p.xact_id = pg_current_xact_id()::text::bigint) THEN
            RAISE EXCEPTION 'ck_fg_stock_ledger_booked_again: Production books the good part of a wrong receipt again, under the id of the outcome, in the same transaction (INV-09-13)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;

-- after the entry, under the lock of its release or return: the limit, then the balance of each location in id order
CREATE OR REPLACE FUNCTION phase09_stock_ledger_post() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    place uuid;
    under_return uuid := CASE WHEN NEW.kind LIKE 'RETURN\_%' THEN coalesce(NEW.from_location_id, NEW.to_location_id) END;
BEGIN
    IF NEW.kind IN ('RECEIPT', 'COUNT_IN', 'RETURN_RELEASED') AND public.phase09_entered(NEW.qc_release_id) > (
        SELECT quantity - closed_for_receipt_quantity FROM public.quality_release_record WHERE id = NEW.qc_release_id) THEN
        RAISE EXCEPTION 'ck_fg_stock_ledger_within_release: RECEIPT_EXCEEDS_RELEASE, more would have entered stock than QC released (INV-09-02)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF under_return IS NOT NULL THEN
        INSERT INTO public.fg_stock_balance (id, serial_id, return_id, location_id, on_hand_qty, created_by_id, updated_by_id)
        VALUES (gen_random_uuid(), NEW.serial_id, NEW.return_id, under_return, public.phase09_return_on_hand(NEW.return_id, under_return),
                NEW.recorded_by_id, NEW.recorded_by_id)
        ON CONFLICT (return_id, location_id)
        DO UPDATE SET on_hand_qty = EXCLUDED.on_hand_qty, updated_by_id = EXCLUDED.updated_by_id;
    END IF;
    IF NEW.qc_release_id IS NULL THEN
        RETURN NULL;
    END IF;
    FOR place IN SELECT x FROM unnest(ARRAY[NEW.from_location_id, NEW.to_location_id]) x WHERE x IS NOT NULL AND x IS DISTINCT FROM under_return ORDER BY x LOOP
        INSERT INTO public.fg_stock_balance (id, serial_id, qc_release_id, location_id, on_hand_qty, picked_qty, created_by_id, updated_by_id)
        VALUES (gen_random_uuid(), NEW.serial_id, NEW.qc_release_id, place, public.phase09_on_hand(NEW.qc_release_id, place),
                public.phase09_picked(NEW.qc_release_id, place), NEW.recorded_by_id, NEW.recorded_by_id)
        ON CONFLICT (qc_release_id, location_id)
        DO UPDATE SET on_hand_qty = EXCLUDED.on_hand_qty, picked_qty = EXCLUDED.picked_qty, updated_by_id = EXCLUDED.updated_by_id;
    END LOOP;
    RETURN NULL;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ balance
CREATE OR REPLACE FUNCTION phase09_unproven_pick_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.picked_qty <> public.phase09_picked(NEW.qc_release_id, NEW.location_id) THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_pick_exact: picked_qty is the exact sum of the picks that wait (INV-09-01)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

CREATE OR REPLACE FUNCTION phase09_stock_balance_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_ledger_only: a balance is written only by the stock ledger and the picks (INV-09-01)' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.on_hand_qty <> (CASE WHEN NEW.return_id IS NULL THEN public.phase09_on_hand(NEW.qc_release_id, NEW.location_id)
                                ELSE public.phase09_return_on_hand(NEW.return_id, NEW.location_id) END) THEN
        RAISE EXCEPTION 'ck_fg_stock_balance_exact: a balance is the exact sum of its ledger entries (INV-09-01)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
"""

# the short count of a wrong grade is another discrepancy and does not cover a short receipt (REV-0976)
RECEIPT_SQL = _changed(
    _stock,
    "phase09_receipt_complete",
    ("AND state = 'OPEN')", "AND state = 'OPEN' AND return_id IS NULL)"),
)

LEDGER_GUARD_SQL = _changed(
    _stock,
    "phase09_stock_ledger_guard",
    (
        "    IF coalesce(r.state, '') NOT IN ('ACTIVE', 'ON_HOLD') THEN\n",
        "    -- goods under a return have no release; phase09_unproven_ledger_kind_closed proved the entry\n"
        "    IF coalesce(r.state, '') NOT IN ('ACTIVE', 'ON_HOLD') AND (NEW.qc_release_id IS NOT NULL OR NEW.return_id IS NULL) THEN\n",
    ),
)

COMPLETE_SQL = r"""
-- ------------------------------------------------------------------------------------------ closeout
CREATE FUNCTION phase09_serial_closeout_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    f record;
    last record;
BEGIN
    PERFORM public.phase09_require_read_committed();
    PERFORM 1 FROM public.commercial_customer_order_line WHERE serial_id = NEW.serial_id FOR NO KEY UPDATE;
    SELECT seq, action INTO last FROM public.dispatch_serial_closeout WHERE serial_id = NEW.serial_id ORDER BY seq DESC LIMIT 1;
    IF NEW.seq <> coalesce(last.seq, 0) + 1 OR NEW.action <> (CASE WHEN coalesce(last.action, 'REOPEN') = 'REOPEN' THEN 'CLOSE' ELSE 'REOPEN' END) THEN
        RAISE EXCEPTION 'ck_dispatch_serial_closeout_order: CLOSE and REOPEN follow each other without a gap, CLOSE first' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO f FROM public.phase09_serial_facts(NEW.serial_id);
    IF (NEW.ordered_qty, NEW.in_transit_qty, NEW.delivered_qty, NEW.open_returns) IS DISTINCT FROM (f.ordered, f.in_transit, f.delivered, f.open_returns) THEN
        RAISE EXCEPTION 'ck_dispatch_serial_closeout_facts: the quantities are those of this moment' USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.action = 'CLOSE') <> (f.ever_shipped AND f.ordered = f.in_transit + f.delivered AND f.open_returns = 0) THEN
        RAISE EXCEPTION 'ck_dispatch_serial_closeout_true: a serial is closed exactly when nothing is outstanding and no return is open (INV-09-07)'
            USING ERRCODE = 'check_violation';
    END IF;
    -- the row of the command that caused it: of the same person, written since this transaction began. A changed order
    -- quantity stands in a table of PHASE_02 and is not proved
    IF NOT (CASE NEW.cause
        WHEN 'DISPATCHED' THEN EXISTS (
            SELECT 1 FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id WHERE l.serial_id = NEW.serial_id
               AND s.state = 'DISPATCHED' AND (s.dispatched_by_id, s.updated_by_id) = (NEW.triggered_by_id, NEW.triggered_by_id) AND s.updated_at >= transaction_timestamp()
               AND NOT public.phase09_correcting(s.id, NEW.triggered_by_id))
        WHEN 'GOODS_LOST' THEN EXISTS (
            SELECT 1 FROM public.dispatch_shipment_line WHERE serial_id = NEW.serial_id AND lost_qty > 0
               AND updated_by_id = NEW.triggered_by_id AND updated_at >= transaction_timestamp())
        WHEN 'RESULT_CORRECTED' THEN EXISTS (
            SELECT 1 FROM public.dispatch_shipment_line WHERE serial_id = NEW.serial_id AND public.phase09_correcting(shipment_id, NEW.triggered_by_id)
               AND updated_by_id = NEW.triggered_by_id AND updated_at >= transaction_timestamp())
        WHEN 'ORDER_QTY_CHANGED' THEN true
        ELSE EXISTS (
            SELECT 1 FROM public.dispatch_return WHERE serial_id = NEW.serial_id AND shipment_line_id IS NOT NULL
               AND updated_at >= transaction_timestamp() AND NEW.triggered_by_id = coalesce(updated_by_id, authorized_by_id)
               AND (CASE NEW.cause WHEN 'GOODS_REFUSED' THEN origin = 'REFUSED' AND state = 'AUTHORIZED'
                                   WHEN 'RETURN_OPENED' THEN origin <> 'REFUSED' AND state = 'AUTHORIZED'
                                   WHEN 'RETURN_CLOSED' THEN state = 'CLOSED'
                                   WHEN 'RETURN_CANCELLED' THEN state = 'CANCELLED' END)) END) THEN
        RAISE EXCEPTION 'ck_dispatch_serial_closeout_caused: the cause and the person are those of the command that changed the quantities'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_serial_closeout_g_guard BEFORE INSERT ON public.dispatch_serial_closeout
    FOR EACH ROW EXECUTE FUNCTION phase09_serial_closeout_guard();

-- ------------------------------------------------------------------------------------------ at COMMIT
CREATE FUNCTION phase09_check_serial(p_serial uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    f record;
BEGIN
    SELECT * INTO f FROM public.phase09_serial_facts(p_serial);
    IF (f.ever_shipped AND f.ordered = f.in_transit + f.delivered AND f.open_returns = 0) IS DISTINCT FROM
       (coalesce((SELECT action FROM public.dispatch_serial_closeout WHERE serial_id = p_serial ORDER BY seq DESC LIMIT 1), 'REOPEN') = 'CLOSE') THEN
        RAISE EXCEPTION 'ck_dispatch_serial_closeout_follows: closing and re-opening are recorded in the transaction that makes them true (INV-09-07)'
            USING ERRCODE = 'check_violation';
    END IF;
END;
$fn$;

CREATE FUNCTION phase09_check_shipment(p_shipment uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text := (SELECT state FROM public.dispatch_shipment WHERE id = p_shipment);
    lines record;
    live bigint;
BEGIN
    IF st = 'PICKED' THEN
        RETURN;
    END IF;
    IF st IN ('DRAFT', 'DOCUMENT_MATCHED', 'CANCELLED') THEN
        IF EXISTS (SELECT 1 FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
                    WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL) THEN
            RAISE EXCEPTION 'ck_dispatch_pick_with_picked: goods are picked only together with the step to PICKED' USING ERRCODE = 'check_violation';
        END IF;
        RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
                WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL AND NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE pick_id = p.id)) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_posted: a departure posts every pick out of stock in its transaction (INV-09-03)' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.dispatch_pick p JOIN public.dispatch_shipment_line l ON l.id = p.shipment_line_id
                 JOIN public.quality_release_record r ON r.id = p.qc_release_id
                WHERE l.shipment_id = p_shipment AND p.freed_at IS NULL AND r.deviation_permit_id IS NOT NULL
                GROUP BY l.id, r.id, r.deviation_permit_id
               HAVING sum(p.qty) IS DISTINCT FROM (SELECT sum(u.quantity) FROM public.quality_deviation_permit_use u
                       WHERE u.entry_kind = 'USE' AND u.shipment_line_id = l.id AND u.release_record_id = r.id AND u.permit_id = r.deviation_permit_id)) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_permit_booked: GRADE_NOT_ELIGIBLE, every shipped piece of a release that names a permit is booked on it (INV-09-11)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line l WHERE l.shipment_id = p_shipment AND l.refused_qty <> (
                SELECT coalesce(sum(CASE origin WHEN 'REFUSED' THEN qty WHEN 'DISPATCH_ENTRY_ERROR' THEN counted_qty END), 0)
                  FROM public.dispatch_return WHERE shipment_line_id = l.id AND state <> 'CANCELLED')) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_refused_returned: refused pieces are exactly those of its returns, opened at once' USING ERRCODE = 'check_violation';
    END IF;
    SELECT bool_and(received_qty = qty) AS received, bool_or(received_qty > 0) AS some, bool_or(lost_qty > 0) AS lost INTO lines
      FROM public.dispatch_shipment_line WHERE shipment_id = p_shipment;
    IF (lines.some OR lines.lost OR EXISTS (SELECT 1 FROM public.dispatch_return r JOIN public.dispatch_shipment_line l ON l.id = r.shipment_line_id
                                             WHERE l.shipment_id = p_shipment AND r.origin = 'REFUSED'))
       AND NOT EXISTS (SELECT 1 FROM public.dispatch_delivery_proof WHERE shipment_id = p_shipment AND superseded_at IS NULL) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_proof: what the customer received, refused or never got has a valid delivery proof' USING ERRCODE = 'check_violation';
    END IF;
    SELECT count(*) INTO live FROM public.dispatch_return r JOIN public.dispatch_shipment_line l ON l.id = r.shipment_line_id
     WHERE l.shipment_id = p_shipment AND r.state <> 'CANCELLED';
    IF (st = 'DISPATCHED' AND (lines.received OR lines.lost OR live > 0)) OR (st = 'CUSTOMER_RECEIVED' AND (live > 0 OR NOT lines.received))
       OR (st = 'RETURN_PENDING' AND NOT lines.lost AND live = 0 AND EXISTS (  -- a correction took back the refusal or the loss
           SELECT 1 FROM public.dispatch_delivery_proof WHERE shipment_id = p_shipment AND superseded_at IS NULL
              AND correction_reason IS NOT NULL AND created_at >= transaction_timestamp())) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_state_follows: % does not fit any more: all accepted = CUSTOMER_RECEIVED, a return or a loss = RETURN_PENDING', st
            USING ERRCODE = 'check_violation';
    END IF;
END;
$fn$;

CREATE FUNCTION phase09_check_return(p_return uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    q record;
BEGIN
    SELECT x.*, coalesce(c.qc_release_id, x.graded_release_id) AS release_id INTO r
      FROM public.dispatch_return x LEFT JOIN public.fg_receipt c ON c.id = x.receipt_id WHERE x.id = p_return;
    IF r.release_id IS NOT NULL THEN
        IF r.qty IS DISTINCT FROM (SELECT sum(qty) FROM public.fg_stock_ledger WHERE return_id = r.id AND kind = 'RECEIPT_RETURN') THEN
            RAISE EXCEPTION 'ck_dispatch_return_taken_out: goods that are sent back leave the storage in the same transaction, all of them' USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.quality_return_notice n WHERE n.return_id = r.id AND n.receipt_id IS NOT DISTINCT FROM r.receipt_id
                          AND (n.serial_id, n.received_quantity) = (r.serial_id, r.qty)
                          AND ARRAY(SELECT release_record_id FROM public.quality_return_notice_record WHERE notice_id = n.id) = ARRAY[r.release_id]) THEN
            RAISE EXCEPTION 'ck_dispatch_return_noticed: QC gets the notice of a receipt or stock that is sent back, in the same transaction' USING ERRCODE = 'check_violation';
        END IF;
        -- DISCOVERY 7.4: a receipt that goes back closes the discrepancy it opened
        IF r.receipt_id IS NOT NULL AND EXISTS (
            SELECT 1 FROM public.fg_receipt_discrepancy d WHERE d.qc_release_id = r.release_id AND d.state = 'OPEN' AND d.return_id IS NULL AND NOT EXISTS (
                SELECT 1 FROM public.fg_receipt c WHERE c.qc_release_id = r.release_id AND c.counted_by_id = d.counted_by_id AND c.final_count
                   AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = c.id))) THEN
            RAISE EXCEPTION 'ck_dispatch_return_closes_discrepancy: the discrepancy that the receipt opened is resolved as RECEIPT_RETURNED with it' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF r.counted_qty IS NULL THEN
        RETURN;
    END IF;
    IF r.counted_qty = 0 THEN
        IF r.state <> 'CLOSED' OR EXISTS (SELECT 1 FROM public.quality_return_notice WHERE return_id = r.id AND ended_at IS NULL) THEN
            RAISE EXCEPTION 'ck_dispatch_return_nothing_found: a count of 0 closes the return and ends its notice at once' USING ERRCODE = 'check_violation';
        END IF;
    ELSE
        IF NOT EXISTS (SELECT 1 FROM public.fg_stock_ledger WHERE return_id = r.id AND kind = 'RETURN_IN') THEN
            RAISE EXCEPTION 'ck_dispatch_return_in_quarantine: counted goods go into quarantine in the same transaction (INV-09-10)' USING ERRCODE = 'check_violation';
        END IF;
        SELECT * INTO q FROM public.quality_return_reinspection WHERE return_id = r.id;
        IF (q.origin, q.counted_quantity, q.serial_id, q.shipment_line_id, q.receipt_id, q.graded_release_record_id)
           IS DISTINCT FROM (r.origin, r.counted_qty, r.serial_id, r.shipment_line_id, r.receipt_id, r.graded_release_id)
           OR EXISTS (SELECT 1 FROM public.quality_return_notice_record x WHERE x.notice_id = q.notice_id AND r.shipment_line_id IS NOT NULL AND NOT EXISTS (
                      SELECT 1 FROM public.fg_stock_ledger WHERE shipment_line_id = r.shipment_line_id AND qc_release_id = x.release_record_id)) THEN
            RAISE EXCEPTION 'ck_dispatch_return_requested: QC gets the request for exactly the counted goods, under the releases they left with, in the same transaction'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF r.origin = 'GRADE_ERROR' AND r.counted_qty < r.qty AND NOT EXISTS (SELECT 1 FROM public.fg_receipt_discrepancy WHERE return_id = r.id) THEN
        RAISE EXCEPTION 'ck_dispatch_return_shortfall_open: fewer pieces than the books say open a discrepancy (INV-09-14)' USING ERRCODE = 'check_violation';
    END IF;
END;
$fn$;

CREATE FUNCTION phase09_delivery_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n jsonb := to_jsonb(NEW);
    sh uuid := CASE TG_TABLE_NAME WHEN 'dispatch_shipment' THEN (n ->> 'id')::uuid
                    ELSE coalesce((n ->> 'shipment_id')::uuid, (SELECT shipment_id FROM public.dispatch_shipment_line WHERE id = (n ->> 'shipment_line_id')::uuid)) END;
BEGIN
    IF TG_TABLE_NAME = 'dispatch_return' THEN
        PERFORM public.phase09_check_return((n ->> 'id')::uuid);
    END IF;
    IF sh IS NOT NULL THEN
        PERFORM public.phase09_check_shipment(sh);
        -- before the departure the facts of a serial do not change; its order line is not locked after the document line then
        IF EXISTS (SELECT 1 FROM public.dispatch_shipment WHERE id = sh AND state IN ('DISPATCHED', 'CUSTOMER_RECEIVED', 'RETURN_PENDING', 'RECONCILED')) THEN
            -- held already, except by a mere change of the state or the proof. Two commands on one serial that do not see
            -- each other: the later one is judged with the result of the first
            PERFORM public.phase09_require_read_committed();
            PERFORM public.phase09_lock_order_lines(sh);
            PERFORM public.phase09_check_serial(serial_id) FROM (SELECT DISTINCT serial_id FROM public.dispatch_shipment_line WHERE shipment_id = sh) x;
        END IF;
    END IF;
    RETURN NULL;
END;
$fn$;
-- Agreed with PHASE_07 (2026-12-24): on their table, but ours. Production takes a receipt back only together with the
-- return that brings its goods to QC. The good part of a wrong receipt is booked again under the id of the outcome; that
-- is no receipt of the store, no return can name it, so its reversal is always refused (REV-0977).
CREATE FUNCTION phase09_reversal_has_return() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = NEW.receipt_id AND origin = 'RECEIPT_ENTRY_ERROR') THEN
        RAISE EXCEPTION 'ck_dispatch_return_follows_reversal: a receipt is taken back only with the return of its goods, in the same transaction (INV-09-13)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_dispatch_return_follows_reversal AFTER UPDATE ON public.production_fg_receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.reversal_id IS NULL AND NEW.reversal_id IS NOT NULL)
    EXECUTE FUNCTION phase09_reversal_has_return();
CREATE CONSTRAINT TRIGGER trg_dispatch_shipment_complete AFTER UPDATE ON public.dispatch_shipment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.state IS DISTINCT FROM NEW.state) EXECUTE FUNCTION phase09_delivery_complete();
CREATE CONSTRAINT TRIGGER trg_dispatch_shipment_line_complete AFTER UPDATE ON public.dispatch_shipment_line
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN ((OLD.received_qty, OLD.refused_qty, OLD.lost_qty) IS DISTINCT FROM (NEW.received_qty, NEW.refused_qty, NEW.lost_qty)) EXECUTE FUNCTION phase09_delivery_complete();
CREATE CONSTRAINT TRIGGER trg_dispatch_pick_complete AFTER INSERT ON public.dispatch_pick
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_delivery_complete();
CREATE CONSTRAINT TRIGGER trg_dispatch_delivery_proof_complete AFTER UPDATE ON public.dispatch_delivery_proof
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_delivery_complete();
CREATE CONSTRAINT TRIGGER trg_dispatch_return_complete AFTER INSERT OR UPDATE ON public.dispatch_return
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_delivery_complete();
"""

FUNCTIONS_SQL = "\n\n".join(
    (
        SUMS_SQL,
        SHIPMENT_SQL,
        DRAW_SQL,
        LINE_GUARD_SQL,
        PROOF_SQL,
        RETURN_SQL,
        RECEIPT_SQL,
        STOCK_SQL,
        LEDGER_GUARD_SQL,
        COMPLETE_SQL,
    )
)


def _reverse_functions() -> str:
    """The new triggers and functions go in the opposite order, then the earlier texts come back."""
    drops = []
    for line in FUNCTIONS_SQL.splitlines():
        words = line.split()
        if line.startswith("CREATE FUNCTION"):
            name = words[2].split("(")[0]
            args = [a.split() for a in line.split("(", 1)[1].split(")")[0].split(", ") if a]
            drops.append(f"DROP FUNCTION IF EXISTS {name}({', '.join(a[1] for a in args if a[0] != 'OUT')});")
        elif line.startswith(("CREATE TRIGGER", "CREATE CONSTRAINT TRIGGER")):
            name = words[words.index("TRIGGER") + 1]
            drops.append(f"DROP TRIGGER IF EXISTS {name} ON {words[words.index('ON') + 1]};")
    return "\n".join([*reversed(drops), *(_old(module, name) for name, module in REPLACED.items())])


def _ours(table: str, cols: list[str]) -> bool:
    return table in DELIVERY_TABLES or (len(cols) == 1 and cols[0] in ADDED_COLUMNS)


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [[*DELIVERY_TABLES, *_stock.STOCK_TABLES]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")) or not _ours(table, list(cols)):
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
        cur.execute(_p04.CONSTRAINTS_SQL, [[*DELIVERY_TABLES, *_stock.STOCK_TABLES]])
        for conname, table, _contype, cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX) and _ours(table, list(cols)):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0906_phase09_delivery"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=_reverse_functions()),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
