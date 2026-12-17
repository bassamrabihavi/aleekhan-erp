"""Engineering BOM tables (PHASE_04 / 04.2): material roles, controlled colour / finish / print lists, waste
rules, legacy BOM imports, BOM revisions (per style revision), the BOM node tree and the material lines.

Design: docs/discovery/DATA_TABLE.md "PHASE_04 / 04.1 additions" sections 1, 3, 8; STATE_TRANSITIONS.md 7.1,
7.3; docs/db/ERD.md section 9; conflicts C-104 ... C-145. Decision recommendations built in (all still OPEN,
every one reversible; control/decisions/DEC-010_PACKET.md):

* DEC-078 (N-5) recommendation: a BOM revision belongs to a **style revision**; it may be created by copying a
  product base (another style's revision, ``copied_from_bom_revision``) or from an applied legacy import
  (``bom_import``); this lineage, the parent revision and the origin are never rewritten (0040).
* DEC-031 (a) recommendation: every material is one **row** (role + display order; «خرجکار n» is derived
  for display, never a column - BOM-01, C-105) with its own material, colour, finish, print, unit, net
  quantity and waste. Waste says where it comes from: ``RULE`` (an APPROVED waste-rule revision, value
  copied) or ``LINE`` (an engineer's value with a reason); ``UNKNOWN`` = no value. There is no default
  waste; NULL is "unknown", 0 is a real value (INV-04-03).
* No UNIQUE on (revision, material): two lines with the same material and a different usage are allowed
  (C-128); the slot (revision, node, role, display order) is unique and deferrable (re-ordering).
* An APPROVED / SUPERSEDED / REJECTED revision and everything under it are frozen (INV-04-05, 0040).

No cost / price column (C-143, INV-04-16). Triggers and FK names: migration 0040.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Deferrable, F, Q, UniqueConstraint

from platform_core.engineering.models import (
    ToolRevision,
    _audit_indexes,
    _fk,
    _json_array,
    _row_version,
    revision_constraints,
    revision_indexes,
)
from platform_core.material.models import MaterialKind
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    SHA256_PATTERN,
    Provenance,
    ProvenanceKind,
    SourceProvenance,
    in_values,
    min_length,
    provenance_constraints,
    provenance_indexes,
    trimmed_nonempty,
)

ROLE_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{1,31}$"


def _qty(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=18, decimal_places=6, null=null, blank=null)


def _rate(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    """Waste as a fraction of the net quantity (numeric(9,6), >= 0)."""
    return models.DecimalField(max_digits=9, decimal_places=6, null=null, blank=null)


class CatalogueStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired"


# ===================================================================================== catalogues
class MaterialRole(AuditColumns):
    """Extensible role list (05_06 DATA_MODEL l.7). Seeded with the seven handoff codes only (0041); the full
    list is DEC-031."""

    code = models.CharField(max_length=32, primary_key=True)
    label_fa = models.CharField(max_length=60)
    display_prefix_fa = models.CharField(max_length=30, blank=True, db_default="")  # «خرجکار», «آستر»
    sort_order = models.IntegerField(db_default=0)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.ACTIVE
    )
    provenance = models.CharField(max_length=16, choices=Provenance.choices, db_default=Provenance.SYS)

    class Meta:
        db_table = "engineering_material_role"
        constraints = [
            CheckConstraint(
                condition=Q(code__regex=ROLE_CODE_PATTERN), name="ck_engineering_material_role_code"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("label_fa"), name="ck_engineering_material_role_label"
            ),
            CheckConstraint(condition=Q(sort_order__gte=0), name="ck_engineering_material_role_sort"),
            CheckConstraint(
                condition=in_values("status", CatalogueStatus.values),
                name="ck_engineering_material_role_status",
            ),
            CheckConstraint(
                condition=in_values("provenance", Provenance.values), name="ck_engineering_material_role_prov"
            ),
            _row_version("engineering_material_role"),
        ]
        indexes = _audit_indexes("emrole")

    def __str__(self) -> str:
        return self.code


class ControlledValue(AuditColumns):
    """A short controlled list value (DEC-031 (a)); the old free texts stay in ``legacy_texts``."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label_fa = models.CharField(max_length=100)
    label_folded = models.CharField(max_length=100)  # search key (folding by the engine)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.ACTIVE
    )
    legacy_texts = models.JSONField(default=list)

    class Meta:
        abstract = True


def controlled_constraints(stem: str) -> list[models.BaseConstraint]:
    return [
        UniqueConstraint(
            fields=["label_folded"],
            condition=Q(status=CatalogueStatus.ACTIVE),
            name=f"uq_{stem}_label_active",
        ),
        CheckConstraint(condition=trimmed_nonempty("label_fa"), name=f"ck_{stem}_label"),
        CheckConstraint(condition=trimmed_nonempty("label_folded"), name=f"ck_{stem}_folded"),
        CheckConstraint(condition=in_values("status", CatalogueStatus.values), name=f"ck_{stem}_status"),
        CheckConstraint(condition=_json_array("legacy_texts"), name=f"ck_{stem}_legacy_array"),
        _row_version(stem),
    ]


class Colour(ControlledValue):
    class Meta:
        db_table = "engineering_colour"
        constraints = controlled_constraints("engineering_colour")
        indexes = _audit_indexes("ecolour")


class Finish(ControlledValue):
    class Meta:
        db_table = "engineering_finish"
        constraints = controlled_constraints("engineering_finish")
        indexes = _audit_indexes("efinish")


class PrintType(ControlledValue):
    class Meta:
        db_table = "engineering_print_type"
        constraints = controlled_constraints("engineering_print_type")
        indexes = _audit_indexes("eprint")


# ===================================================================================== waste rules
class WasteScope(models.TextChoices):
    ROLE = "ROLE", "Material role"
    MATERIAL_KIND = "MATERIAL_KIND", "Material kind"
    MATERIAL = "MATERIAL", "One material"


class WasteRule(AuditColumns):
    """Optional library of waste rates (DEC-031 (b), later on top of (a)); approval of a revision stays closed
    under the approved DEC-031 (a) - no signed waste table (engine)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scope_kind = models.CharField(max_length=16, choices=WasteScope.choices)
    role = models.ForeignKey(
        "platform_core.MaterialRole",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        db_column="role_code",
    )
    material_kind = models.CharField(max_length=12, null=True, blank=True)
    material = _fk("platform_core.MaterialItem", null=True)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.ACTIVE
    )

    class Meta:
        db_table = "engineering_waste_rule"
        constraints = [
            UniqueConstraint(
                fields=["scope_kind", "role", "material_kind", "material"],
                condition=Q(status=CatalogueStatus.ACTIVE),
                nulls_distinct=False,
                name="uq_engineering_waste_rule_scope_active",
            ),
            CheckConstraint(
                condition=in_values("scope_kind", WasteScope.values), name="ck_engineering_waste_rule_scope"
            ),
            CheckConstraint(
                condition=Q(
                    scope_kind=WasteScope.ROLE,
                    role__isnull=False,
                    material_kind__isnull=True,
                    material__isnull=True,
                )
                | Q(
                    scope_kind=WasteScope.MATERIAL_KIND,
                    role__isnull=True,
                    material_kind__isnull=False,
                    material__isnull=True,
                )
                | Q(
                    scope_kind=WasteScope.MATERIAL,
                    role__isnull=True,
                    material_kind__isnull=True,
                    material__isnull=False,
                ),
                name="ck_engineering_waste_rule_scope_ref",
            ),
            CheckConstraint(
                condition=Q(material_kind__isnull=True) | in_values("material_kind", MaterialKind.values),
                name="ck_engineering_waste_rule_material_kind",
            ),
            CheckConstraint(
                condition=in_values("status", CatalogueStatus.values), name="ck_engineering_waste_rule_status"
            ),
            _row_version("engineering_waste_rule"),
        ]
        indexes = [
            models.Index(fields=["role"], name="ix_ewrule_role"),
            models.Index(fields=["material"], name="ix_ewrule_material"),
            *_audit_indexes("ewrule"),
        ]


class WasteBasis(models.TextChoices):
    FRACTION_OF_NET = "FRACTION_OF_NET", "Fraction of the net quantity"


class WasteRuleRevision(ToolRevision):
    waste_rule = _fk("platform_core.WasteRule")
    waste_rate = _rate()
    basis = models.CharField(max_length=16, choices=WasteBasis.choices, db_default=WasteBasis.FRACTION_OF_NET)
    reason = models.TextField()

    class Meta:
        db_table = "engineering_waste_rule_revision"
        constraints = [
            *revision_constraints("engineering_waste_rule_revision", "waste_rule"),
            CheckConstraint(condition=Q(waste_rate__gte=0), name="ck_engineering_waste_rule_revision_rate"),
            CheckConstraint(
                condition=in_values("basis", WasteBasis.values),
                name="ck_engineering_waste_rule_revision_basis",
            ),
            CheckConstraint(
                condition=min_length("reason", 3), name="ck_engineering_waste_rule_revision_reason"
            ),
        ]
        indexes = [models.Index(fields=["waste_rule"], name="ix_ewrrev_rule"), *revision_indexes("ewrrev")]


# ===================================================================================== legacy BOM import
class BomImportState(models.TextChoices):
    STAGED = "STAGED", "Staged"
    VALIDATED = "VALIDATED", "Validated (dry run)"
    APPLIED = "APPLIED", "Applied as a DRAFT BOM revision"
    FAILED = "FAILED", "Failed"


class BomImport(AuditColumns):
    """One legacy BOM workbook read as data (never executed). Same file + layout = same import. Applying needs
    the engineering-confirmed column map (DEC-031); unmapped cells are never dropped."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_revision = _fk("platform_core.DocumentRevision")
    import_batch = _fk("platform_core.ImportBatch", null=True)
    source_sha256 = models.CharField(max_length=64)
    layout_version = models.CharField(max_length=32)
    state = models.CharField(max_length=10, choices=BomImportState.choices, db_default=BomImportState.STAGED)
    rows_total = models.IntegerField(db_default=0)
    rows_mapped = models.IntegerField(db_default=0)
    rows_unmapped = models.IntegerField(db_default=0)
    conflicts = models.IntegerField(db_default=0)
    unmapped_cells = models.JSONField(default=list)  # [{sheet, address, raw}]
    target_style_revision = _fk("platform_core.StyleRevision", null=True)
    applied_bom_revision = _fk("platform_core.BomRevision", null=True)
    failure_code = models.CharField(max_length=64, blank=True, db_default="")

    class Meta:
        db_table = "engineering_bom_import"
        constraints = [
            UniqueConstraint(
                fields=["source_sha256", "layout_version"], name="uq_engineering_bom_import_file_layout"
            ),
            CheckConstraint(
                condition=Q(source_sha256__regex=SHA256_PATTERN), name="ck_engineering_bom_import_sha256"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("layout_version"), name="ck_engineering_bom_import_layout"
            ),
            CheckConstraint(
                condition=in_values("state", BomImportState.values), name="ck_engineering_bom_import_state"
            ),
            CheckConstraint(
                condition=Q(rows_total__gte=0, rows_mapped__gte=0, rows_unmapped__gte=0, conflicts__gte=0)
                & Q(rows_total__gte=F("rows_mapped") + F("rows_unmapped")),
                name="ck_engineering_bom_import_counts",
            ),
            CheckConstraint(
                condition=_json_array("unmapped_cells"), name="ck_engineering_bom_import_unmapped"
            ),
            CheckConstraint(
                condition=(Q(state=BomImportState.APPLIED) & Q(applied_bom_revision__isnull=False))
                | (~Q(state=BomImportState.APPLIED) & Q(applied_bom_revision__isnull=True)),
                name="ck_engineering_bom_import_applied",
            ),
            CheckConstraint(
                condition=~Q(state=BomImportState.FAILED) | ~Q(failure_code=""),
                name="ck_engineering_bom_import_failure_code",
            ),
            _row_version("engineering_bom_import"),
        ]
        indexes = [
            models.Index(fields=["document_revision"], name="ix_ebimp_document"),
            models.Index(fields=["import_batch"], name="ix_ebimp_batch"),
            models.Index(fields=["target_style_revision"], name="ix_ebimp_style_rev"),
            models.Index(fields=["applied_bom_revision"], name="ix_ebimp_applied"),
            *_audit_indexes("ebimp"),
        ]


class ColumnMapStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed by the dry-run reader"
    CONFIRMED = "CONFIRMED", "Confirmed by engineering (apply still closed, DEC-031 (a))"
    REJECTED = "REJECTED", "Rejected by engineering"


class BomImportColumnMap(AuditColumns):
    """PHASE_04 / 04.6 (DEC-031 (a) APPROVED): the column map the dry-run reader PROPOSES for one legacy BOM
    import (header text -> BOM line field, or ``null`` = unmapped) and engineering's decision on it.

    The reader runs as the system (``created_by`` NULL); the decider is an engineering approver who is not
    the person who staged the import (engine; maker-checker). A decision never applies anything:
    ``applyBomImport`` stays ``RULE_NOT_APPROVED`` until a reviewed change opens it. One map per import (a
    re-run returns it); the staged lines live in the integration batch (``import_batch``, source
    ``legacy_bom_xlsx``)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bom_import = _fk("platform_core.BomImport")
    import_batch = _fk("platform_core.ImportBatch")
    reader_version = models.CharField(max_length=32)
    header_fingerprint = models.CharField(max_length=64)  # SHA-256 of the canonical header layout
    proposed_map = (
        models.JSONField()
    )  # {"sheets": [{sheet, header_row, columns: [{column, header, target}]}]}
    status = models.CharField(
        max_length=10, choices=ColumnMapStatus.choices, db_default=ColumnMapStatus.PROPOSED
    )
    decided_by = models.ForeignKey(
        "platform_core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_bom_import_column_map"
        constraints = [
            UniqueConstraint(fields=["bom_import"], name="uq_engineering_bom_import_column_map_import"),
            CheckConstraint(
                condition=trimmed_nonempty("reader_version"),
                name="ck_engineering_bom_import_column_map_reader",
            ),
            CheckConstraint(
                condition=Q(header_fingerprint__regex=SHA256_PATTERN),
                name="ck_engineering_bom_import_column_map_fingerprint",
            ),
            CheckConstraint(
                condition=Q(proposed_map__has_key="sheets"),
                name="ck_engineering_bom_import_column_map_shape",
            ),
            CheckConstraint(
                condition=in_values("status", ColumnMapStatus.values),
                name="ck_engineering_bom_import_column_map_status",
            ),
            CheckConstraint(
                condition=(
                    Q(status=ColumnMapStatus.PROPOSED)
                    & Q(decided_by__isnull=True, decided_at__isnull=True, decision_reason="")
                )
                | (
                    ~Q(status=ColumnMapStatus.PROPOSED)
                    & Q(decided_by__isnull=False, decided_at__isnull=False)
                    & Q(min_length("decision_reason", 3))
                ),
                name="ck_engineering_bom_import_column_map_decision",
            ),
            _row_version("engineering_bom_import_column_map"),
        ]
        indexes = [
            models.Index(fields=["import_batch"], name="ix_ebicm_batch"),
            models.Index(fields=["status"], name="ix_ebicm_status"),
            models.Index(fields=["decided_by"], name="ix_ebicm_decided_by"),
            *_audit_indexes("ebicm"),
        ]


# ============================================================================ BOM revision / tree / lines
class BomOrigin(models.TextChoices):
    MANUAL = "MANUAL", "Entered in the platform"
    COPY = "COPY", "Copied from another BOM revision (product base, DEC-078)"
    LEGACY_IMPORT = "LEGACY_IMPORT", "Applied legacy import (DEC-031 column map)"


class BomRevision(ToolRevision):
    bom_no = models.CharField(max_length=32)  # technical number (engine, platform_number_counter)
    style_revision = _fk("platform_core.StyleRevision")
    output_uom = _fk("platform_core.UnitOfMeasure")  # PIECE / PAIR of the product type (DEC-058)
    origin = models.CharField(max_length=16, choices=BomOrigin.choices, db_default=BomOrigin.MANUAL)
    copied_from_bom_revision = _fk("platform_core.BomRevision", null=True)
    bom_import = _fk("platform_core.BomImport", null=True)
    change_request = _fk("platform_core.EngineeringChangeRequest", null=True)
    note = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_bom_revision"
        constraints = [
            *revision_constraints("engineering_bom_revision", "style_revision"),
            UniqueConstraint(fields=["bom_no"], name="uq_engineering_bom_revision_bom_no"),
            CheckConstraint(condition=trimmed_nonempty("bom_no"), name="ck_engineering_bom_revision_bom_no"),
            CheckConstraint(
                condition=in_values("origin", BomOrigin.values), name="ck_engineering_bom_revision_origin"
            ),
            CheckConstraint(
                condition=(Q(origin=BomOrigin.COPY) & Q(copied_from_bom_revision__isnull=False))
                | (~Q(origin=BomOrigin.COPY) & Q(copied_from_bom_revision__isnull=True)),
                name="ck_engineering_bom_revision_copy_source",
            ),
            CheckConstraint(
                condition=(Q(origin=BomOrigin.LEGACY_IMPORT) & Q(bom_import__isnull=False))
                | (~Q(origin=BomOrigin.LEGACY_IMPORT) & Q(bom_import__isnull=True)),
                name="ck_engineering_bom_revision_import_source",
            ),
            CheckConstraint(
                condition=~Q(copied_from_bom_revision=F("id")),
                name="ck_engineering_bom_revision_not_own_copy",
            ),
        ]
        indexes = [
            models.Index(fields=["style_revision", "status"], name="ix_ebrev_style_status"),
            models.Index(fields=["output_uom"], name="ix_ebrev_output_uom"),
            models.Index(fields=["copied_from_bom_revision"], name="ix_ebrev_copied_from"),
            models.Index(fields=["bom_import"], name="ix_ebrev_import"),
            models.Index(fields=["change_request"], name="ix_ebrev_ecr"),
            *revision_indexes("ebrev"),
        ]

    def __str__(self) -> str:
        return f"{self.bom_no} r{self.revision_no}"


class NodeKind(models.TextChoices):
    PRODUCT = "PRODUCT", "Product (root, 1 output unit)"
    ASSEMBLY = "ASSEMBLY", "Assembly"
    PART = "PART", "Part (cut piece)"


class Mirror(models.TextChoices):
    NONE = "NONE", "No mirror"
    PAIR_LEFT_RIGHT = "PAIR_LEFT_RIGHT", "Left / right pair"


class BomNode(AuditColumns):
    """Node of the product tree (BOM-02). Exactly one PRODUCT root per revision (quantity 1 = one output
    unit); the parent is in the same revision, is never a PART and never changes (0040: no cycle possible)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bom_revision = _fk("platform_core.BomRevision")
    parent_node = _fk("platform_core.BomNode", null=True)
    node_kind = models.CharField(max_length=8, choices=NodeKind.choices)
    name_fa = models.CharField(max_length=200)
    qty_per_parent = _qty()
    qty_uom = _fk("platform_core.MaterialUom", null=True)
    sort_order = models.IntegerField(db_default=0)
    # PART only (listGH cut row)
    pattern_dxf_artifact = _fk("platform_core.DxfArtifact", null=True)
    die_revision = _fk("platform_core.DieRevision", null=True)
    skiving_plan = _fk("platform_core.SkivingPlan", null=True)
    print_type = _fk("platform_core.PrintType", null=True)
    cut_qty_per_unit = models.IntegerField(null=True, blank=True)
    mirror = models.CharField(max_length=16, choices=Mirror.choices, db_default=Mirror.NONE)
    crop_direction = models.CharField(max_length=60, blank=True, db_default="")
    cut_mix_label = models.CharField(max_length=60, blank=True, db_default="")  # listGH «ترکیب برش»

    class Meta:
        db_table = "engineering_bom_node"
        constraints = [
            UniqueConstraint(
                fields=["bom_revision"],
                condition=Q(parent_node__isnull=True),
                name="uq_engineering_bom_node_one_root",
            ),
            UniqueConstraint(
                fields=["bom_revision", "parent_node", "name_fa"],
                nulls_distinct=False,
                name="uq_engineering_bom_node_sibling_name",
            ),
            CheckConstraint(
                condition=in_values("node_kind", NodeKind.values), name="ck_engineering_bom_node_kind"
            ),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_engineering_bom_node_name"),
            CheckConstraint(
                condition=(Q(node_kind=NodeKind.PRODUCT) & Q(parent_node__isnull=True, qty_per_parent=1))
                | (~Q(node_kind=NodeKind.PRODUCT) & Q(parent_node__isnull=False, qty_uom__isnull=False)),
                name="ck_engineering_bom_node_root",
            ),
            CheckConstraint(condition=~Q(parent_node=F("id")), name="ck_engineering_bom_node_not_own_parent"),
            CheckConstraint(condition=Q(qty_per_parent__gt=0), name="ck_engineering_bom_node_qty_pos"),
            CheckConstraint(condition=Q(sort_order__gte=0), name="ck_engineering_bom_node_sort"),
            CheckConstraint(
                condition=in_values("mirror", Mirror.values), name="ck_engineering_bom_node_mirror"
            ),
            CheckConstraint(
                condition=Q(node_kind=NodeKind.PART)
                | Q(
                    pattern_dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    skiving_plan__isnull=True,
                    print_type__isnull=True,
                    cut_qty_per_unit__isnull=True,
                    mirror=Mirror.NONE,
                    crop_direction="",
                    cut_mix_label="",
                ),
                name="ck_engineering_bom_node_part_fields",
            ),
            CheckConstraint(
                condition=Q(cut_qty_per_unit__isnull=True) | Q(cut_qty_per_unit__gte=1),
                name="ck_engineering_bom_node_cut_qty",
            ),
            _row_version("engineering_bom_node"),
        ]
        indexes = [
            models.Index(fields=["bom_revision", "parent_node"], name="ix_ebnode_tree"),
            models.Index(fields=["parent_node"], name="ix_ebnode_parent"),
            models.Index(fields=["qty_uom"], name="ix_ebnode_uom"),
            models.Index(fields=["pattern_dxf_artifact"], name="ix_ebnode_dxf"),
            models.Index(fields=["die_revision"], name="ix_ebnode_die_rev"),
            models.Index(fields=["skiving_plan"], name="ix_ebnode_skiving"),
            models.Index(fields=["print_type"], name="ix_ebnode_print"),
            *_audit_indexes("ebnode"),
        ]


class WasteSource(models.TextChoices):
    RULE = "RULE", "Approved waste-rule revision (value copied)"
    LINE = "LINE", "Engineer's value with a reason"
    UNKNOWN = "UNKNOWN", "Unknown (blocks submission)"


class LineResolution(models.TextChoices):
    RESOLVED = "RESOLVED", "Material resolved"
    UNRESOLVED = "UNRESOLVED", "Raw text only (blocks approval)"
    CONFLICT = "CONFLICT", "Code / name conflict (BOM_MATERIAL_CODE_NAME_CONFLICT)"


class LineOrigin(models.TextChoices):
    MANUAL = "MANUAL", "Entered by engineering"
    PROPOSED_IMPORT = "PROPOSED_IMPORT", "Proposed by a legacy import"
    PROPOSED_DXF = "PROPOSED_DXF", "Proposed from a DXF"


class BomLine(SourceProvenance, AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bom_revision = _fk("platform_core.BomRevision")
    node = _fk("platform_core.BomNode")
    role = models.ForeignKey(
        "platform_core.MaterialRole",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        db_column="role_code",
    )
    display_order = models.IntegerField()
    material = _fk("platform_core.MaterialItem", null=True)
    material_text_raw = models.CharField(max_length=300, blank=True, db_default="")
    material_code_snapshot = models.CharField(max_length=32, blank=True, db_default="")
    colour = _fk("platform_core.Colour", null=True)
    finish = _fk("platform_core.Finish", null=True)
    print_type = _fk("platform_core.PrintType", null=True)
    net_qty = _qty(null=True)  # NULL = unknown, 0 = zero
    qty_uom = _fk("platform_core.MaterialUom", null=True)
    waste_rate = _rate(null=True)  # fraction of net; NULL = unknown
    waste_source = models.CharField(max_length=8, choices=WasteSource.choices, db_default=WasteSource.UNKNOWN)
    waste_rule_revision = _fk("platform_core.WasteRuleRevision", null=True)
    waste_reason = models.TextField(blank=True, db_default="")
    usage_location = models.CharField(max_length=200, blank=True, db_default="")
    required_grade_text = models.CharField(max_length=100, blank=True, db_default="")
    alternative_set_label = models.CharField(max_length=60, blank=True, db_default="")
    resolution = models.CharField(
        max_length=10, choices=LineResolution.choices, db_default=LineResolution.UNRESOLVED
    )
    origin = models.CharField(max_length=16, choices=LineOrigin.choices, db_default=LineOrigin.MANUAL)
    dxf_artifact = _fk("platform_core.DxfArtifact", null=True)

    class Meta:
        db_table = "engineering_bom_line"
        constraints = [
            # C-128: the slot is unique, the material is not; deferrable so a re-order is one statement set
            UniqueConstraint(
                fields=["bom_revision", "node", "role", "display_order"],
                deferrable=Deferrable.DEFERRED,
                name="uq_engineering_bom_line_slot",
            ),
            CheckConstraint(condition=Q(display_order__gte=1), name="ck_engineering_bom_line_display_order"),
            CheckConstraint(
                condition=Q(net_qty__isnull=True) | Q(net_qty__gte=0),
                name="ck_engineering_bom_line_net_qty_nonneg",
            ),
            CheckConstraint(
                condition=Q(net_qty__isnull=True) | Q(qty_uom__isnull=False),
                name="ck_engineering_bom_line_qty_unit",
            ),
            CheckConstraint(
                condition=Q(waste_rate__isnull=True) | Q(waste_rate__gte=0),
                name="ck_engineering_bom_line_waste_nonneg",
            ),
            CheckConstraint(
                condition=in_values("waste_source", WasteSource.values),
                name="ck_engineering_bom_line_waste_source_enum",
            ),
            # DEC-031 (a): every waste value says where it comes from; no default
            CheckConstraint(
                condition=Q(
                    waste_source=WasteSource.RULE, waste_rule_revision__isnull=False, waste_rate__isnull=False
                )
                | (
                    Q(
                        waste_source=WasteSource.LINE,
                        waste_rule_revision__isnull=True,
                        waste_rate__isnull=False,
                    )
                    & Q(min_length("waste_reason", 3))
                )
                | Q(
                    waste_source=WasteSource.UNKNOWN,
                    waste_rule_revision__isnull=True,
                    waste_rate__isnull=True,
                ),
                name="ck_engineering_bom_line_waste_source",
            ),
            CheckConstraint(
                condition=in_values("resolution", LineResolution.values),
                name="ck_engineering_bom_line_resolution_enum",
            ),
            CheckConstraint(
                condition=(Q(resolution=LineResolution.RESOLVED) & Q(material__isnull=False))
                | (~Q(resolution=LineResolution.RESOLVED) & Q(material__isnull=True)),
                name="ck_engineering_bom_line_resolution_material",
            ),
            CheckConstraint(
                condition=Q(material__isnull=False) | ~Q(material_text_raw=""),
                name="ck_engineering_bom_line_material_evidence",
            ),
            CheckConstraint(
                condition=in_values("origin", LineOrigin.values), name="ck_engineering_bom_line_origin"
            ),
            CheckConstraint(
                condition=(Q(origin=LineOrigin.PROPOSED_DXF) & Q(dxf_artifact__isnull=False))
                | (~Q(origin=LineOrigin.PROPOSED_DXF) & Q(dxf_artifact__isnull=True)),
                name="ck_engineering_bom_line_dxf_origin",
            ),
            CheckConstraint(
                condition=~Q(origin=LineOrigin.PROPOSED_IMPORT) | Q(provenance_kind=ProvenanceKind.IMP),
                name="ck_engineering_bom_line_import_origin",
            ),
            *provenance_constraints("engineering_bom_line"),
            _row_version("engineering_bom_line"),
        ]
        indexes = [
            models.Index(fields=["bom_revision", "role", "display_order"], name="ix_ebline_rev_role"),
            models.Index(fields=["node"], name="ix_ebline_node"),
            models.Index(fields=["role"], name="ix_ebline_role"),
            models.Index(fields=["material"], name="ix_ebline_material"),
            models.Index(fields=["colour"], name="ix_ebline_colour"),
            models.Index(fields=["finish"], name="ix_ebline_finish"),
            models.Index(fields=["print_type"], name="ix_ebline_print"),
            models.Index(fields=["qty_uom"], name="ix_ebline_uom"),
            models.Index(fields=["waste_rule_revision"], name="ix_ebline_waste_rule"),
            models.Index(fields=["dxf_artifact"], name="ix_ebline_dxf"),
            *provenance_indexes("ebline"),
            *_audit_indexes("ebline"),
        ]
