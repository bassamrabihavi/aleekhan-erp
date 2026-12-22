"""Material purchasing follow-up tables (PHASE_06 / 06.2; Supply). Design:
docs/discovery/PHASE_06_DISCOVERY.md section 7, docs/db/ERD.md section 11.

* Supply issues promises; Warehouse owns receipt (DOMAIN l.14, Gate d, INV-06-08): no table here holds a
  received quantity - ``supply_order_line_received_v`` (0052) derives it from warehouse RECEIPT ledger
  entries.
* ``supply_supplier``: register without contact, bank or price data (DEC-104 / DEC-103 (a) recommendation,
  open); DEC-033 (a) recommendation: one supplier list, tool fabrication of PHASE_03 stays separate.
* The official PO stays in Rahkaran: ``rahkaran_po_ref`` is text, never parsed, never written back (ADR-001).
* ETA revisions are append-only (WH-04); a delivery notice sets ``announced_qty`` only, never stock.
* Requirement runs are stored complete and immutable (DEC-106 open; engine answers RULE_NOT_APPROVED).
No price / cost / tax / value column (INV-06-12).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import min_length, trimmed_nonempty
from platform_core.warehouse.common import (
    DOC_NO_MAX,
    EXTERNAL_REF_MAX,
    LOCATION_CODE_PATTERN,
    json_array,
    nonneg,
    positive,
    qty,
)


class SupplierStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class Supplier(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=200)
    rahkaran_party_ref = models.CharField(max_length=EXTERNAL_REF_MAX, null=True, blank=True)
    status = models.CharField(max_length=8, choices=SupplierStatus.choices, db_default=SupplierStatus.ACTIVE)

    class Meta:
        db_table = "supply_supplier"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_supply_supplier_code"),
            CheckConstraint(condition=Q(code__regex=LOCATION_CODE_PATTERN), name="ck_supply_supplier_code"),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_supply_supplier_name"),
            CheckConstraint(
                condition=Q(rahkaran_party_ref__isnull=True) | trimmed_nonempty("rahkaran_party_ref"),
                name="ck_supply_supplier_party_ref",
            ),
            status_check("supply_supplier", "status", SupplierStatus.values),
            _row_version("supply_supplier"),
        ]
        indexes = [*_audit_indexes("sppl")]

    def __str__(self) -> str:
        return self.code


class RequisitionOrigin(models.TextChoices):
    GAP = "GAP", "From a GAP case"
    REQUIREMENT_RUN = "REQUIREMENT_RUN", "From a requirement run"
    MANUAL = "MANUAL", "Manual"


class RequisitionStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved (DEC-104 open)"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
    ORDERED = "ORDERED", "Linked to a supply order"


class PurchaseRequisition(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requisition_no = models.CharField(max_length=DOC_NO_MAX)
    material = _fk("platform_core.MaterialItem")
    qty = qty()
    uom = _fk("platform_core.MaterialUom")
    need_by_date = models.DateField(null=True, blank=True)
    origin = models.CharField(max_length=16, choices=RequisitionOrigin.choices)
    gap_case = _fk("platform_core.GapCase", null=True)
    requirement_run = _fk("platform_core.RequirementRun", null=True)
    status = models.CharField(
        max_length=10, choices=RequisitionStatus.choices, db_default=RequisitionStatus.SUBMITTED
    )
    requested_by = _user_fk(null=False)
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "supply_purchase_requisition"
        constraints = [
            UniqueConstraint(fields=["requisition_no"], name="uq_supply_purchase_requisition_no"),
            CheckConstraint(condition=trimmed_nonempty("requisition_no"), name="ck_supply_requisition_no"),
            positive("supply_purchase_requisition", "qty"),
            status_check("supply_purchase_requisition", "origin", RequisitionOrigin.values),
            status_check("supply_purchase_requisition", "status", RequisitionStatus.values),
            CheckConstraint(
                condition=(
                    Q(origin=RequisitionOrigin.GAP) & Q(gap_case__isnull=False, requirement_run__isnull=True)
                )
                | (
                    Q(origin=RequisitionOrigin.REQUIREMENT_RUN)
                    & Q(gap_case__isnull=True, requirement_run__isnull=False)
                )
                | (
                    Q(origin=RequisitionOrigin.MANUAL)
                    & Q(gap_case__isnull=True, requirement_run__isnull=True)
                ),
                name="ck_supply_requisition_origin_ref",
            ),
            # maker != checker (DEC-104 (a) recommendation: the supply manager approves, never the requester)
            CheckConstraint(
                condition=(
                    Q(
                        status__in=[
                            RequisitionStatus.APPROVED,
                            RequisitionStatus.REJECTED,
                            RequisitionStatus.ORDERED,
                        ]
                    )
                    & Q(approved_by__isnull=False, approved_at__isnull=False)
                    & ~Q(approved_by=F("requested_by"))
                )
                | (
                    Q(status=RequisitionStatus.SUBMITTED)
                    & Q(approved_by__isnull=True, approved_at__isnull=True)
                )
                | Q(status=RequisitionStatus.CANCELLED),
                name="ck_supply_requisition_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status__in=[RequisitionStatus.REJECTED, RequisitionStatus.CANCELLED])
                | Q(min_length("decision_reason", 3)),
                name="ck_supply_requisition_reason",
            ),
            _row_version("supply_purchase_requisition"),
        ]
        indexes = [
            models.Index(fields=["material", "status"], name="ix_spreq_material"),
            models.Index(fields=["uom"], name="ix_spreq_uom"),
            models.Index(fields=["gap_case"], name="ix_spreq_gap"),
            models.Index(fields=["requirement_run"], name="ix_spreq_run"),
            models.Index(fields=["requested_by"], name="ix_spreq_requested_by"),
            models.Index(fields=["approved_by"], name="ix_spreq_approved_by"),
            *_audit_indexes("spreq"),
        ]

    def __str__(self) -> str:
        return self.requisition_no


class SupplyOrderStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partially received (warehouse receipts)"
    RECEIVED = "RECEIVED", "Received (warehouse receipts)"
    CANCELLED = "CANCELLED", "Cancelled"
    CLOSED = "CLOSED", "Closed"


class SupplyOrder(AuditColumns):
    """Follow-up of a Rahkaran PO (DEC-104 (a) recommendation). Status after OPEN is derived from receipts."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_no = models.CharField(max_length=DOC_NO_MAX)
    supplier = _fk("platform_core.Supplier")
    rahkaran_po_ref = models.CharField(max_length=EXTERNAL_REF_MAX, null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=SupplyOrderStatus.choices, db_default=SupplyOrderStatus.OPEN
    )
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "supply_order"
        constraints = [
            UniqueConstraint(fields=["order_no"], name="uq_supply_order_no"),
            CheckConstraint(condition=trimmed_nonempty("order_no"), name="ck_supply_order_no"),
            CheckConstraint(
                condition=Q(rahkaran_po_ref__isnull=True) | trimmed_nonempty("rahkaran_po_ref"),
                name="ck_supply_order_po_ref",
            ),
            status_check("supply_order", "status", SupplyOrderStatus.values),
            CheckConstraint(
                condition=~Q(status=SupplyOrderStatus.CANCELLED) | Q(min_length("cancel_reason", 3)),
                name="ck_supply_order_cancel_reason",
            ),
            _row_version("supply_order"),
        ]
        indexes = [
            models.Index(fields=["supplier", "status"], name="ix_spord_supplier"),
            *_audit_indexes("spord"),
        ]

    def __str__(self) -> str:
        return self.order_no


class SupplyOrderLine(AuditColumns):
    """``announced_qty`` = what the supplier announced (delivery notice); never a receipt (WH-04)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    supply_order = _fk("platform_core.SupplyOrder")
    line_no = models.IntegerField()
    purchase_requisition = _fk("platform_core.PurchaseRequisition", null=True)
    material = _fk("platform_core.MaterialItem")
    ordered_qty = qty()
    uom = _fk("platform_core.MaterialUom")
    announced_qty = qty(null=True)

    class Meta:
        db_table = "supply_order_line"
        constraints = [
            UniqueConstraint(fields=["supply_order", "line_no"], name="uq_supply_order_line_no"),
            CheckConstraint(condition=Q(line_no__gte=1), name="ck_supply_order_line_no_pos"),
            positive("supply_order_line", "ordered_qty"),
            nonneg("supply_order_line", "announced_qty", null=True),
            _row_version("supply_order_line"),
        ]
        indexes = [
            models.Index(fields=["purchase_requisition"], name="ix_spoln_requisition"),
            models.Index(fields=["material"], name="ix_spoln_material"),
            models.Index(fields=["uom"], name="ix_spoln_uom"),
            *_audit_indexes("spoln"),
        ]

    def __str__(self) -> str:
        return f"{self.supply_order_id}#{self.line_no}"


class EtaBasis(models.TextChoices):
    SUPPLIER_CONFIRMED = "SUPPLIER_CONFIRMED", "Confirmed by the supplier"
    SUPPLY_ESTIMATE = "SUPPLY_ESTIMATE", "Estimate of Supply"


class EtaRevision(models.Model):
    """Append-only ETA history (WH-04: an ETA never changes stock or a GAP)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    supply_order = _fk("platform_core.SupplyOrder")
    supply_order_line = _fk("platform_core.SupplyOrderLine", null=True)
    seq = models.IntegerField()
    eta = models.DateField()
    basis = models.CharField(max_length=20, choices=EtaBasis.choices)
    reason = models.CharField(max_length=500)
    supersedes = _fk("platform_core.EtaRevision", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "supply_eta_revision"
        constraints = [
            UniqueConstraint(
                fields=["supply_order", "supply_order_line", "seq"],
                nulls_distinct=False,
                name="uq_supply_eta_revision_seq",
            ),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_supply_eta_revision_seq_pos"),
            status_check("supply_eta_revision", "basis", EtaBasis.values),
            CheckConstraint(condition=Q(min_length("reason", 3)), name="ck_supply_eta_revision_reason"),
            CheckConstraint(
                condition=(Q(seq=1) & Q(supersedes__isnull=True))
                | (Q(seq__gt=1) & Q(supersedes__isnull=False)),
                name="ck_supply_eta_revision_supersedes",
            ),
        ]
        indexes = [
            models.Index(fields=["supply_order_line"], name="ix_speta_line"),
            models.Index(fields=["supersedes"], name="ix_speta_supersedes"),
            models.Index(fields=["recorded_by"], name="ix_speta_recorded_by"),
        ]

    def __str__(self) -> str:
        return f"eta {self.supply_order_id}#{self.seq}"


class RequirementRun(models.Model):
    """Immutable requirement calculation with the time stamps of its inputs (DEC-106 open)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program_version = _fk("platform_core.ProgramVersion", null=True)
    source_snapshot = _fk("platform_core.SourceSnapshot", null=True)
    computed_at = models.DateTimeField(db_default=Now())
    computed_by = _user_fk(null=False)
    demand_as_of = models.DateTimeField()
    stock_as_of = models.DateTimeField()
    snapshot_as_of = models.DateTimeField(null=True, blank=True)
    rule_version = models.CharField(max_length=64)
    uncovered = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "supply_requirement_run"
        constraints = [
            CheckConstraint(
                condition=trimmed_nonempty("rule_version"), name="ck_supply_requirement_run_rule"
            ),
            CheckConstraint(condition=json_array("uncovered"), name="ck_supply_requirement_run_uncovered"),
            CheckConstraint(
                condition=Q(source_snapshot__isnull=True) | Q(snapshot_as_of__isnull=False),
                name="ck_supply_requirement_run_snapshot_as_of",
            ),
        ]
        indexes = [
            models.Index(fields=["program_version", "computed_at"], name="ix_sprun_version"),
            models.Index(fields=["source_snapshot"], name="ix_sprun_snapshot"),
            models.Index(fields=["computed_by"], name="ix_sprun_computed_by"),
        ]

    def __str__(self) -> str:
        return f"requirement run {self.id}"


class RequirementCoverage(models.TextChoices):
    COMPLETE = "COMPLETE", "Complete"
    PARTIAL_BOM = "PARTIAL_BOM", "Some demand has no released BOM"
    NO_BOM = "NO_BOM", "No BOM"
    UOM_MISSING = "UOM_MISSING", "Unit conversion missing"


class RequirementRow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = _fk("platform_core.RequirementRun")
    material = _fk("platform_core.MaterialItem")
    uom = _fk("platform_core.MaterialUom")
    required_grade_text = models.CharField(max_length=64, null=True, blank=True)
    gross_qty = qty()
    forecast_consumed_qty = qty()  # shown, never added again (PLAN-01)
    eligible_stock_qty = qty()
    reserved_qty = qty()
    open_supply_qty = qty()
    net_qty = qty()
    coverage = models.CharField(max_length=12, choices=RequirementCoverage.choices)
    problems = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "supply_requirement_row"
        constraints = [
            UniqueConstraint(
                fields=["run", "material", "uom", "required_grade_text"],
                nulls_distinct=False,
                name="uq_supply_requirement_row_key",
            ),
            *(
                nonneg("supply_requirement_row", f)
                for f in (
                    "gross_qty",
                    "forecast_consumed_qty",
                    "eligible_stock_qty",
                    "reserved_qty",
                    "open_supply_qty",
                    "net_qty",
                )
            ),
            CheckConstraint(
                condition=Q(required_grade_text__isnull=True) | trimmed_nonempty("required_grade_text"),
                name="ck_supply_requirement_row_grade_text",
            ),
            status_check("supply_requirement_row", "coverage", RequirementCoverage.values),
            CheckConstraint(condition=json_array("problems"), name="ck_supply_requirement_row_problems"),
        ]
        indexes = [
            models.Index(fields=["material"], name="ix_sprow_material"),
            models.Index(fields=["uom"], name="ix_sprow_uom"),
        ]

    def __str__(self) -> str:
        return f"requirement row {self.run_id} {self.material_id}"
