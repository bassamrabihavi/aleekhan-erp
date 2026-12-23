"""PHASE_09 / 09.2 part A (WORK-AHEAD): database guards of the dispatch core (reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5, 6, 7.1.

Defence in depth under the 09.3 engine, same conventions as 0031 / 0040 / 0047 / 0052 (fixed ``search_path``, tables
qualified with ``public.``, immutability -> SQLSTATE 23001, invariant -> 23514, the rule name always in the message).
Reused: ``platform_touch_row``, ``platform_reject_mutation``, ``platform_reject_terminal_update``,
``platform_immutable_columns`` (0002 / 0008), ``phase03_state_guard`` (0031).

1. Row version / ``updated_at`` on every table; an UPDATE without a person (``updated_by``) is refused. No DELETE except the lines
   of a DRAFT shipment. A document line is never removed, because a DELETE names nobody (REV-0941): its author corrects
   it, or the document is cancelled and entered again.
2. Life cycles. The shipment edges are those of ``dispatch.rules.SHIPMENT_MACHINE``. **Part A refuses every entry into
   PICKED or later** (``phase09_unproven_state_closed``), because no pick or departure can be proved yet. Part B
   replaces that one function by the proof.
3. Shipment lines (written only while the shipment is DRAFT): serial, order line and customer agree, the order line is
   CONFIRMED, and the not cancelled lines of a serial together stay within the ordered quantity.
4. Match (DRAFT -> DOCUMENT_MATCHED): at least one line; every line names a document line of the same serial and
   customer; the document is ENTERED or MATCHED; the matcher did not enter it; Σ drawn <= quantity of the document line
   (INV-09-06); the ordered quantity is checked again.
5. ``drawn_qty`` is written by ``phase09_shipment_draw`` in the transaction of the shipment and is always the exact sum
   of the live matched lines; any other value is refused. Back to DRAFT and CANCELLED give it back. The document
   becomes MATCHED with its first match and stays so.
6. A document is corrected only while it is ENTERED and only by the person who entered it, so nobody matches content he
   wrote. The database knows only the person that a statement names (``updated_by``).
7. A document is not cancelled while a matched, not cancelled shipment line uses it.

Lock order: shipment -> order lines -> documents -> document lines, rows of one kind in id order. A command that writes
lines must lock their parent first, and all order lines in id order: PostgreSQL locks an updated line before its trigger
runs. A wrong order ends in a deadlock error, never in a wrong sum. The sums need READ
COMMITTED, the project default; documents, plans and transitions in any other isolation level are refused (REV-0942, 0947).

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE09_TABLES = (
    "fg_location",
    "dispatch_sales_document",
    "dispatch_sales_document_line",
    "dispatch_shipment",
    "dispatch_shipment_line",
)
# The lines of a DRAFT shipment can be removed (their guard rules it), nothing else.
NO_DELETE = tuple(t for t in PHASE09_TABLES if t != "dispatch_shipment_line")
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("fg_location", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
    ("dispatch_sales_document", "state"): (
        ">ENTERED",
        "ENTERED>MATCHED",
        "ENTERED>CONFLICT",
        "ENTERED>CANCELLED",
        "MATCHED>CONFLICT",
        "MATCHED>CANCELLED",
        "CONFLICT>CANCELLED",
    ),
    ("dispatch_shipment", "state"): (
        ">DRAFT",
        "DRAFT>DOCUMENT_MATCHED",
        "DRAFT>CANCELLED",
        "DOCUMENT_MATCHED>PICKED",
        "DOCUMENT_MATCHED>DRAFT",
        "DOCUMENT_MATCHED>CANCELLED",
        "PICKED>DISPATCHED",
        "PICKED>DRAFT",
        "PICKED>CANCELLED",
        "DISPATCHED>CUSTOMER_RECEIVED",
        "DISPATCHED>RETURN_PENDING",
        "CUSTOMER_RECEIVED>RETURN_PENDING",
        "CUSTOMER_RECEIVED>RECONCILED",
        "RETURN_PENDING>RECONCILED",
    ),
}
TERMINAL = {
    "fg_location": ("status", "RETIRED"),
    "dispatch_sales_document": ("state", "CANCELLED"),
    "dispatch_shipment": ("state", "RECONCILED", "CANCELLED"),
}
IMMUTABLE = {
    "fg_location": ("id", "code", "kind", "created_by_id"),
    "dispatch_sales_document": ("id", "source", "entered_by_id", "created_by_id"),
    "dispatch_sales_document_line": ("id", "sales_document_id", "created_by_id"),
    "dispatch_shipment": ("id", "shipment_no", "customer_id", "created_by_id"),
    "dispatch_shipment_line": ("id", "shipment_id", "created_by_id"),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
# table -> (state column, open state, {column of a step: target states that may write it})
STEPS: dict[str, tuple[str, str, dict[str, str]]] = {
    "dispatch_sales_document": (
        "state",
        "ENTERED",
        {"matched_by_id": "MATCHED", "matched_at": "MATCHED", "cancel_reason": "CANCELLED"},
    ),
    "dispatch_shipment": (
        "state",
        "DRAFT",
        {
            "document_matched_by_id": "DOCUMENT_MATCHED,DRAFT",
            "document_matched_at": "DOCUMENT_MATCHED,DRAFT",
            "reopen_reason": "DRAFT,DOCUMENT_MATCHED",
            "cancel_reason": "CANCELLED",
            "dispatched_by_id": "DISPATCHED",
            "dispatched_at": "DISPATCHED",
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

    for t in PHASE09_TABLES:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
        add(f"trg_{t}_a_actor", t, "BEFORE UPDATE", "phase09_actor_named()")
    for t in NO_DELETE:
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    for t, (col, *states) in TERMINAL.items():
        call = f"platform_reject_terminal_update({args(col, *states)})"
        add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", call)
    for t, cols in IMMUTABLE.items():
        add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({args(*cols)})")
    for (t, col), edges in LIFECYCLES.items():
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args(col, *edges)})")
    for t, (col, open_state, steps) in STEPS.items():
        call = f"phase09_frozen_content({args(col, open_state, col, *steps, *_VOL)})"
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", call)
        pairs = args(col, *(v for item in steps.items() for v in item))
        add(f"trg_{t}_d_step_columns", t, "BEFORE UPDATE", f"phase09_set_on_transition({pairs})")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ generic
-- TG_ARGV[0] = state column, [1] = the open state, [2..] = columns ruled elsewhere: every other column changes only
-- while the row is and stays in the open state (never together with a transition).
CREATE FUNCTION phase09_frozen_content() RETURNS trigger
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
CREATE FUNCTION phase09_set_on_transition() RETURNS trigger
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

CREATE FUNCTION phase09_actor_named() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.updated_by_id IS NULL THEN
        RAISE EXCEPTION 'ck_%_actor_named: a change names its person (updated_by)', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- A sum is right only if it sees what was committed while the statement waited for a lock.
CREATE FUNCTION phase09_require_read_committed() RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'ck_phase09_read_committed: dispatch documents and quantities are changed only in READ COMMITTED (it is %)',
            current_setting('transaction_isolation') USING ERRCODE = 'check_violation';
    END IF;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ sums
-- What live matched lines take from one document line. Part B subtracts what a departure recorded by mistake gives
-- back when its goods are counted (DISCOVERY 6.3).
CREATE FUNCTION phase09_document_line_drawn(p_document_line uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(l.qty), 0)::bigint
      FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
     WHERE l.document_line_id = p_document_line AND s.state NOT IN ('DRAFT', 'CANCELLED');
$fn$;

-- Quantity of a serial in all not cancelled shipments, drafts included, without the line p_except. Part B subtracts
-- refused, lost and returned goods, which are owed again (DISCOVERY 6.2).
CREATE FUNCTION phase09_serial_planned(p_serial uuid, p_except uuid) RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(l.qty), 0)::bigint
      FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
     WHERE l.serial_id = p_serial AND l.id IS DISTINCT FROM p_except AND s.state <> 'CANCELLED';
$fn$;

-- ------------------------------------------------------------------------------------------ part A stop
-- PART B REPLACES THIS FUNCTION (CREATE OR REPLACE) by the proof of the pick, the departure and what follows.
-- The open states are listed, so an unknown state is refused too.
CREATE FUNCTION phase09_unproven_state_closed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.state NOT IN ('DRAFT', 'DOCUMENT_MATCHED', 'CANCELLED') THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_pick_not_provable: a shipment cannot become % before the finished goods stock exists (PHASE_09 part B)', NEW.state
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_shipment_a_closed BEFORE INSERT OR UPDATE ON public.dispatch_shipment
    FOR EACH ROW EXECUTE FUNCTION phase09_unproven_state_closed();

-- ------------------------------------------------------------------------------------------ sales document
CREATE FUNCTION phase09_sales_document_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    in_use boolean;
BEGIN
    PERFORM public.phase09_require_read_committed();
    IF NEW.state = OLD.state THEN
        IF NEW.state = 'ENTERED' AND NEW.updated_by_id IS DISTINCT FROM NEW.entered_by_id THEN
            RAISE EXCEPTION 'ck_dispatch_sales_document_author_only: only the person who entered a document corrects it'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.customer_id <> OLD.customer_id AND EXISTS (
            SELECT 1 FROM public.dispatch_sales_document_line l JOIN public.identity_serial s ON s.id = l.serial_id
             WHERE l.sales_document_id = NEW.id AND s.customer_id <> NEW.customer_id) THEN
            RAISE EXCEPTION 'ck_dispatch_sales_document_line_customer: a line names a serial of another customer'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.state IN ('MATCHED', 'CANCELLED') THEN
        in_use := EXISTS (
            SELECT 1 FROM public.dispatch_sales_document_line d
              JOIN public.dispatch_shipment_line l ON l.document_line_id = d.id
              JOIN public.dispatch_shipment s ON s.id = l.shipment_id
             WHERE d.sales_document_id = NEW.id AND s.state NOT IN ('DRAFT', 'CANCELLED'));
        IF NEW.state = 'MATCHED' AND NOT in_use THEN
            RAISE EXCEPTION 'ck_dispatch_sales_document_matched_by_shipment: a document becomes MATCHED only by the match of a shipment'
                USING ERRCODE = 'check_violation';
        ELSIF NEW.state = 'CANCELLED' AND in_use THEN
            RAISE EXCEPTION 'ck_dispatch_sales_document_in_use: a document is not cancelled while a live shipment uses it'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_sales_document_g_guard BEFORE UPDATE ON public.dispatch_sales_document
    FOR EACH ROW EXECUTE FUNCTION phase09_sales_document_guard();

CREATE FUNCTION phase09_sales_document_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    who uuid;
    d record;
BEGIN
    PERFORM public.phase09_require_read_committed();
    IF NEW.drawn_qty <> public.phase09_document_line_drawn(NEW.id) THEN
        RAISE EXCEPTION 'ck_dispatch_sales_document_line_drawn_exact: drawn_qty is exactly what live matched shipment lines draw, written by the database'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND (NEW.line_no, NEW.serial_id, NEW.qty) = (OLD.line_no, OLD.serial_id, OLD.qty) THEN
        RETURN NEW;
    END IF;
    who := CASE WHEN TG_OP = 'INSERT' THEN NEW.created_by_id ELSE NEW.updated_by_id END;
    SELECT state, entered_by_id, customer_id INTO d
      FROM public.dispatch_sales_document WHERE id = NEW.sales_document_id FOR NO KEY UPDATE;
    IF d.state IS DISTINCT FROM 'ENTERED' THEN
        RAISE EXCEPTION 'ck_dispatch_sales_document_line_frozen: the lines change only while the document is ENTERED (it is %)', d.state
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF who IS DISTINCT FROM d.entered_by_id THEN
        RAISE EXCEPTION 'ck_dispatch_sales_document_line_author_only: only the person who entered a document writes its lines'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.identity_serial WHERE id = NEW.serial_id AND customer_id = d.customer_id) THEN
        RAISE EXCEPTION 'ck_dispatch_sales_document_line_customer: the serial belongs to another customer than the document'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_sales_document_line_g_guard
    BEFORE INSERT OR UPDATE ON public.dispatch_sales_document_line
    FOR EACH ROW EXECUTE FUNCTION phase09_sales_document_line_guard();

-- ------------------------------------------------------------------------------------------ shipment lines
CREATE FUNCTION phase09_shipment_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
    o record;
BEGIN
    SELECT state, customer_id INTO s FROM public.dispatch_shipment
     WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.shipment_id ELSE NEW.shipment_id END FOR NO KEY UPDATE;
    IF s.state IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_draft_only: the lines change only while the shipment is DRAFT (it is %)', s.state
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    -- part B: the results of a delivery are written after the departure, by their own rule
    IF NEW.received_qty <> 0 OR NEW.refused_qty <> 0 OR NEW.lost_qty <> 0 THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_results_after_departure: received, refused and lost are 0 before the departure'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND (NEW.serial_id, NEW.order_line_id, NEW.qty) = (OLD.serial_id, OLD.order_line_id, OLD.qty) THEN
        RETURN NEW;  -- line_no or the document line, which the match checks
    END IF;
    PERFORM public.phase09_require_read_committed();
    SELECT l.serial_id, l.status, l.quantity, c.customer_id, i.customer_id AS serial_customer_id INTO o
      FROM public.commercial_customer_order_line l
      JOIN public.commercial_customer_order c ON c.id = l.order_id
      LEFT JOIN public.identity_serial i ON i.id = l.serial_id
     WHERE l.id = NEW.order_line_id FOR NO KEY UPDATE OF l;
    IF o.serial_id IS DISTINCT FROM NEW.serial_id THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_serial_of_order_line: the serial is not the serial of the order line'
            USING ERRCODE = 'check_violation';
    END IF;
    IF o.customer_id IS DISTINCT FROM s.customer_id OR o.serial_customer_id IS DISTINCT FROM s.customer_id THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_customer: order line and serial belong to another customer than the shipment'
            USING ERRCODE = 'check_violation';
    END IF;
    IF o.status <> 'CONFIRMED' THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_order_line_live: the order line is %', o.status
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase09_serial_planned(NEW.serial_id, NEW.id) + NEW.qty > o.quantity THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_within_order: the not cancelled shipment lines of a serial exceed its ordered quantity'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_shipment_line_g_guard BEFORE INSERT OR UPDATE OR DELETE ON public.dispatch_shipment_line
    FOR EACH ROW EXECUTE FUNCTION phase09_shipment_line_guard();

-- at COMMIT: a document line is named only by lines of a shipment that was matched
CREATE FUNCTION phase09_shipment_line_link() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line l JOIN public.dispatch_shipment s ON s.id = l.shipment_id
                WHERE l.id = NEW.id AND l.document_line_id IS NOT NULL AND s.document_matched_at IS NULL) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_document_only_matched: a line names a document line only when its shipment is matched'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_dispatch_shipment_line_link AFTER INSERT OR UPDATE ON public.dispatch_shipment_line
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase09_shipment_line_link();

-- ------------------------------------------------------------------------------------------ shipment
CREATE FUNCTION phase09_shipment_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bad record;
BEGIN
    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    PERFORM public.phase09_require_read_committed();
    IF NEW.state = 'DRAFT' THEN
        IF NEW.reopen_reason IS NULL THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_reopen_needs_reason: the way back to DRAFT needs a reason'
                USING ERRCODE = 'check_violation';
        END IF;
        NEW.document_matched_by_id := NULL;
        NEW.document_matched_at := NULL;
        RETURN NEW;
    END IF;
    IF NEW.state <> 'DOCUMENT_MATCHED' THEN
        RETURN NEW;
    END IF;

    NEW.reopen_reason := NULL;
    IF NEW.document_matched_by_id IS DISTINCT FROM NEW.updated_by_id THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_matcher_is_actor: the matcher is the person who takes the step'
            USING ERRCODE = 'check_violation';
    END IF;
    -- locks: order lines, documents, document lines; each kind in id order
    PERFORM 1 FROM public.commercial_customer_order_line
     WHERE id IN (SELECT order_line_id FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id)
     ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.dispatch_sales_document
     WHERE id IN (SELECT d.sales_document_id FROM public.dispatch_shipment_line l
                    JOIN public.dispatch_sales_document_line d ON d.id = l.document_line_id
                   WHERE l.shipment_id = NEW.id)
     ORDER BY id FOR NO KEY UPDATE;
    PERFORM 1 FROM public.dispatch_sales_document_line
     WHERE id IN (SELECT document_line_id FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id)
     ORDER BY id FOR NO KEY UPDATE;

    IF NOT EXISTS (SELECT 1 FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_has_lines: a shipment without lines is not matched'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line WHERE shipment_id = NEW.id AND document_line_id IS NULL) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_every_line_documented: every line needs a sales document line'
            USING ERRCODE = 'check_violation';
    END IF;
    FOR bad IN
        SELECT l.serial_id, d.serial_id AS doc_serial_id, h.customer_id, h.state, h.entered_by_id,
               o.status AS order_line_status
          FROM public.dispatch_shipment_line l
          JOIN public.dispatch_sales_document_line d ON d.id = l.document_line_id
          JOIN public.dispatch_sales_document h ON h.id = d.sales_document_id
          JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
         WHERE l.shipment_id = NEW.id
    LOOP
        IF bad.serial_id <> bad.doc_serial_id OR bad.customer_id <> NEW.customer_id THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_document_fits: a document line is for another serial or customer than the shipment line'
                USING ERRCODE = 'check_violation';
        END IF;
        IF bad.state NOT IN ('ENTERED', 'MATCHED') THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_document_usable: the sales document is %', bad.state
                USING ERRCODE = 'check_violation';
        END IF;
        IF bad.entered_by_id = NEW.document_matched_by_id THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_matched_by_other: who entered the sales document does not match it'
                USING ERRCODE = 'check_violation';
        END IF;
        IF bad.order_line_status <> 'CONFIRMED' THEN
            RAISE EXCEPTION 'ck_dispatch_shipment_line_order_line_live: the order line is %', bad.order_line_status
                USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;
    IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line l
                 JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
                WHERE l.shipment_id = NEW.id AND public.phase09_serial_planned(l.serial_id, NULL) > o.quantity) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_line_within_order: the not cancelled shipment lines of a serial exceed its ordered quantity'
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM public.dispatch_shipment_line l
                 JOIN public.dispatch_sales_document_line d ON d.id = l.document_line_id
                WHERE l.shipment_id = NEW.id
                GROUP BY d.id, d.qty
               HAVING sum(l.qty) + public.phase09_document_line_drawn(d.id) > d.qty) THEN
        RAISE EXCEPTION 'ck_dispatch_shipment_document_quantity: the lines draw more than is left of a sales document line'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_dispatch_shipment_g_guard BEFORE UPDATE ON public.dispatch_shipment
    FOR EACH ROW EXECUTE FUNCTION phase09_shipment_guard();

-- after a transition: write drawn_qty of the document lines this shipment names, mark the documents MATCHED,
-- clear the links on the way back to DRAFT
CREATE FUNCTION phase09_shipment_draw() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    ids uuid[] := ARRAY(SELECT DISTINCT document_line_id FROM public.dispatch_shipment_line
                         WHERE shipment_id = NEW.id AND document_line_id IS NOT NULL ORDER BY 1);
    d uuid;
BEGIN
    IF NEW.state = 'DOCUMENT_MATCHED' THEN  -- the guard holds the locks of both kinds already
        UPDATE public.dispatch_sales_document
           SET state = 'MATCHED', matched_by_id = NEW.document_matched_by_id, matched_at = NEW.document_matched_at,
               updated_by_id = NEW.updated_by_id
         WHERE state = 'ENTERED'
           AND id IN (SELECT sales_document_id FROM public.dispatch_sales_document_line WHERE id = ANY (ids));
    END IF;
    FOREACH d IN ARRAY ids LOOP
        -- the lock first, then a new statement: the sum sees everything committed before the lock was given
        PERFORM 1 FROM public.dispatch_sales_document_line WHERE id = d FOR NO KEY UPDATE;
        UPDATE public.dispatch_sales_document_line
           SET drawn_qty = public.phase09_document_line_drawn(d), updated_by_id = NEW.updated_by_id
         WHERE id = d AND drawn_qty <> public.phase09_document_line_drawn(d);
    END LOOP;
    IF NEW.state = 'DRAFT' THEN
        UPDATE public.dispatch_shipment_line SET document_line_id = NULL, updated_by_id = NEW.updated_by_id
         WHERE shipment_id = NEW.id AND document_line_id IS NOT NULL;
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_dispatch_shipment_draw AFTER UPDATE ON public.dispatch_shipment
    FOR EACH ROW WHEN (OLD.state IS DISTINCT FROM NEW.state) EXECUTE FUNCTION phase09_shipment_draw();
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_dispatch_shipment_draw ON public.dispatch_shipment;
DROP FUNCTION IF EXISTS phase09_shipment_draw();
DROP TRIGGER IF EXISTS trg_dispatch_shipment_g_guard ON public.dispatch_shipment;
DROP FUNCTION IF EXISTS phase09_shipment_guard();
DROP TRIGGER IF EXISTS trg_dispatch_shipment_line_link ON public.dispatch_shipment_line;
DROP FUNCTION IF EXISTS phase09_shipment_line_link();
DROP TRIGGER IF EXISTS trg_dispatch_shipment_line_g_guard ON public.dispatch_shipment_line;
DROP FUNCTION IF EXISTS phase09_shipment_line_guard();
DROP TRIGGER IF EXISTS trg_dispatch_sales_document_line_g_guard ON public.dispatch_sales_document_line;
DROP FUNCTION IF EXISTS phase09_sales_document_line_guard();
DROP TRIGGER IF EXISTS trg_dispatch_sales_document_g_guard ON public.dispatch_sales_document;
DROP FUNCTION IF EXISTS phase09_sales_document_guard();
DROP TRIGGER IF EXISTS trg_dispatch_shipment_a_closed ON public.dispatch_shipment;
DROP FUNCTION IF EXISTS phase09_unproven_state_closed();
DROP FUNCTION IF EXISTS phase09_serial_planned(uuid, uuid);
DROP FUNCTION IF EXISTS phase09_document_line_drawn(uuid);
DROP FUNCTION IF EXISTS phase09_require_read_committed();
DROP FUNCTION IF EXISTS phase09_actor_named();
DROP FUNCTION IF EXISTS phase09_set_on_transition();
DROP FUNCTION IF EXISTS phase09_frozen_content();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE09_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE09_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0900_phase09_dispatch_core"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
