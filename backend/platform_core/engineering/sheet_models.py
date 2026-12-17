"""Production sheet (PRD.Form) + cut list (listGH) snapshot (PHASE_04 / 04.2, pages 5 / 6).

Design: docs/discovery/DATA_TABLE.md "PHASE_04 / 04.1 additions" section 6; STATE_TRANSITIONS.md 7.8; C-106,
C-134. DEC-079 (N-6) recommendation: the sheet is a **generated, read-only** document; Planning issues it as
an immutable snapshot (header from the serial snapshot, material rows from the released package BOM, cut rows
from the PART nodes) with a content hash and a backend PDF. Nothing on the sheet is edited; a change is a new
BOM revision (ECR after release) and a new issue that supersedes the old one.

DB guards (0040): the whole row is frozen except ISSUED -> SUPERSEDED (+ ``superseded_at``) and setting the
PDF once; an issue needs a RELEASED technical package (DEC-063 / DEC-075: while the release guard refuses
RELEASED, no sheet can be issued - the safe blocked state) and APPROVED BOM / OPC revisions. Issuing is
BLOCKED (N-6 / DEC-079) in the engine until decided.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _fk, _json_array, _user_fk
from platform_core.models import _json_is_object
from platform_core.schema_common import SHA256_PATTERN, in_values, trimmed_nonempty


class SheetStatus(models.TextChoices):
    ISSUED = "ISSUED", "Issued (immutable snapshot)"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer issue"


class ProductionSheet(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sheet_no = models.CharField(max_length=32)
    serial = _fk("platform_core.Serial")
    sheet_revision = models.IntegerField()
    technical_package = _fk("platform_core.TechnicalPackage")
    bom_revision = _fk("platform_core.BomRevision")
    opc_revision = _fk("platform_core.OpcRevision")
    serial_snapshot = _fk("platform_core.SerialSnapshot")
    form_code = models.CharField(max_length=32)  # parameter value at issue time
    header = models.JSONField()
    material_rows = models.JSONField()
    cut_rows = models.JSONField()
    aggregate = models.JSONField()
    content_sha256 = models.CharField(max_length=64)
    pdf_document_revision = _fk("platform_core.DocumentRevision", null=True)
    status = models.CharField(max_length=12, choices=SheetStatus.choices, db_default=SheetStatus.ISSUED)
    issued_by = _user_fk(null=False)
    issued_at = models.DateTimeField(db_default=Now())
    superseded_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "engineering_production_sheet"
        constraints = [
            UniqueConstraint(fields=["sheet_no"], name="uq_engineering_production_sheet_no"),
            UniqueConstraint(
                fields=["serial", "sheet_revision"], name="uq_engineering_production_sheet_revision"
            ),
            UniqueConstraint(
                fields=["serial"],
                condition=Q(status=SheetStatus.ISSUED),
                name="uq_engineering_production_sheet_one_issued",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("sheet_no"), name="ck_engineering_production_sheet_sheet_no"
            ),
            CheckConstraint(
                condition=Q(sheet_revision__gte=1), name="ck_engineering_production_sheet_rev_pos"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("form_code"), name="ck_engineering_production_sheet_form"
            ),
            CheckConstraint(
                condition=_json_is_object("header"), name="ck_engineering_production_sheet_header"
            ),
            CheckConstraint(
                condition=_json_array("material_rows"), name="ck_engineering_production_sheet_materials"
            ),
            CheckConstraint(condition=_json_array("cut_rows"), name="ck_engineering_production_sheet_cuts"),
            CheckConstraint(
                condition=_json_is_object("aggregate"), name="ck_engineering_production_sheet_aggregate"
            ),
            CheckConstraint(
                condition=Q(content_sha256__regex=SHA256_PATTERN),
                name="ck_engineering_production_sheet_sha256",
            ),
            CheckConstraint(
                condition=in_values("status", SheetStatus.values),
                name="ck_engineering_production_sheet_status",
            ),
            CheckConstraint(
                condition=(Q(status=SheetStatus.SUPERSEDED) & Q(superseded_at__isnull=False))
                | (Q(status=SheetStatus.ISSUED) & Q(superseded_at__isnull=True)),
                name="ck_engineering_production_sheet_superseded_at",
            ),
            CheckConstraint(
                condition=Q(row_version__gte=1), name="ck_engineering_production_sheet_row_version_pos"
            ),
        ]
        indexes = [
            models.Index(fields=["technical_package"], name="ix_epsheet_package"),
            models.Index(fields=["bom_revision"], name="ix_epsheet_bom_rev"),
            models.Index(fields=["opc_revision"], name="ix_epsheet_opc_rev"),
            models.Index(fields=["serial_snapshot"], name="ix_epsheet_snapshot"),
            models.Index(fields=["pdf_document_revision"], name="ix_epsheet_pdf"),
            models.Index(fields=["issued_by"], name="ix_epsheet_issued_by"),
        ]

    def __str__(self) -> str:
        return f"{self.sheet_no} r{self.sheet_revision}"
