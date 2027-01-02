"""Stock side of finished goods (PHASE_09 / 09.2, part B1; WORK-AHEAD: the phase is not formally started).

Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5, 6 and 7.4; what is built and which readings were
chosen: docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 27. Rules that one row can show are CHECKs here,
everything else is in the guard migration (0904).

Part B2 (0906, ``delivery_models``) added the returns: ``return_id`` on ledger, balance and discrepancy, the
pick of a DISPATCH entry and the outcome of a closed return. Goods under a return have a balance of their own,
without a QC release (INV-09-10).
"""

from __future__ import annotations

from typing import Final

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.dispatch.delivery_models import return_fk
from platform_core.dispatch.models import (
    DOC_NO_MAX,
    _null,
    _reason,
    _reason_text,
    _set,
    _set_exactly_when,
    _uuid,
)
from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import trimmed_nonempty

ERP_REF_MAX = 64  # contract maxLength of erp_document_ref


def _ix(short: str, *fields: str) -> list[models.Index]:
    return [models.Index(fields=[f], name=f"ix_{short}_{f}") for f in fields]


# ------------------------------------------------------------------------------------------- receipt
class FgReceipt(AuditColumns):
    """Goods released by QC, counted by the store and put into a location. ``id`` is the receipt id that
    Production books in the same transaction (INV-09-13). A receipt never changes; only the Rahkaran receipt
    number is added once, later, and nothing waits for it (DEC-107)."""

    id = _uuid()
    receipt_no = models.CharField(max_length=DOC_NO_MAX)
    qc_release = _fk("platform_core.QualityReleaseRecord")
    serial = _fk("platform_core.Serial")
    work_batch = _fk("platform_core.WorkBatch")
    counted_qty = models.IntegerField()
    # the counter says that nothing more is coming for the release: a shortfall then opens a discrepancy
    final_count = models.BooleanField()
    location = _fk("platform_core.FgLocation")
    counted_by = _user_fk(null=False)
    counted_at = models.DateTimeField(db_default=Now())
    erp_document_ref = models.CharField(max_length=ERP_REF_MAX, null=True, blank=True)
    erp_matched_by = _user_fk()
    erp_matched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fg_receipt"
        constraints = [
            UniqueConstraint(fields=["receipt_no"], name="uq_fg_receipt_no"),
            CheckConstraint(condition=trimmed_nonempty("receipt_no"), name="ck_fg_receipt_no"),
            CheckConstraint(condition=Q(counted_qty__gt=0), name="ck_fg_receipt_counted_qty_pos"),
            CheckConstraint(
                condition=_set("created_by") & Q(created_by=F("counted_by")),
                name="ck_fg_receipt_counted_by_creator",
            ),
            CheckConstraint(
                condition=_null("erp_document_ref", "erp_matched_by", "erp_matched_at")
                | _set("erp_document_ref", "erp_matched_by", "erp_matched_at"),
                name="ck_fg_receipt_erp_whole",
            ),
            CheckConstraint(
                condition=_null("erp_document_ref") | trimmed_nonempty("erp_document_ref"),
                name="ck_fg_receipt_erp_document_ref",
            ),
            _row_version("fg_receipt"),
        ]
        indexes = [
            *_ix("fgrec", "qc_release", "serial", "work_batch", "location", "counted_by"),
            *_ix("fgrec", "erp_matched_by", "erp_document_ref"),
            *_audit_indexes("fgrec"),
        ]

    def __str__(self) -> str:
        return self.receipt_no


class DiscrepancyState(models.TextChoices):
    OPEN = "OPEN", "Open"
    RESOLVED = "RESOLVED", "Resolved"


class DiscrepancyResolution(models.TextChoices):
    RECOUNTED = "RECOUNTED", "Counted again"
    GOODS_FOUND = "GOODS_FOUND", "The goods were found"
    CONFIRMED_MISSING = "CONFIRMED_MISSING", "Confirmed missing"
    SPOILED_AFTER_RELEASE = "SPOILED_AFTER_RELEASE", "Spoiled between the release and the store"
    RECEIPT_RETURNED = "RECEIPT_RETURNED", "The receipt was sent back (system only)"


class FgReceiptDiscrepancy(AuditColumns):
    """The store counted fewer pieces than QC released (DEC-126). The two quantities are those of the moment
    it was opened; the database compares them with the release and its receipts."""

    id = _uuid()
    qc_release = _fk("platform_core.QualityReleaseRecord")
    released_qty = models.IntegerField()
    counted_qty = models.IntegerField()
    counted_by = _user_fk(null=False)
    # a short count of a GRADE_ERROR return (INV-09-14); empty = a short receipt
    goods_return = return_fk(null=True)
    state = models.CharField(max_length=8, choices=DiscrepancyState.choices, db_default=DiscrepancyState.OPEN)
    resolution = models.CharField(max_length=21, choices=DiscrepancyResolution.choices, null=True, blank=True)
    reason = _reason()
    resolved_by = _user_fk()
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fg_receipt_discrepancy"
        constraints = [
            UniqueConstraint(
                fields=["qc_release"],
                condition=Q(state=DiscrepancyState.OPEN) & _null("goods_return"),
                name="uq_fg_receipt_discrepancy_one_open",
            ),
            UniqueConstraint(
                fields=["goods_return"],
                condition=_set("goods_return"),
                name="uq_fg_receipt_discrepancy_return",
            ),
            status_check("fg_receipt_discrepancy", "state", DiscrepancyState.values),
            CheckConstraint(
                condition=_null("resolution") | Q(resolution__in=DiscrepancyResolution.values),
                name="ck_fg_receipt_discrepancy_resolution",
            ),
            CheckConstraint(
                condition=Q(counted_qty__gte=0) & Q(released_qty__gt=F("counted_qty")),
                name="ck_fg_receipt_discrepancy_fewer_counted",
            ),
            CheckConstraint(
                condition=_set("created_by") & Q(created_by=F("counted_by")),
                name="ck_fg_receipt_discrepancy_counted_by_creator",
            ),
            _set_exactly_when(
                "ck_fg_receipt_discrepancy_resolved",
                Q(state=DiscrepancyState.RESOLVED),
                "resolution",
                "reason",
                "resolved_by",
                "resolved_at",
            ),
            CheckConstraint(
                condition=_null("reason") | _reason_text("reason"), name="ck_fg_receipt_discrepancy_reason"
            ),
            CheckConstraint(
                condition=_null("resolved_by") | ~Q(resolved_by=F("counted_by")),
                name="ck_fg_receipt_discrepancy_resolved_by_other",
            ),
            _row_version("fg_receipt_discrepancy"),
        ]
        indexes = [
            *_ix("fgdis", "qc_release", "state", "counted_by", "resolved_by"),
            *_ix("fgdis", "goods_return"),
            *_audit_indexes("fgdis"),
        ]

    def __str__(self) -> str:
        return f"{self.counted_qty} of {self.released_qty} [{self.state}]"


# ------------------------------------------------------------------------------------------- counts
class FgCountState(models.TextChoices):
    OPEN = "OPEN", "Being counted (the expected quantity is not stored yet: blind)"
    SUBMITTED = "SUBMITTED", "Submitted (the database wrote the expected quantities)"
    APPROVED = "APPROVED", "Approved by another person, the differences are posted"
    REJECTED = "REJECTED", "Rejected, nothing posted"
    CANCELLED = "CANCELLED", "Cancelled by its starter before the first line, nothing posted"


class FgCount(AuditColumns):
    """A blind count of one location (DEC-131: as the material count). The states are those of the contract
    fragment. Who started a count by mistake cancels it while it has no line; with a line it is submitted and
    rejected."""

    id = _uuid()
    count_no = models.CharField(max_length=DOC_NO_MAX)
    location = _fk("platform_core.FgLocation")
    blind = models.BooleanField(db_default=True)
    state = models.CharField(max_length=9, choices=FgCountState.choices, db_default=FgCountState.OPEN)
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = _reason()
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = _reason()

    class Meta:
        db_table = "fg_count"
        constraints = [
            UniqueConstraint(fields=["count_no"], name="uq_fg_count_no"),
            CheckConstraint(condition=trimmed_nonempty("count_no"), name="ck_fg_count_no"),
            CheckConstraint(condition=_set("created_by"), name="ck_fg_count_creator_named"),
            CheckConstraint(condition=Q(blind=True), name="ck_fg_count_blind"),  # DEC-131 knows no other
            status_check("fg_count", "state", FgCountState.values),
            _set_exactly_when(
                "ck_fg_count_submitted",
                ~Q(state__in=[FgCountState.OPEN, FgCountState.CANCELLED]),
                "submitted_by",
                "submitted_at",
            ),
            _set_exactly_when(
                "ck_fg_count_decided",
                Q(state__in=[FgCountState.APPROVED, FgCountState.REJECTED]),
                "decided_by",
                "decided_at",
            ),
            CheckConstraint(
                condition=_null("decided_by")
                | ~Q(decided_by=F("created_by")) & ~Q(decided_by=F("submitted_by")),
                name="ck_fg_count_decided_by_other",
            ),
            CheckConstraint(
                condition=_null("decision_reason") & ~Q(state=FgCountState.REJECTED)
                | _set("decided_by", "decision_reason") & _reason_text("decision_reason"),
                name="ck_fg_count_decision_reason",
            ),
            _set_exactly_when(
                "ck_fg_count_cancelled",
                Q(state=FgCountState.CANCELLED),
                "cancelled_by",
                "cancelled_at",
                "cancel_reason",
            ),
            CheckConstraint(
                condition=_null("cancelled_by") | Q(cancelled_by=F("created_by")),
                name="ck_fg_count_cancelled_by_starter",
            ),
            CheckConstraint(
                condition=_null("cancel_reason") | _reason_text("cancel_reason"),
                name="ck_fg_count_cancel_reason",
            ),
            _row_version("fg_count"),
        ]
        indexes = [
            models.Index(fields=["location", "state"], name="ix_fgcnt_location_state"),
            *_ix("fgcnt", "submitted_by", "decided_by", "cancelled_by"),
            *_audit_indexes("fgcnt"),
        ]

    def __str__(self) -> str:
        return f"{self.count_no} [{self.state}]"


class FgCountLine(AuditColumns):
    """One release found (or missed: 0) in the counted location. Goods under a return have no line. Only the
    person who counted a line corrects it, so every counter stays visible to the approval."""

    id = _uuid()
    count = _fk("platform_core.FgCount")
    qc_release = _fk("platform_core.QualityReleaseRecord")
    serial = _fk("platform_core.Serial")
    counted_qty = models.IntegerField()
    expected_qty = models.IntegerField(null=True, blank=True)  # written by the database at the submit
    variance_qty = models.IntegerField(null=True, blank=True)  # counted - expected, signed
    counted_by = _user_fk(null=False)
    counted_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "fg_count_line"
        constraints = [
            UniqueConstraint(fields=["count", "qc_release"], name="uq_fg_count_line_release"),
            CheckConstraint(condition=Q(counted_qty__gte=0), name="ck_fg_count_line_counted_qty_nonneg"),
            CheckConstraint(
                condition=_null("expected_qty", "variance_qty")
                | _set("expected_qty", "variance_qty")
                & Q(expected_qty__gte=0)
                & Q(variance_qty=F("counted_qty") - F("expected_qty")),
                name="ck_fg_count_line_variance",
            ),
            CheckConstraint(
                condition=_set("created_by") & Q(created_by=F("counted_by")),
                name="ck_fg_count_line_counted_by_creator",
            ),
            _row_version("fg_count_line"),
        ]
        indexes = [*_ix("fgcln", "qc_release", "serial", "counted_by"), *_audit_indexes("fgcln")]

    def __str__(self) -> str:
        return f"{self.count_id}: {self.counted_qty}"


# ------------------------------------------------------------------------------------------- ledger
class FgLedgerKind(models.TextChoices):
    """The complete list of the contract fragment (``FgLedgerKind``)."""

    RECEIPT = "RECEIPT", "Counted goods of a QC release, into storage"
    MOVE = "MOVE", "From one location to another"
    COUNT_IN = "COUNT_IN", "Surplus of an approved count"
    COUNT_OUT = "COUNT_OUT", "Shortage of an approved count"
    RECEIPT_RETURN = "RECEIPT_RETURN", "Out of storage into a return: a wrong receipt or a wrong grade"
    DISPATCH = "DISPATCH", "Left the factory with a shipment"
    ISSUE_REWORK = "ISSUE_REWORK", "Blocked goods handed to rework"
    ISSUE_SCRAP = "ISSUE_SCRAP", "Blocked goods handed to scrap"
    RETURN_IN = "RETURN_IN", "Counted goods of a return, into quarantine"
    RETURN_RELEASED = "RETURN_RELEASED", "Out of quarantine into storage under the new QC release"
    RETURN_REWORK = "RETURN_REWORK", "Out of quarantine to rework"
    RETURN_SCRAP = "RETURN_SCRAP", "Out of quarantine to scrap"


_K = FgLedgerKind

_SHAPED: Final = (
    "qc_release",
    "from_location",
    "to_location",
    "receipt",
    "count_line",
    "shipment_line",
    "pick",
    "blocked_disposition",
    "goods_return",
    "return_outcome",
)
_OUT_OF_RETURN: Final = ("from_location", "goods_return", "return_outcome")
# kind -> which of these columns are set; the others are NULL. Goods under a return have no release
# (INV-09-10): RETURN_RELEASED takes them out of the return at ``from`` and puts them under the release at
# ``to``.
SHAPES: Final[dict[str, tuple[str, ...]]] = {
    _K.RECEIPT: ("qc_release", "to_location", "receipt"),
    _K.MOVE: ("qc_release", "from_location", "to_location"),
    _K.COUNT_IN: ("qc_release", "to_location", "count_line"),
    _K.COUNT_OUT: ("qc_release", "from_location", "count_line"),
    _K.RECEIPT_RETURN: ("qc_release", "from_location", "goods_return"),
    _K.DISPATCH: ("qc_release", "from_location", "shipment_line", "pick"),
    _K.ISSUE_REWORK: ("qc_release", "from_location", "blocked_disposition"),
    _K.ISSUE_SCRAP: ("qc_release", "from_location", "blocked_disposition"),
    _K.RETURN_IN: ("to_location", "goods_return"),
    _K.RETURN_RELEASED: ("qc_release", "to_location", *_OUT_OF_RETURN),
    _K.RETURN_REWORK: _OUT_OF_RETURN,
    _K.RETURN_SCRAP: _OUT_OF_RETURN,
}
# kind -> columns that may be set or not: a wrong grade is sent back without a receipt
OPTIONAL: Final[dict[str, tuple[str, ...]]] = {_K.RECEIPT_RETURN: ("receipt",)}
NEEDS_REASON: Final = [_K.MOVE.value, _K.COUNT_IN.value, _K.COUNT_OUT.value, _K.RECEIPT_RETURN.value]


def _shape() -> Q:
    out = Q()
    for kind, given in SHAPES.items():
        free = (*given, *OPTIONAL.get(kind, ()))
        out |= Q(kind=str(kind)) & _set(*given) & _null(*(c for c in _SHAPED if c not in free))
    return out


class FgStockLedgerEntry(models.Model):
    """Append-only. ``qty`` is positive, the direction is ``from`` / ``to``. An INSERT writes the balance in
    the same statement."""

    id = _uuid()
    transaction_id = models.UUIDField()  # entries of one command share it
    kind = models.CharField(max_length=15, choices=FgLedgerKind.choices)
    serial = _fk("platform_core.Serial")
    qc_release = _fk("platform_core.QualityReleaseRecord", null=True)
    qty = models.IntegerField()
    from_location = _fk("platform_core.FgLocation", null=True)
    to_location = _fk("platform_core.FgLocation", null=True)
    receipt = _fk("platform_core.FgReceipt", null=True)
    count_line = _fk("platform_core.FgCountLine", null=True)
    shipment_line = _fk("platform_core.DispatchShipmentLine", null=True)
    pick = _fk("platform_core.DispatchPick", null=True)
    blocked_disposition = _fk("platform_core.QualityBlockedGoodsDisposition", null=True)
    goods_return = return_fk(null=True)
    return_outcome = _fk("platform_core.DispatchReturnOutcome", null=True)
    reason = _reason()
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "fg_stock_ledger"
        constraints = [
            status_check("fg_stock_ledger", "kind", FgLedgerKind.values),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_fg_stock_ledger_qty_pos"),
            CheckConstraint(condition=_shape(), name="ck_fg_stock_ledger_kind_shape"),
            CheckConstraint(
                condition=_null("from_location") | _null("to_location") | ~Q(from_location=F("to_location")),
                name="ck_fg_stock_ledger_two_locations",
            ),
            CheckConstraint(
                condition=_null("reason") & ~Q(kind__in=NEEDS_REASON)
                | _set("reason") & _reason_text("reason"),
                name="ck_fg_stock_ledger_reason",
            ),
            UniqueConstraint(
                fields=["receipt"], condition=Q(kind=_K.RECEIPT), name="uq_fg_stock_ledger_receipt_once"
            ),
            # a receipt that is sent back may lie in several places
            UniqueConstraint(
                fields=["goods_return", "from_location"],
                condition=Q(kind=_K.RECEIPT_RETURN),
                name="uq_fg_stock_ledger_sent_back_once",
            ),
            UniqueConstraint(
                fields=["goods_return"],
                condition=Q(kind=_K.RETURN_IN),
                name="uq_fg_stock_ledger_return_in_once",
            ),
            # a shipment leaves once (INV-09-06)
            UniqueConstraint(
                fields=["shipment_line", "pick"], condition=_set("pick"), name="uq_fg_stock_ledger_pick_once"
            ),
            UniqueConstraint(
                fields=["return_outcome"],
                condition=_set("return_outcome"),
                name="uq_fg_stock_ledger_outcome_once",
            ),
            UniqueConstraint(
                fields=["count_line"], condition=_set("count_line"), name="uq_fg_stock_ledger_count_once"
            ),
        ]
        indexes = [
            models.Index(fields=["qc_release", "to_location"], name="ix_fgled_release_to"),
            models.Index(fields=["qc_release", "from_location"], name="ix_fgled_release_from"),
            models.Index(fields=["serial", "recorded_at"], name="ix_fgled_serial_time"),
            *_ix("fgled", "transaction_id", "from_location", "to_location", "receipt", "count_line"),
            *_ix("fgled", "shipment_line", "blocked_disposition", "recorded_by"),
            *_ix("fgled", "pick", "goods_return", "return_outcome"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.qty}"


class FgStockBalance(AuditColumns):
    """What lies in a location under one QC release or one return: always the exact sum of the ledger, written
    only by the database. ``picked_qty`` is the exact sum of the living picks; goods of a return are never
    picked."""

    id = _uuid()
    serial = _fk("platform_core.Serial")
    qc_release = _fk("platform_core.QualityReleaseRecord", null=True)
    goods_return = return_fk(null=True)
    location = _fk("platform_core.FgLocation")
    on_hand_qty = models.IntegerField()
    picked_qty = models.IntegerField(db_default=0)

    class Meta:
        db_table = "fg_stock_balance"
        constraints = [
            UniqueConstraint(fields=["qc_release", "location"], name="uq_fg_stock_balance_place"),
            UniqueConstraint(fields=["goods_return", "location"], name="uq_fg_stock_balance_return_place"),
            CheckConstraint(
                condition=_set("qc_release") & _null("goods_return")
                | _null("qc_release") & _set("goods_return") & Q(picked_qty=0),
                name="ck_fg_stock_balance_release_or_return",
            ),
            CheckConstraint(condition=Q(on_hand_qty__gte=0), name="ck_fg_stock_balance_on_hand_nonneg"),
            CheckConstraint(
                condition=Q(picked_qty__gte=0) & Q(picked_qty__lte=F("on_hand_qty")),
                name="ck_fg_stock_balance_picked_within_on_hand",
            ),
            _row_version("fg_stock_balance"),
        ]
        indexes = [*_ix("fgbal", "serial", "location"), *_audit_indexes("fgbal")]

    def __str__(self) -> str:
        return f"{self.on_hand_qty} ({self.picked_qty} picked)"
