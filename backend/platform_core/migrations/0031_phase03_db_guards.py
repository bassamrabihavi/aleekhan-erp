"""PHASE_03 / 03.2 database guards (reversible). Design: docs/db/ERD.md section 8 "PHASE_03 guards".

Defence in depth under the 03.3 engine: the database refuses states the decisions forbid, even if application code
is wrong. Same conventions as 0008 / 0020: fixed ``search_path``, tables qualified with ``public.``,
immutability / append-only -> SQLSTATE 23001 (restrict_violation), invariant -> 23514 (check_violation); the rule
name is always in the message. Generic functions of 0002/0008 are reused (``platform_touch_row``,
``platform_bump_row``, ``platform_reject_mutation``, ``platform_reject_terminal_update``,
``platform_immutable_columns``).

1. Row version / ``updated_at`` on every mutable table; no DELETE on any PHASE_03 business table (history is never
   removed). Append-only: cliche conflict variants, supply follow-ups and promises, toolroom receipts, movements,
   inspections, Commercial artwork approvals. Immutable key columns per table. Terminal states immutable.
2. Lifecycles (``phase03_state_guard``: allowed edges listed per table, STATE_TRANSITIONS section 6). Content of a
   revision / rule / ECR / package frozen after DRAFT (``phase03_frozen_content``; ENG-03, INV-03-03); legacy
   tracker rows frozen except the duplicate flag (DEC-007).
3. DXF (DEC-029): an artifact is a CLEAN document revision with the same SHA-256; style revision and purpose are
   fixed once it leaves REGISTERED. Extraction runs: hash of the artifact; candidates only while the run is
   RUNNING; SUCCEEDED counts its candidates; a FAILED / CANCELLED run has none (T12); rule ``LEGACY_ACI1_V1``
   groups have more than 2 members (C-77). A candidate's bbox unit is the artifact's unit (never assumed).
4. Die codes (DEC-008): a system code needs an ACTIVE rule revision with the same prefix (``RULE_NOT_APPROVED``),
   the product-type segment of that rule for the product's type and the product's number; the die link is set
   once. Type segments change only while their rule is DRAFT.
5. Tools: the current revision of a die / cliche / jig / skiving plan is an APPROVED revision of that tool; a
   revision's DXF has the matching purpose; a skiving revision is submitted with at least one region, regions
   change only while DRAFT. Cliche code changes only while DISPUTED (DEC-009 "new distinct code"); conflict
   variants are DISPUTED cliches of the same code; customer approval of a revision follows the Commercial record.
6. DEC-009 usage block: a DISPUTED cliche cannot enter a technical package (item insert / submit) or a tool
   fabrication request. DEC-063: a technical package can never reach RELEASED in PHASE_03 (``RULE_NOT_APPROVED``,
   dependency PHASE_04).
7. Fabrication (SUP-01..05): the request names an APPROVED revision of its tool; counts only grow; promises are
   numbered without gaps. Toolroom (DEC-064, ENG-05, DIE-05): receipts stay within the request quantity; **deferred
   constraint trigger**: at COMMIT a receipt has exactly its copies (quarantined ones QUARANTINED), each with its
   RECEIVE movement (no double count). Every change of a copy's condition / place / serial is backed by a new
   movement of that copy with the same values; leaving MISSING or QUARANTINED needs an INSPECTION movement; the
   movement ledger is contiguous and starts from the copy's current state.
8. Commercial artwork approval: only for an engineering-APPROVED revision waiting for Commercial; the decider is
   not the engineering approver (C-88).
9. Every Django-generated FK name of the PHASE_03 tables gets the ``fk_`` convention (exactly reversible, same
   mechanism as 0009 / 0020).

Frozen data: this file must not import application code.
"""

import hashlib
from typing import Any

from django.db import migrations

REVISIONS = (
    "engineering_die_revision",
    "engineering_cliche_revision",
    "engineering_jig_revision",
    "engineering_skiving_revision",
)
TOUCH = (
    "engineering_dxf_artifact",
    "engineering_dxf_extraction_run",
    "engineering_die_candidate",
    "engineering_die",
    *REVISIONS,
    "engineering_die_compatibility",
    "engineering_die_code_rule_revision",
    "engineering_die_code_type_segment",
    "engineering_die_code",
    "engineering_die_tracker_entry",
    "engineering_die_tracker_link",
    "engineering_cliche",
    "engineering_cliche_conflict",
    "engineering_jig",
    "engineering_skiving_plan",
    "engineering_change_request",
    "engineering_technical_package",
    "engineering_tool_fabrication_request",
    "toolroom_location",
    "toolroom_tool_instance",
)
BUMP = ("engineering_tool_location_projection",)
APPEND_ONLY = (
    "engineering_cliche_conflict_variant",
    "supply_fabrication_follow_up",
    "supply_supplier_promise",
    "toolroom_tool_receipt",
    "toolroom_tool_movement",
    "toolroom_tool_inspection",
    "commercial_cliche_artwork_approval",
)
# DELETE guarded by their own trigger while the parent is DRAFT: type segments, skiving regions, package items
NO_DELETE = tuple(t for t in TOUCH if t != "engineering_die_code_type_segment")
TERMINAL = {
    "engineering_dxf_artifact": ("status", "SUPERSEDED", "REJECTED"),
    "engineering_dxf_extraction_run": ("state", "SUCCEEDED", "FAILED", "CANCELLED"),
    "engineering_die_candidate": ("status", "REJECTED", "TOOL_READY"),
    "engineering_die": ("status", "RETIRED"),
    **{t: ("status", "REJECTED", "SUPERSEDED") for t in REVISIONS},
    "engineering_die_compatibility": ("status", "REJECTED", "WITHDRAWN"),
    "engineering_die_code_rule_revision": ("status", "RETIRED"),
    "engineering_die_code": ("status", "CANCELLED"),
    "engineering_die_tracker_link": ("status", "REJECTED", "REVOKED"),
    "engineering_cliche": ("status", "RETIRED"),
    "engineering_cliche_conflict": ("status", "RESOLVED", "DISMISSED"),
    "engineering_jig": ("status", "RETIRED"),
    "engineering_skiving_plan": ("status", "RETIRED"),
    "engineering_change_request": ("status", "REJECTED", "WITHDRAWN", "IMPLEMENTED"),
    "engineering_technical_package": ("status", "REJECTED", "SUPERSEDED"),
    "engineering_tool_fabrication_request": ("status", "READY_FOR_USE", "CANCELLED"),
    "toolroom_tool_instance": ("condition", "SCRAPPED"),
}
_REV_KEY = ("id", "revision_no", "parent_revision_id", "created_by_id")
_TOOL_REF = ("tool_kind", "tool_id", "die_id", "cliche_id", "jig_id", "skiving_plan_id")
IMMUTABLE = {
    "engineering_dxf_artifact": (
        "id",
        "document_revision_id",
        "sha256",
        "insunits_code",
        "source_unit",
        "created_by_id",
    ),
    "engineering_dxf_extraction_run": (
        "id",
        "dxf_artifact_id",
        "source_sha256",
        "rule_version",
        "parser_version",
        "created_by_id",
    ),
    "engineering_die_candidate": (
        "id",
        "extraction_run_id",
        "group_index",
        "source_entity_handles",
        "source_aci_color",
        "source_layer",
        "geometry_types",
        "member_count",
        "bbox_min_x",
        "bbox_min_y",
        "bbox_max_x",
        "bbox_max_y",
        "bbox_unit",
        "extracted_text_raw",
        "candidate_name_normalized",
        "warnings",
    ),
    "engineering_die": ("id", "provenance_kind", "import_batch_id", "staging_row_id", "created_by_id"),
    "engineering_die_revision": (*_REV_KEY, "die_id"),
    "engineering_cliche_revision": (*_REV_KEY, "cliche_id"),
    "engineering_jig_revision": (*_REV_KEY, "jig_id"),
    "engineering_skiving_revision": (*_REV_KEY, "skiving_plan_id"),
    "engineering_die_compatibility": (
        "id",
        "die_id",
        "product_id",
        "style_id",
        "style_revision_id",
        "created_by_id",
    ),
    "engineering_die_code_rule_revision": ("id", "code_namespace", "revision_no", "created_by_id"),
    "engineering_die_code_type_segment": ("id", "rule_revision_id"),
    "engineering_die_code": (
        "id",
        "code",
        "code_namespace",
        "rule_revision_id",
        "product_id",
        "material",
        "name_key",
        "prefix_segment",
        "type_segment",
        "product_segment",
        "material_segment",
        "seq_segment",
        "legacy_exception",
        "legacy_exception_reason",
        "issue_idempotency_key",
        "issued_by_id",
        "issued_at",
        "provenance_kind",
        "import_batch_id",
        "staging_row_id",
    ),
    "engineering_die_tracker_link": (
        "id",
        "tracker_entry_id",
        "die_id",
        "basis",
        "suggested_by_system",
        "created_by_id",
    ),
    "engineering_cliche": ("id", "provenance_kind", "import_batch_id", "staging_row_id", "created_by_id"),
    "engineering_cliche_conflict": (
        "id",
        "cliche_code",
        "kind",
        "raised_by_system",
        "import_batch_id",
        "created_by_id",
    ),
    "engineering_jig": ("id", "style_revision_id", "created_by_id"),
    "engineering_skiving_plan": ("id", "style_revision_id", "created_by_id"),
    "engineering_change_request": ("id", "change_no", "target_kind", "target_id", "created_by_id"),
    "engineering_technical_package": (
        "id",
        "package_no",
        "style_revision_id",
        "revision_no",
        "parent_package_id",
        "created_by_id",
    ),
    "engineering_tool_fabrication_request": (
        "id",
        "request_no",
        *_TOOL_REF,
        "die_revision_id",
        "cliche_revision_id",
        "jig_revision_id",
        "skiving_revision_id",
        "need_type",
        "quantity",
        "create_idempotency_key",
        "created_by_id",
    ),
    "toolroom_location": ("id", "code"),
    "toolroom_tool_instance": ("id", *_TOOL_REF, "receipt_id", "received_condition", "created_by_id"),
    "engineering_tool_location_projection": ("id", "tool_kind", "tool_id"),
}
_REV_EDGES = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
_TOOL_EDGES = (
    ">DRAFT",
    "DRAFT>ACTIVE",
    "DRAFT>RETIRED",
    "ACTIVE>REVIEW_REQUIRED",
    "REVIEW_REQUIRED>ACTIVE",
    "ACTIVE>RETIRED",
    "REVIEW_REQUIRED>RETIRED",
)
# (table, column) -> allowed edges; ">X" = allowed initial state (STATE_TRANSITIONS section 6)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("engineering_dxf_artifact", "status"): (
        ">REGISTERED",
        "REGISTERED>CURRENT_APPROVED",
        "REGISTERED>REJECTED",
        "CURRENT_APPROVED>SUPERSEDED",
    ),
    ("engineering_dxf_extraction_run", "state"): (
        ">QUEUED",
        "QUEUED>RUNNING",
        "QUEUED>FAILED",
        "QUEUED>CANCELLED",
        "RUNNING>SUCCEEDED",
        "RUNNING>FAILED",
        "RUNNING>CANCELLED",
    ),
    ("engineering_die_candidate", "status"): (
        ">EXTRACTED",
        "EXTRACTED>REJECTED",
        "EXTRACTED>NEEDS_INFO",
        "EXTRACTED>TRIAGED",
        "NEEDS_INFO>REJECTED",
        "NEEDS_INFO>TRIAGED",
        "TRIAGED>LINKED_TO_TRACKER",
        "LINKED_TO_TRACKER>CODE_PENDING",
        "CODE_PENDING>ERP_MATCHED",
        "ERP_MATCHED>ENGINEERING_APPROVED",
        "ENGINEERING_APPROVED>TOOL_READY",
    ),
    ("engineering_die", "status"): (
        ">DRAFT",
        ">ACTIVE",
        ">DISPUTED",
        "DRAFT>ACTIVE",
        "DRAFT>RETIRED",
        "ACTIVE>RETIRED",
        "DISPUTED>ACTIVE",
        "DISPUTED>RETIRED",
    ),
    **{(t, "status"): _REV_EDGES for t in REVISIONS},
    ("engineering_cliche_revision", "customer_approval"): (
        ">NOT_REQUESTED",
        "NOT_REQUESTED>PENDING",
        "PENDING>APPROVED",
        "PENDING>REJECTED",
    ),
    ("engineering_die_compatibility", "status"): (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "PROPOSED>WITHDRAWN",
        "APPROVED>WITHDRAWN",
    ),
    ("engineering_die_code_rule_revision", "status"): (
        ">DRAFT",
        "DRAFT>ACTIVE",
        "DRAFT>RETIRED",
        "ACTIVE>RETIRED",
    ),
    ("engineering_die_code", "status"): (
        ">RESERVED",
        ">LEGACY",
        ">DISPUTED",
        "RESERVED>CONFIRMED",
        "RESERVED>CANCELLED",
        "LEGACY>DISPUTED",
        "DISPUTED>LEGACY",
    ),
    ("engineering_die_tracker_link", "status"): (
        ">SUGGESTED",
        "SUGGESTED>CONFIRMED",
        "SUGGESTED>REJECTED",
        "CONFIRMED>REVOKED",
    ),
    ("engineering_cliche", "status"): (
        ">IMPORTED_UNVERIFIED",
        ">DISPUTED",
        ">DRAFT",
        "IMPORTED_UNVERIFIED>DISPUTED",
        "IMPORTED_UNVERIFIED>ACTIVE",
        "IMPORTED_UNVERIFIED>RETIRED",
        "DISPUTED>IMPORTED_UNVERIFIED",
        "DISPUTED>ACTIVE",
        "DISPUTED>RETIRED",
        "DRAFT>ACTIVE",
        "DRAFT>RETIRED",
        "ACTIVE>RETIRED",
    ),
    ("engineering_cliche_conflict", "status"): (">OPEN", "OPEN>RESOLVED", "OPEN>DISMISSED"),
    ("engineering_jig", "status"): _TOOL_EDGES,
    ("engineering_skiving_plan", "status"): _TOOL_EDGES,
    ("engineering_change_request", "status"): (
        ">DRAFT",
        "DRAFT>SUBMITTED",
        "DRAFT>WITHDRAWN",
        "SUBMITTED>WITHDRAWN",
        "SUBMITTED>APPROVED",
        "SUBMITTED>REJECTED",
        "APPROVED>IMPLEMENTED",
    ),
    ("engineering_technical_package", "status"): (
        ">DRAFT",
        "DRAFT>UNDER_REVIEW",
        "UNDER_REVIEW>APPROVED",
        "UNDER_REVIEW>REJECTED",
        "APPROVED>RELEASED",  # refused by the release guard until PHASE_04 (DEC-063)
        "RELEASED>SUPERSEDED",
    ),
    ("engineering_tool_fabrication_request", "status"): (
        ">NEED_DRAFT",
        "NEED_DRAFT>NEED_APPROVED",
        "NEED_APPROVED>IN_SUPPLY",
        "IN_SUPPLY>IN_FABRICATION",
        "IN_FABRICATION>READY_ANNOUNCED",
        "IN_FABRICATION>PARTIALLY_RECEIVED",
        "IN_FABRICATION>RECEIVED",
        "READY_ANNOUNCED>PARTIALLY_RECEIVED",
        "READY_ANNOUNCED>RECEIVED",
        "PARTIALLY_RECEIVED>RECEIVED",
        "RECEIVED>READY_FOR_USE",
        "NEED_DRAFT>CANCELLED",
        "NEED_APPROVED>CANCELLED",
        "IN_SUPPLY>CANCELLED",
        "IN_FABRICATION>CANCELLED",
        "READY_ANNOUNCED>CANCELLED",
    ),
    ("toolroom_location", "status"): (">ACTIVE", "ACTIVE>INACTIVE", "INACTIVE>ACTIVE"),
    ("toolroom_tool_instance", "condition"): (
        ">AVAILABLE",
        ">QUARANTINED",
        "QUARANTINED>AVAILABLE",
        "QUARANTINED>UNDER_REPAIR",
        "QUARANTINED>SCRAPPED",
        "QUARANTINED>MISSING",
        "AVAILABLE>ISSUED",
        "AVAILABLE>UNDER_REPAIR",
        "AVAILABLE>MISSING",
        "AVAILABLE>SCRAPPED",
        "ISSUED>AVAILABLE",
        "ISSUED>UNDER_REPAIR",
        "ISSUED>MISSING",
        "UNDER_REPAIR>AVAILABLE",
        "UNDER_REPAIR>SCRAPPED",
        "UNDER_REPAIR>MISSING",
        "MISSING>AVAILABLE",
        "MISSING>UNDER_REPAIR",
        "MISSING>SCRAPPED",
    ),
}
_VOL = ("updated_at", "updated_by_id", "row_version")
_REV_VOL = (
    "status",
    "submitted_by_id",
    "submitted_at",
    "decided_by_id",
    "decided_at",
    "decision_reason",
    *_VOL,
)
# table -> (state column or '-' = always frozen, comma list of open states, volatile columns)
FROZEN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "engineering_die_revision": ("status", "DRAFT", _REV_VOL),
    "engineering_cliche_revision": ("status", "DRAFT", (*_REV_VOL, "customer_approval")),
    "engineering_jig_revision": ("status", "DRAFT", _REV_VOL),
    "engineering_skiving_revision": ("status", "DRAFT", _REV_VOL),
    "engineering_die_code_rule_revision": (
        "status",
        "DRAFT",
        ("status", "activated_by_id", "activated_at", "retired_at", *_VOL),
    ),
    "engineering_change_request": (
        "status",
        "DRAFT",
        (
            "status",
            "decided_by_id",
            "decided_at",
            "decision_reason",
            "implemented_ref_id",
            "implemented_at",
            *_VOL,
        ),
    ),
    "engineering_technical_package": (
        "status",
        "DRAFT",
        (
            "status",
            "submitted_at",
            "decided_by_id",
            "decided_at",
            "decision_reason",
            "released_by_id",
            "released_at",
            *_VOL,
        ),
    ),
    "engineering_die_tracker_entry": ("-", "", ("is_duplicate_code", *_VOL)),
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
        suffix = "" if col in ("status", "state", "condition") else f"_{col}"
        add(f"trg_{t}_c_lifecycle{suffix}", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({args})")
    for t, (col, open_states, volatile) in FROZEN.items():
        args = ", ".join(f"'{a}'" for a in (col, open_states, *volatile))
        add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", f"phase03_frozen_content({args})")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- TG_ARGV[0] = state column, TG_ARGV[1..] = allowed edges 'FROM>TO' and allowed initial states '>TO'.
CREATE FUNCTION phase03_state_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    col text := TG_ARGV[0];
    edges text[] := TG_ARGV[1:TG_NARGS - 1];
    o text;
    n text := to_jsonb(NEW) ->> TG_ARGV[0];
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT (('>' || n) = ANY (edges)) THEN
            RAISE EXCEPTION 'ck_%_lifecycle: %.% cannot start as %', TG_TABLE_NAME, TG_TABLE_NAME, col, n
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    o := to_jsonb(OLD) ->> col;
    IF n IS DISTINCT FROM o AND NOT ((o || '>' || n) = ANY (edges)) THEN
        RAISE EXCEPTION 'ck_%_lifecycle: %.% % -> % is not allowed', TG_TABLE_NAME, TG_TABLE_NAME, col, o, n
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV[0] = state column ('-' = always frozen), TG_ARGV[1] = comma list of states in which the content may
-- change, TG_ARGV[2..] = columns that may change in any state (state, decision, bookkeeping columns).
CREATE FUNCTION phase03_frozen_content() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    volatile_cols text[] := TG_ARGV[2:TG_NARGS - 1];
    old_state text;
BEGIN
    IF TG_ARGV[0] <> '-' THEN
        old_state := to_jsonb(OLD) ->> TG_ARGV[0];
        IF old_state = ANY (string_to_array(TG_ARGV[1], ',')) THEN
            RETURN NEW;
        END IF;
    END IF;
    IF (to_jsonb(NEW) - volatile_cols) IS DISTINCT FROM (to_jsonb(OLD) - volatile_cols) THEN
        RAISE EXCEPTION 'ck_%_frozen: the content of a % row cannot change (new revision / change request instead)',
            TG_TABLE_NAME, coalesce(old_state, 'read-only')
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV pairs (column, purpose): every non-NULL DXF reference has the given purpose.
CREATE FUNCTION phase03_dxf_purpose_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i int := 0;
    ref uuid;
    p text;
BEGIN
    WHILE i < TG_NARGS LOOP
        ref := (to_jsonb(NEW) ->> TG_ARGV[i])::uuid;
        IF ref IS NOT NULL THEN
            SELECT purpose INTO p FROM public.engineering_dxf_artifact WHERE id = ref;
            IF p IS DISTINCT FROM TG_ARGV[i + 1] THEN
                RAISE EXCEPTION 'ck_%_dxf_purpose: % must reference a % DXF artifact (found %)', TG_TABLE_NAME,
                    TG_ARGV[i], TG_ARGV[i + 1], p USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        i := i + 2;
    END LOOP;
    RETURN NEW;
END;
$fn$;

-- TG_ARGV[0] = revision table, TG_ARGV[1] = owner column of the revision: the current revision of a tool is an
-- APPROVED revision of that tool (checked when the pointer changes).
CREATE FUNCTION phase03_current_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    ok boolean;
BEGIN
    IF NEW.current_revision_id IS NULL
       OR (TG_OP = 'UPDATE' AND NEW.current_revision_id IS NOT DISTINCT FROM OLD.current_revision_id) THEN
        RETURN NEW;
    END IF;
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM public.%I WHERE id = $1 AND %I = $2 AND status = ''APPROVED'')',
                   TG_ARGV[0], TG_ARGV[1])
       INTO ok USING NEW.current_revision_id, NEW.id;
    IF NOT ok THEN
        RAISE EXCEPTION 'ck_%_current_revision_approved: the current revision is an APPROVED revision of this tool',
            TG_TABLE_NAME USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------- DXF (DEC-029)
CREATE FUNCTION engineering_dxf_artifact_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d record;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT scan_status, sha256 INTO d FROM public.platform_document_revision WHERE id = NEW.document_revision_id;
        IF d.scan_status IS DISTINCT FROM 'CLEAN' THEN
            RAISE EXCEPTION 'ck_engineering_dxf_document_clean: only a CLEAN document revision is registered (SEC-03)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF d.sha256 IS DISTINCT FROM NEW.sha256 THEN
            RAISE EXCEPTION 'ck_engineering_dxf_sha256_of_document: the artifact hash is the document hash'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'REGISTERED'
       AND (NEW.style_revision_id IS DISTINCT FROM OLD.style_revision_id OR NEW.purpose IS DISTINCT FROM OLD.purpose) THEN
        RAISE EXCEPTION 'ck_engineering_dxf_scope_frozen: style revision and purpose are fixed after REGISTERED'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_dxf_artifact_guard BEFORE INSERT OR UPDATE ON public.engineering_dxf_artifact
    FOR EACH ROW EXECUTE FUNCTION engineering_dxf_artifact_guard();

CREATE FUNCTION engineering_dxf_run_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    a record;
    n int;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT sha256, status INTO a FROM public.engineering_dxf_artifact WHERE id = NEW.dxf_artifact_id;
        IF a.sha256 IS DISTINCT FROM NEW.source_sha256 THEN
            RAISE EXCEPTION 'ck_engineering_dxf_run_sha256_of_artifact: a run reads exactly the artifact bytes'
                USING ERRCODE = 'check_violation';
        END IF;
        IF a.status = 'REJECTED' THEN
            RAISE EXCEPTION 'ck_engineering_dxf_run_artifact_not_rejected: a rejected artifact is not parsed'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.state IS DISTINCT FROM OLD.state THEN
        SELECT count(*) INTO n FROM public.engineering_die_candidate WHERE extraction_run_id = NEW.id;
        IF NEW.state = 'SUCCEEDED' AND NEW.candidate_count IS DISTINCT FROM n THEN
            RAISE EXCEPTION 'ck_engineering_dxf_run_candidate_count: candidate_count % <> % stored candidates',
                NEW.candidate_count, n USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.state IN ('FAILED', 'CANCELLED') AND n > 0 THEN
            RAISE EXCEPTION 'ck_engineering_dxf_run_no_partial_publish: a failed / cancelled run has no candidates (T12)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_dxf_extraction_run_guard BEFORE INSERT OR UPDATE ON public.engineering_dxf_extraction_run
    FOR EACH ROW EXECUTE FUNCTION engineering_dxf_run_guard();

CREATE FUNCTION engineering_candidate_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
BEGIN
    SELECT run.state, run.rule_version, a.source_unit INTO r
      FROM public.engineering_dxf_extraction_run run
      JOIN public.engineering_dxf_artifact a ON a.id = run.dxf_artifact_id
     WHERE run.id = NEW.extraction_run_id;
    IF r.state IS DISTINCT FROM 'RUNNING' THEN
        RAISE EXCEPTION 'ck_engineering_candidate_run_running: candidates are written only by a RUNNING run (T12)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.bbox_unit IS DISTINCT FROM r.source_unit THEN
        RAISE EXCEPTION 'ck_engineering_candidate_unit_of_artifact: bbox unit % <> artifact unit % (never assumed)',
            NEW.bbox_unit, r.source_unit USING ERRCODE = 'check_violation';
    END IF;
    IF r.rule_version = 'LEGACY_ACI1_V1' AND NEW.member_count <= 2 THEN
        RAISE EXCEPTION 'ck_engineering_candidate_v1_group_size: rule LEGACY_ACI1_V1 keeps groups of more than 2 (C-77)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_die_candidate_guard BEFORE INSERT ON public.engineering_die_candidate
    FOR EACH ROW EXECUTE FUNCTION engineering_candidate_guard();

-- ---------------------------------------------------------------------------------------- tool current revision
CREATE TRIGGER trg_engineering_die_current_revision BEFORE INSERT OR UPDATE ON public.engineering_die
    FOR EACH ROW EXECUTE FUNCTION phase03_current_revision_guard('engineering_die_revision', 'die_id');
CREATE TRIGGER trg_engineering_cliche_current_revision BEFORE INSERT OR UPDATE ON public.engineering_cliche
    FOR EACH ROW EXECUTE FUNCTION phase03_current_revision_guard('engineering_cliche_revision', 'cliche_id');
CREATE TRIGGER trg_engineering_jig_current_revision BEFORE INSERT OR UPDATE ON public.engineering_jig
    FOR EACH ROW EXECUTE FUNCTION phase03_current_revision_guard('engineering_jig_revision', 'jig_id');
CREATE TRIGGER trg_engineering_skiving_plan_current_revision BEFORE INSERT OR UPDATE ON public.engineering_skiving_plan
    FOR EACH ROW EXECUTE FUNCTION phase03_current_revision_guard('engineering_skiving_revision', 'skiving_plan_id');

CREATE TRIGGER trg_engineering_die_revision_dxf_purpose BEFORE INSERT OR UPDATE ON public.engineering_die_revision
    FOR EACH ROW EXECUTE FUNCTION phase03_dxf_purpose_guard('dxf_artifact_id', 'DIE');
CREATE TRIGGER trg_engineering_cliche_revision_dxf_purpose BEFORE INSERT OR UPDATE ON public.engineering_cliche_revision
    FOR EACH ROW EXECUTE FUNCTION phase03_dxf_purpose_guard('placement_dxf_artifact_id', 'CLICHE_PLACEMENT');
CREATE TRIGGER trg_engineering_jig_revision_dxf_purpose BEFORE INSERT OR UPDATE ON public.engineering_jig_revision
    FOR EACH ROW EXECUTE FUNCTION phase03_dxf_purpose_guard('dxf_artifact_id', 'JIG', 'pattern_dxf_artifact_id', 'PATTERN');
CREATE TRIGGER trg_engineering_skiving_revision_dxf_purpose BEFORE INSERT OR UPDATE ON public.engineering_skiving_revision
    FOR EACH ROW EXECUTE FUNCTION phase03_dxf_purpose_guard('dxf_artifact_id', 'SKIVING');

-- ---------------------------------------------------------------------------------------- die codes (DEC-008)
CREATE FUNCTION engineering_die_code_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    rule record;
    prod record;
    mapped text;
BEGIN
    IF TG_OP = 'INSERT' AND NEW.provenance_kind = 'SYS' THEN
        SELECT status, prefix_segment INTO rule
          FROM public.engineering_die_code_rule_revision WHERE id = NEW.rule_revision_id FOR SHARE;
        IF rule.status IS DISTINCT FROM 'ACTIVE' OR rule.prefix_segment IS DISTINCT FROM NEW.prefix_segment THEN
            RAISE EXCEPTION 'RULE_NOT_APPROVED: a die code is proposed only under an ACTIVE rule revision (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT product_type_id, product_no INTO prod FROM public.identity_product WHERE id = NEW.product_id;
        SELECT type_segment INTO mapped FROM public.engineering_die_code_type_segment
         WHERE rule_revision_id = NEW.rule_revision_id AND product_type_id = prod.product_type_id;
        IF mapped IS NULL OR mapped IS DISTINCT FROM NEW.type_segment THEN
            RAISE EXCEPTION 'ck_engineering_die_code_type_mapped: the product type has no / another segment in the active rule (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF prod.product_no IS DISTINCT FROM NEW.product_segment THEN
            RAISE EXCEPTION 'ck_engineering_die_code_product_segment: digits 7-10 are the product number (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.die_id IS NOT NULL AND NEW.die_id IS DISTINCT FROM OLD.die_id THEN
        RAISE EXCEPTION 'ck_engineering_die_code_die_set_once: the die link of a code is set once'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_die_code_guard BEFORE INSERT OR UPDATE ON public.engineering_die_code
    FOR EACH ROW EXECUTE FUNCTION engineering_die_code_guard();

CREATE FUNCTION engineering_die_type_segment_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    rule_status text;
    lvl text;
BEGIN
    SELECT status INTO rule_status FROM public.engineering_die_code_rule_revision
     WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.rule_revision_id ELSE NEW.rule_revision_id END FOR SHARE;
    IF rule_status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_engineering_die_type_seg_rule_draft: segments change only while the rule is DRAFT'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    SELECT level_key INTO lvl FROM public.identity_product_class WHERE id = NEW.product_type_id;
    IF lvl IS DISTINCT FROM 'product_type' THEN
        RAISE EXCEPTION 'ck_engineering_die_type_seg_is_type: a segment maps a product type'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_die_code_type_segment_guard BEFORE INSERT OR UPDATE OR DELETE
    ON public.engineering_die_code_type_segment FOR EACH ROW EXECUTE FUNCTION engineering_die_type_segment_guard();

-- --------------------------------------------------------------------------------------------- cliche (DEC-009)
CREATE FUNCTION engineering_cliche_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.cliche_code IS DISTINCT FROM OLD.cliche_code AND OLD.status <> 'DISPUTED' THEN
        RAISE EXCEPTION 'ck_engineering_cliche_code_frozen: a cliche code changes only to resolve a dispute (DEC-009)'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_cliche_guard BEFORE UPDATE ON public.engineering_cliche
    FOR EACH ROW EXECUTE FUNCTION engineering_cliche_guard();

CREATE FUNCTION engineering_cliche_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.customer_approval IS DISTINCT FROM OLD.customer_approval AND NEW.customer_approval IN ('APPROVED', 'REJECTED')
       AND NOT EXISTS (SELECT 1 FROM public.commercial_cliche_artwork_approval aa
                        WHERE aa.cliche_revision_id = NEW.id AND aa.decision = NEW.customer_approval) THEN
        RAISE EXCEPTION 'ck_engineering_cliche_revision_artwork_recorded: the customer decision is the Commercial record (C-88)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_cliche_revision_guard BEFORE UPDATE ON public.engineering_cliche_revision
    FOR EACH ROW EXECUTE FUNCTION engineering_cliche_revision_guard();

CREATE FUNCTION engineering_cliche_variant_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    c record;
    k record;
BEGIN
    SELECT cliche_code, status INTO c FROM public.engineering_cliche WHERE id = NEW.cliche_id;
    SELECT cliche_code, status INTO k FROM public.engineering_cliche_conflict WHERE id = NEW.conflict_id;
    IF c.cliche_code IS DISTINCT FROM k.cliche_code OR k.status <> 'OPEN' THEN
        RAISE EXCEPTION 'ck_engineering_cliche_variant_same_code: a variant has the code of its OPEN conflict'
            USING ERRCODE = 'check_violation';
    END IF;
    IF c.status IS DISTINCT FROM 'DISPUTED' THEN
        RAISE EXCEPTION 'ck_engineering_cliche_variant_disputed: a conflict variant is a DISPUTED cliche (DEC-009)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_cliche_conflict_variant_guard BEFORE INSERT ON public.engineering_cliche_conflict_variant
    FOR EACH ROW EXECUTE FUNCTION engineering_cliche_variant_guard();

-- ------------------------------------------------------------------------------------------------ skiving
CREATE FUNCTION engineering_skiving_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF OLD.status = 'DRAFT' AND NEW.status = 'SUBMITTED'
       AND NOT EXISTS (SELECT 1 FROM public.engineering_skiving_region WHERE revision_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_engineering_skiving_revision_has_region: a skiving revision is submitted with at least one region'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_skiving_revision_guard BEFORE UPDATE ON public.engineering_skiving_revision
    FOR EACH ROW EXECUTE FUNCTION engineering_skiving_revision_guard();

CREATE FUNCTION engineering_skiving_region_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT status INTO st FROM public.engineering_skiving_revision
     WHERE id = CASE WHEN TG_OP = 'INSERT' THEN NEW.revision_id ELSE OLD.revision_id END FOR SHARE;
    IF st IS DISTINCT FROM 'DRAFT' OR (TG_OP = 'UPDATE' AND NEW.revision_id IS DISTINCT FROM OLD.revision_id) THEN
        RAISE EXCEPTION 'ck_engineering_skiving_region_draft_only: regions change only with a DRAFT revision'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$fn$;
CREATE TRIGGER trg_engineering_skiving_region_guard BEFORE INSERT OR UPDATE OR DELETE ON public.engineering_skiving_region
    FOR EACH ROW EXECUTE FUNCTION engineering_skiving_region_guard();

-- ------------------------------------------------------------------------------- technical package (DEC-063)
CREATE FUNCTION engineering_package_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.status = 'RELEASED' AND OLD.status IS DISTINCT FROM 'RELEASED' THEN
        RAISE EXCEPTION 'RULE_NOT_APPROVED: technical package release is blocked until PHASE_04 (BOM / OPC; DEC-063 REJECTED a tooling-only release)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status = 'DRAFT' AND NEW.status = 'UNDER_REVIEW' AND EXISTS (
        SELECT 1 FROM public.engineering_package_item i
          JOIN public.engineering_cliche_revision cr ON cr.id = i.cliche_revision_id
          JOIN public.engineering_cliche c ON c.id = cr.cliche_id
         WHERE i.package_id = NEW.id AND c.status = 'DISPUTED') THEN
        RAISE EXCEPTION 'ck_engineering_package_item_cliche_not_disputed: a disputed cliche cannot enter a package (DEC-009)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_technical_package_guard BEFORE UPDATE ON public.engineering_technical_package
    FOR EACH ROW EXECUTE FUNCTION engineering_package_guard();

CREATE FUNCTION engineering_package_item_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT status INTO st FROM public.engineering_technical_package
     WHERE id = CASE WHEN TG_OP = 'INSERT' THEN NEW.package_id ELSE OLD.package_id END FOR SHARE;
    IF st IS DISTINCT FROM 'DRAFT' OR (TG_OP = 'UPDATE' AND NEW.package_id IS DISTINCT FROM OLD.package_id) THEN
        RAISE EXCEPTION 'ck_engineering_package_item_draft_only: items change only while the package is DRAFT'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    IF NEW.cliche_revision_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM public.engineering_cliche_revision cr JOIN public.engineering_cliche c ON c.id = cr.cliche_id
         WHERE cr.id = NEW.cliche_revision_id AND c.status = 'DISPUTED') THEN
        RAISE EXCEPTION 'ck_engineering_package_item_cliche_not_disputed: a disputed cliche cannot enter a package (DEC-009)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_package_item_guard BEFORE INSERT OR UPDATE OR DELETE ON public.engineering_package_item
    FOR EACH ROW EXECUTE FUNCTION engineering_package_item_guard();

-- --------------------------------------------------------------------------- tool fabrication (SUP-01..05)
CREATE FUNCTION engineering_fab_request_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    ok boolean;
    cs text;
    ca text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        ok := CASE NEW.tool_kind
            WHEN 'DIE' THEN EXISTS (SELECT 1 FROM public.engineering_die_revision
                                     WHERE id = NEW.die_revision_id AND die_id = NEW.die_id AND status = 'APPROVED')
            WHEN 'CLICHE' THEN EXISTS (SELECT 1 FROM public.engineering_cliche_revision
                                        WHERE id = NEW.cliche_revision_id AND cliche_id = NEW.cliche_id AND status = 'APPROVED')
            WHEN 'JIG' THEN EXISTS (SELECT 1 FROM public.engineering_jig_revision
                                     WHERE id = NEW.jig_revision_id AND jig_id = NEW.jig_id AND status = 'APPROVED')
            WHEN 'SKIVING' THEN EXISTS (SELECT 1 FROM public.engineering_skiving_revision
                                         WHERE id = NEW.skiving_revision_id AND skiving_plan_id = NEW.skiving_plan_id
                                           AND status = 'APPROVED')
            ELSE false END;
        IF NOT ok THEN
            RAISE EXCEPTION 'ck_engineering_fab_request_revision_approved: a request names an APPROVED revision of its tool'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.tool_kind = 'CLICHE' THEN
            SELECT c.status, cr.customer_approval INTO cs, ca
              FROM public.engineering_cliche c JOIN public.engineering_cliche_revision cr ON cr.id = NEW.cliche_revision_id
             WHERE c.id = NEW.cliche_id;
            IF cs = 'DISPUTED' THEN
                RAISE EXCEPTION 'ck_engineering_fab_request_cliche_not_disputed: a disputed cliche cannot be fabricated (DEC-009)'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF ca IS DISTINCT FROM 'APPROVED' THEN
                RAISE EXCEPTION 'ck_engineering_fab_request_cliche_customer_approved: the customer artwork is approved first (C-88)'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.received_quantity < OLD.received_quantity OR NEW.quarantined_quantity < OLD.quarantined_quantity THEN
        RAISE EXCEPTION 'ck_engineering_fab_request_counts_monotonic: received / quarantined counts never decrease'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_tool_fabrication_request_guard BEFORE INSERT OR UPDATE
    ON public.engineering_tool_fabrication_request FOR EACH ROW EXECUTE FUNCTION engineering_fab_request_guard();

CREATE FUNCTION supply_follow_up_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
BEGIN
    SELECT status INTO st FROM public.engineering_tool_fabrication_request WHERE id = NEW.fabrication_request_id;
    IF st IN ('NEED_DRAFT', 'CANCELLED', 'READY_FOR_USE') THEN
        RAISE EXCEPTION 'ck_supply_follow_up_request_open: follow-ups only for an approved, open request (state %)', st
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_supply_fabrication_follow_up_guard BEFORE INSERT ON public.supply_fabrication_follow_up
    FOR EACH ROW EXECUTE FUNCTION supply_follow_up_guard();

CREATE FUNCTION supply_promise_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    st text;
    last_seq int;
BEGIN
    SELECT status INTO st FROM public.engineering_tool_fabrication_request
     WHERE id = NEW.fabrication_request_id FOR UPDATE;
    IF st NOT IN ('IN_SUPPLY', 'IN_FABRICATION', 'READY_ANNOUNCED', 'PARTIALLY_RECEIVED') THEN
        RAISE EXCEPTION 'ck_supply_promise_request_in_supply: promises only while Supply follows the request (state %)', st
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT max(seq) INTO last_seq FROM public.supply_supplier_promise WHERE fabrication_request_id = NEW.fabrication_request_id;
    IF NEW.seq <> coalesce(last_seq, 0) + 1 THEN
        RAISE EXCEPTION 'ck_supply_promise_contiguous: promise % follows % (SUP-02)', NEW.seq, coalesce(last_seq, 0)
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_supply_supplier_promise_guard BEFORE INSERT ON public.supply_supplier_promise
    FOR EACH ROW EXECUTE FUNCTION supply_promise_guard();

-- ------------------------------------------------------------------------------ toolroom (DEC-064, ENG-05)
CREATE FUNCTION toolroom_receipt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    req record;
    total int;
BEGIN
    IF NEW.fabrication_request_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT tool_kind, tool_id, status, quantity INTO req FROM public.engineering_tool_fabrication_request
     WHERE id = NEW.fabrication_request_id FOR UPDATE;
    IF req.tool_kind IS DISTINCT FROM NEW.tool_kind OR req.tool_id IS DISTINCT FROM NEW.tool_id THEN
        RAISE EXCEPTION 'ck_toolroom_receipt_tool_of_request: the receipt is for the requested tool'
            USING ERRCODE = 'check_violation';
    END IF;
    IF req.status NOT IN ('IN_FABRICATION', 'READY_ANNOUNCED', 'PARTIALLY_RECEIVED') THEN
        RAISE EXCEPTION 'ck_toolroom_receipt_request_state: nothing to receive for a request in state %', req.status
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(sum(received_quantity), 0) INTO total FROM public.toolroom_tool_receipt
     WHERE fabrication_request_id = NEW.fabrication_request_id;
    IF total + NEW.received_quantity > req.quantity THEN
        RAISE EXCEPTION 'ck_toolroom_receipt_within_request: % + % copies exceed the requested % (no double count)',
            total, NEW.received_quantity, req.quantity USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_toolroom_tool_receipt_guard BEFORE INSERT ON public.toolroom_tool_receipt
    FOR EACH ROW EXECUTE FUNCTION toolroom_receipt_guard();

-- deferred: at COMMIT a receipt has exactly its copies, each with its RECEIVE movement
CREATE FUNCTION toolroom_receipt_committed() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    copies int;
    quarantined int;
    received int;
BEGIN
    SELECT count(*), count(*) FILTER (WHERE i.received_condition = 'QUARANTINED'),
           count(*) FILTER (WHERE EXISTS (SELECT 1 FROM public.toolroom_tool_movement m
                                           WHERE m.instance_id = i.id AND m.seq = 1 AND m.movement_kind = 'RECEIVE'))
      INTO copies, quarantined, received
      FROM public.toolroom_tool_instance i WHERE i.receipt_id = NEW.id;
    IF copies <> NEW.received_quantity OR quarantined <> NEW.quarantined_quantity OR received <> copies THEN
        RAISE EXCEPTION 'ck_toolroom_receipt_instances_match: receipt of % (% quarantined) has % copies (% quarantined, % with RECEIVE)',
            NEW.received_quantity, NEW.quarantined_quantity, copies, quarantined, received
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_toolroom_tool_receipt_committed AFTER INSERT ON public.toolroom_tool_receipt
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION toolroom_receipt_committed();

CREATE FUNCTION toolroom_instance_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    r record;
    m record;
    mkind text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT tool_kind, tool_id, location_id INTO r FROM public.toolroom_tool_receipt WHERE id = NEW.receipt_id;
        IF r.tool_kind IS DISTINCT FROM NEW.tool_kind OR r.tool_id IS DISTINCT FROM NEW.tool_id
           OR NEW.condition IS DISTINCT FROM NEW.received_condition OR NEW.location_id IS DISTINCT FROM r.location_id
           OR NEW.last_movement_id IS NOT NULL THEN
            RAISE EXCEPTION 'ck_toolroom_instance_of_receipt: a copy starts as received (tool, place, condition)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.last_movement_id IS DISTINCT FROM OLD.last_movement_id THEN
        SELECT instance_id, movement_kind, to_condition, to_location_id, serial_id INTO m
          FROM public.toolroom_tool_movement WHERE id = NEW.last_movement_id;
        mkind := m.movement_kind;
        IF m.instance_id IS DISTINCT FROM NEW.id OR m.to_condition IS DISTINCT FROM NEW.condition
           OR m.to_location_id IS DISTINCT FROM NEW.location_id
           OR (NEW.condition = 'ISSUED' AND m.serial_id IS DISTINCT FROM NEW.issued_to_serial_id) THEN
            RAISE EXCEPTION 'ck_toolroom_instance_change_has_movement: the copy state equals its last movement'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.condition IS DISTINCT FROM OLD.condition OR NEW.location_id IS DISTINCT FROM OLD.location_id
          OR NEW.issued_to_serial_id IS DISTINCT FROM OLD.issued_to_serial_id THEN
        RAISE EXCEPTION 'ck_toolroom_instance_change_has_movement: condition / place / serial change only with a new movement (ENG-05)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.condition IN ('MISSING', 'QUARANTINED') AND NEW.condition IS DISTINCT FROM OLD.condition
       AND mkind IS DISTINCT FROM 'INSPECTION' THEN
        RAISE EXCEPTION 'ck_toolroom_instance_inspection_required: a % copy changes only by a toolroom inspection (DEC-064, DIE-05)',
            OLD.condition USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_toolroom_tool_instance_guard BEFORE INSERT OR UPDATE ON public.toolroom_tool_instance
    FOR EACH ROW EXECUTE FUNCTION toolroom_instance_guard();

CREATE FUNCTION toolroom_movement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    inst record;
    last_seq int;
    isp record;
    rcpt_location uuid;
BEGIN
    SELECT condition, location_id, received_condition, receipt_id INTO inst
      FROM public.toolroom_tool_instance WHERE id = NEW.instance_id FOR UPDATE;
    SELECT max(seq) INTO last_seq FROM public.toolroom_tool_movement WHERE instance_id = NEW.instance_id;
    IF NEW.seq <> coalesce(last_seq, 0) + 1 THEN
        RAISE EXCEPTION 'ck_toolroom_movement_contiguous: movement % follows % of the copy', NEW.seq, coalesce(last_seq, 0)
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.movement_kind = 'RECEIVE' THEN
        SELECT location_id INTO rcpt_location FROM public.toolroom_tool_receipt WHERE id = inst.receipt_id;
        IF NEW.to_condition IS DISTINCT FROM inst.received_condition OR NEW.to_location_id IS DISTINCT FROM rcpt_location THEN
            RAISE EXCEPTION 'ck_toolroom_movement_from_current: RECEIVE records the receipt place and condition'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.from_condition IS DISTINCT FROM inst.condition OR NEW.from_location_id IS DISTINCT FROM inst.location_id THEN
        RAISE EXCEPTION 'ck_toolroom_movement_from_current: a movement starts from the copy''s current condition and place'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.movement_kind = 'INSPECTION' THEN
        SELECT instance_id, result_condition, location_id INTO isp
          FROM public.toolroom_tool_inspection WHERE id = NEW.inspection_id;
        IF isp.instance_id IS DISTINCT FROM NEW.instance_id OR isp.result_condition IS DISTINCT FROM NEW.to_condition
           OR isp.location_id IS DISTINCT FROM NEW.to_location_id THEN
            RAISE EXCEPTION 'ck_toolroom_movement_inspection_matches: the movement applies its inspection result'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_toolroom_tool_movement_guard BEFORE INSERT ON public.toolroom_tool_movement
    FOR EACH ROW EXECUTE FUNCTION toolroom_movement_guard();

-- ------------------------------------------------------------------------- Commercial artwork approval (C-88)
CREATE FUNCTION commercial_artwork_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    rev record;
BEGIN
    SELECT status, customer_approval, decided_by_id INTO rev
      FROM public.engineering_cliche_revision WHERE id = NEW.cliche_revision_id FOR SHARE;
    IF rev.status IS DISTINCT FROM 'APPROVED' OR rev.customer_approval IS DISTINCT FROM 'PENDING' THEN
        RAISE EXCEPTION 'ck_commercial_artwork_revision_pending: only an engineering-APPROVED revision waiting for Commercial'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.decided_by_id = rev.decided_by_id THEN
        RAISE EXCEPTION 'ck_commercial_artwork_decider_not_engineering_approver: Commercial decides, not the engineering approver'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_commercial_cliche_artwork_approval_guard BEFORE INSERT ON public.commercial_cliche_artwork_approval
    FOR EACH ROW EXECUTE FUNCTION commercial_artwork_guard();
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_commercial_cliche_artwork_approval_guard ON public.commercial_cliche_artwork_approval;
DROP FUNCTION IF EXISTS commercial_artwork_guard();
DROP TRIGGER IF EXISTS trg_toolroom_tool_movement_guard ON public.toolroom_tool_movement;
DROP FUNCTION IF EXISTS toolroom_movement_guard();
DROP TRIGGER IF EXISTS trg_toolroom_tool_instance_guard ON public.toolroom_tool_instance;
DROP FUNCTION IF EXISTS toolroom_instance_guard();
DROP TRIGGER IF EXISTS trg_toolroom_tool_receipt_committed ON public.toolroom_tool_receipt;
DROP FUNCTION IF EXISTS toolroom_receipt_committed();
DROP TRIGGER IF EXISTS trg_toolroom_tool_receipt_guard ON public.toolroom_tool_receipt;
DROP FUNCTION IF EXISTS toolroom_receipt_guard();
DROP TRIGGER IF EXISTS trg_supply_supplier_promise_guard ON public.supply_supplier_promise;
DROP FUNCTION IF EXISTS supply_promise_guard();
DROP TRIGGER IF EXISTS trg_supply_fabrication_follow_up_guard ON public.supply_fabrication_follow_up;
DROP FUNCTION IF EXISTS supply_follow_up_guard();
DROP TRIGGER IF EXISTS trg_engineering_tool_fabrication_request_guard ON public.engineering_tool_fabrication_request;
DROP FUNCTION IF EXISTS engineering_fab_request_guard();
DROP TRIGGER IF EXISTS trg_engineering_package_item_guard ON public.engineering_package_item;
DROP FUNCTION IF EXISTS engineering_package_item_guard();
DROP TRIGGER IF EXISTS trg_engineering_technical_package_guard ON public.engineering_technical_package;
DROP FUNCTION IF EXISTS engineering_package_guard();
DROP TRIGGER IF EXISTS trg_engineering_skiving_region_guard ON public.engineering_skiving_region;
DROP FUNCTION IF EXISTS engineering_skiving_region_guard();
DROP TRIGGER IF EXISTS trg_engineering_skiving_revision_guard ON public.engineering_skiving_revision;
DROP FUNCTION IF EXISTS engineering_skiving_revision_guard();
DROP TRIGGER IF EXISTS trg_engineering_cliche_conflict_variant_guard ON public.engineering_cliche_conflict_variant;
DROP FUNCTION IF EXISTS engineering_cliche_variant_guard();
DROP TRIGGER IF EXISTS trg_engineering_cliche_revision_guard ON public.engineering_cliche_revision;
DROP FUNCTION IF EXISTS engineering_cliche_revision_guard();
DROP TRIGGER IF EXISTS trg_engineering_cliche_guard ON public.engineering_cliche;
DROP FUNCTION IF EXISTS engineering_cliche_guard();
DROP TRIGGER IF EXISTS trg_engineering_die_code_type_segment_guard ON public.engineering_die_code_type_segment;
DROP FUNCTION IF EXISTS engineering_die_type_segment_guard();
DROP TRIGGER IF EXISTS trg_engineering_die_code_guard ON public.engineering_die_code;
DROP FUNCTION IF EXISTS engineering_die_code_guard();
DROP TRIGGER IF EXISTS trg_engineering_skiving_revision_dxf_purpose ON public.engineering_skiving_revision;
DROP TRIGGER IF EXISTS trg_engineering_jig_revision_dxf_purpose ON public.engineering_jig_revision;
DROP TRIGGER IF EXISTS trg_engineering_cliche_revision_dxf_purpose ON public.engineering_cliche_revision;
DROP TRIGGER IF EXISTS trg_engineering_die_revision_dxf_purpose ON public.engineering_die_revision;
DROP TRIGGER IF EXISTS trg_engineering_skiving_plan_current_revision ON public.engineering_skiving_plan;
DROP TRIGGER IF EXISTS trg_engineering_jig_current_revision ON public.engineering_jig;
DROP TRIGGER IF EXISTS trg_engineering_cliche_current_revision ON public.engineering_cliche;
DROP TRIGGER IF EXISTS trg_engineering_die_current_revision ON public.engineering_die;
DROP TRIGGER IF EXISTS trg_engineering_die_candidate_guard ON public.engineering_die_candidate;
DROP FUNCTION IF EXISTS engineering_candidate_guard();
DROP TRIGGER IF EXISTS trg_engineering_dxf_extraction_run_guard ON public.engineering_dxf_extraction_run;
DROP FUNCTION IF EXISTS engineering_dxf_run_guard();
DROP TRIGGER IF EXISTS trg_engineering_dxf_artifact_guard ON public.engineering_dxf_artifact;
DROP FUNCTION IF EXISTS engineering_dxf_artifact_guard();
DROP FUNCTION IF EXISTS phase03_current_revision_guard();
DROP FUNCTION IF EXISTS phase03_dxf_purpose_guard();
DROP FUNCTION IF EXISTS phase03_frozen_content();
DROP FUNCTION IF EXISTS phase03_state_guard();
"""

# ------------------------------------------------------------------------------------- naming (as 0009/0020)
PHASE03_TABLES = (
    "engineering_dxf_artifact",
    "engineering_dxf_extraction_run",
    "engineering_die_candidate",
    "engineering_die",
    "engineering_die_revision",
    "engineering_die_compatibility",
    "engineering_die_code_rule_revision",
    "engineering_die_code_type_segment",
    "engineering_die_code",
    "engineering_die_tracker_entry",
    "engineering_die_tracker_link",
    "engineering_cliche",
    "engineering_cliche_revision",
    "engineering_cliche_conflict",
    "engineering_cliche_conflict_variant",
    "engineering_jig",
    "engineering_jig_revision",
    "engineering_skiving_plan",
    "engineering_skiving_revision",
    "engineering_skiving_region",
    "engineering_change_request",
    "engineering_technical_package",
    "engineering_package_item",
    "engineering_tool_fabrication_request",
    "engineering_tool_location_projection",
    "supply_fabrication_follow_up",
    "supply_supplier_promise",
    "toolroom_location",
    "toolroom_tool_receipt",
    "toolroom_tool_instance",
    "toolroom_tool_movement",
    "toolroom_tool_inspection",
    "commercial_cliche_artwork_approval",
)
COMMENT_PREFIX = "django-name:"

CONSTRAINTS_SQL = """
SELECT c.conname, t.relname, c.contype,
       (SELECT array_agg(a.attname ORDER BY k.ord)
          FROM unnest(c.conkey) WITH ORDINALITY k(attnum, ord)
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum) AS cols,
       obj_description(c.oid, 'pg_constraint') AS comment
  FROM pg_constraint c
  JOIN pg_class t ON t.oid = c.conrelid
  JOIN pg_namespace n ON n.oid = t.relnamespace AND n.nspname = 'public'
 WHERE c.contype IN ('f', 'u') AND t.relname = ANY(%s)
 ORDER BY t.relname, c.conname
"""

INDEXES_SQL = """
SELECT ic.relname, t.relname,
       (SELECT array_agg(a.attname ORDER BY k.ord)
          FROM unnest(i.indkey) WITH ORDINALITY k(attnum, ord)
          JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum) AS cols,
       obj_description(ic.oid, 'pg_class') AS comment
  FROM pg_index i
  JOIN pg_class ic ON ic.oid = i.indexrelid
  JOIN pg_class t ON t.oid = i.indrelid
  JOIN pg_namespace n ON n.oid = t.relnamespace AND n.nspname = 'public'
 WHERE t.relname = ANY(%s)
   AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)
 ORDER BY t.relname, ic.relname
"""


def _conventional(prefix: str, table: str, cols: list[str], suffix: str = "") -> str:
    name = f"{prefix}_{table}__{'_'.join(cols)}{suffix}"
    if len(name) > 63:
        digest = hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()[:8]
        name = f"{name[: 63 - 9 - len(suffix)]}_{digest}{suffix}"
    return name


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(CONSTRAINTS_SQL, [list(PHASE03_TABLES)])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = _conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(f"ALTER TABLE public.{_q(table)} RENAME CONSTRAINT {_q(conname)} TO {_q(new)}")
            cur.execute(
                f"COMMENT ON CONSTRAINT {_q(new)} ON public.{_q(table)} IS {_lit(COMMENT_PREFIX + conname)}"
            )
        cur.execute(INDEXES_SQL, [list(PHASE03_TABLES)])
        for idxname, table, cols, _comment in cur.fetchall():
            if idxname.startswith(("ix_", "uq_", "ex_")):
                continue
            new = _conventional("ix", table, list(cols), "_like" if idxname.endswith("_like") else "")
            cur.execute(f"ALTER INDEX public.{_q(idxname)} RENAME TO {_q(new)}")
            cur.execute(f"COMMENT ON INDEX public.{_q(new)} IS {_lit(COMMENT_PREFIX + idxname)}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(CONSTRAINTS_SQL, [list(PHASE03_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(COMMENT_PREFIX):
                old = comment.removeprefix(COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_q(conname)} ON public.{_q(table)} IS NULL")
                cur.execute(f"ALTER TABLE public.{_q(table)} RENAME CONSTRAINT {_q(conname)} TO {_q(old)}")
        cur.execute(INDEXES_SQL, [list(PHASE03_TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(COMMENT_PREFIX):
                old = comment.removeprefix(COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{_q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{_q(idxname)} RENAME TO {_q(old)}")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0030_phase03_engineering_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
