"""Integration tables of PHASE_06 / 06.2: import profiles (DEC-100 open), the raw-cell store (WH-05, DEC-101
open) and the reconciliation of an accounted Rahkaran snapshot against the operational ledger (DEC-102 open).

Design: docs/discovery/PHASE_06_DISCOVERY.md section 7, docs/db/ERD.md section 11.

* ``integration_import_profile`` / ``_revision``: the header mapping is factory data kept **in the database**
  (never in the repository, fixtures or logs, C-214); a revision is approved by a person other than its
  proposer; one APPROVED revision per profile. Nothing is seeded: no header title, sheet name or unit label
  is known here.
* ``integration_source_cell``: one row per cell of a staged batch - raw value, type, **formula text**, cached
  value, normalised value and transform version (WH-05, IMPORT #2 / #4). Append-only; written only while the
  batch is RECEIVED / STAGED; formulas are never evaluated (INV-06-11). Formula text is readable only
  through a separate permission (DEC-101 (a) recommendation;
  ``integration.raw_cell.read`` of matrix v6.0, 0054).
* ``integration_reconciliation`` / ``_finding``: never rewrites history; SIGNED_OFF only with zero open
  findings and by a person other than the creator; an ERP adjustment is a work task, nothing is written to
  Rahkaran (C-218, ADR-001).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Length, Now
from django.db.models.lookups import LessThanOrEqual

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import ERROR_CODE_PATTERN, SYSTEM_KEY_PATTERN, min_length, trimmed_nonempty
from platform_core.warehouse.common import CELL_REF_PATTERN, json_array

CELL_TEXT_MAX = 32767  # the longest text one Excel cell can hold


class ImportTarget(models.TextChoices):
    RAHKARAN_STOCK_SNAPSHOT = "RAHKARAN_STOCK_SNAPSHOT", "Rahkaran stock snapshot (DEC-016 open)"
    RAHKARAN_ITEM_LIST = "RAHKARAN_ITEM_LIST", "Rahkaran item list (PHASE_04, DEC-076)"
    LEGACY_WH_RAW = "LEGACY_WH_RAW", "WH-.xlsm raw cells only (history is DEC-025 / PHASE_12)"


class ImportProfileStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "Active (an APPROVED current revision)"
    RETIRED = "RETIRED", "Retired"


class ImportProfile(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64)
    name_fa = models.CharField(max_length=200)
    source = _fk("platform_core.IntegrationSource")
    target = models.CharField(max_length=24, choices=ImportTarget.choices)
    status = models.CharField(
        max_length=8, choices=ImportProfileStatus.choices, db_default=ImportProfileStatus.DRAFT
    )
    current_revision = _fk("platform_core.ImportProfileRevision", null=True)

    class Meta:
        db_table = "integration_import_profile"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_integration_import_profile_code"),
            CheckConstraint(
                condition=Q(code__regex=SYSTEM_KEY_PATTERN), name="ck_integration_import_profile_code"
            ),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_integration_import_profile_name"),
            status_check("integration_import_profile", "target", ImportTarget.values),
            status_check("integration_import_profile", "status", ImportProfileStatus.values),
            CheckConstraint(
                condition=~Q(status=ImportProfileStatus.ACTIVE) | Q(current_revision__isnull=False),
                name="ck_integration_import_profile_active_has_revision",
            ),
            _row_version("integration_import_profile"),
        ]
        indexes = [
            models.Index(fields=["source"], name="ix_iiprf_source"),
            models.Index(fields=["current_revision"], name="ix_iiprf_current_revision"),
            *_audit_indexes("iiprf"),
        ]

    def __str__(self) -> str:
        return self.code


class ProfileRevisionStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved by a second person"
    REJECTED = "REJECTED", "Rejected"
    RETIRED = "RETIRED", "Retired (a newer revision was approved)"


class ImportProfileRevision(AuditColumns):
    """``header_mappings`` = [{source_header, target_field}], ``unit_declarations`` = [{source_label, uom}]
    (OpenAPI ``HeaderMapping`` / ``UnitDeclaration``). Columns mapped IGNORED_SENSITIVE are never staged."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = _fk("platform_core.ImportProfile")
    revision_no = models.IntegerField()
    sheet_name = models.CharField(max_length=100)
    header_row = models.IntegerField()
    header_mappings = models.JSONField(default=list, blank=True)
    unit_declarations = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=10, choices=ProfileRevisionStatus.choices, db_default=ProfileRevisionStatus.PROPOSED
    )
    change_reason = models.CharField(max_length=500)
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "integration_import_profile_revision"
        constraints = [
            UniqueConstraint(fields=["profile", "revision_no"], name="uq_integration_profile_revision_no"),
            UniqueConstraint(
                fields=["profile"],
                condition=Q(status=ProfileRevisionStatus.APPROVED),
                name="uq_integration_profile_revision_one_approved",
            ),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_integration_profile_revision_no_pos"),
            CheckConstraint(
                condition=Q(header_row__gte=1), name="ck_integration_profile_revision_header_row"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("sheet_name"), name="ck_integration_profile_revision_sheet"
            ),
            CheckConstraint(
                condition=json_array("header_mappings"), name="ck_integration_profile_revision_mappings_array"
            ),
            CheckConstraint(
                condition=json_array("unit_declarations"), name="ck_integration_profile_revision_units_array"
            ),
            status_check("integration_import_profile_revision", "status", ProfileRevisionStatus.values),
            CheckConstraint(
                condition=Q(min_length("change_reason", 3)), name="ck_integration_profile_revision_reason"
            ),
            # APPROVER_IS_MAKER
            CheckConstraint(
                condition=(
                    Q(status=ProfileRevisionStatus.PROPOSED)
                    & Q(decided_by__isnull=True, decided_at__isnull=True)
                )
                | (
                    ~Q(status=ProfileRevisionStatus.PROPOSED)
                    & Q(decided_by__isnull=False, decided_at__isnull=False)
                    & ~Q(decided_by=F("proposed_by"))
                ),
                name="ck_integration_profile_revision_decided_by_other",
            ),
            _row_version("integration_import_profile_revision"),
        ]
        indexes = [
            models.Index(fields=["proposed_by"], name="ix_iiprv_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_iiprv_decided_by"),
            *_audit_indexes("iiprv"),
        ]

    def __str__(self) -> str:
        return f"{self.profile_id} r{self.revision_no}"


class CellType(models.TextChoices):
    STRING = "STRING", "Text"
    NUMBER = "NUMBER", "Number"
    BOOLEAN = "BOOLEAN", "Boolean"
    DATE = "DATE", "Date"
    ERROR = "ERROR", "Excel error value"
    FORMULA = "FORMULA", "Formula (text kept, never evaluated; cached value beside it)"
    EMPTY = "EMPTY", "Empty"


def _max_len(field: str) -> Q:
    return Q(**{f"{field}__isnull": True}) | Q(LessThanOrEqual(Length(field), CELL_TEXT_MAX))


class SourceCell(models.Model):
    """Raw cell of one staged batch (WH-05). Append-only; S2; never logged, never in events or reports."""

    id = models.BigAutoField(primary_key=True)
    batch = models.ForeignKey(
        "platform_core.ImportBatch", on_delete=models.PROTECT, related_name="+", db_index=False
    )
    sheet_name = models.CharField(max_length=100)
    cell_ref = models.CharField(max_length=10)
    cell_type = models.CharField(max_length=8, choices=CellType.choices)
    raw_value = models.TextField(null=True, blank=True)  # exactly as read, never trimmed
    formula_text = models.TextField(null=True, blank=True)
    cached_value = models.TextField(null=True, blank=True)
    normalized_value = models.TextField(null=True, blank=True)  # never overwrites raw_value (INV-06-11)
    transform_rule_version = models.CharField(max_length=64)
    error_code = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "integration_source_cell"
        constraints = [
            UniqueConstraint(
                fields=["batch", "sheet_name", "cell_ref"], name="uq_integration_source_cell_ref"
            ),
            CheckConstraint(
                condition=Q(cell_ref__regex=CELL_REF_PATTERN), name="ck_integration_source_cell_ref"
            ),
            status_check("integration_source_cell", "cell_type", CellType.values),
            CheckConstraint(
                condition=(
                    Q(cell_type=CellType.FORMULA) & Q(formula_text__isnull=False) & ~Q(formula_text="")
                )
                | (~Q(cell_type=CellType.FORMULA) & Q(formula_text__isnull=True)),
                name="ck_integration_source_cell_formula",
            ),
            CheckConstraint(
                condition=~Q(cell_type=CellType.EMPTY) | Q(raw_value__isnull=True, cached_value__isnull=True),
                name="ck_integration_source_cell_empty",
            ),
            CheckConstraint(
                condition=_max_len("raw_value")
                & _max_len("formula_text")
                & _max_len("cached_value")
                & _max_len("normalized_value"),
                name="ck_integration_source_cell_len",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("transform_rule_version"), name="ck_integration_source_cell_rule"
            ),
            CheckConstraint(
                condition=Q(error_code__isnull=True) | Q(error_code__regex=ERROR_CODE_PATTERN),
                name="ck_integration_source_cell_error_code",
            ),
        ]
        indexes = [models.Index(fields=["batch", "sheet_name"], name="ix_iscel_batch_sheet")]

    def __str__(self) -> str:
        return f"{self.sheet_name}!{self.cell_ref}"


class ReconciliationStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    SIGNED_OFF = "SIGNED_OFF", "Signed off by the unit owner (DEC-102 open)"
    CANCELLED = "CANCELLED", "Cancelled"


class ErpReconciliation(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_snapshot = _fk("platform_core.SourceSnapshot")
    operational_as_of = models.DateTimeField()
    status = models.CharField(
        max_length=10, choices=ReconciliationStatus.choices, db_default=ReconciliationStatus.OPEN
    )
    control_totals = models.JSONField(default=list, blank=True)
    signed_off_by = _user_fk()
    signed_off_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "integration_reconciliation"
        constraints = [
            status_check("integration_reconciliation", "status", ReconciliationStatus.values),
            CheckConstraint(
                condition=json_array("control_totals"), name="ck_integration_reconciliation_totals_array"
            ),
            CheckConstraint(
                condition=(
                    Q(status=ReconciliationStatus.SIGNED_OFF)
                    & Q(signed_off_by__isnull=False, signed_off_at__isnull=False, created_by__isnull=False)
                    & ~Q(signed_off_by=F("created_by"))
                )
                | (
                    ~Q(status=ReconciliationStatus.SIGNED_OFF)
                    & Q(signed_off_by__isnull=True, signed_off_at__isnull=True)
                ),
                name="ck_integration_reconciliation_signed_off_by_other",
            ),
            CheckConstraint(
                condition=~Q(status=ReconciliationStatus.CANCELLED) | Q(min_length("cancel_reason", 3)),
                name="ck_integration_reconciliation_cancel_reason",
            ),
            _row_version("integration_reconciliation"),
        ]
        indexes = [
            models.Index(fields=["source_snapshot", "status"], name="ix_irecn_snapshot"),
            models.Index(fields=["signed_off_by"], name="ix_irecn_signed_off_by"),
            *_audit_indexes("irecn"),
        ]

    def __str__(self) -> str:
        return f"reconciliation {self.source_snapshot_id} [{self.status}]"


class FindingStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    DECIDED = "DECIDED", "Decided"


class FindingResolutionType(models.TextChoices):
    EXPLAINED = "EXPLAINED", "Explained"
    COUNT_REQUESTED = "COUNT_REQUESTED", "Count requested"
    ERP_ADJUSTMENT_REQUESTED = "ERP_ADJUSTMENT_REQUESTED", "ERP adjustment requested (work task, C-218)"
    OPERATIONAL_CORRECTION_REQUESTED = "OPERATIONAL_CORRECTION_REQUESTED", "Operational correction requested"
    DUPLICATE_SOURCE_ROW = "DUPLICATE_SOURCE_ROW", "Duplicate source row"


class ReconciliationFinding(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reconciliation = _fk("platform_core.ErpReconciliation")
    material = _fk("platform_core.MaterialItem", null=True)
    entity_reference = models.CharField(max_length=200)
    erp_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)  # signed evidence
    operational_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    uom = _fk("platform_core.MaterialUom", null=True)
    difference = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    status = models.CharField(max_length=8, choices=FindingStatus.choices, db_default=FindingStatus.OPEN)
    resolution_type = models.CharField(
        max_length=32, choices=FindingResolutionType.choices, null=True, blank=True
    )
    evidence_document = _fk("platform_core.Document", null=True)
    task = _fk("platform_core.WorkTask", null=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=1000, blank=True, db_default="")

    class Meta:
        db_table = "integration_reconciliation_finding"
        constraints = [
            CheckConstraint(
                condition=trimmed_nonempty("entity_reference"), name="ck_integration_finding_entity_reference"
            ),
            status_check("integration_reconciliation_finding", "status", FindingStatus.values),
            CheckConstraint(
                condition=Q(resolution_type__isnull=True)
                | Q(resolution_type__in=FindingResolutionType.values),
                name="ck_integration_finding_resolution_type",
            ),
            CheckConstraint(
                condition=Q(difference__isnull=True)
                | Q(erp_value__isnull=True)
                | Q(operational_value__isnull=True)
                | Q(difference=F("erp_value") - F("operational_value")),
                name="ck_integration_finding_difference",
            ),
            CheckConstraint(
                condition=(
                    Q(status=FindingStatus.DECIDED)
                    & Q(resolution_type__isnull=False, decided_by__isnull=False, decided_at__isnull=False)
                    & Q(min_length("note", 3))
                )
                | (
                    Q(status=FindingStatus.OPEN)
                    & Q(resolution_type__isnull=True, decided_by__isnull=True, decided_at__isnull=True)
                ),
                name="ck_integration_finding_decided",
            ),
            CheckConstraint(
                condition=~Q(resolution_type=FindingResolutionType.ERP_ADJUSTMENT_REQUESTED)
                | Q(task__isnull=False),
                name="ck_integration_finding_erp_adjustment_task",
            ),
            _row_version("integration_reconciliation_finding"),
        ]
        indexes = [
            models.Index(fields=["reconciliation", "status"], name="ix_irfnd_reconciliation"),
            models.Index(fields=["material"], name="ix_irfnd_material"),
            models.Index(fields=["uom"], name="ix_irfnd_uom"),
            models.Index(fields=["evidence_document"], name="ix_irfnd_document"),
            models.Index(fields=["task"], name="ix_irfnd_task"),
            models.Index(fields=["decided_by"], name="ix_irfnd_decided_by"),
            *_audit_indexes("irfnd"),
        ]

    def __str__(self) -> str:
        return f"finding {self.entity_reference} [{self.status}]"
