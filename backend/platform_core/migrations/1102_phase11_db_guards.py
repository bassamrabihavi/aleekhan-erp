"""PHASE_11 / 11.2 database guards (reversible; temporary number). Design: docs/db/PHASE_11_ERD.md "Guards".

Defence in depth under the 11.3 engine, same conventions as 0031 / 0040 / 0047 / 0052 (fixed ``search_path``, tables
qualified with ``public.``, immutability / append-only -> SQLSTATE 23001, invariant -> 23514, the rule name in the
message; generic functions of 0002 / 0008 / 0031 / 0047 are reused).

1. ``updated_at`` / ``row_version`` on every mutable table; no DELETE of a new row except a runner heartbeat and the
   placeholders of a request whose text was deleted. Append-only: budget versions, tool calls, sources, health samples.
2. Rule and layout revisions: lifecycle DRAFT -> IN_REVIEW -> APPROVED -> PUBLISHED -> SUPERSEDED (IN_REVIEW ->
   REJECTED); content frozen after DRAFT; ``author_ids`` collects creator, editors and submitter, and
   on a rollback the authors of the restored revision; none of them decides. For a rule also every author and editor
   of its golden cases, and none of them publishes it either, the owner included
   (DEC-111 = N11-3, employer 2026-12-22: a second person or the owner, never the author);
   ``published_at`` is the statement time; a revision with ``restored_from`` repeats a released revision of the same
   owner exactly and is the only one that may skip DRAFT (N11-3 / N11-4 decide whether it also skips the review).
3. Rule expression: closed tree (``phase11_expr_problem``): known operators, number of arguments, text literals, no
   other key; at most 32 levels (technical). Every variable is a declared input. An input named like a rule of the
   registry is that rule's result; a cycle over the rules in effect is refused on submission and, serialised by an
   advisory lock, on publication. **Not checkable here** (11.3): type and unit of each node, golden-case evaluation,
   whether the decision is approved in the registry of code.
4. Layout: closed field list; before review and publication: no hidden mandatory field, a condition names other
   fields of the layout, a dynamic field is PUBLISHED for the same scope (read FOR SHARE) and is not retired while it is
   mandatory in a layout in use. Built-in field names are checked by the engine.
5. Dynamic field: DRAFT -> PUBLISHED -> RETIRED, frozen once published, publisher is no author; values only for a
   PUBLISHED field, existing record and canonical text; values survive the retirement. Nothing re-validates old records.
6. AI: gateway edges and budget; requests start only while it is ON, texts are written once and can only be deleted,
   an answer needs a source; trace rows only while the request runs, with field names of the DEC-110 list only;
   reservations are made for today, under the ceiling of the whole period (advisory lock); a call starts only inside one.
7. Job retry: a finished, unsuccessful run of the same unprotected type. No force stop exists.

Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

import json
from importlib import import_module
from typing import Any

from django.db import migrations

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

PHASE11_TABLES = (
    "platform_rule_definition",
    "platform_rule_revision",
    "platform_rule_golden_case",
    "platform_rule_simulation",
    "platform_form_layout",
    "platform_form_layout_revision",
    "platform_dynamic_field_value_set",
    "platform_dynamic_field_value",
    "platform_health_sample",
    "platform_runner_heartbeat",
    "platform_ai_gateway",
    "platform_ai_budget",
    "platform_ai_conversation",
    "platform_ai_request",
    "platform_ai_tool_call",
    "platform_ai_source_reference",
    "platform_ai_pseudonym",
    "platform_ai_tool_permission",
    "platform_ai_action_proposal",
    "platform_ai_usage",
)
APPEND_ONLY = (
    "platform_health_sample",
    "platform_ai_budget",
    "platform_ai_tool_call",
    "platform_ai_source_reference",
)
DELETABLE = ("platform_runner_heartbeat", "platform_ai_pseudonym")  # the second one by its own guard
TOUCH = tuple(t for t in PHASE11_TABLES if t not in APPEND_ONLY and t != "platform_ai_pseudonym")
NO_DELETE = tuple(t for t in PHASE11_TABLES if t not in APPEND_ONLY and t not in DELETABLE)

# DEC-110 (N11-5): what may be sent, per tool = `ai_outbound_allow_list` of the contract (frozen copy, compared by a
# test). The placeholder fields are sent as random codes. A new field or tool is a new decision and a new migration.
OUTBOUND_FIELDS: dict[str, tuple[str, ...]] = {
    "order_lookup": (
        "order_no",
        "order_type",
        "order_date",
        "requested_due_date",
        "status",
        "lines.line_no",
        "lines.product_code",
        "lines.quantity",
        "lines.uom",
        "lines.requested_due_date",
        "lines.status",
        "lines.serial_number",
        "customer_id",
        "brand_id",
    ),
    "serial_lookup": (
        "serial_id",
        "serial_number",
        "line_no",
        "product_code",
        "status",
        "allocated_at",
        "customer_id",
    ),
    "serial_tracking": (
        "serial.serial_id",
        "serial.serial_number",
        "serial.product_code",
        "serial.status",
        "order_versions.version",
        "order_versions.reason",
        "order_versions.created_at",
        "events.occurred_at",
        "events.kind",
    ),
    "commitment_status": (
        "items.serial_id",
        "items.version_no",
        "items.committed_date",
        "items.requested_due_date",
        "items.firmness",
        "items.status",
        "items.unverified_constraints",
    ),
    "planning_overview": (
        "as_of",
        "active_serial_count",
        "commitment_counts",
        "line_load.line_id",
        "line_load.demand_person_min",
        "line_load.available_person_min",
        "line_load.demand_machine_min",
        "line_load.available_machine_min",
        "bottlenecks.resource_kind",
        "bottlenecks.load_minutes",
        "bottlenecks.available_minutes",
    ),
    "stock_availability": (
        "material_id",
        "balances.on_hand_qty",
        "balances.reserved_qty",
        "balances.free_qty",
        "balances.uom",
        "snapshot.as_of",
        "snapshot.freshness",
    ),
}

_REVISION_EDGES = (
    ">DRAFT",
    ">IN_REVIEW",  # restored_from only (phase11_revision_guard)
    ">PUBLISHED",  # restored_from only
    "DRAFT>IN_REVIEW",
    "IN_REVIEW>APPROVED",
    "IN_REVIEW>REJECTED",
    "APPROVED>PUBLISHED",
    "PUBLISHED>SUPERSEDED",
)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("platform_rule_revision", "status"): _REVISION_EDGES,
    ("platform_form_layout_revision", "status"): _REVISION_EDGES,
    ("platform_rule_simulation", "state"): (
        ">QUEUED",
        "QUEUED>RUNNING",
        "QUEUED>FAILED",
        "RUNNING>SUCCEEDED",
        "RUNNING>FAILED",
    ),
    ("platform_dynamic_field_definition", "status"): (">DRAFT", "DRAFT>PUBLISHED", "PUBLISHED>RETIRED"),
    ("platform_ai_gateway", "state"): (">OFF", "OFF>ON", "ON>SUSPENDED", "SUSPENDED>ON"),
    ("platform_ai_conversation", "status"): (">ACTIVE", "ACTIVE>ARCHIVED"),
    ("platform_ai_request", "state"): (
        ">NEEDS_CONFIRMATION",
        ">QUEUED",
        ">REFUSED",
        "NEEDS_CONFIRMATION>QUEUED",
        "NEEDS_CONFIRMATION>CANCELLED",
        "QUEUED>RUNNING",
        "QUEUED>REFUSED",
        "QUEUED>FAILED",
        "QUEUED>CANCELLED",
        "RUNNING>ANSWERED",
        "RUNNING>REFUSED",
        "RUNNING>FAILED",
        "RUNNING>CANCELLED",
    ),
    ("platform_ai_tool_permission", "status"): (
        ">PROPOSED",
        "PROPOSED>ACTIVE",
        "PROPOSED>REJECTED",
        "ACTIVE>REVOKED",
    ),
    ("platform_ai_action_proposal", "status"): (">OPEN", "OPEN>DISMISSED"),
}
TERMINAL = {
    "platform_rule_revision": ("status", "SUPERSEDED", "REJECTED"),
    "platform_form_layout_revision": ("status", "SUPERSEDED", "REJECTED"),
    "platform_rule_simulation": ("state", "SUCCEEDED", "FAILED"),
    "platform_dynamic_field_definition": ("status", "RETIRED"),
    "platform_ai_tool_permission": ("status", "REJECTED", "REVOKED"),
}
_REV_ID = ("id", "revision_no", "created_by_id", "restored_from_id")
IMMUTABLE = {
    "platform_rule_definition": (
        "id",
        "rule_key",
        "owner_module",
        "decision_id",
        "rule_group",
        "created_by_id",
    ),
    "platform_rule_revision": (*_REV_ID, "rule_id"),
    "platform_rule_golden_case": ("id", "revision_id", "case_no", "created_by_id"),
    "platform_rule_simulation": ("id", "revision_id", "revision_version", "started_by_id"),
    "platform_form_layout": ("id", "entity_scope", "created_by_id"),
    "platform_form_layout_revision": (*_REV_ID, "layout_id"),
    "platform_dynamic_field_value_set": ("id", "entity_scope", "entity_id", "created_by_id"),
    "platform_dynamic_field_value": ("id", "value_set_id", "field_id", "created_by_id"),
    "platform_runner_heartbeat": ("id", "runner_key", "started_at"),
    "platform_ai_gateway": ("id",),
    "platform_ai_conversation": ("id", "owner_id"),
    "platform_ai_request": ("id", "conversation_id", "policy_version"),
    "platform_ai_tool_permission": (
        "id",
        "tool_key",
        "role_id",
        "max_security_class",
        "reason",
        "proposed_by_id",
        "proposed_at",
    ),
    "platform_ai_action_proposal": ("id", "request_id", "target_page"),
    "platform_ai_usage": ("id", "day", "provider_key", "currency"),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
_REV_VOL = (
    "status",
    "submitted_by_id",
    "submitted_at",
    "decided_by_id",
    "decided_at",
    "published_by_id",
    "published_at",
    "superseded_at",
    *_VOL,
)
# table -> (state column, comma list of open states, columns that may still change)
FROZEN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "platform_rule_revision": ("status", "DRAFT", _REV_VOL),
    "platform_form_layout_revision": ("status", "DRAFT", _REV_VOL),
    "platform_dynamic_field_definition": (
        "status",
        "DRAFT",
        ("status", "retired_by_id", "retired_at", *_VOL),
    ),
}
# state facts, written once: child of the decision that set them
_REV_FACTS = (
    "submitted_by_id",
    "submitted_at",
    "decided_by_id",
    "decided_at",
    "published_by_id",
    "published_at",
)
SET_ONCE = {
    "platform_rule_revision": _REV_FACTS,
    "platform_form_layout_revision": _REV_FACTS,
    "platform_ai_tool_permission": ("decided_by_id", "decided_at"),
    "platform_runner_heartbeat": ("stopped_at",),
    "platform_ai_conversation": ("text_deleted_at",),
    "platform_ai_action_proposal": ("text_deleted_at",),
    "platform_ai_request": (
        "text_deleted_at",
        "confirmed_at",
        "started_at",
        "finished_at",
        "provider_key",
        "model_ref",
        "usage_id",
        "reserved_amount",
        "charged_amount",
        "input_tokens",
        "output_tokens",
    ),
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
        call = f"phase03_state_guard({args(col, *edges)})"
        add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", call)
    for t, (col, open_states, volatile) in FROZEN.items():
        call = f"phase03_frozen_content({args(col, open_states, *volatile)})"
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", call)
    for t, cols in SET_ONCE.items():
        add(f"trg_{t}_e_set_once", t, "BEFORE UPDATE", f"phase11_set_once({args(*cols)})")
    child = args("platform_rule_revision", "revision_id", "DRAFT")
    add(
        "trg_platform_rule_golden_case_f_open_only",
        "platform_rule_golden_case",
        "BEFORE INSERT OR UPDATE OR DELETE",
        f"phase05_child_of_open({child})",
    )
    return "\n".join(fwd), "\n".join(reversed(rev))


FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ generic
-- TG_ARGV = columns that go from NULL to a value once and never change again.
CREATE FUNCTION phase11_set_once() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    col text;
BEGIN
    FOREACH col IN ARRAY TG_ARGV LOOP
        IF (to_jsonb(OLD) -> col) <> 'null'::jsonb AND (to_jsonb(NEW) -> col) IS DISTINCT FROM (to_jsonb(OLD) -> col) THEN
            RAISE EXCEPTION 'set_once: %.% is already set', TG_TABLE_NAME, col USING ERRCODE = 'restrict_violation';
        END IF;
    END LOOP;
    RETURN NEW;
END;
$fn$;

-- JSON array of at most p_max distinct strings that match p_pattern
CREATE FUNCTION phase11_text_array_ok(p jsonb, p_max integer, p_pattern text) RETURNS boolean
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN jsonb_typeof(p) = 'array' THEN jsonb_array_length(p) <= p_max
       AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(p) e
                        WHERE jsonb_typeof(e) <> 'string' OR (e #>> '{}') !~ p_pattern)
       AND (SELECT count(*) = count(DISTINCT e) FROM jsonb_array_elements(p) e)
       ELSE false END;
$fn$;

-- canonical text of one value (same forms as platform_parameter_value_guard; text and enum: not empty)
CREATE FUNCTION phase11_canonical_ok(p_type text, p_value text) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF p_value IS NULL THEN
        RETURN false;
    ELSIF p_type = 'INTEGER' THEN
        RETURN p_value ~ '^(0|-?[1-9][0-9]{0,17})$';
    ELSIF p_type = 'DECIMAL' THEN
        RETURN p_value ~ '^-?(0|[1-9][0-9]{0,17})(\.[0-9]{1,6})?$';
    ELSIF p_type = 'BOOLEAN' THEN
        RETURN p_value IN ('true', 'false');
    ELSIF p_type = 'DATE' THEN
        BEGIN
            RETURN p_value ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND p_value::date::text = p_value;
        EXCEPTION WHEN others THEN
            RETURN false;
        END;
    ELSIF p_type = 'REFERENCE' THEN
        RETURN p_value ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$';
    END IF;
    RETURN btrim(p_value) <> '';
END;
$fn$;

-- the forms PHASE_11 can serve today (D8); NULL = no table, so nothing is published for it (D9)
CREATE FUNCTION phase11_entity_table(p_scope text) RETURNS text
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE p_scope
        WHEN 'customer' THEN 'identity_customer'
        WHEN 'product' THEN 'identity_product'
        WHEN 'style' THEN 'identity_style'
        WHEN 'order' THEN 'commercial_customer_order'
        WHEN 'serial' THEN 'identity_serial'
    END;
$fn$;

CREATE FUNCTION phase11_entity_exists(p_scope text, p_id uuid) RETURNS boolean
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    t text := public.phase11_entity_table(p_scope);
    found_it boolean;
BEGIN
    IF t IS NULL THEN
        RETURN false;
    END IF;
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM public.%I WHERE id = $1)', t) INTO found_it USING p_id;
    RETURN found_it;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ expression tree
-- NULL = well-formed; otherwise the first problem. A JSON tree has no cycle by itself; NULL members count as absent.
CREATE FUNCTION phase11_expr_problem(e jsonb, p_depth integer DEFAULT 1) RETURNS text
LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v_op text;
    n integer := 0;
    lo integer;
    hi integer;
    child jsonb;
    problem text;
BEGIN
    IF p_depth > 32 THEN
        RETURN 'more than 32 levels';
    END IF;
    IF e IS NULL OR jsonb_typeof(e) <> 'object' THEN
        RETURN 'a node is not an object';
    END IF;
    e := jsonb_strip_nulls(e);
    IF EXISTS (SELECT 1 FROM jsonb_object_keys(e) k WHERE k NOT IN ('op', 'literal', 'variable', 'uom', 'args')) THEN
        RETURN 'unknown key';
    END IF;
    IF jsonb_typeof(e -> 'op') IS DISTINCT FROM 'string' THEN
        RETURN 'op is missing';
    END IF;
    v_op := e ->> 'op';
    IF e ? 'uom' AND (jsonb_typeof(e -> 'uom') <> 'string' OR length(e ->> 'uom') NOT BETWEEN 1 AND 32) THEN
        RETURN 'uom is not a short text';
    END IF;
    IF e ? 'args' THEN
        IF jsonb_typeof(e -> 'args') <> 'array' THEN
            RETURN 'args is not an array';
        END IF;
        n := jsonb_array_length(e -> 'args');
    END IF;
    IF (e ? 'literal') <> (v_op = 'LITERAL') OR (e ? 'variable') <> (v_op = 'VARIABLE') THEN
        RETURN 'literal / variable does not fit the operator ' || v_op;
    END IF;
    IF v_op = 'LITERAL' AND (jsonb_typeof(e -> 'literal') <> 'string' OR length(e ->> 'literal') > 100) THEN
        RETURN 'a literal is a text of at most 100 characters';
    END IF;
    IF v_op = 'VARIABLE' AND (jsonb_typeof(e -> 'variable') <> 'string' OR (e ->> 'variable') !~ '^[a-z][a-z0-9_]{2,63}$') THEN
        RETURN 'a variable is a system key';
    END IF;
    SELECT o.lo, o.hi INTO lo, hi FROM (VALUES
        ('LITERAL', 0, 0), ('VARIABLE', 0, 0), ('NOT', 1, 1), ('ROUND', 1, 2), ('IF', 3, 3),
        ('SUBTRACT', 2, 2), ('DIVIDE', 2, 2), ('EQ', 2, 2), ('NE', 2, 2), ('LT', 2, 2), ('LTE', 2, 2),
        ('GT', 2, 2), ('GTE', 2, 2), ('ADD', 2, 16), ('MULTIPLY', 2, 16), ('MIN', 2, 16), ('MAX', 2, 16),
        ('AND', 2, 16), ('OR', 2, 16)) AS o(op, lo, hi) WHERE o.op = v_op;
    IF lo IS NULL THEN
        RETURN 'unknown operator';
    ELSIF n NOT BETWEEN lo AND hi THEN
        RETURN format('%s takes %s to %s arguments', v_op, lo, hi);
    END IF;
    IF n > 0 THEN
        FOR child IN SELECT jsonb_array_elements(e -> 'args') LOOP
            problem := public.phase11_expr_problem(child, p_depth + 1);
            IF problem IS NOT NULL THEN
                RETURN problem;
            END IF;
        END LOOP;
    END IF;
    RETURN NULL;
END;
$fn$;

CREATE FUNCTION phase11_expr_variables(e jsonb) RETURNS SETOF text
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE node(n) AS (
        SELECT e
        UNION ALL
        SELECT a FROM node, jsonb_array_elements(CASE jsonb_typeof(n -> 'args') WHEN 'array' THEN n -> 'args' ELSE '[]' END) a
    )
    SELECT DISTINCT n ->> 'variable' FROM node WHERE n ->> 'op' = 'VARIABLE';
$fn$;

CREATE FUNCTION phase11_inputs_ok(p jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN jsonb_typeof(p) = 'array' THEN jsonb_array_length(p) <= 32
       AND NOT EXISTS (
            SELECT 1 FROM jsonb_array_elements(p) i
             WHERE CASE WHEN jsonb_typeof(i) <> 'object' THEN true ELSE
                (i - ARRAY['key', 'value_type', 'uom']) <> '{}'::jsonb
                OR coalesce(i ->> 'key', '') !~ '^[a-z][a-z0-9_]{2,63}$'
                OR coalesce(i ->> 'value_type', '') NOT IN ('DECIMAL', 'INTEGER', 'BOOLEAN', 'TEXT', 'ENUM', 'DATE')
                OR (coalesce(jsonb_typeof(i -> 'uom'), 'null') NOT IN ('string', 'null'))
                OR coalesce(length(i ->> 'uom') NOT BETWEEN 1 AND 32, false) END)
       AND (SELECT count(*) = count(DISTINCT i ->> 'key') FROM jsonb_array_elements(p) i)
       ELSE false END;
$fn$;

-- ------------------------------------------------------------------------------------------ revisions
-- TG_ARGV[0] = owner column, TG_ARGV[1..] = content columns.
CREATE FUNCTION phase11_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    n jsonb := to_jsonb(NEW);
    o jsonb;
    src jsonb;
    col text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.author_ids := jsonb_build_array(NEW.created_by_id::text);
        IF NEW.updated_by_id IS DISTINCT FROM NEW.created_by_id AND NEW.updated_by_id IS NOT NULL THEN
            NEW.author_ids := NEW.author_ids || to_jsonb(NEW.updated_by_id::text);
        END IF;
        IF NEW.restored_from_id IS NULL THEN
            IF NEW.status <> 'DRAFT' THEN
                RAISE EXCEPTION 'ck_%_starts_as_draft: a new revision starts as DRAFT', TG_TABLE_NAME
                    USING ERRCODE = 'check_violation';
            END IF;
        ELSE
            EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE id = $1', TG_TABLE_NAME) INTO src USING NEW.restored_from_id;
            IF src IS NULL OR src -> TG_ARGV[0] IS DISTINCT FROM n -> TG_ARGV[0]
               OR src ->> 'status' NOT IN ('PUBLISHED', 'SUPERSEDED') THEN
                RAISE EXCEPTION 'ck_%_restores_released: a rollback names a released revision of the same owner', TG_TABLE_NAME
                    USING ERRCODE = 'check_violation';
            END IF;
            FOREACH col IN ARRAY TG_ARGV[1:TG_NARGS - 1] LOOP
                IF src -> col IS DISTINCT FROM n -> col THEN
                    RAISE EXCEPTION 'ck_%_restores_same_content: % differs from the restored revision', TG_TABLE_NAME, col
                        USING ERRCODE = 'check_violation';
                END IF;
            END LOOP;
            -- the writers of the restored content stay its authors; who only puts it back is not one, unless it goes
            -- to a second person: then he and the submitter are authors too
            NEW.author_ids := src -> 'author_ids';
            FOREACH col IN ARRAY ARRAY[NEW.created_by_id::text, NEW.updated_by_id::text] LOOP
                IF NEW.status <> 'PUBLISHED' AND col IS NOT NULL AND NOT NEW.author_ids ? col THEN
                    NEW.author_ids := NEW.author_ids || to_jsonb(col);
                END IF;
            END LOOP;
            IF NEW.submitted_by_id IS NOT NULL AND NOT NEW.author_ids ? NEW.submitted_by_id::text THEN
                NEW.author_ids := NEW.author_ids || to_jsonb(NEW.submitted_by_id::text);
            END IF;
        END IF;
    ELSE
        o := to_jsonb(OLD);
        NEW.author_ids := OLD.author_ids;
        IF OLD.status = 'DRAFT' THEN
            IF (n - ARRAY['updated_at', 'updated_by_id', 'row_version', 'author_ids', 'status', 'submitted_by_id', 'submitted_at', 'golden_checked_at'])
               IS DISTINCT FROM (o - ARRAY['updated_at', 'updated_by_id', 'row_version', 'author_ids', 'status', 'submitted_by_id', 'submitted_at', 'golden_checked_at']) THEN
                IF NEW.updated_by_id IS NULL THEN
                    RAISE EXCEPTION 'ck_%_editor: a change of the draft names its editor', TG_TABLE_NAME
                        USING ERRCODE = 'check_violation';
                END IF;
                IF NOT NEW.author_ids ? NEW.updated_by_id::text THEN
                    NEW.author_ids := NEW.author_ids || to_jsonb(NEW.updated_by_id::text);
                END IF;
            END IF;
            IF NEW.submitted_by_id IS NOT NULL AND NOT NEW.author_ids ? NEW.submitted_by_id::text THEN
                NEW.author_ids := NEW.author_ids || to_jsonb(NEW.submitted_by_id::text);
            END IF;
        END IF;
    END IF;
    IF NEW.decided_by_id IS NOT NULL AND NEW.author_ids ? NEW.decided_by_id::text THEN
        RAISE EXCEPTION 'ck_%_decided_by_other: an author, editor or submitter cannot decide the revision (DEC-032)', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    -- DEC-111 (= N11-3, rules only): a second person or the owner, never the author, whatever role he has
    IF TG_TABLE_NAME = 'platform_rule_revision' AND NEW.published_by_id IS NOT NULL AND NEW.author_ids ? NEW.published_by_id::text THEN
        RAISE EXCEPTION 'ck_%_published_by_other: an author of the rule cannot publish it', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'PUBLISHED' AND (TG_OP = 'INSERT' OR OLD.status <> 'PUBLISHED') THEN
        NEW.published_at := statement_timestamp();
        -- a rollback starts when it is published; its time in review must not make it a start in the past (11.3)
        IF NEW.restored_from_id IS NOT NULL AND NEW.effective_from < NEW.published_at THEN
            NEW.effective_from := NEW.published_at;
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_rule_revision_g_guard BEFORE INSERT OR UPDATE ON public.platform_rule_revision
    FOR EACH ROW EXECUTE FUNCTION phase11_revision_guard('rule_id', 'scope_level', 'scope_unit_id', 'scope_line_id',
        'scope_product_id', 'scope_style_id', 'inputs', 'expression', 'result_type', 'result_uom');
CREATE TRIGGER trg_platform_form_layout_revision_g_guard BEFORE INSERT OR UPDATE ON public.platform_form_layout_revision
    FOR EACH ROW EXECUTE FUNCTION phase11_revision_guard('layout_id', 'fields');

-- ------------------------------------------------------------------------------------------ rules
-- Would p_rule, with the inputs p_inputs, depend on itself through the revisions in effect now or later?
CREATE FUNCTION phase11_rule_cycle(p_rule uuid, p_inputs jsonb) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE live AS (
        SELECT r.rule_id, r.inputs FROM public.platform_rule_revision r
         WHERE r.status IN ('PUBLISHED', 'SUPERSEDED')
           AND NOT EXISTS (  -- a later publication of the same scope has taken over already
                SELECT 1 FROM public.platform_rule_revision s
                 WHERE s.rule_id = r.rule_id AND s.scope_level = r.scope_level
                   AND s.scope_unit_id IS NOT DISTINCT FROM r.scope_unit_id
                   AND s.scope_line_id IS NOT DISTINCT FROM r.scope_line_id
                   AND s.scope_product_id IS NOT DISTINCT FROM r.scope_product_id
                   AND s.scope_style_id IS NOT DISTINCT FROM r.scope_style_id
                   AND s.published_at > r.published_at AND s.effective_from <= statement_timestamp())
    ), reach(rule_id) AS (
        SELECT d.id FROM jsonb_array_elements(p_inputs) i JOIN public.platform_rule_definition d ON d.rule_key = i ->> 'key'
        UNION
        SELECT d.id FROM reach
          JOIN live ON live.rule_id = reach.rule_id
         CROSS JOIN LATERAL jsonb_array_elements(live.inputs) i
          JOIN public.platform_rule_definition d ON d.rule_key = i ->> 'key'
    )
    SELECT EXISTS (SELECT 1 FROM reach WHERE rule_id = p_rule);
$fn$;

CREATE FUNCTION phase11_rule_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    problem text;
    who text;
BEGIN
    IF TG_OP = 'INSERT' OR OLD.status = 'DRAFT' THEN
        IF NOT public.phase11_inputs_ok(NEW.inputs) THEN
            RAISE EXCEPTION 'ck_rule_revision_inputs: inputs are at most 32 distinct {key, value_type, uom}' USING ERRCODE = 'check_violation';
        END IF;
        problem := public.phase11_expr_problem(NEW.expression);
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'ck_rule_revision_expression: %', problem USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.status <> 'DRAFT' AND (TG_OP = 'INSERT' OR OLD.status = 'DRAFT') THEN
        IF EXISTS (SELECT 1 FROM public.phase11_expr_variables(NEW.expression) v
                    WHERE NOT EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.inputs) i WHERE i ->> 'key' = v)) THEN
            RAISE EXCEPTION 'ck_rule_revision_variables: every variable is a declared input' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.restored_from_id IS NULL AND NOT EXISTS (
            SELECT 1 FROM public.platform_rule_golden_case WHERE revision_id = NEW.id) THEN
            RAISE EXCEPTION 'ck_rule_revision_golden_required: a rule without a golden case cannot be submitted' USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase11_rule_cycle(NEW.rule_id, NEW.inputs) THEN
            RAISE EXCEPTION 'ck_rule_revision_no_cycle: the rule would depend on itself (RULE_EXPRESSION_CYCLE)' USING ERRCODE = 'check_violation';
        END IF;
        -- who wrote a golden case is an author too (the cases are frozen from now on)
        FOR who IN SELECT DISTINCT w FROM public.platform_rule_golden_case c, jsonb_array_elements_text(c.author_ids) w
                    WHERE c.revision_id = NEW.id LOOP
            IF NOT NEW.author_ids ? who THEN
                NEW.author_ids := NEW.author_ids || to_jsonb(who);
            END IF;
        END LOOP;
    END IF;
    IF NEW.status = 'PUBLISHED' AND (TG_OP = 'INSERT' OR OLD.status <> 'PUBLISHED') THEN
        -- one publication at a time: two rules published together cannot close a cycle unseen
        PERFORM pg_advisory_xact_lock(hashtextextended('phase11.rule_publication', 0));
        IF public.phase11_rule_cycle(NEW.rule_id, NEW.inputs) THEN
            RAISE EXCEPTION 'ck_rule_revision_no_cycle: the rule would depend on itself (RULE_EXPRESSION_CYCLE)' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_rule_revision_h_content BEFORE INSERT OR UPDATE ON public.platform_rule_revision
    FOR EACH ROW EXECUTE FUNCTION phase11_rule_revision_guard();

CREATE FUNCTION phase11_golden_case_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- everybody who wrote on the case; the submission adds them to the authors of the rule (DEC-111)
    IF TG_OP = 'INSERT' THEN
        NEW.author_ids := jsonb_build_array(NEW.created_by_id::text);
        IF NEW.updated_by_id IS DISTINCT FROM NEW.created_by_id AND NEW.updated_by_id IS NOT NULL THEN
            NEW.author_ids := NEW.author_ids || to_jsonb(NEW.updated_by_id::text);
        END IF;
    ELSE
        NEW.author_ids := OLD.author_ids;
        IF NEW.updated_by_id IS NULL THEN
            RAISE EXCEPTION 'ck_rule_golden_case_editor: a change of a golden case names its editor' USING ERRCODE = 'check_violation';
        END IF;
        IF NOT NEW.author_ids ? NEW.updated_by_id::text THEN
            NEW.author_ids := NEW.author_ids || to_jsonb(NEW.updated_by_id::text);
        END IF;
    END IF;
    IF jsonb_typeof(NEW.inputs) <> 'object' OR EXISTS (SELECT 1 FROM jsonb_each(NEW.inputs) e
                WHERE e.key !~ '^[a-z][a-z0-9_]{2,63}$' OR jsonb_typeof(e.value) <> 'string' OR length(e.value #>> '{}') > 100) THEN
        RAISE EXCEPTION 'ck_rule_golden_case_inputs: inputs map a system key to a text of at most 100 characters' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_rule_golden_case_g_guard BEFORE INSERT OR UPDATE ON public.platform_rule_golden_case
    FOR EACH ROW EXECUTE FUNCTION phase11_golden_case_guard();

CREATE FUNCTION phase11_simulation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT row_version INTO NEW.revision_version FROM public.platform_rule_revision WHERE id = NEW.revision_id;
    END IF;
    IF jsonb_typeof(NEW.impacts) <> 'array' OR jsonb_array_length(NEW.impacts) > 16 OR EXISTS (
        SELECT 1 FROM jsonb_array_elements(NEW.impacts) i
         WHERE CASE WHEN jsonb_typeof(i) <> 'object' THEN true ELSE
            (i - ARRAY['domain', 'availability', 'unavailable_reason', 'affected_count', 'as_of']) <> '{}'::jsonb
            OR coalesce(i ->> 'domain', '') NOT IN ('ORDERS', 'PLANNING', 'WAREHOUSE', 'PRODUCTION', 'QUALITY', 'COSTING')
            OR coalesce(i ->> 'availability', '') NOT IN ('COMPUTED', 'NOT_AVAILABLE', 'DENIED')
            -- a figure exists exactly when it was computed (nothing is estimated)
            OR (i ->> 'availability' = 'COMPUTED') <> (coalesce(i ->> 'affected_count', '') ~ '^[0-9]{1,9}$')
            OR (i ->> 'availability' = 'COMPUTED') <> (i ->> 'as_of' IS NOT NULL)
            OR coalesce(i ->> 'as_of' !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]([.][0-9]{1,6})?Z$', false)
            OR coalesce(i ->> 'unavailable_reason' !~ '^[A-Z][A-Z0-9_]{1,63}$', false)
            OR (i ->> 'availability' <> 'COMPUTED' AND i ->> 'affected_count' IS NOT NULL) END) THEN
        RAISE EXCEPTION 'ck_rule_simulation_impacts: a figure only for a COMPUTED domain, with its time' USING ERRCODE = 'check_violation';
    END IF;
    BEGIN  -- the pattern above cannot count the days of a month
        PERFORM (i ->> 'as_of')::timestamptz FROM jsonb_array_elements(NEW.impacts) i;
    EXCEPTION WHEN data_exception THEN
        RAISE EXCEPTION 'ck_rule_simulation_impacts: as_of is not a real time' USING ERRCODE = 'check_violation';
    END;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_rule_simulation_guard BEFORE INSERT OR UPDATE ON public.platform_rule_simulation
    FOR EACH ROW EXECUTE FUNCTION phase11_simulation_guard();

-- ------------------------------------------------------------------------------------------ form layout
CREATE FUNCTION phase11_layout_fields_problem(p jsonb) RETURNS text
LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    f jsonb;
    problem text;
BEGIN
    IF jsonb_typeof(p) <> 'array' OR jsonb_array_length(p) > 200 THEN
        RETURN 'at most 200 fields';
    END IF;
    FOR f IN SELECT jsonb_array_elements(p) LOOP
        IF jsonb_typeof(f) <> 'object'
           OR (f - ARRAY['field_key', 'zone_key', 'display_order', 'required', 'required_if', 'access']) <> '{}'::jsonb
           OR coalesce(f ->> 'field_key', '') !~ '^[a-z][a-z0-9_]{2,63}$'
           OR coalesce(f ->> 'zone_key', '') !~ '^[a-z][a-z0-9_]{2,63}$'
           OR jsonb_typeof(f -> 'display_order') IS DISTINCT FROM 'number' OR (f ->> 'display_order') !~ '^[0-9]{1,3}$'
           OR (f ->> 'display_order')::integer NOT BETWEEN 1 AND 500
           OR jsonb_typeof(f -> 'required') IS DISTINCT FROM 'boolean'
           OR coalesce(f ->> 'access', '') NOT IN ('HIDDEN', 'READ_ONLY', 'EDITABLE') THEN
            RETURN 'a field entry is not well-formed';
        END IF;
        IF coalesce(jsonb_typeof(f -> 'required_if'), 'null') <> 'null' THEN
            problem := public.phase11_expr_problem(f -> 'required_if');
            IF problem IS NOT NULL THEN
                RETURN 'condition: ' || problem;
            END IF;
        END IF;
    END LOOP;
    IF (SELECT count(*) <> count(DISTINCT x ->> 'field_key') FROM jsonb_array_elements(p) x) THEN
        RETURN 'a field appears twice';
    END IF;
    RETURN NULL;
END;
$fn$;

CREATE FUNCTION phase11_layout_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    problem text;
    v_scope text;
    f jsonb;
    d record;
BEGIN
    IF TG_OP = 'INSERT' OR OLD.status = 'DRAFT' THEN
        problem := public.phase11_layout_fields_problem(NEW.fields);
        IF problem IS NOT NULL THEN
            RAISE EXCEPTION 'ck_form_layout_revision_fields: %', problem USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.status IN ('IN_REVIEW', 'PUBLISHED') AND (TG_OP = 'INSERT' OR OLD.status <> NEW.status) THEN
        SELECT entity_scope INTO v_scope FROM public.platform_form_layout WHERE id = NEW.layout_id;
        IF public.phase11_entity_table(v_scope) IS NULL THEN
            RAISE EXCEPTION 'ck_form_layout_revision_scope_ready: the form % has no table yet', v_scope USING ERRCODE = 'check_violation';
        END IF;
        FOR f IN SELECT jsonb_array_elements(NEW.fields) LOOP
            IF f ->> 'access' = 'HIDDEN' AND ((f ->> 'required')::boolean OR coalesce(jsonb_typeof(f -> 'required_if'), 'null') <> 'null') THEN
                RAISE EXCEPTION 'ck_form_layout_revision_hidden_required: % is mandatory but hidden', f ->> 'field_key' USING ERRCODE = 'check_violation';
            END IF;
            IF EXISTS (SELECT 1 FROM public.phase11_expr_variables(f -> 'required_if') v
                        WHERE v = f ->> 'field_key'
                           OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.fields) x WHERE x ->> 'field_key' = v)) THEN
                RAISE EXCEPTION 'ck_form_layout_revision_condition: the condition of % names other fields of the layout', f ->> 'field_key' USING ERRCODE = 'check_violation';
            END IF;
        END LOOP;
        -- FOR SHARE, all definitions and in one order: a retirement waits for this layout or this layout sees it
        FOR d IN SELECT k.field_key, k.status, k.entity_scope FROM public.platform_dynamic_field_definition k
                  WHERE k.field_key IN (SELECT x ->> 'field_key' FROM jsonb_array_elements(NEW.fields) x)
                  ORDER BY k.id FOR SHARE LOOP
            IF d.status <> 'PUBLISHED' OR d.entity_scope <> v_scope THEN
                RAISE EXCEPTION 'ck_form_layout_revision_field_published: % is not a published field of this form (LAYOUT_FIELD_NOT_PUBLISHED)', d.field_key
                    USING ERRCODE = 'check_violation';
            END IF;
        END LOOP;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_form_layout_revision_h_content BEFORE INSERT OR UPDATE ON public.platform_form_layout_revision
    FOR EACH ROW EXECUTE FUNCTION phase11_layout_revision_guard();

-- ------------------------------------------------------------------------------------------ dynamic fields
CREATE FUNCTION phase11_dynamic_field_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    who uuid;
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.author_ids := '[]'::jsonb;
    ELSE
        NEW.author_ids := OLD.author_ids;
        IF NEW.status = 'DRAFT' AND NEW.updated_by_id IS NULL
           AND (to_jsonb(NEW) - ARRAY['author_ids', 'updated_at', 'row_version', 'updated_by_id'])
               IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['author_ids', 'updated_at', 'row_version', 'updated_by_id']) THEN
            RAISE EXCEPTION 'ck_dynamic_field_editor: a change of the draft names its editor' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.status = 'RETIRED' AND OLD.status = 'PUBLISHED' AND EXISTS (
            SELECT 1 FROM public.platform_form_layout_revision r, jsonb_array_elements(r.fields) x
             WHERE r.status IN ('PUBLISHED', 'SUPERSEDED') AND x ->> 'field_key' = NEW.field_key
               AND ((x ->> 'required')::boolean OR coalesce(jsonb_typeof(x -> 'required_if'), 'null') <> 'null')
               AND NOT EXISTS (  -- a later layout of the form has taken over already
                    SELECT 1 FROM public.platform_form_layout_revision s
                     WHERE s.layout_id = r.layout_id AND s.published_at > r.published_at
                       AND s.effective_from <= statement_timestamp())) THEN
            RAISE EXCEPTION 'ck_dynamic_field_not_mandatory: % is mandatory in a layout in use; publish a layout without it first', NEW.field_key
                USING ERRCODE = 'check_violation';
        END IF;
        -- the condition of another field would name a retired field, and the duty it states would be lost
        IF NEW.status = 'RETIRED' AND OLD.status = 'PUBLISHED' AND EXISTS (
            SELECT 1 FROM public.platform_form_layout_revision r, jsonb_array_elements(r.fields) x,
                          public.phase11_expr_variables(x -> 'required_if') v
             WHERE r.status IN ('PUBLISHED', 'SUPERSEDED') AND v = NEW.field_key
               AND NOT EXISTS (  -- a later layout of the form has taken over already
                    SELECT 1 FROM public.platform_form_layout_revision s
                     WHERE s.layout_id = r.layout_id AND s.published_at > r.published_at
                       AND s.effective_from <= statement_timestamp())) THEN
            RAISE EXCEPTION 'ck_dynamic_field_not_in_condition: a condition of a layout in use reads %; publish a layout without it first', NEW.field_key
                USING ERRCODE = 'check_violation';
        END IF;
        IF OLD.status = 'DRAFT' THEN
            -- drafts of PHASE_01 have an empty list: creator and last editor are added here
            FOREACH who IN ARRAY ARRAY[OLD.created_by_id, OLD.updated_by_id]
                || CASE WHEN NEW.status = 'DRAFT' THEN NEW.updated_by_id END LOOP
                IF who IS NOT NULL AND NOT NEW.author_ids ? who::text THEN
                    NEW.author_ids := NEW.author_ids || to_jsonb(who::text);
                END IF;
            END LOOP;
        END IF;
    END IF;
    IF NEW.allowed_values IS NOT NULL AND (NOT public.phase11_text_array_ok(NEW.allowed_values, 200, '^\S(.{0,98}\S)?$')
        OR NEW.allowed_values = '[]'::jsonb) THEN
        RAISE EXCEPTION 'ck_dynamic_field_enum_list: enum values are 1 to 200 distinct short texts' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reference_scope IS NOT NULL AND public.phase11_entity_table(NEW.reference_scope) IS NULL THEN
        RAISE EXCEPTION 'ck_dynamic_field_reference_ready: % has no table to refer to', NEW.reference_scope USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.status = 'PUBLISHED' AND OLD.status = 'DRAFT' THEN
        IF public.phase11_entity_table(NEW.entity_scope) IS NULL THEN
            RAISE EXCEPTION 'ck_dynamic_field_scope_ready: the form % has no table yet', NEW.entity_scope USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.author_ids ? NEW.published_by_id::text THEN
            RAISE EXCEPTION 'ck_dynamic_field_published_by_other: an author or editor cannot publish the field (DEC-032)' USING ERRCODE = 'check_violation';
        END IF;
        IF (to_jsonb(NEW) - ARRAY['status', 'published_by_id', 'published_at', 'author_ids', 'updated_at', 'updated_by_id', 'row_version'])
           IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['status', 'published_by_id', 'published_at', 'author_ids', 'updated_at', 'updated_by_id', 'row_version']) THEN
            RAISE EXCEPTION 'ck_dynamic_field_publish_only: the publication does not change the field' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_dynamic_field_definition_g_guard BEFORE INSERT OR UPDATE ON public.platform_dynamic_field_definition
    FOR EACH ROW EXECUTE FUNCTION phase11_dynamic_field_guard();

CREATE FUNCTION phase11_value_set_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT public.phase11_entity_exists(NEW.entity_scope, NEW.entity_id) THEN
        RAISE EXCEPTION 'ck_dynamic_field_value_set_entity: no such % record', NEW.entity_scope USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_dynamic_field_value_set_guard BEFORE INSERT ON public.platform_dynamic_field_value_set
    FOR EACH ROW EXECUTE FUNCTION phase11_value_set_guard();

CREATE FUNCTION phase11_value_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d record;
    v_scope text;
BEGIN
    SELECT entity_scope INTO v_scope FROM public.platform_dynamic_field_value_set WHERE id = NEW.value_set_id;
    -- FOR SHARE: a retirement waits for this write or this write sees it
    SELECT field_key, entity_scope, datatype, status, allowed_values, reference_scope INTO d
      FROM public.platform_dynamic_field_definition WHERE id = NEW.field_id FOR SHARE;
    IF d.status <> 'PUBLISHED' OR d.entity_scope <> v_scope THEN
        RAISE EXCEPTION 'ck_dynamic_field_value_published: % is not a published field of %', d.field_key, v_scope USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.value IS NOT NULL AND (NOT public.phase11_canonical_ok(d.datatype, NEW.value)
        OR (d.datatype = 'ENUM' AND NOT d.allowed_values ? NEW.value)
        OR (d.datatype = 'REFERENCE' AND NOT public.phase11_entity_exists(d.reference_scope, NEW.value::uuid))) THEN
        RAISE EXCEPTION 'ck_dynamic_field_value_type: the value of % is not a valid %', d.field_key, d.datatype USING ERRCODE = 'check_violation';
    END IF;
    -- the version of the set moves with every value (and its row lock serialises the writers)
    UPDATE public.platform_dynamic_field_value_set
       SET updated_by_id = coalesce(NEW.updated_by_id, NEW.created_by_id) WHERE id = NEW.value_set_id;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_dynamic_field_value_guard BEFORE INSERT OR UPDATE ON public.platform_dynamic_field_value
    FOR EACH ROW EXECUTE FUNCTION phase11_value_guard();

-- ------------------------------------------------------------------------------------------ monitoring
CREATE FUNCTION phase11_health_sample_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT public.phase11_text_array_ok(NEW.reason_codes, 20, '^[A-Z][A-Z0-9_]{1,63}$') THEN
        RAISE EXCEPTION 'ck_health_sample_codes: at most 20 distinct codes, no text' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_health_sample_guard BEFORE INSERT ON public.platform_health_sample
    FOR EACH ROW EXECUTE FUNCTION phase11_health_sample_guard();

CREATE FUNCTION phase11_heartbeat_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF OLD.stopped_at IS NOT NULL OR NEW.last_seen_at < OLD.last_seen_at THEN
        RAISE EXCEPTION 'ck_runner_heartbeat_forward: a stopped runner sends no heartbeat and time only moves forward' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_runner_heartbeat_guard BEFORE UPDATE ON public.platform_runner_heartbeat
    FOR EACH ROW EXECUTE FUNCTION phase11_heartbeat_guard();

CREATE FUNCTION phase11_job_retry_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.retry_of_id IS DISTINCT FROM OLD.retry_of_id THEN
            RAISE EXCEPTION 'immutable_column: platform_job_run.retry_of_id cannot change' USING ERRCODE = 'restrict_violation';
        END IF;
    ELSIF NEW.retry_of_id IS NOT NULL THEN
        SELECT r.job_type, r.state, d.protected INTO p FROM public.platform_job_run r
          JOIN public.platform_job_definition d ON d.job_type = r.job_type WHERE r.id = NEW.retry_of_id;
        IF p.job_type IS DISTINCT FROM NEW.job_type OR p.state NOT IN ('FAILED', 'CANCELLED') OR p.protected THEN
            RAISE EXCEPTION 'ck_job_run_retry: a retry repeats a FAILED or CANCELLED run of the same, unprotected type (JOB_NOT_RETRYABLE)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_job_run_retry BEFORE INSERT OR UPDATE ON public.platform_job_run
    FOR EACH ROW EXECUTE FUNCTION phase11_job_retry_guard();

-- ------------------------------------------------------------------------------------------ AI
CREATE FUNCTION phase11_ai_gateway_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.state = 'ON' AND (TG_OP = 'INSERT' OR OLD.state <> 'ON') AND NOT EXISTS (SELECT 1 FROM public.platform_ai_budget) THEN
        RAISE EXCEPTION 'ck_ai_gateway_on_budget: the gateway needs a cost ceiling (AI_BUDGET_NOT_SET)' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.state = 'ON'
       AND (to_jsonb(NEW) - ARRAY['state', 'suspended_by_id', 'suspended_at', 'updated_at', 'row_version'])
           IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['state', 'suspended_by_id', 'suspended_at', 'updated_at', 'row_version']) THEN
        RAISE EXCEPTION 'ck_ai_gateway_stop_first: the configuration changes only while the gateway is not ON' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_gateway_guard BEFORE INSERT OR UPDATE ON public.platform_ai_gateway
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_gateway_guard();

CREATE FUNCTION phase11_ai_budget_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('phase11.ai_budget', 0));
    IF NEW.version_no <> 1 + coalesce((SELECT max(version_no) FROM public.platform_ai_budget), 0) THEN
        RAISE EXCEPTION 'uq_ai_budget_version: the next budget version is expected (VERSION_CONFLICT)' USING ERRCODE = 'unique_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_budget_guard BEFORE INSERT ON public.platform_ai_budget
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_budget_guard();

-- First day of the period of a day, and the first day after it. The Jalali month is the 33-year arithmetic of the
-- calendar module (product_identity/jalali.py); a test compares both day by day for 2020 to 2090.
CREATE FUNCTION phase11_ai_period(p_period text, p_calendar text, p_day date, OUT first_day date, OUT next_first date)
LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    probe date := p_day;
    starts date[] := '{}';
    n integer;
BEGIN
    IF p_period = 'DAY' THEN
        first_day := p_day;
        next_first := p_day + 1;
    ELSIF p_calendar = 'GREGORIAN' THEN
        first_day := date_trunc('month', p_day::timestamp)::date;
        next_first := (date_trunc('month', p_day::timestamp) + interval '1 month')::date;
    ELSE
        FOR i IN 1..2 LOOP
            n := ((probe - DATE '1600-03-20') % 12053) % 1461;  -- 33-year cycle, then 4-year cycle
            IF n >= 366 THEN
                n := (n - 1) % 365;
            END IF;
            starts := starts || (probe - (CASE WHEN n < 186 THEN n % 31 ELSE (n - 186) % 30 END));
            probe := starts[1] + 31;  -- always inside the next month
        END LOOP;
        first_day := starts[1];
        next_first := starts[2];
    END IF;
END;
$fn$;

-- Spent and reserved in the whole period of the day, days after it included; p_except = a row counted by the caller
CREATE FUNCTION phase11_ai_period_used(p_budget uuid, p_day date, p_except uuid) RETURNS numeric
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(u.spent_amount + u.reserved_amount), 0)
      FROM public.platform_ai_budget b
     CROSS JOIN LATERAL public.phase11_ai_period(b.period, b.month_calendar, p_day) p
      JOIN public.platform_ai_usage u ON u.currency = b.currency AND u.day >= p.first_day AND u.day < p.next_first
     WHERE b.id = p_budget AND u.id IS DISTINCT FROM p_except;
$fn$;

CREATE FUNCTION phase11_ai_today() RETURNS date
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date;
$fn$;

-- Cost lock order: usage row, gateway row, budget lock (this trigger runs with the usage row locked on UPDATE).
-- Reserving is limited; spending afterwards is always recorded, also above the ceiling.
CREATE FUNCTION phase11_ai_usage_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b record;
    col text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        FOREACH col IN ARRAY ARRAY['request_count', 'refused_count', 'failed_count', 'unreported_count', 'input_tokens', 'output_tokens', 'spent_amount'] LOOP
            IF (to_jsonb(NEW) ->> col)::numeric < (to_jsonb(OLD) ->> col)::numeric THEN
                RAISE EXCEPTION 'ck_ai_usage_only_grows: % cannot fall', col USING ERRCODE = 'restrict_violation';
            END IF;
        END LOOP;
        IF NEW.reserved_amount < OLD.reserved_amount AND NEW.reserved_amount < (
            SELECT coalesce(sum(reserved_amount), 0) FROM public.platform_ai_request WHERE usage_id = NEW.id AND state = 'RUNNING') THEN
            RAISE EXCEPTION 'ck_ai_usage_running: the reservation of a running question is not given back' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    -- the period follows from day and budget; nobody chooses or moves it
    SELECT p.first_day INTO b FROM public.platform_ai_budget x
     CROSS JOIN LATERAL public.phase11_ai_period(x.period, x.month_calendar, NEW.day) p WHERE x.id = NEW.budget_id;
    IF FOUND AND NEW.period_started_on <> b.first_day THEN
        RAISE EXCEPTION 'ck_ai_usage_period: the period start does not fit day and budget' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reserved_amount > (CASE WHEN TG_OP = 'UPDATE' THEN OLD.reserved_amount ELSE 0 END) THEN
        -- FOR SHARE: once a stop has committed, no reservation made next to it can still slip through
        PERFORM 1 FROM public.platform_ai_gateway WHERE id = 1 AND state = 'ON' FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'ck_ai_usage_gateway_on: nothing is reserved while the gateway is not ON (AI_GATEWAY_OFF)' USING ERRCODE = 'check_violation';
        END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended('phase11.ai_budget', 0));
        SELECT * INTO b FROM public.platform_ai_budget ORDER BY version_no DESC LIMIT 1;
        IF b.id IS DISTINCT FROM NEW.budget_id OR b.currency <> NEW.currency THEN
            RAISE EXCEPTION 'ck_ai_usage_current_budget: a reservation uses the newest budget and its currency' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.day <> public.phase11_ai_today() THEN
            RAISE EXCEPTION 'ck_ai_usage_today: a reservation is made for the current day' USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase11_ai_period_used(b.id, NEW.day, NEW.id) + NEW.spent_amount + NEW.reserved_amount > b.ceiling_amount THEN
            RAISE EXCEPTION 'ck_ai_usage_ceiling: the cost ceiling would be passed (AI_BUDGET_REACHED)' USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_usage_guard BEFORE INSERT OR UPDATE ON public.platform_ai_usage
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_usage_guard();

CREATE FUNCTION phase11_ai_title_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- TG_ARGV[0] = text column: written once, afterwards only deleted.
    -- One exception (11.7, DEC-137): a living title is sealed again with the key of a later month, so the key of
    -- its first month can be destroyed. Title and key change together, and nothing else of the row.
    IF TG_TABLE_NAME = 'platform_ai_conversation'
       AND (to_jsonb(NEW) ->> TG_ARGV[0]) <> (to_jsonb(OLD) ->> TG_ARGV[0])
       AND OLD.text_deleted_at IS NULL AND NEW.text_deleted_at IS NULL
       AND OLD.key_ref ~ '^ai-[0-9]{4}-(0[1-9]|1[0-2])$' AND NEW.key_ref ~ '^ai-[0-9]{4}-(0[1-9]|1[0-2])$'
       AND NEW.key_ref > OLD.key_ref COLLATE "C"
       AND (to_jsonb(NEW) - ARRAY[TG_ARGV[0], 'key_ref', 'updated_at', 'row_version'])
           = (to_jsonb(OLD) - ARRAY[TG_ARGV[0], 'key_ref', 'updated_at', 'row_version']) THEN
        RETURN NEW;
    END IF;
    IF (to_jsonb(NEW) -> TG_ARGV[0]) IS DISTINCT FROM (to_jsonb(OLD) -> TG_ARGV[0]) AND (to_jsonb(NEW) ->> TG_ARGV[0]) IS NOT NULL THEN
        RAISE EXCEPTION 'ck_ai_text_write_once: %.% can only be deleted', TG_TABLE_NAME, TG_ARGV[0] USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.key_ref <> OLD.key_ref AND (to_jsonb(NEW) ->> TG_ARGV[0]) IS NOT NULL THEN
        RAISE EXCEPTION 'ck_ai_text_write_once: %.key_ref stays with its text', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_conversation_text BEFORE UPDATE ON public.platform_ai_conversation
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_title_guard('title_ciphertext');
CREATE TRIGGER trg_platform_ai_action_proposal_text BEFORE UPDATE ON public.platform_ai_action_proposal
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_title_guard('text_ciphertext');

CREATE FUNCTION phase11_ai_request_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    g record;
    u record;
    b record;
    closed boolean;
BEGIN
    IF NEW.state = 'RUNNING' AND TG_OP = 'UPDATE' AND OLD.state <> 'RUNNING' THEN
        SELECT * INTO u FROM public.platform_ai_usage WHERE id = NEW.usage_id FOR NO KEY UPDATE;  -- first lock, see above
    END IF;
    IF NEW.state IN ('NEEDS_CONFIRMATION', 'QUEUED', 'RUNNING') AND (TG_OP = 'INSERT' OR NEW.state <> OLD.state) THEN
        SELECT state, provider_key INTO g FROM public.platform_ai_gateway WHERE id = 1 FOR SHARE;
        IF g.state IS DISTINCT FROM 'ON' THEN
            RAISE EXCEPTION 'ck_ai_request_gateway_on: no question is taken or sent while the gateway is not ON (AI_GATEWAY_OFF)' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state = 'RUNNING' AND NEW.provider_key IS DISTINCT FROM g.provider_key THEN
            RAISE EXCEPTION 'ck_ai_request_one_provider: only the provider of the gateway is called (P11-INV-14)' USING ERRCODE = 'check_violation';
        END IF;
        -- P11-INV-18: the call starts inside a real reservation; a missing usage or amount is refused by ck_ai_request_started
        IF NEW.state = 'RUNNING' AND NEW.usage_id IS NOT NULL AND NEW.reserved_amount > 0 THEN
            PERFORM pg_advisory_xact_lock(hashtextextended('phase11.ai_budget', 0));
            SELECT * INTO b FROM public.platform_ai_budget ORDER BY version_no DESC LIMIT 1;
            IF u.provider_key IS DISTINCT FROM g.provider_key OR u.budget_id IS DISTINCT FROM b.id
               OR u.currency IS DISTINCT FROM b.currency OR u.day IS DISTINCT FROM public.phase11_ai_today() THEN
                RAISE EXCEPTION 'ck_ai_request_usage_row: the cost row is not that of the provider, the newest budget with its currency, and today' USING ERRCODE = 'check_violation';
            END IF;
            IF NEW.reserved_amount + (SELECT coalesce(sum(reserved_amount), 0) FROM public.platform_ai_request
                                       WHERE usage_id = u.id AND state = 'RUNNING' AND id <> NEW.id) > u.reserved_amount THEN
                RAISE EXCEPTION 'ck_ai_request_reserved: the upper bound of the call is not reserved' USING ERRCODE = 'check_violation';
            END IF;
            IF public.phase11_ai_period_used(b.id, u.day, NULL) > b.ceiling_amount THEN
                RAISE EXCEPTION 'ck_ai_request_ceiling: the cost ceiling is reached (AI_BUDGET_REACHED)' USING ERRCODE = 'check_violation';
            END IF;
        END IF;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.answer_ciphertext IS NOT NULL THEN
            RAISE EXCEPTION 'ck_ai_request_text_write_once: a new request has no answer' USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN NEW;
    END IF;
    closed := OLD.state IN ('ANSWERED', 'REFUSED', 'FAILED', 'CANCELLED');
    -- what is sent is what was stored and shown (P11-INV-17); texts are only deleted afterwards
    IF (NEW.question_ciphertext IS NOT NULL AND NEW.question_ciphertext IS DISTINCT FROM OLD.question_ciphertext)
       OR (NEW.outbound_question_ciphertext IS NOT NULL AND NEW.outbound_question_ciphertext IS DISTINCT FROM OLD.outbound_question_ciphertext)
       OR (NEW.references_ciphertext IS NOT NULL AND NEW.references_ciphertext IS DISTINCT FROM OLD.references_ciphertext)
       OR (NEW.answer_ciphertext IS NOT NULL AND NEW.answer_ciphertext IS DISTINCT FROM OLD.answer_ciphertext
           AND NOT (OLD.state = 'RUNNING' AND NEW.state = 'ANSWERED'))
       OR (NEW.key_ref <> OLD.key_ref) THEN
        RAISE EXCEPTION 'ck_ai_request_text_write_once: a stored text can only be deleted' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.text_deleted_at IS NULL AND (
           (OLD.question_ciphertext IS NOT NULL AND NEW.question_ciphertext IS NULL)
        OR (OLD.outbound_question_ciphertext IS NOT NULL AND NEW.outbound_question_ciphertext IS NULL)
        OR (OLD.references_ciphertext IS NOT NULL AND NEW.references_ciphertext IS NULL)
        OR (OLD.answer_ciphertext IS NOT NULL AND NEW.answer_ciphertext IS NULL)) THEN
        RAISE EXCEPTION 'ck_ai_request_text_delete_all: texts are deleted together, with text_deleted_at' USING ERRCODE = 'restrict_violation';
    END IF;
    -- a finished request changes only by settling its cost and deleting its texts
    IF closed AND (to_jsonb(NEW) - ARRAY['question_ciphertext', 'outbound_question_ciphertext', 'references_ciphertext', 'answer_ciphertext',
                                         'text_deleted_at', 'charged_amount', 'input_tokens', 'output_tokens', 'updated_at', 'row_version'])
           IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['question_ciphertext', 'outbound_question_ciphertext', 'references_ciphertext', 'answer_ciphertext',
                                         'text_deleted_at', 'charged_amount', 'input_tokens', 'output_tokens', 'updated_at', 'row_version']) THEN
        RAISE EXCEPTION 'terminal_immutable: a finished AI request cannot change' USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.state = 'NEEDS_CONFIRMATION' AND NEW.state = 'QUEUED' AND NEW.confirmed_at IS NULL THEN
        RAISE EXCEPTION 'ck_ai_request_confirmed: the user confirms the changed text first' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.state = 'ANSWERED' AND OLD.state <> 'ANSWERED' AND NOT EXISTS (
        SELECT 1 FROM public.platform_ai_source_reference WHERE request_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_ai_request_has_source: an answer without a source is refused (P11-INV-07, NO_SOURCE)' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_request_guard BEFORE INSERT OR UPDATE ON public.platform_ai_request
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_request_guard();

-- the placeholders and the notes of an answer go with its text
CREATE FUNCTION phase11_ai_request_text_deleted() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    DELETE FROM public.platform_ai_pseudonym WHERE request_id = NEW.id;
    UPDATE public.platform_ai_action_proposal SET text_ciphertext = NULL, text_deleted_at = NEW.text_deleted_at
     WHERE request_id = NEW.id AND text_deleted_at IS NULL;
    RETURN NULL;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_request_text_deleted AFTER UPDATE ON public.platform_ai_request
    FOR EACH ROW WHEN (OLD.text_deleted_at IS NULL AND NEW.text_deleted_at IS NOT NULL)
    EXECUTE FUNCTION phase11_ai_request_text_deleted();

-- field names that may be sent, per tool (OUTBOUND_FIELDS)
CREATE FUNCTION phase11_ai_outbound_fields() RETURNS jsonb
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT '@@OUTBOUND@@'::jsonb;
$fn$;

-- TG_ARGV = request states in which a row of this table may be added
CREATE FUNCTION phase11_ai_child_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    n jsonb := to_jsonb(NEW);
BEGIN
    SELECT state, text_deleted_at INTO r FROM public.platform_ai_request WHERE id = NEW.request_id FOR SHARE;
    IF NOT (r.state = ANY (TG_ARGV)) OR r.text_deleted_at IS NOT NULL THEN
        RAISE EXCEPTION 'ck_%_request_open: no row is added while the request is %', TG_TABLE_NAME, r.state USING ERRCODE = 'check_violation';
    END IF;
    IF TG_TABLE_NAME = 'platform_ai_tool_call' AND (NOT public.phase11_text_array_ok(n -> 'fields_sent', 50, '.')
        OR (n ->> 'outcome' = 'RETURNED' AND NOT coalesce(n -> 'fields_sent' <@ (public.phase11_ai_outbound_fields() -> (n ->> 'tool_key')), false))) THEN
        RAISE EXCEPTION 'ck_ai_tool_call_field_names: only field names approved for this tool (DEC-110), each once' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_TABLE_NAME = 'platform_ai_source_reference' AND NOT EXISTS (
        SELECT 1 FROM public.platform_ai_tool_call
         WHERE id = (n ->> 'tool_call_id')::uuid AND request_id = NEW.request_id AND outcome = 'RETURNED') THEN
        RAISE EXCEPTION 'ck_ai_source_reference_returned: a source comes from a tool that returned data in the same request' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_platform_ai_tool_call_guard BEFORE INSERT ON public.platform_ai_tool_call
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_child_guard('RUNNING');
CREATE TRIGGER trg_platform_ai_source_reference_guard BEFORE INSERT ON public.platform_ai_source_reference
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_child_guard('RUNNING');
CREATE TRIGGER trg_platform_ai_pseudonym_guard BEFORE INSERT ON public.platform_ai_pseudonym
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_child_guard('NEEDS_CONFIRMATION', 'QUEUED', 'RUNNING');
CREATE TRIGGER trg_platform_ai_action_proposal_guard BEFORE INSERT ON public.platform_ai_action_proposal
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_child_guard('ANSWERED');

CREATE FUNCTION phase11_ai_pseudonym_keep() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'DELETE' AND EXISTS (
        SELECT 1 FROM public.platform_ai_request WHERE id = OLD.request_id AND text_deleted_at IS NOT NULL) THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'ck_ai_pseudonym_with_text: a placeholder never changes and is deleted only with the text' USING ERRCODE = 'restrict_violation';
END;
$fn$;
CREATE TRIGGER trg_platform_ai_pseudonym_keep BEFORE UPDATE OR DELETE ON public.platform_ai_pseudonym
    FOR EACH ROW EXECUTE FUNCTION phase11_ai_pseudonym_keep();
""".replace("@@OUTBOUND@@", json.dumps(OUTBOUND_FIELDS))

_TRIGGERS_OF_FUNCTIONS = (
    ("trg_platform_ai_pseudonym_keep", "platform_ai_pseudonym"),
    ("trg_platform_ai_action_proposal_guard", "platform_ai_action_proposal"),
    ("trg_platform_ai_pseudonym_guard", "platform_ai_pseudonym"),
    ("trg_platform_ai_source_reference_guard", "platform_ai_source_reference"),
    ("trg_platform_ai_tool_call_guard", "platform_ai_tool_call"),
    ("trg_platform_ai_request_text_deleted", "platform_ai_request"),
    ("trg_platform_ai_request_guard", "platform_ai_request"),
    ("trg_platform_ai_action_proposal_text", "platform_ai_action_proposal"),
    ("trg_platform_ai_conversation_text", "platform_ai_conversation"),
    ("trg_platform_ai_usage_guard", "platform_ai_usage"),
    ("trg_platform_ai_budget_guard", "platform_ai_budget"),
    ("trg_platform_ai_gateway_guard", "platform_ai_gateway"),
    ("trg_platform_job_run_retry", "platform_job_run"),
    ("trg_platform_runner_heartbeat_guard", "platform_runner_heartbeat"),
    ("trg_platform_health_sample_guard", "platform_health_sample"),
    ("trg_platform_dynamic_field_value_guard", "platform_dynamic_field_value"),
    ("trg_platform_dynamic_field_value_set_guard", "platform_dynamic_field_value_set"),
    ("trg_platform_dynamic_field_definition_g_guard", "platform_dynamic_field_definition"),
    ("trg_platform_form_layout_revision_h_content", "platform_form_layout_revision"),
    ("trg_platform_rule_simulation_guard", "platform_rule_simulation"),
    ("trg_platform_rule_golden_case_g_guard", "platform_rule_golden_case"),
    ("trg_platform_rule_revision_h_content", "platform_rule_revision"),
    ("trg_platform_form_layout_revision_g_guard", "platform_form_layout_revision"),
    ("trg_platform_rule_revision_g_guard", "platform_rule_revision"),
)
_FUNCTIONS = (
    "phase11_ai_pseudonym_keep()",
    "phase11_ai_child_guard()",
    "phase11_ai_outbound_fields()",
    "phase11_ai_request_text_deleted()",
    "phase11_ai_request_guard()",
    "phase11_ai_title_guard()",
    "phase11_ai_usage_guard()",
    "phase11_ai_today()",
    "phase11_ai_period_used(uuid, date, uuid)",
    "phase11_ai_period(text, text, date)",
    "phase11_ai_budget_guard()",
    "phase11_ai_gateway_guard()",
    "phase11_job_retry_guard()",
    "phase11_heartbeat_guard()",
    "phase11_health_sample_guard()",
    "phase11_value_guard()",
    "phase11_value_set_guard()",
    "phase11_dynamic_field_guard()",
    "phase11_layout_revision_guard()",
    "phase11_layout_fields_problem(jsonb)",
    "phase11_simulation_guard()",
    "phase11_golden_case_guard()",
    "phase11_rule_revision_guard()",
    "phase11_rule_cycle(uuid, jsonb)",
    "phase11_revision_guard()",
    "phase11_inputs_ok(jsonb)",
    "phase11_expr_variables(jsonb)",
    "phase11_expr_problem(jsonb, integer)",
    "phase11_entity_exists(text, uuid)",
    "phase11_entity_table(text)",
    "phase11_canonical_ok(text, text)",
    "phase11_text_array_ok(jsonb, integer, text)",
    "phase11_set_once()",
)
FUNCTIONS_REVERSE_SQL = "\n".join(
    [f"DROP TRIGGER IF EXISTS {n} ON public.{t};" for n, t in _TRIGGERS_OF_FUNCTIONS]
    + [f"DROP FUNCTION IF EXISTS {f};" for f in _FUNCTIONS]
)
GENERIC_FWD, GENERIC_REV = _generic_sql()

# new foreign keys of two existing tables (the other names there belong to 0009 and stay)
ALTERED_FKS = {
    ("platform_dynamic_field_definition", "published_by_id"),
    ("platform_dynamic_field_definition", "retired_by_id"),
    ("platform_job_run", "retry_of_id"),
}


def _mine(table: str, cols: list[str]) -> bool:
    return table in PHASE11_TABLES or (len(cols) == 1 and (table, cols[0]) in ALTERED_FKS)


def _name(prefix: str, table: str, cols: list[str], suffix: str = "") -> str:
    # platform_ is dropped as in 0009 (fk_job_run__requested_by_id)
    return str(_p04._conventional(prefix, table.removeprefix("platform_"), cols, suffix))


_ALL = [*PHASE11_TABLES, "platform_dynamic_field_definition", "platform_job_run"]


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [_ALL])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")) or not _mine(table, list(cols)):
                continue
            new = _name("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(new)}"
            )
            cur.execute(
                f"COMMENT ON CONSTRAINT {_p04._q(new)} ON public.{_p04._q(table)} "
                f"IS {_p04._lit(_p04.COMMENT_PREFIX + conname)}"
            )


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [_ALL])
        for conname, table, _contype, cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX) and _mine(table, list(cols)):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1101_phase11_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
