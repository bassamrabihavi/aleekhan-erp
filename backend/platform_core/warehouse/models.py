"""Warehouse tables (PHASE_06 / 06.2): locations, lots, operational stock ledger and balances, receipts,
quality holds, separations / reservations, cycle counts, GAP cases and the Rahkaran stock snapshot (evidence
only).

Design: docs/discovery/PHASE_06_DISCOVERY.md sections 7 / 8 (INV-06-01 .. INV-06-14), docs/db/ERD.md section
11. Every PHASE_06 decision except DEC-094 (matrix v6.0, APPROVED -> 0054) is OPEN (DEC-015 / 016 / 017 /
033, DEC-095 .. DEC-106): the schema supports the recommended option of each packet entry, the engine (06.3)
answers ``RULE_NOT_APPROVED`` until it is decided, and **no user holds a PHASE_06 role** (DEC-003). Nothing
else is seeded: no location, lot,
quantity, unit, conversion, grade, supplier or snapshot.

* Two figures, never mixed (DEC-015 (a) recommendation): ``warehouse_source_snapshot`` / ``_line`` keep the
  dated Rahkaran export as signed evidence; the operational stock is the append-only
  ``warehouse_stock_ledger`` and its exact per (lot, location) sum ``warehouse_lot_balance`` (written only
  by the ledger / reservation triggers of migration 0052).
* INV-06-01 / -03 at DB level: ``on_hand_qty >= 0`` and ``reserved_qty <= on_hand_qty`` (CHECK) under row
  locks of the balance in a fixed order, so no posting can make stock negative and no quantity is reserved
  twice (WH-02).
* A lot on hold / in quarantine is never reserved or issued (WH-03); a GAP is reduced only by warehouse
  receipt allocations (WH-04). No price / cost / tax / value column (INV-06-12).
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

GRADE_MAX = 64  # = commercial_customer_order.required_quality_requirement (DEC-058 free text)


# ------------------------------------------------------------------------------------------- locations
class LocationKind(models.TextChoices):
    WAREHOUSE = "WAREHOUSE", "Warehouse"
    ZONE = "ZONE", "Zone"
    RACK = "RACK", "Rack"
    BIN = "BIN", "Bin"


class LocationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired (no stock left, trigger)"


class WarehouseLocation(AuditColumns):
    """Material locations (separate from ``toolroom_location``, C-221). Nothing seeded."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=LocationKind.choices)
    parent = _fk("platform_core.WarehouseLocation", null=True)
    is_quarantine_area = models.BooleanField(db_default=False)
    status = models.CharField(max_length=8, choices=LocationStatus.choices, db_default=LocationStatus.ACTIVE)

    class Meta:
        db_table = "warehouse_location"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_warehouse_location_code"),
            CheckConstraint(
                condition=Q(code__regex=LOCATION_CODE_PATTERN), name="ck_warehouse_location_code"
            ),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_warehouse_location_name"),
            status_check("warehouse_location", "kind", LocationKind.values),
            status_check("warehouse_location", "status", LocationStatus.values),
            # a WAREHOUSE is a root; every other kind sits under its parent kind (0052 trigger checks the
            # level)
            CheckConstraint(
                condition=(Q(kind=LocationKind.WAREHOUSE) & Q(parent__isnull=True))
                | (~Q(kind=LocationKind.WAREHOUSE) & Q(parent__isnull=False)),
                name="ck_warehouse_location_root_is_warehouse",
            ),
            CheckConstraint(condition=~Q(parent=F("id")), name="ck_warehouse_location_not_own_parent"),
            _row_version("warehouse_location"),
        ]
        indexes = [
            models.Index(fields=["parent"], name="ix_whloc_parent"),
            models.Index(fields=["kind", "status"], name="ix_whloc_kind_status"),
            *_audit_indexes("whloc"),
        ]

    def __str__(self) -> str:
        return self.code


# ------------------------------------------------------------------------------------------- receipts
class MaterialReceipt(models.Model):
    """A physical receipt posted by the warehouse (Gate d). Append-only: a wrong receipt is corrected by
    REVERSAL ledger entries, never by an edit."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    receipt_no = models.CharField(max_length=DOC_NO_MAX)
    supply_order = _fk("platform_core.SupplyOrder", null=True)
    external_ref = models.CharField(max_length=EXTERNAL_REF_MAX, null=True, blank=True)  # Rahkaran doc text
    received_at = models.DateTimeField()
    note = models.CharField(max_length=500, blank=True, db_default="")
    posted_by = _user_fk(null=False)
    posted_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_receipt"
        constraints = [
            UniqueConstraint(fields=["receipt_no"], name="uq_warehouse_receipt_no"),
            CheckConstraint(condition=trimmed_nonempty("receipt_no"), name="ck_warehouse_receipt_no"),
            CheckConstraint(
                condition=Q(external_ref__isnull=True) | trimmed_nonempty("external_ref"),
                name="ck_warehouse_receipt_external_ref",
            ),
        ]
        indexes = [
            models.Index(fields=["supply_order"], name="ix_whrcp_supply_order"),
            models.Index(fields=["received_at"], name="ix_whrcp_received_at"),
            models.Index(fields=["posted_by"], name="ix_whrcp_posted_by"),
        ]

    def __str__(self) -> str:
        return self.receipt_no


# ------------------------------------------------------------------------------------------- lots
class LotKind(models.TextChoices):
    LOT = "LOT", "Lot / batch"
    ROLL = "ROLL", "Roll (own measured quantity, never a unit factor, C-228)"
    REMNANT = "REMNANT", "Remnant of a parent lot (DEC-105 open)"
    # DEC-095 (c) APPROVED (0056): one per material, opened from the ACCOUNTED Rahkaran snapshot total;
    # no grade, no owner customer, no receipt; replaced group by group by an APPROVED opening count
    UNLOTTED = "UNLOTTED", "Unlotted opening from the Rahkaran total (DEC-095 (c))"


class LotQualityStatus(models.TextChoices):
    QUARANTINE = "QUARANTINE", "Incoming quarantine"
    RELEASED = "RELEASED", "Released by QA"
    ON_HOLD = "ON_HOLD", "Quality hold"
    REJECTED = "REJECTED", "Rejected by QA"


class LotOwnerKind(models.TextChoices):
    COMPANY = "COMPANY", "Company stock"
    CUSTOMER_SUPPLIED = "CUSTOMER_SUPPLIED", "Customer-supplied (only for that customer, DEC-096 open)"


class MaterialLot(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    material = _fk("platform_core.MaterialItem")
    lot_no = models.CharField(max_length=64)
    lot_kind = models.CharField(max_length=8, choices=LotKind.choices)
    parent_lot = _fk("platform_core.MaterialLot", null=True)
    uom = _fk("platform_core.MaterialUom")  # = the material's base unit (0052 trigger, INV-06-04)
    quality_status = models.CharField(max_length=10, choices=LotQualityStatus.choices)
    grade_text = models.CharField(max_length=GRADE_MAX, null=True, blank=True)  # set by QA (DEC-096 open)
    expiry_date = models.DateField(null=True, blank=True)
    owner_kind = models.CharField(
        max_length=20, choices=LotOwnerKind.choices, db_default=LotOwnerKind.COMPANY
    )
    owner_customer = _fk("platform_core.Customer", null=True)
    nominal_qty = qty(null=True)  # e.g. nominal footage of a roll (C-228); evidence, never stock
    usable_qty = qty(null=True)
    physical_tag = models.CharField(max_length=64, null=True, blank=True)
    receipt = _fk("platform_core.MaterialReceipt", null=True)
    supply_order_line = _fk("platform_core.SupplyOrderLine", null=True)

    class Meta:
        db_table = "warehouse_material_lot"
        constraints = [
            UniqueConstraint(fields=["material", "lot_no", "lot_kind"], name="uq_warehouse_material_lot_no"),
            CheckConstraint(condition=trimmed_nonempty("lot_no"), name="ck_warehouse_material_lot_no"),
            status_check("warehouse_material_lot", "lot_kind", LotKind.values),
            status_check("warehouse_material_lot", "quality_status", LotQualityStatus.values),
            status_check("warehouse_material_lot", "owner_kind", LotOwnerKind.values),
            CheckConstraint(
                condition=(Q(owner_kind=LotOwnerKind.CUSTOMER_SUPPLIED) & Q(owner_customer__isnull=False))
                | (Q(owner_kind=LotOwnerKind.COMPANY) & Q(owner_customer__isnull=True)),
                name="ck_warehouse_material_lot_owner_customer",
            ),
            CheckConstraint(
                condition=(Q(lot_kind=LotKind.REMNANT) & Q(parent_lot__isnull=False))
                | (~Q(lot_kind=LotKind.REMNANT) & Q(parent_lot__isnull=True)),
                name="ck_warehouse_material_lot_remnant_parent",
            ),
            CheckConstraint(
                condition=~Q(parent_lot=F("id")), name="ck_warehouse_material_lot_not_own_parent"
            ),
            CheckConstraint(
                condition=Q(grade_text__isnull=True) | trimmed_nonempty("grade_text"),
                name="ck_warehouse_material_lot_grade_text",
            ),
            CheckConstraint(
                condition=Q(physical_tag__isnull=True) | trimmed_nonempty("physical_tag"),
                name="ck_warehouse_material_lot_physical_tag",
            ),
            nonneg("warehouse_material_lot", "nominal_qty", null=True),
            nonneg("warehouse_material_lot", "usable_qty", null=True),
            CheckConstraint(
                condition=Q(supply_order_line__isnull=True) | Q(receipt__isnull=False),
                name="ck_warehouse_material_lot_order_line_needs_receipt",
            ),
            # DEC-095 (c) (0056): at most one UNLOTTED lot per material; it carries no grade, no expiry, no
            # customer owner and no receipt (it serves only lines without a grade requirement)
            UniqueConstraint(
                fields=["material"],
                condition=Q(lot_kind=LotKind.UNLOTTED),
                name="uq_warehouse_material_lot_one_unlotted",
            ),
            CheckConstraint(
                condition=~Q(lot_kind=LotKind.UNLOTTED)
                | Q(
                    grade_text__isnull=True,
                    expiry_date__isnull=True,
                    owner_kind=LotOwnerKind.COMPANY,
                    receipt__isnull=True,
                    supply_order_line__isnull=True,
                ),
                name="ck_warehouse_material_lot_unlotted_shape",
            ),
            _row_version("warehouse_material_lot"),
        ]
        indexes = [
            models.Index(fields=["material", "quality_status"], name="ix_whlot_material_status"),
            models.Index(fields=["parent_lot"], name="ix_whlot_parent"),
            models.Index(fields=["uom"], name="ix_whlot_uom"),
            models.Index(fields=["owner_customer"], name="ix_whlot_owner_customer"),
            models.Index(fields=["receipt"], name="ix_whlot_receipt"),
            models.Index(fields=["supply_order_line"], name="ix_whlot_supply_order_line"),
            models.Index(fields=["expiry_date"], name="ix_whlot_expiry"),
            *_audit_indexes("whlot"),
        ]

    def __str__(self) -> str:
        return f"{self.lot_kind} {self.lot_no}"


class LotBalance(models.Model):
    """Operational on-hand / reserved quantity of one lot at one location. Written **only** by the 0052
    ledger and reservation triggers (``ck_warehouse_lot_balance_ledger_only``); never deleted. Unit = the
    lot's unit."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lot = _fk("platform_core.MaterialLot")
    location = _fk("platform_core.WarehouseLocation")
    on_hand_qty = qty()
    reserved_qty = qty()
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "warehouse_lot_balance"
        constraints = [
            UniqueConstraint(fields=["lot", "location"], name="uq_warehouse_lot_balance_lot_location"),
            # INV-06-01: never negative; INV-06-03 / WH-02: never more reserved than on hand
            nonneg("warehouse_lot_balance", "on_hand_qty"),
            nonneg("warehouse_lot_balance", "reserved_qty"),
            CheckConstraint(
                condition=Q(reserved_qty__lte=F("on_hand_qty")),
                name="ck_warehouse_lot_balance_reserved_covered",
            ),
            _row_version("warehouse_lot_balance"),
        ]
        indexes = [models.Index(fields=["location"], name="ix_whbal_location")]

    def __str__(self) -> str:
        return f"balance {self.lot_id}@{self.location_id}"


# ------------------------------------------------------------------------------------------- holds
class QualityHoldKind(models.TextChoices):
    INCOMING_QUARANTINE = "INCOMING_QUARANTINE", "Incoming quarantine (DEC-099 open)"
    QUALITY_HOLD = "QUALITY_HOLD", "Quality hold"


class QualityHoldStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RELEASED = "RELEASED", "Released by QA"
    LOT_REJECTED = "LOT_REJECTED", "Lot rejected by QA"


class QualityHold(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lot = _fk("platform_core.MaterialLot")
    kind = models.CharField(max_length=20, choices=QualityHoldKind.choices)
    status = models.CharField(
        max_length=12, choices=QualityHoldStatus.choices, db_default=QualityHoldStatus.ACTIVE
    )
    reason = models.CharField(max_length=500)
    applied_by = _user_fk(null=False)
    applied_at = models.DateTimeField(db_default=Now())
    released_by = _user_fk()
    released_at = models.DateTimeField(null=True, blank=True)
    release_note = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_quality_hold"
        constraints = [
            UniqueConstraint(
                fields=["lot", "kind"],
                condition=Q(status=QualityHoldStatus.ACTIVE),
                name="uq_warehouse_quality_hold_one_active",
            ),
            status_check("warehouse_quality_hold", "kind", QualityHoldKind.values),
            status_check("warehouse_quality_hold", "status", QualityHoldStatus.values),
            CheckConstraint(condition=Q(min_length("reason", 3)), name="ck_warehouse_quality_hold_reason"),
            CheckConstraint(
                condition=(
                    Q(status=QualityHoldStatus.ACTIVE) & Q(released_by__isnull=True, released_at__isnull=True)
                )
                | (
                    ~Q(status=QualityHoldStatus.ACTIVE)
                    & Q(released_by__isnull=False, released_at__isnull=False)
                    & Q(min_length("release_note", 3))
                ),
                name="ck_warehouse_quality_hold_released_pair",
            ),
            _row_version("warehouse_quality_hold"),
        ]
        indexes = [
            models.Index(fields=["lot", "status"], name="ix_whhold_lot_status"),
            models.Index(fields=["applied_by"], name="ix_whhold_applied_by"),
            models.Index(fields=["released_by"], name="ix_whhold_released_by"),
            *_audit_indexes("whhold"),
        ]

    def __str__(self) -> str:
        return f"hold {self.lot_id} [{self.status}]"


# ------------------------------------------------------------------------------------------- separations
class SeparationStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    CLOSED = "CLOSED", "Closed"
    CANCELLED = "CANCELLED", "Cancelled"


class Separation(AuditColumns):
    """Separation of the material of one serial from the BOM aggregate of its RELEASED package (0052
    trigger)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    separation_no = models.CharField(max_length=DOC_NO_MAX)
    serial = _fk("platform_core.Serial")
    technical_package = _fk("platform_core.TechnicalPackage")
    bom_revision = _fk("platform_core.BomRevision")
    required_grade_text = models.CharField(max_length=GRADE_MAX, null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=SeparationStatus.choices, db_default=SeparationStatus.OPEN
    )
    requested_by = _user_fk(null=False)
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_separation"
        constraints = [
            UniqueConstraint(fields=["separation_no"], name="uq_warehouse_separation_no"),
            # SEPARATION_ALREADY_OPEN
            UniqueConstraint(
                fields=["serial"],
                condition=Q(status=SeparationStatus.OPEN),
                name="uq_warehouse_separation_one_open",
            ),
            CheckConstraint(condition=trimmed_nonempty("separation_no"), name="ck_warehouse_separation_no"),
            status_check("warehouse_separation", "status", SeparationStatus.values),
            CheckConstraint(
                condition=Q(required_grade_text__isnull=True) | trimmed_nonempty("required_grade_text"),
                name="ck_warehouse_separation_grade_text",
            ),
            CheckConstraint(
                condition=~Q(status=SeparationStatus.CANCELLED) | Q(min_length("cancel_reason", 3)),
                name="ck_warehouse_separation_cancel_reason",
            ),
            _row_version("warehouse_separation"),
        ]
        indexes = [
            models.Index(fields=["serial", "status"], name="ix_whsep_serial"),
            models.Index(fields=["technical_package"], name="ix_whsep_package"),
            models.Index(fields=["bom_revision"], name="ix_whsep_bom_revision"),
            models.Index(fields=["requested_by"], name="ix_whsep_requested_by"),
            *_audit_indexes("whsep"),
        ]

    def __str__(self) -> str:
        return self.separation_no


class LineState(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    RESERVED = "RESERVED", "Fully reserved"
    SHORTAGE = "SHORTAGE", "Partly or not covered"
    PARTIALLY_ISSUED = "PARTIALLY_ISSUED", "Partially issued"
    ISSUED = "ISSUED", "Issued"
    CLOSED = "CLOSED", "Closed"
    RELEASED = "RELEASED", "Released / cancelled"


class ConversionCheck(models.TextChoices):
    NOT_NEEDED = "NOT_NEEDED", "BOM unit = stock unit"
    APPROVED = "APPROVED", "APPROVED conversion used"
    MISSING = "MISSING", "No APPROVED conversion (not reservable, UOM_CONVERSION_MISSING)"


class SeparationLine(AuditColumns):
    """One line of the BOM aggregate key (material, role, colour, finish) - copied, never re-summed
    (BOM-02)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    separation = _fk("platform_core.Separation")
    material = _fk("platform_core.MaterialItem")
    material_role = models.ForeignKey(
        "platform_core.MaterialRole",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        db_column="material_role_code",
    )
    colour = _fk("platform_core.Colour", null=True)
    finish = _fk("platform_core.Finish", null=True)
    required_qty = qty()  # in ``uom`` (the material's base unit)
    uom = _fk("platform_core.MaterialUom")
    bom_qty = qty()  # as in the BOM aggregate, in ``bom_uom``
    bom_uom = _fk("platform_core.MaterialUom")
    conversion = _fk("platform_core.MaterialUomConversion", null=True)
    conversion_check = models.CharField(max_length=10, choices=ConversionCheck.choices)
    state = models.CharField(max_length=16, choices=LineState.choices, db_default=LineState.REQUESTED)

    class Meta:
        db_table = "warehouse_separation_line"
        constraints = [
            UniqueConstraint(
                fields=["separation", "material", "material_role", "colour", "finish"],
                nulls_distinct=False,
                name="uq_warehouse_separation_line_key",
            ),
            positive("warehouse_separation_line", "required_qty"),
            positive("warehouse_separation_line", "bom_qty"),
            status_check("warehouse_separation_line", "conversion_check", ConversionCheck.values),
            status_check("warehouse_separation_line", "state", LineState.values),
            CheckConstraint(
                condition=(
                    Q(conversion_check=ConversionCheck.NOT_NEEDED)
                    & Q(uom=F("bom_uom"), conversion__isnull=True, required_qty=F("bom_qty"))
                )
                | (
                    Q(conversion_check=ConversionCheck.APPROVED)
                    & ~Q(uom=F("bom_uom"))
                    & Q(conversion__isnull=False)
                )
                | (
                    Q(conversion_check=ConversionCheck.MISSING)
                    & ~Q(uom=F("bom_uom"))
                    & Q(conversion__isnull=True)
                ),
                name="ck_warehouse_separation_line_conversion",
            ),
            _row_version("warehouse_separation_line"),
        ]
        indexes = [
            models.Index(fields=["material"], name="ix_whsln_material"),
            models.Index(fields=["material_role"], name="ix_whsln_role"),
            models.Index(fields=["colour"], name="ix_whsln_colour"),
            models.Index(fields=["finish"], name="ix_whsln_finish"),
            models.Index(fields=["uom"], name="ix_whsln_uom"),
            models.Index(fields=["bom_uom"], name="ix_whsln_bom_uom"),
            models.Index(fields=["conversion"], name="ix_whsln_conversion"),
            *_audit_indexes("whsln"),
        ]

    def __str__(self) -> str:
        return f"line {self.separation_id} {self.material_id}"


class ReservationState(models.TextChoices):
    RESERVED = "RESERVED", "Reserved (counts in reserved_qty)"
    PARTIALLY_ISSUED = "PARTIALLY_ISSUED", "Partially issued (the rest counts in reserved_qty)"
    ISSUED = "ISSUED", "Fully issued"
    RELEASED = "RELEASED", "Released before any issue"
    CLOSED = "CLOSED", "Closed after a partial issue (the rest released)"


ACTIVE_RESERVATION_STATES = (ReservationState.RESERVED, ReservationState.PARTIALLY_ISSUED)


class MaterialReservation(AuditColumns):
    """Hard (lot-level) reservation of a separation line (DEC-097 (a) recommendation). ``qty - issued_qty``
    of an active reservation is part of its balance's ``reserved_qty`` (0052 trigger). ``issued_qty``
    changes only by ISSUE ledger entries. A hold on the lot suspends it (``suspended_at``, INV-06-05)
    without deleting it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    separation = _fk("platform_core.Separation")
    separation_line = _fk("platform_core.SeparationLine")
    serial = _fk("platform_core.Serial")
    material = _fk("platform_core.MaterialItem")
    lot = _fk("platform_core.MaterialLot")
    location = _fk("platform_core.WarehouseLocation")
    qty = qty()
    issued_qty = models.DecimalField(max_digits=24, decimal_places=6, db_default=0)
    uom = _fk("platform_core.MaterialUom")
    state = models.CharField(
        max_length=16, choices=ReservationState.choices, db_default=ReservationState.RESERVED
    )
    reserved_by = _user_fk(null=False)
    reserved_at = models.DateTimeField(db_default=Now())
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by_hold = _fk("platform_core.QualityHold", null=True)
    released_by = _user_fk()
    released_at = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_reservation"
        constraints = [
            positive("warehouse_reservation", "qty"),
            nonneg("warehouse_reservation", "issued_qty"),
            CheckConstraint(
                condition=Q(issued_qty__lte=F("qty")), name="ck_warehouse_reservation_issued_le_qty"
            ),
            status_check("warehouse_reservation", "state", ReservationState.values),
            # state <-> issued quantity (INV-06-06)
            CheckConstraint(
                condition=(Q(state=ReservationState.RESERVED) & Q(issued_qty=0))
                | (
                    Q(state=ReservationState.PARTIALLY_ISSUED)
                    & Q(issued_qty__gt=0)
                    & Q(issued_qty__lt=F("qty"))
                )
                | (Q(state=ReservationState.ISSUED) & Q(issued_qty=F("qty")))
                | (Q(state=ReservationState.RELEASED) & Q(issued_qty=0))
                | (Q(state=ReservationState.CLOSED) & Q(issued_qty__gt=0) & Q(issued_qty__lt=F("qty"))),
                name="ck_warehouse_reservation_state_issued",
            ),
            CheckConstraint(
                condition=(
                    Q(state__in=[ReservationState.RELEASED, ReservationState.CLOSED])
                    & Q(released_by__isnull=False, released_at__isnull=False)
                    & Q(min_length("release_reason", 3))
                )
                | (
                    ~Q(state__in=[ReservationState.RELEASED, ReservationState.CLOSED])
                    & Q(released_by__isnull=True, released_at__isnull=True)
                ),
                name="ck_warehouse_reservation_released_pair",
            ),
            CheckConstraint(
                condition=Q(suspended_at__isnull=True, suspended_by_hold__isnull=True)
                | Q(suspended_at__isnull=False, suspended_by_hold__isnull=False),
                name="ck_warehouse_reservation_suspended_pair",
            ),
            CheckConstraint(
                condition=Q(suspended_at__isnull=True) | Q(state__in=list(ACTIVE_RESERVATION_STATES)),
                name="ck_warehouse_reservation_suspended_active_only",
            ),
            _row_version("warehouse_reservation"),
        ]
        indexes = [
            models.Index(fields=["lot", "location", "state"], name="ix_whres_lot_location"),
            models.Index(fields=["separation"], name="ix_whres_separation"),
            models.Index(fields=["separation_line", "state"], name="ix_whres_line"),
            models.Index(fields=["serial"], name="ix_whres_serial"),
            models.Index(fields=["material"], name="ix_whres_material"),
            models.Index(fields=["location"], name="ix_whres_location"),
            models.Index(fields=["uom"], name="ix_whres_uom"),
            models.Index(fields=["suspended_by_hold"], name="ix_whres_hold"),
            models.Index(fields=["reserved_by"], name="ix_whres_reserved_by"),
            models.Index(fields=["released_by"], name="ix_whres_released_by"),
            *_audit_indexes("whres"),
        ]

    def __str__(self) -> str:
        return f"reservation {self.lot_id} {self.qty} [{self.state}]"


# ------------------------------------------------------------------------------------------- counts
class CycleCountKind(models.TextChoices):
    OPENING = "OPENING", "Opening count (DEC-095 open)"
    CYCLE = "CYCLE", "Cycle count"
    AD_HOC = "AD_HOC", "Ad-hoc count"


class CycleCountStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved (variances posted, DEC-102 open)"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"


class CycleCount(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    count_no = models.CharField(max_length=DOC_NO_MAX)
    kind = models.CharField(max_length=8, choices=CycleCountKind.choices)
    status = models.CharField(
        max_length=10, choices=CycleCountStatus.choices, db_default=CycleCountStatus.OPEN
    )
    blind = models.BooleanField(db_default=True)
    scope_location = _fk("platform_core.WarehouseLocation", null=True)
    scope_material_ids = models.JSONField(default=list, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    # REV-0641 (0057): number of ledger entries of the scope materials when a material-group OPENING count
    # (DEC-095 (c) wave) was submitted; the replacement is refused COUNT_STALE unless it is still the same
    # (the ledger is append-only, so any later posting of a group material changes it). NULL otherwise.
    scope_entry_mark = models.BigIntegerField(null=True, blank=True)
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_cycle_count"
        constraints = [
            UniqueConstraint(fields=["count_no"], name="uq_warehouse_cycle_count_no"),
            CheckConstraint(condition=trimmed_nonempty("count_no"), name="ck_warehouse_cycle_count_no"),
            status_check("warehouse_cycle_count", "kind", CycleCountKind.values),
            status_check("warehouse_cycle_count", "status", CycleCountStatus.values),
            CheckConstraint(
                condition=json_array("scope_material_ids"),
                name="ck_warehouse_cycle_count_scope_array",
            ),
            CheckConstraint(
                condition=Q(scope_entry_mark__isnull=True)
                | (Q(scope_entry_mark__gte=0) & Q(submitted_at__isnull=False)),
                name="ck_warehouse_cycle_count_scope_entry_mark",
            ),
            CheckConstraint(
                condition=~Q(
                    status__in=[
                        CycleCountStatus.SUBMITTED,
                        CycleCountStatus.APPROVED,
                        CycleCountStatus.REJECTED,
                    ]
                )
                | Q(submitted_at__isnull=False),
                name="ck_warehouse_cycle_count_submitted_at",
            ),
            # maker != checker: the approver is not the creator (and not a counter, 0052 trigger)
            CheckConstraint(
                condition=(
                    Q(status__in=[CycleCountStatus.APPROVED, CycleCountStatus.REJECTED])
                    & Q(approved_by__isnull=False, approved_at__isnull=False, created_by__isnull=False)
                    & ~Q(approved_by=F("created_by"))
                )
                | (
                    ~Q(status__in=[CycleCountStatus.APPROVED, CycleCountStatus.REJECTED])
                    & Q(approved_by__isnull=True, approved_at__isnull=True)
                ),
                name="ck_warehouse_cycle_count_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status__in=[CycleCountStatus.REJECTED, CycleCountStatus.CANCELLED])
                | Q(min_length("decision_reason", 3)),
                name="ck_warehouse_cycle_count_reason",
            ),
            _row_version("warehouse_cycle_count"),
        ]
        indexes = [
            models.Index(fields=["status", "kind"], name="ix_whcnt_status"),
            models.Index(fields=["scope_location"], name="ix_whcnt_scope_location"),
            models.Index(fields=["approved_by"], name="ix_whcnt_approved_by"),
            *_audit_indexes("whcnt"),
        ]

    def __str__(self) -> str:
        return self.count_no


class CycleCountLine(AuditColumns):
    """``expected_qty`` is the system figure frozen at submit (hidden from counters while blind)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cycle_count = _fk("platform_core.CycleCount")
    material = _fk("platform_core.MaterialItem")
    lot = _fk("platform_core.MaterialLot", null=True)
    location = _fk("platform_core.WarehouseLocation")
    uom = _fk("platform_core.MaterialUom")
    counted_qty = qty()
    expected_qty = qty(null=True)
    variance_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)  # signed
    counted_by = _user_fk(null=False)
    counted_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_cycle_count_line"
        constraints = [
            UniqueConstraint(
                fields=["cycle_count", "material", "lot", "location"],
                nulls_distinct=False,
                name="uq_warehouse_cycle_count_line_key",
            ),
            nonneg("warehouse_cycle_count_line", "counted_qty"),
            nonneg("warehouse_cycle_count_line", "expected_qty", null=True),
            CheckConstraint(
                condition=(Q(expected_qty__isnull=True) & Q(variance_qty__isnull=True))
                | (Q(expected_qty__isnull=False) & Q(variance_qty=F("counted_qty") - F("expected_qty"))),
                name="ck_warehouse_cycle_count_line_variance",
            ),
            _row_version("warehouse_cycle_count_line"),
        ]
        indexes = [
            models.Index(fields=["material"], name="ix_whcln_material"),
            models.Index(fields=["lot"], name="ix_whcln_lot"),
            models.Index(fields=["location"], name="ix_whcln_location"),
            models.Index(fields=["uom"], name="ix_whcln_uom"),
            models.Index(fields=["counted_by"], name="ix_whcln_counted_by"),
            *_audit_indexes("whcln"),
        ]

    def __str__(self) -> str:
        return f"count line {self.cycle_count_id}"


# ------------------------------------------------------------------------------------------- Rahkaran
# snapshot
class SourceSnapshotStatus(models.TextChoices):
    STAGED = "STAGED", "Staged"
    ACCOUNTED = "ACCOUNTED", "Accounted (current official dated total, DEC-016 open)"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer as_of"
    REJECTED = "REJECTED", "Rejected"


class SourceSnapshot(AuditColumns):
    """One Rahkaran stock export (one validated import batch; WH-01). Evidence only: never reserved, never
    operational stock (INV-06-09). Content frozen after STAGED; lines append-only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    import_batch = _fk("platform_core.ImportBatch")
    source = _fk("platform_core.IntegrationSource")
    as_of = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=SourceSnapshotStatus.choices, db_default=SourceSnapshotStatus.STAGED
    )
    line_count = models.IntegerField(db_default=0)
    unmatched_line_count = models.IntegerField(db_default=0)
    balance_mismatch_count = models.IntegerField(db_default=0)
    control_totals = models.JSONField(default=list, blank=True)
    accounted_by = _user_fk()
    accounted_at = models.DateTimeField(null=True, blank=True)
    superseded_by = _fk("platform_core.SourceSnapshot", null=True)
    reject_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_source_snapshot"
        constraints = [
            UniqueConstraint(fields=["import_batch"], name="uq_warehouse_source_snapshot_batch"),  # WH-01
            UniqueConstraint(
                fields=["source"],
                condition=Q(status=SourceSnapshotStatus.ACCOUNTED),
                name="uq_warehouse_source_snapshot_one_current",
            ),
            status_check("warehouse_source_snapshot", "status", SourceSnapshotStatus.values),
            nonneg("warehouse_source_snapshot", "line_count"),
            nonneg("warehouse_source_snapshot", "unmatched_line_count"),
            nonneg("warehouse_source_snapshot", "balance_mismatch_count"),
            CheckConstraint(
                condition=Q(unmatched_line_count__lte=F("line_count"))
                & Q(balance_mismatch_count__lte=F("line_count")),
                name="ck_warehouse_source_snapshot_counts_le_lines",
            ),
            CheckConstraint(
                condition=json_array("control_totals"),
                name="ck_warehouse_source_snapshot_control_totals_array",
            ),
            CheckConstraint(
                condition=~Q(status__in=[SourceSnapshotStatus.ACCOUNTED, SourceSnapshotStatus.SUPERSEDED])
                | Q(as_of__isnull=False, accounted_by__isnull=False, accounted_at__isnull=False),
                name="ck_warehouse_source_snapshot_accounted",
            ),
            CheckConstraint(
                condition=(Q(status=SourceSnapshotStatus.SUPERSEDED) & Q(superseded_by__isnull=False))
                | (~Q(status=SourceSnapshotStatus.SUPERSEDED) & Q(superseded_by__isnull=True)),
                name="ck_warehouse_source_snapshot_superseded_by",
            ),
            CheckConstraint(
                condition=~Q(superseded_by=F("id")), name="ck_warehouse_source_snapshot_not_own_successor"
            ),
            CheckConstraint(
                condition=~Q(status=SourceSnapshotStatus.REJECTED) | Q(min_length("reject_reason", 3)),
                name="ck_warehouse_source_snapshot_reject_reason",
            ),
            _row_version("warehouse_source_snapshot"),
        ]
        indexes = [
            models.Index(fields=["source", "as_of"], name="ix_whsnp_source_as_of"),
            models.Index(fields=["superseded_by"], name="ix_whsnp_superseded_by"),
            models.Index(fields=["accounted_by"], name="ix_whsnp_accounted_by"),
            *_audit_indexes("whsnp"),
        ]

    def __str__(self) -> str:
        return f"snapshot {self.import_batch_id} [{self.status}]"


class SnapshotLineMatch(models.TextChoices):
    MATCHED = "MATCHED", "Matched to a material"
    UNMATCHED = "UNMATCHED", "Item code not in the material master (never creates a material, C-209)"
    DISPUTED = "DISPUTED", "Matched material is DISPUTED"


class SnapshotBalanceCheck(models.TextChoices):
    OK = "OK", "opening + inbound - outbound = closing"
    MISMATCH = "MISMATCH", "Balance equation fails"
    INCOMPLETE = "INCOMPLETE", "A figure is missing"


class SourceSnapshotLine(models.Model):
    """Signed evidence of one export row (item x store x unit). Append-only; inserted only while STAGED."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    snapshot = _fk("platform_core.SourceSnapshot")
    staging_row = _fk("platform_core.StagingRow")
    source_cell_ref = models.CharField(max_length=32)
    material = _fk("platform_core.MaterialItem", null=True)
    item_code_text = models.CharField(max_length=64)
    uom_label = models.CharField(max_length=64)
    uom = _fk("platform_core.MaterialUom", null=True)
    store_code_text = models.CharField(max_length=64, blank=True, db_default="")
    opening_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    inbound_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    outbound_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    closing_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    balance_check = models.CharField(max_length=10, choices=SnapshotBalanceCheck.choices)
    match_status = models.CharField(max_length=10, choices=SnapshotLineMatch.choices)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_source_snapshot_line"
        constraints = [
            UniqueConstraint(
                fields=["snapshot", "staging_row"], name="uq_warehouse_source_snapshot_line_row"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("item_code_text"), name="ck_warehouse_snapshot_line_item_code"
            ),
            CheckConstraint(condition=~Q(source_cell_ref=""), name="ck_warehouse_snapshot_line_cell_ref"),
            status_check("warehouse_source_snapshot_line", "balance_check", SnapshotBalanceCheck.values),
            status_check("warehouse_source_snapshot_line", "match_status", SnapshotLineMatch.values),
            CheckConstraint(
                condition=(Q(match_status=SnapshotLineMatch.UNMATCHED) & Q(material__isnull=True))
                | (~Q(match_status=SnapshotLineMatch.UNMATCHED) & Q(material__isnull=False)),
                name="ck_warehouse_snapshot_line_match_material",
            ),
            CheckConstraint(
                condition=(
                    Q(balance_check=SnapshotBalanceCheck.INCOMPLETE)
                    & (
                        Q(opening_qty__isnull=True)
                        | Q(inbound_qty__isnull=True)
                        | Q(outbound_qty__isnull=True)
                        | Q(closing_qty__isnull=True)
                    )
                )
                | (
                    Q(balance_check=SnapshotBalanceCheck.OK)
                    & Q(closing_qty=F("opening_qty") + F("inbound_qty") - F("outbound_qty"))
                )
                | (
                    Q(balance_check=SnapshotBalanceCheck.MISMATCH)
                    & ~Q(closing_qty=F("opening_qty") + F("inbound_qty") - F("outbound_qty"))
                ),
                name="ck_warehouse_snapshot_line_balance_check",
            ),
        ]
        indexes = [
            models.Index(fields=["snapshot", "material"], name="ix_whsnl_snapshot_material"),
            models.Index(fields=["staging_row"], name="ix_whsnl_staging_row"),
            models.Index(fields=["material"], name="ix_whsnl_material"),
            models.Index(fields=["uom"], name="ix_whsnl_uom"),
        ]

    def __str__(self) -> str:
        return f"snapshot line {self.item_code_text}"


# ------------------------------------------------------------------------------------------- ledger
class LedgerKind(models.TextChoices):
    OPENING = "OPENING", "Opening balance (DEC-095 open)"
    RECEIPT = "RECEIPT", "Physical receipt"
    ISSUE = "ISSUE", "Issue to production out of a reservation"
    RETURN = "RETURN", "Return from production"
    MOVE = "MOVE", "Move between locations"
    COUNT_ADJUSTMENT_IN = "COUNT_ADJUSTMENT_IN", "Approved count variance (+)"
    COUNT_ADJUSTMENT_OUT = "COUNT_ADJUSTMENT_OUT", "Approved count variance (-)"
    REMNANT_SPLIT = "REMNANT_SPLIT", "Remnant split: out of the parent / into the remnant (DEC-105 open)"
    REVERSAL = "REVERSAL", "Reversal of one earlier entry"


_TO_ONLY = Q(from_location__isnull=True, to_location__isnull=False)
_FROM_ONLY = Q(from_location__isnull=False, to_location__isnull=True)


class StockLedgerEntry(models.Model):
    """Append-only operational stock ledger (INV-06-02). ``qty > 0``; direction = from / to location. Each
    insert updates ``warehouse_lot_balance`` inside the same statement (0052 trigger, row locks in location
    order); a posting that would make a balance negative or uncover a reservation is refused
    (NEGATIVE_STOCK_REFUSED)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_id = models.UUIDField()  # entries of one command share it (one DB transaction, INV-06-14)
    idempotency_key = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=20, choices=LedgerKind.choices)
    material = _fk("platform_core.MaterialItem")
    lot = _fk("platform_core.MaterialLot")
    qty = qty()
    uom = _fk("platform_core.MaterialUom")
    from_location = _fk("platform_core.WarehouseLocation", null=True)
    to_location = _fk("platform_core.WarehouseLocation", null=True)
    serial = _fk("platform_core.Serial", null=True)
    separation = _fk("platform_core.Separation", null=True)
    reservation = _fk("platform_core.MaterialReservation", null=True)
    receipt = _fk("platform_core.MaterialReceipt", null=True)
    cycle_count = _fk("platform_core.CycleCount", null=True)
    source_snapshot = _fk("platform_core.SourceSnapshot", null=True)
    external_ref = models.CharField(max_length=EXTERNAL_REF_MAX, null=True, blank=True)
    reverses_entry = _fk("platform_core.StockLedgerEntry", null=True)
    reason = models.CharField(max_length=500, blank=True, db_default="")
    occurred_at = models.DateTimeField()
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_stock_ledger"
        constraints = [
            positive("warehouse_stock_ledger", "qty"),
            status_check("warehouse_stock_ledger", "kind", LedgerKind.values),
            UniqueConstraint(
                fields=["reverses_entry"],
                condition=Q(reverses_entry__isnull=False),
                name="uq_warehouse_stock_ledger_one_reversal",
            ),
            CheckConstraint(
                condition=~Q(from_location=F("to_location")), name="ck_warehouse_stock_ledger_from_ne_to"
            ),
            # kind <-> direction / references
            CheckConstraint(
                condition=(
                    Q(kind=LedgerKind.OPENING)
                    & _TO_ONLY
                    & (Q(cycle_count__isnull=False) | Q(source_snapshot__isnull=False))
                )
                | (Q(kind=LedgerKind.RECEIPT) & _TO_ONLY & Q(receipt__isnull=False))
                | (Q(kind=LedgerKind.ISSUE) & _FROM_ONLY & Q(reservation__isnull=False, serial__isnull=False))
                | (Q(kind=LedgerKind.RETURN) & _TO_ONLY)
                | (Q(kind=LedgerKind.MOVE) & Q(from_location__isnull=False, to_location__isnull=False))
                | (Q(kind=LedgerKind.COUNT_ADJUSTMENT_IN) & _TO_ONLY & Q(cycle_count__isnull=False))
                | (Q(kind=LedgerKind.COUNT_ADJUSTMENT_OUT) & _FROM_ONLY & Q(cycle_count__isnull=False))
                | (Q(kind=LedgerKind.REMNANT_SPLIT) & (_TO_ONLY | _FROM_ONLY))
                | (
                    Q(kind=LedgerKind.REVERSAL)
                    & Q(reverses_entry__isnull=False)
                    & (_TO_ONLY | _FROM_ONLY | Q(from_location__isnull=False, to_location__isnull=False))
                ),
                name="ck_warehouse_stock_ledger_kind_shape",
            ),
            CheckConstraint(
                condition=Q(kind=LedgerKind.REVERSAL) | Q(reverses_entry__isnull=True),
                name="ck_warehouse_stock_ledger_reverses_only_reversal",
            ),
            CheckConstraint(
                condition=~Q(kind__in=[LedgerKind.MOVE, LedgerKind.REVERSAL, LedgerKind.REMNANT_SPLIT])
                | Q(min_length("reason", 3)),
                name="ck_warehouse_stock_ledger_reason",
            ),
            CheckConstraint(
                condition=Q(external_ref__isnull=True) | trimmed_nonempty("external_ref"),
                name="ck_warehouse_stock_ledger_external_ref",
            ),
        ]
        indexes = [
            models.Index(fields=["lot", "occurred_at"], name="ix_whled_lot"),
            models.Index(fields=["material", "occurred_at"], name="ix_whled_material"),
            models.Index(fields=["serial"], name="ix_whled_serial"),
            models.Index(fields=["transaction_id"], name="ix_whled_transaction"),
            models.Index(fields=["uom"], name="ix_whled_uom"),
            models.Index(fields=["from_location"], name="ix_whled_from"),
            models.Index(fields=["to_location"], name="ix_whled_to"),
            models.Index(fields=["separation"], name="ix_whled_separation"),
            models.Index(fields=["reservation"], name="ix_whled_reservation"),
            models.Index(fields=["receipt"], name="ix_whled_receipt"),
            models.Index(fields=["cycle_count"], name="ix_whled_cycle_count"),
            models.Index(fields=["source_snapshot"], name="ix_whled_snapshot"),
            models.Index(fields=["recorded_by"], name="ix_whled_recorded_by"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.qty} lot {self.lot_id}"


# ------------------------------------------------------------------------------------------- GAP
class GapState(models.TextChoices):
    OPEN = "OPEN", "Open"
    REFERRED_TO_SUPPLY = "REFERRED_TO_SUPPLY", "Referred to supply"
    SUPPLY_ANNOUNCED = "SUPPLY_ANNOUNCED", "Supply announced a delivery (never closes, WH-04)"
    CLOSED = "CLOSED", "Closed (qty_open = 0 by warehouse receipts)"
    CANCELLED = "CANCELLED", "Cancelled"


class GapCase(AuditColumns):
    """Shortage of one material for one serial. ``qty_open`` falls only through receipt allocations (0052
    trigger, INV-06-07); CLOSED needs ``qty_open = 0``."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gap_no = models.CharField(max_length=DOC_NO_MAX)
    serial = _fk("platform_core.Serial")
    material = _fk("platform_core.MaterialItem")
    separation_line = _fk("platform_core.SeparationLine", null=True)
    qty_original = qty()
    qty_open = qty()
    uom = _fk("platform_core.MaterialUom")
    state = models.CharField(max_length=20, choices=GapState.choices, db_default=GapState.OPEN)
    raised_by = _user_fk(null=False)
    closed_by = _user_fk()
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "warehouse_gap_case"
        constraints = [
            UniqueConstraint(fields=["gap_no"], name="uq_warehouse_gap_case_no"),
            CheckConstraint(condition=trimmed_nonempty("gap_no"), name="ck_warehouse_gap_case_no"),
            positive("warehouse_gap_case", "qty_original"),
            nonneg("warehouse_gap_case", "qty_open"),
            CheckConstraint(
                condition=Q(qty_open__lte=F("qty_original")), name="ck_warehouse_gap_case_open_le_original"
            ),
            status_check("warehouse_gap_case", "state", GapState.values),
            CheckConstraint(
                condition=~Q(state=GapState.CLOSED) | Q(qty_open=0), name="ck_warehouse_gap_case_closed_zero"
            ),
            CheckConstraint(
                condition=(
                    Q(state__in=[GapState.CLOSED, GapState.CANCELLED])
                    & Q(closed_by__isnull=False, closed_at__isnull=False)
                )
                | (
                    ~Q(state__in=[GapState.CLOSED, GapState.CANCELLED])
                    & Q(closed_by__isnull=True, closed_at__isnull=True)
                ),
                name="ck_warehouse_gap_case_closed_pair",
            ),
            CheckConstraint(
                condition=~Q(state=GapState.CANCELLED) | Q(min_length("close_reason", 3)),
                name="ck_warehouse_gap_case_cancel_reason",
            ),
            _row_version("warehouse_gap_case"),
        ]
        indexes = [
            models.Index(fields=["serial"], name="ix_whgap_serial"),
            models.Index(fields=["material", "state"], name="ix_whgap_material_state"),
            models.Index(fields=["separation_line"], name="ix_whgap_separation_line"),
            models.Index(fields=["uom"], name="ix_whgap_uom"),
            models.Index(fields=["raised_by"], name="ix_whgap_raised_by"),
            models.Index(fields=["closed_by"], name="ix_whgap_closed_by"),
            *_audit_indexes("whgap"),
        ]

    def __str__(self) -> str:
        return self.gap_no


class GapReceiptAllocation(models.Model):
    """Part of a warehouse receipt (one RECEIPT ledger entry) allocated to a GAP (WH-04). Append-only; the
    0052 trigger lowers the GAP's ``qty_open`` under its row lock and never allocates more than was
    received."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gap_case = _fk("platform_core.GapCase")
    receipt = _fk("platform_core.MaterialReceipt")
    receipt_entry = _fk("platform_core.StockLedgerEntry")
    qty = qty()
    allocated_by = _user_fk(null=False)
    allocated_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_gap_receipt_allocation"
        constraints = [
            UniqueConstraint(fields=["gap_case", "receipt_entry"], name="uq_warehouse_gap_allocation_entry"),
            positive("warehouse_gap_receipt_allocation", "qty"),
        ]
        indexes = [
            models.Index(fields=["receipt"], name="ix_whgal_receipt"),
            models.Index(fields=["receipt_entry"], name="ix_whgal_entry"),
            models.Index(fields=["allocated_by"], name="ix_whgal_allocated_by"),
        ]

    def __str__(self) -> str:
        return f"gap allocation {self.gap_case_id} {self.qty}"
