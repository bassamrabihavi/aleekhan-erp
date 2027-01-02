"""PHASE_07 / 07.2: database guards (reversible). Text and reasons: docs/db/PHASE_07_ERD.md.

THE NUMBERS 0700 - 0703 ARE TEMPORARY (see ``phase07_schema``): renumbering = rename + ``dependencies``.

Defence in depth under the engine ``production.book``. The guards accept what the engine accepts and refuse what
its rules refuse (test_phase07_db_equivalence replays random engine runs against them). Same conventions as 0052: fixed
``search_path``, ``public.`` names, 23001 for immutability, 23514 for a broken rule, the rule name and the reason of the
engine in the message.

1. Posting: every quantity change belongs to a ``production_posting`` of the same database transaction. Inserting it
   locks the work order; the row triggers then lock the batch (REV-0916: order, then batches). An UPDATE has its own row
   before any trigger runs, so a command without a posting locks as ``production.locks`` says (REV-0968).
2. Ledger: an entry updates the balance, the withdrawn units and the progress of its rework order. A session cannot
   write those (``pg_trigger_depth() >= 2``).
3. Rules of a batch (P07-INV-02, 03, 15, 16, 17) and of an order (P07-INV-04, closing) are DEFERRED constraint triggers:
   they judge the end of the transaction, as the engine judges the end of an action.
4. Route: rows change only while ``route_frozen`` is false; freezing checks the whole route against the pinned OPC.
5. Composite foreign keys keep order, batch, operation, unit, submission and rework order together.
6. The serial guard of 0020 gets one more step, ALLOCATED -> IN_PRODUCTION, and only when work on the serial has been
   started; the reverse puts the text of 0020 back.
7. The account of the hall screen (``DISPLAY``, DEC-121) on tables of PHASE_01 and 05: it stays what it is, holds the role
   ``hall_display`` and no other, nobody else holds that role, the role holds one permission; the account has no
   position, is nobody in the roster and gets no task.
8. Material on the floor (part B, DEC-122): one receipt per ISSUE entry of the warehouse, counted once and not by who issued
   it, changed only by a numbered correction and never below what was used or sent back; used + wasted + returned never
   exceed the smaller of counted and issued, per delivery and per lot and serial (``phase07_material_left``), and what never
   came is taken off once (``phase07_material_pool``). The ledger of the warehouse is read here and never written.

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

import re
from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")
_p02 = import_module("platform_core.migrations.0020_phase02_db_guards")

APPEND_ONLY = (
    "production_work_order_separate_pair",
    "production_posting",
    "production_batch_link",
    "production_quantity_ledger",
    "production_quantity_ledger_withdrawal",
    "production_line_split_request_share",
    "production_line_split_request_operation",
    "production_qc_submission",
    "production_qc_disposition_entry",
    "production_qc_disposition_reversal",
    "production_replacement_request_scrap",
    "production_replacement_request_allowance",
    "production_shift_target_revision",
    "production_offline_event",
    "maintenance_calibration_record",
    "maintenance_calibration_certificate",
    "maintenance_posting",
    "production_material_receipt_batch",
    "production_material_consumption",
    "production_material_count_correction",
)
BUMP = ("production_wip_balance",)
TOUCH = (
    "production_work_order",
    "production_work_batch",
    "production_batch_operation",
    "production_line_split_request",
    "production_bundle",
    "production_activity",
    "production_activity_participant",
    "production_rework_order",
    "production_replacement_request",
    "production_batch_transfer",
    "production_shift_instance",
    "production_shift_presence",
    "production_shift_handover",
    "production_reason_code",
    "production_downtime",
    "production_station",
    "production_terminal_device",
    "production_offline_conflict",
    "maintenance_order",
    "maintenance_spare_part_need",
    "maintenance_instrument",
    "production_material_receipt",
    "production_material_return_request",
    "production_measured_material",
)
# these columns are filled once; everything else of the row never changes
CLOSE_ONCE = {
    "production_fg_receipt": ("reversal_id", "reversal_reason", "reversal_transaction_id", "reversed_at"),
    "production_shift_handover_line": ("counted_qty",),
    "production_bundle_label": ("voided_at",),
}
# current lists without history of their own: rows are added and taken away, never changed
LISTS = ("production_station_operation", "production_rework_order_operation")
NO_DELETE = (*TOUCH, *BUMP)
PHASE07_TABLES = (*APPEND_ONLY, *TOUCH, *BUMP, *CLOSE_ONCE, *LISTS, "production_batch_route_edge")

# child -> (parent, FK column, open parent states, events)
OPEN_CHILDREN = {
    # before the release in the same transaction; the deferred check refuses a DRAFT order with such rows
    "production_work_order_separate_pair": ("production_work_order", "work_order_id", "DRAFT", "INSERT"),
    "production_line_split_request_share": (
        "production_line_split_request",
        "line_split_request_id",
        "REQUESTED",
        "INSERT",
    ),
    "production_line_split_request_operation": (
        "production_line_split_request",
        "line_split_request_id",
        "REQUESTED",
        "INSERT",
    ),
    "production_replacement_request_scrap": (
        "production_replacement_request",
        "replacement_request_id",
        "REQUESTED",
        "INSERT",
    ),
    "production_replacement_request_allowance": (
        "production_replacement_request",
        "replacement_request_id",
        "REQUESTED",
        "INSERT",
    ),
    "production_shift_target_revision": ("production_shift_instance", "shift_instance_id", "OPEN", "INSERT"),
    "production_shift_presence": (
        "production_shift_instance",
        "shift_instance_id",
        "OPEN,HANDOVER_PENDING",
        "INSERT OR UPDATE",
    ),
    "production_shift_handover_line": (
        "production_shift_handover",
        "handover_id",
        "SUBMITTED",
        "INSERT OR UPDATE",
    ),
    "production_bundle_label": ("production_bundle", "bundle_id", "ACTIVE", "INSERT"),
    "maintenance_spare_part_need": ("maintenance_order", "maintenance_order_id", "OPEN", "INSERT"),
    "maintenance_calibration_record": ("maintenance_instrument", "instrument_id", "ACTIVE", "INSERT"),
}
TERMINAL = {
    "production_work_order": ("status", "CANCELLED"),
    "production_work_batch": ("status", "MERGED", "CANCELLED"),
    "production_line_split_request": ("status", "APPROVED", "REJECTED", "WITHDRAWN"),
    "production_bundle": ("status", "VOID"),
    "production_activity": ("state", "CLOSED"),
    "production_rework_order": ("state", "CANCELLED"),
    "production_replacement_request": ("status", "REJECTED", "CANCELLED"),
    "production_batch_transfer": ("status", "DISPUTED", "WITHDRAWN", "SENT_BACK"),
    "production_shift_instance": ("status", "CLOSED", "WITHDRAWN"),
    "production_shift_handover": ("status", "ACCEPTED", "DISPUTED"),
    "production_reason_code": ("status", "RETIRED"),
    "production_downtime": ("status", "RESOLVED", "CANCELLED", "VOIDED"),
    "production_terminal_device": ("status", "REVOKED"),
    "production_offline_conflict": ("status", "APPLIED", "DISCARDED"),
    "maintenance_order": ("status", "DONE", "CANCELLED"),
    "maintenance_instrument": ("status", "RETIRED"),
    "production_material_return_request": ("status", "POSTED", "CANCELLED"),
    "production_measured_material": ("status", "RETIRED"),
}
# A closed shift never changes, but its supervisor may still be replaced: the handover of the shift before can wait
# longer than the shift itself. ``phase07_supervisor_guard`` lets nothing else change with him.
TERMINAL_WHEN = {
    "production_shift_instance": "OLD.status <> 'CLOSED' OR NEW.supervisor_id IS NOT DISTINCT FROM OLD.supervisor_id",
    # a finished late stop that was entered wrongly is voided; ``phase07_void_guard`` lets nothing else change
    "production_downtime": "OLD.status <> 'RESOLVED' OR NEW.status <> 'VOIDED'",
}
_BATCH_ACTIVE = ("WORK_IN_PROGRESS", "QC_PENDING", "QC_RELEASED", "REWORK", "HOLD", "FG_RECEIVED", "SCRAPPED")
_BATCH_EARLY = ("PLANNED", "MATERIAL_READY", "CUTTING")
_BATCH_NEVER = ("FG_RECEIVED>SCRAPPED", "SCRAPPED>FG_RECEIVED", "MATERIAL_READY>PLANNED")


def _all(sources: tuple[str, ...], targets: tuple[str, ...]) -> tuple[str, ...]:
    edges = (f"{a}>{b}" for a in sources for b in targets if a != b)
    return tuple(e for e in edges if e not in _BATCH_NEVER)


# = production.machines.EDGES (a test compares them); the machines without an engine entry stand below
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("production_work_order", "status"): (
        ">DRAFT",
        "DRAFT>RELEASED",
        "DRAFT>CANCELLED",
        "RELEASED>IN_PROGRESS",
        "RELEASED>COMPLETED",
        "RELEASED>ON_HOLD",
        "IN_PROGRESS>ON_HOLD",
        "ON_HOLD>RELEASED",
        "ON_HOLD>IN_PROGRESS",
        "ON_HOLD>COMPLETED",
        "IN_PROGRESS>COMPLETED",
        "COMPLETED>IN_PROGRESS",
        "COMPLETED>CLOSED",
        "CLOSED>COMPLETED",
    ),
    ("production_work_batch", "status"): tuple(
        dict.fromkeys(
            (
                ">PLANNED",
                ">REWORK",
                ">SCRAPPED",
                ">MATERIAL_READY",
                ">CUTTING",
                ">WORK_IN_PROGRESS",
                *_all(_BATCH_EARLY, (*_BATCH_EARLY, "WORK_IN_PROGRESS", "SCRAPPED")),
                *_all(_BATCH_ACTIVE, _BATCH_ACTIVE),
                *_all(("WORK_IN_PROGRESS", "SCRAPPED"), _BATCH_EARLY),
                *_all((*_BATCH_EARLY, "WORK_IN_PROGRESS", "SCRAPPED"), ("MERGED",)),
                *_all(("PLANNED", "MATERIAL_READY"), ("CANCELLED",)),
            )
        )
    ),
    ("production_batch_operation", "state"): (
        ">OPEN",
        "OPEN>IN_PROGRESS",
        "IN_PROGRESS>OPEN",
        "IN_PROGRESS>DONE",
        "DONE>IN_PROGRESS",
        "OPEN>SKIPPED",
        "SKIPPED>OPEN",
    ),
    ("production_activity", "state"): (
        ">RUNNING",
        "RUNNING>PAUSED",
        "PAUSED>RUNNING",
        "RUNNING>CLOSED",
        "PAUSED>CLOSED",
    ),
    ("production_rework_order", "state"): (
        ">OPEN",
        "OPEN>IN_PROGRESS",
        "OPEN>DONE",
        "IN_PROGRESS>DONE",
        "DONE>IN_PROGRESS",
        "OPEN>CANCELLED",
    ),
    ("production_line_split_request", "status"): (
        ">REQUESTED",
        "REQUESTED>APPROVED",
        "REQUESTED>REJECTED",
        "REQUESTED>WITHDRAWN",
    ),
    ("production_replacement_request", "status"): (
        ">REQUESTED",
        "REQUESTED>APPROVED",
        "REQUESTED>REJECTED",
        "APPROVED>CANCELLED",
    ),
    ("production_batch_transfer", "status"): (
        ">PROPOSED",
        "PROPOSED>ACCEPTED",
        "PROPOSED>DISPUTED",
        "PROPOSED>WITHDRAWN",
        "ACCEPTED>SENT_BACK",
    ),
    ("production_shift_instance", "status"): (
        ">OPEN",
        "OPEN>HANDOVER_PENDING",
        "HANDOVER_PENDING>CLOSED",
        "OPEN>WITHDRAWN",
    ),
    ("production_shift_handover", "status"): (">SUBMITTED", "SUBMITTED>ACCEPTED", "SUBMITTED>DISPUTED"),
    ("production_downtime", "status"): (">OPEN", "OPEN>RESOLVED", "OPEN>CANCELLED", "RESOLVED>VOIDED"),
    ("production_reason_code", "status"): (">PROPOSED", "PROPOSED>ACTIVE", "ACTIVE>RETIRED"),
    ("production_offline_conflict", "status"): (">OPEN", "OPEN>APPLIED", "OPEN>DISCARDED"),
    ("maintenance_order", "status"): (">OPEN", "OPEN>DONE", "OPEN>CANCELLED"),
    ("production_material_receipt", "state"): (
        ">PENDING",
        "PENDING>ACCEPTED",
        "PENDING>DISPUTED",
        "ACCEPTED>DISPUTED",
        "DISPUTED>ACCEPTED",
    ),
    ("production_material_return_request", "status"): (">OPEN", "OPEN>POSTED", "OPEN>CANCELLED"),
    # not in production.machines
    ("production_bundle", "status"): (">ACTIVE", "ACTIVE>VOID"),
    ("production_station", "status"): (">ACTIVE", "ACTIVE>INACTIVE", "INACTIVE>ACTIVE"),
    ("production_terminal_device", "status"): (">ACTIVE", "ACTIVE>REVOKED"),
    ("maintenance_instrument", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
    ("production_measured_material", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
}
_KEPT = ("updated_at", "updated_by_id", "row_version")
# table -> (state column or '-', states in which the content may change, columns that may change in any state)
FROZEN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "production_work_order": (
        "status",
        "DRAFT",
        (
            "status",
            "note",
            "hold_reason",
            "closed_by_id",
            "closed_at",
            "close_reason",
            "cancelled_by_id",
            "cancelled_at",
            "cancel_reason",
            *_KEPT,
        ),
    ),
    "production_work_batch": ("-", "", ("status", "planned_qty", "route_frozen", "merged_into_id", *_KEPT)),
    "production_batch_operation": (
        "-",
        "",
        (
            "route_position",
            "units_per_output",
            "section_fork_id",
            "section_branch",
            "line_id",
            "station_id",
            "route_decision",
            "route_decision_reason",
            "state",
            "replaced_qty",
            "replacement_qty",
            *_KEPT,
        ),
    ),
    "production_line_split_request": (
        "-",
        "",
        ("status", "decided_by_id", "decided_at", "decision_reason", *_KEPT),
    ),
    "production_bundle": ("-", "", ("status", "void_reason", *_KEPT)),
    "production_activity": (
        "-",
        "",
        ("state", "closed_at", "pause_reason_code_id", "pause_note", "overlap_flag", *_KEPT),
    ),
    "production_activity_participant": ("-", "", ("to_at", *_KEPT)),
    "production_rework_order": ("-", "", ("returned_qty", "scrapped_qty", "work_started", "state", *_KEPT)),
    "production_replacement_request": (
        "-",
        "",
        (
            "status",
            "decided_by_id",
            "decided_at",
            "decision_reason",
            "cancelled_by_id",
            "cancelled_at",
            *_KEPT,
        ),
    ),
    "production_batch_transfer": (
        "-",
        "",
        (
            "status",
            "received_qty",
            "received_by_id",
            "decided_at",
            "note",
            "sent_back_qty",
            "sent_back_by_id",
            "sent_back_at",
            "send_back_reason",
            *_KEPT,
        ),
    ),
    "production_shift_instance": (
        "-",
        "",
        (
            "status",
            "supervisor_id",
            "replaced_supervisor_id",
            "supervisor_replaced_by_id",
            "supervisor_replaced_at",
            "supervisor_replace_reason",
            *_KEPT,
        ),
    ),
    "production_shift_presence": ("-", "", ("present", *_KEPT)),
    "production_shift_handover": (
        "-",
        "",
        ("status", "received_by_id", "same_person", "decided_at", "decision_note", *_KEPT),
    ),
    "production_reason_code": ("status", "PROPOSED", ("status", "approved_by_id", "approved_at", *_KEPT)),
    "production_downtime": (
        "-",
        "",
        ("status", "ended_at", "note", "voided_by_id", "voided_at", "void_reason", *_KEPT),
    ),
    "production_station": ("-", "", ("title_fa", "status", *_KEPT)),
    "production_terminal_device": ("-", "", ("title_fa", "line_id", "status", "last_seen_at", *_KEPT)),
    "production_offline_conflict": (
        "-",
        "",
        (
            "status",
            "resolved_by_id",
            "resolved_at",
            "resolution_reason",
            "applied_qty",
            "transaction_id",
            *_KEPT,
        ),
    ),
    "maintenance_order": (
        "-",
        "",
        ("status", "due_on", "description", "closed_by_id", "closed_at", "result_note", *_KEPT),
    ),
    "maintenance_spare_part_need": ("-", "", ("supply_reference", *_KEPT)),
    "maintenance_instrument": ("-", "", ("title_fa", "status", *_KEPT)),
    # counted once; afterwards who named further batches and when (``updated_*``), and the count together with its
    # correction (``phase07_material_receipt_guard``)
    "production_material_receipt": ("state", "PENDING", ("state", "accepted_qty", "difference_note", *_KEPT)),
    "production_material_return_request": (
        "-",
        "",
        ("status", "posted_entry_id", "cancelled_by_id", "cancelled_at", "cancel_reason", *_KEPT),
    ),
    "production_measured_material": ("-", "", ("status", *_KEPT)),
    "production_wip_balance": ("-", "", ("qty", "updated_at", "row_version")),
    "production_batch_route_edge": ("-", "", ("withdrawn_qty", "replaced_withdrawn_qty")),
}
# table, short name, columns, target table, target columns
COMPOSITE = (
    (
        "production_work_batch",
        "pins",
        "work_order_id, serial_id, opc_revision_id",
        "production_work_order",
        "id, serial_id, opc_revision_id",
    ),
    (
        "production_work_batch",
        "source_order",
        "source_work_batch_id, work_order_id",
        "production_work_batch",
        "id, work_order_id",
    ),
    (
        "production_work_batch",
        "source_receipt",
        "source_receipt_id, source_work_batch_id",
        "production_fg_receipt",
        "receipt_id, work_batch_id",
    ),
    (
        "production_work_batch",
        "merged_order",
        "merged_into_id, work_order_id",
        "production_work_batch",
        "id, work_order_id",
    ),
    (
        "production_batch_operation",
        "section",
        "section_fork_id, work_batch_id",
        "production_batch_operation",
        "id, work_batch_id",
    ),
    (
        "production_batch_operation",
        "station_line",
        "station_id, line_id",
        "production_station",
        "id, line_id",
    ),
    (
        "production_batch_route_edge",
        "predecessor_batch",
        "predecessor_id, work_batch_id",
        "production_batch_operation",
        "id, work_batch_id",
    ),
    (
        "production_batch_route_edge",
        "successor_batch",
        "successor_id, work_batch_id",
        "production_batch_operation",
        "id, work_batch_id",
    ),
    (
        "production_batch_route_edge",
        "section_batch",
        "section_fork_id, work_batch_id",
        "production_batch_operation",
        "id, work_batch_id",
    ),
    (
        "production_batch_link",
        "source_order",
        "source_batch_id, work_order_id",
        "production_work_batch",
        "id, work_order_id",
    ),
    (
        "production_batch_link",
        "target_order",
        "target_batch_id, work_order_id",
        "production_work_batch",
        "id, work_order_id",
    ),
    (
        "production_line_split_request",
        "batch_order",
        "source_batch_id, work_order_id",
        "production_work_batch",
        "id, work_order_id",
    ),
    (
        "production_quantity_ledger",
        "operation_batch",
        "batch_operation_id, work_batch_id",
        "production_batch_operation",
        "id, work_batch_id",
    ),
    (
        "production_quantity_ledger",
        "operation_uom",
        "batch_operation_id, uom_id",
        "production_batch_operation",
        "id, uom_id",
    ),
    (
        "production_quantity_ledger",
        "rework_operation",
        "rework_order_id, batch_operation_id",
        "production_rework_order",
        "id, batch_operation_id",
    ),
    (
        "production_quantity_ledger",
        "submission_operation",
        "qc_submission_id, batch_operation_id",
        "production_qc_submission",
        "id, batch_operation_id",
    ),
    (
        "production_quantity_ledger",
        "activity_operation",
        "activity_id, batch_operation_id",
        "production_activity",
        "id, batch_operation_id",
    ),
    (
        "production_quantity_ledger",
        "bundle_batch",
        "bundle_id, work_batch_id",
        "production_bundle",
        "id, work_batch_id",
    ),
    (
        "production_quantity_ledger_withdrawal",
        "edge_branch",
        "route_edge_id, section_branch",
        "production_batch_route_edge",
        "id, section_branch",
    ),
    (
        "production_activity",
        "rework_operation",
        "rework_order_id, batch_operation_id",
        "production_rework_order",
        "id, batch_operation_id",
    ),
    (
        "production_qc_submission",
        "operation_gate",
        "batch_operation_id, work_batch_id, is_final_gate",
        "production_batch_operation",
        "id, work_batch_id, is_final_gate",
    ),
    (
        "production_qc_submission",
        "operation_uom",
        "batch_operation_id, uom_id",
        "production_batch_operation",
        "id, uom_id",
    ),
    (
        "production_qc_submission",
        "batch_source_kind",
        "work_batch_id, source_kind",
        "production_work_batch",
        "id, source_kind",
    ),
    (
        "production_qc_submission",
        "batch_source",
        "work_batch_id, source_kind, source_id",
        "production_work_batch",
        "id, source_kind, source_id",
    ),
    (
        "production_qc_submission",
        "parent_operation",
        "parent_submission_id, batch_operation_id",
        "production_qc_submission",
        "id, batch_operation_id",
    ),
    (
        "production_qc_disposition_entry",
        "ledger_submission",
        "ledger_entry_id, qc_submission_id",
        "production_quantity_ledger",
        "id, qc_submission_id",
    ),
    (
        "production_rework_order",
        "submission_operation",
        "qc_submission_id, batch_operation_id",
        "production_qc_submission",
        "id, batch_operation_id",
    ),
    (
        "production_fg_receipt",
        "submission_batch",
        "qc_submission_id, work_batch_id",
        "production_qc_submission",
        "id, work_batch_id",
    ),
    ("production_downtime", "station_line", "station_id, line_id", "production_station", "id, line_id"),
)


def _composite_sql() -> tuple[str, str]:
    fwd, rev = [], []
    for table, short, cols, target, target_cols in COMPOSITE:
        name = f"fk_{table}_{short}_same"
        assert len(name) <= 63, name
        fwd.append(
            f"ALTER TABLE public.{table} ADD CONSTRAINT {name} FOREIGN KEY ({cols}) "
            f"REFERENCES public.{target} ({target_cols}) DEFERRABLE INITIALLY DEFERRED;"
        )
        rev.append(f"ALTER TABLE public.{table} DROP CONSTRAINT {name};")
    return "\n".join(fwd), "\n".join(reversed(rev))


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str, only: str = "") -> None:
        assert len(name) <= 63, name
        each = f"FOR EACH ROW WHEN ({only})" if only else "FOR EACH ROW"
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} {each} EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER {name} ON public.{table};")

    for t in TOUCH:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
    for t in BUMP:
        add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_bump_row()")
    for t in NO_DELETE:
        add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    for t in LISTS:
        add(f"trg_{t}_no_update", t, "BEFORE UPDATE", "platform_reject_mutation()")
    for t, once in CLOSE_ONCE.items():
        args = ", ".join(f"'{c}'" for c in once)
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", f"platform_close_once_only({args})")
    for t, (col, *states) in TERMINAL.items():
        args = ", ".join(f"'{a}'" for a in (col, *states))
        call = f"platform_reject_terminal_update({args})"
        add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", call, TERMINAL_WHEN.get(t, ""))
    for (t, col), edges in LIFECYCLES.items():
        args = ", ".join(f"'{a}'" for a in (col, *edges))
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args})")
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


COMPOSITE_FWD, COMPOSITE_REV = _composite_sql()
GENERIC_FWD, GENERIC_REV = _generic_sql()

# helpers and figures -------------------------------------------------------------------------------------
FIGURES_SQL = r"""
CREATE FUNCTION phase07_refuse(rule text, reason text, detail text) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    RAISE EXCEPTION '%: % (%)', rule, reason, detail USING ERRCODE = 'check_violation';
END;
$fn$;

-- the top-level transaction, the same inside savepoints
CREATE FUNCTION phase07_xact() RETURNS bigint
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT pg_current_xact_id()::text::bigint
$fn$;

-- REV-0916: the work order first, then the batch. Returns the state of the order.
CREATE FUNCTION phase07_lock(p_order uuid, p_batch uuid) RETURNS text
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT status INTO st FROM public.production_work_order WHERE id = p_order FOR UPDATE;
    IF p_batch IS NOT NULL THEN
        PERFORM 1 FROM public.production_work_batch WHERE id = p_batch FOR UPDATE;
    END IF;
    RETURN st;
END;
$fn$;

CREATE FUNCTION phase07_posting_check(p_posting uuid, p_order uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    SELECT work_order_id, xact_id INTO p FROM public.production_posting WHERE id = p_posting;
    IF p.xact_id IS DISTINCT FROM public.phase07_xact() THEN
        PERFORM public.phase07_refuse('ck_production_posting_same_transaction', 'STATE_NOT_ALLOWED',
            'nothing is added to a posting of an earlier transaction');
    END IF;
    IF p.work_order_id IS DISTINCT FROM p_order THEN
        PERFORM public.phase07_refuse('ck_production_posting_same_order', 'INVALID', 'posting of another work order');
    END IF;
END;
$fn$;

-- intake, output and scrap of every counted operation that is performed
CREATE FUNCTION phase07_figures(p_batch uuid)
RETURNS TABLE (op uuid, opc uuid, pos int, m bigint, gate boolean, final boolean, intake bigint, good bigint,
               scrap bigint, k bigint, extra bigint)
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT o.id, o.opc_operation_id, o.route_position, o.units_per_output::bigint, o.is_quality_gate, o.is_final_gate,
           COALESCE(sum(w.qty), 0)::bigint,
           COALESCE(sum(w.qty) FILTER (WHERE w.bucket = CASE WHEN o.is_quality_gate THEN 'QC_RELEASED' ELSE 'GOOD' END),
                    0)::bigint,
           COALESCE(sum(w.qty) FILTER (WHERE w.bucket = 'SCRAP'), 0)::bigint,
           o.replaced_qty::bigint, o.replacement_qty::bigint
      FROM public.production_batch_operation o
      LEFT JOIN public.production_wip_balance w ON w.batch_operation_id = o.id
     WHERE o.work_batch_id = p_batch AND o.is_counted AND o.state <> 'SKIPPED'
     GROUP BY o.id
$fn$;

-- finished = min(released at the final gate, output of the last operation)
CREATE FUNCTION phase07_finished(p_batch uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT min(f.good) FROM public.phase07_figures(p_batch) f
     WHERE f.final OR NOT EXISTS (SELECT 1 FROM public.production_batch_route_edge e WHERE e.predecessor_id = f.op)
$fn$;

CREATE FUNCTION phase07_net_received(p_batch uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT COALESCE(sum(qty), 0)::bigint FROM public.production_fg_receipt
     WHERE work_batch_id = p_batch AND reversal_id IS NULL
$fn$;

-- of one disposition: what it releases while it is in force (else null), and what is net received of that
CREATE FUNCTION phase07_released(p_disposition uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT sum(d.qty)::bigint FROM public.production_qc_disposition_entry d
     WHERE d.disposition_id = p_disposition AND d.outcome = 'RELEASED'
       AND NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal v WHERE v.disposition_id = d.disposition_id)
$fn$;

CREATE FUNCTION phase07_received_of(p_disposition uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT COALESCE(sum(qty), 0)::bigint FROM public.production_fg_receipt
     WHERE disposition_id = p_disposition AND reversal_id IS NULL
$fn$;

-- units of a reversed receipt that Quality sent to rework or scrap: not received, not receivable any more under
-- their old release; of the whole batch, or of one disposition
CREATE FUNCTION phase07_settled(p_batch uuid, p_disposition uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT COALESCE(sum(w.planned_qty), 0)::bigint FROM public.production_work_batch w
      JOIN public.production_fg_receipt r ON r.receipt_id = w.source_receipt_id
     WHERE w.source_work_batch_id = p_batch AND w.source_kind = 'RECEIPT_REVERSED'
       AND (p_disposition IS NULL OR r.disposition_id = p_disposition)
$fn$;

-- what can still become finished (discovery section 8)
CREATE FUNCTION phase07_attainable(p_batch uuid) RETURNS bigint
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    f record;
    given bigint;
    can bigint;
    plan bigint;
    outs jsonb := '{}';
BEGIN
    SELECT planned_qty INTO plan FROM public.production_work_batch WHERE id = p_batch;
    FOR f IN SELECT * FROM public.phase07_figures(p_batch) ORDER BY pos LOOP
        SELECT min(div(((outs ->> e.predecessor_id::text)::numeric - e.withdrawn_qty) * f.m, p.units_per_output))
          INTO given
          FROM public.production_batch_route_edge e
          JOIN public.production_batch_operation p ON p.id = e.predecessor_id
         WHERE e.successor_id = f.op;
        can := least(plan * f.m + f.extra, given) - f.scrap;
        outs := outs || jsonb_build_object(f.op::text, can);
    END LOOP;
    RETURN can;  -- the last operation has the highest position
END;
$fn$;

-- DEC-146 (a): units of a wrong receipt, reversed, that ended as scrap were never delivered, so the order is short of
-- them. Only over reversed receipts back to a STANDARD batch: goods a customer or the store sent back were received.
CREATE FUNCTION phase07_lost_after_receipt(p_order uuid) RETURNS bigint
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE lost AS (
        SELECT w.id, w.planned_qty FROM public.production_work_batch w
          JOIN public.production_work_batch s ON s.id = w.source_work_batch_id AND s.batch_kind = 'STANDARD'
         WHERE w.work_order_id = p_order AND w.source_kind = 'RECEIPT_REVERSED'
        UNION ALL
        SELECT w.id, w.planned_qty FROM lost
          JOIN public.production_work_batch w ON w.source_work_batch_id = lost.id AND w.source_kind = 'RECEIPT_REVERSED')
    SELECT COALESCE(sum(planned_qty - public.phase07_attainable(id)), 0)::bigint FROM lost
$fn$;

-- the batch that holds the units now
CREATE FUNCTION phase07_holder(p_batch uuid) RETURNS uuid
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b uuid := p_batch;
    nxt uuid;
BEGIN
    LOOP
        SELECT merged_into_id INTO nxt FROM public.production_work_batch WHERE id = b;
        EXIT WHEN nxt IS NULL;
        b := nxt;
    END LOOP;
    RETURN b;
END;
$fn$;

-- the final gate and everything after it
CREATE FUNCTION phase07_from_final_gate(p_batch uuid) RETURNS SETOF uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE late(op) AS (
        SELECT id FROM public.production_batch_operation WHERE work_batch_id = p_batch AND is_final_gate
        UNION
        SELECT e.successor_id FROM late l JOIN public.production_batch_route_edge e ON e.predecessor_id = l.op)
    SELECT op FROM late
$fn$;

-- route.Route.allowance: one pass from the last operation to the first
CREATE FUNCTION phase07_set_allowance(p_batch uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    f record;
    need bigint;
    extra jsonb := '{}';
BEGIN
    FOR f IN SELECT * FROM public.phase07_figures(p_batch) ORDER BY pos DESC LOOP
        SELECT f.k + COALESCE(max(ceil((extra ->> e.successor_id::text)::numeric * f.m / s.units_per_output)
                                  + e.replaced_withdrawn_qty), 0)
          INTO need
          FROM public.production_batch_route_edge e
          JOIN public.production_batch_operation s ON s.id = e.successor_id
         WHERE e.predecessor_id = f.op;
        extra := extra || jsonb_build_object(f.op::text, need);
        IF need <> f.extra THEN
            UPDATE public.production_batch_operation SET replacement_qty = need WHERE id = f.op;
        END IF;
    END LOOP;
END;
$fn$;

-- book.RULES
CREATE FUNCTION phase07_check_batch(p_batch uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    bad record;
    received bigint;
BEGIN
    SELECT * INTO b FROM public.production_work_batch WHERE id = p_batch;
    IF NOT b.route_frozen THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_route_frozen', 'STATE_NOT_ALLOWED',
            'the route of a batch is complete at the end of every transaction');
    END IF;
    IF b.status = 'MERGED' AND EXISTS (
        SELECT 1 FROM public.production_wip_balance w
          JOIN public.production_batch_operation o ON o.id = w.batch_operation_id
         WHERE o.work_batch_id = p_batch AND w.qty <> 0) THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_merged_empty', 'MERGE_BATCH_NOT_FREE',
            'units are left in a merged batch');
    END IF;
    WITH f AS MATERIALIZED (SELECT * FROM public.phase07_figures(p_batch))
    SELECT p.op AS a, s.op AS z INTO bad
      FROM public.production_batch_route_edge e
      JOIN f p ON p.op = e.predecessor_id JOIN f s ON s.op = e.successor_id
     WHERE e.work_batch_id = p_batch AND s.intake * p.m > (p.good - e.withdrawn_qty) * s.m LIMIT 1;
    IF FOUND THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_edge', 'OUTPUT_EXCEEDS_INPUT',
            format('P07-INV-02, %s takes more than %s gave', bad.z, bad.a));
    END IF;
    SELECT f.op AS a INTO bad FROM public.phase07_figures(p_batch) f
     WHERE f.intake > b.planned_qty::bigint * f.m + f.extra LIMIT 1;
    IF FOUND THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_ceiling', 'OUTPUT_EXCEEDS_INPUT',
            format('P07-INV-02, %s takes in more than planned', bad.a));
    END IF;
    IF EXISTS (SELECT 1 FROM public.phase07_figures(p_batch) f WHERE f.k > f.scrap) THEN
        PERFORM public.phase07_refuse('ck_production_batch_operation_replaced', 'SCRAP_USED_BY_REPLACEMENT',
            'P07-INV-15, more replaced than scrapped');
    END IF;
    received := public.phase07_net_received(p_batch);
    IF received + public.phase07_settled(p_batch, NULL) > public.phase07_finished(p_batch) THEN
        PERFORM public.phase07_refuse('ck_production_fg_receipt_finished', 'GOODS_ALREADY_RECEIVED',
            'P07-INV-16, more received and settled than finished');
    END IF;
    IF (SELECT COALESCE(sum(planned_qty), 0) FROM public.production_work_batch
         WHERE source_work_batch_id = p_batch AND source_kind <> 'RECEIPT_REVERSED') > received THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_sent_back', 'RECEIPT_GOODS_SENT_BACK',
            'P07-INV-17, more sent back than received');
    END IF;
END;
$fn$;

CREATE FUNCTION phase07_check_order(p_order uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    o record;
    b record;
    batched bigint;
    attainable bigint;
    total bigint := 0;
BEGIN
    SELECT * INTO o FROM public.production_work_order WHERE id = p_order;
    SELECT COALESCE(sum(planned_qty), 0) INTO batched FROM public.production_work_batch
     WHERE work_order_id = p_order AND batch_kind = 'STANDARD' AND status <> 'CANCELLED';
    IF batched > o.quantity THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_order_quantity', 'BATCH_QTY_EXCEEDS_ORDER', 'P07-INV-04');
    END IF;
    IF o.status <> 'CLOSED' THEN
        RETURN;
    END IF;
    FOR b IN SELECT id FROM public.production_work_batch
              WHERE work_order_id = p_order AND batch_kind = 'STANDARD' AND status NOT IN ('CANCELLED', 'MERGED') LOOP
        attainable := public.phase07_attainable(b.id);
        total := total + attainable;
        IF public.phase07_finished(b.id) <> attainable
           OR public.phase07_net_received(b.id) + public.phase07_settled(b.id, NULL) <> attainable THEN
            PERFORM public.phase07_refuse('ck_production_work_order_settled', 'WORK_ORDER_NOT_SETTLED',
                'a batch is not finished or not received');
        END IF;
    END LOOP;
    IF batched <> o.quantity OR EXISTS (
        SELECT 1 FROM public.production_replacement_request r
          JOIN public.production_batch_operation p ON p.id = r.batch_operation_id
          JOIN public.production_work_batch w ON w.id = p.work_batch_id
         WHERE w.work_order_id = p_order AND r.status = 'REQUESTED') THEN
        PERFORM public.phase07_refuse('ck_production_work_order_settled', 'WORK_ORDER_NOT_SETTLED',
            'quantity without a batch, or a replacement waits for a decision');
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.production_material_return_request q
          JOIN public.production_material_receipt m ON m.id = q.material_receipt_id
         WHERE m.serial_id = o.serial_id AND q.status = 'OPEN') THEN
        PERFORM public.phase07_refuse('ck_production_work_order_settled', 'WORK_ORDER_NOT_SETTLED',
            'a return of material to the warehouse is still open');
    END IF;
    IF total - public.phase07_lost_after_receipt(p_order) < o.quantity AND length(btrim(o.close_reason)) < 3 THEN
        PERFORM public.phase07_refuse('ck_production_work_order_short_reason', 'REQUIRED', 'the order is short');
    END IF;
END;
$fn$;

-- P07-INV-07. Lines of the live STANDARD batches, per operation: one line needs nothing. Two or more must all stand in
-- ONE approved request that names the operation, each with a share not below what is planned on that line. The planned
-- quantity counts, not the allowance: a replaced unit takes the place of a scrapped one.
CREATE FUNCTION phase07_check_lines(p_order uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bad record;
BEGIN
    WITH live AS MATERIALIZED (
        SELECT o.opc_operation_id AS opc, o.line_id AS line, sum(w.planned_qty) AS qty
          FROM public.production_work_batch w JOIN public.production_batch_operation o ON o.work_batch_id = w.id
         WHERE w.work_order_id = p_order AND w.batch_kind = 'STANDARD' AND w.status NOT IN ('MERGED', 'CANCELLED')
           AND o.line_id IS NOT NULL AND o.state <> 'SKIPPED'
         GROUP BY 1, 2)
    SELECT m.opc AS a INTO bad FROM (SELECT opc FROM live GROUP BY opc HAVING count(*) > 1) m
     WHERE NOT EXISTS (
        SELECT 1 FROM public.production_line_split_request r
          JOIN public.production_line_split_request_operation x ON x.line_split_request_id = r.id
         WHERE r.work_order_id = p_order AND r.status = 'APPROVED' AND x.opc_operation_id = m.opc
           AND NOT EXISTS (
            SELECT 1 FROM live l WHERE l.opc = m.opc AND NOT EXISTS (
                SELECT 1 FROM public.production_line_split_request_share s
                 WHERE s.line_split_request_id = r.id AND s.line_id = l.line AND s.qty >= l.qty)))
     LIMIT 1;
    IF FOUND THEN
        PERFORM public.phase07_refuse('ck_production_batch_operation_one_line', 'PARALLEL_LINE_NEEDS_SPLIT_APPROVAL',
            format('P07-INV-07, no approved split covers the lines and quantities of %s', bad.a));
    END IF;
END;
$fn$;

-- the whole route against the pinned OPC; which operations share a unit (a missing section) needs the BOM and
-- stays with the service
CREATE FUNCTION phase07_check_route(p_batch uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    rule constant text := 'ck_production_batch_operation_route';
    performed int;
    finals int;
    ends int;
    listed int;
    planned_ops int;
BEGIN
    SELECT w.*, o.uom_id AS order_uom INTO b FROM public.production_work_batch w
      JOIN public.production_work_order o ON o.id = w.work_order_id WHERE w.id = p_batch;
    SELECT count(*), count(*) FILTER (WHERE final) INTO performed, finals FROM public.phase07_figures(p_batch);
    SELECT count(*) INTO listed FROM public.production_batch_operation WHERE work_batch_id = p_batch;
    SELECT count(*) INTO planned_ops FROM public.engineering_opc_operation WHERE opc_revision_id = b.opc_revision_id;
    IF performed = 0 OR finals <> 1 THEN
        PERFORM public.phase07_refuse(rule, 'FINAL_GATE_UNCLEAR', 'exactly one final quality gate');
    END IF;
    IF listed <> (CASE b.batch_kind WHEN 'STANDARD' THEN planned_ops ELSE 1 END) THEN
        PERFORM public.phase07_refuse(rule, 'INVALID', 'every operation of the OPC once; returned goods: the final gate');
    END IF;
    IF EXISTS (SELECT 1 FROM public.production_batch_operation
                WHERE work_batch_id = p_batch AND is_final_gate AND uom_id <> b.order_uom) THEN
        PERFORM public.phase07_refuse(rule, 'FINAL_GATE_UNCLEAR', 'the final gate counts the unit of the order');
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.production_batch_operation o JOIN public.engineering_opc_operation p ON p.id = o.opc_operation_id
         WHERE o.work_batch_id = p_batch AND o.state = 'SKIPPED' AND NOT p.optional AND p.alternative_group = '') THEN
        PERFORM public.phase07_refuse(rule, 'OPERATION_NOT_OPTIONAL', 'only an optional or alternative one is skipped');
    END IF;
    IF b.batch_kind = 'STANDARD' AND EXISTS (
        SELECT 1 FROM public.production_batch_operation o JOIN public.engineering_opc_operation p ON p.id = o.opc_operation_id
         WHERE o.work_batch_id = p_batch AND p.alternative_group <> ''
         GROUP BY p.alternative_group
        HAVING count(*) FILTER (WHERE o.state <> 'SKIPPED') > 1
            OR (count(*) FILTER (WHERE o.state <> 'SKIPPED') = 0 AND NOT bool_and(p.optional))) THEN
        PERFORM public.phase07_refuse(rule, 'ALTERNATIVE_NOT_CHOSEN', 'exactly one of the group');
    END IF;
    SELECT count(*) INTO ends FROM public.phase07_figures(p_batch) f
     WHERE NOT EXISTS (SELECT 1 FROM public.production_batch_route_edge e WHERE e.predecessor_id = f.op);
    IF ends <> 1 THEN
        PERFORM public.phase07_refuse(rule, 'LAST_OPERATION_UNCLEAR', 'exactly one last operation');
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.production_batch_route_edge e
          LEFT JOIN public.phase07_figures(p_batch) p ON p.op = e.predecessor_id
          LEFT JOIN public.phase07_figures(p_batch) s ON s.op = e.successor_id
         WHERE e.work_batch_id = p_batch AND (p.op IS NULL OR s.op IS NULL OR p.pos >= s.pos)) THEN
        PERFORM public.phase07_refuse(rule, 'INVALID', 'a step joins two performed operations, forwards');
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.production_batch_route_edge e
          JOIN public.phase07_figures(p_batch) p ON p.op = e.predecessor_id
          JOIN public.phase07_figures(p_batch) s ON s.op = e.successor_id
         WHERE p.m % s.m <> 0 AND s.m % p.m <> 0) THEN
        PERFORM public.phase07_refuse(rule, 'PART_RATIO_NOT_WHOLE', 'one quantity is a whole multiple of the other');
    END IF;
    IF EXISTS (
        WITH RECURSIVE
        f AS MATERIALIZED (SELECT * FROM public.phase07_figures(p_batch)),
        dep AS MATERIALIZED (SELECT predecessor_id AS a, successor_id AS z FROM public.engineering_opc_dependency
                              WHERE opc_revision_id = b.opc_revision_id),
        opc(a, z) AS (SELECT a, z FROM dep UNION SELECT o.a, d.z FROM opc o JOIN dep d ON d.a = o.z),
        edge AS MATERIALIZED (SELECT predecessor_id AS a, successor_id AS z FROM public.production_batch_route_edge
                               WHERE work_batch_id = p_batch),
        have(a, z) AS (SELECT a, z FROM edge UNION SELECT h.a, e.z FROM have h JOIN edge e ON e.a = h.z),
        want AS (SELECT p.op AS a, s.op AS z FROM opc JOIN f p ON p.opc = opc.a JOIN f s ON s.opc = opc.z)
        (SELECT a, z FROM want EXCEPT SELECT a, z FROM have)
        UNION ALL (SELECT a, z FROM have EXCEPT SELECT a, z FROM want)
        UNION ALL (SELECT e.a, e.z FROM edge e JOIN edge x ON x.a = e.a AND x.z <> e.z JOIN have h ON h.a = x.z AND h.z = e.z)
        UNION ALL (SELECT g.op, g.op FROM f g CROSS JOIN f last WHERE last.final AND g.gate AND NOT g.final
                      AND NOT EXISTS (SELECT 1 FROM have h WHERE h.a = g.op AND h.z = last.op))
        UNION ALL (SELECT s.op, s.op FROM f s CROSS JOIN f last WHERE last.final AND s.op <> last.op
                      AND NOT EXISTS (SELECT 1 FROM edge e WHERE e.a = s.op)
                      AND NOT EXISTS (SELECT 1 FROM have h WHERE h.a = last.op AND h.z = s.op))) THEN
        PERFORM public.phase07_refuse(rule, 'INVALID', 'the steps are those of the OPC, only the direct ones, one final gate');
    END IF;
    -- a section: plain chains of one unit between one fork and one join, no gate inside
    IF EXISTS (
        WITH o AS MATERIALIZED (SELECT * FROM public.production_batch_operation WHERE work_batch_id = p_batch),
        e AS MATERIALIZED (SELECT * FROM public.production_batch_route_edge WHERE work_batch_id = p_batch),
        branch AS (SELECT section_fork_id AS fork, section_branch AS nr, count(*) AS ops FROM o
                    WHERE section_fork_id IS NOT NULL GROUP BY 1, 2),
        steps AS (SELECT x.section_fork_id AS fork, x.section_branch AS nr, count(*) AS n,
                         count(*) FILTER (WHERE x.predecessor_id = x.section_fork_id) AS starts,
                         count(*) FILTER (WHERE s.section_fork_id IS DISTINCT FROM x.section_fork_id
                                             OR s.section_branch IS DISTINCT FROM x.section_branch) AS leaves,
                         min(s.id::text) FILTER (WHERE s.section_fork_id IS DISTINCT FROM x.section_fork_id
                                             OR s.section_branch IS DISTINCT FROM x.section_branch) AS joined
                    FROM e x JOIN o s ON s.id = x.successor_id
                   WHERE x.section_fork_id IS NOT NULL GROUP BY 1, 2)
        SELECT 1 FROM branch FULL JOIN steps USING (fork, nr)
         WHERE ops IS NULL OR n IS NULL OR n <> ops + 1 OR starts <> 1 OR leaves <> 1
        UNION ALL
        SELECT 1 FROM steps GROUP BY fork HAVING count(*) < 2 OR count(DISTINCT joined) <> 1
        UNION ALL
        SELECT 1 FROM o JOIN o k ON k.id = o.section_fork_id
         WHERE k.units_per_output <> o.units_per_output
            OR (SELECT count(*) FROM e WHERE e.predecessor_id = o.id) <> 1
        UNION ALL
        SELECT 1 FROM e JOIN o p ON p.id = e.predecessor_id
         WHERE (e.section_fork_id IS NOT NULL AND p.id <> e.section_fork_id
                AND (p.section_fork_id IS DISTINCT FROM e.section_fork_id
                     OR p.section_branch IS DISTINCT FROM e.section_branch))
            OR (p.section_fork_id IS NOT NULL AND e.section_fork_id IS DISTINCT FROM p.section_fork_id)) THEN
        PERFORM public.phase07_refuse(rule, 'SHARED_UNIT_ROUTE_NOT_SUPPORTED', 'the shape of a section');
    END IF;
END;
$fn$;
"""

GUARDS_SQL = r"""
-- ------------------------------------------------------------------------------------------ work order
CREATE FUNCTION phase07_work_order_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'RELEASED' AND OLD.status = 'DRAFT' AND EXISTS (
        SELECT 1 FROM public.identity_serial WHERE id = NEW.serial_id AND status = 'CANCELLED') THEN
        PERFORM public.phase07_refuse('ck_production_work_order_serial', 'SERIAL_CANCELLED', 'REV-1016');
    END IF;
    IF NEW.status = 'RELEASED' AND OLD.status = 'DRAFT' AND NOT EXISTS (
        SELECT 1 FROM public.engineering_technical_package p JOIN public.identity_serial s ON s.id = NEW.serial_id
         WHERE p.id = NEW.technical_package_id AND p.status = 'RELEASED' AND p.style_revision_id = s.style_revision_id
           AND p.released_bom_revision_id = NEW.bom_revision_id AND p.released_opc_revision_id = NEW.opc_revision_id
           FOR SHARE OF p) THEN
        PERFORM public.phase07_refuse('ck_production_work_order_package', 'PACKAGE_NOT_RELEASED',
            'the RELEASED package of the serial, with the BOM and OPC it released');
    END IF;
    IF NEW.status = 'COMPLETED' AND OLD.status = 'CLOSED' AND NOT EXISTS (
        SELECT 1 FROM public.production_fg_receipt r
          JOIN public.production_posting p ON p.id = r.reversal_transaction_id
          JOIN public.production_work_batch b ON b.id = r.work_batch_id
         WHERE b.work_order_id = NEW.id AND b.batch_kind = 'STANDARD' AND p.xact_id = public.phase07_xact()) THEN
        PERFORM public.phase07_refuse('ck_production_work_order_reopen', 'WORK_ORDER_CLOSED',
            'only a reversed finished-goods receipt opens a CLOSED order');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_work_order_guard BEFORE UPDATE ON public.production_work_order
    FOR EACH ROW EXECUTE FUNCTION phase07_work_order_guard();

CREATE FUNCTION phase07_order_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_check_order(NEW.id);
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_work_order_z_check AFTER UPDATE ON public.production_work_order
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.status IS DISTINCT FROM OLD.status AND NEW.status = 'CLOSED')
    EXECUTE FUNCTION phase07_order_deferred();

-- two operations never work on the same physical piece, says the person who releases the order. The second one may be
-- where the pieces come together (a gate too), so nothing more is asked of the two than that the order has them.
CREATE FUNCTION phase07_separate_pair_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF (SELECT count(*) FROM public.production_work_order o
          JOIN public.engineering_opc_operation p ON p.opc_revision_id = o.opc_revision_id
         WHERE o.id = NEW.work_order_id AND o.released_by_id = NEW.confirmed_by_id
           AND p.id IN (NEW.first_operation_id, NEW.second_operation_id)) <> 2 THEN
        PERFORM public.phase07_refuse('ck_production_work_order_separate_pair_content', 'INVALID',
            'confirmed with the release and by who releases, two operations of the pinned OPC');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_work_order_separate_pair_z_check
    AFTER INSERT ON public.production_work_order_separate_pair
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_separate_pair_deferred();

-- --------------------------------------------------------------------------------------------- posting
CREATE FUNCTION phase07_posting_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text := public.phase07_lock(NEW.work_order_id, NULL);
BEGIN
    IF st IS NULL OR st IN ('DRAFT', 'CANCELLED') THEN
        PERFORM public.phase07_refuse('ck_production_posting_order_released', 'STATE_NOT_ALLOWED',
            'postings need a released work order');
    END IF;
    NEW.xact_id := public.phase07_xact();
    NEW.recorded_at := now();
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_posting_guard BEFORE INSERT ON public.production_posting
    FOR EACH ROW EXECUTE FUNCTION phase07_posting_guard();

-- --------------------------------------------------------------------------------------------- batches
CREATE FUNCTION phase07_batch_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text := public.phase07_lock(NEW.work_order_id, NEW.source_work_batch_id);
    known record;
    rec record;
    released bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF st IS NULL OR st IN ('DRAFT', 'CANCELLED') THEN
            PERFORM public.phase07_refuse('ck_production_work_batch_order_open', 'STATE_NOT_ALLOWED',
                'a batch needs a released work order');
        END IF;
        IF st = 'CLOSED' AND NEW.batch_kind = 'STANDARD' THEN
            PERFORM public.phase07_refuse('ck_production_work_batch_order_open', 'WORK_ORDER_CLOSED', 'REV-0918');
        END IF;
        IF NEW.route_frozen THEN
            PERFORM public.phase07_refuse('ck_production_work_batch_route_frozen', 'STATE_NOT_ALLOWED',
                'the route is written first and frozen then');
        END IF;
        NEW.initial_qty := NEW.planned_qty;
        IF NEW.batch_kind = 'RETURNED_GOODS' THEN
            -- the source id may belong to batches of other work orders
            PERFORM pg_advisory_xact_lock(hashtextextended(NEW.source_kind || ':' || NEW.source_id, 707));
            SELECT COALESCE(sum(planned_qty), 0) AS used, min(returned_qty) AS low, max(returned_qty) AS high INTO known
              FROM public.production_work_batch WHERE source_kind = NEW.source_kind AND source_id = NEW.source_id;
            IF known.low <> NEW.returned_qty OR known.high <> NEW.returned_qty
               OR known.used + NEW.planned_qty > NEW.returned_qty THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_returned', 'RETURN_EXCEEDS_RETURNED_QTY', 'P07-INV-17');
            END IF;
        END IF;
        IF NEW.source_kind = 'RECEIPT_REVERSED' AND NEW.source_receipt_id IS NOT NULL THEN
            -- the receipt row needs no lock: whoever changes it holds the lock of its batch, taken above
            SELECT r.qty, r.disposition_id, r.reversal_id INTO rec FROM public.production_fg_receipt r
             WHERE r.receipt_id = NEW.source_receipt_id AND r.work_batch_id = NEW.source_work_batch_id;
            IF NOT FOUND THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_settled_receipt', 'INVALID',
                    'no receipt of the source batch');
            END IF;
            IF rec.reversal_id IS NULL THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_settled_reversed', 'STATE_NOT_ALLOWED',
                    'the receipt is not reversed');
            END IF;
            SELECT COALESCE(sum(planned_qty), 0) AS used INTO known
              FROM public.production_work_batch WHERE source_receipt_id = NEW.source_receipt_id;
            IF NEW.returned_qty > rec.qty OR known.used + NEW.planned_qty > rec.qty THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_settled_qty', 'RETURN_EXCEEDS_RETURNED_QTY',
                    'P07-INV-17, more than the reversed receipt had');
            END IF;
            released := public.phase07_released(rec.disposition_id);
            IF released IS NULL THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_settled_release', 'DISPOSITION_REVERSED',
                    'the units are with Quality again');
            END IF;
            IF public.phase07_received_of(rec.disposition_id) + public.phase07_settled(NEW.source_work_batch_id, rec.disposition_id)
               + NEW.planned_qty > released THEN
                PERFORM public.phase07_refuse('ck_production_work_batch_settled_released', 'GOODS_ALREADY_RECEIVED',
                    'P07-INV-16, the units were received again');
            END IF;
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.planned_qty = OLD.planned_qty AND NEW.route_frozen = OLD.route_frozen
       AND NEW.merged_into_id IS NOT DISTINCT FROM OLD.merged_into_id AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF st = 'CLOSED' AND NEW.batch_kind = 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_order_open', 'WORK_ORDER_CLOSED', 'REV-0918');
    END IF;
    IF OLD.route_frozen AND NOT NEW.route_frozen AND NEW.batch_kind <> 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_route_frozen', 'RETURN_BATCH_NOT_ALLOWED',
            'returned goods have one operation');
    END IF;
    IF NEW.planned_qty <> OLD.planned_qty AND NEW.batch_kind <> 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_planned', 'RETURN_BATCH_NOT_ALLOWED',
            'returned goods are not split or merged');
    END IF;
    IF NEW.status = 'CANCELLED' AND OLD.status <> 'CANCELLED' AND EXISTS (
        SELECT 1 FROM public.production_wip_balance w JOIN public.production_batch_operation o
            ON o.id = w.batch_operation_id WHERE o.work_batch_id = NEW.id AND w.qty <> 0) THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_cancelled_empty', 'STATE_NOT_ALLOWED',
            'a batch with units is not cancelled');
    END IF;
    IF NEW.status = 'CANCELLED' AND OLD.status <> 'CANCELLED' AND EXISTS (
        SELECT 1 FROM public.production_activity a JOIN public.production_batch_operation o ON o.id = a.batch_operation_id
         WHERE o.work_batch_id = NEW.id AND a.state <> 'CLOSED') THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_cancelled_idle', 'BATCH_HAS_OPEN_WORK',
            'work on the batch is running or paused');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_work_batch_guard BEFORE INSERT OR UPDATE ON public.production_work_batch
    FOR EACH ROW EXECUTE FUNCTION phase07_batch_guard();

CREATE FUNCTION phase07_batch_frozen() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_check_route(NEW.id);
    PERFORM public.phase07_set_allowance(NEW.id);
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_production_work_batch_route AFTER UPDATE ON public.production_work_batch
    FOR EACH ROW WHEN (NEW.route_frozen AND NOT OLD.route_frozen) EXECUTE FUNCTION phase07_batch_frozen();

CREATE FUNCTION phase07_batch_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    moved bigint;
BEGIN
    SELECT * INTO b FROM public.production_work_batch WHERE id = NEW.id;
    SELECT COALESCE(sum(CASE WHEN target_batch_id = b.id THEN qty ELSE -qty END), 0) INTO moved
      FROM public.production_batch_link
     WHERE (target_batch_id = b.id AND kind = 'MERGE') OR (source_batch_id = b.id AND kind <> 'RETURNED_GOODS');
    IF b.planned_qty <> b.initial_qty + moved THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_planned', 'STATE_NOT_ALLOWED',
            'P07-INV-06, planned quantity changes only by a split or a merge');
    END IF;
    IF b.status = 'MERGED' AND NOT EXISTS (
        SELECT 1 FROM public.production_batch_link
         WHERE kind = 'MERGE' AND source_batch_id = b.id AND target_batch_id = b.merged_into_id) THEN
        PERFORM public.phase07_refuse('ck_production_work_batch_merge_link', 'STATE_NOT_ALLOWED', 'a merge has its link');
    END IF;
    IF b.batch_kind = 'RETURNED_GOODS' THEN
        IF NOT EXISTS (SELECT 1 FROM public.production_batch_link
                        WHERE kind = 'RETURNED_GOODS' AND target_batch_id = b.id AND source_batch_id = b.source_work_batch_id)
           OR NOT EXISTS (SELECT 1 FROM public.production_quantity_ledger
                           WHERE work_batch_id = b.id AND kind = 'RETURN_IN' AND qty = b.planned_qty) THEN
            PERFORM public.phase07_refuse('ck_production_work_batch_return_opened', 'STATE_NOT_ALLOWED',
                'returned goods come in with all their units and a link to the source batch');
        END IF;
        PERFORM public.phase07_check_batch(b.source_work_batch_id);
    END IF;
    PERFORM public.phase07_check_batch(b.id);
    PERFORM public.phase07_check_order(b.work_order_id);
    PERFORM public.phase07_check_lines(b.work_order_id);
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_work_batch_z_new AFTER INSERT ON public.production_work_batch
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_batch_deferred();
CREATE CONSTRAINT TRIGGER trg_production_work_batch_z_changed AFTER UPDATE ON public.production_work_batch
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.planned_qty <> OLD.planned_qty OR NEW.route_frozen <> OLD.route_frozen
          OR NEW.merged_into_id IS DISTINCT FROM OLD.merged_into_id)
    EXECUTE FUNCTION phase07_batch_deferred();

-- ------------------------------------------------------------------------------------- operations, route
CREATE FUNCTION phase07_section_unused(p_fork uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.production_wip_balance w JOIN public.production_batch_operation o
                   ON o.id = w.batch_operation_id WHERE o.section_fork_id = p_fork AND w.qty <> 0) THEN
        PERFORM public.phase07_refuse('ck_production_batch_operation_section_unused', 'STATE_NOT_ALLOWED',
            'REV-0933, the section was used');
    END IF;
END;
$fn$;

CREATE FUNCTION phase07_operation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    p record;
BEGIN
    IF TG_OP = 'UPDATE' AND pg_trigger_depth() < 2 AND (NEW.replaced_qty, NEW.replacement_qty)
           IS DISTINCT FROM (OLD.replaced_qty, OLD.replacement_qty) THEN
        RAISE EXCEPTION 'ck_production_batch_operation_derived: replacement figures follow the approved requests'
            USING ERRCODE = 'restrict_violation';
    END IF;
    SELECT work_order_id, opc_revision_id, route_frozen, batch_kind INTO b
      FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    IF TG_OP = 'INSERT' OR (NEW.route_position, NEW.units_per_output, NEW.section_fork_id, NEW.section_branch,
            NEW.route_decision, NEW.state = 'SKIPPED') IS DISTINCT FROM (OLD.route_position, OLD.units_per_output,
            OLD.section_fork_id, OLD.section_branch, OLD.route_decision, OLD.state = 'SKIPPED') THEN
        IF b.route_frozen THEN
            RAISE EXCEPTION 'ck_production_batch_operation_frozen: the route of the batch is frozen'
                USING ERRCODE = 'restrict_violation';
        END IF;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF (NEW.replaced_qty, NEW.replacement_qty) <> (0, 0) THEN
            PERFORM public.phase07_refuse('ck_production_batch_operation_derived', 'INVALID', 'starts without a replacement');
        END IF;
        SELECT opc_revision_id, op_kind, quality_gate INTO p FROM public.engineering_opc_operation
         WHERE id = NEW.opc_operation_id;
        IF p.opc_revision_id IS DISTINCT FROM b.opc_revision_id OR p.quality_gate <> NEW.is_quality_gate
           OR (p.op_kind <> 'SETUP') <> NEW.is_counted THEN
            PERFORM public.phase07_refuse('ck_production_batch_operation_opc', 'INVALID',
                'an operation of the pinned OPC with its own gate flag and kind');
        END IF;
    ELSIF (NEW.units_per_output, NEW.section_fork_id, NEW.section_branch, NEW.state = 'SKIPPED') IS DISTINCT FROM
          (OLD.units_per_output, OLD.section_fork_id, OLD.section_branch, OLD.state = 'SKIPPED') THEN
        IF EXISTS (SELECT 1 FROM public.production_wip_balance WHERE batch_operation_id = NEW.id AND qty <> 0) THEN
            PERFORM public.phase07_refuse('ck_production_batch_operation_unused', 'STATE_NOT_ALLOWED', 'the operation was used');
        END IF;
        PERFORM public.phase07_section_unused(OLD.section_fork_id);
        PERFORM public.phase07_section_unused(NEW.section_fork_id);
    END IF;
    -- P07-INV-07: the lines are judged at the end of the transaction, under the lock of the order
    IF TG_OP = 'INSERT' THEN
        IF NEW.line_id IS NOT NULL THEN
            PERFORM public.phase07_lock(b.work_order_id, NULL);
        END IF;
    ELSIF NEW.line_id IS DISTINCT FROM OLD.line_id OR (NEW.state = 'SKIPPED' AND OLD.state <> 'SKIPPED') THEN
        PERFORM public.phase07_lock(b.work_order_id, NULL);
        IF EXISTS (SELECT 1 FROM public.production_activity WHERE batch_operation_id = NEW.id AND state <> 'CLOSED') THEN
            PERFORM public.phase07_refuse('ck_production_batch_operation_open_work', 'BATCH_HAS_OPEN_WORK',
                'the line and the route stay while work is running or paused');
        END IF;
        -- REV-0992: where finished work was done is not lost, and a freed line does not bypass P07-INV-07
        IF OLD.line_id IS NOT NULL AND NEW.line_id IS DISTINCT FROM OLD.line_id
           AND EXISTS (SELECT 1 FROM public.production_wip_balance WHERE batch_operation_id = NEW.id AND qty <> 0)
           AND NOT EXISTS (
               SELECT 1 FROM public.production_line_split_request r
                 JOIN public.production_line_split_request_operation x ON x.line_split_request_id = r.id
                 JOIN public.production_line_split_request_share s ON s.line_split_request_id = r.id
                WHERE r.work_order_id = b.work_order_id AND r.status = 'APPROVED'
                  AND x.opc_operation_id = NEW.opc_operation_id AND s.line_id = NEW.line_id) THEN
            PERFORM public.phase07_refuse('ck_production_batch_operation_used_line', 'PARALLEL_LINE_NEEDS_SPLIT_APPROVAL',
                'REV-0992, the line of an operation with units changes only under an approved line split');
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_batch_operation_guard BEFORE INSERT OR UPDATE ON public.production_batch_operation
    FOR EACH ROW EXECUTE FUNCTION phase07_operation_guard();

CREATE FUNCTION phase07_operation_lines_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_check_lines(work_order_id) FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_batch_operation_z_line_new AFTER INSERT ON public.production_batch_operation
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.line_id IS NOT NULL)
    EXECUTE FUNCTION phase07_operation_lines_deferred();
CREATE CONSTRAINT TRIGGER trg_production_batch_operation_z_line_changed AFTER UPDATE ON public.production_batch_operation
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.line_id IS NOT NULL AND (NEW.line_id IS DISTINCT FROM OLD.line_id
          OR (OLD.state = 'SKIPPED' AND NEW.state <> 'SKIPPED')))
    EXECUTE FUNCTION phase07_operation_lines_deferred();

CREATE FUNCTION phase07_edge_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF pg_trigger_depth() < 2 THEN
            RAISE EXCEPTION 'ck_production_batch_route_edge_derived: withdrawn units follow the ledger'
                USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'DELETE' THEN e := OLD; ELSE e := NEW; END IF;
    IF (SELECT route_frozen FROM public.production_work_batch WHERE id = e.work_batch_id) THEN
        RAISE EXCEPTION 'ck_production_batch_route_edge_frozen: the route of the batch is frozen'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF e.withdrawn_qty <> 0 OR e.replaced_withdrawn_qty <> 0 THEN
        PERFORM public.phase07_refuse('ck_production_batch_route_edge_unused', 'STATE_NOT_ALLOWED', 'units stood on this step');
    END IF;
    PERFORM public.phase07_section_unused(e.section_fork_id);
    RETURN e;
END;
$fn$;
CREATE TRIGGER trg_production_batch_route_edge_guard BEFORE INSERT OR UPDATE OR DELETE ON public.production_batch_route_edge
    FOR EACH ROW EXECUTE FUNCTION phase07_edge_guard();

CREATE FUNCTION phase07_derived_only() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'ck_%_derived: written only with a ledger entry', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_wip_balance_b_derived BEFORE INSERT OR UPDATE ON public.production_wip_balance
    FOR EACH ROW EXECUTE FUNCTION phase07_derived_only();

-- ---------------------------------------------------------------------------------------------- ledger
CREATE FUNCTION phase07_ledger_post() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    op record;
    orig record;
    rw record;
    sub record;
    r record;
    st text;
    left_qty int;
BEGIN
    SELECT work_order_id INTO b FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    st := public.phase07_lock(b.work_order_id, NEW.work_batch_id);
    PERFORM public.phase07_posting_check(NEW.transaction_id, b.work_order_id);
    SELECT * INTO b FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    IF b.batch_kind = 'STANDARD' AND st = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_order_open', 'WORK_ORDER_CLOSED', 'REV-0918');
    END IF;
    IF b.status IN ('MERGED', 'CANCELLED') OR NOT b.route_frozen THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_batch_live', 'STATE_NOT_ALLOWED', 'the batch takes no postings');
    END IF;
    SELECT * INTO op FROM public.production_batch_operation WHERE id = NEW.batch_operation_id;
    IF NOT op.is_counted OR op.state = 'SKIPPED' THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_counted', 'INVALID', 'not a counted operation of the batch');
    END IF;
    IF (op.is_quality_gate AND (NEW.kind IN ('OUTPUT', 'SCRAP', 'REWORK_OPEN') OR 'GOOD' IN (NEW.from_bucket, NEW.to_bucket)))
       OR (NOT op.is_quality_gate AND (NEW.from_bucket LIKE 'QC%' OR NEW.to_bucket LIKE 'QC%')) THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_gate', 'INVALID', 'stations count GOOD, quality gates QC units');
    END IF;
    IF (NEW.kind = 'RETURN_IN') <> (b.batch_kind = 'RETURNED_GOODS')
       AND NEW.kind IN ('RETURN_IN', 'SPLIT_OUT', 'SPLIT_IN', 'MERGE_OUT', 'MERGE_IN', 'QC_SUBMIT') THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_batch_kind', 'RETURN_BATCH_NOT_ALLOWED',
            'units of returned goods enter once, by RETURN_IN');
    END IF;
    IF NEW.reason_code_id IS NOT NULL THEN
        SELECT kind, status INTO r FROM public.production_reason_code WHERE id = NEW.reason_code_id;
        IF r.status = 'PROPOSED' OR (NEW.kind = 'SCRAP' AND r.kind <> 'SCRAP')
           OR (NEW.kind = 'REWORK_OPEN' AND r.kind <> 'REWORK') THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_reason_kind', 'INVALID', 'an approved reason of this kind');
        END IF;
    END IF;

    -- a correction, or what was made before the end but came in later, may name finished work
    IF NEW.activity_id IS NOT NULL AND NEW.kind <> 'REVERSAL' THEN
        SELECT state INTO st FROM public.production_activity WHERE id = NEW.activity_id FOR SHARE;
        IF st = 'CLOSED' AND NOT (SELECT captured_offline FROM public.production_posting WHERE id = NEW.transaction_id) THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_activity_open', 'STATE_NOT_ALLOWED',
                'the activity is closed, a new one is started');
        END IF;
    END IF;

    IF NEW.kind = 'REVERSAL' THEN
        SELECT * INTO orig FROM public.production_quantity_ledger WHERE id = NEW.reverses_entry_id;
        IF orig.kind IN ('SPLIT_OUT', 'SPLIT_IN', 'MERGE_OUT', 'MERGE_IN', 'RETURN_IN', 'QC_SUBMIT', 'REVERSAL') THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_reversible', 'ENTRY_NOT_REVERSIBLE', orig.kind);
        END IF;
        IF orig.kind = 'REWORK_RETURN' AND op.is_quality_gate THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_reversible', 'QUALITY_ENTRY_NOT_REVERSIBLE', orig.kind);
        END IF;
        IF (orig.work_batch_id, orig.batch_operation_id, orig.qty, orig.from_bucket, orig.to_bucket, orig.rework_order_id,
            orig.qc_submission_id, orig.pass_kind) IS DISTINCT FROM (NEW.work_batch_id, NEW.batch_operation_id, NEW.qty,
            NEW.to_bucket, NEW.from_bucket, NEW.rework_order_id, NEW.qc_submission_id, NEW.pass_kind) THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_mirror', 'INVALID', 'a reversal is the mirror image of its entry');
        END IF;
        IF orig.kind LIKE 'QC%' AND NOT EXISTS (
            SELECT 1 FROM public.production_qc_disposition_entry d
              JOIN public.production_qc_disposition_reversal v ON v.disposition_id = d.disposition_id
             WHERE d.ledger_entry_id = orig.id AND v.transaction_id = NEW.transaction_id) THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_reversible', 'QUALITY_ENTRY_NOT_REVERSIBLE',
                'a decision is taken back whole, by Quality');
        END IF;
        IF EXISTS (SELECT 1 FROM public.production_replacement_request_scrap s
                     JOIN public.production_replacement_request q ON q.id = s.replacement_request_id
                    WHERE s.ledger_entry_id = orig.id AND q.status IN ('REQUESTED', 'APPROVED')) THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_not_replaced', 'SCRAP_USED_BY_REPLACEMENT', 'P07-INV-15');
        END IF;
        UPDATE public.production_batch_route_edge e SET withdrawn_qty = e.withdrawn_qty - NEW.qty
          FROM public.production_quantity_ledger_withdrawal w WHERE w.ledger_entry_id = orig.id AND w.route_edge_id = e.id;
    END IF;

    IF NEW.kind IN ('QC_SUBMIT', 'REWORK_RETURN') AND NEW.qc_submission_id IS NOT NULL THEN
        SELECT * INTO sub FROM public.production_qc_submission WHERE id = NEW.qc_submission_id;
        IF sub.submitted_qty <> NEW.qty OR sub.transaction_id <> NEW.transaction_id
           OR sub.origin <> (CASE NEW.kind WHEN 'QC_SUBMIT' THEN 'FIRST' ELSE 'REWORK' END)
           OR (NEW.kind = 'REWORK_RETURN' AND sub.parent_submission_id IS DISTINCT FROM
               (SELECT qc_submission_id FROM public.production_rework_order WHERE id = NEW.rework_order_id)) THEN
            PERFORM public.phase07_refuse('ck_production_qc_submission_entry', 'INVALID', 'the submission and its entry differ');
        END IF;
    END IF;

    IF NEW.rework_order_id IS NOT NULL THEN
        SELECT * INTO rw FROM public.production_rework_order WHERE id = NEW.rework_order_id FOR UPDATE;
        left_qty := rw.qty - rw.returned_qty - rw.scrapped_qty;
        IF rw.state = 'CANCELLED' THEN
            PERFORM public.phase07_refuse('ck_production_rework_order_live', 'REWORK_EXCEEDS_OPEN', 'the rework order was cancelled');
        END IF;
        IF NEW.kind IN ('REWORK_OPEN', 'QC_REWORK', 'RETURN_IN') THEN
            IF rw.qty <> NEW.qty OR rw.origin <> (CASE NEW.kind WHEN 'REWORK_OPEN' THEN 'STATION'
                    WHEN 'QC_REWORK' THEN 'QUALITY' ELSE 'RETURNED_GOODS' END)
               OR rw.qc_submission_id IS DISTINCT FROM NEW.qc_submission_id THEN
                PERFORM public.phase07_refuse('ck_production_rework_order_entry', 'INVALID', 'the rework order and its entry differ');
            END IF;
        ELSIF NEW.kind IN ('REWORK_RETURN', 'REWORK_SCRAP') THEN
            IF NEW.qty > left_qty THEN
                PERFORM public.phase07_refuse('ck_production_rework_order_open', 'REWORK_EXCEEDS_OPEN', 'WIP-03');
            END IF;
            UPDATE public.production_rework_order
               SET returned_qty = returned_qty + CASE NEW.kind WHEN 'REWORK_RETURN' THEN NEW.qty ELSE 0 END,
                   scrapped_qty = scrapped_qty + CASE NEW.kind WHEN 'REWORK_SCRAP' THEN NEW.qty ELSE 0 END,
                   state = CASE WHEN NEW.qty = left_qty THEN 'DONE' ELSE 'IN_PROGRESS' END
             WHERE id = rw.id;
        ELSIF orig.kind IN ('REWORK_RETURN', 'REWORK_SCRAP') THEN
            UPDATE public.production_rework_order
               SET returned_qty = returned_qty - CASE orig.kind WHEN 'REWORK_RETURN' THEN NEW.qty ELSE 0 END,
                   scrapped_qty = scrapped_qty - CASE orig.kind WHEN 'REWORK_SCRAP' THEN NEW.qty ELSE 0 END,
                   work_started = true, state = 'IN_PROGRESS'
             WHERE id = rw.id;
        ELSE  -- its opening is taken back
            IF rw.state <> 'OPEN' THEN
                PERFORM public.phase07_refuse('ck_production_rework_order_untouched',
                    CASE rw.origin WHEN 'QUALITY' THEN 'DISPOSITION_REWORK_STARTED' ELSE 'BATCH_HAS_OPEN_WORK' END,
                    'the rework was started');
            END IF;
            UPDATE public.production_rework_order SET state = 'CANCELLED' WHERE id = rw.id;
        END IF;
    END IF;

    IF NEW.from_bucket IS NOT NULL THEN
        UPDATE public.production_wip_balance SET qty = qty - NEW.qty
         WHERE batch_operation_id = NEW.batch_operation_id AND bucket = NEW.from_bucket AND qty >= NEW.qty;
        IF NOT FOUND THEN
            PERFORM public.phase07_refuse('ck_production_wip_balance_qty_nonneg', 'OUTPUT_EXCEEDS_INPUT',
                'P07-INV-01, not that many units in ' || NEW.from_bucket);
        END IF;
    END IF;
    IF NEW.to_bucket IS NOT NULL THEN
        INSERT INTO public.production_wip_balance AS w (id, batch_operation_id, bucket, qty)
        VALUES (gen_random_uuid(), NEW.batch_operation_id, NEW.to_bucket, NEW.qty)
        ON CONFLICT (batch_operation_id, bucket) DO UPDATE SET qty = w.qty + EXCLUDED.qty;
    END IF;
    SELECT COALESCE(max(entry_no), 0) + 1 INTO NEW.entry_no
      FROM public.production_quantity_ledger WHERE work_batch_id = NEW.work_batch_id;
    NEW.recorded_at := now();
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_quantity_ledger_post BEFORE INSERT ON public.production_quantity_ledger
    FOR EACH ROW EXECUTE FUNCTION phase07_ledger_post();

CREATE FUNCTION phase07_ledger_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    op record;
    known public.production_batch_link;
BEGIN
    IF NEW.kind IN ('QC_RELEASE', 'QC_REWORK', 'QC_SCRAP', 'QC_HOLD') AND NOT EXISTS (
        SELECT 1 FROM public.production_qc_disposition_entry WHERE ledger_entry_id = NEW.id) THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_disposition', 'INVALID', 'a decision of Quality has its line');
    END IF;
    IF NEW.kind IN ('SPLIT_OUT', 'SPLIT_IN', 'MERGE_OUT', 'MERGE_IN') AND NOT EXISTS (
        SELECT 1 FROM public.production_batch_link l
         WHERE l.transaction_id = NEW.transaction_id AND l.kind = split_part(NEW.kind, '_', 1)
           AND NEW.work_batch_id = CASE split_part(NEW.kind, '_', 2) WHEN 'OUT' THEN l.source_batch_id ELSE l.target_batch_id END) THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_link', 'INVALID', 'P07-INV-06, no split or merge without its link');
    END IF;
    -- again behind the last of these entries: the link may have been judged before they were written (REV-0967)
    IF NEW.kind IN ('SPLIT_OUT', 'SPLIT_IN', 'MERGE_OUT', 'MERGE_IN') AND NOT EXISTS (
        SELECT 1 FROM public.production_quantity_ledger e
         WHERE e.work_batch_id = NEW.work_batch_id AND e.entry_no > NEW.entry_no
           AND e.transaction_id = NEW.transaction_id AND e.kind = NEW.kind) THEN
        FOR known IN SELECT * FROM public.production_batch_link x
                  WHERE x.transaction_id = NEW.transaction_id AND x.kind = split_part(NEW.kind, '_', 1)
                    AND NEW.work_batch_id = CASE split_part(NEW.kind, '_', 2) WHEN 'OUT' THEN x.source_batch_id
                                                                              ELSE x.target_batch_id END LOOP
            PERFORM public.phase07_check_link(known);
        END LOOP;
    END IF;
    IF NEW.kind IN ('SCRAP', 'REWORK_SCRAP') THEN
        SELECT section_fork_id INTO op FROM public.production_batch_operation WHERE id = NEW.batch_operation_id;
        IF (SELECT count(DISTINCT section_branch) FROM public.production_batch_operation WHERE section_fork_id = op.section_fork_id)
           <> (SELECT count(*) + CASE WHEN op.section_fork_id IS NULL THEN 0 ELSE 1 END
                 FROM public.production_quantity_ledger_withdrawal WHERE ledger_entry_id = NEW.id) THEN
            PERFORM public.phase07_refuse('ck_production_quantity_ledger_withdrawn', 'UNIT_POSITION_UNCLEAR',
                'P07-INV-19, one place on every parallel branch');
        END IF;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.production_quantity_ledger
                    WHERE work_batch_id = NEW.work_batch_id AND entry_no > NEW.entry_no) THEN
        PERFORM public.phase07_check_batch(NEW.work_batch_id);
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_quantity_ledger_z_check AFTER INSERT ON public.production_quantity_ledger
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_ledger_deferred();

CREATE FUNCTION phase07_withdrawal_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    l record;
    e record;
BEGIN
    SELECT q.kind, q.qty, q.transaction_id, b.work_order_id, o.section_fork_id, o.section_branch INTO l
      FROM public.production_quantity_ledger q
      JOIN public.production_batch_operation o ON o.id = q.batch_operation_id
      JOIN public.production_work_batch b ON b.id = q.work_batch_id
     WHERE q.id = NEW.ledger_entry_id;
    PERFORM public.phase07_posting_check(l.transaction_id, l.work_order_id);
    SELECT section_fork_id, section_branch INTO e FROM public.production_batch_route_edge WHERE id = NEW.route_edge_id;
    IF l.kind NOT IN ('SCRAP', 'REWORK_SCRAP') OR l.section_fork_id IS NULL
       OR e.section_fork_id IS DISTINCT FROM l.section_fork_id OR e.section_branch = l.section_branch THEN
        PERFORM public.phase07_refuse('ck_production_quantity_ledger_withdrawal_branch', 'UNIT_POSITION_UNCLEAR',
            'scrap in a section withdraws the unit on another branch of it');
    END IF;
    UPDATE public.production_batch_route_edge SET withdrawn_qty = withdrawn_qty + l.qty WHERE id = NEW.route_edge_id;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_quantity_ledger_withdrawal_guard
    BEFORE INSERT ON public.production_quantity_ledger_withdrawal
    FOR EACH ROW EXECUTE FUNCTION phase07_withdrawal_guard();
"""

FLOWS_SQL = r"""
-- -------------------------------------------------------------------------------------------- quality
CREATE FUNCTION phase07_submission_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
BEGIN
    SELECT w.work_order_id, o.is_quality_gate INTO b FROM public.production_work_batch w
      JOIN public.production_batch_operation o ON o.id = NEW.batch_operation_id WHERE w.id = NEW.work_batch_id;
    PERFORM public.phase07_lock(b.work_order_id, NEW.work_batch_id);
    PERFORM public.phase07_posting_check(NEW.transaction_id, b.work_order_id);
    IF NOT b.is_quality_gate THEN
        PERFORM public.phase07_refuse('ck_production_qc_submission_gate', 'INVALID', 'not a quality gate of this batch');
    END IF;
    IF NEW.submission_no <> 1 + (SELECT count(*) FROM public.production_qc_submission
                                  WHERE batch_operation_id = NEW.batch_operation_id) THEN
        PERFORM public.phase07_refuse('ck_production_qc_submission_next_no', 'INVALID', 'submissions are numbered without gaps');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_qc_submission_guard BEFORE INSERT ON public.production_qc_submission
    FOR EACH ROW EXECUTE FUNCTION phase07_submission_guard();

-- a submission and a rework order exist only with the entry that brought the units in
CREATE FUNCTION phase07_opened_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    found_entry boolean;
BEGIN
    IF TG_TABLE_NAME = 'production_qc_submission' THEN
        SELECT EXISTS (SELECT 1 FROM public.production_quantity_ledger
                        WHERE qc_submission_id = NEW.id AND kind IN ('QC_SUBMIT', 'REWORK_RETURN')) INTO found_entry;
    ELSE
        SELECT EXISTS (SELECT 1 FROM public.production_quantity_ledger
                        WHERE rework_order_id = NEW.id AND kind IN ('REWORK_OPEN', 'QC_REWORK', 'RETURN_IN')) INTO found_entry;
    END IF;
    IF NOT found_entry THEN
        PERFORM public.phase07_refuse('ck_' || TG_TABLE_NAME || '_opened', 'INVALID', 'no ledger entry opened it');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_qc_submission_z_opened AFTER INSERT ON public.production_qc_submission
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_opened_deferred();
CREATE CONSTRAINT TRIGGER trg_production_rework_order_z_opened AFTER INSERT ON public.production_rework_order
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_opened_deferred();

-- P07-INV-09: undecided and held units of a submission over the decisions in force, without p_except
CREATE FUNCTION phase07_parts(p_submission uuid, p_except uuid, OUT undecided bigint, OUT held bigint)
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT s.submitted_qty - COALESCE(sum(d.qty) FILTER (WHERE d.source = 'UNDECIDED'), 0),
           COALESCE(sum(d.qty) FILTER (WHERE d.outcome = 'HOLD'), 0) - COALESCE(sum(d.qty) FILTER (WHERE d.source = 'HELD'), 0)
      FROM public.production_qc_submission s
      LEFT JOIN public.production_qc_disposition_entry d
        ON d.qc_submission_id = s.id AND d.disposition_id IS DISTINCT FROM p_except
       AND NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal v WHERE v.disposition_id = d.disposition_id)
     WHERE s.id = p_submission GROUP BY s.id
$fn$;

CREATE FUNCTION phase07_disposition_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    l record;
    parts record;
    used record;
BEGIN
    SELECT q.*, b.work_order_id INTO l FROM public.production_quantity_ledger q
      JOIN public.production_work_batch b ON b.id = q.work_batch_id WHERE q.id = NEW.ledger_entry_id;
    PERFORM public.phase07_posting_check(l.transaction_id, l.work_order_id);
    IF l.kind <> (CASE NEW.outcome WHEN 'RELEASED' THEN 'QC_RELEASE' ELSE 'QC_' || NEW.outcome END)
       OR l.from_bucket IS DISTINCT FROM 'QC_' || NEW.source OR l.qty <> NEW.qty
       OR l.defect_code IS DISTINCT FROM NEW.defect_code
       OR (NEW.outcome = 'REWORK' AND NOT EXISTS (
           SELECT 1 FROM public.production_rework_order WHERE id = l.rework_order_id AND disposition_id = NEW.disposition_id)) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_entry_ledger', 'INVALID', 'the line and its entry differ');
    END IF;
    IF EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE disposition_id = NEW.disposition_id) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_entry_live', 'DISPOSITION_REVERSED', 'a new decision has a new id');
    END IF;
    IF EXISTS (SELECT 1 FROM public.production_qc_disposition_entry d
                 JOIN public.production_quantity_ledger q ON q.id = d.ledger_entry_id
                WHERE d.disposition_id = NEW.disposition_id
                  AND (d.qc_submission_id <> NEW.qc_submission_id OR q.transaction_id <> l.transaction_id)) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_entry_whole', 'DISPOSITION_CONTENT_DIFFERS',
            'a disposition is written once, for one submission');
    END IF;
    -- units held by this disposition are not decided by it
    parts := public.phase07_parts(NEW.qc_submission_id, NEW.disposition_id);
    SELECT COALESCE(sum(qty) FILTER (WHERE source = 'UNDECIDED'), 0) AS undecided,
           COALESCE(sum(qty) FILTER (WHERE source = 'HELD'), 0) AS held INTO used
      FROM public.production_qc_disposition_entry WHERE disposition_id = NEW.disposition_id;
    IF (NEW.source = 'UNDECIDED' AND used.undecided + NEW.qty > parts.undecided)
       OR (NEW.source = 'HELD' AND used.held + NEW.qty > parts.held) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_entry_left', 'DISPOSITION_EXCEEDS_UNDECIDED', 'P07-INV-09');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_qc_disposition_entry_guard BEFORE INSERT ON public.production_qc_disposition_entry
    FOR EACH ROW EXECUTE FUNCTION phase07_disposition_guard();

CREATE FUNCTION phase07_disposition_reversal_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    parts record;
    st text;
BEGIN
    SELECT w.id, w.work_order_id INTO b FROM public.production_qc_submission s
      JOIN public.production_work_batch w ON w.id = s.work_batch_id WHERE s.id = NEW.qc_submission_id;
    st := public.phase07_lock(b.work_order_id, b.id);
    PERFORM public.phase07_posting_check(NEW.transaction_id, b.work_order_id);
    IF NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_entry
                    WHERE disposition_id = NEW.disposition_id AND qc_submission_id = NEW.qc_submission_id) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_reversal_known', 'INVALID', 'no such disposition');
    END IF;
    IF public.phase07_received_of(NEW.disposition_id) + public.phase07_settled(b.id, NEW.disposition_id) > 0 THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_reversal_received', 'DISPOSITION_GOODS_RECEIVED', 'P07-INV-16');
    END IF;
    parts := public.phase07_parts(NEW.qc_submission_id, NEW.disposition_id);
    IF parts.held < 0 OR parts.undecided < 0 THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_reversal_units', 'DISPOSITION_UNITS_MOVED',
            'the held units were decided later');
    END IF;
    RETURN NEW;  -- merged batch, CLOSED order, started rework, replaced scrap: refused at its REVERSAL entries
END;
$fn$;
CREATE TRIGGER trg_production_qc_disposition_reversal_guard BEFORE INSERT ON public.production_qc_disposition_reversal
    FOR EACH ROW EXECUTE FUNCTION phase07_disposition_reversal_guard();

CREATE FUNCTION phase07_disposition_reversal_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.production_qc_disposition_entry d
          LEFT JOIN public.production_quantity_ledger r
            ON r.reverses_entry_id = d.ledger_entry_id AND r.transaction_id = NEW.transaction_id
         WHERE d.disposition_id = NEW.disposition_id AND r.id IS NULL) THEN
        PERFORM public.phase07_refuse('ck_production_qc_disposition_reversal_whole', 'INVALID', 'P07-INV-18, every line is taken back');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_qc_disposition_reversal_z_whole
    AFTER INSERT ON public.production_qc_disposition_reversal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_disposition_reversal_deferred();

-- --------------------------------------------------------------------------------------------- rework
CREATE FUNCTION phase07_rework_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF (NEW.returned_qty, NEW.scrapped_qty, NEW.work_started) <> (0, 0, false) THEN
            PERFORM public.phase07_refuse('ck_production_rework_order_derived', 'INVALID', 'a rework order starts untouched');
        END IF;
    ELSIF pg_trigger_depth() < 2 AND (NEW.returned_qty, NEW.scrapped_qty, NEW.work_started, NEW.state)
              IS DISTINCT FROM (OLD.returned_qty, OLD.scrapped_qty, OLD.work_started, OLD.state) THEN
        RAISE EXCEPTION 'ck_production_rework_order_derived: its progress follows the ledger and the activities'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_rework_order_guard BEFORE INSERT OR UPDATE ON public.production_rework_order
    FOR EACH ROW EXECUTE FUNCTION phase07_rework_guard();

CREATE FUNCTION phase07_rework_operation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
    st text;
BEGIN
    IF TG_OP = 'DELETE' THEN e := OLD; ELSE e := NEW; END IF;
    SELECT state INTO st FROM public.production_rework_order WHERE id = e.rework_order_id FOR SHARE;
    IF st <> 'OPEN' THEN
        PERFORM public.phase07_refuse('ck_production_rework_order_operation_open', 'STATE_NOT_ALLOWED', 'the plan of a started rework');
    END IF;
    IF TG_OP = 'INSERT' AND NOT EXISTS (
        SELECT 1 FROM public.production_rework_order r
          JOIN public.production_batch_operation o ON o.id = r.batch_operation_id
          JOIN public.production_work_batch b ON b.id = o.work_batch_id
          JOIN public.engineering_opc_operation p ON p.opc_revision_id = b.opc_revision_id
         WHERE r.id = NEW.rework_order_id AND p.id = NEW.opc_operation_id) THEN
        PERFORM public.phase07_refuse('ck_production_rework_order_operation_opc', 'INVALID', 'not an operation of the pinned OPC');
    END IF;
    RETURN e;
END;
$fn$;
CREATE TRIGGER trg_production_rework_order_operation_guard BEFORE INSERT OR DELETE ON public.production_rework_order_operation
    FOR EACH ROW EXECUTE FUNCTION phase07_rework_operation_guard();

-- --------------------------------------------------------------------------------------- replacement
CREATE FUNCTION phase07_replacement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    st text;
    now_in uuid;
    sign int;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    SELECT w.id, w.work_order_id, w.batch_kind INTO b FROM public.production_batch_operation o
      JOIN public.production_work_batch w ON w.id = o.work_batch_id WHERE o.id = NEW.batch_operation_id;
    st := public.phase07_lock(b.work_order_id, NULL);
    now_in := public.phase07_holder(b.id);
    PERFORM public.phase07_lock(b.work_order_id, now_in);
    IF st = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_replacement_request_order_open', 'WORK_ORDER_CLOSED', 'REV-0918');
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF b.batch_kind <> 'STANDARD' THEN
            PERFORM public.phase07_refuse('ck_production_replacement_request_batch', 'RETURN_BATCH_NOT_ALLOWED',
                'new units for returned goods need a new order');
        END IF;
        IF now_in <> b.id THEN
            PERFORM public.phase07_refuse('ck_production_replacement_request_batch', 'STATE_NOT_ALLOWED', 'the batch was merged');
        END IF;
        RETURN NEW;
    END IF;
    sign := CASE NEW.status WHEN 'APPROVED' THEN 1 WHEN 'CANCELLED' THEN -1 ELSE 0 END;
    IF sign <> 0 THEN
        UPDATE public.production_batch_operation o SET replaced_qty = o.replaced_qty + sign * NEW.qty
          FROM public.production_batch_operation asked
         WHERE asked.id = NEW.batch_operation_id AND o.work_batch_id = now_in AND o.opc_operation_id = asked.opc_operation_id;
        UPDATE public.production_batch_route_edge e
           SET replaced_withdrawn_qty = e.replaced_withdrawn_qty + sign * t.qty
          FROM (SELECT p.opc_operation_id AS a, s.opc_operation_id AS z, sum(r.qty)::int AS qty
                  FROM public.production_replacement_request_scrap r
                  JOIN public.production_quantity_ledger_withdrawal w ON w.ledger_entry_id = r.ledger_entry_id
                  JOIN public.production_batch_route_edge x ON x.id = w.route_edge_id
                  JOIN public.production_batch_operation p ON p.id = x.predecessor_id
                  JOIN public.production_batch_operation s ON s.id = x.successor_id
                 WHERE r.replacement_request_id = NEW.id GROUP BY 1, 2) t,
               public.production_batch_operation p, public.production_batch_operation s
         WHERE e.work_batch_id = now_in AND p.id = e.predecessor_id AND s.id = e.successor_id
           AND p.opc_operation_id = t.a AND s.opc_operation_id = t.z;
        PERFORM public.phase07_set_allowance(now_in);
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_replacement_request_guard BEFORE INSERT OR UPDATE ON public.production_replacement_request
    FOR EACH ROW EXECUTE FUNCTION phase07_replacement_guard();

CREATE FUNCTION phase07_replacement_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b uuid;
BEGIN
    IF NEW.qty IS DISTINCT FROM (SELECT sum(qty) FROM public.production_replacement_request_scrap
                                  WHERE replacement_request_id = NEW.id) THEN
        PERFORM public.phase07_refuse('ck_production_replacement_request_scrap_sum', 'REPLACEMENT_EXCEEDS_SCRAP',
            'the request names the scrap of all its units');
    END IF;
    SELECT work_batch_id INTO b FROM public.production_batch_operation WHERE id = NEW.batch_operation_id;
    PERFORM public.phase07_check_batch(public.phase07_holder(b));
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_replacement_request_z_check
    AFTER INSERT OR UPDATE ON public.production_replacement_request
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_replacement_deferred();

CREATE FUNCTION phase07_replacement_scrap_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    q record;
    l record;
BEGIN
    SELECT o.work_batch_id, o.opc_operation_id, b.work_order_id INTO q FROM public.production_replacement_request r
      JOIN public.production_batch_operation o ON o.id = r.batch_operation_id
      JOIN public.production_work_batch b ON b.id = o.work_batch_id WHERE r.id = NEW.replacement_request_id;
    PERFORM public.phase07_lock(q.work_order_id, NULL);
    SELECT e.kind, e.qty, e.work_batch_id, o.opc_operation_id INTO l FROM public.production_quantity_ledger e
      JOIN public.production_batch_operation o ON o.id = e.batch_operation_id WHERE e.id = NEW.ledger_entry_id;
    IF l.opc_operation_id <> q.opc_operation_id OR public.phase07_holder(l.work_batch_id) <> public.phase07_holder(q.work_batch_id) THEN
        PERFORM public.phase07_refuse('ck_production_replacement_request_scrap_place', 'INVALID', 'scrap of one operation of one batch');
    END IF;
    IF l.kind NOT IN ('SCRAP', 'REWORK_SCRAP', 'QC_SCRAP')
       OR EXISTS (SELECT 1 FROM public.production_quantity_ledger WHERE reverses_entry_id = NEW.ledger_entry_id)
       OR NEW.qty + (SELECT COALESCE(sum(s.qty), 0) FROM public.production_replacement_request_scrap s
                       JOIN public.production_replacement_request r ON r.id = s.replacement_request_id
                      WHERE s.ledger_entry_id = NEW.ledger_entry_id AND r.status IN ('REQUESTED', 'APPROVED')) > l.qty THEN
        PERFORM public.phase07_refuse('ck_production_replacement_request_scrap_left', 'REPLACEMENT_EXCEEDS_SCRAP', 'P07-INV-15');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_replacement_request_scrap_guard BEFORE INSERT ON public.production_replacement_request_scrap
    FOR EACH ROW EXECUTE FUNCTION phase07_replacement_scrap_guard();

-- ----------------------------------------------------------------------------- split, merge, returned goods
CREATE FUNCTION phase07_same_route(p_one uuid, p_two uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH ops AS (
        SELECT o.work_batch_id AS b, jsonb_agg(jsonb_build_array(o.opc_operation_id, o.state = 'SKIPPED', o.units_per_output,
                   o.uom_id, k.opc_operation_id, o.section_branch) ORDER BY o.opc_operation_id) AS sig
          FROM public.production_batch_operation o LEFT JOIN public.production_batch_operation k ON k.id = o.section_fork_id
         WHERE o.work_batch_id IN (p_one, p_two) GROUP BY 1),
    steps AS (
        SELECT e.work_batch_id AS b, jsonb_agg(jsonb_build_array(p.opc_operation_id, s.opc_operation_id)
                   ORDER BY p.opc_operation_id, s.opc_operation_id) AS sig
          FROM public.production_batch_route_edge e JOIN public.production_batch_operation p ON p.id = e.predecessor_id
          JOIN public.production_batch_operation s ON s.id = e.successor_id
         WHERE e.work_batch_id IN (p_one, p_two) GROUP BY 1)
    SELECT (SELECT count(DISTINCT sig) FROM ops) = 1
       AND (SELECT sig FROM steps WHERE b = p_one) IS NOT DISTINCT FROM (SELECT sig FROM steps WHERE b = p_two)
$fn$;

CREATE FUNCTION phase07_link_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
    s record;
    t record;
BEGIN
    st := public.phase07_lock(NEW.work_order_id, NULL);
    PERFORM 1 FROM public.production_work_batch WHERE id IN (NEW.source_batch_id, NEW.target_batch_id) ORDER BY id FOR UPDATE;
    PERFORM public.phase07_posting_check(NEW.transaction_id, NEW.work_order_id);
    SELECT * INTO s FROM public.production_work_batch WHERE id = NEW.source_batch_id;
    SELECT * INTO t FROM public.production_work_batch WHERE id = NEW.target_batch_id;
    IF NEW.kind = 'RETURNED_GOODS' THEN
        IF t.batch_kind <> 'RETURNED_GOODS' OR t.source_work_batch_id <> s.id OR NEW.qty <> t.initial_qty THEN
            PERFORM public.phase07_refuse('ck_production_batch_link_returned', 'INVALID', 'link and returned-goods batch differ');
        END IF;
        RETURN NEW;
    END IF;
    IF st = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_order_open', 'WORK_ORDER_CLOSED', 'REV-0918');
    END IF;
    IF s.batch_kind <> 'STANDARD' OR t.batch_kind <> 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_batch_kind', 'RETURN_BATCH_NOT_ALLOWED', 'returned goods stay whole');
    END IF;
    IF s.status IN ('MERGED', 'CANCELLED') OR t.status IN ('MERGED', 'CANCELLED') THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_live', 'STATE_NOT_ALLOWED', 'the batch was merged or cancelled');
    END IF;
    IF NEW.kind = 'SPLIT' THEN
        IF NEW.qty <> t.initial_qty THEN
            PERFORM public.phase07_refuse('ck_production_batch_link_split', 'INVALID', 'the new batch has the units of its split');
        END IF;
        IF NEW.line_split_request_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.production_line_split_request
             WHERE id = NEW.line_split_request_id AND work_order_id = NEW.work_order_id AND status = 'APPROVED') THEN
            PERFORM public.phase07_refuse('ck_production_batch_link_line_split_approved', 'PARALLEL_LINE_NEEDS_SPLIT_APPROVAL', 'P07-INV-07');
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.qty <> s.planned_qty
       OR NOT public.phase07_same_route(s.id, t.id)
       OR public.phase07_net_received(s.id) + public.phase07_net_received(t.id)
          + public.phase07_settled(s.id, NULL) + public.phase07_settled(t.id, NULL) > 0
       OR EXISTS (SELECT 1 FROM public.production_activity a JOIN public.production_batch_operation o ON o.id = a.batch_operation_id
                   WHERE o.work_batch_id IN (s.id, t.id) AND a.state = 'RUNNING')
       OR EXISTS (SELECT 1 FROM public.production_wip_balance w JOIN public.production_batch_operation o ON o.id = w.batch_operation_id
                   WHERE o.work_batch_id IN (s.id, t.id) AND w.qty > 0
                     AND (w.bucket IN ('REWORK', 'QC_UNDECIDED', 'QC_HELD')
                          OR o.id IN (SELECT public.phase07_from_final_gate(o.work_batch_id)))) THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_merge_free', 'MERGE_BATCH_NOT_FREE', 'discovery 7.3.1');
    END IF;
    -- withdrawn and replaced units go along
    UPDATE public.production_batch_operation o SET replaced_qty = o.replaced_qty + x.replaced_qty
      FROM public.production_batch_operation x
     WHERE o.work_batch_id = t.id AND x.work_batch_id = s.id AND x.opc_operation_id = o.opc_operation_id AND x.replaced_qty > 0;
    UPDATE public.production_batch_route_edge e
       SET withdrawn_qty = e.withdrawn_qty + x.withdrawn_qty,
           replaced_withdrawn_qty = e.replaced_withdrawn_qty + x.replaced_withdrawn_qty
      FROM public.production_batch_route_edge x, public.production_batch_operation ep, public.production_batch_operation es,
           public.production_batch_operation xp, public.production_batch_operation xs
     WHERE e.work_batch_id = t.id AND x.work_batch_id = s.id AND x.withdrawn_qty > 0
       AND ep.id = e.predecessor_id AND es.id = e.successor_id AND xp.id = x.predecessor_id AND xs.id = x.successor_id
       AND ep.opc_operation_id = xp.opc_operation_id AND es.opc_operation_id = xs.opc_operation_id;
    UPDATE public.production_batch_operation SET replaced_qty = 0, replacement_qty = 0
     WHERE work_batch_id = s.id AND (replaced_qty > 0 OR replacement_qty > 0);
    UPDATE public.production_batch_route_edge SET withdrawn_qty = 0, replaced_withdrawn_qty = 0
     WHERE work_batch_id = s.id AND withdrawn_qty > 0;
    PERFORM public.phase07_set_allowance(t.id);
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_batch_link_guard BEFORE INSERT ON public.production_batch_link
    FOR EACH ROW EXECUTE FUNCTION phase07_link_guard();

-- P07-INV-06: what goes out of one batch comes into the other
CREATE FUNCTION phase07_check_link(p public.production_batch_link) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (
        WITH part AS (SELECT e.kind, o.opc_operation_id AS opc, COALESCE(e.from_bucket, e.to_bucket) AS bucket, sum(e.qty) AS qty
                     FROM public.production_quantity_ledger e JOIN public.production_batch_operation o ON o.id = e.batch_operation_id
                    WHERE e.transaction_id = p.transaction_id
                      AND ((e.kind = p.kind || '_IN' AND e.work_batch_id = p.target_batch_id)
                           OR (e.kind = p.kind || '_OUT' AND e.work_batch_id IN (
                               SELECT source_batch_id FROM public.production_batch_link
                                WHERE transaction_id = p.transaction_id AND kind = p.kind AND target_batch_id = p.target_batch_id)))
                    GROUP BY 1, 2, 3)
        SELECT 1 FROM (SELECT * FROM part WHERE kind LIKE '%OUT') a
          FULL JOIN (SELECT * FROM part WHERE kind LIKE '%IN') z USING (opc, bucket)
         WHERE a.qty IS DISTINCT FROM z.qty) THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_conserved', 'INVALID', 'P07-INV-06');
    END IF;
    IF p.kind = 'MERGE' THEN
        RETURN;
    END IF;
    IF public.phase07_net_received(p.source_batch_id) + public.phase07_settled(p.source_batch_id, NULL) > 0
       OR NOT public.phase07_same_route(p.source_batch_id, p.target_batch_id) THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_split', 'SPLIT_UNITS_NOT_FREE', 'received goods, or another route');
    END IF;
    IF EXISTS (
        WITH moved AS (SELECT e.batch_operation_id AS op, sum(e.qty) AS qty FROM public.production_quantity_ledger e
                        WHERE e.transaction_id = p.transaction_id AND e.kind = 'SPLIT_OUT'
                          AND e.work_batch_id = p.source_batch_id GROUP BY 1)
        SELECT 1 FROM moved JOIN public.production_batch_operation o ON o.id = moved.op
         WHERE moved.qty <> p.qty::bigint * o.units_per_output
            OR o.id IN (SELECT public.phase07_from_final_gate(p.source_batch_id))
            OR EXISTS (SELECT 1 FROM public.production_batch_route_edge e
                        WHERE e.successor_id = o.id AND e.predecessor_id NOT IN (SELECT op FROM moved))) THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_split', 'SPLIT_POINT_NOT_UNIFORM', 'discovery 7.3.1');
    END IF;
END;
$fn$;

CREATE FUNCTION phase07_link_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.kind = 'RETURNED_GOODS' THEN
        RETURN NULL;
    END IF;
    IF NEW.kind = 'MERGE' AND NOT EXISTS (
        SELECT 1 FROM public.production_work_batch
         WHERE id = NEW.source_batch_id AND status = 'MERGED' AND merged_into_id = NEW.target_batch_id) THEN
        PERFORM public.phase07_refuse('ck_production_batch_link_merged', 'STATE_NOT_ALLOWED', 'the source of a merge is MERGED');
    END IF;
    PERFORM public.phase07_check_link(NEW);
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_batch_link_z_check AFTER INSERT ON public.production_batch_link
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_link_deferred();

-- --------------------------------------------------------------------------------------- line split request
CREATE FUNCTION phase07_line_split_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF (SELECT count(*) FROM public.production_line_split_request_share WHERE line_split_request_id = NEW.id) < 2
       OR NOT EXISTS (SELECT 1 FROM public.production_line_split_request_operation WHERE line_split_request_id = NEW.id)
       OR EXISTS (SELECT 1 FROM public.production_line_split_request_operation x
                    JOIN public.engineering_opc_operation p ON p.id = x.opc_operation_id
                    JOIN public.production_work_order o ON o.id = NEW.work_order_id
                   WHERE x.line_split_request_id = NEW.id AND p.opc_revision_id IS DISTINCT FROM o.opc_revision_id) THEN
        PERFORM public.phase07_refuse('ck_production_line_split_request_content', 'INVALID',
            'two lines or more, and operations of the pinned OPC');
    END IF;
    IF (SELECT sum(qty) FROM public.production_line_split_request_share WHERE line_split_request_id = NEW.id)
       > (SELECT quantity FROM public.production_work_order WHERE id = NEW.work_order_id) THEN
        PERFORM public.phase07_refuse('ck_production_line_split_request_quantity', 'BATCH_QTY_EXCEEDS_ORDER',
            'the shares together are not above the order');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_line_split_request_z_check
    AFTER INSERT OR UPDATE ON public.production_line_split_request
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_line_split_deferred();

-- ------------------------------------------------------------------------------------- finished goods
CREATE FUNCTION phase07_receipt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    released bigint;
    taken bigint;
BEGIN
    SELECT work_order_id INTO b FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    PERFORM public.phase07_lock(b.work_order_id, NEW.work_batch_id);
    IF TG_OP = 'UPDATE' THEN
        PERFORM public.phase07_posting_check(NEW.reversal_transaction_id, b.work_order_id);
        RETURN NEW;
    END IF;
    PERFORM public.phase07_posting_check(NEW.transaction_id, b.work_order_id);
    IF NEW.reversal_id IS NOT NULL THEN
        PERFORM public.phase07_refuse('ck_production_fg_receipt_new', 'INVALID', 'a receipt is booked before it is reversed');
    END IF;
    SELECT sum(d.qty) INTO released FROM public.production_qc_disposition_entry d
      JOIN public.production_qc_submission s ON s.id = d.qc_submission_id
     WHERE d.disposition_id = NEW.disposition_id AND s.id = NEW.qc_submission_id AND s.is_final_gate AND d.outcome = 'RELEASED'
       AND NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal v WHERE v.disposition_id = d.disposition_id);
    IF released IS NULL THEN
        PERFORM public.phase07_refuse('ck_production_fg_receipt_release', 'QC_RELEASE_UNKNOWN', 'no release in force at the final gate');
    END IF;
    taken := public.phase07_received_of(NEW.disposition_id) + public.phase07_settled(NEW.work_batch_id, NEW.disposition_id);
    IF taken + NEW.qty > released THEN
        PERFORM public.phase07_refuse('ck_production_fg_receipt_released', 'RECEIPT_EXCEEDS_RELEASED', 'P07-INV-16');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_fg_receipt_guard BEFORE INSERT OR UPDATE ON public.production_fg_receipt
    FOR EACH ROW EXECUTE FUNCTION phase07_receipt_guard();

CREATE FUNCTION phase07_receipt_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_check_batch(NEW.work_batch_id);
    PERFORM public.phase07_check_order(work_order_id) FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_fg_receipt_z_check AFTER INSERT OR UPDATE ON public.production_fg_receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_receipt_deferred();
"""

SHOP_FLOOR_SQL = r"""
-- ------------------------------------------------------------------------------------------ activities
CREATE FUNCTION phase07_activity_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    place record;
    st text;
BEGIN
    IF NEW.pause_reason_code_id IS NOT NULL AND (TG_OP = 'INSERT'
            OR NEW.pause_reason_code_id IS DISTINCT FROM OLD.pause_reason_code_id) AND NOT EXISTS (
        SELECT 1 FROM public.production_reason_code
         WHERE id = NEW.pause_reason_code_id AND kind = 'PAUSE' AND status <> 'PROPOSED') THEN
        PERFORM public.phase07_refuse('ck_production_activity_pause_reason', 'INVALID', 'an approved reason for a pause');
    END IF;
    IF NEW.state <> 'RUNNING' OR (TG_OP = 'UPDATE' AND OLD.state = 'RUNNING') THEN
        RETURN NEW;  -- only a start or a resume is judged; running work may always be paused and closed
    END IF;
    SELECT w.id, w.work_order_id, w.batch_kind, w.status, w.route_frozen INTO b
      FROM public.production_batch_operation o JOIN public.production_work_batch w ON w.id = o.work_batch_id
     WHERE o.id = NEW.batch_operation_id;
    st := public.phase07_lock(b.work_order_id, b.id);
    SELECT status, route_frozen INTO b.status, b.route_frozen FROM public.production_work_batch WHERE id = b.id;
    -- read behind the lock: the work is done on the line P07-INV-07 judges
    SELECT o.state AS op_state, o.line_id AS op_line, s.line_id AS station_line INTO place
      FROM public.production_batch_operation o LEFT JOIN public.production_station s ON s.id = NEW.station_id
     WHERE o.id = NEW.batch_operation_id;
    IF st = 'ON_HOLD' THEN
        PERFORM public.phase07_refuse('ck_production_activity_order_running', 'WORK_ORDER_ON_HOLD', 'no new start');
    ELSIF st = 'CLOSED' AND b.batch_kind = 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_activity_order_running', 'WORK_ORDER_CLOSED', 'REV-0918');
    ELSIF st NOT IN ('RELEASED', 'IN_PROGRESS', 'COMPLETED') AND b.batch_kind = 'STANDARD' THEN
        PERFORM public.phase07_refuse('ck_production_activity_order_running', 'STATE_NOT_ALLOWED', 'the order does not run');
    END IF;
    IF b.batch_kind = 'STANDARD' AND EXISTS (
        SELECT 1 FROM public.production_work_order w JOIN public.identity_serial s ON s.id = w.serial_id
         WHERE w.id = b.work_order_id AND s.status = 'CANCELLED') THEN
        PERFORM public.phase07_refuse('ck_production_activity_serial', 'SERIAL_CANCELLED', 'REV-1016');
    END IF;
    IF b.status IN ('MERGED', 'CANCELLED') OR place.op_state = 'SKIPPED' OR NOT b.route_frozen THEN
        PERFORM public.phase07_refuse('ck_production_activity_batch_live', 'STATE_NOT_ALLOWED', 'the batch or operation is not worked on');
    END IF;
    IF place.op_line IS NULL THEN
        PERFORM public.phase07_refuse('ck_production_activity_line', 'STATE_NOT_ALLOWED', 'the operation has no line yet');
    ELSIF place.station_line <> place.op_line THEN
        PERFORM public.phase07_refuse('ck_production_activity_line', 'INVALID', 'P07-INV-07, the station is on another line');
    END IF;
    IF NEW.rework_order_id IS NOT NULL THEN
        SELECT state INTO st FROM public.production_rework_order WHERE id = NEW.rework_order_id FOR UPDATE;
        IF st NOT IN ('OPEN', 'IN_PROGRESS') THEN
            PERFORM public.phase07_refuse('ck_production_activity_rework_open', 'STATE_NOT_ALLOWED', 'the rework is finished or cancelled');
        END IF;
        UPDATE public.production_rework_order SET work_started = true, state = 'IN_PROGRESS'
         WHERE id = NEW.rework_order_id AND NOT work_started;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_activity_guard BEFORE INSERT OR UPDATE ON public.production_activity
    FOR EACH ROW EXECUTE FUNCTION phase07_activity_guard();

CREATE FUNCTION phase07_activity_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.production_activity a JOIN public.production_activity_participant p ON p.activity_id = a.id
                WHERE a.id = NEW.id AND a.state <> 'RUNNING' AND p.to_at IS NULL) THEN
        PERFORM public.phase07_refuse('ck_production_activity_time_ended', 'INVALID', 'no person-time runs while the work stands');
    END IF;
    IF EXISTS (SELECT 1 FROM public.production_activity a JOIN public.production_activity_participant p ON p.activity_id = a.id
                WHERE a.id = NEW.id AND p.to_at > a.closed_at) THEN
        PERFORM public.phase07_refuse('ck_production_activity_time_inside', 'INVALID', 'no person-time after the end of the work');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_activity_z_time AFTER INSERT OR UPDATE ON public.production_activity
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_activity_deferred();

CREATE FUNCTION phase07_participant_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    a record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.to_at IS NOT NULL AND NEW.to_at IS DISTINCT FROM OLD.to_at THEN
            RAISE EXCEPTION 'ck_production_activity_participant_ended: an ended stretch of time does not change'
                USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN NEW;
    END IF;
    SELECT state, started_at INTO a FROM public.production_activity WHERE id = NEW.activity_id FOR SHARE;
    IF a.state <> 'RUNNING' OR NEW.from_at < a.started_at THEN
        PERFORM public.phase07_refuse('ck_production_activity_participant_running', 'STATE_NOT_ALLOWED', 'people join running work');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_activity_participant_guard BEFORE INSERT OR UPDATE ON public.production_activity_participant
    FOR EACH ROW EXECUTE FUNCTION phase07_participant_guard();

-- ---------------------------------------------------------------------------------------------- shifts
CREATE FUNCTION phase07_shift_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.resource_calendar_shift s JOIN public.resource_calendar_revision r ON r.id = s.calendar_revision_id
         WHERE s.id = NEW.shift_id AND r.id = NEW.calendar_revision_id AND r.status = 'APPROVED') THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_calendar', 'INVALID', 'a shift of the APPROVED calendar revision');
    END IF;
    -- DEC-118 (a), REV-1001, REV-1002: neither ahead nor afterwards
    IF NEW.business_date <> (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_today', 'SHIFT_NOT_TODAY', 'a shift is opened on its own day');
    END IF;
    IF NEW.replaced_supervisor_id IS NOT NULL THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_supervisor', 'STATE_NOT_ALLOWED', 'a new shift has replaced nobody');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_shift_instance_guard BEFORE INSERT ON public.production_shift_instance
    FOR EACH ROW EXECUTE FUNCTION phase07_shift_guard();

-- a shift opened by mistake: only while nothing hangs on it, by the person who opened it, on the same day
CREATE FUNCTION phase07_shift_withdraw_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.updated_by_id IS DISTINCT FROM NEW.supervisor_id
       OR NEW.replaced_supervisor_id IS NOT NULL
       OR NEW.business_date <> (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date
       OR EXISTS (SELECT 1 FROM public.production_shift_target_revision WHERE shift_instance_id = NEW.id)
       OR EXISTS (SELECT 1 FROM public.production_shift_presence WHERE shift_instance_id = NEW.id)
       OR EXISTS (SELECT 1 FROM public.production_shift_handover h
                    JOIN public.production_shift_instance s ON s.id = h.shift_instance_id
                   WHERE s.line_id = NEW.line_id AND h.decided_at >= NEW.created_at) THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_withdraw', 'STATE_NOT_ALLOWED',
            'only an unused shift is withdrawn, by its supervisor and on its own day');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_shift_instance_withdraw BEFORE UPDATE ON public.production_shift_instance
    FOR EACH ROW WHEN (OLD.status = 'OPEN' AND NEW.status = 'WITHDRAWN') EXECUTE FUNCTION phase07_shift_withdraw_guard();

-- The supervisor of a shift is absent and the handover of an earlier one waits for him (DEC-161 (a)): the
-- production manager names another one, never himself and never who handed over; the row keeps whom, who, when and why, and
-- nothing else changes with it. Who is a production manager or a supervisor of the line is a rule of the service.
CREATE FUNCTION phase07_supervisor_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    givers uuid[];
BEGIN
    IF NEW.supervisor_id = OLD.supervisor_id OR NEW.replaced_supervisor_id IS DISTINCT FROM OLD.supervisor_id
       OR NEW.supervisor_replaced_by_id IS DISTINCT FROM NEW.updated_by_id
       OR NEW.supervisor_replaced_at IS NOT DISTINCT FROM OLD.supervisor_replaced_at OR NEW.status <> OLD.status THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_supervisor', 'STATE_NOT_ALLOWED',
            'a supervisor is replaced by another person, with who, when and why, and with nothing else');
    END IF;
    SELECT array_agg(h.given_by_id) INTO givers
      FROM public.production_shift_handover h JOIN public.production_shift_instance s ON s.id = h.shift_instance_id
     WHERE h.status = 'SUBMITTED' AND s.line_id = NEW.line_id AND NEW.id = (
           SELECT n.id FROM public.production_shift_instance n
            WHERE n.line_id = s.line_id AND n.business_date > s.business_date AND n.status <> 'WITHDRAWN'
            ORDER BY n.planned_start_at LIMIT 1);
    IF givers IS NULL THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_supervisor', 'NO_HANDOVER_WAITS',
            'no handover waits for the supervisor of this shift');
    END IF;
    IF NEW.supervisor_id = ANY (givers) THEN
        PERFORM public.phase07_refuse('ck_production_shift_instance_supervisor', 'SUPERVISOR_HANDED_OVER',
            'who handed over does not take over');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_shift_instance_supervisor BEFORE UPDATE ON public.production_shift_instance
    FOR EACH ROW WHEN ((OLD.supervisor_id, OLD.replaced_supervisor_id, OLD.supervisor_replaced_by_id, OLD.supervisor_replaced_at,
                        OLD.supervisor_replace_reason)
        IS DISTINCT FROM (NEW.supervisor_id, NEW.replaced_supervisor_id, NEW.supervisor_replaced_by_id, NEW.supervisor_replaced_at,
                          NEW.supervisor_replace_reason)) EXECUTE FUNCTION phase07_supervisor_guard();

CREATE FUNCTION phase07_handover_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    shift uuid;
    h record;
    st text;
BEGIN
    shift := (to_jsonb(NEW) ->> TG_ARGV[0])::uuid;
    SELECT status INTO st FROM public.production_shift_instance WHERE id = shift;
    SELECT * INTO h FROM public.production_shift_handover WHERE shift_instance_id = shift;
    IF h.id IS NULL AND st = 'WITHDRAWN' THEN
        RETURN NULL;
    END IF;
    IF st IS DISTINCT FROM (CASE COALESCE(h.status, '') WHEN '' THEN 'OPEN' WHEN 'SUBMITTED' THEN 'HANDOVER_PENDING' ELSE 'CLOSED' END) THEN
        PERFORM public.phase07_refuse('ck_production_shift_handover_shift_state', 'STATE_NOT_ALLOWED',
            'the shift waits for its handover and closes with the decision on it');
    END IF;
    IF h.id IS NOT NULL AND h.line_count <> (SELECT count(*) FROM public.production_shift_handover_line WHERE handover_id = h.id) THEN
        PERFORM public.phase07_refuse('ck_production_shift_handover_line_count', 'INVALID', 'P07-INV-10, the snapshot is whole');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_shift_instance_z_handover AFTER INSERT OR UPDATE ON public.production_shift_instance
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_handover_deferred('id');
CREATE CONSTRAINT TRIGGER trg_production_shift_handover_z_shift AFTER INSERT OR UPDATE ON public.production_shift_handover
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_handover_deferred('shift_instance_id');

-- DEC-118 (a), REV-1001: the supervisor of the next working day decides, that is of the first shift opened on this line
-- for a later day; never on the day of the shift itself
CREATE FUNCTION phase07_handover_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    receiver uuid;
    replaced uuid;
BEGIN
    SELECT n.supervisor_id, n.replaced_supervisor_id INTO receiver, replaced
      FROM public.production_shift_instance s
      JOIN public.production_shift_instance n ON n.line_id = s.line_id
       AND n.business_date > s.business_date AND n.status <> 'WITHDRAWN'
     WHERE s.id = NEW.shift_instance_id AND s.business_date < (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date
     ORDER BY n.planned_start_at LIMIT 1;
    IF receiver IS NULL OR NEW.received_by_id IS DISTINCT FROM receiver THEN
        PERFORM public.phase07_refuse('ck_production_shift_handover_receiver', 'STATE_NOT_ALLOWED',
            'the supervisor of the next working day of the line accepts or disputes');
    END IF;
    IF replaced IS NOT NULL AND receiver = NEW.given_by_id THEN  -- handed over after the change
        PERFORM public.phase07_refuse('ck_production_shift_handover_receiver', 'SUPERVISOR_HANDED_OVER',
            'who took the place of an absent supervisor does not take over from himself');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_shift_handover_receiver BEFORE UPDATE ON public.production_shift_handover
    FOR EACH ROW WHEN (OLD.status = 'SUBMITTED' AND NEW.status <> 'SUBMITTED') EXECUTE FUNCTION phase07_handover_guard();

CREATE FUNCTION phase07_handover_line_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF (SELECT line_count FROM public.production_shift_handover WHERE id = NEW.handover_id)
       <> (SELECT count(*) FROM public.production_shift_handover_line WHERE handover_id = NEW.handover_id) THEN
        PERFORM public.phase07_refuse('ck_production_shift_handover_line_count', 'INVALID', 'P07-INV-10, no line is added later');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_shift_handover_line_z_count AFTER INSERT ON public.production_shift_handover_line
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_handover_line_deferred();

-- --------------------------------------------------------------------------------- handover between lines
-- An accepted count changes only by being sent back, and its first figures never (DEC-158). A new
-- count names one that was sent back, of the same order and the same two lines. At most the count itself goes back, and what
-- the counts sent back before left with the receiving line (REV-1216). How many sets that line has used, and so how many may
-- go back, is a rule of the service (handed.unused_sets).
CREATE FUNCTION phase07_transfer_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    old_count record;
    rest bigint;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.status <> 'SENT_BACK' OR (NEW.received_qty, NEW.received_by_id, NEW.decided_at, NEW.note)
           IS DISTINCT FROM (OLD.received_qty, OLD.received_by_id, OLD.decided_at, OLD.note) THEN
            PERFORM public.phase07_refuse('ck_production_batch_transfer_first_count', 'STATE_NOT_ALLOWED',
                'an accepted count is sent back, never changed');
        END IF;
        SELECT COALESCE(sum(t.received_qty - t.sent_back_qty), 0) INTO rest
          FROM public.production_batch_transfer t JOIN public.production_work_batch w ON w.id = t.work_batch_id
         WHERE t.status = 'SENT_BACK' AND (t.from_line_id, t.to_line_id) = (NEW.from_line_id, NEW.to_line_id)
           AND w.work_order_id = (SELECT work_order_id FROM public.production_work_batch WHERE id = NEW.work_batch_id);
        IF NEW.sent_back_qty > NEW.received_qty + rest THEN
            PERFORM public.phase07_refuse('ck_production_batch_transfer_sent_back', 'STATE_NOT_ALLOWED',
                'more than the receiving line still has of these counts');
        END IF;
        RETURN NEW;
    END IF;
    SELECT t.status, t.from_line_id, t.to_line_id, w.work_order_id INTO old_count
      FROM public.production_batch_transfer t JOIN public.production_work_batch w ON w.id = t.work_batch_id
     WHERE t.id = NEW.recount_of_id;
    IF old_count.status IS DISTINCT FROM 'SENT_BACK'
       OR (old_count.from_line_id, old_count.to_line_id) IS DISTINCT FROM (NEW.from_line_id, NEW.to_line_id)
       OR old_count.work_order_id IS DISTINCT FROM
          (SELECT work_order_id FROM public.production_work_batch WHERE id = NEW.work_batch_id) THEN
        PERFORM public.phase07_refuse('ck_production_batch_transfer_recount', 'STATE_NOT_ALLOWED',
            'a new count belongs to one that was sent back, of the same order and lines');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_batch_transfer_first_count BEFORE UPDATE ON public.production_batch_transfer
    FOR EACH ROW WHEN (OLD.status = 'ACCEPTED') EXECUTE FUNCTION phase07_transfer_guard();
CREATE TRIGGER trg_production_batch_transfer_recount BEFORE INSERT ON public.production_batch_transfer
    FOR EACH ROW WHEN (NEW.recount_of_id IS NOT NULL) EXECUTE FUNCTION phase07_transfer_guard();

-- ----------------------------------------------------------------------------------------------- stops
CREATE FUNCTION phase07_downtime_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    SELECT kind, status, needs_machine INTO r FROM public.production_reason_code WHERE id = NEW.reason_code_id FOR SHARE;
    IF r.kind <> 'LINE_STOP' OR r.status <> 'ACTIVE' THEN
        PERFORM public.phase07_refuse('ck_production_downtime_reason', 'INVALID', 'an ACTIVE reason for a stop');
    END IF;
    IF r.needs_machine AND NEW.machine_downtime_id IS NULL THEN
        PERFORM public.phase07_refuse('ck_production_downtime_machine', 'REQUIRED', 'P07-INV-12, this reason names the stop of the machine');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_downtime_guard BEFORE INSERT ON public.production_downtime
    FOR EACH ROW EXECUTE FUNCTION phase07_downtime_guard();
-- A stop recorded after its day (DEC-159) began and ended in the past and lies over no recorded stop
-- of its line; the stop of a machine it names ran in its own time (REV-1217), asked again when a stop that still ran gets its
-- end (REV-1941), unless that machine was released before it or its stop cancelled: then it gives no minutes and any end will do
-- (REV-2102). Judged at the commit, because one recorded with its end gets it in a second step. Every write of the services holds the lock
-- of the audit chain, so two of them see each other. Which day has ended, and who may do this, are rules of the service.
CREATE FUNCTION phase07_late_downtime() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d public.production_downtime;
BEGIN
    SELECT * INTO d FROM public.production_downtime WHERE id = NEW.id;
    IF greatest(d.started_at, d.ended_at) > clock_timestamp() THEN
        PERFORM public.phase07_refuse('ck_production_downtime_late_past', 'INVALID', 'a late stop lies in the past');
    END IF;
    IF TG_OP = 'INSERT' AND d.status IN ('OPEN', 'RESOLVED') AND EXISTS (
        SELECT 1 FROM public.production_downtime x
         WHERE x.line_id = d.line_id AND x.id <> d.id AND x.status IN ('OPEN', 'RESOLVED')
           AND tstzrange(x.started_at, x.ended_at) && tstzrange(d.started_at, d.ended_at)) THEN
        PERFORM public.phase07_refuse('ck_production_downtime_late_overlap', 'STOP_OVERLAPS',
            'a stop of this line is recorded for that time');
    END IF;
    IF d.status IN ('OPEN', 'RESOLVED') AND d.machine_downtime_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.maintenance_downtime x WHERE x.id = d.machine_downtime_id
           AND (x.start_at < COALESCE(d.ended_at, 'infinity') AND COALESCE(x.actual_recovery_at, 'infinity') > d.started_at
             OR TG_OP = 'UPDATE' AND (x.status = 'CANCELLED' OR x.actual_recovery_at <= d.started_at))) THEN
        PERFORM public.phase07_refuse('ck_production_downtime_late_machine', 'INVALID',
            'the machine did not stand at that time');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_downtime_late AFTER INSERT ON public.production_downtime
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.late_reason <> '') EXECUTE FUNCTION phase07_late_downtime();
CREATE CONSTRAINT TRIGGER trg_production_downtime_late_end AFTER UPDATE ON public.production_downtime
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.late_reason <> '' AND OLD.status = 'OPEN' AND NEW.status = 'RESOLVED')
    EXECUTE FUNCTION phase07_late_downtime();
-- A finished late stop that was entered wrongly is voided (DEC-164 (a)): who, when and why
-- come with it, and the first entry stays as it was. Who may is a rule of the service.
CREATE FUNCTION phase07_void_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF OLD.late_reason = '' OR NEW.voided_by_id IS DISTINCT FROM NEW.updated_by_id
       OR (NEW.ended_at, NEW.note) IS DISTINCT FROM (OLD.ended_at, OLD.note) THEN
        PERFORM public.phase07_refuse('ck_production_downtime_void', 'STATE_NOT_ALLOWED',
            'only a finished late stop is voided, with who, when and why, and nothing else changes');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_downtime_void BEFORE UPDATE ON public.production_downtime
    FOR EACH ROW WHEN (NEW.status = 'VOIDED') EXECUTE FUNCTION phase07_void_guard();

-- --------------------------------------------------------------------------------------------- offline
CREATE FUNCTION phase07_offline_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT status INTO st FROM public.production_terminal_device WHERE id = NEW.device_id FOR UPDATE;
    IF st = 'REVOKED' THEN
        PERFORM public.phase07_refuse('ck_production_offline_event_device', 'DEVICE_REVOKED', 'nothing of a revoked device is kept');
    END IF;
    -- max(): one step from the end of the index. EXISTS (... >= ...) gets a generic plan that reads the table (REV-0969)
    IF NEW.result = 'APPLIED' AND NEW.device_seq <= (
        SELECT max(device_seq) FROM public.production_offline_event WHERE device_id = NEW.device_id) THEN
        PERFORM public.phase07_refuse('ck_production_offline_event_order', 'OFFLINE_OUT_OF_ORDER', 'an older event is a conflict');
    END IF;
    IF NEW.result = 'APPLIED' AND EXISTS (
        SELECT 1 FROM public.production_offline_event e JOIN public.production_offline_conflict c ON c.offline_event_id = e.id
         WHERE e.activity_id = NEW.activity_id AND c.status = 'OPEN') THEN
        PERFORM public.phase07_refuse('ck_production_offline_event_waits', 'OFFLINE_EARLIER_CONFLICT', 'an earlier event waits');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_offline_event_guard BEFORE INSERT ON public.production_offline_event
    FOR EACH ROW EXECUTE FUNCTION phase07_offline_guard();

-- P07-INV-14: the posting an event or a decided conflict names was made with it, for it alone, and has the quantity
CREATE FUNCTION phase07_offline_posting(p_posting uuid, p_event uuid, p_qty int) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
    posted bigint;
BEGIN
    SELECT v.kind, v.activity_id, w.work_order_id INTO e FROM public.production_offline_event v
      JOIN public.production_activity a ON a.id = v.activity_id
      JOIN public.production_batch_operation o ON o.id = a.batch_operation_id
      JOIN public.production_work_batch w ON w.id = o.work_batch_id WHERE v.id = p_event;
    PERFORM public.phase07_posting_check(p_posting, e.work_order_id);
    SELECT sum(qty) INTO posted FROM public.production_quantity_ledger
     WHERE transaction_id = p_posting AND activity_id = e.activity_id
       AND kind IN (CASE e.kind WHEN 'OUTPUT' THEN 'OUTPUT' ELSE 'SCRAP' END,
                    CASE e.kind WHEN 'OUTPUT' THEN 'REWORK_RETURN' ELSE 'REWORK_SCRAP' END);
    IF posted IS NULL OR posted <> COALESCE(p_qty, posted)
       OR NOT (SELECT captured_offline FROM public.production_posting WHERE id = p_posting) THEN
        PERFORM public.phase07_refuse('ck_production_offline_posting_content', 'INVALID',
            'a posting captured offline, with the quantity of this activity');
    END IF;
    IF (SELECT count(*) FROM public.production_offline_event WHERE transaction_id = p_posting)
       + (SELECT count(*) FROM public.production_offline_conflict WHERE transaction_id = p_posting) <> 1 THEN
        PERFORM public.phase07_refuse('ck_production_offline_posting_once', 'INVALID', 'one posting belongs to one event');
    END IF;
END;
$fn$;

CREATE FUNCTION phase07_offline_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.result = 'APPLIED' THEN
        PERFORM public.phase07_offline_posting(NEW.transaction_id, NEW.id, NULL);
        RETURN NULL;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.production_offline_conflict WHERE offline_event_id = NEW.id) THEN
        PERFORM public.phase07_refuse('ck_production_offline_event_queued', 'INVALID', 'a conflict waits for a person');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_offline_event_z_queued AFTER INSERT ON public.production_offline_event
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.result = 'CONFLICT' OR NEW.transaction_id IS NOT NULL)
    EXECUTE FUNCTION phase07_offline_deferred();

CREATE FUNCTION phase07_offline_conflict_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
BEGIN
    SELECT kind, result, captured_by_id INTO e FROM public.production_offline_event WHERE id = NEW.offline_event_id;
    IF e.result IS DISTINCT FROM 'CONFLICT' THEN
        PERFORM public.phase07_refuse('ck_production_offline_conflict_event', 'INVALID', 'P07-INV-14, only a CONFLICT is decided');
    END IF;
    IF NEW.resolved_by_id = e.captured_by_id THEN
        PERFORM public.phase07_refuse('ck_production_offline_conflict_other', 'RESOLVER_IS_AUTHOR', 'another person decides');
    END IF;
    IF NEW.status = 'APPLIED' AND (NEW.transaction_id IS NOT NULL) <> (e.kind IN ('OUTPUT', 'SCRAP')) THEN
        PERFORM public.phase07_refuse('ck_production_offline_conflict_quantity', 'INVALID',
            'applied output or scrap has its posting, nothing else has one');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_offline_conflict_guard BEFORE INSERT OR UPDATE ON public.production_offline_conflict
    FOR EACH ROW EXECUTE FUNCTION phase07_offline_conflict_guard();

CREATE FUNCTION phase07_offline_conflict_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_offline_posting(NEW.transaction_id, NEW.offline_event_id, NEW.applied_qty);
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_offline_conflict_z_posted AFTER UPDATE ON public.production_offline_conflict
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.transaction_id IS NOT NULL AND OLD.transaction_id IS NULL)
    EXECUTE FUNCTION phase07_offline_conflict_deferred();

-- ----------------------------------------------------------------------------------------- maintenance
CREATE FUNCTION phase07_maintenance_order_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.machine_downtime_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.maintenance_downtime
        WHERE id = NEW.machine_downtime_id AND machine_id = NEW.machine_id AND status <> 'CANCELLED') THEN
        PERFORM public.phase07_refuse('ck_maintenance_order_downtime_machine', 'INVALID', 'no such stop of this machine');
    END IF;
    IF EXISTS (SELECT 1 FROM public.maintenance_machine WHERE id = NEW.machine_id AND status = 'RETIRED') THEN
        PERFORM public.phase07_refuse('ck_maintenance_order_machine_in_use', 'STATE_NOT_ALLOWED', 'the machine is retired');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_maintenance_order_guard BEFORE INSERT ON public.maintenance_order
    FOR EACH ROW EXECUTE FUNCTION phase07_maintenance_order_guard();

CREATE FUNCTION phase07_calibration_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.calibrated_on > (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date THEN
        PERFORM public.phase07_refuse('ck_maintenance_calibration_record_not_ahead', 'INVALID', 'the day is still to come');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_maintenance_calibration_record_guard BEFORE INSERT ON public.maintenance_calibration_record
    FOR EACH ROW EXECUTE FUNCTION phase07_calibration_guard();

-- N7-13b: a certificate that came later is a new document of its calibration, brought by the person who attaches it. One
-- that waits for the virus scan or passed it is not replaced. The instrument is locked: the record itself is append-only
CREATE FUNCTION phase07_certificate_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    SELECT id, instrument_id, certificate_document_revision_id INTO r
      FROM public.maintenance_calibration_record WHERE id = NEW.calibration_record_id;
    PERFORM 1 FROM public.maintenance_instrument WHERE id = r.instrument_id FOR UPDATE;
    IF r.certificate_document_revision_id IS NOT NULL OR EXISTS (
        SELECT 1 FROM public.maintenance_calibration_certificate c
          JOIN public.platform_document_revision v ON v.id = c.document_revision_id
         WHERE c.calibration_record_id = r.id AND v.scan_status <> 'REJECTED') THEN
        PERFORM public.phase07_refuse('ck_maintenance_calibration_certificate_once', 'STATE_NOT_ALLOWED',
            'the calibration has its certificate');
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.platform_document_revision v JOIN public.platform_document d ON d.id = v.document_id
         WHERE v.id = NEW.document_revision_id AND v.revision_no = 1 AND v.uploaded_by_id = NEW.attached_by_id
           AND d.owner_entity_type = 'maintenance_calibration' AND d.owner_entity_id = r.id::text) THEN
        PERFORM public.phase07_refuse('ck_maintenance_calibration_certificate_own', 'INVALID',
            'only a new document of this calibration');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_maintenance_calibration_certificate_guard BEFORE INSERT ON public.maintenance_calibration_certificate
    FOR EACH ROW EXECUTE FUNCTION phase07_certificate_guard();

-- the key names the row its command added
CREATE FUNCTION phase07_maintenance_posting_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT (CASE NEW.command
        WHEN 'OPEN_ORDER' THEN EXISTS (SELECT 1 FROM public.maintenance_order WHERE id = NEW.record_id)
        WHEN 'ADD_SPARE_PART_NEED' THEN EXISTS (SELECT 1 FROM public.maintenance_spare_part_need WHERE id = NEW.record_id)
        WHEN 'REGISTER_INSTRUMENT' THEN EXISTS (SELECT 1 FROM public.maintenance_instrument WHERE id = NEW.record_id)
        WHEN 'RECORD_CALIBRATION' THEN EXISTS (SELECT 1 FROM public.maintenance_calibration_record WHERE id = NEW.record_id)
        WHEN 'ATTACH_CERTIFICATE' THEN EXISTS (SELECT 1 FROM public.maintenance_calibration_certificate WHERE id = NEW.record_id)
        ELSE true END) THEN  -- an unknown command is refused by its CHECK
        PERFORM public.phase07_refuse('ck_maintenance_posting_row', 'INVALID', 'the record of the command does not exist');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_maintenance_posting_guard BEFORE INSERT ON public.maintenance_posting
    FOR EACH ROW EXECUTE FUNCTION phase07_maintenance_posting_guard();
"""


# the account of the hall screen (DEC-121 as an exception to DEC-052): a device, not a person
DISPLAY_SQL = r"""
CREATE FUNCTION phase07_display_fixed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM public.phase07_refuse('ck_user_display_fixed', 'INVALID', 'a screen never becomes a person, nor a person a screen');
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_user_display_fixed BEFORE UPDATE ON public.platform_user
    FOR EACH ROW WHEN ((OLD.account_kind = 'DISPLAY') <> (NEW.account_kind = 'DISPLAY'))
    EXECUTE FUNCTION phase07_display_fixed();

CREATE FUNCTION phase07_display_role() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF (SELECT account_kind = 'DISPLAY' FROM public.platform_user WHERE id = NEW.user_id)
       <> (SELECT code = 'hall_display' FROM public.platform_role WHERE id = NEW.role_id) THEN
        PERFORM public.phase07_refuse('ck_role_assignment_display', 'INVALID',
            'the hall screen holds the role hall_display only, and nobody else holds it');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_role_assignment_display BEFORE INSERT OR UPDATE ON public.platform_role_assignment
    FOR EACH ROW EXECUTE FUNCTION phase07_display_role();

CREATE FUNCTION phase07_display_grant() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.permission_action <> 'production.public_board.read'
       AND (SELECT code = 'hall_display' FROM public.platform_role WHERE id = NEW.role_id) THEN
        PERFORM public.phase07_refuse('ck_role_permission_display', 'INVALID', 'the hall screen reads its board and nothing else');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_role_permission_display BEFORE INSERT OR UPDATE ON public.platform_role_permission
    FOR EACH ROW EXECUTE FUNCTION phase07_display_grant();

-- TG_ARGV: the column that names a person, the name of the rule
CREATE FUNCTION phase07_no_display() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.platform_user
                WHERE id = (to_jsonb(NEW) ->> TG_ARGV[0])::uuid AND account_kind = 'DISPLAY') THEN
        PERFORM public.phase07_refuse(TG_ARGV[1], 'INVALID', 'the account of the hall screen is not a person');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_position_assignment_no_display BEFORE INSERT OR UPDATE ON public.platform_position_assignment
    FOR EACH ROW EXECUTE FUNCTION phase07_no_display('user_id', 'ck_position_assignment_person');
CREATE TRIGGER trg_workforce_member_no_display BEFORE INSERT OR UPDATE ON public.workforce_member
    FOR EACH ROW EXECUTE FUNCTION phase07_no_display('user_id', 'ck_workforce_member_person');
CREATE TRIGGER trg_work_task_no_display BEFORE INSERT OR UPDATE ON public.platform_work_task
    FOR EACH ROW EXECUTE FUNCTION phase07_no_display('assignee_user_id', 'ck_work_task_person');
"""


# material on the floor (part B, DEC-122): one receipt per ISSUE entry of the warehouse, nothing counted twice ---------------
MATERIAL_SQL = r"""
-- the batch itself or one it came from by a split or a merge was named for the delivery
CREATE FUNCTION phase07_material_named(p_receipt uuid, p_batch uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE line(id) AS (
        SELECT p_batch
        UNION
        SELECT k.source_batch_id FROM line l JOIN public.production_batch_link k
            ON k.target_batch_id = l.id AND k.kind IN ('SPLIT', 'MERGE'))
    SELECT EXISTS (SELECT 1 FROM line l JOIN public.production_material_receipt_batch b ON b.work_batch_id = l.id
                    WHERE b.material_receipt_id = p_receipt)
$fn$;

-- used and wasted of one delivery, what was taken back left out
CREATE FUNCTION phase07_material_used(p_receipt uuid) RETURNS numeric
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT COALESCE(sum(CASE WHEN reverses_id IS NULL THEN qty ELSE -qty END), 0)
      FROM public.production_material_consumption WHERE material_receipt_id = p_receipt
$fn$;

-- Every ISSUE entry of a serial (of one lot, or of all its lots) and what became of it. The warehouse books a RETURN on the
-- lot, not on a delivery, so a RETURN that answers no request of Production is explained here:
--   first by what was issued before it and is not on the floor as counted (the rest of a short count, and a delivery that
--   nobody counted yet): it never was usable, so it is not taken away a second time. Of several the one with exactly this
--   quantity, then a short count before an uncounted delivery, then the larger one;
--   what is left over came from the floor (``lot_back``) and reduces what is usable of the lot.
-- waits: nobody counted it (no receipt yet, or PENDING); its usable is 0 until then. gone: how much of what is not on the
-- floor the warehouse took back. asked: OPEN requests. answered: POSTED ones whose RETURN is not reversed.
CREATE FUNCTION phase07_material_pool(p_serial uuid, p_lot uuid)
RETURNS TABLE (entry_id uuid, lot_id uuid, receipt_id uuid, waits boolean, issued numeric, usable numeric, used numeric,
               asked numeric, answered numeric, gone numeric, lot_back numeric)
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
#variable_conflict use_column
DECLARE
    v_lot uuid;
    v_back record;
    v_i integer;
    v_rest numeric;
    v_take numeric;
    v_floor numeric;
    v_entry uuid[];
    v_receipt uuid[];
    v_at timestamptz[];
    v_waits boolean[];
    v_issued numeric[];
    v_usable numeric[];
    v_missing numeric[];
BEGIN
    FOR v_lot IN SELECT DISTINCT e.lot_id FROM public.warehouse_stock_ledger e
                  WHERE e.kind = 'ISSUE' AND e.serial_id = p_serial AND (p_lot IS NULL OR e.lot_id = p_lot) LOOP
        SELECT array_agg(x.id ORDER BY x.occurred_at, x.id), array_agg(x.receipt ORDER BY x.occurred_at, x.id),
               array_agg(x.occurred_at ORDER BY x.occurred_at, x.id), array_agg(x.waits ORDER BY x.occurred_at, x.id),
               array_agg(x.qty ORDER BY x.occurred_at, x.id), array_agg(x.usable ORDER BY x.occurred_at, x.id),
               array_agg(x.qty - x.usable ORDER BY x.occurred_at, x.id)
          INTO v_entry, v_receipt, v_at, v_waits, v_issued, v_usable, v_missing
          FROM (SELECT e.id, m.id AS receipt, e.occurred_at, e.qty, m.accepted_qty IS NULL AS waits,
                       CASE WHEN m.accepted_qty IS NULL THEN 0 ELSE least(m.accepted_qty, e.qty) END AS usable
                  FROM public.warehouse_stock_ledger e
                  LEFT JOIN public.production_material_receipt m ON m.stock_ledger_entry_id = e.id
                 WHERE e.kind = 'ISSUE' AND e.serial_id = p_serial AND e.lot_id = v_lot) x;
        v_floor := 0;
        FOR v_back IN
            SELECT e.qty, e.occurred_at FROM public.warehouse_stock_ledger e
              JOIN public.warehouse_material_lot l ON l.id = e.lot_id
             WHERE e.kind = 'RETURN' AND e.serial_id = p_serial
               AND (l.parent_lot_id = v_lot OR l.id = v_lot AND l.parent_lot_id IS NULL)
               AND NOT EXISTS (SELECT 1 FROM public.warehouse_stock_ledger x WHERE x.reverses_entry_id = e.id)
               AND NOT EXISTS (SELECT 1 FROM public.production_material_return_request q WHERE q.posted_entry_id = e.id)
             ORDER BY e.occurred_at, e.id LOOP
            v_rest := v_back.qty;
            FOR v_i IN SELECT k FROM generate_subscripts(v_missing, 1) AS k
                        WHERE v_missing[k] > 0 AND v_at[k] <= v_back.occurred_at
                        ORDER BY v_missing[k] = v_back.qty DESC, v_waits[k], v_missing[k] DESC, k LOOP
                v_take := least(v_rest, v_missing[v_i]);
                v_missing[v_i] := v_missing[v_i] - v_take;
                v_rest := v_rest - v_take;
                EXIT WHEN v_rest = 0;
            END LOOP;
            v_floor := v_floor + v_rest;
        END LOOP;
        RETURN QUERY
            SELECT v_entry[k], v_lot, v_receipt[k], v_waits[k], v_issued[k], v_usable[k],
                   public.phase07_material_used(v_receipt[k]),
                   (SELECT COALESCE(sum(q.qty), 0) FROM public.production_material_return_request q
                     WHERE q.material_receipt_id = v_receipt[k] AND q.status = 'OPEN'),
                   (SELECT COALESCE(sum(q.qty), 0) FROM public.production_material_return_request q
                     WHERE q.material_receipt_id = v_receipt[k] AND q.status = 'POSTED' AND NOT EXISTS (
                           SELECT 1 FROM public.warehouse_stock_ledger x WHERE x.reverses_entry_id = q.posted_entry_id)),
                   v_issued[k] - v_usable[k] - v_missing[k], v_floor
              FROM generate_subscripts(v_entry, 1) AS k;
    END LOOP;
END;
$fn$;

-- What is still free of a counted delivery, NULL before its count: the smaller of its own balance (usable - used - asked back -
-- gone back on a request) and that of its lot and serial, which also carries what the warehouse took from the floor unasked.
CREATE FUNCTION phase07_material_left(p_receipt uuid) RETURNS numeric
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT least(x.own, x.lot) FROM (
        SELECT p.receipt_id, p.waits, p.usable - p.used - p.asked - p.answered AS own,
               sum(p.usable - p.used - p.asked - p.answered) OVER () - p.lot_back AS lot
          FROM public.production_material_receipt m
          JOIN public.warehouse_stock_ledger e ON e.id = m.stock_ledger_entry_id
         CROSS JOIN LATERAL public.phase07_material_pool(m.serial_id, e.lot_id) p
         WHERE m.id = p_receipt) x
     WHERE x.receipt_id = p_receipt AND NOT x.waits
$fn$;

-- Is there something to count? Not once it was counted, not when the warehouse took it back whole before, not when its order
-- is closed. A delivery that went back may still be counted (with 0).
CREATE FUNCTION phase07_material_count_status(p_receipt uuid) RETURNS text
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN m.state <> 'PENDING' THEN 'COUNTED'
                WHEN (SELECT o.status FROM public.production_work_order o
                       WHERE o.serial_id = m.serial_id AND o.status <> 'CANCELLED') = 'CLOSED' THEN 'ORDER_CLOSED'
                WHEN (SELECT p.gone >= p.issued FROM public.phase07_material_pool(m.serial_id, e.lot_id) p
                       WHERE p.receipt_id = m.id) THEN 'WENT_BACK'
                ELSE 'WAITS' END
      FROM public.production_material_receipt m JOIN public.warehouse_stock_ledger e ON e.id = m.stock_ledger_entry_id
     WHERE m.id = p_receipt
$fn$;

CREATE FUNCTION phase07_material_receipt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    e record;
    c record;
BEGIN
    SELECT kind, serial_id, qty, recorded_by_id INTO e FROM public.warehouse_stock_ledger WHERE id = NEW.stock_ledger_entry_id;
    IF TG_OP = 'INSERT' THEN
        IF e.kind <> 'ISSUE' OR e.serial_id IS DISTINCT FROM NEW.serial_id THEN
            PERFORM public.phase07_refuse('ck_production_material_receipt_issue', 'INVALID',
                'P07-INV-11, one ISSUE entry of the warehouse for this serial');
        END IF;
        RETURN NEW;
    END IF;
    IF (NEW.stock_ledger_entry_id, NEW.serial_id) IS DISTINCT FROM (OLD.stock_ledger_entry_id, OLD.serial_id) THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_issue', 'STATE_NOT_ALLOWED',
            'the delivery of a receipt never changes');
    END IF;
    IF OLD.state = 'PENDING' AND NEW.state <> 'PENDING' THEN
        IF NEW.accepted_by_id = e.recorded_by_id THEN
            PERFORM public.phase07_refuse('ck_production_material_receipt_other', 'RECEIVER_IS_SENDER',
                'who issued the material does not count it');
        END IF;
    ELSIF OLD.state <> 'PENDING' AND (NEW.state, NEW.accepted_qty, NEW.difference_note)
          IS DISTINCT FROM (OLD.state, OLD.accepted_qty, OLD.difference_note) THEN
        -- a count changes only to what its newest correction says, from what that correction saw
        SELECT qty_before, qty_after INTO c FROM public.production_material_count_correction
         WHERE material_receipt_id = NEW.id ORDER BY correction_no DESC LIMIT 1;
        IF (OLD.accepted_qty, NEW.accepted_qty) IS DISTINCT FROM (c.qty_before, c.qty_after) THEN
            PERFORM public.phase07_refuse('ck_production_material_receipt_corrected', 'ISSUE_ALREADY_ACCEPTED',
                'a count changes only with its correction');
        END IF;
    END IF;
    IF NEW.state <> 'PENDING' AND (NEW.state = 'ACCEPTED') IS DISTINCT FROM (NEW.accepted_qty = e.qty) THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_difference', 'INVALID',
            'ACCEPTED is the issued quantity, every other count is DISPUTED');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_material_receipt_guard BEFORE INSERT OR UPDATE ON public.production_material_receipt
    FOR EACH ROW EXECUTE FUNCTION phase07_material_receipt_guard();

-- a lower count leaves at least what was used, asked back or gone back, of the delivery and of its lot
CREATE FUNCTION phase07_material_receipt_lowered() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF public.phase07_material_left(NEW.id) < 0 THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_lowered', 'CONSUMPTION_EXCEEDS_ACCEPTED',
            'less than what was used or sent back already');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_production_material_receipt_lowered AFTER UPDATE ON public.production_material_receipt
    FOR EACH ROW WHEN (NEW.accepted_qty < OLD.accepted_qty) EXECUTE FUNCTION phase07_material_receipt_lowered();

-- a correction starts from the count in force, is numbered without a gap, and is applied in its own transaction
CREATE FUNCTION phase07_material_correction_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    n integer;
BEGIN
    IF TG_WHEN = 'AFTER' THEN
        SELECT accepted_qty INTO r FROM public.production_material_receipt WHERE id = NEW.material_receipt_id;
        SELECT max(correction_no) INTO n FROM public.production_material_count_correction
         WHERE material_receipt_id = NEW.material_receipt_id;
        IF n = NEW.correction_no AND r.accepted_qty IS DISTINCT FROM NEW.qty_after THEN
            PERFORM public.phase07_refuse('ck_production_material_count_correction_applied', 'INVALID',
                'the delivery does not carry its newest count');
        END IF;
        RETURN NULL;
    END IF;
    SELECT m.serial_id, m.state, m.accepted_qty, e.recorded_by_id, o.id AS order_id INTO r
      FROM public.production_material_receipt m
      JOIN public.warehouse_stock_ledger e ON e.id = m.stock_ledger_entry_id
      LEFT JOIN public.production_work_order o ON o.serial_id = m.serial_id AND o.status <> 'CANCELLED'
     WHERE m.id = NEW.material_receipt_id;
    IF r.order_id IS NULL OR public.phase07_lock(r.order_id, NULL) = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_material_count_correction_open', 'WORK_ORDER_CLOSED', 'the order is closed');
    END IF;
    SELECT state, accepted_qty INTO r.state, r.accepted_qty FROM public.production_material_receipt
     WHERE id = NEW.material_receipt_id FOR UPDATE;
    SELECT COALESCE(max(correction_no), 0) INTO n FROM public.production_material_count_correction
     WHERE material_receipt_id = NEW.material_receipt_id;
    IF r.state = 'PENDING' THEN
        PERFORM public.phase07_refuse('ck_production_material_count_correction_counted', 'MATERIAL_NOT_ACCEPTED', 'count first');
    END IF;
    IF NEW.corrected_by_id = r.recorded_by_id THEN
        PERFORM public.phase07_refuse('ck_production_material_count_correction_other', 'RECEIVER_IS_SENDER',
            'who issued the material does not count it');
    END IF;
    IF NEW.qty_before IS DISTINCT FROM r.accepted_qty OR NEW.correction_no <> n + 1 THEN
        PERFORM public.phase07_refuse('ck_production_material_count_correction_before', 'INVALID',
            'a correction starts from the count in force');
    END IF;
    NEW.corrected_at := now();
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_material_count_correction_guard BEFORE INSERT ON public.production_material_count_correction
    FOR EACH ROW EXECUTE FUNCTION phase07_material_correction_guard();
CREATE CONSTRAINT TRIGGER trg_production_material_count_correction_z_check AFTER INSERT ON public.production_material_count_correction
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase07_material_correction_guard();

-- a counted delivery names at least one batch
CREATE FUNCTION phase07_material_receipt_deferred() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.production_material_receipt_batch WHERE material_receipt_id = NEW.id) THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_named', 'REQUIRED', 'the batches that use the material');
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_production_material_receipt_z_check AFTER UPDATE ON public.production_material_receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.state = 'PENDING' AND NEW.state <> 'PENDING')
    EXECUTE FUNCTION phase07_material_receipt_deferred();

CREATE FUNCTION phase07_material_batch_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    r record;
BEGIN
    SELECT serial_id, work_order_id, status INTO b FROM public.production_work_batch WHERE id = NEW.work_batch_id;
    IF public.phase07_lock(b.work_order_id, NULL) = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_batch_open', 'WORK_ORDER_CLOSED', 'the order is closed');
    END IF;
    SELECT serial_id, state INTO r FROM public.production_material_receipt WHERE id = NEW.material_receipt_id FOR SHARE;
    IF r.state = 'PENDING' THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_batch_counted', 'MATERIAL_NOT_ACCEPTED', 'count first');
    END IF;
    IF r.serial_id IS DISTINCT FROM b.serial_id OR b.status IN ('CANCELLED', 'MERGED') THEN
        PERFORM public.phase07_refuse('ck_production_material_receipt_batch_serial', 'INVALID', 'a live batch of the same serial');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_material_receipt_batch_guard BEFORE INSERT ON public.production_material_receipt_batch
    FOR EACH ROW EXECUTE FUNCTION phase07_material_batch_guard();

CREATE FUNCTION phase07_material_consumption_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    r record;
    o record;
BEGIN
    SELECT w.id, w.serial_id, w.work_order_id, w.status, p.state INTO b FROM public.production_batch_operation p
      JOIN public.production_work_batch w ON w.id = p.work_batch_id WHERE p.id = NEW.batch_operation_id;
    IF public.phase07_lock(b.work_order_id, NULL) = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_open', 'WORK_ORDER_CLOSED', 'the order is closed');
    END IF;
    PERFORM public.phase07_posting_check(NEW.transaction_id, b.work_order_id);
    SELECT m.serial_id, m.state, e.material_id INTO r FROM public.production_material_receipt m
      JOIN public.warehouse_stock_ledger e ON e.id = m.stock_ledger_entry_id WHERE m.id = NEW.material_receipt_id FOR UPDATE OF m;
    IF r.state = 'PENDING' THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_counted', 'MATERIAL_NOT_ACCEPTED', 'count first');
    END IF;
    NEW.recorded_at := now();
    IF NEW.reverses_id IS NOT NULL THEN
        SELECT * INTO o FROM public.production_material_consumption WHERE id = NEW.reverses_id;
        IF o.reverses_id IS NOT NULL OR (o.material_receipt_id, o.batch_operation_id, o.kind, o.qty, o.reason_code_id)
           IS DISTINCT FROM (NEW.material_receipt_id, NEW.batch_operation_id, NEW.kind, NEW.qty, NEW.reason_code_id) THEN
            PERFORM public.phase07_refuse('ck_production_material_consumption_mirror', 'ENTRY_NOT_REVERSIBLE',
                'the mirror of one entry that is no reversal itself');
        END IF;
        RETURN NEW;
    END IF;
    IF b.status IN ('CANCELLED', 'MERGED') OR b.state = 'SKIPPED' THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_live', 'STATE_NOT_ALLOWED', 'no work is done there');
    END IF;
    IF r.serial_id IS DISTINCT FROM b.serial_id OR NOT public.phase07_material_named(NEW.material_receipt_id, b.id) THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_batch', 'INVALID',
            'the delivery was not counted for this batch');
    END IF;
    PERFORM 1 FROM public.production_measured_material WHERE material_id = r.material_id AND status = 'ACTIVE' FOR SHARE;
    IF NOT FOUND THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_measured', 'MATERIAL_NOT_MEASURED',
            'DEC-122, the use of this item is calculated from the BOM');
    END IF;
    IF NEW.kind = 'WASTE' THEN
        PERFORM 1 FROM public.production_reason_code WHERE id = NEW.reason_code_id AND kind = 'MATERIAL_WASTE'
            AND status = 'ACTIVE' FOR SHARE;
        IF NOT FOUND THEN
            PERFORM public.phase07_refuse('ck_production_material_consumption_reason', 'REASON_CODE_NOT_ACTIVE',
                'an ACTIVE reason for material waste');
        END IF;
    END IF;
    IF NEW.qty > public.phase07_material_left(NEW.material_receipt_id) THEN
        PERFORM public.phase07_refuse('ck_production_material_consumption_left', 'CONSUMPTION_EXCEEDS_ACCEPTED',
            'P07-INV-11, used, wasted and returned never exceed what was counted');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_material_consumption_guard BEFORE INSERT ON public.production_material_consumption
    FOR EACH ROW EXECUTE FUNCTION phase07_material_consumption_guard();

CREATE FUNCTION phase07_material_return_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    o record;
    e record;
BEGIN
    SELECT m.serial_id, m.state, i.lot_id, l.lot_kind INTO r FROM public.production_material_receipt m
      JOIN public.warehouse_stock_ledger i ON i.id = m.stock_ledger_entry_id
      JOIN public.warehouse_material_lot l ON l.id = i.lot_id WHERE m.id = NEW.material_receipt_id;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.status = 'POSTED' AND OLD.status <> 'POSTED' THEN
            SELECT x.kind, x.serial_id, x.qty, x.lot_id, l.parent_lot_id INTO e FROM public.warehouse_stock_ledger x
              JOIN public.warehouse_material_lot l ON l.id = x.lot_id WHERE x.id = NEW.posted_entry_id;
            IF e.kind IS DISTINCT FROM 'RETURN' OR e.serial_id IS DISTINCT FROM r.serial_id OR e.qty <> NEW.qty
               OR COALESCE(e.parent_lot_id, e.lot_id) <> r.lot_id OR (e.parent_lot_id IS NOT NULL) <> NEW.as_remnant
               OR EXISTS (SELECT 1 FROM public.warehouse_stock_ledger x WHERE x.reverses_entry_id = NEW.posted_entry_id) THEN
                PERFORM public.phase07_refuse('ck_production_material_return_request_match', 'INVALID',
                    'the RETURN entry of the warehouse for this serial, lot, form and quantity');
            END IF;
        END IF;
        RETURN NEW;
    END IF;
    SELECT w.id, w.serial_id INTO o FROM public.production_posting p
      JOIN public.production_work_order w ON w.id = p.work_order_id WHERE p.id = NEW.transaction_id;
    IF o.serial_id IS DISTINCT FROM r.serial_id THEN
        PERFORM public.phase07_refuse('ck_production_material_return_request_order', 'INVALID', 'posting of another serial');
    END IF;
    IF public.phase07_lock(o.id, NULL) = 'CLOSED' THEN
        PERFORM public.phase07_refuse('ck_production_material_return_request_open', 'WORK_ORDER_CLOSED', 'the order is closed');
    END IF;
    PERFORM public.phase07_posting_check(NEW.transaction_id, o.id);
    PERFORM 1 FROM public.production_material_receipt WHERE id = NEW.material_receipt_id FOR UPDATE;
    IF r.state = 'PENDING' THEN
        PERFORM public.phase07_refuse('ck_production_material_return_request_counted', 'MATERIAL_NOT_ACCEPTED', 'count first');
    END IF;
    IF r.lot_kind = 'REMNANT' THEN
        PERFORM public.phase07_refuse('ck_production_material_return_request_remnant', 'STATE_NOT_ALLOWED',
            'the warehouse takes no return of a remnant');
    END IF;
    IF NEW.qty > public.phase07_material_left(NEW.material_receipt_id) THEN
        PERFORM public.phase07_refuse('ck_production_material_return_request_left', 'CONSUMPTION_EXCEEDS_ACCEPTED',
            'P07-INV-11, used, wasted and returned never exceed what was counted');
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_production_material_return_request_guard BEFORE INSERT OR UPDATE ON public.production_material_return_request
    FOR EACH ROW EXECUTE FUNCTION phase07_material_return_guard();
"""


# one person is counted once in one activity. The same person in two activities is only flagged (``overlap_flag``)
PERSON_TIME_FWD = """
ALTER TABLE public.production_activity_participant ADD CONSTRAINT ex_production_activity_participant_time
    EXCLUDE USING gist (activity_id WITH =, member_id WITH =, tstzrange(from_at, to_at, '[)') WITH &&);
"""
PERSON_TIME_REV = """
ALTER TABLE public.production_activity_participant DROP CONSTRAINT ex_production_activity_participant_time;
"""


def _reverse(sql: str) -> str:
    """Everything the block created, in reverse order (each name is written once, above)."""
    out = []
    for m in re.finditer(
        r"^CREATE FUNCTION (?P<fn>\w+)|^CREATE (?:CONSTRAINT )?TRIGGER (?P<trg>\w+)[^;]*? ON public\.(?P<table>\w+)",
        sql,
        re.MULTILINE,
    ):
        if m["fn"]:
            out.append(f"DROP FUNCTION {m['fn']};")
        else:
            out.append(f"DROP TRIGGER {m['trg']} ON public.{m['table']};")
    return "\n".join(reversed(out))


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """``fk_`` / ``uq_`` / ``ix_`` names for what Django named itself (as 0040 / 0047 / 0052)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE07_TABLES)])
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
        cur.execute(_p04.INDEXES_SQL, [list(PHASE07_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE07_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )
        cur.execute(_p04.INDEXES_SQL, [list(PHASE07_TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{_p04._q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{_p04._q(idxname)} RENAME TO {_p04._q(old)}")


def _serial_guard() -> tuple[str, str]:
    """(new, old) text of ``identity_serial_guard``: every rule of 0020 word for word, one more allowed step."""
    found = re.search(r"CREATE (FUNCTION identity_serial_guard\(\).*?\n\$fn\$;)", _p02.GUARDS_SQL, re.DOTALL)
    if found is None:
        raise RuntimeError("identity_serial_guard is not in 0020")
    old = "CREATE OR REPLACE " + found[1]
    step = "NOT (OLD.status = 'ALLOCATED' AND NEW.status = 'CANCELLED')"
    if old.count(step) != 1:
        raise RuntimeError("the lifecycle step of identity_serial_guard has changed")
    started = """NOT (OLD.status = 'ALLOCATED' AND NEW.status = 'IN_PRODUCTION' AND EXISTS (
            SELECT 1 FROM public.production_work_batch w
              JOIN public.production_batch_operation o ON o.work_batch_id = w.id
              JOIN public.production_activity a ON a.batch_operation_id = o.id
             WHERE w.serial_id = NEW.id))"""
    return old.replace(step, f"{step}\n        AND {started}"), old


SERIAL_FWD, SERIAL_REV = _serial_guard()


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0700_phase07_schema"),
    ]

    operations = [
        *(
            migrations.RunSQL(sql=sql, reverse_sql=_reverse(sql))
            for sql in (FIGURES_SQL, GUARDS_SQL, FLOWS_SQL, SHOP_FLOOR_SQL, MATERIAL_SQL, DISPLAY_SQL)
        ),
        migrations.RunSQL(sql=SERIAL_FWD, reverse_sql=SERIAL_REV),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunSQL(sql=COMPOSITE_FWD, reverse_sql=COMPOSITE_REV),
        migrations.RunSQL(sql=PERSON_TIME_FWD, reverse_sql=PERSON_TIME_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
