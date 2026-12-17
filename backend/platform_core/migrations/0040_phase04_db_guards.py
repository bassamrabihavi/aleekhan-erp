"""PHASE_04 / 04.2 database guards (reversible). Design: docs/db/ERD.md section 9 "PHASE_04 guards".

Defence in depth under the 04.3 engine, same conventions as 0031 (fixed ``search_path``, tables qualified with
``public.``, immutability / append-only -> SQLSTATE 23001 restrict_violation, invariant -> 23514 check_violation,
the rule name always in the message). Generic functions reused: ``platform_touch_row``, ``platform_bump_row``,
``platform_reject_mutation``, ``platform_reject_terminal_update``, ``platform_immutable_columns`` (0002 / 0008),
``phase03_state_guard`` and ``phase03_frozen_content`` (0031).

1. Row version / ``updated_at`` on every mutable PHASE_04 table; no DELETE of any revision, catalogue, import,
   study, observation, standard, policy or production sheet (history is evidence). The children of a BOM / OPC
   revision (nodes, lines, operations, dependencies, resource requirements) change - incl. DELETE - only while
   their revision is DRAFT (``phase04_child_of_draft``; INV-04-05). Observation corrections are append-only.
2. Lifecycles (``phase03_state_guard``, edges = STATE_TRANSITIONS section 7); terminal states immutable; the
   content of a revision (BOM, OPC, operation template, waste rule, time policy, time standard) is frozen after
   DRAFT; lineage columns (style revision, parent, copied-from, import, origin, ECR) never change.
3. BOM tree (BOM-02): the parent node exists in the same revision when the child is inserted and is not a PART;
   the parent never changes -> no cycle can be built. A PART's pattern DXF has purpose PATTERN. A line's node is
   in the line's revision; a RULE waste source names an APPROVED waste-rule revision; a RESOLVED line names a
   live (not DISPUTED / RETIRED) material (C-127).
4. OPC DAG (OPC-01, INV-04-07): both ends of an edge in the edge's revision; an edge that closes a cycle is
   refused (``ck_engineering_opc_dependency_acyclic``, ``OPC_DEPENDENCY_CYCLE``); a per-revision advisory lock
   serialises concurrent edge inserts. Endpoints are immutable, so INSERT is the only way to add a path.
   Resource requirements: the operation is in the requirement's revision; a tool revision is APPROVED.
5. Units (INV-04-08, INV-04-09): a BOM / OPC revision counts in the order unit of its product type (DEC-058:
   shoe = PAIR). A conversion copies the unit groups of its units (the CHECK then forces a material for a
   cross-group factor); the group of a unit never changes.
6. Time (DEC-011 (a), DEC-080, INV-04-10..13): a study belongs to an operation of a DRAFT / APPROVED OPC revision
   of its style revision; its observer list holds platform users. An observation is recorded only while the
   study is COLLECTING, by its owner or a listed observer; it is frozen except the anomaly / exclusion columns
   (flag never cleared; exclusion NONE -> REQUESTED -> APPROVED / REJECTED). Corrections are numbered without
   gaps. A standard is drafted only from a CLOSED study of the same operation and style revision; APPROVED needs
   an APPROVED time policy (none exists before DEC-011); PUBLISHED needs the operation's OPC revision APPROVED;
   ``revalidation_required`` is only ever set, never cleared.
7. Production sheet (DEC-079 rec., INV-04-15): issued only for a serial whose style revision has a RELEASED
   package (DEC-063 guard still refuses RELEASED -> nothing can be issued yet) with APPROVED BOM / OPC revisions
   of the same style revision and a snapshot of the same serial; the row is frozen except ISSUED -> SUPERSEDED
   and setting the PDF once.
8. Every Django-generated FK / UNIQUE / index name of the PHASE_04 tables gets the ``fk_`` / ``uq_`` / ``ix_``
   convention (exactly reversible, same mechanism as 0031).

Frozen data: this file must not import application code.
"""

import hashlib
from typing import Any

from django.db import migrations

PHASE04_TABLES = (
    "material_uom",
    "material_uom_conversion",
    "material_item",
    "material_alias",
    "engineering_material_role",
    "engineering_colour",
    "engineering_finish",
    "engineering_print_type",
    "engineering_waste_rule",
    "engineering_waste_rule_revision",
    "engineering_bom_import",
    "engineering_bom_revision",
    "engineering_bom_node",
    "engineering_bom_line",
    "engineering_resource_class",
    "engineering_operation_template",
    "engineering_opc_revision",
    "engineering_opc_operation",
    "engineering_opc_dependency",
    "engineering_opc_resource_requirement",
    "engineering_time_policy",
    "engineering_time_study",
    "engineering_time_observation",
    "engineering_time_observation_correction",
    "engineering_time_standard",
    "engineering_production_sheet",
)
REVISIONS = (
    "engineering_waste_rule_revision",
    "engineering_bom_revision",
    "engineering_operation_template",
    "engineering_opc_revision",
    "engineering_time_policy",
)
# children of a BOM / OPC revision: change (and DELETE) only while the revision is DRAFT
CHILDREN = {
    "engineering_bom_node": ("engineering_bom_revision", "bom_revision_id"),
    "engineering_bom_line": ("engineering_bom_revision", "bom_revision_id"),
    "engineering_opc_operation": ("engineering_opc_revision", "opc_revision_id"),
    "engineering_opc_dependency": ("engineering_opc_revision", "opc_revision_id"),
    "engineering_opc_resource_requirement": ("engineering_opc_revision", "opc_revision_id"),
}
APPEND_ONLY = ("engineering_time_observation_correction",)
BUMP = ("engineering_production_sheet",)  # no created_at column
TOUCH = tuple(t for t in PHASE04_TABLES if t not in APPEND_ONLY and t not in BUMP)
NO_DELETE = tuple(t for t in PHASE04_TABLES if t not in CHILDREN and t not in APPEND_ONLY)
_CATALOGUE_EDGES = (">ACTIVE", "ACTIVE>RETIRED", "RETIRED>ACTIVE")
_REV_EDGES = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
TERMINAL = {
    "material_uom_conversion": ("status", "RETIRED"),
    "material_alias": ("status", "APPROVED", "REJECTED"),
    "material_item": ("status", "RETIRED"),
    "engineering_waste_rule": ("status", "RETIRED"),
    **{t: ("status", "REJECTED", "SUPERSEDED") for t in REVISIONS},
    "engineering_bom_import": ("state", "APPLIED", "FAILED"),
    "engineering_time_study": ("status", "CLOSED", "CANCELLED"),
    "engineering_time_standard": ("status", "REJECTED", "SUPERSEDED"),
    "engineering_production_sheet": ("status", "SUPERSEDED"),
}
_REV_KEY = ("id", "revision_no", "parent_revision_id", "created_by_id")
_PROV = (
    "provenance_kind",
    "import_batch_id",
    "staging_row_id",
    "source_sheet",
    "source_cell_ref",
    "source_raw_value",
    "source_formula",
    "transform_rule_version",
)
IMMUTABLE = {
    "material_uom": ("code", "unit_group", "created_by_id"),
    "material_uom_conversion": (
        "id",
        "from_uom_id",
        "to_uom_id",
        "from_group",
        "to_group",
        "factor",
        "material_id",
        "basis_note",
        "created_by_id",
    ),
    "material_item": ("id", "code_namespace", "code", *_PROV, "created_by_id"),
    "material_alias": ("id", "alias_text_raw", "alias_folded", "material_id", "created_by_id"),
    "engineering_material_role": ("code", "created_by_id"),
    "engineering_colour": ("id", "created_by_id"),
    "engineering_finish": ("id", "created_by_id"),
    "engineering_print_type": ("id", "created_by_id"),
    "engineering_waste_rule": (
        "id",
        "scope_kind",
        "role_code",
        "material_kind",
        "material_id",
        "created_by_id",
    ),
    "engineering_waste_rule_revision": (*_REV_KEY, "waste_rule_id"),
    "engineering_bom_import": (
        "id",
        "document_revision_id",
        "import_batch_id",
        "source_sha256",
        "layout_version",
        "created_by_id",
    ),
    # DEC-078 rec. / INV-04-05: lineage is never rewritten
    "engineering_bom_revision": (
        *_REV_KEY,
        "bom_no",
        "style_revision_id",
        "output_uom_id",
        "origin",
        "copied_from_bom_revision_id",
        "bom_import_id",
        "change_request_id",
    ),
    "engineering_bom_node": ("id", "bom_revision_id", "parent_node_id", "created_by_id"),
    "engineering_bom_line": ("id", "bom_revision_id", "origin", "dxf_artifact_id", *_PROV, "created_by_id"),
    "engineering_resource_class": ("id", "kind", "code", "created_by_id"),
    "engineering_operation_template": (*_REV_KEY, "operation_code", "family"),
    "engineering_opc_revision": (
        *_REV_KEY,
        "opc_no",
        "style_revision_id",
        "output_uom_id",
        "copied_from_opc_revision_id",
        "change_request_id",
    ),
    "engineering_opc_operation": ("id", "opc_revision_id", "template_id", "created_by_id"),
    "engineering_opc_dependency": (
        "id",
        "opc_revision_id",
        "predecessor_id",
        "successor_id",
        "created_by_id",
    ),
    "engineering_opc_resource_requirement": ("id", "opc_revision_id", "operation_id", "created_by_id"),
    "engineering_time_policy": (*_REV_KEY, "policy_code"),
    "engineering_time_study": (
        "id",
        "study_no",
        "opc_operation_id",
        "opc_revision_id",
        "style_revision_id",
        "created_by_id",
    ),
    "engineering_time_standard": (
        *_REV_KEY,
        "standard_no",
        "style_revision_id",
        "opc_operation_id",
        "method_key",
        "resource_config_hash",
        "study_id",
    ),
}
# (table, column) -> allowed edges; ">X" = allowed initial state (STATE_TRANSITIONS section 7)
LIFECYCLES: dict[tuple[str, str], tuple[str, ...]] = {
    ("material_uom", "status"): _CATALOGUE_EDGES,
    ("material_uom_conversion", "status"): (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>RETIRED",
        "APPROVED>RETIRED",
    ),
    ("material_item", "status"): (
        ">IMPORTED_UNVERIFIED",
        ">DISPUTED",
        "IMPORTED_UNVERIFIED>ACTIVE",
        "IMPORTED_UNVERIFIED>DISPUTED",
        "IMPORTED_UNVERIFIED>RETIRED",
        "DISPUTED>IMPORTED_UNVERIFIED",
        "DISPUTED>ACTIVE",
        "DISPUTED>RETIRED",
        "ACTIVE>DISPUTED",
        "ACTIVE>RETIRED",
    ),
    ("material_alias", "status"): (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED"),
    ("engineering_material_role", "status"): _CATALOGUE_EDGES,
    ("engineering_colour", "status"): _CATALOGUE_EDGES,
    ("engineering_finish", "status"): _CATALOGUE_EDGES,
    ("engineering_print_type", "status"): _CATALOGUE_EDGES,
    ("engineering_resource_class", "status"): _CATALOGUE_EDGES,
    ("engineering_waste_rule", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
    **{(t, "status"): _REV_EDGES for t in REVISIONS},
    ("engineering_bom_import", "state"): (
        ">STAGED",
        "STAGED>VALIDATED",
        "STAGED>FAILED",
        "VALIDATED>APPLIED",
        "VALIDATED>FAILED",
    ),
    ("engineering_time_study", "status"): (
        ">STUDY_PLANNED",
        "STUDY_PLANNED>COLLECTING",
        "STUDY_PLANNED>CANCELLED",
        "COLLECTING>CLOSED",
        "COLLECTING>CANCELLED",
    ),
    ("engineering_time_observation", "exclusion"): (
        ">NONE",
        "NONE>REQUESTED",
        "REQUESTED>APPROVED",
        "REQUESTED>REJECTED",
    ),
    ("engineering_time_observation", "anomaly_flag"): (">false", ">true", "false>true"),
    ("engineering_time_standard", "status"): (
        ">DRAFT",
        "DRAFT>UNDER_REVIEW",
        "UNDER_REVIEW>APPROVED",
        "UNDER_REVIEW>REJECTED",
        "APPROVED>PUBLISHED",
        "PUBLISHED>SUPERSEDED",
    ),
    ("engineering_time_standard", "revalidation_required"): (">false", "false>true"),
    ("engineering_production_sheet", "status"): (">ISSUED", "ISSUED>SUPERSEDED"),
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
    **{t: ("status", "DRAFT", _REV_VOL) for t in REVISIONS},
    "engineering_time_standard": (
        "status",
        "DRAFT",
        (
            *_REV_VOL,
            "policy_revision_id",  # named by the approval; frozen from APPROVED on (phase04_time_standard_guard)
            "published_by_id",
            "published_at",
            "effective_from_utc",
            "revalidation_required",
            "revalidation_reason",
        ),
    ),
    "engineering_time_observation": (
        "-",
        "",
        (
            "anomaly_flag",
            "anomaly_reason",
            "exclusion",
            "exclusion_requested_by_id",
            "exclusion_requested_at",
            "exclusion_decided_by_id",
            "exclusion_decided_at",
            "exclusion_reason",
            *_VOL,
        ),
    ),
    "engineering_production_sheet": (
        "-",
        "",
        ("status", "superseded_at", "pdf_document_revision_id", "updated_at", "row_version"),
    ),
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
    for t, (parent, fk) in CHILDREN.items():
        add(
            f"trg_{t}_e_draft_only",
            t,
            "BEFORE INSERT OR UPDATE OR DELETE",
            f"phase04_child_of_draft('{parent}', '{fk}')",
        )
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- TG_ARGV[0] = parent revision table, TG_ARGV[1] = FK column of the child: the child changes (INSERT / UPDATE /
-- DELETE) only while its revision is DRAFT; the revision row is share-locked so a concurrent submit waits.
CREATE FUNCTION phase04_child_of_draft() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    pid uuid;
    st text;
BEGIN
    pid := (CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END ->> TG_ARGV[1])::uuid;
    EXECUTE format('SELECT status FROM public.%I WHERE id = $1 FOR SHARE', TG_ARGV[0]) INTO st USING pid;
    IF st IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_%_draft_only: % rows change only while the % is DRAFT (it is %)',
            TG_TABLE_NAME, TG_TABLE_NAME, TG_ARGV[0], coalesce(st, 'missing')
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ units (INV-04-08)
CREATE FUNCTION phase04_uom_conversion_groups() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    SELECT unit_group INTO NEW.from_group FROM public.material_uom WHERE code = NEW.from_uom_id;
    SELECT unit_group INTO NEW.to_group FROM public.material_uom WHERE code = NEW.to_uom_id;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_material_uom_conversion_groups BEFORE INSERT OR UPDATE ON public.material_uom_conversion
    FOR EACH ROW EXECUTE FUNCTION phase04_uom_conversion_groups();

-- ------------------------------------------------------------------------------------------ output unit (DEC-058)
-- a BOM / OPC revision counts in the order unit of its product type: shoe = PAIR, every other type = PIECE
-- (INV-04-09, Gate "shoe pair"); two pieces are never two pairs
CREATE FUNCTION phase04_output_uom_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.identity_style_revision sr
          JOIN public.identity_style st ON st.id = sr.style_id
          JOIN public.identity_product p ON p.id = st.product_id
          JOIN public.identity_product_class pt ON pt.id = p.product_type_id
         WHERE sr.id = NEW.style_revision_id AND pt.uom_code = NEW.output_uom_id) THEN
        RAISE EXCEPTION 'ck_%_output_uom: the output unit is the order unit of the product type (DEC-058)', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_bom_revision_output_uom BEFORE INSERT ON public.engineering_bom_revision
    FOR EACH ROW EXECUTE FUNCTION phase04_output_uom_guard();
CREATE TRIGGER trg_engineering_opc_revision_output_uom BEFORE INSERT ON public.engineering_opc_revision
    FOR EACH ROW EXECUTE FUNCTION phase04_output_uom_guard();

-- ------------------------------------------------------------------------------------------ BOM (BOM-01/02)
CREATE FUNCTION phase04_bom_revision_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.parent_revision_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.engineering_bom_revision
         WHERE id = NEW.parent_revision_id AND style_revision_id = NEW.style_revision_id) THEN
        RAISE EXCEPTION 'ck_engineering_bom_revision_parent_same_style: the parent revision belongs to the same style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.bom_import_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.engineering_bom_import
         WHERE id = NEW.bom_import_id AND state IN ('VALIDATED', 'APPLIED')
           AND (target_style_revision_id IS NULL OR target_style_revision_id = NEW.style_revision_id)) THEN
        RAISE EXCEPTION 'ck_engineering_bom_revision_import_validated: a LEGACY_IMPORT revision comes from a validated import of this style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_bom_revision_guard BEFORE INSERT ON public.engineering_bom_revision
    FOR EACH ROW EXECUTE FUNCTION phase04_bom_revision_guard();

CREATE FUNCTION phase04_bom_import_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.state = 'APPLIED' AND NOT EXISTS (
        SELECT 1 FROM public.engineering_bom_revision
         WHERE id = NEW.applied_bom_revision_id AND bom_import_id = NEW.id AND origin = 'LEGACY_IMPORT') THEN
        RAISE EXCEPTION 'ck_engineering_bom_import_applied_revision: the applied revision is the LEGACY_IMPORT revision of this import'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_bom_import_guard BEFORE INSERT OR UPDATE ON public.engineering_bom_import
    FOR EACH ROW EXECUTE FUNCTION phase04_bom_import_guard();

CREATE FUNCTION phase04_bom_node_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p_rev uuid;
    p_kind text;
BEGIN
    IF NEW.parent_node_id IS NOT NULL AND (TG_OP = 'INSERT' OR NEW.node_kind IS DISTINCT FROM OLD.node_kind) THEN
        SELECT bom_revision_id, node_kind INTO p_rev, p_kind FROM public.engineering_bom_node WHERE id = NEW.parent_node_id;
        IF p_rev IS DISTINCT FROM NEW.bom_revision_id THEN
            RAISE EXCEPTION 'ck_engineering_bom_node_parent_same_revision: the parent node exists in the same BOM revision'
                USING ERRCODE = 'check_violation';
        END IF;
        IF p_kind = 'PART' THEN
            RAISE EXCEPTION 'ck_engineering_bom_node_parent_not_part: a PART is a leaf of the BOM tree'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.node_kind = 'PART' AND OLD.node_kind <> 'PART' AND EXISTS (
        SELECT 1 FROM public.engineering_bom_node WHERE parent_node_id = NEW.id) THEN
        RAISE EXCEPTION 'ck_engineering_bom_node_parent_not_part: a node with children cannot become a PART'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.pattern_dxf_artifact_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.engineering_dxf_artifact WHERE id = NEW.pattern_dxf_artifact_id AND purpose = 'PATTERN') THEN
        RAISE EXCEPTION 'ck_engineering_bom_node_pattern_dxf: the pattern of a part is a PATTERN DXF artifact'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_bom_node_guard BEFORE INSERT OR UPDATE ON public.engineering_bom_node
    FOR EACH ROW EXECUTE FUNCTION phase04_bom_node_guard();

CREATE FUNCTION phase04_bom_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.engineering_bom_node
                    WHERE id = NEW.node_id AND bom_revision_id = NEW.bom_revision_id) THEN
        RAISE EXCEPTION 'ck_engineering_bom_line_node_same_revision: the node of a line is in the same BOM revision'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.waste_rule_revision_id IS NOT NULL
       AND (TG_OP = 'INSERT' OR NEW.waste_rule_revision_id IS DISTINCT FROM OLD.waste_rule_revision_id)
       AND NOT EXISTS (SELECT 1 FROM public.engineering_waste_rule_revision
                        WHERE id = NEW.waste_rule_revision_id AND status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_engineering_bom_line_waste_rule_approved: a RULE waste source names an APPROVED waste-rule revision (DEC-031)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.material_id IS NOT NULL
       AND (TG_OP = 'INSERT' OR NEW.material_id IS DISTINCT FROM OLD.material_id)
       AND NOT EXISTS (SELECT 1 FROM public.material_item
                        WHERE id = NEW.material_id AND status IN ('IMPORTED_UNVERIFIED', 'ACTIVE')) THEN
        RAISE EXCEPTION 'ck_engineering_bom_line_material_live: a resolved line names a live material, never a DISPUTED or RETIRED one (C-127)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_bom_line_guard BEFORE INSERT OR UPDATE ON public.engineering_bom_line
    FOR EACH ROW EXECUTE FUNCTION phase04_bom_line_guard();

-- ------------------------------------------------------------------------------------------ OPC (OPC-01)
CREATE FUNCTION phase04_opc_operation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.bom_node_id IS NOT NULL
       AND (TG_OP = 'INSERT' OR NEW.bom_node_id IS DISTINCT FROM OLD.bom_node_id)
       AND NOT EXISTS (
        SELECT 1 FROM public.engineering_bom_node n
          JOIN public.engineering_bom_revision b ON b.id = n.bom_revision_id
          JOIN public.engineering_opc_revision o ON o.style_revision_id = b.style_revision_id
         WHERE n.id = NEW.bom_node_id AND o.id = NEW.opc_revision_id) THEN
        RAISE EXCEPTION 'ck_engineering_opc_operation_bom_node_style: the worked BOM node belongs to the same style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_opc_operation_guard BEFORE INSERT OR UPDATE ON public.engineering_opc_operation
    FOR EACH ROW EXECUTE FUNCTION phase04_opc_operation_guard();

CREATE FUNCTION phase04_opc_dependency_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    closes_cycle boolean;
BEGIN
    IF NEW.predecessor_id = NEW.successor_id THEN
        RETURN NEW;  -- refused by ck_engineering_opc_dependency_no_self
    END IF;
    IF (SELECT count(*) FROM public.engineering_opc_operation
         WHERE id IN (NEW.predecessor_id, NEW.successor_id) AND opc_revision_id = NEW.opc_revision_id) <> 2 THEN
        RAISE EXCEPTION 'ck_engineering_opc_dependency_same_revision: both operations of an edge are in the edge''s OPC revision'
            USING ERRCODE = 'check_violation';
    END IF;
    -- one writer of edges per revision at a time: the next statement sees every committed edge
    PERFORM pg_advisory_xact_lock(hashtextextended('engineering_opc_dependency:' || NEW.opc_revision_id::text, 0));
    WITH RECURSIVE reach(op) AS (
        SELECT NEW.successor_id
        UNION
        SELECT d.successor_id FROM public.engineering_opc_dependency d JOIN reach r ON d.predecessor_id = r.op
         WHERE d.opc_revision_id = NEW.opc_revision_id
    )
    SELECT EXISTS (SELECT 1 FROM reach WHERE op = NEW.predecessor_id) INTO closes_cycle;
    IF closes_cycle THEN
        RAISE EXCEPTION 'ck_engineering_opc_dependency_acyclic: OPC_DEPENDENCY_CYCLE - this edge closes a dependency cycle (OPC-01)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_opc_dependency_guard BEFORE INSERT ON public.engineering_opc_dependency
    FOR EACH ROW EXECUTE FUNCTION phase04_opc_dependency_guard();

CREATE FUNCTION phase04_resource_requirement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.engineering_opc_operation
                    WHERE id = NEW.operation_id AND opc_revision_id = NEW.opc_revision_id) THEN
        RAISE EXCEPTION 'ck_engineering_opc_resource_requirement_same_revision: the operation is in the requirement''s OPC revision'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.die_revision_id IS NOT NULL AND (TG_OP = 'INSERT' OR NEW.die_revision_id IS DISTINCT FROM OLD.die_revision_id)
            AND NOT EXISTS (SELECT 1 FROM public.engineering_die_revision WHERE id = NEW.die_revision_id AND status = 'APPROVED'))
       OR (NEW.jig_revision_id IS NOT NULL AND (TG_OP = 'INSERT' OR NEW.jig_revision_id IS DISTINCT FROM OLD.jig_revision_id)
            AND NOT EXISTS (SELECT 1 FROM public.engineering_jig_revision WHERE id = NEW.jig_revision_id AND status = 'APPROVED'))
       OR (NEW.cliche_revision_id IS NOT NULL AND (TG_OP = 'INSERT' OR NEW.cliche_revision_id IS DISTINCT FROM OLD.cliche_revision_id)
            AND NOT EXISTS (SELECT 1 FROM public.engineering_cliche_revision WHERE id = NEW.cliche_revision_id AND status = 'APPROVED')) THEN
        RAISE EXCEPTION 'ck_engineering_opc_resource_requirement_tool_approved: a tool requirement names an APPROVED PHASE_03 revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_opc_resource_requirement_guard BEFORE INSERT OR UPDATE
    ON public.engineering_opc_resource_requirement FOR EACH ROW EXECUTE FUNCTION phase04_resource_requirement_guard();

-- ------------------------------------------------------------------------------------------ time study
CREATE FUNCTION phase04_time_study_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bad text;
BEGIN
    IF TG_OP = 'INSERT' AND NOT EXISTS (
        SELECT 1 FROM public.engineering_opc_operation op
          JOIN public.engineering_opc_revision r ON r.id = op.opc_revision_id
         WHERE op.id = NEW.opc_operation_id AND r.id = NEW.opc_revision_id
           AND r.style_revision_id = NEW.style_revision_id AND r.status IN ('DRAFT', 'APPROVED')) THEN
        RAISE EXCEPTION 'ck_engineering_time_study_operation: a study measures an operation of a DRAFT / APPROVED OPC revision of its style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' OR NEW.observer_ids IS DISTINCT FROM OLD.observer_ids THEN
        SELECT e INTO bad FROM jsonb_array_elements(NEW.observer_ids) AS e
         WHERE jsonb_typeof(e) <> 'string'
            OR (e #>> '{}') !~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            OR NOT EXISTS (SELECT 1 FROM public.platform_user u WHERE u.id = (e #>> '{}')::uuid)
         LIMIT 1;
        IF bad IS NOT NULL THEN
            RAISE EXCEPTION 'ck_engineering_time_study_observer_users: observers are platform users (never operators, DEC-080)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_time_study_guard BEFORE INSERT OR UPDATE ON public.engineering_time_study
    FOR EACH ROW EXECUTE FUNCTION phase04_time_study_guard();

CREATE FUNCTION phase04_time_observation_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    s record;
BEGIN
    SELECT status, owner_id, observer_ids INTO s FROM public.engineering_time_study WHERE id = NEW.time_study_id FOR SHARE;
    IF s.status IS DISTINCT FROM 'COLLECTING' THEN
        RAISE EXCEPTION 'ck_engineering_time_observation_collecting: observations are recorded only while the study is COLLECTING'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.observer_id IS DISTINCT FROM s.owner_id AND NOT (s.observer_ids ? NEW.observer_id::text) THEN
        RAISE EXCEPTION 'ck_engineering_time_observation_observer: the observer is the study owner or a listed observer'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_time_observation_guard BEFORE INSERT ON public.engineering_time_observation
    FOR EACH ROW EXECUTE FUNCTION phase04_time_observation_guard();

CREATE FUNCTION phase04_observation_correction_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    last_no integer;
BEGIN
    PERFORM 1 FROM public.engineering_time_observation WHERE id = NEW.observation_id FOR UPDATE;
    SELECT coalesce(max(sequence_no), 0) INTO last_no
      FROM public.engineering_time_observation_correction WHERE observation_id = NEW.observation_id;
    IF NEW.sequence_no <> last_no + 1 THEN
        RAISE EXCEPTION 'ck_engineering_time_obs_correction_contiguous: corrections are numbered without gaps (next %)', last_no + 1
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_time_observation_correction_guard BEFORE INSERT
    ON public.engineering_time_observation_correction FOR EACH ROW EXECUTE FUNCTION phase04_observation_correction_guard();

CREATE FUNCTION phase04_time_standard_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM public.engineering_time_study
                        WHERE id = NEW.study_id AND status = 'CLOSED'
                          AND opc_operation_id = NEW.opc_operation_id AND style_revision_id = NEW.style_revision_id) THEN
            RAISE EXCEPTION 'ck_engineering_time_standard_from_closed_study: a standard is drafted only from a CLOSED study of the same operation and style revision (C-112)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.parent_revision_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.engineering_time_standard
             WHERE id = NEW.parent_revision_id AND style_revision_id = NEW.style_revision_id
               AND opc_operation_id = NEW.opc_operation_id AND method_key = NEW.method_key
               AND resource_config_hash = NEW.resource_config_hash) THEN
            RAISE EXCEPTION 'ck_engineering_time_standard_parent_same_scope: the parent revision has the same scope'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status NOT IN ('DRAFT', 'UNDER_REVIEW') AND NEW.policy_revision_id IS DISTINCT FROM OLD.policy_revision_id THEN
        RAISE EXCEPTION 'ck_engineering_time_standard_policy_fixed: the time policy of a decided standard never changes'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.status = 'APPROVED' AND OLD.status IS DISTINCT FROM 'APPROVED' AND NOT EXISTS (
        SELECT 1 FROM public.engineering_time_policy WHERE id = NEW.policy_revision_id AND status = 'APPROVED' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_engineering_time_standard_policy_approved: RULE_NOT_APPROVED - a standard is approved only under an APPROVED time policy (DEC-011)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'PUBLISHED' AND OLD.status IS DISTINCT FROM 'PUBLISHED' AND NOT EXISTS (
        SELECT 1 FROM public.engineering_opc_operation op
          JOIN public.engineering_opc_revision r ON r.id = op.opc_revision_id
         WHERE op.id = NEW.opc_operation_id AND r.status = 'APPROVED') THEN
        RAISE EXCEPTION 'ck_engineering_time_standard_opc_approved: a standard is published only for an operation of an APPROVED OPC revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_time_standard_guard BEFORE INSERT OR UPDATE ON public.engineering_time_standard
    FOR EACH ROW EXECUTE FUNCTION phase04_time_standard_guard();

-- ------------------------------------------------------------------------------------------ production sheet
CREATE FUNCTION phase04_production_sheet_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.pdf_document_revision_id IS NOT NULL
           AND NEW.pdf_document_revision_id IS DISTINCT FROM OLD.pdf_document_revision_id THEN
            RAISE EXCEPTION 'ck_engineering_production_sheet_pdf_once: the PDF of an issued sheet is set once'
                USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.identity_serial s
          JOIN public.engineering_technical_package p ON p.style_revision_id = s.style_revision_id
          JOIN public.engineering_bom_revision b ON b.style_revision_id = s.style_revision_id
          JOIN public.engineering_opc_revision o ON o.style_revision_id = s.style_revision_id
          JOIN public.identity_serial_snapshot sn ON sn.serial_id = s.id
         WHERE s.id = NEW.serial_id AND p.id = NEW.technical_package_id AND p.status = 'RELEASED'
           AND b.id = NEW.bom_revision_id AND b.status = 'APPROVED'
           AND o.id = NEW.opc_revision_id AND o.status = 'APPROVED'
           AND sn.id = NEW.serial_snapshot_id) THEN
        RAISE EXCEPTION 'ck_engineering_production_sheet_released: a sheet is issued from a RELEASED package with APPROVED BOM / OPC revisions of the serial''s style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_production_sheet_guard BEFORE INSERT OR UPDATE ON public.engineering_production_sheet
    FOR EACH ROW EXECUTE FUNCTION phase04_production_sheet_guard();
"""

FUNCTIONS_REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_engineering_production_sheet_guard ON public.engineering_production_sheet;
DROP FUNCTION IF EXISTS phase04_production_sheet_guard();
DROP TRIGGER IF EXISTS trg_engineering_time_standard_guard ON public.engineering_time_standard;
DROP FUNCTION IF EXISTS phase04_time_standard_guard();
DROP TRIGGER IF EXISTS trg_engineering_time_observation_correction_guard ON public.engineering_time_observation_correction;
DROP FUNCTION IF EXISTS phase04_observation_correction_guard();
DROP TRIGGER IF EXISTS trg_engineering_time_observation_guard ON public.engineering_time_observation;
DROP FUNCTION IF EXISTS phase04_time_observation_guard();
DROP TRIGGER IF EXISTS trg_engineering_time_study_guard ON public.engineering_time_study;
DROP FUNCTION IF EXISTS phase04_time_study_guard();
DROP TRIGGER IF EXISTS trg_engineering_opc_resource_requirement_guard ON public.engineering_opc_resource_requirement;
DROP FUNCTION IF EXISTS phase04_resource_requirement_guard();
DROP TRIGGER IF EXISTS trg_engineering_opc_dependency_guard ON public.engineering_opc_dependency;
DROP FUNCTION IF EXISTS phase04_opc_dependency_guard();
DROP TRIGGER IF EXISTS trg_engineering_opc_operation_guard ON public.engineering_opc_operation;
DROP FUNCTION IF EXISTS phase04_opc_operation_guard();
DROP TRIGGER IF EXISTS trg_engineering_bom_line_guard ON public.engineering_bom_line;
DROP FUNCTION IF EXISTS phase04_bom_line_guard();
DROP TRIGGER IF EXISTS trg_engineering_bom_node_guard ON public.engineering_bom_node;
DROP FUNCTION IF EXISTS phase04_bom_node_guard();
DROP TRIGGER IF EXISTS trg_engineering_bom_import_guard ON public.engineering_bom_import;
DROP FUNCTION IF EXISTS phase04_bom_import_guard();
DROP TRIGGER IF EXISTS trg_engineering_bom_revision_guard ON public.engineering_bom_revision;
DROP FUNCTION IF EXISTS phase04_bom_revision_guard();
DROP TRIGGER IF EXISTS trg_material_uom_conversion_groups ON public.material_uom_conversion;
DROP FUNCTION IF EXISTS phase04_uom_conversion_groups();
DROP TRIGGER IF EXISTS trg_engineering_opc_revision_output_uom ON public.engineering_opc_revision;
DROP TRIGGER IF EXISTS trg_engineering_bom_revision_output_uom ON public.engineering_bom_revision;
DROP FUNCTION IF EXISTS phase04_output_uom_guard();
DROP FUNCTION IF EXISTS phase04_child_of_draft();
"""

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
        cur.execute(CONSTRAINTS_SQL, [list(PHASE04_TABLES)])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = _conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(f"ALTER TABLE public.{_q(table)} RENAME CONSTRAINT {_q(conname)} TO {_q(new)}")
            cur.execute(
                f"COMMENT ON CONSTRAINT {_q(new)} ON public.{_q(table)} IS {_lit(COMMENT_PREFIX + conname)}"
            )
        cur.execute(INDEXES_SQL, [list(PHASE04_TABLES)])
        for idxname, table, cols, _comment in cur.fetchall():
            if idxname.startswith(("ix_", "uq_", "ex_")):
                continue
            new = _conventional("ix", table, list(cols), "_like" if idxname.endswith("_like") else "")
            cur.execute(f"ALTER INDEX public.{_q(idxname)} RENAME TO {_q(new)}")
            cur.execute(f"COMMENT ON INDEX public.{_q(new)} IS {_lit(COMMENT_PREFIX + idxname)}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(CONSTRAINTS_SQL, [list(PHASE04_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(COMMENT_PREFIX):
                old = comment.removeprefix(COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_q(conname)} ON public.{_q(table)} IS NULL")
                cur.execute(f"ALTER TABLE public.{_q(table)} RENAME CONSTRAINT {_q(conname)} TO {_q(old)}")
        cur.execute(INDEXES_SQL, [list(PHASE04_TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(COMMENT_PREFIX):
                old = comment.removeprefix(COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{_q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{_q(idxname)} RENAME TO {_q(old)}")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0039_phase04_schema"),
    ]

    operations = [
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
    ]
