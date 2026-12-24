"""Delivery side of finished goods (PHASE_09 / 09.2, part B2; WORK-AHEAD: the phase is not formally started).

Design: docs/discovery/PHASE_09_DISCOVERY.md sections 5, 6 and 7; what is built and which readings were
chosen: docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 28. Rules that one row can show are CHECKs here,
everything else is in the guard migration (0907).

* A pick is freed (``freed_at``), never deleted, when its shipment goes back to DRAFT or is cancelled.
* Goods under a return belong to the return, not to a QC release (INV-09-10). No row here says that they are
  good: only PHASE_08 decides that, and :class:`DispatchReturnOutcome` repeats its decision.
* The serial status belongs to PHASE_02. :class:`DispatchSerialCloseout` is only the history of what our own
  quantities say.
"""

from __future__ import annotations

from typing import Final

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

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

RECEIVER_MAX = 100  # contract maxLength of receiver_name


def _ix(short: str, *fields: str) -> list[models.Index]:
    return [models.Index(fields=[f], name=f"ix_{short}_{f}") for f in fields]


def return_fk(*, null: bool = False) -> models.ForeignKey:  # type: ignore[type-arg]
    """``return`` is a Python keyword, so the field is ``goods_return``; the column is ``return_id``."""
    return models.ForeignKey(
        "platform_core.DispatchReturn",
        on_delete=models.PROTECT,
        null=null,
        blank=null,
        related_name="+",
        db_index=False,
        db_column="return_id",
    )


# ------------------------------------------------------------------------------------------- pick
class DispatchPick(AuditColumns):
    """Goods of one release in one place that wait for the departure of a shipment line. While it lives (not
    freed, not posted out) it is in ``picked_qty`` of the balance."""

    id = _uuid()
    shipment_line = _fk("platform_core.DispatchShipmentLine")
    qc_release = _fk("platform_core.QualityReleaseRecord")
    location = _fk("platform_core.FgLocation")
    qty = models.IntegerField()
    freed_at = models.DateTimeField(null=True, blank=True)  # written by the database

    class Meta:
        db_table = "dispatch_pick"
        constraints = [
            UniqueConstraint(
                fields=["shipment_line", "qc_release", "location"],
                condition=_null("freed_at"),
                name="uq_dispatch_pick_place",
            ),
            CheckConstraint(condition=_set("created_by"), name="ck_dispatch_pick_creator_named"),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_dispatch_pick_qty_pos"),
            _row_version("dispatch_pick"),
        ]
        indexes = [
            models.Index(fields=["qc_release", "location"], name="ix_dpick_release_place"),
            *_ix("dpick", "shipment_line", "location"),
            *_audit_indexes("dpick"),
        ]

    def __str__(self) -> str:
        return f"{self.shipment_line_id}: {self.qty}"


# ------------------------------------------------------------------------------------------- proof
class DispatchDeliveryProof(AuditColumns):
    """What the customer signed or said (N9-9): a date, an optional file, an optional name. The name is stored
    masked; the full one stands only in the file (C9-11). A later answer supersedes the row, nothing changes
    it. With ``correction_reason`` the new row corrects the results, also downwards (N9-14, ``created_by`` =
    who corrects); the numbers of the lines until then stay in ``results_when_superseded`` of the old one."""

    id = _uuid()
    shipment = _fk("platform_core.DispatchShipment")
    received_on = models.DateField()
    document_revision = _fk("platform_core.DocumentRevision", null=True)
    receiver_name_masked = models.CharField(max_length=RECEIVER_MAX, null=True, blank=True)
    superseded_at = models.DateTimeField(null=True, blank=True)
    correction_reason = _reason()
    results_when_superseded = models.JSONField(null=True, blank=True)  # written by the database

    class Meta:
        db_table = "dispatch_delivery_proof"
        constraints = [
            UniqueConstraint(
                fields=["shipment"],
                condition=_null("superseded_at"),
                name="uq_dispatch_delivery_proof_valid",
            ),
            CheckConstraint(condition=_set("created_by"), name="ck_dispatch_delivery_proof_creator_named"),
            CheckConstraint(
                condition=_null("receiver_name_masked")
                | trimmed_nonempty("receiver_name_masked") & Q(receiver_name_masked__contains="*"),
                name="ck_dispatch_delivery_proof_receiver_masked",
            ),
            CheckConstraint(
                condition=_null("correction_reason") | _reason_text("correction_reason"),
                name="ck_dispatch_delivery_proof_correction_reason",
            ),
            _row_version("dispatch_delivery_proof"),
        ]
        indexes = [*_ix("dproof", "shipment", "document_revision"), *_audit_indexes("dproof")]

    def __str__(self) -> str:
        return f"{self.shipment_id}: {self.received_on}"


# ------------------------------------------------------------------------------------------- return
class DispatchReturnOrigin(models.TextChoices):
    """The five origins of the contract, the same words as PHASE_08."""

    REFUSED = "REFUSED", "Refused by the customer at the delivery"
    AFTER_ACCEPTANCE = "AFTER_ACCEPTANCE", "Sent back after the customer accepted it"
    DISPATCH_ENTRY_ERROR = "DISPATCH_ENTRY_ERROR", "A departure recorded by mistake"
    RECEIPT_ENTRY_ERROR = "RECEIPT_ENTRY_ERROR", "A receipt recorded by mistake (the whole receipt)"
    GRADE_ERROR = "GRADE_ERROR", "Received rightly, graded wrongly (all goods of the release in the store)"


class DispatchReturnState(models.TextChoices):
    AUTHORIZED = "AUTHORIZED", "Authorised, not counted yet"
    RECEIVED_IN_QUARANTINE = "RECEIVED_IN_QUARANTINE", "Counted into quarantine, waits for QC"
    REINSPECTED = "REINSPECTED", "Decided by QC, not posted yet"
    CLOSED = "CLOSED", "Posted, or nothing was found"
    CANCELLED = "CANCELLED", "Did not come (after acceptance), or was not refused (corrected result)"


_O, _S = DispatchReturnOrigin, DispatchReturnState
LINE_ORIGINS: Final = [_O.REFUSED.value, _O.AFTER_ACCEPTANCE.value, _O.DISPATCH_ENTRY_ERROR.value]
# refused goods only with a corrected delivery result (0907)
CANCEL_ORIGINS: Final = [_O.AFTER_ACCEPTANCE.value, _O.REFUSED.value]
COUNTED_STATES: Final = [_S.RECEIVED_IN_QUARANTINE.value, _S.REINSPECTED.value, _S.CLOSED.value]


class DispatchReturn(AuditColumns):
    """Goods that come back, or that are taken out of the good stock because an entry was wrong. ``qty`` is
    what is expected, ``counted_qty`` what was found (0 allowed); quantities of the serial change only with
    the count."""

    id = _uuid()
    return_no = models.CharField(max_length=DOC_NO_MAX)
    origin = models.CharField(max_length=20, choices=DispatchReturnOrigin.choices)
    serial = _fk("platform_core.Serial")
    shipment_line = _fk("platform_core.DispatchShipmentLine", null=True)
    receipt = _fk("platform_core.FgReceipt", null=True)
    graded_release = _fk("platform_core.QualityReleaseRecord", null=True)
    qty = models.IntegerField()
    reason = models.CharField(max_length=500)
    state = models.CharField(
        max_length=22, choices=DispatchReturnState.choices, db_default=DispatchReturnState.AUTHORIZED
    )
    authorized_by = _user_fk(null=False)
    authorized_at = models.DateTimeField(db_default=Now())
    counted_qty = models.IntegerField(null=True, blank=True)
    received_by = _user_fk()
    received_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = _reason()

    class Meta:
        db_table = "dispatch_return"
        constraints = [
            UniqueConstraint(fields=["return_no"], name="uq_dispatch_return_no"),
            # one receipt is sent back once (contract: RECEIPT_ALREADY_RETURNED)
            UniqueConstraint(
                fields=["receipt"], condition=_set("receipt"), name="uq_dispatch_return_receipt_once"
            ),
            CheckConstraint(condition=trimmed_nonempty("return_no"), name="ck_dispatch_return_no"),
            status_check("dispatch_return", "origin", DispatchReturnOrigin.values),
            status_check("dispatch_return", "state", DispatchReturnState.values),
            CheckConstraint(
                condition=Q(origin__in=LINE_ORIGINS)
                & _set("shipment_line")
                & _null("receipt", "graded_release")
                | Q(origin=_O.RECEIPT_ENTRY_ERROR)
                & _set("receipt")
                & _null("shipment_line", "graded_release")
                | Q(origin=_O.GRADE_ERROR) & _set("graded_release") & _null("shipment_line", "receipt"),
                name="ck_dispatch_return_origin_reference",
            ),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_dispatch_return_qty_pos"),
            CheckConstraint(condition=_reason_text("reason"), name="ck_dispatch_return_reason"),
            CheckConstraint(
                condition=_set("created_by") & Q(created_by=F("authorized_by")),
                name="ck_dispatch_return_authorized_by_creator",
            ),
            _set_exactly_when(
                "ck_dispatch_return_counted",
                Q(state__in=COUNTED_STATES),
                "counted_qty",
                "received_by",
                "received_at",
            ),
            CheckConstraint(
                condition=_null("counted_qty") | Q(counted_qty__gte=0) & Q(counted_qty__lte=F("qty")),
                name="ck_dispatch_return_counted_within_qty",
            ),
            # who takes goods of the store back does not count them (contract: the caller is not the counter)
            CheckConstraint(
                condition=_null("received_by")
                | Q(origin__in=LINE_ORIGINS)
                | ~Q(received_by=F("authorized_by")),
                name="ck_dispatch_return_counted_by_other",
            ),
            CheckConstraint(
                condition=~Q(state=_S.CANCELLED) | Q(origin__in=CANCEL_ORIGINS),
                name="ck_dispatch_return_cancel_origin",
            ),
            _set_exactly_when("ck_dispatch_return_cancelled", Q(state=_S.CANCELLED), "cancel_reason"),
            CheckConstraint(
                condition=_null("cancel_reason") | _reason_text("cancel_reason"),
                name="ck_dispatch_return_cancel_reason",
            ),
            _row_version("dispatch_return"),
        ]
        indexes = [
            models.Index(fields=["serial", "state"], name="ix_dret_serial_state"),
            models.Index(fields=["shipment_line", "origin"], name="ix_dret_line_origin"),
            *_ix("dret", "receipt", "graded_release", "authorized_by", "received_by"),
            *_audit_indexes("dret"),
        ]

    def __str__(self) -> str:
        return f"{self.return_no} [{self.origin}, {self.state}]"


class DispatchReturnDisposition(models.TextChoices):
    RELEASED = "RELEASED", "Good: into storage under the new QC release"
    REWORK = "REWORK", "Handed to rework"
    SCRAP = "SCRAP", "Handed to scrap"


class DispatchReturnOutcome(models.Model):
    """One part of QC's decision as the store posts it (append-only). The id of a RELEASED part of a wrong
    receipt is also the id of the receipt that Production books again (INV-09-13)."""

    id = _uuid()
    goods_return = return_fk()
    disposition = models.CharField(max_length=8, choices=DispatchReturnDisposition.choices)
    qty = models.IntegerField()
    new_qc_release = _fk("platform_core.QualityReleaseRecord", null=True)
    to_location = _fk("platform_core.FgLocation", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "dispatch_return_outcome"
        constraints = [
            status_check("dispatch_return_outcome", "disposition", DispatchReturnDisposition.values),
            CheckConstraint(condition=Q(qty__gt=0), name="ck_dispatch_return_outcome_qty_pos"),
            _set_exactly_when(
                "ck_dispatch_return_outcome_released",
                Q(disposition=DispatchReturnDisposition.RELEASED),
                "new_qc_release",
                "to_location",
            ),
        ]
        indexes = _ix("dretout", "goods_return", "new_qc_release", "to_location", "recorded_by")

    def __str__(self) -> str:
        return f"{self.goods_return_id}: {self.disposition} {self.qty}"


# ------------------------------------------------------------------------------------------- closeout
class CloseoutAction(models.TextChoices):
    CLOSE = "CLOSE", "The full quantity has left and no return is open"
    REOPEN = "REOPEN", "That is not so any more"


class CloseoutCause(models.TextChoices):
    DISPATCHED = "DISPATCHED", "Goods left"
    RETURN_OPENED = "RETURN_OPENED", "A return was authorised"
    RETURN_CANCELLED = "RETURN_CANCELLED", "A return was cancelled"
    RETURN_CLOSED = "RETURN_CLOSED", "A return was closed"
    GOODS_REFUSED = "GOODS_REFUSED", "The customer refused goods"
    GOODS_LOST = "GOODS_LOST", "Goods were lost"
    ORDER_QTY_CHANGED = "ORDER_QTY_CHANGED", "The ordered quantity changed"
    RESULT_CORRECTED = "RESULT_CORRECTED", "A result of the delivery was corrected"


_C = CloseoutCause
CLOSE_CAUSES: Final = [
    _C.DISPATCHED.value,
    _C.RETURN_CANCELLED.value,
    _C.RETURN_CLOSED.value,
    _C.ORDER_QTY_CHANGED.value,
    _C.RESULT_CORRECTED.value,
]
REOPEN_CAUSES: Final = [
    _C.RETURN_OPENED.value,
    _C.GOODS_REFUSED.value,
    _C.GOODS_LOST.value,
    _C.ORDER_QTY_CHANGED.value,
]


class DispatchSerialCloseout(models.Model):
    """History of the delivery commitment of a serial (INV-09-07, DEC-020), append-only. Nobody closes by
    hand: ``triggered_by`` is the person whose command made it true. The quantities are those of that
    moment."""

    id = _uuid()
    serial = _fk("platform_core.Serial")
    seq = models.IntegerField()
    action = models.CharField(max_length=6, choices=CloseoutAction.choices)
    cause = models.CharField(max_length=17, choices=CloseoutCause.choices)
    ordered_qty = models.IntegerField()
    in_transit_qty = models.IntegerField()
    delivered_qty = models.IntegerField()
    open_returns = models.IntegerField()
    triggered_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "dispatch_serial_closeout"
        constraints = [
            UniqueConstraint(fields=["serial", "seq"], name="uq_dispatch_serial_closeout_seq"),
            CheckConstraint(
                condition=Q(action=CloseoutAction.CLOSE, cause__in=CLOSE_CAUSES)
                | Q(action=CloseoutAction.REOPEN, cause__in=REOPEN_CAUSES),
                name="ck_dispatch_serial_closeout_cause",
            ),
        ]
        indexes = _ix("dclose", "triggered_by")

    def __str__(self) -> str:
        return f"{self.serial_id}#{self.seq} {self.action}"
