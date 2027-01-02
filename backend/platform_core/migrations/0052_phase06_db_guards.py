"""PHASE_06 / 06.2 database guards (reversible). Design: docs/db/ERD.md section 11 "PHASE_06 guards".

Defence in depth under the 06.3 engine, same conventions as 0031 / 0040 / 0047 (fixed ``search_path``, tables
qualified with ``public.``, immutability / append-only -> SQLSTATE 23001 restrict_violation, invariant -> 23514
check_violation, the rule name always in the message). Generic functions reused: ``platform_touch_row``,
``platform_bump_row``, ``platform_reject_mutation``, ``platform_reject_terminal_update``,
``platform_immutable_columns`` (0002 / 0008), ``phase03_state_guard``, ``phase03_frozen_content`` (0031),
``phase05_child_of_open`` (0047).

1. Row version / ``updated_at`` on every mutable PHASE_06 table; no DELETE of any row (history is evidence).
   Append-only: stock ledger, receipts, raw cells, snapshot lines, GAP receipt allocations, ETA revisions,
   requirement runs and rows. Children change only while their parent is open (snapshot lines: STAGED;
   findings: OPEN reconciliation; count lines: OPEN count; separation lines: OPEN separation; supply order
   lines: OPEN / PARTIALLY_RECEIVED order).
2. Lifecycles (``phase03_state_guard``, edges = PHASE_06_DISCOVERY section 8), terminal states immutable,
   decided content frozen (profile revisions, counts, snapshots, reconciliations, separation lines).
3. Stock (INV-06-01 / -02 / -03, WH-02): every ledger insert updates ``warehouse_lot_balance`` in the same
   statement (``phase06_ledger_post``): the lot is read ``FOR SHARE`` (``FOR UPDATE`` for a REVERSAL, see 5.),
   the balance rows are locked ``FOR UPDATE``
   in location order (no deadlock), a posting that would make ``on_hand_qty`` negative is refused
   (``NEGATIVE_STOCK_REFUSED``) and so is one that would take reserved stock (``RESERVED_STOCK_NOT_FREE``; no
   location may go negative or lose covered reservations on a MOVE). Balances are written only from inside
   these triggers (``pg_trigger_depth() >= 2``, not spoofable by a session) and never deleted; the CHECKs
   ``on_hand_qty >= 0`` / ``reserved_qty <= on_hand_qty`` stay the last line.
4. Reservations (WH-02 / WH-03, INV-06-05 / -06): a reservation locks its lot (``FOR SHARE``), separation line
   and balance (``FOR UPDATE``); the lot must be RELEASED; Σ per separation line never exceeds the requirement;
   its open quantity is added to ``reserved_qty`` under the balance lock (``RESERVATION_EXCEEDS_FREE_STOCK``).
   ``issued_qty`` changes only by ISSUE ledger entries; an ISSUE needs an active, not suspended reservation of
   the same lot / location / serial and never exceeds what is left. A lot leaves RELEASED only after its
   active reservations are suspended; it returns to RELEASED only without an ACTIVE hold.
5. GAP (WH-04, INV-06-07): ``qty_open`` falls only through ``warehouse_gap_receipt_allocation`` rows (trigger
   lowers it under the GAP row lock); an allocation names a RECEIPT ledger entry of the same material that is
   not reversed and never allocates more than that entry received. Allocation and reversal of one receipt
   entry serialise on its lot row (``FOR UPDATE``, taken BEFORE either check): a receipt entry with any GAP
   allocation is never reversed (``RECEIPT_ALLOCATED_TO_GAP``, REV-0611) and a reversed one is never
   allocated. Whether an allocated receipt may be reversed with the GAP re-opened is DEC-098 (open): not
   implemented here.
6. Rahkaran snapshot (WH-01, INV-06-09, DEC-016 open): one snapshot per batch of source ``rahkaran_excel``;
   ACCOUNTED only from a VALIDATED / APPLIED batch, with ``as_of``, by a person other than the uploader and
   never older than an accounted one; content frozen after STAGED; lines append-only while STAGED. Raw cells
   (WH-05) only while their batch is RECEIVED / STAGED, never changed.
7. Profiles / reconciliation / supply: a current profile revision is an APPROVED revision of the profile; a
   reconciliation starts only on an ACCOUNTED snapshot and is SIGNED_OFF only without an OPEN finding; a
   supply order line names an APPROVED / ORDERED requisition of the same material; an ETA revision supersedes
   the previous one of the same order / line; a receipt names an open supply order.
8. View ``supply_order_line_received_v``: received quantity of a supply order line = RECEIPT ledger entries of
   its lots that are not reversed (INV-06-08; Supply never writes it).
9. Every Django-generated FK / UNIQUE / index name of the PHASE_06 tables gets the ``fk_`` / ``uq_`` / ``ix_``
   convention (exactly reversible, same mechanism as 0031 / 0040 / 0047).

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE06_TABLES = (
    "integration_import_profile",
    "integration_import_profile_revision",
    "integration_source_cell",
    "integration_reconciliation",
    "integration_reconciliation_finding",
    "warehouse_location",
    "warehouse_receipt",
    "warehouse_material_lot",
    "warehouse_lot_balance",
    "warehouse_quality_hold",
    "warehouse_separation",
    "warehouse_separation_line",
    "warehouse_reservation",
    "warehouse_cycle_count",
    "warehouse_cycle_count_line",
    "warehouse_source_snapshot",
    "warehouse_source_snapshot_line",
    "warehouse_stock_ledger",
    "warehouse_gap_case",
    "warehouse_gap_receipt_allocation",
    "supply_supplier",
    "supply_purchase_requisition",
    "supply_order",
    "supply_order_line",
    "supply_eta_revision",
    "supply_requirement_run",
    "supply_requirement_row",
)
APPEND_ONLY = (
    "integration_source_cell",
    "warehouse_receipt",
    "warehouse_source_snapshot_line",
    "warehouse_stock_ledger",
    "warehouse_gap_receipt_allocation",
    "supply_eta_revision",
    "supply_requirement_run",
    "supply_requirement_row",
)
BUMP = ("warehouse_lot_balance",)  # no created_at column
TOUCH = tuple(t for t in PHASE06_TABLES if t not in APPEND_ONLY and t not in BUMP)
NO_DELETE = tuple(t for t in PHASE06_TABLES if t not in APPEND_ONLY)
# child -> (parent table, FK column, comma list of open parent states, events)
OPEN_CHILDREN = {
    "warehouse_source_snapshot_line": ("warehouse_source_snapshot", "snapshot_id", "STAGED", "INSERT"),
    "integration_reconciliation_finding": (
        "integration_reconciliation",
        "reconciliation_id",
        "OPEN",
        "INSERT OR UPDATE",
    ),
    "warehouse_cycle_count_line": ("warehouse_cycle_count", "cycle_count_id", "OPEN", "INSERT OR UPDATE"),
    "warehouse_separation_line": ("warehouse_separation", "separation_id", "OPEN", "INSERT OR UPDATE"),
    "supply_order_line": ("supply_order", "supply_order_id", "OPEN,PARTIALLY_RECEIVED", "INSERT OR UPDATE"),
}
TERMINAL = {
    "warehouse_location": ("status", "RETIRED"),
    "integration_import_profile": ("status", "RETIRED"),
    "integration_import_profile_revision": ("status", "REJECTED", "RETIRED"),
    "integration_reconciliation": ("status", "SIGNED_OFF", "CANCELLED"),
    "integration_reconciliation_finding": ("status", "DECIDED"),
    "warehouse_material_lot": ("quality_status", "REJECTED"),
    "warehouse_quality_hold": ("status", "RELEASED", "LOT_REJECTED"),
    "warehouse_separation": ("status", "CLOSED", "CANCELLED"),
    "warehouse_separation_line": ("state", "CLOSED", "RELEASED"),
    "warehouse_reservation": ("state", "ISSUED", "RELEASED", "CLOSED"),
    "warehouse_cycle_count": ("status", "APPROVED", "REJECTED", "CANCELLED"),
    "warehouse_source_snapshot": ("status", "SUPERSEDED", "REJECTED"),
    "warehouse_gap_case": ("state", "CLOSED", "CANCELLED"),
    "supply_purchase_requisition": ("status", "REJECTED", "CANCELLED", "ORDERED"),
    "supply_order": ("status", "CANCELLED", "CLOSED"),
}
IMMUTABLE = {
    "warehouse_location": ("id", "code", "kind", "parent_id", "created_by_id"),
    "integration_import_profile": ("id", "code", "source_id", "target", "created_by_id"),
    "integration_import_profile_revision": (
        "id",
        "profile_id",
        "revision_no",
        "proposed_by_id",
        "created_by_id",
    ),
    "integration_reconciliation": ("id", "source_snapshot_id", "operational_as_of", "created_by_id"),
    "integration_reconciliation_finding": (
        "id",
        "reconciliation_id",
        "material_id",
        "entity_reference",
        "erp_value",
        "operational_value",
        "uom_id",
        "difference",
        "created_by_id",
    ),
    "warehouse_material_lot": (
        "id",
        "material_id",
        "lot_no",
        "lot_kind",
        "parent_lot_id",
        "uom_id",
        "owner_kind",
        "owner_customer_id",
        "receipt_id",
        "supply_order_line_id",
        "created_by_id",
    ),
    "warehouse_lot_balance": ("id", "lot_id", "location_id"),
    "warehouse_quality_hold": (
        "id",
        "lot_id",
        "kind",
        "reason",
        "applied_by_id",
        "applied_at",
        "created_by_id",
    ),
    "warehouse_separation": (
        "id",
        "separation_no",
        "serial_id",
        "technical_package_id",
        "bom_revision_id",
        "required_grade_text",
        "requested_by_id",
        "created_by_id",
    ),
    "warehouse_separation_line": (
        "id",
        "separation_id",
        "material_id",
        "material_role_code",
        "colour_id",
        "finish_id",
        "bom_qty",
        "bom_uom_id",
        "uom_id",
        "created_by_id",
    ),
    "warehouse_reservation": (
        "id",
        "separation_id",
        "separation_line_id",
        "serial_id",
        "material_id",
        "lot_id",
        "location_id",
        "qty",
        "uom_id",
        "reserved_by_id",
        "reserved_at",
        "created_by_id",
    ),
    "warehouse_cycle_count": ("id", "count_no", "kind", "blind", "created_by_id"),
    "warehouse_cycle_count_line": (
        "id",
        "cycle_count_id",
        "material_id",
        "lot_id",
        "location_id",
        "uom_id",
        "created_by_id",
    ),
    "warehouse_source_snapshot": ("id", "import_batch_id", "source_id", "created_by_id"),
    "warehouse_gap_case": (
        "id",
        "gap_no",
        "serial_id",
        "material_id",
        "separation_line_id",
        "qty_original",
        "uom_id",
        "raised_by_id",
        "created_by_id",
    ),
    "supply_supplier": ("id", "code", "created_by_id"),
    "supply_purchase_requisition": (
        "id",
        "requisition_no",
        "material_id",
        "qty",
        "uom_id",
        "origin",
        "gap_case_id",
        "requirement_run_id",
        "requested_by_id",
        "created_by_id",
    ),
    "supply_order": ("id", "order_no", "supplier_id", "created_by_id"),
    "supply_order_line": (
        "id",
        "supply_order_id",
        "line_no",
        "purchase_requisition_id",
        "material_id",
        "ordered_qty",
        "uom_id",
        "created_by_id",
    ),
}
_RES_EDGES = (
    ">RESERVED",
    "RESERVED>PARTIALLY_ISSUED",
    "RESERVED>ISSUED",
    "PARTIALLY_ISSUED>ISSUED",
    "RESERVED>RELEASED",
    "PARTIALLY_ISSUED>CLOSED",
)
_LINE_EDGES = (
    ">REQUESTED",
    "REQUESTED>RESERVED",
    "REQUESTED>SHORTAGE",
    "SHORTAGE>RESERVED",
    "RESERVED>SHORTAGE",
    "RESERVED>PARTIALLY_ISSUED",
    "SHORTAGE>PARTIALLY_ISSUED",
    "RESERVED>ISSUED",
    "PARTIALLY_ISSUED>ISSUED",
    "ISSUED>CLOSED",
    "PARTIALLY_ISSUED>CLOSED",
    "REQUESTED>RELEASED",
    "RESERVED>RELEASED",
    "SHORTAGE>RELEASED",
)
_GAP_OPEN = ("OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED")
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("warehouse_location", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
    ("integration_import_profile", "status"): (">DRAFT", "DRAFT>ACTIVE", "DRAFT>RETIRED", "ACTIVE>RETIRED"),
    ("integration_import_profile_revision", "status"): (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "APPROVED>RETIRED",
    ),
    ("integration_reconciliation", "status"): (">OPEN", "OPEN>SIGNED_OFF", "OPEN>CANCELLED"),
    ("integration_reconciliation_finding", "status"): (">OPEN", "OPEN>DECIDED"),
    ("warehouse_material_lot", "quality_status"): (
        ">QUARANTINE",
        ">RELEASED",
        "QUARANTINE>RELEASED",
        "RELEASED>ON_HOLD",
        "ON_HOLD>RELEASED",
        "QUARANTINE>REJECTED",
        "ON_HOLD>REJECTED",
    ),
    ("warehouse_quality_hold", "status"): (">ACTIVE", "ACTIVE>RELEASED", "ACTIVE>LOT_REJECTED"),
    ("warehouse_separation", "status"): (">OPEN", "OPEN>CLOSED", "OPEN>CANCELLED"),
    ("warehouse_separation_line", "state"): _LINE_EDGES,
    ("warehouse_reservation", "state"): _RES_EDGES,
    ("warehouse_cycle_count", "status"): (
        ">OPEN",
        "OPEN>SUBMITTED",
        "OPEN>CANCELLED",
        "SUBMITTED>APPROVED",
        "SUBMITTED>REJECTED",
    ),
    ("warehouse_source_snapshot", "status"): (
        ">STAGED",
        "STAGED>ACCOUNTED",
        "STAGED>REJECTED",
        "ACCOUNTED>SUPERSEDED",
    ),
    ("warehouse_gap_case", "state"): (
        ">OPEN",
        "OPEN>REFERRED_TO_SUPPLY",
        "REFERRED_TO_SUPPLY>SUPPLY_ANNOUNCED",
        *(f"{s}>CLOSED" for s in _GAP_OPEN),
        *(f"{s}>CANCELLED" for s in _GAP_OPEN),
    ),
    ("supply_supplier", "status"): (">ACTIVE", "ACTIVE>INACTIVE", "INACTIVE>ACTIVE"),
    ("supply_purchase_requisition", "status"): (
        ">SUBMITTED",
        "SUBMITTED>APPROVED",
        "SUBMITTED>REJECTED",
        "SUBMITTED>CANCELLED",
        "APPROVED>CANCELLED",
        "APPROVED>ORDERED",
    ),
    ("supply_order", "status"): (
        ">OPEN",
        "OPEN>PARTIALLY_RECEIVED",
        "OPEN>RECEIVED",
        "PARTIALLY_RECEIVED>RECEIVED",
        "PARTIALLY_RECEIVED>CLOSED",
        "RECEIVED>CLOSED",
        "OPEN>CANCELLED",
    ),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
# table -> (state column, comma list of open states, volatile columns)
FROZEN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "integration_import_profile_revision": (
        "status",
        "PROPOSED",
        ("status", "decided_by_id", "decided_at", "decision_reason", *_VOL),
    ),
    "integration_reconciliation": (
        "status",
        "OPEN",
        ("status", "signed_off_by_id", "signed_off_at", "cancel_reason", *_VOL),
    ),
    "warehouse_cycle_count": (
        "status",
        "OPEN",
        ("status", "submitted_at", "approved_by_id", "approved_at", "decision_reason", *_VOL),
    ),
    "warehouse_source_snapshot": (
        "status",
        "STAGED",
        ("status", "accounted_by_id", "accounted_at", "superseded_by_id", "reject_reason", *_VOL),
    ),
    "warehouse_separation_line": ("state", "REQUESTED", ("state", *_VOL)),
}


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    for t in TOUCH:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
    for t in BUMP:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_bump_row()")
    for t in NO_DELETE:
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    for t, (col, *states) in TERMINAL.items():
        args = ", ".join(f"'{a}'" for a in (col, *states))
        add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", f"platform_reject_terminal_update({args})")
    for t, cols in IMMUTABLE.items():
        args = ", ".join(f"'{c}'" for c in cols)
        add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({args})")
    for (t, col), edges in LIFECYCLES.items():
        args = ", ".join(f"'{a}'" for a in (col, *edges))
        suffix = "" if col in ("status", "state") else f"_{col}"
        add(f"trg_{t}_c_lifecycle{suffix}", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args})")
    for t, (col, open_states, volatile) in FROZEN.items():
        args = ", ".join(f"'{a}'" for a in (col, open_states, *volatile))
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", f"phase03_frozen_content({args})")
    for t, (parent, fk, open_list, events) in OPEN_CHILDREN.items():
        add(
            f"trg_{t}_e_open_only",
            t,
            f"BEFORE {events}",
            f"phase05_child_of_open('{parent}', '{fk}', '{open_list}')",
        )
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ locations
CREATE FUNCTION phase06_location_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    pk text;
    pst text;
BEGIN
    IF TG_OP = 'INSERT' AND NEW.parent_id IS NOT NULL THEN
        SELECT kind, status INTO pk, pst FROM public.warehouse_location WHERE id = NEW.parent_id FOR SHARE;
        IF pst IS DISTINCT FROM 'ACTIVE' OR NOT (
               (NEW.kind = 'ZONE' AND pk = 'WAREHOUSE') OR (NEW.kind = 'RACK' AND pk = 'ZONE')
            OR (NEW.kind = 'BIN' AND pk = 'RACK')) THEN
            RAISE EXCEPTION 'ck_warehouse_location_kind_order: a % sits under an ACTIVE % (WAREHOUSE > ZONE > RACK > BIN)',
                NEW.kind, CASE NEW.kind WHEN 'ZONE' THEN 'WAREHOUSE' WHEN 'RACK' THEN 'ZONE' ELSE 'RACK' END
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.status = 'RETIRED' AND OLD.status <> 'RETIRED' THEN
        IF EXISTS (SELECT 1 FROM public.warehouse_lot_balance
                    WHERE location_id = NEW.id AND on_hand_qty > 0) THEN
            RAISE EXCEPTION 'ck_warehouse_location_retire_empty: a location with stock cannot be retired'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.warehouse_location WHERE parent_id = NEW.id AND status = 'ACTIVE') THEN
            RAISE EXCEPTION 'ck_warehouse_location_retire_children: a location with ACTIVE children cannot be retired'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_location_guard BEFORE INSERT OR UPDATE ON public.warehouse_location
    FOR EACH ROW EXECUTE FUNCTION phase06_location_guard();

-- ------------------------------------------------------------------------------------------ receipts
CREATE FUNCTION phase06_receipt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.supply_order_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.supply_order
         WHERE id = NEW.supply_order_id AND status IN ('OPEN', 'PARTIALLY_RECEIVED') FOR SHARE) THEN
        RAISE EXCEPTION 'ck_warehouse_receipt_supply_order_open: a receipt names an OPEN / PARTIALLY_RECEIVED supply order'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_receipt_guard BEFORE INSERT ON public.warehouse_receipt
    FOR EACH ROW EXECUTE FUNCTION phase06_receipt_guard();

-- ------------------------------------------------------------------------------------------ lots
-- INV-06-04: a lot counts in its material's base unit; a remnant is of the same material / unit as its parent;
-- a supply order line of a lot is a line of the receipt's order for the same material. Quality status: a lot
-- leaves RELEASED only after its active reservations are suspended (INV-06-05), and is RELEASED again only when
-- no hold of it is ACTIVE (QA release, STATE_EVENT l.26).
CREATE FUNCTION phase06_lot_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM public.material_item WHERE id = NEW.material_id AND base_uom_id = NEW.uom_id) THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_uom_base: a lot counts in the base unit of its material (INV-06-04)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.parent_lot_id IS NOT NULL THEN
            SELECT material_id, uom_id INTO p FROM public.warehouse_material_lot WHERE id = NEW.parent_lot_id;
            IF p.material_id IS DISTINCT FROM NEW.material_id OR p.uom_id IS DISTINCT FROM NEW.uom_id THEN
                RAISE EXCEPTION 'ck_warehouse_material_lot_remnant_same_material: a remnant has the material and unit of its parent lot'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        IF NEW.supply_order_line_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.supply_order_line l
              JOIN public.warehouse_receipt r ON r.supply_order_id = l.supply_order_id
             WHERE l.id = NEW.supply_order_line_id AND r.id = NEW.receipt_id AND l.material_id = NEW.material_id) THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_order_line_of_receipt: the supply order line belongs to the receipt''s order and material'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.quality_status IS DISTINCT FROM OLD.quality_status THEN
        IF OLD.quality_status = 'RELEASED' AND EXISTS (
            SELECT 1 FROM public.warehouse_reservation
             WHERE lot_id = NEW.id AND state IN ('RESERVED', 'PARTIALLY_ISSUED') AND suspended_at IS NULL) THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_hold_suspends_reservations: suspend the active reservations of the lot first (INV-06-05)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.quality_status = 'RELEASED' AND EXISTS (
            SELECT 1 FROM public.warehouse_quality_hold WHERE lot_id = NEW.id AND status = 'ACTIVE') THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_release_no_active_hold: a lot with an ACTIVE hold is not RELEASED (QA_RELEASE_REQUIRED)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_material_lot_guard BEFORE INSERT OR UPDATE ON public.warehouse_material_lot
    FOR EACH ROW EXECUTE FUNCTION phase06_lot_guard();

CREATE FUNCTION phase06_hold_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.warehouse_material_lot WHERE id = NEW.lot_id AND quality_status = 'REJECTED') THEN
        RAISE EXCEPTION 'ck_warehouse_quality_hold_lot_not_rejected: a REJECTED lot takes no new hold'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_quality_hold_guard BEFORE INSERT ON public.warehouse_quality_hold
    FOR EACH ROW EXECUTE FUNCTION phase06_hold_guard();

-- ------------------------------------------------------------------------------------------ balances
-- Balances are the exact per (lot, location) sum of the ledger and of the open reservations: written only from
-- inside the PHASE_06 triggers (trigger depth >= 2 - a session cannot fake it), never deleted.
CREATE FUNCTION phase06_balance_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'DELETE' OR pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_warehouse_lot_balance_ledger_only: balances change only through stock ledger entries and reservations (%)', TG_OP
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_lot_balance_a_ledger_only BEFORE INSERT OR UPDATE OR DELETE
    ON public.warehouse_lot_balance FOR EACH ROW EXECUTE FUNCTION phase06_balance_guard();

-- ------------------------------------------------------------------------------------------ separations
CREATE FUNCTION phase06_separation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.identity_serial s
          JOIN public.engineering_technical_package p ON p.style_revision_id = s.style_revision_id
         WHERE s.id = NEW.serial_id AND s.status IN ('ALLOCATED', 'IN_PRODUCTION')
           AND p.id = NEW.technical_package_id AND p.status = 'RELEASED'
           AND p.released_bom_revision_id = NEW.bom_revision_id) THEN
        RAISE EXCEPTION 'ck_warehouse_separation_released_package: a separation follows the RELEASED package (and its pinned BOM revision) of the serial''s style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_separation_guard BEFORE INSERT ON public.warehouse_separation
    FOR EACH ROW EXECUTE FUNCTION phase06_separation_guard();

-- the requirement counts in the material's base unit; a different BOM unit needs an APPROVED conversion
-- (bom unit -> base unit, generic or of this material; DEC-017 open, INV-04-08)
CREATE FUNCTION phase06_separation_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.material_item WHERE id = NEW.material_id AND base_uom_id = NEW.uom_id) THEN
        RAISE EXCEPTION 'ck_warehouse_separation_line_uom_base: the requirement counts in the base unit of the material'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.conversion_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.material_uom_conversion
         WHERE id = NEW.conversion_id AND status = 'APPROVED' AND from_uom_id = NEW.bom_uom_id
           AND to_uom_id = NEW.uom_id AND (material_id IS NULL OR material_id = NEW.material_id) FOR SHARE) THEN
        RAISE EXCEPTION 'ck_warehouse_separation_line_conversion_approved: the conversion is an APPROVED factor from the BOM unit to the stock unit'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_separation_line_guard BEFORE INSERT OR UPDATE ON public.warehouse_separation_line
    FOR EACH ROW EXECUTE FUNCTION phase06_separation_line_guard();

-- ------------------------------------------------------------------------------------------ reservations
-- WH-02 / WH-03: lot RELEASED (read FOR SHARE: a concurrent hold waits / is seen), separation line locked FOR
-- UPDATE (Σ per line <= requirement), balance locked FOR UPDATE (reserved <= on hand). issued_qty only from the
-- ledger trigger.
CREATE FUNCTION phase06_reservation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    lt record;
    ln record;
    sp record;
    used numeric;
    delta numeric;
    b record;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT material_id, uom_id, quality_status INTO lt
          FROM public.warehouse_material_lot WHERE id = NEW.lot_id FOR SHARE;
        IF lt.quality_status IS DISTINCT FROM 'RELEASED' THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_lot_released: only a RELEASED lot is reserved (LOT_ON_QUALITY_HOLD / LOT_IN_QUARANTINE, WH-03; lot is %)',
                coalesce(lt.quality_status, 'missing') USING ERRCODE = 'check_violation';
        END IF;
        IF lt.material_id IS DISTINCT FROM NEW.material_id OR lt.uom_id IS DISTINCT FROM NEW.uom_id THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_lot_material_unit: the reservation has the material and unit of its lot'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.suspended_at IS NOT NULL THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_not_suspended_at_start: a new reservation is not suspended'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT * INTO ln FROM public.warehouse_separation_line WHERE id = NEW.separation_line_id FOR UPDATE;
        SELECT serial_id, status INTO sp FROM public.warehouse_separation WHERE id = NEW.separation_id FOR SHARE;
        IF ln.separation_id IS DISTINCT FROM NEW.separation_id OR ln.material_id IS DISTINCT FROM NEW.material_id
           OR ln.uom_id IS DISTINCT FROM NEW.uom_id OR ln.conversion_check = 'MISSING'
           OR ln.state IN ('ISSUED', 'CLOSED', 'RELEASED') THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_line_match: the reservation serves an open line of its separation with the same material / unit and a known conversion (UOM_CONVERSION_MISSING)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF sp.status IS DISTINCT FROM 'OPEN' OR sp.serial_id IS DISTINCT FROM NEW.serial_id THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_separation_open: the separation is OPEN and of the same serial'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT coalesce(sum(CASE WHEN state IN ('RELEASED', 'CLOSED') THEN issued_qty ELSE qty END), 0) INTO used
          FROM public.warehouse_reservation WHERE separation_line_id = NEW.separation_line_id;
        IF used + NEW.qty > ln.required_qty THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_within_requirement: RESERVATION_EXCEEDS_REQUIREMENT (% + % > %)',
                used, NEW.qty, ln.required_qty USING ERRCODE = 'check_violation';
        END IF;
    ELSE
        IF NEW.issued_qty IS DISTINCT FROM OLD.issued_qty AND pg_trigger_depth() < 2 THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_issued_by_ledger: issued_qty changes only through ISSUE ledger entries'
                USING ERRCODE = 'restrict_violation';
        END IF;
        IF OLD.suspended_at IS NOT NULL AND NEW.suspended_at IS NULL AND NOT EXISTS (
            SELECT 1 FROM public.warehouse_material_lot WHERE id = NEW.lot_id AND quality_status = 'RELEASED' FOR SHARE) THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_resume_lot_released: a suspended reservation resumes only on a RELEASED lot'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    delta := (CASE WHEN NEW.state IN ('RESERVED', 'PARTIALLY_ISSUED') THEN NEW.qty - NEW.issued_qty ELSE 0 END)
           - (CASE WHEN TG_OP = 'UPDATE' AND OLD.state IN ('RESERVED', 'PARTIALLY_ISSUED')
                   THEN OLD.qty - OLD.issued_qty ELSE 0 END);
    IF delta <> 0 THEN
        SELECT on_hand_qty, reserved_qty INTO b FROM public.warehouse_lot_balance
         WHERE lot_id = NEW.lot_id AND location_id = NEW.location_id FOR UPDATE;
        IF NOT FOUND OR b.reserved_qty + delta > b.on_hand_qty THEN
            RAISE EXCEPTION 'ck_warehouse_reservation_not_overbooked: RESERVATION_EXCEEDS_FREE_STOCK (WH-02; on hand %, reserved %, requested %)',
                coalesce(b.on_hand_qty, 0), coalesce(b.reserved_qty, 0), delta USING ERRCODE = 'check_violation';
        END IF;
        UPDATE public.warehouse_lot_balance SET reserved_qty = reserved_qty + delta
         WHERE lot_id = NEW.lot_id AND location_id = NEW.location_id;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_reservation_guard BEFORE INSERT OR UPDATE ON public.warehouse_reservation
    FOR EACH ROW EXECUTE FUNCTION phase06_reservation_guard();

-- ------------------------------------------------------------------------------------------ ledger
-- INV-06-01 / -02 / -06: one entry = one signed change of one or two balances, applied under row locks in
-- location order; never negative, never uncovering a reservation; ISSUE only out of an active reservation.
CREATE FUNCTION phase06_ledger_post() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    lt record;
    o record;
    rs record;
    b record;
BEGIN
    IF NEW.kind = 'REVERSAL' THEN
        -- REV-0611: the same lot lock as phase06_gap_allocation_guard, taken before the allocation check
        SELECT material_id, uom_id, quality_status, lot_kind, receipt_id INTO lt
          FROM public.warehouse_material_lot WHERE id = NEW.lot_id FOR UPDATE;
    ELSE
        SELECT material_id, uom_id, quality_status, lot_kind, receipt_id INTO lt
          FROM public.warehouse_material_lot WHERE id = NEW.lot_id FOR SHARE;
    END IF;
    IF NOT FOUND OR lt.material_id <> NEW.material_id OR lt.uom_id <> NEW.uom_id THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_lot_material_unit: an entry has the material and unit of its lot (INV-06-04)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'RECEIPT' AND lt.receipt_id IS DISTINCT FROM NEW.receipt_id THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_receipt_of_lot: a RECEIPT entry posts the lot of its receipt'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.cycle_count_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.warehouse_cycle_count
         WHERE id = NEW.cycle_count_id AND status = 'APPROVED'
           AND (NEW.kind <> 'OPENING' OR kind = 'OPENING') FOR SHARE) THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_count_approved: a count entry posts an APPROVED count (an opening entry an OPENING count; DEC-102 / DEC-095 open)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'OPENING' AND NEW.source_snapshot_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.warehouse_source_snapshot WHERE id = NEW.source_snapshot_id AND status = 'ACCOUNTED') THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_snapshot_accounted: an opening from a snapshot names an ACCOUNTED snapshot (DEC-095 open)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'REMNANT_SPLIT' AND NEW.to_location_id IS NOT NULL AND lt.lot_kind <> 'REMNANT' THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_remnant_into_remnant: a split posts into a REMNANT lot'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.kind = 'REVERSAL' THEN
        SELECT kind, lot_id, qty, from_location_id, to_location_id INTO o
          FROM public.warehouse_stock_ledger WHERE id = NEW.reverses_entry_id;
        IF NOT FOUND OR o.kind IN ('ISSUE', 'REVERSAL') THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_reversal_kind: an ISSUE is corrected by a RETURN, a REVERSAL is never reversed'
                USING ERRCODE = 'check_violation';
        END IF;
        IF o.lot_id <> NEW.lot_id OR o.qty <> NEW.qty
           OR NEW.from_location_id IS DISTINCT FROM o.to_location_id
           OR NEW.to_location_id IS DISTINCT FROM o.from_location_id THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_reversal_mirror: a reversal mirrors its entry (same lot and quantity, locations swapped)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF o.kind = 'RECEIPT' AND EXISTS (
            SELECT 1 FROM public.warehouse_gap_receipt_allocation WHERE receipt_entry_id = NEW.reverses_entry_id) THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_reversal_allocated_receipt: RECEIPT_ALLOCATED_TO_GAP - a receipt entry allocated to a GAP is not reversed (WH-04; re-opening the GAP is DEC-098, open)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.kind = 'ISSUE' THEN
        IF lt.quality_status <> 'RELEASED' THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_issue_lot_released: only a RELEASED lot is issued (LOT_ON_QUALITY_HOLD, WH-03; lot is %)',
                lt.quality_status USING ERRCODE = 'check_violation';
        END IF;
        SELECT * INTO rs FROM public.warehouse_reservation WHERE id = NEW.reservation_id FOR UPDATE;
        IF NOT FOUND OR rs.lot_id <> NEW.lot_id OR rs.location_id <> NEW.from_location_id
           OR rs.serial_id <> NEW.serial_id
           OR (NEW.separation_id IS NOT NULL AND NEW.separation_id <> rs.separation_id) THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_issue_of_reservation: an ISSUE takes the lot / location / serial of its reservation'
                USING ERRCODE = 'check_violation';
        END IF;
        IF rs.state NOT IN ('RESERVED', 'PARTIALLY_ISSUED') OR rs.suspended_at IS NOT NULL THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_issue_reservation_active: the reservation is active and not suspended (it is %)', rs.state
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.qty > rs.qty - rs.issued_qty THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_issue_within_reservation: ISSUE_EXCEEDS_RESERVATION (INV-06-06; left %, asked %)',
                rs.qty - rs.issued_qty, NEW.qty USING ERRCODE = 'check_violation';
        END IF;
        UPDATE public.warehouse_reservation
           SET issued_qty = issued_qty + NEW.qty,
               state = CASE WHEN issued_qty + NEW.qty = qty THEN 'ISSUED' ELSE 'PARTIALLY_ISSUED' END,
               updated_by_id = NEW.recorded_by_id
         WHERE id = rs.id;
    END IF;
    IF NEW.to_location_id IS NOT NULL THEN
        PERFORM 1 FROM public.warehouse_location WHERE id = NEW.to_location_id AND status = 'ACTIVE' FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'ck_warehouse_stock_ledger_to_location_active: stock goes only into an ACTIVE location'
                USING ERRCODE = 'check_violation';
        END IF;
        INSERT INTO public.warehouse_lot_balance (id, lot_id, location_id, on_hand_qty, reserved_qty)
        VALUES (gen_random_uuid(), NEW.lot_id, NEW.to_location_id, 0, 0)
        ON CONFLICT (lot_id, location_id) DO NOTHING;
    END IF;
    -- fixed lock order (location id) -> two opposite MOVEs never deadlock
    PERFORM 1 FROM public.warehouse_lot_balance
     WHERE lot_id = NEW.lot_id AND location_id IN (NEW.from_location_id, NEW.to_location_id)
     ORDER BY location_id FOR UPDATE;
    IF NEW.from_location_id IS NOT NULL THEN
        SELECT on_hand_qty, reserved_qty INTO b FROM public.warehouse_lot_balance
         WHERE lot_id = NEW.lot_id AND location_id = NEW.from_location_id;
        IF NOT FOUND OR b.on_hand_qty < NEW.qty THEN
            RAISE EXCEPTION 'ck_warehouse_lot_balance_on_hand_qty_nonneg: NEGATIVE_STOCK_REFUSED (INV-06-01; on hand %, asked %)',
                coalesce(b.on_hand_qty, 0), NEW.qty USING ERRCODE = 'check_violation';
        END IF;
        IF b.on_hand_qty - NEW.qty < b.reserved_qty THEN
            RAISE EXCEPTION 'ck_warehouse_lot_balance_reserved_covered: RESERVED_STOCK_NOT_FREE (WH-02; on hand %, reserved %, asked %)',
                b.on_hand_qty, b.reserved_qty, NEW.qty USING ERRCODE = 'check_violation';
        END IF;
        UPDATE public.warehouse_lot_balance SET on_hand_qty = on_hand_qty - NEW.qty
         WHERE lot_id = NEW.lot_id AND location_id = NEW.from_location_id;
    END IF;
    IF NEW.to_location_id IS NOT NULL THEN
        UPDATE public.warehouse_lot_balance SET on_hand_qty = on_hand_qty + NEW.qty
         WHERE lot_id = NEW.lot_id AND location_id = NEW.to_location_id;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_stock_ledger_post BEFORE INSERT ON public.warehouse_stock_ledger
    FOR EACH ROW EXECUTE FUNCTION phase06_ledger_post();

-- ------------------------------------------------------------------------------------------ counts
CREATE FUNCTION phase06_cycle_count_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'APPROVED' AND OLD.status <> 'APPROVED' AND EXISTS (
        SELECT 1 FROM public.warehouse_cycle_count_line
         WHERE cycle_count_id = NEW.id AND counted_by_id = NEW.approved_by_id) THEN
        RAISE EXCEPTION 'ck_warehouse_cycle_count_approver_not_counter: the approver counted no line of the count (maker != checker)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_cycle_count_guard BEFORE UPDATE ON public.warehouse_cycle_count
    FOR EACH ROW EXECUTE FUNCTION phase06_cycle_count_guard();

CREATE FUNCTION phase06_cycle_count_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.material_item WHERE id = NEW.material_id AND base_uom_id = NEW.uom_id) THEN
        RAISE EXCEPTION 'ck_warehouse_cycle_count_line_uom_base: a count line counts in the base unit of the material'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.lot_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.warehouse_material_lot WHERE id = NEW.lot_id AND material_id = NEW.material_id) THEN
        RAISE EXCEPTION 'ck_warehouse_cycle_count_line_lot_material: the counted lot is of the line''s material'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_cycle_count_line_guard BEFORE INSERT OR UPDATE ON public.warehouse_cycle_count_line
    FOR EACH ROW EXECUTE FUNCTION phase06_cycle_count_line_guard();

-- ------------------------------------------------------------------------------------------ GAP
CREATE FUNCTION phase06_gap_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.qty_open <> NEW.qty_original THEN
            RAISE EXCEPTION 'ck_warehouse_gap_case_opens_full: a GAP opens with qty_open = qty_original'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.material_item WHERE id = NEW.material_id AND base_uom_id = NEW.uom_id) THEN
            RAISE EXCEPTION 'ck_warehouse_gap_case_uom_base: a GAP counts in the base unit of its material'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.separation_line_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.warehouse_separation_line l
              JOIN public.warehouse_separation s ON s.id = l.separation_id
             WHERE l.id = NEW.separation_line_id AND l.material_id = NEW.material_id AND s.serial_id = NEW.serial_id) THEN
            RAISE EXCEPTION 'ck_warehouse_gap_case_line_match: the separation line is of the GAP''s serial and material'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.qty_open IS DISTINCT FROM OLD.qty_open AND pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_warehouse_gap_case_qty_open_by_receipt: GAP_UNCONFIRMED_RECEIPT - qty_open falls only by warehouse receipt allocations (WH-04)'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_gap_case_guard BEFORE INSERT OR UPDATE ON public.warehouse_gap_case
    FOR EACH ROW EXECUTE FUNCTION phase06_gap_guard();

CREATE FUNCTION phase06_gap_allocation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    g record;
    e record;
    e_found boolean;
    used numeric;
BEGIN
    SELECT state, material_id, uom_id, qty_open INTO g FROM public.warehouse_gap_case WHERE id = NEW.gap_case_id FOR UPDATE;
    IF NOT FOUND OR g.state IN ('CLOSED', 'CANCELLED') THEN
        RAISE EXCEPTION 'ck_warehouse_gap_receipt_allocation_gap_open: receipts are allocated to an open GAP'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT kind, receipt_id, material_id, uom_id, lot_id, qty INTO e
      FROM public.warehouse_stock_ledger WHERE id = NEW.receipt_entry_id;
    -- allocations and reversals of one receipt entry serialise on its lot row; the lock is taken BEFORE the
    -- "not reversed" check so a concurrent reversal is seen after it commits (REV-0611, READ COMMITTED)
    e_found := FOUND;
    IF e_found THEN
        PERFORM 1 FROM public.warehouse_material_lot WHERE id = e.lot_id FOR UPDATE;
    END IF;
    IF NOT e_found OR e.kind <> 'RECEIPT' OR e.receipt_id <> NEW.receipt_id OR e.material_id <> g.material_id
       OR e.uom_id <> g.uom_id
       OR EXISTS (SELECT 1 FROM public.warehouse_stock_ledger WHERE reverses_entry_id = NEW.receipt_entry_id) THEN
        RAISE EXCEPTION 'ck_warehouse_gap_receipt_allocation_entry: the allocation names a not reversed RECEIPT entry of the receipt, of the GAP''s material and unit'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(qty), 0) INTO used FROM public.warehouse_gap_receipt_allocation
     WHERE receipt_entry_id = NEW.receipt_entry_id;
    IF used + NEW.qty > e.qty THEN
        RAISE EXCEPTION 'ck_warehouse_gap_receipt_allocation_within_receipt: never more than the entry received (% + % > %)',
            used, NEW.qty, e.qty USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.qty > g.qty_open THEN
        RAISE EXCEPTION 'ck_warehouse_gap_receipt_allocation_within_gap: never more than the GAP''s open quantity (% > %)',
            NEW.qty, g.qty_open USING ERRCODE = 'check_violation';
    END IF;
    UPDATE public.warehouse_gap_case SET qty_open = qty_open - NEW.qty, updated_by_id = NEW.allocated_by_id
     WHERE id = NEW.gap_case_id;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_gap_receipt_allocation_guard BEFORE INSERT ON public.warehouse_gap_receipt_allocation
    FOR EACH ROW EXECUTE FUNCTION phase06_gap_allocation_guard();

-- ------------------------------------------------------------------------------------------ snapshots
CREATE FUNCTION phase06_snapshot_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bt record;
    nx record;
BEGIN
    SELECT b.source_id, b.status, b.actor_id, s.code INTO bt
      FROM public.platform_import_batch b JOIN public.platform_integration_source s ON s.id = b.source_id
     WHERE b.id = NEW.import_batch_id FOR SHARE OF b;
    IF TG_OP = 'INSERT' THEN
        IF bt.source_id IS DISTINCT FROM NEW.source_id OR bt.code IS DISTINCT FROM 'rahkaran_excel' THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_rahkaran_batch: a snapshot is one batch of the Rahkaran stock source (rahkaran_excel)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'ACCOUNTED' AND OLD.status <> 'ACCOUNTED' THEN
        IF bt.status NOT IN ('VALIDATED', 'APPLIED') THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_batch_validated: only a snapshot of a VALIDATED batch is accounted (batch is %)', bt.status
                USING ERRCODE = 'check_violation';
        END IF;
        IF bt.actor_id IS NOT NULL AND bt.actor_id = NEW.accounted_by_id THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_accounted_not_uploader: the uploader does not account his own snapshot (maker != checker)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.warehouse_source_snapshot
                    WHERE source_id = NEW.source_id AND id <> NEW.id AND status IN ('ACCOUNTED', 'SUPERSEDED')
                      AND as_of >= NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_not_older: SNAPSHOT_OLDER_THAN_CURRENT - an accounted snapshot is newer than every earlier one'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED' THEN
        SELECT source_id, as_of, status INTO nx FROM public.warehouse_source_snapshot WHERE id = NEW.superseded_by_id;
        IF nx.source_id IS DISTINCT FROM NEW.source_id OR nx.status <> 'STAGED' OR NOT (nx.as_of > NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_superseded_by_newer: a snapshot is superseded by a newer STAGED snapshot of its source (accounted next)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_source_snapshot_guard BEFORE INSERT OR UPDATE ON public.warehouse_source_snapshot
    FOR EACH ROW EXECUTE FUNCTION phase06_snapshot_guard();

CREATE FUNCTION phase06_snapshot_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.platform_import_staging_row r
          JOIN public.warehouse_source_snapshot s ON s.import_batch_id = r.batch_id
         WHERE r.id = NEW.staging_row_id AND s.id = NEW.snapshot_id) THEN
        RAISE EXCEPTION 'ck_warehouse_source_snapshot_line_row_of_batch: a snapshot line comes from a staging row of the snapshot''s batch'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_source_snapshot_line_guard BEFORE INSERT ON public.warehouse_source_snapshot_line
    FOR EACH ROW EXECUTE FUNCTION phase06_snapshot_line_guard();

-- WH-05: raw cells are written while the batch is being staged, never afterwards, never changed
CREATE FUNCTION phase06_source_cell_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.platform_import_batch
                    WHERE id = NEW.batch_id AND status IN ('RECEIVED', 'STAGED') FOR SHARE) THEN
        RAISE EXCEPTION 'ck_integration_source_cell_batch_staging: raw cells are stored only while their batch is RECEIVED / STAGED'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_integration_source_cell_guard BEFORE INSERT ON public.integration_source_cell
    FOR EACH ROW EXECUTE FUNCTION phase06_source_cell_guard();

-- ------------------------------------------------------------------------------------------ profiles
CREATE FUNCTION phase06_profile_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.current_revision_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.integration_import_profile_revision
         WHERE id = NEW.current_revision_id AND profile_id = NEW.id AND status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_integration_import_profile_current_revision: the current revision is an APPROVED revision of the profile'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_integration_import_profile_guard BEFORE INSERT OR UPDATE ON public.integration_import_profile
    FOR EACH ROW EXECUTE FUNCTION phase06_profile_guard();

CREATE FUNCTION phase06_profile_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.integration_import_profile WHERE id = NEW.profile_id AND status = 'RETIRED') THEN
        RAISE EXCEPTION 'ck_integration_import_profile_revision_profile_live: a RETIRED profile takes no new revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_integration_import_profile_revision_guard BEFORE INSERT
    ON public.integration_import_profile_revision FOR EACH ROW EXECUTE FUNCTION phase06_profile_revision_guard();

-- ------------------------------------------------------------------------------------------ reconciliation
CREATE FUNCTION phase06_reconciliation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM public.warehouse_source_snapshot
                        WHERE id = NEW.source_snapshot_id AND status = 'ACCOUNTED' FOR SHARE) THEN
            RAISE EXCEPTION 'ck_integration_reconciliation_snapshot_accounted: a reconciliation starts on an ACCOUNTED snapshot (DEC-016 open)'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.status = 'SIGNED_OFF' AND OLD.status <> 'SIGNED_OFF' AND EXISTS (
        SELECT 1 FROM public.integration_reconciliation_finding WHERE reconciliation_id = NEW.id AND status = 'OPEN') THEN
        RAISE EXCEPTION 'ck_integration_reconciliation_no_open_finding: sign-off needs every finding DECIDED'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_integration_reconciliation_guard BEFORE INSERT OR UPDATE ON public.integration_reconciliation
    FOR EACH ROW EXECUTE FUNCTION phase06_reconciliation_guard();

-- ------------------------------------------------------------------------------------------ supply
CREATE FUNCTION phase06_requisition_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.gap_case_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.warehouse_gap_case WHERE id = NEW.gap_case_id AND material_id = NEW.material_id) THEN
        RAISE EXCEPTION 'ck_supply_purchase_requisition_gap_material: a requisition from a GAP is for the GAP''s material'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_supply_purchase_requisition_guard BEFORE INSERT ON public.supply_purchase_requisition
    FOR EACH ROW EXECUTE FUNCTION phase06_requisition_guard();

CREATE FUNCTION phase06_order_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.purchase_requisition_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.supply_purchase_requisition
         WHERE id = NEW.purchase_requisition_id AND status IN ('APPROVED', 'ORDERED')
           AND material_id = NEW.material_id FOR SHARE) THEN
        RAISE EXCEPTION 'ck_supply_order_line_requisition_approved: an order line follows an APPROVED requisition of the same material (DEC-104 open)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_supply_order_line_guard BEFORE INSERT OR UPDATE ON public.supply_order_line
    FOR EACH ROW EXECUTE FUNCTION phase06_order_line_guard();

CREATE FUNCTION phase06_eta_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    IF NEW.supply_order_line_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.supply_order_line WHERE id = NEW.supply_order_line_id AND supply_order_id = NEW.supply_order_id) THEN
        RAISE EXCEPTION 'ck_supply_eta_revision_line_of_order: the line belongs to the order'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.supersedes_id IS NOT NULL THEN
        SELECT supply_order_id, supply_order_line_id, seq INTO p FROM public.supply_eta_revision WHERE id = NEW.supersedes_id;
        IF p.supply_order_id IS DISTINCT FROM NEW.supply_order_id
           OR p.supply_order_line_id IS DISTINCT FROM NEW.supply_order_line_id OR p.seq <> NEW.seq - 1 THEN
            RAISE EXCEPTION 'ck_supply_eta_revision_supersedes_previous: a revision supersedes the previous one of the same order / line'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_supply_eta_revision_guard BEFORE INSERT ON public.supply_eta_revision
    FOR EACH ROW EXECUTE FUNCTION phase06_eta_guard();

-- INV-06-08: received = RECEIPT entries of the line's lots that are not reversed (Supply never writes it)
CREATE VIEW public.supply_order_line_received_v AS
SELECT l.id AS supply_order_line_id,
       l.supply_order_id,
       l.material_id,
       m.base_uom_id AS received_uom_id,
       coalesce((SELECT sum(e.qty)
                   FROM public.warehouse_stock_ledger e
                   JOIN public.warehouse_material_lot t ON t.id = e.lot_id
                  WHERE t.supply_order_line_id = l.id AND e.kind = 'RECEIPT'
                    AND NOT EXISTS (SELECT 1 FROM public.warehouse_stock_ledger r WHERE r.reverses_entry_id = e.id)),
                0)::numeric(24, 6) AS received_qty
  FROM public.supply_order_line l
  JOIN public.material_item m ON m.id = l.material_id;
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP VIEW IF EXISTS public.supply_order_line_received_v;
DROP TRIGGER IF EXISTS trg_supply_eta_revision_guard ON public.supply_eta_revision;
DROP FUNCTION IF EXISTS phase06_eta_guard();
DROP TRIGGER IF EXISTS trg_supply_order_line_guard ON public.supply_order_line;
DROP FUNCTION IF EXISTS phase06_order_line_guard();
DROP TRIGGER IF EXISTS trg_supply_purchase_requisition_guard ON public.supply_purchase_requisition;
DROP FUNCTION IF EXISTS phase06_requisition_guard();
DROP TRIGGER IF EXISTS trg_integration_reconciliation_guard ON public.integration_reconciliation;
DROP FUNCTION IF EXISTS phase06_reconciliation_guard();
DROP TRIGGER IF EXISTS trg_integration_import_profile_revision_guard ON public.integration_import_profile_revision;
DROP FUNCTION IF EXISTS phase06_profile_revision_guard();
DROP TRIGGER IF EXISTS trg_integration_import_profile_guard ON public.integration_import_profile;
DROP FUNCTION IF EXISTS phase06_profile_guard();
DROP TRIGGER IF EXISTS trg_integration_source_cell_guard ON public.integration_source_cell;
DROP FUNCTION IF EXISTS phase06_source_cell_guard();
DROP TRIGGER IF EXISTS trg_warehouse_source_snapshot_line_guard ON public.warehouse_source_snapshot_line;
DROP FUNCTION IF EXISTS phase06_snapshot_line_guard();
DROP TRIGGER IF EXISTS trg_warehouse_source_snapshot_guard ON public.warehouse_source_snapshot;
DROP FUNCTION IF EXISTS phase06_snapshot_guard();
DROP TRIGGER IF EXISTS trg_warehouse_gap_receipt_allocation_guard ON public.warehouse_gap_receipt_allocation;
DROP FUNCTION IF EXISTS phase06_gap_allocation_guard();
DROP TRIGGER IF EXISTS trg_warehouse_gap_case_guard ON public.warehouse_gap_case;
DROP FUNCTION IF EXISTS phase06_gap_guard();
DROP TRIGGER IF EXISTS trg_warehouse_cycle_count_line_guard ON public.warehouse_cycle_count_line;
DROP FUNCTION IF EXISTS phase06_cycle_count_line_guard();
DROP TRIGGER IF EXISTS trg_warehouse_cycle_count_guard ON public.warehouse_cycle_count;
DROP FUNCTION IF EXISTS phase06_cycle_count_guard();
DROP TRIGGER IF EXISTS trg_warehouse_stock_ledger_post ON public.warehouse_stock_ledger;
DROP FUNCTION IF EXISTS phase06_ledger_post();
DROP TRIGGER IF EXISTS trg_warehouse_reservation_guard ON public.warehouse_reservation;
DROP FUNCTION IF EXISTS phase06_reservation_guard();
DROP TRIGGER IF EXISTS trg_warehouse_separation_line_guard ON public.warehouse_separation_line;
DROP FUNCTION IF EXISTS phase06_separation_line_guard();
DROP TRIGGER IF EXISTS trg_warehouse_separation_guard ON public.warehouse_separation;
DROP FUNCTION IF EXISTS phase06_separation_guard();
DROP TRIGGER IF EXISTS trg_warehouse_lot_balance_a_ledger_only ON public.warehouse_lot_balance;
DROP FUNCTION IF EXISTS phase06_balance_guard();
DROP TRIGGER IF EXISTS trg_warehouse_quality_hold_guard ON public.warehouse_quality_hold;
DROP FUNCTION IF EXISTS phase06_hold_guard();
DROP TRIGGER IF EXISTS trg_warehouse_material_lot_guard ON public.warehouse_material_lot;
DROP FUNCTION IF EXISTS phase06_lot_guard();
DROP TRIGGER IF EXISTS trg_warehouse_receipt_guard ON public.warehouse_receipt;
DROP FUNCTION IF EXISTS phase06_receipt_guard();
DROP TRIGGER IF EXISTS trg_warehouse_location_guard ON public.warehouse_location;
DROP FUNCTION IF EXISTS phase06_location_guard();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE06_TABLES)])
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
        cur.execute(_p04.INDEXES_SQL, [list(PHASE06_TABLES)])
        for idxname, table, cols, _comment in cur.fetchall():
            if idxname.startswith(("ix_", "uq_", "ex_")):
                continue
            new = _p04._conventional("ix", table, list(cols), "_like" if idxname.endswith("_like") else "")
            cur.execute(f"ALTER INDEX public.{_p04._q(idxname)} RENAME TO {_p04._q(new)}")
            cur.execute(
                f"COMMENT ON INDEX public.{_p04._q(new)} IS {_p04._lit(_p04.COMMENT_PREFIX + idxname)}"
            )


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE06_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )
        cur.execute(_p04.INDEXES_SQL, [list(PHASE06_TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{_p04._q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{_p04._q(idxname)} RENAME TO {_p04._q(old)}")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0051_phase06_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
