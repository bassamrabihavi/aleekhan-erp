"""PHASE_05 / 05.2 database guards (reversible). Design: docs/db/ERD.md section 10 "PHASE_05 guards".

Defence in depth under the 05.3 engine, same conventions as 0031 / 0040 (fixed ``search_path``, tables
qualified
with ``public.``, immutability / append-only -> SQLSTATE 23001 restrict_violation, invariant -> 23514
check_violation / 23P01 exclusion_violation, the rule name always in the message). Generic functions reused:
``platform_touch_row``, ``platform_bump_row``, ``platform_reject_mutation``,
``platform_reject_terminal_update``,
``platform_immutable_columns`` (0002 / 0008), ``phase03_state_guard``, ``phase03_frozen_content`` (0031) and
``phase04_child_of_draft`` (0040). ``btree_gist`` is installed by 0008 (trusted extension).

1. Row version / ``updated_at`` on every mutable PHASE_05 table; no DELETE of any history row (program,
  version,
   calendar, revision, roster entry, skill, absence, assignment, machine, downtime, scenario, transfer,
   estimate,
   run, schedule version, commitment, FastTrack request). Ledgers and plan rows are append-only (forecast
   consumption, constraint violations, operation instances, committed allocations); run allocations are
   append-only and may only be discarded while their run is still RUNNING / CANCEL_REQUESTED.
2. Lifecycles (``phase03_state_guard``, edges = STATE_TRANSITIONS section 8), terminal states immutable,
  decided
   content frozen; calendar content (shifts, breaks, week days, rotation, exceptions) and forecast lines
   change only
   while their revision / version is DRAFT; scenario scope, transfers and estimates only while the scenario is
   DRAFT; transfer members / machines only while the transfer is PROPOSED.
3. Overlaps (EXCLUDE, btree_gist; Gate a, INV-05-05): no resource slot holds two overlapping intervals in one
  run
   or in one schedule version; one APPROVED calendar revision per calendar and date; one APPROVED skill
   validity
   per member, class and date; no overlapping RECORDED absences of a member; one ACTIVE shift assignment per
   member.
4. Planning integrity: program child inside its parent; forecast line inside its program period, in the order
  unit
   of the product type (DEC-058), style of its product; consumption only on an APPROVED version, same product
   /
   style / customer / unit, Σ consumed <= forecast under a row lock (INV-05-01, DEC-089); skill = resource
   class
   SKILL, machine = MACHINE_CLASS; breaks inside their shift; rotation day within the cycle.
5. WHAT_IF never committed (INV-05-02/03): estimates only in WHAT_IF_UNVERIFIED scenarios; estimate-timed
   allocations only in WHAT_IF_UNVERIFIED runs; a schedule version only from an APPROVED, SUCCEEDED,
   committable run
   with the same input hash and only APPROVED calendar revisions (DEC-013); a run approval is never by the
   scenario
   creator; a CANCELLED / FAILED / plan-less run keeps no allocation (INV-05-06); a REPAIR scenario's base is
   the
   COMMITTED version.
6. Firm commit (DEC-085 (a), INV-05-07): plan rows and commitments are written only into an unsealed COMMITTED
   version (the apply transaction); FIRM only from a ``firm_commit_eligible`` run, with every operation
   instance of
   the serial timed by a PUBLISHED standard and a RELEASED package for the serial's style revision.
7. Resources: a machine used by a future allocation of the COMMITTED version cannot be RETIRED
   (``MACHINE_IN_COMMITTED_SCHEDULE``); an allocation of a MACHINE uses ``slot_no <= coalesce(slots_approved,
   1)`` (C-179) and the approved slots never drop below a slot of a future committed allocation (REV-0521); the
   machine row is read ``FOR SHARE`` so retire / slot change and allocation inserts serialise (REV-0522); a transfer is approved only with effects from a SUCCEEDED run of its
   scenario (DEC-091); a FastTrack request is approved only with a SUCCEEDED impact run (DEC-014).
8. Read model ``planning_demand_v`` (C-194): firm demand = CONFIRMED lines of RELEASED_TO_PLAN orders, no
  writes.
9. Every Django-generated FK / UNIQUE / index name of the PHASE_05 tables gets the ``fk_`` / ``uq_`` / ``ix_``
   convention (exactly reversible, same mechanism as 0031 / 0040).

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE05_TABLES = (
    "resource_line",
    "resource_line_product_type",
    "resource_calendar",
    "resource_calendar_revision",
    "resource_calendar_shift",
    "resource_calendar_break",
    "resource_calendar_week_day",
    "resource_calendar_rotation_day",
    "resource_calendar_exception",
    "workforce_member",
    "workforce_skill_validity",
    "workforce_planned_absence",
    "workforce_shift_assignment",
    "maintenance_machine",
    "maintenance_downtime",
    "planning_program",
    "planning_program_version",
    "planning_forecast_line",
    "planning_forecast_consumption",
    "planning_capacity_scenario",
    "planning_scenario_order_line",
    "planning_resource_transfer",
    "planning_resource_transfer_member",
    "planning_resource_transfer_machine",
    "planning_estimate",
    "planning_scenario_run",
    "planning_resource_allocation",
    "planning_constraint_violation",
    "planning_schedule_version",
    "planning_operation_instance",
    "planning_committed_allocation",
    "planning_commitment",
    "planning_fasttrack_request",
)
# children that change (incl. DELETE) only while their parent is DRAFT (phase04_child_of_draft)
DRAFT_CHILDREN = {
    "resource_calendar_shift": ("resource_calendar_revision", "calendar_revision_id"),
    "resource_calendar_break": ("resource_calendar_revision", "calendar_revision_id"),
    "resource_calendar_week_day": ("resource_calendar_revision", "calendar_revision_id"),
    "resource_calendar_rotation_day": ("resource_calendar_revision", "calendar_revision_id"),
    "resource_calendar_exception": ("resource_calendar_revision", "calendar_revision_id"),
    "planning_forecast_line": ("planning_program_version", "program_version_id"),
    "planning_scenario_order_line": ("planning_capacity_scenario", "scenario_id"),
    "planning_resource_transfer": ("planning_capacity_scenario", "scenario_id"),
    "planning_estimate": ("planning_capacity_scenario", "scenario_id"),
}
# children that change (incl. DELETE) only while their parent is in one of the open states
OPEN_CHILDREN = {
    "planning_resource_transfer_member": ("planning_resource_transfer", "transfer_id", "PROPOSED"),
    "planning_resource_transfer_machine": ("planning_resource_transfer", "transfer_id", "PROPOSED"),
}
APPEND_ONLY = (
    "planning_forecast_consumption",
    "planning_constraint_violation",
    "planning_operation_instance",
    "planning_committed_allocation",
)
# no created_at column -> platform_bump_row
BUMP = ("planning_scenario_run", "planning_schedule_version")
# link / output tables without row_version (no touch): link tables are guarded by their parent's state
NO_TOUCH = (
    "resource_line_product_type",
    "planning_scenario_order_line",
    "planning_resource_transfer_member",
    "planning_resource_transfer_machine",
    "planning_resource_allocation",
    *APPEND_ONLY,
)
TOUCH = tuple(t for t in PHASE05_TABLES if t not in NO_TOUCH and t not in BUMP)
NO_DELETE = (
    *(
        t
        for t in PHASE05_TABLES
        if t not in DRAFT_CHILDREN
        and t not in OPEN_CHILDREN
        and t not in APPEND_ONLY
        and t not in ("resource_line_product_type", "planning_resource_allocation")
    ),
    "planning_resource_transfer",
    "planning_estimate",
)
_REV_EDGES = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
_ACTIVE_EDGES = (">ACTIVE", "ACTIVE>INACTIVE", "INACTIVE>ACTIVE")
_COMMITMENT = ("ON_TRACK", "AT_RISK", "LATE")
TERMINAL = {
    "resource_calendar_revision": ("status", "REJECTED", "SUPERSEDED"),
    "workforce_skill_validity": ("status", "REJECTED", "REVOKED", "EXPIRED"),
    "workforce_planned_absence": ("status", "CANCELLED"),
    "workforce_shift_assignment": ("status", "ENDED"),
    "maintenance_machine": ("status", "RETIRED"),
    "maintenance_downtime": ("status", "RELEASED", "CANCELLED"),
    "planning_program_version": ("status", "REJECTED", "SUPERSEDED", "CLOSED"),
    "planning_capacity_scenario": ("status", "ARCHIVED"),
    "planning_resource_transfer": ("status", "APPROVED", "REJECTED", "REMOVED"),
    "planning_estimate": ("status", "APPROVED", "REJECTED"),
    "planning_scenario_run": ("state", "CANCELLED", "FAILED"),
    "planning_schedule_version": ("status", "SUPERSEDED"),
    "planning_commitment": ("status", "SUPERSEDED"),
    "planning_fasttrack_request": ("status", "REJECTED", "WITHDRAWN", "EXPIRED"),
}
IMMUTABLE = {
    "resource_line": ("id", "code", "created_by_id"),
    "resource_calendar": ("id", "code", "scope_kind", "created_by_id"),
    "resource_calendar_revision": ("id", "calendar_id", "revision_no", "parent_revision_id", "created_by_id"),
    "resource_calendar_shift": ("id", "calendar_revision_id", "created_by_id"),
    "resource_calendar_break": ("id", "calendar_revision_id", "shift_id", "created_by_id"),
    "resource_calendar_week_day": ("id", "calendar_revision_id", "created_by_id"),
    "resource_calendar_rotation_day": ("id", "calendar_revision_id", "created_by_id"),
    "resource_calendar_exception": ("id", "calendar_revision_id", "created_by_id"),
    "workforce_member": ("id", "created_by_id"),
    "workforce_skill_validity": (
        "id",
        "member_id",
        "resource_class_id",
        "skill_status",
        "valid_from",
        "proposed_by_id",
        "created_by_id",
    ),
    "workforce_planned_absence": ("id", "member_id", "kind", "start_at", "end_at", "created_by_id"),
    "workforce_shift_assignment": (
        "id",
        "member_id",
        "line_id",
        "calendar_id",
        "crew_code",
        "valid_from",
        "created_by_id",
    ),
    "maintenance_machine": ("id", "code", "resource_class_id", "created_by_id"),
    "maintenance_downtime": (
        "id",
        "machine_id",
        "kind",
        "reported_at",
        "start_at",
        "recorded_by_id",
        "created_by_id",
    ),
    "planning_program": (
        "id",
        "code",
        "kind",
        "parent_program_id",
        "period_start",
        "period_end",
        "created_by_id",
    ),
    "planning_program_version": ("id", "program_id", "version_no", "based_on_version_id", "created_by_id"),
    "planning_forecast_line": ("id", "program_version_id", "created_by_id"),
    "planning_capacity_scenario": (
        "id",
        "code",
        "kind",
        "base_schedule_version_id",
        "repair_trigger_kind",
        "repair_trigger_ref",
        "created_by_id",
    ),
    "planning_resource_transfer": ("id", "scenario_id", "proposed_by_id", "created_by_id"),
    "planning_estimate": (
        "id",
        "scenario_id",
        "opc_operation_id",
        "style_revision_id",
        "proposed_by_id",
        "created_by_id",
    ),
    "planning_scenario_run": (
        "id",
        "scenario_id",
        "scenario_kind",
        "idempotency_key",
        "time_limit_seconds",
        "input_hash",
        "input_snapshot",
        "rule_set_version",
        "rule_set_status",
        "calendar_revision_ids",
        "queued_at",
        "created_by_id",
    ),
    "planning_fasttrack_request": (
        "id",
        "serial_id",
        "order_line_id",
        "reason",
        "requested_by_id",
        "created_by_id",
    ),
}
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("resource_line", "status"): _ACTIVE_EDGES,
    ("resource_calendar_revision", "status"): _REV_EDGES,
    ("workforce_member", "status"): _ACTIVE_EDGES,
    ("workforce_skill_validity", "status"): (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "APPROVED>REVOKED",
        "APPROVED>EXPIRED",
    ),
    ("workforce_planned_absence", "status"): (">RECORDED", "RECORDED>CANCELLED"),
    ("workforce_shift_assignment", "status"): (">ACTIVE", "ACTIVE>ENDED"),
    ("maintenance_machine", "status"): (
        ">IN_SERVICE",
        "IN_SERVICE>DOWN",
        "DOWN>IN_SERVICE",
        "IN_SERVICE>RETIRED",
        "DOWN>RETIRED",
    ),
    ("maintenance_downtime", "status"): (">OPEN", "OPEN>RELEASED", "OPEN>CANCELLED"),
    ("planning_program_version", "status"): (*_REV_EDGES, "APPROVED>CLOSED"),
    ("planning_capacity_scenario", "status"): (">DRAFT", "DRAFT>ARCHIVED"),
    ("planning_resource_transfer", "status"): (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "PROPOSED>REMOVED",
    ),
    ("planning_estimate", "status"): (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED"),
    ("planning_scenario_run", "state"): (
        ">QUEUED",
        "QUEUED>RUNNING",
        "QUEUED>CANCELLED",
        "QUEUED>FAILED",
        "RUNNING>CANCEL_REQUESTED",
        "RUNNING>SUCCEEDED",
        "RUNNING>FAILED",
        "CANCEL_REQUESTED>CANCELLED",
        "CANCEL_REQUESTED>FAILED",
    ),
    ("planning_scenario_run", "approval_status"): (">NONE", "NONE>APPROVED", "NONE>REJECTED"),
    ("planning_scenario_run", "firm_commit_eligible"): (">false", "false>true"),
    ("planning_schedule_version", "status"): (">COMMITTED", "COMMITTED>SUPERSEDED"),
    ("planning_schedule_version", "sealed"): (">false", "false>true"),
    ("planning_commitment", "status"): (
        *(f">{s}" for s in _COMMITMENT),
        *(f"{a}>{b}" for a in _COMMITMENT for b in _COMMITMENT if a != b),
        *(f"{a}>SUPERSEDED" for a in _COMMITMENT),
    ),
    ("planning_fasttrack_request", "status"): (
        ">REQUESTED",
        "REQUESTED>APPROVED",
        "REQUESTED>REJECTED",
        "REQUESTED>WITHDRAWN",
        "APPROVED>EXPIRED",
    ),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
_DECISION = ("status", "decided_by_id", "decided_at", "decision_reason", *_VOL)
# table -> (state column or '-' = always frozen, comma list of open states, volatile columns)
FROZEN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "resource_calendar_revision": ("status", "DRAFT", ("submitted_by_id", "submitted_at", *_DECISION)),
    "planning_program_version": ("status", "DRAFT", ("submitted_by_id", "submitted_at", *_DECISION)),
    "workforce_skill_validity": ("status", "PROPOSED", (*_DECISION, "revoked_by_id", "revoked_at")),
    "planning_scenario_run": (
        "state",
        "QUEUED,RUNNING,CANCEL_REQUESTED",
        (
            "approval_status",
            "decided_by_id",
            "decided_at",
            "decision_reason",
            "applied_schedule_version_id",
            *_VOL,
        ),
    ),
    "planning_schedule_version": (
        "-",
        "",
        ("status", "sealed", "superseded_at", "updated_at", "row_version"),
    ),
    "planning_commitment": ("-", "", ("status", "updated_at", "row_version")),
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
    for t, (parent, fk) in DRAFT_CHILDREN.items():
        add(
            f"trg_{t}_e_draft_only",
            t,
            "BEFORE INSERT OR UPDATE OR DELETE",
            f"phase04_child_of_draft('{parent}', '{fk}')",
        )
    for t, (parent, fk, open_list) in OPEN_CHILDREN.items():
        add(
            f"trg_{t}_e_open_only",
            t,
            "BEFORE INSERT OR UPDATE OR DELETE",
            f"phase05_child_of_open('{parent}', '{fk}', '{open_list}')",
        )
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

# (constraint name, table, EXCLUDE body) - btree_gist (0008); half-open intervals [start, end)
EXCLUSIONS = (
    (
        "ex_resource_calendar_revision_approved",
        "resource_calendar_revision",
        "EXCLUDE USING gist (calendar_id WITH =, daterange(valid_from, valid_to, '[)') WITH &&) "
        "WHERE (status = 'APPROVED')",
    ),
    (
        "ex_workforce_skill_validity_approved",
        "workforce_skill_validity",
        "EXCLUDE USING gist (member_id WITH =, resource_class_id WITH =, daterange(valid_from, valid_to, '[)') WITH &&) "
        "WHERE (status = 'APPROVED')",
    ),
    (
        "ex_workforce_planned_absence_recorded",
        "workforce_planned_absence",
        "EXCLUDE USING gist (member_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&) WHERE (status = 'RECORDED')",
    ),
    (
        "ex_workforce_shift_assignment_active",
        "workforce_shift_assignment",
        "EXCLUDE USING gist (member_id WITH =, daterange(valid_from, valid_to, '[)') WITH &&) WHERE (status = 'ACTIVE')",
    ),
    (
        "ex_planning_resource_allocation_overlap",
        "planning_resource_allocation",
        "EXCLUDE USING gist (run_id WITH =, resource_kind WITH =, resource_id WITH =, slot_no WITH =, "
        "tstzrange(start_at, end_at, '[)') WITH &&)",
    ),
    (
        "ex_planning_committed_allocation_overlap",
        "planning_committed_allocation",
        "EXCLUDE USING gist (schedule_version_id WITH =, resource_kind WITH =, resource_id WITH =, slot_no WITH =, "
        "tstzrange(start_at, end_at, '[)') WITH &&)",
    ),
)
EXCLUSIONS_FWD = "\n".join(f"ALTER TABLE public.{t} ADD CONSTRAINT {n} {body};" for n, t, body in EXCLUSIONS)
EXCLUSIONS_REV = "\n".join(
    f"ALTER TABLE public.{t} DROP CONSTRAINT IF EXISTS {n};" for n, t, _b in reversed(EXCLUSIONS)
)

FUNCTIONS_SQL = r"""
-- TG_ARGV[0] = parent table, [1] = FK column of the child, [2] = comma list of open parent states: the child
-- changes (INSERT / UPDATE / DELETE) only while its parent is open; the parent row is share-locked.
CREATE FUNCTION phase05_child_of_open() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    pid uuid;
    st text;
BEGIN
    pid := (CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END ->> TG_ARGV[1])::uuid;
    EXECUTE format('SELECT status FROM public.%I WHERE id = $1 FOR SHARE', TG_ARGV[0]) INTO st USING pid;
    IF st IS NULL OR NOT (st = ANY (string_to_array(TG_ARGV[2], ','))) THEN
        RAISE EXCEPTION 'ck_%_open_only: % rows change only while the % is % (it is %)',
            TG_TABLE_NAME, TG_TABLE_NAME, TG_ARGV[0], TG_ARGV[2], coalesce(st, 'missing')
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ programs
-- (DEC-090)
CREATE FUNCTION phase05_program_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.parent_program_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.planning_program p
         WHERE p.id = NEW.parent_program_id
           AND p.period_start <= NEW.period_start AND NEW.period_end <= p.period_end) THEN
        RAISE EXCEPTION 'ck_planning_program_inside_parent: a child program lies inside its parent''s period'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_program_guard BEFORE INSERT ON public.planning_program
    FOR EACH ROW EXECUTE FUNCTION phase05_program_guard();

CREATE FUNCTION phase05_program_version_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.based_on_version_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.planning_program_version
         WHERE id = NEW.based_on_version_id AND program_id = NEW.program_id) THEN
        RAISE EXCEPTION 'ck_planning_program_version_base_same_program: a version is based on a version of the same program'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_program_version_guard BEFORE INSERT ON public.planning_program_version
    FOR EACH ROW EXECUTE FUNCTION phase05_program_version_guard();

CREATE FUNCTION phase05_forecast_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.planning_program_version v
          JOIN public.planning_program p ON p.id = v.program_id
         WHERE v.id = NEW.program_version_id
           AND p.period_start <= NEW.period_start AND NEW.period_end <= p.period_end) THEN
        RAISE EXCEPTION 'ck_planning_forecast_line_inside_program: the forecast period lies inside the program period'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.identity_product pr
          JOIN public.identity_product_class pt ON pt.id = pr.product_type_id
         WHERE pr.id = NEW.product_id AND pt.uom_code = NEW.uom_code) THEN
        RAISE EXCEPTION 'ck_planning_forecast_line_uom: the unit is the order unit of the product type (DEC-058)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.style_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.identity_style WHERE id = NEW.style_id AND product_id = NEW.product_id) THEN
        RAISE EXCEPTION 'ck_planning_forecast_line_style_of_product: the style belongs to the forecast product'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_forecast_line_guard BEFORE INSERT OR UPDATE ON public.planning_forecast_line
    FOR EACH ROW EXECUTE FUNCTION phase05_forecast_line_guard();

-- INV-05-01 / DEC-089 (a): once per order line and version (UNIQUE), on an APPROVED version, matching product
-- /
-- style / customer / unit, and never more than the forecast (the forecast line is locked: concurrent
-- consumers
-- of one line serialise; the sum is read after the lock)
CREATE FUNCTION phase05_forecast_consumption_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    fl record;
    ol record;
    used numeric;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.planning_program_version
                    WHERE id = NEW.program_version_id AND status = 'APPROVED' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_version_approved: a forecast is consumed only on an APPROVED program version'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO fl FROM public.planning_forecast_line WHERE id = NEW.forecast_line_id FOR UPDATE;
    IF fl.program_version_id IS DISTINCT FROM NEW.program_version_id THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_line_of_version: the forecast line belongs to the consumed version'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT l.uom_code, l.style_id, l.serial_id, st.product_id, o.customer_id INTO ol
      FROM public.commercial_customer_order_line l
      JOIN public.commercial_customer_order o ON o.id = l.order_id
      JOIN public.identity_style st ON st.id = l.style_id
     WHERE l.id = NEW.order_line_id;
    IF NEW.uom_code IS DISTINCT FROM fl.uom_code OR NEW.uom_code IS DISTINCT FROM ol.uom_code THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_same_unit: order line, forecast line and ledger use one unit (INV-05-12)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF ol.product_id IS DISTINCT FROM fl.product_id
       OR (fl.style_id IS NOT NULL AND fl.style_id IS DISTINCT FROM ol.style_id)
       OR (fl.customer_id IS NOT NULL AND fl.customer_id IS DISTINCT FROM ol.customer_id) THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_match: the order line matches the forecast product / style / customer (DEC-089)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.serial_id IS NOT NULL AND NEW.serial_id IS DISTINCT FROM ol.serial_id THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_serial: the serial is the order line''s serial'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(consumed_qty), 0) INTO used
      FROM public.planning_forecast_consumption WHERE forecast_line_id = NEW.forecast_line_id;
    IF used + NEW.consumed_qty > fl.quantity THEN
        RAISE EXCEPTION 'ck_planning_forecast_consumption_within_forecast: the consumed quantity never exceeds the forecast (INV-05-01)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_forecast_consumption_guard BEFORE INSERT ON public.planning_forecast_consumption
    FOR EACH ROW EXECUTE FUNCTION phase05_forecast_consumption_guard();

-- ------------------------------------------------------------------------------------------ calendars
-- (DEC-013)
CREATE FUNCTION phase05_calendar_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.parent_revision_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.resource_calendar_revision
             WHERE id = NEW.parent_revision_id AND calendar_id = NEW.calendar_id) THEN
            RAISE EXCEPTION 'ck_resource_calendar_revision_parent_same_calendar: the parent revision belongs to the same calendar'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'SUBMITTED' AND OLD.status = 'DRAFT' AND (
        NOT EXISTS (SELECT 1 FROM public.resource_calendar_shift WHERE calendar_revision_id = NEW.id)
        OR NOT EXISTS (SELECT 1 FROM public.resource_calendar_week_day WHERE calendar_revision_id = NEW.id
                        UNION ALL
                       SELECT 1 FROM public.resource_calendar_rotation_day WHERE calendar_revision_id =
                       NEW.id)) THEN
        RAISE EXCEPTION 'ck_resource_calendar_revision_has_content: a submitted revision has at least one shift and a week pattern or rotation'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.rotation_cycle_days IS DISTINCT FROM OLD.rotation_cycle_days AND EXISTS (
        SELECT 1 FROM public.resource_calendar_rotation_day
         WHERE calendar_revision_id = NEW.id AND (NEW.rotation_cycle_days IS NULL OR cycle_day >
         NEW.rotation_cycle_days)) THEN
        RAISE EXCEPTION 'ck_resource_calendar_rotation_day_in_cycle: rotation days lie inside the cycle'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_resource_calendar_revision_guard BEFORE INSERT OR UPDATE ON
public.resource_calendar_revision
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_revision_guard();

-- TG_ARGV[0] = nullable shift FK column: the referenced shift is a shift of the same revision
CREATE FUNCTION phase05_calendar_shift_ref_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    sid uuid := (to_jsonb(NEW) ->> TG_ARGV[0])::uuid;
BEGIN
    IF sid IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.resource_calendar_shift WHERE id = sid AND calendar_revision_id =
        NEW.calendar_revision_id) THEN
        RAISE EXCEPTION 'ck_%_shift_same_revision: the shift belongs to the same calendar revision',
        TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_resource_calendar_week_day_shift BEFORE INSERT OR UPDATE ON
public.resource_calendar_week_day
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_shift_ref_guard('shift_id');
CREATE TRIGGER trg_resource_calendar_rotation_day_shift BEFORE INSERT OR UPDATE ON
public.resource_calendar_rotation_day
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_shift_ref_guard('shift_id');
CREATE TRIGGER trg_resource_calendar_exception_shift BEFORE INSERT OR UPDATE ON
public.resource_calendar_exception
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_shift_ref_guard('shift_id');
CREATE TRIGGER trg_resource_calendar_break_shift BEFORE INSERT OR UPDATE ON public.resource_calendar_break
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_shift_ref_guard('shift_id');

-- a break lies inside its shift (minutes after the shift start, shifts crossing midnight included)
CREATE FUNCTION phase05_calendar_break_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
    len numeric;
    b_from numeric;
    b_to numeric;
BEGIN
    SELECT start_local, end_local INTO s FROM public.resource_calendar_shift WHERE id = NEW.shift_id;
    len := mod(extract(epoch FROM (s.end_local - s.start_local))::numeric + 86400, 86400);
    b_from := mod(extract(epoch FROM (NEW.start_local - s.start_local))::numeric + 86400, 86400);
    b_to := mod(extract(epoch FROM (NEW.end_local - s.start_local))::numeric + 86400, 86400);
    IF b_to = 0 THEN
        b_to := 86400;
    END IF;
    IF NOT (b_from < b_to AND b_to <= len) THEN
        RAISE EXCEPTION 'ck_resource_calendar_break_inside_shift: a break lies inside its shift'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_resource_calendar_break_inside BEFORE INSERT OR UPDATE ON public.resource_calendar_break
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_break_guard();

CREATE FUNCTION phase05_calendar_shift_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- a changed shift window must still contain its breaks (the break trigger checks new breaks)
    IF (NEW.start_local, NEW.end_local) IS DISTINCT FROM (OLD.start_local, OLD.end_local) AND EXISTS (
        SELECT 1 FROM public.resource_calendar_break WHERE shift_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_resource_calendar_break_inside_shift: remove or move the breaks before changing the shift window'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_resource_calendar_shift_guard BEFORE UPDATE ON public.resource_calendar_shift
    FOR EACH ROW EXECUTE FUNCTION phase05_calendar_shift_guard();

CREATE FUNCTION phase05_rotation_day_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.resource_calendar_revision
                    WHERE id = NEW.calendar_revision_id AND NEW.cycle_day <= rotation_cycle_days) THEN
        RAISE EXCEPTION 'ck_resource_calendar_rotation_day_in_cycle: rotation days lie inside the cycle of the revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_resource_calendar_rotation_day_guard BEFORE INSERT OR UPDATE ON
public.resource_calendar_rotation_day
    FOR EACH ROW EXECUTE FUNCTION phase05_rotation_day_guard();

-- ------------------------------------------------------------------------------------------ resource classes
-- TG_ARGV[0] = required PHASE_04 resource class kind
CREATE FUNCTION phase05_resource_class_kind() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.engineering_resource_class
                    WHERE id = NEW.resource_class_id AND kind = TG_ARGV[0]) THEN
        RAISE EXCEPTION 'ck_%_class_kind: the resource class is of kind %', TG_TABLE_NAME, TG_ARGV[0]
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_workforce_skill_validity_class BEFORE INSERT ON public.workforce_skill_validity
    FOR EACH ROW EXECUTE FUNCTION phase05_resource_class_kind('SKILL');
CREATE TRIGGER trg_maintenance_machine_class BEFORE INSERT ON public.maintenance_machine
    FOR EACH ROW EXECUTE FUNCTION phase05_resource_class_kind('MACHINE_CLASS');

-- ------------------------------------------------------------------------------------------ machines
-- (DEC-087)
CREATE FUNCTION phase05_machine_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'RETIRED' AND OLD.status <> 'RETIRED' AND EXISTS (
        SELECT 1 FROM public.planning_committed_allocation a
          JOIN public.planning_schedule_version v ON v.id = a.schedule_version_id
         WHERE v.status = 'COMMITTED' AND a.resource_kind = 'MACHINE' AND a.resource_id = NEW.id
           AND a.end_at > statement_timestamp()) THEN
        RAISE EXCEPTION 'ck_maintenance_machine_retire_unused: MACHINE_IN_COMMITTED_SCHEDULE - a machine used by the committed schedule in the future cannot be retired'
            USING ERRCODE = 'check_violation';
    END IF;
    -- C-179 (REV-0521): the approved slots never drop below a slot used in the future by the COMMITTED version
    IF coalesce(NEW.slots_approved, 1) < coalesce(OLD.slots_approved, 1) AND EXISTS (
        SELECT 1 FROM public.planning_committed_allocation a
          JOIN public.planning_schedule_version v ON v.id = a.schedule_version_id
         WHERE v.status = 'COMMITTED' AND a.resource_kind = 'MACHINE' AND a.resource_id = NEW.id
           AND a.slot_no > coalesce(NEW.slots_approved, 1) AND a.end_at > statement_timestamp()) THEN
        RAISE EXCEPTION 'ck_maintenance_machine_slots_cover_schedule: MACHINE_IN_COMMITTED_SCHEDULE - the approved slots cover every slot the committed schedule uses in the future'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_maintenance_machine_guard BEFORE UPDATE ON public.maintenance_machine
    FOR EACH ROW EXECUTE FUNCTION phase05_machine_guard();

-- ------------------------------------------------------------------------------------------ scenarios
CREATE FUNCTION phase05_scenario_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.base_schedule_version_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.planning_schedule_version
             WHERE id = NEW.base_schedule_version_id AND status = 'COMMITTED') THEN
            RAISE EXCEPTION 'ck_planning_capacity_scenario_base_committed: a repair starts from the COMMITTED schedule version'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'ARCHIVED' AND OLD.status <> 'ARCHIVED' AND EXISTS (
        SELECT 1 FROM public.planning_scenario_run
         WHERE scenario_id = NEW.id AND state IN ('QUEUED', 'RUNNING', 'CANCEL_REQUESTED')) THEN
        RAISE EXCEPTION 'ck_planning_capacity_scenario_archive_idle: RUN_ALREADY_ACTIVE - a scenario with an active run is not archived'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_capacity_scenario_guard BEFORE INSERT OR UPDATE ON
public.planning_capacity_scenario
    FOR EACH ROW EXECUTE FUNCTION phase05_scenario_guard();

CREATE FUNCTION phase05_estimate_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.planning_capacity_scenario
                    WHERE id = NEW.scenario_id AND kind = 'WHAT_IF_UNVERIFIED') THEN
        RAISE EXCEPTION 'ck_planning_estimate_unverified_scenario: SCENARIO_NOT_COMMITTABLE - planning estimates exist only in WHAT_IF_UNVERIFIED scenarios (INV-05-03)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_estimate_guard BEFORE INSERT ON public.planning_estimate
    FOR EACH ROW EXECUTE FUNCTION phase05_estimate_guard();

-- DEC-091 (a) / INV-05-09: an approved transfer carries effects computed by a SUCCEEDED run of its own
-- scenario
CREATE FUNCTION phase05_transfer_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.computed_by_run_id IS NOT NULL
       AND (TG_OP = 'INSERT' OR NEW.computed_by_run_id IS DISTINCT FROM OLD.computed_by_run_id OR NEW.status
       <> OLD.status)
       AND NOT EXISTS (SELECT 1 FROM public.planning_scenario_run
                        WHERE id = NEW.computed_by_run_id AND scenario_id = NEW.scenario_id AND state =
                        'SUCCEEDED') THEN
        RAISE EXCEPTION 'ck_planning_resource_transfer_run_of_scenario: TRANSFER_EFFECT_NOT_COMPUTED - effects come from a SUCCEEDED run of the same scenario'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_resource_transfer_guard BEFORE INSERT OR UPDATE ON
public.planning_resource_transfer
    FOR EACH ROW EXECUTE FUNCTION phase05_transfer_guard();

-- ------------------------------------------------------------------------------------------ runs
CREATE FUNCTION phase05_run_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM public.planning_capacity_scenario
                        WHERE id = NEW.scenario_id AND kind = NEW.scenario_kind AND status = 'DRAFT' FOR
                        SHARE) THEN
            RAISE EXCEPTION 'ck_planning_scenario_run_kind_copied: a run starts on a DRAFT scenario and copies its kind'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.job_run_id IS NOT NULL AND NEW.job_run_id IS DISTINCT FROM OLD.job_run_id THEN
        RAISE EXCEPTION 'immutable_column: planning_scenario_run.job_run_id is set once'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.applied_schedule_version_id IS NOT NULL
       AND NEW.applied_schedule_version_id IS DISTINCT FROM OLD.applied_schedule_version_id THEN
        RAISE EXCEPTION 'immutable_column: planning_scenario_run.applied_schedule_version_id is set once'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.applied_schedule_version_id IS NOT NULL AND OLD.applied_schedule_version_id IS NULL AND NOT EXISTS
    (
        SELECT 1 FROM public.planning_schedule_version
         WHERE id = NEW.applied_schedule_version_id AND source_run_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_planning_scenario_run_applied_own_version: the applied version is the schedule version made from this run'
            USING ERRCODE = 'check_violation';
    END IF;
    -- INV-05-13: the approver of a run is not the creator of its scenario
    IF NEW.approval_status <> 'NONE' AND OLD.approval_status = 'NONE' AND EXISTS (
        SELECT 1 FROM public.planning_capacity_scenario s
         WHERE s.id = NEW.scenario_id AND (s.created_by_id IS NULL OR s.created_by_id = NEW.decided_by_id))
         THEN
        RAISE EXCEPTION 'ck_planning_scenario_run_decided_by_other: SELF_APPROVAL_FORBIDDEN - the scenario creator does not decide its run'
            USING ERRCODE = 'check_violation';
    END IF;
    -- INV-05-06: a cancelled / failed run and a run without a plan keep no allocation
    IF NEW.state IS DISTINCT FROM OLD.state
       AND (NEW.state IN ('CANCELLED', 'FAILED')
            OR (NEW.state = 'SUCCEEDED' AND NEW.solver_status NOT IN ('OPTIMAL', 'FEASIBLE')))
       AND EXISTS (SELECT 1 FROM public.planning_resource_allocation WHERE run_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_planning_scenario_run_no_partial_plan: a cancelled, failed or plan-less run keeps no allocation (INV-05-06)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_scenario_run_guard BEFORE INSERT OR UPDATE ON public.planning_scenario_run
    FOR EACH ROW EXECUTE FUNCTION phase05_run_guard();

-- PERSON = a roster entry (one slot: CHECK); MACHINE = a machine in service, slot_no <= its approved parallel
-- slots (NULL = capacity 1, C-179 / STATE_TRANSITIONS section 8; REV-0521). The machine row is read FOR SHARE
-- so a concurrent retire / slot change and the allocation insert serialise (REV-0522): the insert waits for the
-- retiring transaction and re-reads the committed row; a retire waiting for the insert then sees the allocation.
CREATE FUNCTION phase05_allocation_resource_check(p_table text, p_kind text, p_id uuid, p_slot integer)
RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v_status text;
    v_slots integer;
BEGIN
    IF p_kind = 'PERSON' THEN
        IF NOT EXISTS (SELECT 1 FROM public.workforce_member WHERE id = p_id) THEN
            RAISE EXCEPTION 'ck_%_resource_exists: a PERSON is a roster entry, a MACHINE a machine in service',
            p_table
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF p_kind = 'MACHINE' THEN
        SELECT status, slots_approved INTO v_status, v_slots
          FROM public.maintenance_machine WHERE id = p_id FOR SHARE;
        IF NOT FOUND OR v_status = 'RETIRED' THEN
            RAISE EXCEPTION 'ck_%_resource_exists: a PERSON is a roster entry, a MACHINE a machine in service',
            p_table
                USING ERRCODE = 'check_violation';
        END IF;
        IF p_slot > coalesce(v_slots, 1) THEN
            RAISE EXCEPTION 'ck_%_machine_slot_approved: MACHINE_SLOT_NOT_APPROVED - slot % is beyond the % approved parallel slot(s) of the machine (C-179)',
            p_table, p_slot, coalesce(v_slots, 1)
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
END;
$fn$;

-- allocations of a run: written while it is RUNNING, discarded only while RUNNING / CANCEL_REQUESTED, never
-- updated; an estimate-timed allocation only in a WHAT_IF_UNVERIFIED run (INV-05-03)
CREATE FUNCTION phase05_allocation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        RAISE EXCEPTION 'table % is append-only: % is not allowed', TG_TABLE_NAME, TG_OP
            USING ERRCODE = 'restrict_violation';
    END IF;
    SELECT state, scenario_kind INTO r FROM public.planning_scenario_run
     WHERE id = (CASE WHEN TG_OP = 'DELETE' THEN OLD.run_id ELSE NEW.run_id END) FOR SHARE;
    IF TG_OP = 'DELETE' THEN
        IF r.state NOT IN ('RUNNING', 'CANCEL_REQUESTED') THEN
            RAISE EXCEPTION 'ck_planning_resource_allocation_frozen: allocations of a finished run never change'
                USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN OLD;
    END IF;
    IF r.state IS DISTINCT FROM 'RUNNING' THEN
        RAISE EXCEPTION 'ck_planning_resource_allocation_running: allocations are written only by a RUNNING run'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.time_source = 'PLANNING_ESTIMATE' AND r.scenario_kind <> 'WHAT_IF_UNVERIFIED' THEN
        RAISE EXCEPTION 'ck_planning_resource_allocation_estimate_unverified: an estimate-timed allocation exists only in a WHAT_IF_UNVERIFIED run (INV-05-03)'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM public.phase05_allocation_resource_check(TG_TABLE_NAME, NEW.resource_kind, NEW.resource_id,
                                                     NEW.slot_no);
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_resource_allocation_guard BEFORE INSERT OR UPDATE OR DELETE
    ON public.planning_resource_allocation FOR EACH ROW EXECUTE FUNCTION phase05_allocation_guard();

CREATE FUNCTION phase05_violation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.planning_scenario_run
                    WHERE id = NEW.run_id AND state IN ('QUEUED', 'RUNNING', 'CANCEL_REQUESTED')) THEN
        RAISE EXCEPTION 'ck_planning_constraint_violation_active_run: violations are written only by an active run'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_constraint_violation_guard BEFORE INSERT ON public.planning_constraint_violation
    FOR EACH ROW EXECUTE FUNCTION phase05_violation_guard();

-- ------------------------------------------------------------------------------------------ schedule
-- (DEC-085)
-- INV-05-02/03: a schedule version comes only from an APPROVED, SUCCEEDED, committable run (same hash,
-- status,
-- approver) whose calendar revisions are all APPROVED (DEC-013 (a): no approved calendar -> nothing applied)
CREATE FUNCTION phase05_schedule_version_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    SELECT * INTO r FROM public.planning_scenario_run WHERE id = NEW.source_run_id FOR SHARE;
    IF r.scenario_kind NOT IN ('COMMIT_CANDIDATE', 'REPAIR') THEN
        RAISE EXCEPTION 'ck_planning_schedule_version_committable_run: SCENARIO_NOT_COMMITTABLE - WHAT_IF output never becomes a schedule (INV-05-03)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF r.state <> 'SUCCEEDED' OR r.approval_status <> 'APPROVED'
       OR r.solver_status IS DISTINCT FROM NEW.solver_status OR r.input_hash <> NEW.input_hash
       OR r.decided_by_id IS DISTINCT FROM NEW.approved_by_id
       OR r.relative_gap IS DISTINCT FROM NEW.relative_gap THEN
        RAISE EXCEPTION 'ck_planning_schedule_version_from_approved_run: a schedule version copies an APPROVED, SUCCEEDED run (status, gap, hash, approver)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF jsonb_array_length(r.calendar_revision_ids) = 0 OR EXISTS (
        SELECT 1 FROM jsonb_array_elements_text(r.calendar_revision_ids) AS c(id)
         WHERE c.id !~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            OR NOT EXISTS (SELECT 1 FROM public.resource_calendar_revision cr
                            WHERE cr.id = c.id::uuid AND cr.status = 'APPROVED')) THEN
        RAISE EXCEPTION 'ck_planning_schedule_version_calendars_approved: CALENDAR_NOT_APPROVED - every calendar revision of the run is APPROVED (DEC-013)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_schedule_version_guard BEFORE INSERT ON public.planning_schedule_version
    FOR EACH ROW EXECUTE FUNCTION phase05_schedule_version_guard();

-- plan rows are inserted only into the unsealed COMMITTED version (the apply transaction)
CREATE FUNCTION phase05_unsealed_version_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.planning_schedule_version
                    WHERE id = NEW.schedule_version_id AND status = 'COMMITTED' AND NOT sealed FOR SHARE) THEN
        RAISE EXCEPTION 'ck_%_unsealed_version: rows are written only by the apply of their schedule version (INV-05-02)', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_operation_instance_unsealed BEFORE INSERT ON public.planning_operation_instance
    FOR EACH ROW EXECUTE FUNCTION phase05_unsealed_version_guard();
CREATE TRIGGER trg_planning_committed_allocation_unsealed BEFORE INSERT ON
public.planning_committed_allocation
    FOR EACH ROW EXECUTE FUNCTION phase05_unsealed_version_guard();
CREATE TRIGGER trg_planning_commitment_unsealed BEFORE INSERT ON public.planning_commitment
    FOR EACH ROW EXECUTE FUNCTION phase05_unsealed_version_guard();

CREATE FUNCTION phase05_operation_instance_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.commercial_customer_order_line
                    WHERE id = NEW.order_line_id AND serial_id = NEW.serial_id AND uom_code = NEW.uom_code)
                    THEN
        RAISE EXCEPTION 'ck_planning_operation_instance_order_line: serial and unit are those of the order line'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.time_standard_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.engineering_time_standard
         WHERE id = NEW.time_standard_id AND opc_operation_id = NEW.opc_operation_id) THEN
        RAISE EXCEPTION 'ck_planning_operation_instance_standard_of_operation: the standard times this operation'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_operation_instance_guard BEFORE INSERT ON public.planning_operation_instance
    FOR EACH ROW EXECUTE FUNCTION phase05_operation_instance_guard();

CREATE FUNCTION phase05_committed_allocation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.planning_operation_instance
                    WHERE id = NEW.operation_instance_id AND schedule_version_id = NEW.schedule_version_id)
                    THEN
        RAISE EXCEPTION 'ck_planning_committed_allocation_same_version: the operation instance is in the same schedule version'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM public.phase05_allocation_resource_check(TG_TABLE_NAME, NEW.resource_kind, NEW.resource_id,
                                                     NEW.slot_no);
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_committed_allocation_guard BEFORE INSERT ON public.planning_committed_allocation
    FOR EACH ROW EXECUTE FUNCTION phase05_committed_allocation_guard();

-- DEC-085 (a) / INV-05-07: FIRM only from an eligible run, with every operation of the serial timed by a
-- PUBLISHED
-- standard and a RELEASED package; otherwise the engine writes TENTATIVE
CREATE FUNCTION phase05_commitment_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.commercial_customer_order_line
                    WHERE id = NEW.order_line_id AND serial_id = NEW.serial_id
                      AND requested_due_date IS NOT DISTINCT FROM NEW.requested_due_date) THEN
        RAISE EXCEPTION 'ck_planning_commitment_order_line: serial and requested due date are copied from the order line'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.firmness = 'FIRM' AND (
        NOT EXISTS (SELECT 1 FROM public.planning_schedule_version v
                      JOIN public.planning_scenario_run r ON r.id = v.source_run_id
                     WHERE v.id = NEW.schedule_version_id AND r.firm_commit_eligible)
        OR NOT EXISTS (SELECT 1 FROM public.planning_operation_instance
                        WHERE schedule_version_id = NEW.schedule_version_id AND serial_id = NEW.serial_id)
        OR EXISTS (SELECT 1 FROM public.planning_operation_instance oi
                    WHERE oi.schedule_version_id = NEW.schedule_version_id AND oi.serial_id = NEW.serial_id
                      AND NOT EXISTS (SELECT 1 FROM public.engineering_time_standard ts
                                       WHERE ts.id = oi.time_standard_id AND ts.status = 'PUBLISHED'))
        OR NOT EXISTS (SELECT 1 FROM public.identity_serial s
                         JOIN public.engineering_technical_package p ON p.style_revision_id =
                         s.style_revision_id
                        WHERE s.id = NEW.serial_id AND p.status = 'RELEASED')) THEN
        RAISE EXCEPTION 'ck_planning_commitment_firm_rule: FIRM needs an eligible run, PUBLISHED standards for every operation and a RELEASED package (DEC-085)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_commitment_guard BEFORE INSERT ON public.planning_commitment
    FOR EACH ROW EXECUTE FUNCTION phase05_commitment_guard();

-- ------------------------------------------------------------------------------------------ FastTrack
-- (DEC-014)
CREATE FUNCTION phase05_fasttrack_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' AND NOT EXISTS (
        SELECT 1 FROM public.commercial_customer_order_line WHERE id = NEW.order_line_id AND serial_id =
        NEW.serial_id) THEN
        RAISE EXCEPTION 'ck_planning_fasttrack_request_order_line: the serial is the order line''s serial'
            USING ERRCODE = 'check_violation';
    END IF;
    -- a missing run is the CHECK ck_planning_fasttrack_request_impact_run; here: the given run has finished
    IF NEW.status = 'APPROVED' AND (TG_OP = 'INSERT' OR OLD.status <> 'APPROVED')
       AND NEW.donor_impact_run_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.planning_scenario_run WHERE id = NEW.donor_impact_run_id AND state = 'SUCCEEDED')
        THEN
        RAISE EXCEPTION 'ck_planning_fasttrack_request_impact_finished: approval needs a SUCCEEDED donor-impact run (PLAN-04)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_planning_fasttrack_request_guard BEFORE INSERT OR UPDATE ON
public.planning_fasttrack_request
    FOR EACH ROW EXECUTE FUNCTION phase05_fasttrack_guard();

-- ------------------------------------------------------------------------------------------ demand read
-- model
-- C-194: firm demand = CONFIRMED lines of orders RELEASED_TO_PLAN (no writes; standard / OPC coverage:
-- engine)
CREATE VIEW public.planning_demand_v AS
SELECT l.id AS order_line_id, l.order_id, o.customer_id, l.serial_id, st.product_id, l.style_id,
       l.style_revision_id, l.quantity, l.uom_code, l.requested_due_date,
       CASE WHEN EXISTS (SELECT 1 FROM public.engineering_technical_package p
                          WHERE p.style_revision_id = l.style_revision_id AND p.status = 'RELEASED')
            THEN 'RELEASED' ELSE 'NOT_RELEASED' END AS technical_package_status,
       EXISTS (SELECT 1 FROM public.planning_fasttrack_request f
                WHERE f.serial_id = l.serial_id AND f.status = 'APPROVED') AS fast_track
  FROM public.commercial_customer_order_line l
  JOIN public.commercial_customer_order o ON o.id = l.order_id
  JOIN public.identity_style st ON st.id = l.style_id
 WHERE o.status = 'RELEASED_TO_PLAN' AND l.status = 'CONFIRMED';
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP VIEW IF EXISTS public.planning_demand_v;
DROP TRIGGER IF EXISTS trg_planning_fasttrack_request_guard ON public.planning_fasttrack_request;
DROP FUNCTION IF EXISTS phase05_fasttrack_guard();
DROP TRIGGER IF EXISTS trg_planning_commitment_guard ON public.planning_commitment;
DROP FUNCTION IF EXISTS phase05_commitment_guard();
DROP TRIGGER IF EXISTS trg_planning_committed_allocation_guard ON public.planning_committed_allocation;
DROP FUNCTION IF EXISTS phase05_committed_allocation_guard();
DROP TRIGGER IF EXISTS trg_planning_operation_instance_guard ON public.planning_operation_instance;
DROP FUNCTION IF EXISTS phase05_operation_instance_guard();
DROP TRIGGER IF EXISTS trg_planning_commitment_unsealed ON public.planning_commitment;
DROP TRIGGER IF EXISTS trg_planning_committed_allocation_unsealed ON public.planning_committed_allocation;
DROP TRIGGER IF EXISTS trg_planning_operation_instance_unsealed ON public.planning_operation_instance;
DROP FUNCTION IF EXISTS phase05_unsealed_version_guard();
DROP TRIGGER IF EXISTS trg_planning_schedule_version_guard ON public.planning_schedule_version;
DROP FUNCTION IF EXISTS phase05_schedule_version_guard();
DROP TRIGGER IF EXISTS trg_planning_constraint_violation_guard ON public.planning_constraint_violation;
DROP FUNCTION IF EXISTS phase05_violation_guard();
DROP TRIGGER IF EXISTS trg_planning_resource_allocation_guard ON public.planning_resource_allocation;
DROP FUNCTION IF EXISTS phase05_allocation_guard();
DROP FUNCTION IF EXISTS phase05_allocation_resource_check(text, text, uuid, integer);
DROP TRIGGER IF EXISTS trg_planning_scenario_run_guard ON public.planning_scenario_run;
DROP FUNCTION IF EXISTS phase05_run_guard();
DROP TRIGGER IF EXISTS trg_planning_resource_transfer_guard ON public.planning_resource_transfer;
DROP FUNCTION IF EXISTS phase05_transfer_guard();
DROP TRIGGER IF EXISTS trg_planning_estimate_guard ON public.planning_estimate;
DROP FUNCTION IF EXISTS phase05_estimate_guard();
DROP TRIGGER IF EXISTS trg_planning_capacity_scenario_guard ON public.planning_capacity_scenario;
DROP FUNCTION IF EXISTS phase05_scenario_guard();
DROP TRIGGER IF EXISTS trg_maintenance_machine_guard ON public.maintenance_machine;
DROP FUNCTION IF EXISTS phase05_machine_guard();
DROP TRIGGER IF EXISTS trg_maintenance_machine_class ON public.maintenance_machine;
DROP TRIGGER IF EXISTS trg_workforce_skill_validity_class ON public.workforce_skill_validity;
DROP FUNCTION IF EXISTS phase05_resource_class_kind();
DROP TRIGGER IF EXISTS trg_resource_calendar_rotation_day_guard ON public.resource_calendar_rotation_day;
DROP FUNCTION IF EXISTS phase05_rotation_day_guard();
DROP TRIGGER IF EXISTS trg_resource_calendar_shift_guard ON public.resource_calendar_shift;
DROP FUNCTION IF EXISTS phase05_calendar_shift_guard();
DROP TRIGGER IF EXISTS trg_resource_calendar_break_inside ON public.resource_calendar_break;
DROP FUNCTION IF EXISTS phase05_calendar_break_guard();
DROP TRIGGER IF EXISTS trg_resource_calendar_break_shift ON public.resource_calendar_break;
DROP TRIGGER IF EXISTS trg_resource_calendar_exception_shift ON public.resource_calendar_exception;
DROP TRIGGER IF EXISTS trg_resource_calendar_rotation_day_shift ON public.resource_calendar_rotation_day;
DROP TRIGGER IF EXISTS trg_resource_calendar_week_day_shift ON public.resource_calendar_week_day;
DROP FUNCTION IF EXISTS phase05_calendar_shift_ref_guard();
DROP TRIGGER IF EXISTS trg_resource_calendar_revision_guard ON public.resource_calendar_revision;
DROP FUNCTION IF EXISTS phase05_calendar_revision_guard();
DROP TRIGGER IF EXISTS trg_planning_forecast_consumption_guard ON public.planning_forecast_consumption;
DROP FUNCTION IF EXISTS phase05_forecast_consumption_guard();
DROP TRIGGER IF EXISTS trg_planning_forecast_line_guard ON public.planning_forecast_line;
DROP FUNCTION IF EXISTS phase05_forecast_line_guard();
DROP TRIGGER IF EXISTS trg_planning_program_version_guard ON public.planning_program_version;
DROP FUNCTION IF EXISTS phase05_program_version_guard();
DROP TRIGGER IF EXISTS trg_planning_program_guard ON public.planning_program;
DROP FUNCTION IF EXISTS phase05_program_guard();
DROP FUNCTION IF EXISTS phase05_child_of_open();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE05_TABLES)])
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
        cur.execute(_p04.INDEXES_SQL, [list(PHASE05_TABLES)])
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
        cur.execute(_p04.CONSTRAINTS_SQL, [list(PHASE05_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )
        cur.execute(_p04.INDEXES_SQL, [list(PHASE05_TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{_p04._q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{_p04._q(idxname)} RENAME TO {_p04._q(old)}")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0046_phase05_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunSQL(sql=EXCLUSIONS_FWD, reverse_sql=EXCLUSIONS_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
