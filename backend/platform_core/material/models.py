"""Material master tables (PHASE_04 / 04.2; Warehouse / master-data steward; DEC-076 (a) recommendation:
minimal, read-only master imported from the Rahkaran item list, the steward approves aliases and unit
conversions).

Design: docs/discovery/DATA_TABLE.md "PHASE_04 / 04.1 additions" section 2, STATE_TRANSITIONS.md 7.4,
docs/db/ERD.md section 9, conflicts C-107, C-108, C-127 (docs/discovery/PHASE_04_DISCOVERY.md section 3).

* ``MaterialUom``: consumption units with a unit group (COUNT / LENGTH / AREA / WEIGHT / VOLUME). Separate
  from the order units ``identity_unit_of_measure`` (DEC-058, C-108). **No unit is seeded**: the list comes
  from the sources (PHASE_04_DECISION_INPUTS section 7). The group of a unit never changes (0040).
* ``MaterialUomConversion``: PROPOSED -> APPROVED (decider != proposer) -> RETIRED; never automatic. A factor
  across unit groups is only material-specific (CHECK). The two group columns are copied from the units by the
  0040 trigger (the CHECK then compares them) - INV-04-08.
* ``MaterialItem``: Rahkaran item code as TEXT in its own namespace ``rahkaran_item`` (format unknown, C-127:
  never assumed Code14, never a number). Duplicates with a different name are imported as DISPUTED (never
  merged); the code is UNIQUE only among IMPORTED_UNVERIFIED / ACTIVE items. Status changes only by an import.
* ``MaterialAlias``: raw text -> material, approved by a steward who is not the proposer; one APPROVED meaning
  per folded text.

No cost, price or supplier column (C-143, INV-04-16). Triggers: migration 0040.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint

from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    Provenance,
    SourceProvenance,
    in_values,
    min_length,
    provenance_constraints,
    provenance_indexes,
    trimmed_nonempty,
)

UOM_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{0,15}$"
RAHKARAN_ITEM_NAMESPACE = "rahkaran_item"


def _user_fk() -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        "platform_core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
    )


def _fk(to: str, *, null: bool = False) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        to, on_delete=models.PROTECT, null=null, blank=null, related_name="+", db_index=False
    )


class UnitGroup(models.TextChoices):
    COUNT = "COUNT", "Count (عدد / جفت)"
    LENGTH = "LENGTH", "Length"
    AREA = "AREA", "Area"
    WEIGHT = "WEIGHT", "Weight"
    VOLUME = "VOLUME", "Volume"


class CatalogueStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired"


class MaterialUom(AuditColumns):
    code = models.CharField(max_length=16, primary_key=True)
    label_fa = models.CharField(max_length=60)
    unit_group = models.CharField(max_length=8, choices=UnitGroup.choices)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.ACTIVE
    )
    provenance = models.CharField(max_length=16, choices=Provenance.choices, db_default=Provenance.SYS)

    class Meta:
        db_table = "material_uom"
        constraints = [
            CheckConstraint(condition=Q(code__regex=UOM_CODE_PATTERN), name="ck_material_uom_code_fmt"),
            CheckConstraint(condition=trimmed_nonempty("label_fa"), name="ck_material_uom_label"),
            CheckConstraint(
                condition=in_values("unit_group", UnitGroup.values), name="ck_material_uom_group"
            ),
            CheckConstraint(
                condition=in_values("status", CatalogueStatus.values), name="ck_material_uom_status"
            ),
            CheckConstraint(
                condition=in_values("provenance", Provenance.values), name="ck_material_uom_provenance"
            ),
            CheckConstraint(condition=Q(row_version__gte=1), name="ck_material_uom_row_version_pos"),
        ]
        indexes = [
            models.Index(fields=["created_by"], name="ix_mtuom_created_by"),
            models.Index(fields=["updated_by"], name="ix_mtuom_updated_by"),
        ]

    def __str__(self) -> str:
        return self.code


class MaterialKind(models.TextChoices):
    """Proposed list (DATA_TABLE PHASE_04 section 2); the real list is confirmed from the sources (s. 7)."""

    LEATHER = "LEATHER", "Leather"
    LINING = "LINING", "Lining"
    HARDWARE = "HARDWARE", "Hardware"
    ADHESIVE = "ADHESIVE", "Adhesive"
    THREAD = "THREAD", "Thread"
    PACKAGING = "PACKAGING", "Packaging"
    OTHER = "OTHER", "Other"


class MaterialStatus(models.TextChoices):
    IMPORTED_UNVERIFIED = "IMPORTED_UNVERIFIED", "Imported, not verified"
    ACTIVE = "ACTIVE", "Active"
    DISPUTED = "DISPUTED", "Disputed (same code, different name; never merged, C-127)"
    RETIRED = "RETIRED", "Retired"


class MaterialItem(SourceProvenance, AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_namespace = models.CharField(max_length=32, db_default=RAHKARAN_ITEM_NAMESPACE)
    code = models.CharField(max_length=32)  # Rahkaran item code, TEXT (format unknown, C-127)
    canonical_name_fa = models.CharField(max_length=200)
    base_uom = _fk("platform_core.MaterialUom")
    material_kind = models.CharField(max_length=12, choices=MaterialKind.choices)
    status = models.CharField(
        max_length=20, choices=MaterialStatus.choices, db_default=MaterialStatus.IMPORTED_UNVERIFIED
    )
    as_of = models.DateTimeField(null=True, blank=True)  # time of the source export (import batch)

    class Meta:
        db_table = "material_item"
        constraints = [
            UniqueConstraint(
                fields=["code_namespace", "code"],
                condition=Q(status__in=[MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE]),
                name="uq_material_item_code_live",
            ),
            CheckConstraint(
                condition=Q(code_namespace=RAHKARAN_ITEM_NAMESPACE), name="ck_material_item_namespace"
            ),
            CheckConstraint(condition=trimmed_nonempty("code"), name="ck_material_item_code"),
            CheckConstraint(condition=trimmed_nonempty("canonical_name_fa"), name="ck_material_item_name"),
            CheckConstraint(
                condition=in_values("material_kind", MaterialKind.values), name="ck_material_item_kind"
            ),
            CheckConstraint(
                condition=in_values("status", MaterialStatus.values), name="ck_material_item_status"
            ),
            *provenance_constraints("material_item"),
            CheckConstraint(condition=Q(row_version__gte=1), name="ck_material_item_row_version_pos"),
        ]
        indexes = [
            models.Index(fields=["base_uom"], name="ix_material_item_base_uom"),
            models.Index(fields=["code_namespace", "code"], name="ix_material_item_code"),
            models.Index(fields=["created_by"], name="ix_mtitem_created_by"),
            models.Index(fields=["updated_by"], name="ix_mtitem_updated_by"),
            *provenance_indexes("material_item"),
        ]

    def __str__(self) -> str:
        return f"{self.code_namespace}:{self.code}"


class ConversionStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved by the steward"
    RETIRED = "RETIRED", "Retired (a new factor is a new row)"


class MaterialUomConversion(AuditColumns):
    """``1 from_uom = factor x to_uom``. Proposer = ``created_by``; decider = ``decided_by`` (not him)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_uom = _fk("platform_core.MaterialUom")
    to_uom = _fk("platform_core.MaterialUom")
    # copied from the units by trigger 0040 (never trusted from the caller); the CHECK compares them
    from_group = models.CharField(max_length=8, db_default="")
    to_group = models.CharField(max_length=8, db_default="")
    factor = models.DecimalField(max_digits=24, decimal_places=12)
    material = _fk("platform_core.MaterialItem", null=True)  # NULL = generic in-group factor
    status = models.CharField(
        max_length=8, choices=ConversionStatus.choices, db_default=ConversionStatus.PROPOSED
    )
    basis_note = models.TextField()
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "material_uom_conversion"
        constraints = [
            UniqueConstraint(
                fields=["from_uom", "to_uom", "material"],
                condition=Q(status=ConversionStatus.APPROVED),
                nulls_distinct=False,
                name="uq_material_uom_conversion_one_approved",
            ),
            CheckConstraint(condition=~Q(from_uom=F("to_uom")), name="ck_material_uom_conversion_distinct"),
            CheckConstraint(condition=Q(factor__gt=0), name="ck_material_uom_conversion_factor_pos"),
            CheckConstraint(
                condition=in_values("from_group", UnitGroup.values) & in_values("to_group", UnitGroup.values),
                name="ck_material_uom_conversion_groups",
            ),
            # INV-04-08: a factor across unit groups (kg <-> foot2) exists only for one material
            CheckConstraint(
                condition=Q(from_group=F("to_group")) | Q(material__isnull=False),
                name="ck_material_uom_conversion_cross_group_material",
            ),
            CheckConstraint(
                condition=in_values("status", ConversionStatus.values),
                name="ck_material_uom_conversion_status",
            ),
            CheckConstraint(condition=min_length("basis_note", 3), name="ck_material_uom_conversion_basis"),
            CheckConstraint(
                condition=Q(status=ConversionStatus.PROPOSED)
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_material_uom_conversion_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status=ConversionStatus.RETIRED) | Q(retired_at__isnull=False),
                name="ck_material_uom_conversion_retired_at",
            ),
            CheckConstraint(
                condition=Q(row_version__gte=1), name="ck_material_uom_conversion_row_version_pos"
            ),
        ]
        indexes = [
            models.Index(fields=["from_uom"], name="ix_material_uom_conv_from"),
            models.Index(fields=["to_uom"], name="ix_material_uom_conv_to"),
            models.Index(fields=["material"], name="ix_material_uom_conv_material"),
            models.Index(fields=["decided_by"], name="ix_mtconv_decided_by"),
            models.Index(fields=["created_by"], name="ix_mtconv_created_by"),
            models.Index(fields=["updated_by"], name="ix_mtconv_updated_by"),
        ]


class AliasStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved by the steward"
    REJECTED = "REJECTED", "Rejected"


class MaterialAlias(AuditColumns):
    """Raw text (Persian / Finglish / legacy spelling) -> one material. Proposer = ``created_by``."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    alias_text_raw = models.CharField(max_length=200)  # exactly as written, never trimmed
    alias_folded = models.CharField(max_length=200)  # search key (folding by the engine, 04.3)
    material = _fk("platform_core.MaterialItem")
    status = models.CharField(max_length=8, choices=AliasStatus.choices, db_default=AliasStatus.PROPOSED)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "material_alias"
        constraints = [
            UniqueConstraint(
                fields=["alias_folded"],
                condition=Q(status=AliasStatus.APPROVED),
                name="uq_material_alias_one_approved",
            ),
            UniqueConstraint(
                fields=["alias_folded", "material"],
                condition=Q(status=AliasStatus.PROPOSED),
                name="uq_material_alias_one_proposed",
            ),
            CheckConstraint(condition=~Q(alias_text_raw=""), name="ck_material_alias_raw"),
            CheckConstraint(condition=trimmed_nonempty("alias_folded"), name="ck_material_alias_folded"),
            CheckConstraint(
                condition=in_values("status", AliasStatus.values), name="ck_material_alias_status"
            ),
            CheckConstraint(
                condition=Q(status=AliasStatus.PROPOSED)
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_material_alias_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status=AliasStatus.REJECTED) | Q(min_length("reason", 3)),
                name="ck_material_alias_rejected_reason",
            ),
            CheckConstraint(condition=Q(row_version__gte=1), name="ck_material_alias_row_version_pos"),
        ]
        indexes = [
            models.Index(fields=["material"], name="ix_material_alias_material"),
            models.Index(fields=["alias_folded"], name="ix_material_alias_folded"),
            models.Index(fields=["decided_by"], name="ix_material_alias_decided_by"),
            models.Index(fields=["created_by"], name="ix_mtalias_created_by"),
            models.Index(fields=["updated_by"], name="ix_mtalias_updated_by"),
        ]

    def __str__(self) -> str:
        return self.alias_folded
