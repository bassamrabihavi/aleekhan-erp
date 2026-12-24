"""Dispatch tables (PHASE_09 / 09.2, part A; WORK-AHEAD: the phase is not formally started).

Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5, 6 and 7.1. Built here: only what needs nothing but
PHASE_02. The stock side (part B1: receipt, ledger, balance, count) is in ``stock_models``, the delivery side
(part B2: pick, delivery proof, return, closeout) in ``delivery_models``.

* A sales document is **evidence only**. It never posts stock (FG-02).
* Quantities are whole numbers in the unit of the order line.
* Rules that one row can show are CHECKs here. Rules over several rows, life cycles and frozen content are the
  triggers of the guard migration. The database writes ``drawn_qty`` and the MATCHED state of a document.
* Nothing is seeded; no permission, event type or route exists yet.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Length
from django.db.models.lookups import LessThanOrEqual

from platform_core.dispatch.rules import ShipmentState
from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import min_length, trimmed_nonempty

DOC_NO_MAX = 32  # shipment_no (contract maxLength)
SALES_DOC_NO_MAX = 64  # contract maxLength of document_no and document_no_raw
REASON_MAX = 500
# What ``dispatch.rules.DocumentKey`` removes or rewrites and may therefore never stand in a stored number:
# white space and direction marks, Persian and Arabic digits, small Latin letters, Arabic kaf and yeh.
# PostgreSQL escapes.
NOT_NORMALISED = (
    r"[a-z\s\u001C-\u001F\u0085\u00A0\u1680\u2000-\u200F\u2028-\u202F\u205F\u2066-\u2069\u3000\uFEFF"
    r"\u0660-\u0669\u06F0-\u06F9\u0643\u0649\u064A]"
)

# plain texts: a migration must not import the application enum
_S = ShipmentState
STATES = [s.value for s in ShipmentState]
DRAFT, CANCELLED = _S.DRAFT.value, _S.CANCELLED.value
AFTER_DEPARTURE = [s.value for s in (_S.DISPATCHED, _S.CUSTOMER_RECEIVED, _S.RETURN_PENDING, _S.RECONCILED)]


def _uuid() -> models.UUIDField:  # type: ignore[type-arg]
    return models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


def _reason() -> models.CharField:  # type: ignore[type-arg]
    return models.CharField(max_length=REASON_MAX, null=True, blank=True)


def _set(*fields: str) -> Q:
    return Q(**{f"{f}__isnull": False for f in fields})


def _null(*fields: str) -> Q:
    return Q(**{f"{f}__isnull": True for f in fields})


def _reason_text(field: str) -> Q:
    return trimmed_nonempty(field) & Q(min_length(field, 3)) & Q(LessThanOrEqual(Length(field), REASON_MAX))


def _set_exactly_when(name: str, when: Q, *fields: str) -> CheckConstraint:
    return CheckConstraint(condition=(when & _set(*fields)) | (~when & _null(*fields)), name=name)


# ------------------------------------------------------------------------------------------- locations
class FgLocationKind(models.TextChoices):
    STORAGE = "STORAGE", "Storage"
    QUARANTINE = "QUARANTINE", "Quarantine (goods here are never picked)"


class FgLocationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired (never deleted)"


class FgLocation(AuditColumns):
    """A place for finished goods. Code and kind never change. A location with stock is not
    retired (guard migration of part B1)."""

    id = _uuid()
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=FgLocationKind.choices)
    status = models.CharField(
        max_length=8, choices=FgLocationStatus.choices, db_default=FgLocationStatus.ACTIVE
    )

    class Meta:
        db_table = "fg_location"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_fg_location_code"),
            CheckConstraint(condition=_set("created_by"), name="ck_fg_location_creator_named"),
            CheckConstraint(condition=trimmed_nonempty("code"), name="ck_fg_location_code"),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_fg_location_name"),
            status_check("fg_location", "kind", FgLocationKind.values),
            status_check("fg_location", "status", FgLocationStatus.values),
            _row_version("fg_location"),
        ]
        indexes = [
            models.Index(fields=["kind", "status"], name="ix_fgloc_kind_status"),
            *_audit_indexes("fgloc"),
        ]

    def __str__(self) -> str:
        return self.code


# ------------------------------------------------------------------------------------------- sales document
class SalesDocumentSource(models.TextChoices):
    MANUAL = "MANUAL", "Typed in"
    RAHKARAN_IMPORT = "RAHKARAN_IMPORT", "Imported from Rahkaran"


class SalesDocumentState(models.TextChoices):
    ENTERED = "ENTERED", "Entered (its author can still correct it)"
    MATCHED = "MATCHED", "Matched to a shipment by a second person (content frozen for good)"
    CONFLICT = "CONFLICT", "The same number arrived with other content: not usable"
    CANCELLED = "CANCELLED", "Cancelled"


class DispatchSalesDocument(AuditColumns):
    """One Rahkaran sales issue. The person who matches it is not the person who entered it, and while it is
    ENTERED only its author changes it: so nobody matches content he wrote himself."""

    id = _uuid()
    source = models.CharField(max_length=15, choices=SalesDocumentSource.choices)
    fiscal_year = models.CharField(max_length=4)
    document_no = models.CharField(max_length=SALES_DOC_NO_MAX)  # normalised: dispatch.rules.DocumentKey
    document_no_raw = models.CharField(max_length=SALES_DOC_NO_MAX)
    customer = _fk("platform_core.Customer")
    state = models.CharField(
        max_length=9, choices=SalesDocumentState.choices, db_default=SalesDocumentState.ENTERED
    )
    entered_by = _user_fk(null=False)
    matched_by = _user_fk()  # who matched it first; each shipment names its own matcher
    matched_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = _reason()

    class Meta:
        db_table = "dispatch_sales_document"
        constraints = [
            # A cancelled document frees its number: the right one can be entered after a wrong one. It cannot
            # hide a departure, because a document in use is never cancelled and CANCELLED is final.
            UniqueConstraint(
                fields=["fiscal_year", "document_no"],
                condition=~Q(state=SalesDocumentState.CANCELLED),
                name="uq_dispatch_sales_document_key",
            ),
            status_check("dispatch_sales_document", "source", SalesDocumentSource.values),
            status_check("dispatch_sales_document", "state", SalesDocumentState.values),
            CheckConstraint(
                condition=Q(fiscal_year__regex=r"^[0-9]{4}$"), name="ck_dispatch_sales_document_year"
            ),
            CheckConstraint(
                condition=~Q(document_no="") & ~Q(document_no__regex=NOT_NORMALISED),
                name="ck_dispatch_sales_document_no_normalised",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("document_no_raw"), name="ck_dispatch_sales_document_no_raw"
            ),
            CheckConstraint(
                condition=_set("created_by") & Q(created_by=F("entered_by")),
                name="ck_dispatch_sales_document_entered_by_creator",
            ),
            CheckConstraint(
                condition=_null("matched_by") | ~Q(matched_by=F("entered_by")),
                name="ck_dispatch_sales_document_matched_by_other",
            ),
            CheckConstraint(
                condition=(
                    _null("matched_by", "matched_at") & ~Q(state=SalesDocumentState.MATCHED)
                    | _set("matched_by", "matched_at") & ~Q(state=SalesDocumentState.ENTERED)
                ),
                name="ck_dispatch_sales_document_matched",
            ),
            _set_exactly_when(
                "ck_dispatch_sales_document_cancelled",
                Q(state=SalesDocumentState.CANCELLED),
                "cancel_reason",
            ),
            CheckConstraint(
                condition=_null("cancel_reason") | _reason_text("cancel_reason"),
                name="ck_dispatch_sales_document_cancel_reason",
            ),
            _row_version("dispatch_sales_document"),
        ]
        indexes = [
            models.Index(fields=["customer", "state"], name="ix_dsdoc_customer_state"),
            models.Index(fields=["entered_by"], name="ix_dsdoc_entered_by"),
            models.Index(fields=["matched_by"], name="ix_dsdoc_matched_by"),
            *_audit_indexes("dsdoc"),
        ]

    def __str__(self) -> str:
        return f"{self.fiscal_year}/{self.document_no} [{self.state}]"


class DispatchSalesDocumentLine(AuditColumns):
    """``drawn_qty`` is what matched, not cancelled shipment lines take from this line. The database writes
    it and refuses any other value."""

    id = _uuid()
    sales_document = _fk("platform_core.DispatchSalesDocument")
    line_no = models.IntegerField()
    serial = _fk("platform_core.Serial")
    qty = models.IntegerField()
    drawn_qty = models.IntegerField(db_default=0)

    class Meta:
        db_table = "dispatch_sales_document_line"
        constraints = [
            UniqueConstraint(fields=["sales_document", "line_no"], name="uq_dispatch_sales_document_line_no"),
            CheckConstraint(condition=Q(line_no__gte=1), name="ck_dispatch_sales_document_line_no_pos"),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_dispatch_sales_document_line_qty_pos"),
            CheckConstraint(
                condition=Q(drawn_qty__gte=0) & Q(drawn_qty__lte=F("qty")),
                name="ck_dispatch_sales_document_line_drawn_within_qty",
            ),
            _row_version("dispatch_sales_document_line"),
        ]
        indexes = [
            models.Index(fields=["serial"], name="ix_dsdocl_serial"),
            *_audit_indexes("dsdocl"),
        ]

    def __str__(self) -> str:
        return f"{self.sales_document_id}#{self.line_no}"


# ------------------------------------------------------------------------------------------- shipment
class DispatchShipment(AuditColumns):
    """One departure plan for one customer. States and transitions: ``dispatch.rules.SHIPMENT_MACHINE``.
    PICKED and every later state are proved by the database (part B2, 0907)."""

    id = _uuid()
    shipment_no = models.CharField(max_length=DOC_NO_MAX)
    customer = _fk("platform_core.Customer")
    state = models.CharField(max_length=17, choices=[(s, s) for s in STATES], db_default=DRAFT)
    planned_date = models.DateField(null=True, blank=True)
    document_matched_by = _user_fk()
    document_matched_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = _reason()  # why it went back to DRAFT the last time; cleared by the next match
    cancel_reason = _reason()
    dispatched_by = _user_fk()
    dispatched_at = models.DateTimeField(null=True, blank=True)
    late_entry_reason = _reason()  # why a departure of an earlier day is entered only now (0906)

    class Meta:
        db_table = "dispatch_shipment"
        constraints = [
            UniqueConstraint(fields=["shipment_no"], name="uq_dispatch_shipment_no"),
            CheckConstraint(condition=_set("created_by"), name="ck_dispatch_shipment_creator_named"),
            CheckConstraint(condition=trimmed_nonempty("shipment_no"), name="ck_dispatch_shipment_no"),
            status_check("dispatch_shipment", "state", STATES),
            CheckConstraint(
                condition=(
                    _null("document_matched_by", "document_matched_at") & Q(state__in=[DRAFT, CANCELLED])
                    | _set("document_matched_by", "document_matched_at") & ~Q(state=DRAFT)
                ),
                name="ck_dispatch_shipment_document_matched",
            ),
            _set_exactly_when(
                "ck_dispatch_shipment_dispatched",
                Q(state__in=AFTER_DEPARTURE),
                "dispatched_by",
                "dispatched_at",
            ),
            CheckConstraint(
                condition=_null("late_entry_reason")
                | _reason_text("late_entry_reason") & Q(state__in=AFTER_DEPARTURE),
                name="ck_dispatch_shipment_late_entry_reason",
            ),
            _set_exactly_when("ck_dispatch_shipment_cancelled", Q(state=CANCELLED), "cancel_reason"),
            CheckConstraint(
                condition=_null("cancel_reason") | _reason_text("cancel_reason"),
                name="ck_dispatch_shipment_cancel_reason",
            ),
            CheckConstraint(
                condition=_null("reopen_reason")
                | _reason_text("reopen_reason") & Q(state__in=[DRAFT, CANCELLED]),
                name="ck_dispatch_shipment_reopen_reason",
            ),
            _row_version("dispatch_shipment"),
        ]
        indexes = [
            models.Index(fields=["customer", "state"], name="ix_dship_customer_state"),
            models.Index(fields=["state", "planned_date"], name="ix_dship_state_date"),
            models.Index(fields=["document_matched_by"], name="ix_dship_matched_by"),
            models.Index(fields=["dispatched_by"], name="ix_dship_dispatched_by"),
            *_audit_indexes("dship"),
        ]

    def __str__(self) -> str:
        return f"{self.shipment_no} [{self.state}]"


class DispatchShipmentLine(AuditColumns):
    """``document_line`` is NULL in a DRAFT; it is set in the transaction of the match and cleared when the
    shipment goes back to DRAFT."""

    id = _uuid()
    shipment = _fk("platform_core.DispatchShipment")
    line_no = models.IntegerField()
    serial = _fk("platform_core.Serial")
    order_line = _fk("platform_core.CustomerOrderLine")
    document_line = _fk("platform_core.DispatchSalesDocumentLine", null=True)
    qty = models.IntegerField()
    received_qty = models.IntegerField(db_default=0)
    refused_qty = models.IntegerField(db_default=0)
    lost_qty = models.IntegerField(db_default=0)

    class Meta:
        db_table = "dispatch_shipment_line"
        constraints = [
            UniqueConstraint(fields=["shipment", "line_no"], name="uq_dispatch_shipment_line_no"),
            CheckConstraint(condition=_set("created_by"), name="ck_dispatch_shipment_line_creator_named"),
            CheckConstraint(condition=Q(line_no__gte=1), name="ck_dispatch_shipment_line_no_pos"),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_dispatch_shipment_line_qty_pos"),
            CheckConstraint(
                condition=Q(received_qty__gte=0) & Q(refused_qty__gte=0) & Q(lost_qty__gte=0),
                name="ck_dispatch_shipment_line_results_nonneg",
            ),
            CheckConstraint(
                condition=Q(qty__gte=F("received_qty") + F("refused_qty") + F("lost_qty")),
                name="ck_dispatch_shipment_line_results_within_qty",
            ),
            _row_version("dispatch_shipment_line"),
        ]
        indexes = [
            models.Index(fields=["serial"], name="ix_dshipl_serial"),
            models.Index(fields=["order_line"], name="ix_dshipl_order_line"),
            models.Index(fields=["document_line"], name="ix_dshipl_document_line"),
            *_audit_indexes("dshipl"),
        ]

    def __str__(self) -> str:
        return f"{self.shipment_id}#{self.line_no}"
