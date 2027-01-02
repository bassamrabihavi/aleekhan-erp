"""Production tables (PHASE_07 / 07.2): work orders,
batches with their frozen route, the quantity ledger and WIP balance, split / merge / returned goods, bundles
and labels, activities, quality submissions, rework, replacement, finished-goods receipts, handover between
lines, shifts, stops, stations, devices, offline events, the PHASE_07 part of maintenance and the material on
the floor.

Specification: docs/discovery/PHASE_07_DISCOVERY.md sections 6 - 8 and 15; physical choices:
docs/db/PHASE_07_ERD.md. The quantity rules are those of the pure engine (``production.book``); the guards of
the ``phase07_db_guards`` migration repeat them underneath.

* Nothing is seeded: no station, reason, device, instrument, line, quantity or limit.
* **Written only by triggers** (a session cannot write them): ``production_wip_balance``, the withdrawn and
  replaced units (``BatchRouteEdge``, ``BatchOperation.replaced_qty`` / ``replacement_qty``) and the progress
  of a rework order.
* The tables that link to the warehouse (material receipt, consumption, return request) stand at the end (part
  B). They point to its ledger and never write it; their quantities have no stock effect.
* Ids that belong to PHASE_08 / PHASE_09 have no table yet: plain UUID columns with a comment.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Final

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.production.book import (
    MOVES,
    REVERSIBLE,
    BatchKind,
    Bucket,
    Kind,
    Outcome,
    RequestState,
    ReworkState,
    Source,
    SourceKind,
)
from platform_core.production.offline import ActivityState, EventKind
from platform_core.production.route import Decision
from platform_core.production.status import BatchState, OrderState
from platform_core.schema_common import SHA256_PATTERN, min_length, trimmed_nonempty
from platform_core.warehouse.common import json_array, qty

NO_MAX: Final = 32  # every ``*_no`` (OpenAPI maxLength)
CODE_PATTERN: Final = r"^[A-Z][A-Z0-9_-]{1,39}$"  # station / reason code, refusal reason (OpenAPI)
UUID_08: Final = "PHASE_08 id; no table yet, so no foreign key"
UUID_09: Final = "PHASE_09 id; no table yet, so no foreign key"


# --------------------------------------------------------------------------------------------- helpers
def _choices(values: Iterable[StrEnum]) -> list[tuple[str, str]]:
    return [(v.value, v.value) for v in values]


def _state(values: type[StrEnum], *, default: str | None = None, size: int = 20) -> models.CharField:  # type: ignore[type-arg]
    if default is None:
        return models.CharField(max_length=size, choices=_choices(values))
    return models.CharField(max_length=size, choices=_choices(values), db_default=str(default))


def _pk() -> models.UUIDField:  # type: ignore[type-arg]
    return models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


def _ix(short: str, *fields: str) -> list[models.Index]:
    """One index per foreign key (index names have at most 30 characters)."""
    return [models.Index(fields=[f], name=f"ix_{short}_{f}"[:30]) for f in fields]


def _ck(name: str, condition: Q) -> CheckConstraint:
    return CheckConstraint(condition=condition, name=f"ck_{name}")


def _in(stem: str, field: str, values: type[StrEnum]) -> CheckConstraint:
    return status_check(stem, field, [v.value for v in values])


def _at_least(stem: str, field: str, least: int) -> CheckConstraint:
    return _ck(f"{stem}_{field}_{'pos' if least else 'nonneg'}", Q(**{f"{field}__gte": least}))


def _both(*fields: str) -> Q:
    """All given or all empty."""
    return Q(**{f"{f}__isnull": True for f in fields}) | Q(**{f"{f}__isnull": False for f in fields})


def _exactly_when(field: str, when: Q) -> Q:
    """``field`` is given exactly when ``when`` holds (``when`` must not be null)."""
    return (when & Q(**{f"{field}__isnull": False})) | (~when & Q(**{f"{field}__isnull": True}))


def _reason(field: str) -> Q:
    return Q(min_length(field, 3))


def _other(decider: str, maker: str) -> Q:
    """Maker != checker; open while nobody decided."""
    return Q(**{f"{decider}__isnull": True}) | ~Q(**{decider: F(maker)})


def _bucket(field: str, bucket: Bucket | None) -> Q:
    """Never null: a CHECK that is null would let the row through."""
    if bucket is None:
        return Q(**{f"{field}__isnull": True})
    return Q(**{f"{field}__isnull": False, field: bucket.value})


def _move(kinds: Sequence[Kind], pairs: Iterable[tuple[Bucket | None, Bucket | None]]) -> Q:
    out = Q()
    for frm, to in sorted(pairs, key=str):
        f, t = _bucket("from_bucket", frm), _bucket("to_bucket", to)
        out |= f & t
    return Q(kind__in=[k.value for k in kinds]) & out


# a disposition is reversed line by line inside the reversal of the whole disposition
DISPOSED: Final = (Kind.QC_RELEASE, Kind.QC_REWORK, Kind.QC_SCRAP, Kind.QC_HOLD)
SCRAPPING: Final = (Kind.SCRAP, Kind.REWORK_SCRAP, Kind.QC_SCRAP)


def _moves() -> Q:
    """``book.MOVES`` as a CHECK; a REVERSAL is the mirror image of an entry that can be reversed. A rework
    return into Quality is not reversible, so its mirror image is missing."""
    out = Q()
    for kind, pairs in MOVES.items():
        out |= _move([kind], pairs)
    back = {(to, frm) for k in (*REVERSIBLE, *DISPOSED) for frm, to in MOVES[k]}
    return out | _move([Kind.REVERSAL], back - {(Bucket.QC_UNDECIDED, Bucket.REWORK)})


class PassKind(StrEnum):
    FIRST = "FIRST"
    REWORK = "REWORK"


class BatchOperationState(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    SKIPPED = "SKIPPED"


# ------------------------------------------------------------------------------------------ work order
class WorkOrder(AuditColumns):
    """Production of one serial. Package, BOM and OPC are pinned at release and never change (P07-INV-13)."""

    id = _pk()
    order_no = models.CharField(max_length=NO_MAX)
    serial = _fk("platform_core.Serial")
    technical_package = _fk("platform_core.TechnicalPackage", null=True)
    bom_revision = _fk("platform_core.BomRevision", null=True)
    opc_revision = _fk("platform_core.OpcRevision", null=True)
    quantity = models.IntegerField()
    uom = _fk("platform_core.UnitOfMeasure")
    schedule_version = _fk("platform_core.ScheduleVersion", null=True)  # null: no plan (DEC-116)
    status = _state(OrderState, default=OrderState.DRAFT)
    note = models.CharField(max_length=500, blank=True, db_default="")
    released_by = _user_fk()
    released_at = models.DateTimeField(null=True, blank=True)
    hold_reason = models.CharField(max_length=500, blank=True, db_default="")
    closed_by = _user_fk()
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.CharField(max_length=500, blank=True, db_default="")  # of a short quantity
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_work_order"
        constraints = [
            UniqueConstraint(fields=["order_no"], name="uq_production_work_order_no"),
            # one live order per serial; a new package needs a new order
            UniqueConstraint(
                fields=["serial"],
                condition=~Q(status__in=["CLOSED", "CANCELLED"]),
                name="uq_production_work_order_one_live",
            ),
            UniqueConstraint(
                fields=["id", "serial", "opc_revision"], name="uq_production_work_order_pins"
            ),  # target of the composite FK of the batch
            _ck("production_work_order_no", trimmed_nonempty("order_no")),
            _at_least("production_work_order", "quantity", 1),
            _in("production_work_order", "status", OrderState),
            _ck(
                "production_work_order_released_pins",
                Q(status__in=["DRAFT", "CANCELLED"])
                | Q(
                    technical_package__isnull=False,
                    bom_revision__isnull=False,
                    opc_revision__isnull=False,
                    released_by__isnull=False,
                    released_at__isnull=False,
                ),
            ),
            _ck("production_work_order_released_pair", _both("released_by", "released_at")),
            _ck("production_work_order_draft_not_released", ~Q(status="DRAFT") | Q(released_at__isnull=True)),
            _ck("production_work_order_hold_reason", ~Q(status="ON_HOLD") | _reason("hold_reason")),
            _ck("production_work_order_closed_pair", _both("closed_by", "closed_at")),
            _ck("production_work_order_closed_named", ~Q(status="CLOSED") | Q(closed_at__isnull=False)),
            _ck("production_work_order_cancelled_pair", _both("cancelled_by", "cancelled_at")),
            _ck(
                "production_work_order_cancelled_named",
                _exactly_when("cancelled_at", Q(status="CANCELLED"))
                & (~Q(status="CANCELLED") | _reason("cancel_reason")),
            ),
            _ck("production_work_order_canceller_not_releaser", _other("cancelled_by", "released_by")),
            _row_version("production_work_order"),
        ]
        indexes = [
            *_ix(
                "pwo",
                "serial",
                "technical_package",
                "bom_revision",
                "opc_revision",
                "uom",
                "schedule_version",
                "released_by",
                "closed_by",
                "cancelled_by",
            ),
            models.Index(fields=["status"], name="ix_pwo_status"),
            *_audit_indexes("pwo"),
        ]

    def __str__(self) -> str:
        return self.order_no


class WorkOrderSeparatePair(models.Model):
    """A separation of pieces that the count uses and the releasing person confirms (REV-0951, ``separate``):

    * ``PARALLEL``: two parallel operations never work on the same physical piece;
    * ``PIECES``: one operation works on several pieces of one product, and each piece was made apart by the
      other operation.

    Both kinds are one pair of operations here; the kind follows from the pinned route. Part of the pinned
    route: written in the transaction that releases the order, by the person who releases it, never changed.
    Which pairs are needed is derived by the engine, not by the database.
    A pair has no direction, so it is stored once, the smaller id first."""

    id = _pk()
    work_order = _fk("platform_core.WorkOrder")
    first_operation = _fk("platform_core.OpcOperation")
    second_operation = _fk("platform_core.OpcOperation")
    confirmed_by = _user_fk(null=False)
    confirmed_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_work_order_separate_pair"
        constraints = [
            UniqueConstraint(
                fields=["work_order", "first_operation", "second_operation"],
                name="uq_production_work_order_separate_pair",
            ),
            _ck(
                "production_work_order_separate_pair_ordered",
                Q(first_operation__lt=F("second_operation")),
            ),
        ]
        indexes = _ix("pwosp", "first_operation", "second_operation", "confirmed_by")

    def __str__(self) -> str:
        return f"{self.first_operation_id} / {self.second_operation_id}"


class ProductionPosting(models.Model):
    """Header of one command on a work order, whatever it wrote: its id is the ``transaction_id`` of its rows.
    ``posting_key`` is unique for ever (P07-INV-05): the same key with another ``content_hash`` is another
    command and is refused by the service. A split of units nobody worked on writes no ledger entry, so the
    key cannot live in the ledger. Inserting it takes the lock of the work order (REV-0916)."""

    id = _pk()
    work_order = _fk("platform_core.WorkOrder")
    posting_key = models.CharField(max_length=128)
    command = models.CharField(max_length=64)
    content_hash = models.CharField(max_length=64)
    captured_offline = models.BooleanField(db_default=False)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())
    # database transaction that wrote it (trigger); later transactions cannot add rows to a posting
    xact_id = models.BigIntegerField(db_default=0, editable=False)

    class Meta:
        db_table = "production_posting"
        constraints = [
            UniqueConstraint(fields=["posting_key"], name="uq_production_posting_key"),
            _ck("production_posting_key", trimmed_nonempty("posting_key")),
            _ck("production_posting_command", Q(command__regex=r"^[A-Za-z][A-Za-z0-9_]{1,63}$")),
            _ck("production_posting_content_hash", Q(content_hash__regex=SHA256_PATTERN)),
        ]
        indexes = [
            models.Index(fields=["work_order", "recorded_at"], name="ix_ppost_order_time"),
            *_ix("ppost", "recorded_by"),
        ]

    def __str__(self) -> str:
        return f"{self.command} {self.id}"


# ---------------------------------------------------------------------------------------------- batches
class WorkBatch(AuditColumns):
    """``planned_qty`` changes only by a split or a merge (its links explain every unit). A MERGED batch is
    empty; its scrap, withdrawn and replaced units went to ``merged_into``."""

    id = _pk()
    batch_no = models.CharField(max_length=NO_MAX)
    batch_kind = _state(BatchKind)
    work_order = _fk("platform_core.WorkOrder")
    serial = _fk("platform_core.Serial")
    opc_revision = _fk("platform_core.OpcRevision")
    planned_qty = models.IntegerField()
    initial_qty = models.IntegerField(db_default=1, editable=False)  # planned_qty at creation (trigger)
    status = _state(BatchState, default=BatchState.PLANNED)
    route_frozen = models.BooleanField(db_default=False)  # false only while a transaction writes the route
    merged_into = _fk("platform_core.WorkBatch", null=True)
    source_kind = _state(SourceKind, default=SourceKind.ORDER)
    source_id = models.UUIDField(
        null=True,
        blank=True,
        db_comment="CUSTOMER_RETURN: return id; STORE_BLOCKED: blocked-goods disposition id;"
        " RECEIPT_REVERSED: disposition id of the quarantined goods. " + UUID_08,
    )
    returned_qty = models.IntegerField(null=True, blank=True)
    source_work_batch = _fk("platform_core.WorkBatch", null=True)
    source_receipt_id = models.UUIDField(
        null=True,
        blank=True,
        db_comment="RECEIPT_REVERSED: the reversed receipt, receipt_id in production_fg_receipt"
        " (composite foreign key with the source batch).",
    )
    opening_key = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        db_table = "production_work_batch"
        constraints = [
            UniqueConstraint(fields=["batch_no"], name="uq_production_work_batch_no"),
            UniqueConstraint(fields=["opening_key"], name="uq_production_work_batch_opening_key"),
            # targets of composite FKs
            UniqueConstraint(fields=["id", "work_order"], name="uq_production_work_batch_order"),
            UniqueConstraint(fields=["id", "source_kind"], name="uq_production_work_batch_source_kind"),
            UniqueConstraint(
                fields=["id", "source_kind", "source_id"], name="uq_production_work_batch_source"
            ),
            _ck("production_work_batch_no", trimmed_nonempty("batch_no")),
            _in("production_work_batch", "batch_kind", BatchKind),
            _in("production_work_batch", "status", BatchState),
            _in("production_work_batch", "source_kind", SourceKind),
            _at_least("production_work_batch", "planned_qty", 0),
            _at_least("production_work_batch", "initial_qty", 1),
            _ck(
                "production_work_batch_source",
                Q(
                    batch_kind="STANDARD",
                    source_kind="ORDER",
                    source_id__isnull=True,
                    returned_qty__isnull=True,
                    source_work_batch__isnull=True,
                    opening_key__isnull=True,
                )
                | (
                    Q(
                        batch_kind="RETURNED_GOODS",
                        source_id__isnull=False,
                        returned_qty__isnull=False,
                        returned_qty__gte=F("initial_qty"),
                        source_work_batch__isnull=False,
                        opening_key__isnull=False,
                    )
                    & ~Q(source_kind="ORDER")
                ),
            ),
            _ck(
                "production_work_batch_source_receipt",
                _exactly_when("source_receipt_id", Q(source_kind="RECEIPT_REVERSED")),
            ),
            _ck("production_work_batch_not_own_source", ~Q(source_work_batch=F("id"))),
            _ck("production_work_batch_not_into_itself", ~Q(merged_into=F("id"))),
            _ck("production_work_batch_merged_into", _exactly_when("merged_into", Q(status="MERGED"))),
            _ck("production_work_batch_merged_empty", ~Q(status="MERGED") | Q(planned_qty=0)),
            _ck("production_work_batch_not_empty", Q(status="MERGED") | Q(planned_qty__gte=1)),
            _ck(
                "production_work_batch_returned_never_merged",
                Q(batch_kind="STANDARD") | ~Q(status__in=["MERGED", "CANCELLED"]),
            ),
            _row_version("production_work_batch"),
        ]
        indexes = [
            models.Index(fields=["work_order", "status"], name="ix_pwb_order_status"),
            models.Index(fields=["source_kind", "source_id"], name="ix_pwb_source"),
            *_ix("pwb", "serial", "opc_revision", "merged_into", "source_work_batch", "source_receipt_id"),
            *_audit_indexes("pwb"),
        ]

    def __str__(self) -> str:
        return self.batch_no


class BatchOperation(AuditColumns):
    """One operation of the pinned OPC in one batch: the frozen copy of its multiplier, gate flags and place
    in a section (discovery 7.2.1). ``is_counted`` is false for SETUP, which has time but no pieces."""

    id = _pk()
    work_batch = _fk("platform_core.WorkBatch")
    opc_operation = _fk("platform_core.OpcOperation")
    route_position = models.IntegerField()  # topological: a predecessor has the smaller number
    units_per_output = models.IntegerField(db_default=1)
    uom = _fk("platform_core.UnitOfMeasure")
    is_counted = models.BooleanField(db_default=True)
    is_quality_gate = models.BooleanField(db_default=False)
    is_final_gate = models.BooleanField(db_default=False)
    section_fork = _fk("platform_core.BatchOperation", null=True)  # a section is named by its fork
    section_branch = models.SmallIntegerField(null=True, blank=True)
    line = _fk("platform_core.LineInstance", null=True)
    station = _fk("platform_core.ProductionStation", null=True)
    route_decision = models.CharField(max_length=8, choices=_choices(Decision), null=True, blank=True)
    route_decision_reason = models.CharField(max_length=500, blank=True, db_default="")
    state = _state(BatchOperationState, default=BatchOperationState.OPEN)
    replaced_qty = models.IntegerField(db_default=0, editable=False)  # K: replaced units of its own scrap
    replacement_qty = models.IntegerField(db_default=0, editable=False)  # allowance, discovery 7.3

    class Meta:
        db_table = "production_batch_operation"
        constraints = [
            UniqueConstraint(
                fields=["work_batch", "opc_operation"], name="uq_production_batch_operation_operation"
            ),
            UniqueConstraint(
                fields=["work_batch", "route_position"], name="uq_production_batch_operation_position"
            ),
            UniqueConstraint(
                fields=["work_batch"],
                condition=Q(is_final_gate=True),
                name="uq_production_batch_operation_one_final_gate",
            ),
            # targets of composite FKs
            UniqueConstraint(fields=["id", "work_batch"], name="uq_production_batch_operation_batch"),
            UniqueConstraint(fields=["id", "uom"], name="uq_production_batch_operation_uom"),
            UniqueConstraint(
                fields=["id", "work_batch", "is_final_gate"], name="uq_production_batch_operation_gate"
            ),
            _at_least("production_batch_operation", "route_position", 0),
            _at_least("production_batch_operation", "units_per_output", 1),
            _at_least("production_batch_operation", "replaced_qty", 0),
            _at_least("production_batch_operation", "replacement_qty", 0),
            _in("production_batch_operation", "state", BatchOperationState),
            _ck(
                "production_batch_operation_final_gate",
                Q(is_final_gate=False)
                | (Q(is_quality_gate=True, units_per_output=1, is_counted=True) & ~Q(state="SKIPPED")),
            ),
            _ck("production_batch_operation_gate_counted", Q(is_quality_gate=False) | Q(is_counted=True)),
            _ck("production_batch_operation_section_pair", _both("section_fork", "section_branch")),
            _ck(
                "production_batch_operation_section_station",
                Q(section_fork__isnull=True)
                | (
                    Q(is_quality_gate=False, is_counted=True, section_branch__gte=0)
                    & ~Q(state="SKIPPED")
                    & ~Q(section_fork=F("id"))
                ),
            ),
            _ck(
                "production_batch_operation_decision",
                Q(route_decision__isnull=True)
                | (Q(route_decision="EXECUTE") & ~Q(state="SKIPPED"))
                | Q(route_decision="SKIP", state="SKIPPED"),
            ),
            _row_version("production_batch_operation"),
        ]
        indexes = [
            *_ix("pbo", "opc_operation", "uom", "section_fork", "station"),
            models.Index(fields=["line", "state"], name="ix_pbo_line_state"),
            *_audit_indexes("pbo"),
        ]

    def __str__(self) -> str:
        return f"{self.work_batch_id}/{self.route_position}"


class BatchRouteEdge(models.Model):
    """One direct step of the route: units that leave ``predecessor`` go into ``successor``. It carries the
    units that stood on it when a parallel operation lost them (``withdrawn_qty``) and how many of those were
    replaced (Kw). Not history: a route decision before the first unit rewrites the unused steps."""

    id = _pk()
    work_batch = _fk("platform_core.WorkBatch")
    predecessor = _fk("platform_core.BatchOperation")
    successor = _fk("platform_core.BatchOperation")
    section_fork = _fk("platform_core.BatchOperation", null=True)
    section_branch = models.SmallIntegerField(null=True, blank=True)
    withdrawn_qty = models.IntegerField(db_default=0, editable=False)
    replaced_withdrawn_qty = models.IntegerField(db_default=0, editable=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_batch_route_edge"
        constraints = [
            UniqueConstraint(fields=["predecessor", "successor"], name="uq_production_batch_route_edge"),
            UniqueConstraint(fields=["id", "section_branch"], name="uq_production_batch_route_edge_branch"),
            _ck("production_batch_route_edge_not_self", ~Q(predecessor=F("successor"))),
            _ck("production_batch_route_edge_section_pair", _both("section_fork", "section_branch")),
            _ck(
                "production_batch_route_edge_withdrawn",
                Q(replaced_withdrawn_qty__gte=0, withdrawn_qty__gte=F("replaced_withdrawn_qty")),
            ),
            _ck(
                "production_batch_route_edge_withdrawn_in_section",
                Q(withdrawn_qty=0) | Q(section_fork__isnull=False),
            ),
        ]
        indexes = _ix("pbe", "work_batch", "successor", "section_fork")

    def __str__(self) -> str:
        return f"{self.predecessor_id} > {self.successor_id}"


class LinkKind(StrEnum):
    SPLIT = "SPLIT"
    MERGE = "MERGE"
    RETURNED_GOODS = "RETURNED_GOODS"


class BatchLink(models.Model):
    """Genealogy: ``qty`` output units went from source to target (append-only)."""

    id = _pk()
    kind = _state(LinkKind)
    work_order = _fk("platform_core.WorkOrder")
    source_batch = _fk("platform_core.WorkBatch")
    target_batch = _fk("platform_core.WorkBatch")
    qty = models.IntegerField()
    transaction = _fk("platform_core.ProductionPosting")
    line_split_request = _fk("platform_core.LineSplitRequest", null=True)
    reason = models.CharField(max_length=500, blank=True, db_default="")
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_batch_link"
        constraints = [
            UniqueConstraint(
                fields=["transaction", "source_batch", "target_batch"], name="uq_production_batch_link"
            ),
            UniqueConstraint(  # one command splits one batch once
                fields=["transaction"], condition=Q(kind="SPLIT"), name="uq_production_batch_link_one_split"
            ),
            UniqueConstraint(  # a batch is created by one split or one return
                fields=["target_batch"],
                condition=~Q(kind="MERGE"),
                name="uq_production_batch_link_one_origin",
            ),
            UniqueConstraint(  # and merged away once
                fields=["source_batch"], condition=Q(kind="MERGE"), name="uq_production_batch_link_one_merge"
            ),
            _in("production_batch_link", "kind", LinkKind),
            _at_least("production_batch_link", "qty", 1),
            _ck("production_batch_link_two_batches", ~Q(source_batch=F("target_batch"))),
            _ck("production_batch_link_line_split", Q(line_split_request__isnull=True) | Q(kind="SPLIT")),
        ]
        indexes = _ix("pbl", "work_order", "source_batch", "target_batch", "line_split_request")

    def __str__(self) -> str:
        return f"{self.kind} {self.source_batch_id} > {self.target_batch_id}"


# --------------------------------------------------------------------------------------- quantity ledger
class QuantityLedgerEntry(models.Model):
    """Append-only. An entry brings whole units into an operation or moves them between its buckets; the kinds
    and moves are ``book.MOVES``. ``entry_no`` is the running number inside the batch (trigger)."""

    id = _pk()
    transaction = _fk("platform_core.ProductionPosting")
    work_batch = _fk("platform_core.WorkBatch")
    batch_operation = _fk("platform_core.BatchOperation")
    entry_no = models.BigIntegerField(db_default=0, editable=False)
    kind = _state(Kind)
    pass_kind = _state(PassKind, size=8)
    qty = models.IntegerField()
    uom = _fk("platform_core.UnitOfMeasure")
    from_bucket = models.CharField(max_length=16, choices=_choices(Bucket), null=True, blank=True)
    to_bucket = models.CharField(max_length=16, choices=_choices(Bucket), null=True, blank=True)
    activity = _fk("platform_core.ProductionActivity", null=True)
    bundle = _fk("platform_core.Bundle", null=True)
    rework_order = _fk("platform_core.ReworkOrder", null=True)
    qc_submission = _fk("platform_core.QcSubmission", null=True)
    reason_code = _fk("platform_core.ProductionReasonCode", null=True)
    defect_code = models.CharField(max_length=40, null=True, blank=True)  # master data of PHASE_08
    note = models.CharField(max_length=500, blank=True, db_default="")
    reverses_entry = _fk("platform_core.QuantityLedgerEntry", null=True)
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(db_default=Now())
    outside_shift = models.BooleanField(db_default=False)
    captured_offline = models.BooleanField(db_default=False)
    recorded_by = _user_fk(null=False)

    class Meta:
        db_table = "production_quantity_ledger"
        constraints = [
            UniqueConstraint(fields=["work_batch", "entry_no"], name="uq_production_quantity_ledger_no"),
            UniqueConstraint(fields=["reverses_entry"], name="uq_production_quantity_ledger_reverses_once"),
            UniqueConstraint(  # a rework order is opened by one entry
                fields=["rework_order"],
                condition=Q(kind__in=["REWORK_OPEN", "QC_REWORK", "RETURN_IN"]),
                name="uq_production_quantity_ledger_rework_opened_once",
            ),
            UniqueConstraint(
                fields=["work_batch"],
                condition=Q(kind="RETURN_IN"),
                name="uq_production_quantity_ledger_returned_once",
            ),
            UniqueConstraint(  # and a submission by one entry
                fields=["qc_submission"],
                condition=Q(kind__in=["QC_SUBMIT", "REWORK_RETURN"]),
                name="uq_production_quantity_ledger_submitted_once",
            ),
            UniqueConstraint(  # target of a composite FK
                fields=["id", "qc_submission"], name="uq_production_quantity_ledger_submission"
            ),
            _in("production_quantity_ledger", "kind", Kind),
            _in("production_quantity_ledger", "pass_kind", PassKind),
            _at_least("production_quantity_ledger", "qty", 1),
            _at_least("production_quantity_ledger", "entry_no", 1),
            _ck("production_quantity_ledger_move", _moves()),
            _ck(
                "production_quantity_ledger_reversal",
                _exactly_when("reverses_entry", Q(kind="REVERSAL")),
            ),
            _ck("production_quantity_ledger_not_own_reversal", ~Q(reverses_entry=F("id"))),
            _ck(
                "production_quantity_ledger_rework",
                Q(kind="REVERSAL")
                | Q(
                    kind__in=["REWORK_OPEN", "REWORK_RETURN", "REWORK_SCRAP", "QC_REWORK"],
                    rework_order__isnull=False,
                )
                | Q(kind="RETURN_IN", to_bucket="REWORK", rework_order__isnull=False)
                | Q(kind="RETURN_IN", to_bucket="SCRAP", rework_order__isnull=True)
                | (
                    ~Q(kind__in=["REWORK_OPEN", "REWORK_RETURN", "REWORK_SCRAP", "QC_REWORK", "RETURN_IN"])
                    & Q(rework_order__isnull=True)
                ),
            ),
            _ck(
                "production_quantity_ledger_submission",
                Q(kind="REVERSAL")
                | Q(
                    kind__in=["QC_SUBMIT", "QC_RELEASE", "QC_REWORK", "QC_SCRAP", "QC_HOLD"],
                    qc_submission__isnull=False,
                )
                | Q(kind="REWORK_RETURN", to_bucket="QC_UNDECIDED", qc_submission__isnull=False)
                | Q(kind="REWORK_RETURN", to_bucket="GOOD", qc_submission__isnull=True)
                | (
                    ~Q(
                        kind__in=[
                            "QC_SUBMIT",
                            "QC_RELEASE",
                            "QC_REWORK",
                            "QC_SCRAP",
                            "QC_HOLD",
                            "REWORK_RETURN",
                        ]
                    )
                    & Q(qc_submission__isnull=True)
                ),
            ),
            _ck(
                "production_quantity_ledger_pass",
                ~Q(kind__in=["OUTPUT", "REWORK_RETURN", "REWORK_SCRAP"])
                | Q(kind="OUTPUT", pass_kind="FIRST")
                | Q(kind__in=["REWORK_RETURN", "REWORK_SCRAP"], pass_kind="REWORK"),
            ),
            _ck(
                "production_quantity_ledger_reason",
                ~Q(kind__in=["SCRAP", "REWORK_OPEN"]) | Q(reason_code__isnull=False),
            ),
            _ck(
                "production_quantity_ledger_defect_code",
                Q(defect_code__isnull=True) | trimmed_nonempty("defect_code"),
            ),
        ]
        indexes = [
            models.Index(fields=["batch_operation", "recorded_at"], name="ix_pql_operation_time"),
            *_ix(
                "pql",
                "transaction",
                "uom",
                "activity",
                "bundle",
                "rework_order",
                "qc_submission",
                "reason_code",
                "recorded_by",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.qty}"


class LedgerWithdrawal(models.Model):
    """Where the units of a scrap entry stood on one parallel branch (discovery 7.2.1): one row per other
    branch of the section, append-only. The reversal of the entry gives the units back."""

    id = _pk()
    ledger_entry = _fk("platform_core.QuantityLedgerEntry")
    route_edge = _fk("platform_core.BatchRouteEdge")
    section_branch = models.SmallIntegerField()

    class Meta:
        db_table = "production_quantity_ledger_withdrawal"
        constraints = [
            UniqueConstraint(
                fields=["ledger_entry", "section_branch"], name="uq_production_quantity_ledger_withdrawal"
            ),
        ]
        indexes = _ix("pqw", "route_edge")

    def __str__(self) -> str:
        return f"{self.ledger_entry_id} @ {self.route_edge_id}"


class WipBalance(models.Model):
    """Exact sum of the ledger per operation and bucket. Written only by the ledger trigger."""

    id = _pk()
    batch_operation = _fk("platform_core.BatchOperation")
    bucket = _state(Bucket, size=16)
    qty = models.IntegerField()
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "production_wip_balance"
        constraints = [
            UniqueConstraint(fields=["batch_operation", "bucket"], name="uq_production_wip_balance_bucket"),
            _in("production_wip_balance", "bucket", Bucket),
            _at_least("production_wip_balance", "qty", 0),
            _row_version("production_wip_balance"),
        ]

    def __str__(self) -> str:
        return f"{self.batch_operation_id} {self.bucket} {self.qty}"


# ------------------------------------------------------------------------------------------- line split
class LineSplitState(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


def _decision(stem: str, undecided: list[str], decided: list[str]) -> list[CheckConstraint]:
    """Decider and time exactly for a decided row, never the requester; a refusal has a reason."""
    return [
        _ck(
            f"{stem}_decided",
            Q(status__in=undecided, decided_by__isnull=True, decided_at__isnull=True)
            | Q(status__in=decided, decided_by__isnull=False, decided_at__isnull=False),
        ),
        _ck(f"{stem}_decided_by_other", _other("decided_by", "requested_by")),
        _ck(f"{stem}_rejected_reason", ~Q(status="REJECTED") | _reason("decision_reason")),
    ]


class LineSplitRequest(AuditColumns):
    """DEC-114 (a), APPROVED: another person approves (planning manager, MFA). Without an APPROVED one no
    operation of an order runs on two lines (P07-INV-07). The shares are planned quantities per line, together
    not above the order; replaced scrap is not counted against them."""

    id = _pk()
    work_order = _fk("platform_core.WorkOrder")
    source_batch = _fk("platform_core.WorkBatch", null=True)
    reason = models.CharField(max_length=500)
    status = _state(LineSplitState, default=LineSplitState.REQUESTED)
    requested_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_line_split_request"
        constraints = [
            _in("production_line_split_request", "status", LineSplitState),
            _ck("production_line_split_request_reason", _reason("reason")),
            *_decision("production_line_split_request", ["REQUESTED", "WITHDRAWN"], ["APPROVED", "REJECTED"]),
            _row_version("production_line_split_request"),
        ]
        indexes = [
            models.Index(fields=["work_order", "status"], name="ix_pls_order_status"),
            *_ix("pls", "source_batch", "requested_by", "decided_by"),
            *_audit_indexes("pls"),
        ]

    def __str__(self) -> str:
        return f"{self.id} [{self.status}]"


class LineSplitShare(models.Model):
    id = _pk()
    line_split_request = _fk("platform_core.LineSplitRequest")
    line = _fk("platform_core.LineInstance")
    qty = models.IntegerField()

    class Meta:
        db_table = "production_line_split_request_share"
        constraints = [
            UniqueConstraint(
                fields=["line_split_request", "line"], name="uq_production_line_split_request_share"
            ),
            _at_least("production_line_split_request_share", "qty", 1),
        ]
        indexes = _ix("plss", "line")

    def __str__(self) -> str:
        return f"{self.line_id} {self.qty}"


class LineSplitOperation(models.Model):
    id = _pk()
    line_split_request = _fk("platform_core.LineSplitRequest")
    opc_operation = _fk("platform_core.OpcOperation")

    class Meta:
        db_table = "production_line_split_request_operation"
        constraints = [
            UniqueConstraint(
                fields=["line_split_request", "opc_operation"],
                name="uq_production_line_split_request_operation",
            ),
        ]
        indexes = _ix("plso", "opc_operation")

    def __str__(self) -> str:
        return str(self.opc_operation_id)


# ------------------------------------------------------------------------------------------- bundles
class BundleState(StrEnum):
    ACTIVE = "ACTIVE"
    VOID = "VOID"


class Bundle(AuditColumns):
    """Units that move together. It holds no quantity of its own: the ledger does."""

    id = _pk()
    bundle_no = models.CharField(max_length=NO_MAX)
    work_batch = _fk("platform_core.WorkBatch")
    qty = models.IntegerField()
    status = _state(BundleState, default=BundleState.ACTIVE)
    void_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_bundle"
        constraints = [
            UniqueConstraint(fields=["bundle_no"], name="uq_production_bundle_no"),
            UniqueConstraint(fields=["id", "work_batch"], name="uq_production_bundle_batch"),
            _ck("production_bundle_no", trimmed_nonempty("bundle_no")),
            _at_least("production_bundle", "qty", 1),
            _in("production_bundle", "status", BundleState),
            _ck("production_bundle_void_reason", ~Q(status="VOID") | _reason("void_reason")),
            _row_version("production_bundle"),
        ]
        indexes = [*_ix("pbd", "work_batch"), *_audit_indexes("pbd")]

    def __str__(self) -> str:
        return self.bundle_no


class BundleLabel(models.Model):
    """The printed code is random and only its hash is stored. Printing again voids the earlier label."""

    id = _pk()
    bundle = _fk("platform_core.Bundle")
    revision = models.IntegerField()
    label_no = models.CharField(max_length=16)
    label_code_hash = models.CharField(max_length=64)
    issued_by = _user_fk(null=False)
    issued_at = models.DateTimeField(db_default=Now())
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_bundle_label"
        constraints = [
            UniqueConstraint(fields=["bundle", "revision"], name="uq_production_bundle_label_revision"),
            UniqueConstraint(
                fields=["bundle"],
                condition=Q(voided_at__isnull=True),
                name="uq_production_bundle_label_valid",
            ),
            UniqueConstraint(fields=["label_no"], name="uq_production_bundle_label_no"),
            UniqueConstraint(fields=["label_code_hash"], name="uq_production_bundle_label_hash"),
            _ck("production_bundle_label_no", trimmed_nonempty("label_no")),
            _ck("production_bundle_label_hash", Q(label_code_hash__regex=SHA256_PATTERN)),
            _at_least("production_bundle_label", "revision", 1),
            _ck(
                "production_bundle_label_voided_after",
                Q(voided_at__isnull=True) | Q(voided_at__gte=F("issued_at")),
            ),
        ]
        indexes = _ix("pbdl", "issued_by")

    def __str__(self) -> str:
        return self.label_no


# ----------------------------------------------------------------------------------------- activities
class ProductionActivity(AuditColumns):
    """Work of one or more people on one batch operation. The person-time stands in the participants; the
    minutes of a stopped machine only in ``maintenance_downtime`` (P07-INV-12)."""

    id = _pk()
    batch_operation = _fk("platform_core.BatchOperation")
    pass_kind = _state(PassKind, size=8)
    rework_order = _fk("platform_core.ReworkOrder", null=True)
    station = _fk("platform_core.ProductionStation", null=True)
    machine = _fk("platform_core.Machine", null=True)
    state = _state(ActivityState, default=ActivityState.RUNNING)
    started_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    pause_reason_code = _fk("platform_core.ProductionReasonCode", null=True)  # of the last pause
    pause_note = models.CharField(max_length=500, blank=True, db_default="")
    overlap_flag = models.BooleanField(db_default=False)
    warnings = models.JSONField(default=list, db_default=[])

    class Meta:
        db_table = "production_activity"
        constraints = [
            UniqueConstraint(fields=["id", "batch_operation"], name="uq_production_activity_operation"),
            _in("production_activity", "pass_kind", PassKind),
            _in("production_activity", "state", ActivityState),
            _ck("production_activity_rework", _exactly_when("rework_order", Q(pass_kind="REWORK"))),
            _ck("production_activity_closed", _exactly_when("closed_at", Q(state="CLOSED"))),
            _ck(
                "production_activity_interval", Q(closed_at__isnull=True) | Q(closed_at__gte=F("started_at"))
            ),
            _ck("production_activity_warnings", json_array("warnings")),
            _row_version("production_activity"),
        ]
        indexes = [
            models.Index(fields=["batch_operation", "state"], name="ix_pact_operation_state"),
            *_ix("pact", "rework_order", "station", "machine", "pause_reason_code"),
            *_audit_indexes("pact"),
        ]

    def __str__(self) -> str:
        return f"{self.id} [{self.state}]"


class ActivityParticipant(AuditColumns):
    """One stretch of time of one person; a pause ends it, resuming opens a new one."""

    id = _pk()
    activity = _fk("platform_core.ProductionActivity")
    member = _fk("platform_core.WorkforceMember")
    from_at = models.DateTimeField()
    to_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_activity_participant"
        constraints = [
            UniqueConstraint(
                fields=["activity", "member"],
                condition=Q(to_at__isnull=True),
                name="uq_production_activity_participant_open",
            ),
            _ck(
                "production_activity_participant_interval", Q(to_at__isnull=True) | Q(to_at__gt=F("from_at"))
            ),
            _row_version("production_activity_participant"),
        ]
        indexes = [
            models.Index(fields=["member", "from_at"], name="ix_pactp_member_from"),
            *_ix("pactp", "activity"),
            *_audit_indexes("pactp"),
        ]

    def __str__(self) -> str:
        return f"{self.member_id} {self.from_at}"


# -------------------------------------------------------------------------------------------- quality
class QcSubmission(models.Model):
    """What Production handed to Quality at one gate; append-only. The undecided rest is derived
    (P07-INV-09). ``source_kind`` / ``source_id`` repeat the batch for PHASE_08. The ledger entry that opened
    it names it (one per submission), so no column points back."""

    id = _pk()
    work_batch = _fk("platform_core.WorkBatch")
    batch_operation = _fk("platform_core.BatchOperation")
    is_final_gate = models.BooleanField()
    submission_no = models.IntegerField()
    submitted_qty = models.IntegerField()
    uom = _fk("platform_core.UnitOfMeasure")
    origin = _state(PassKind, size=8)
    parent_submission = _fk("platform_core.QcSubmission", null=True)
    source_kind = _state(SourceKind, default=SourceKind.ORDER)
    source_id = models.UUIDField(null=True, blank=True, db_comment="Copy of the batch. " + UUID_08)
    transaction = _fk("platform_core.ProductionPosting")
    submitted_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_qc_submission"
        constraints = [
            UniqueConstraint(
                fields=["batch_operation", "submission_no"], name="uq_production_qc_submission_no"
            ),
            # targets of composite FKs
            UniqueConstraint(fields=["id", "batch_operation"], name="uq_production_qc_submission_operation"),
            UniqueConstraint(fields=["id", "work_batch"], name="uq_production_qc_submission_batch"),
            _at_least("production_qc_submission", "submission_no", 1),
            _at_least("production_qc_submission", "submitted_qty", 1),
            _in("production_qc_submission", "origin", PassKind),
            _ck(
                "production_qc_submission_parent",
                Q(origin="FIRST", parent_submission__isnull=True, source_kind="ORDER")
                | Q(origin="REWORK", parent_submission__isnull=False)
                # units that came back were never submitted from this batch before
                | (Q(origin="REWORK", parent_submission__isnull=True) & ~Q(source_kind="ORDER")),
            ),
            _ck("production_qc_submission_not_own_parent", ~Q(parent_submission=F("id"))),
            _ck("production_qc_submission_source", _exactly_when("source_id", ~Q(source_kind="ORDER"))),
        ]
        indexes = _ix("pqs", "work_batch", "uom", "parent_submission", "transaction")

    def __str__(self) -> str:
        return f"{self.batch_operation_id} #{self.submission_no}"


class QcDispositionEntry(models.Model):
    """One line of a decision of Quality, with the ledger entry it made (append-only)."""

    id = _pk()
    qc_submission = _fk("platform_core.QcSubmission")
    disposition_id = models.UUIDField(db_comment=UUID_08)
    line_no = models.IntegerField()
    outcome = _state(Outcome, size=8)
    source = _state(Source, size=16)
    qty = models.IntegerField()
    defect_code = models.CharField(max_length=40, null=True, blank=True)
    ledger_entry = _fk("platform_core.QuantityLedgerEntry")

    class Meta:
        db_table = "production_qc_disposition_entry"
        constraints = [
            UniqueConstraint(
                fields=["disposition_id", "line_no"], name="uq_production_qc_disposition_entry_line"
            ),
            UniqueConstraint(fields=["ledger_entry"], name="uq_production_qc_disposition_entry_ledger"),
            _at_least("production_qc_disposition_entry", "line_no", 1),
            _at_least("production_qc_disposition_entry", "qty", 1),
            _in("production_qc_disposition_entry", "outcome", Outcome),
            _in("production_qc_disposition_entry", "source", Source),
            _ck("production_qc_disposition_entry_hold", ~Q(outcome="HOLD", source="HELD")),
        ]
        indexes = _ix("pqd", "qc_submission")

    def __str__(self) -> str:
        return f"{self.disposition_id} {self.line_no}"


class QcDispositionReversal(models.Model):
    """A whole disposition is taken back once (P07-INV-18)."""

    id = _pk()
    reversal_id = models.UUIDField(db_comment=UUID_08)
    disposition_id = models.UUIDField(db_comment=UUID_08)
    qc_submission = _fk("platform_core.QcSubmission")
    reason = models.CharField(max_length=500)
    transaction = _fk("platform_core.ProductionPosting")

    class Meta:
        db_table = "production_qc_disposition_reversal"
        constraints = [
            UniqueConstraint(fields=["reversal_id"], name="uq_production_qc_disposition_reversal_id"),
            UniqueConstraint(fields=["disposition_id"], name="uq_production_qc_disposition_reversed_once"),
            _ck("production_qc_disposition_reversal_reason", _reason("reason")),
        ]
        indexes = _ix("pqr", "qc_submission", "transaction")

    def __str__(self) -> str:
        return str(self.reversal_id)


# --------------------------------------------------------------------------------- rework, replacement
class ReworkOrigin(StrEnum):
    STATION = "STATION"
    QUALITY = "QUALITY"
    RETURNED_GOODS = "RETURNED_GOODS"


class ReworkOrder(AuditColumns):
    """``returned_qty``, ``scrapped_qty``, ``work_started`` and ``state`` follow the ledger and the activities
    (triggers); a session cannot write them."""

    id = _pk()
    batch_operation = _fk("platform_core.BatchOperation")
    origin = _state(ReworkOrigin)
    qc_submission = _fk("platform_core.QcSubmission", null=True)
    disposition_id = models.UUIDField(null=True, blank=True, db_comment=UUID_08)
    qty = models.IntegerField()
    returned_qty = models.IntegerField(db_default=0, editable=False)
    scrapped_qty = models.IntegerField(db_default=0, editable=False)
    work_started = models.BooleanField(db_default=False, editable=False)
    state = _state(ReworkState, default=ReworkState.OPEN)

    class Meta:
        db_table = "production_rework_order"
        constraints = [
            UniqueConstraint(fields=["id", "batch_operation"], name="uq_production_rework_order_operation"),
            _at_least("production_rework_order", "qty", 1),
            _at_least("production_rework_order", "returned_qty", 0),
            _at_least("production_rework_order", "scrapped_qty", 0),
            _ck("production_rework_order_open", Q(qty__gte=F("returned_qty") + F("scrapped_qty"))),
            _in("production_rework_order", "origin", ReworkOrigin),
            _in("production_rework_order", "state", ReworkState),
            _ck(
                "production_rework_order_quality",
                Q(origin="QUALITY", qc_submission__isnull=False, disposition_id__isnull=False)
                | (~Q(origin="QUALITY") & Q(qc_submission__isnull=True, disposition_id__isnull=True)),
            ),
            _ck(
                "production_rework_order_done",
                Q(state="DONE", qty=F("returned_qty") + F("scrapped_qty"))
                | (~Q(state="DONE") & Q(qty__gt=F("returned_qty") + F("scrapped_qty"))),
            ),
            _ck(
                "production_rework_order_untouched",
                ~Q(state__in=["OPEN", "CANCELLED"]) | Q(returned_qty=0, scrapped_qty=0, work_started=False),
            ),
            _row_version("production_rework_order"),
        ]
        indexes = [
            models.Index(fields=["batch_operation", "state"], name="ix_prw_operation_state"),
            *_ix("prw", "qc_submission", "disposition_id"),
            *_audit_indexes("prw"),
        ]

    def __str__(self) -> str:
        return f"{self.id} [{self.state}]"


class ReworkOperation(models.Model):
    """An operation that is repeated for the rework (``planRework``)."""

    id = _pk()
    rework_order = _fk("platform_core.ReworkOrder")
    opc_operation = _fk("platform_core.OpcOperation")

    class Meta:
        db_table = "production_rework_order_operation"
        constraints = [
            UniqueConstraint(
                fields=["rework_order", "opc_operation"], name="uq_production_rework_order_operation_once"
            )
        ]
        indexes = _ix("prwo", "opc_operation")

    def __str__(self) -> str:
        return str(self.opc_operation_id)


class ReplacementRequest(AuditColumns):
    """Permission to make scrapped units again. ``batch_operation`` is the operation in the batch that held
    the units when it was asked."""

    id = _pk()
    batch_operation = _fk("platform_core.BatchOperation")
    qty = models.IntegerField()
    needs_material = models.BooleanField()
    reason = models.CharField(max_length=500, blank=True, db_default="")
    status = _state(RequestState, default=RequestState.REQUESTED)
    requested_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_replacement_request"
        constraints = [
            _at_least("production_replacement_request", "qty", 1),
            _in("production_replacement_request", "status", RequestState),
            *_decision(
                "production_replacement_request", ["REQUESTED"], ["APPROVED", "REJECTED", "CANCELLED"]
            ),
            _ck(
                "production_replacement_request_cancelled",
                _exactly_when("cancelled_at", Q(status="CANCELLED")) & _both("cancelled_by", "cancelled_at"),
            ),
            _row_version("production_replacement_request"),
        ]
        indexes = [
            models.Index(fields=["batch_operation", "status"], name="ix_prr_operation_status"),
            *_ix("prr", "requested_by", "decided_by", "cancelled_by"),
            *_audit_indexes("prr"),
        ]

    def __str__(self) -> str:
        return f"{self.id} [{self.status}]"


class ReplacementScrap(models.Model):
    """Units of one scrap entry that a request uses."""

    id = _pk()
    replacement_request = _fk("platform_core.ReplacementRequest")
    ledger_entry = _fk("platform_core.QuantityLedgerEntry")
    qty = models.IntegerField()

    class Meta:
        db_table = "production_replacement_request_scrap"
        constraints = [
            UniqueConstraint(
                fields=["replacement_request", "ledger_entry"], name="uq_production_replacement_request_scrap"
            ),
            _at_least("production_replacement_request_scrap", "qty", 1),
        ]
        indexes = _ix("prrs", "ledger_entry")

    def __str__(self) -> str:
        return f"{self.ledger_entry_id} {self.qty}"


class ReplacementAllowance(models.Model):
    """What the request adds to the allowance of each operation, as shown to the approver (information; the
    figure in force is ``BatchOperation.replacement_qty``)."""

    id = _pk()
    replacement_request = _fk("platform_core.ReplacementRequest")
    batch_operation = _fk("platform_core.BatchOperation")
    qty = models.IntegerField()

    class Meta:
        db_table = "production_replacement_request_allowance"
        constraints = [
            UniqueConstraint(
                fields=["replacement_request", "batch_operation"],
                name="uq_production_replacement_request_allowance",
            ),
            _at_least("production_replacement_request_allowance", "qty", 1),
        ]
        indexes = _ix("prra", "batch_operation")

    def __str__(self) -> str:
        return f"{self.batch_operation_id} {self.qty}"


# ------------------------------------------------------------------------------------- finished goods
class FgReceiptMirror(models.Model):
    """What finished goods received of a batch. Append-only except the reversal, once (P07-INV-16)."""

    id = _pk()
    receipt_id = models.UUIDField(db_comment=UUID_09)
    work_batch = _fk("platform_core.WorkBatch")
    qc_submission = _fk("platform_core.QcSubmission")
    qc_release_id = models.UUIDField(db_comment=UUID_08)
    disposition_id = models.UUIDField(db_comment=UUID_08)
    qty = models.IntegerField()
    transaction = _fk("platform_core.ProductionPosting")
    received_at = models.DateTimeField(db_default=Now())
    reversal_id = models.UUIDField(null=True, blank=True, db_comment=UUID_09)
    reversal_reason = models.CharField(max_length=500, null=True, blank=True)
    reversal_transaction = _fk("platform_core.ProductionPosting", null=True)
    reversed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_fg_receipt"
        constraints = [
            UniqueConstraint(fields=["receipt_id"], name="uq_production_fg_receipt_receipt"),
            # target of a composite FK
            UniqueConstraint(fields=["receipt_id", "work_batch"], name="uq_production_fg_receipt_batch"),
            UniqueConstraint(fields=["reversal_id"], name="uq_production_fg_receipt_reversal"),
            _at_least("production_fg_receipt", "qty", 1),
            _ck(
                "production_fg_receipt_reversal_whole",
                _both("reversal_id", "reversal_reason", "reversal_transaction", "reversed_at"),
            ),
            _ck(
                "production_fg_receipt_reversal_reason",
                Q(reversal_reason__isnull=True) | _reason("reversal_reason"),
            ),
        ]
        indexes = _ix(
            "pfg",
            "work_batch",
            "qc_submission",
            "disposition_id",
            "transaction",
            "reversal_transaction",
        )

    def __str__(self) -> str:
        return str(self.receipt_id)


# ------------------------------------------------------------------------------- handover between lines
class TransferState(StrEnum):
    PROPOSED = "PROPOSED"
    ACCEPTED = "ACCEPTED"
    DISPUTED = "DISPUTED"
    WITHDRAWN = "WITHDRAWN"
    SENT_BACK = "SENT_BACK"


class BatchTransfer(AuditColumns):
    """A batch goes to another line. The received count is a fact of its own; a difference is corrected with
    ledger entries, never here.

    An accepted count that was wrong is SENT_BACK (DEC-158 (a)): ``sent_back_qty`` sets do
    not count any more, those the receiving line had used stay, until a later count sent back takes them along
    (REV-1216; how many at most: ``phase07_transfer_guard``). Both first figures stay as they are. The new
    count of the sender is a row of its own that names this one in ``recount_of``."""

    id = _pk()
    work_batch = _fk("platform_core.WorkBatch")
    from_line = _fk("platform_core.LineInstance")
    to_line = _fk("platform_core.LineInstance")
    proposed_qty = models.IntegerField()
    received_qty = models.IntegerField(null=True, blank=True)
    status = _state(TransferState, default=TransferState.PROPOSED)
    proposed_by = _user_fk(null=False)
    received_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, db_default="")
    sent_back_qty = models.IntegerField(null=True, blank=True)
    sent_back_by = _user_fk()
    sent_back_at = models.DateTimeField(null=True, blank=True)
    send_back_reason = models.CharField(max_length=500, blank=True, db_default="")
    recount_of = _fk("platform_core.BatchTransfer", null=True)

    class Meta:
        db_table = "production_batch_transfer"
        constraints = [
            UniqueConstraint(  # a count that was sent back is counted again once, unless that came to nothing
                fields=["recount_of"],
                condition=~Q(status__in=["DISPUTED", "WITHDRAWN"]),
                name="uq_production_batch_transfer_recount",
            ),
            UniqueConstraint(  # a batch is on one way at a time
                fields=["work_batch"],
                condition=Q(status="PROPOSED"),
                name="uq_production_batch_transfer_open",
            ),
            _in("production_batch_transfer", "status", TransferState),
            _at_least("production_batch_transfer", "proposed_qty", 1),
            _ck("production_batch_transfer_two_lines", ~Q(from_line=F("to_line"))),
            _ck("production_batch_transfer_received_by_other", _other("received_by", "proposed_by")),
            _ck("production_batch_transfer_sent_back_by_other", _other("sent_back_by", "proposed_by")),
            _ck("production_batch_transfer_recount_of_other", _other("recount_of", "id")),
            _ck(
                "production_batch_transfer_sent_back",
                _reason("send_back_reason")
                & Q(
                    status="SENT_BACK",
                    sent_back_qty__isnull=False,
                    sent_back_qty__gte=1,
                    sent_back_by__isnull=False,
                    sent_back_at__isnull=False,
                )
                | Q(
                    ~Q(status="SENT_BACK"),
                    sent_back_qty__isnull=True,
                    sent_back_by__isnull=True,
                    sent_back_at__isnull=True,
                    send_back_reason="",
                ),
            ),
            _ck(
                "production_batch_transfer_received",
                Q(status__in=["PROPOSED", "WITHDRAWN"], received_by__isnull=True, received_qty__isnull=True)
                | Q(
                    status__in=["ACCEPTED", "DISPUTED", "SENT_BACK"],
                    received_by__isnull=False,
                    received_qty__isnull=False,
                    received_qty__gte=0,
                    decided_at__isnull=False,
                ),
            ),
            _ck(
                "production_batch_transfer_accepted_whole",
                ~Q(status__in=["ACCEPTED", "SENT_BACK"]) | Q(received_qty=F("proposed_qty")),
            ),
            _row_version("production_batch_transfer"),
        ]
        indexes = [
            *_ix("pbt", "work_batch", "from_line", "to_line", "proposed_by", "received_by"),
            *_ix("pbt", "sent_back_by", "recount_of"),
            *_audit_indexes("pbt"),
        ]

    def __str__(self) -> str:
        return f"{self.work_batch_id} [{self.status}]"


# ------------------------------------------------------------------------------------------- shifts
class ShiftState(StrEnum):
    OPEN = "OPEN"
    HANDOVER_PENDING = "HANDOVER_PENDING"
    CLOSED = "CLOSED"
    WITHDRAWN = "WITHDRAWN"  # opened by mistake; it counts as never opened


class ShiftInstance(AuditColumns):
    id = _pk()
    line = _fk("platform_core.LineInstance")
    business_date = models.DateField()
    calendar_revision = _fk("platform_core.CalendarRevision")
    shift = _fk("platform_core.CalendarShift")
    planned_start_at = models.DateTimeField()
    planned_end_at = models.DateTimeField()
    status = _state(ShiftState, default=ShiftState.OPEN)
    supervisor = _user_fk(null=False)
    # an absent supervisor (DEC-161 (a)): whom the last change replaced, who named the
    # new one, when and why. ``created_by`` stays who opened the shift; every change stands in the audit
    replaced_supervisor = _user_fk()
    supervisor_replaced_by = _user_fk()
    supervisor_replaced_at = models.DateTimeField(null=True, blank=True)
    supervisor_replace_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_shift_instance"
        constraints = [
            UniqueConstraint(
                fields=["line", "business_date", "shift"],
                condition=~Q(status="WITHDRAWN"),
                name="uq_production_shift_instance",
            ),
            _in("production_shift_instance", "status", ShiftState),
            _ck("production_shift_instance_interval", Q(planned_start_at__lt=F("planned_end_at"))),
            _ck(
                "production_shift_instance_replaced",
                Q(
                    replaced_supervisor__isnull=True,
                    supervisor_replaced_by__isnull=True,
                    supervisor_replaced_at__isnull=True,
                    supervisor_replace_reason="",
                )
                | _reason("supervisor_replace_reason")
                & Q(
                    replaced_supervisor__isnull=False,
                    supervisor_replaced_by__isnull=False,
                    supervisor_replaced_at__isnull=False,
                ),
            ),
            _ck(
                "production_shift_instance_replaced_by_other",
                _other("replaced_supervisor", "supervisor") & _other("supervisor_replaced_by", "supervisor"),
            ),
            _row_version("production_shift_instance"),
        ]
        indexes = [
            *_ix("psi", "line", "calendar_revision", "shift", "supervisor"),
            *_ix("psi", "replaced_supervisor", "supervisor_replaced_by"),
            *_audit_indexes("psi"),
        ]

    def __str__(self) -> str:
        return f"{self.line_id} {self.business_date}"


class TargetSource(StrEnum):
    PLAN = "PLAN"
    ADJUSTED = "ADJUSTED"


class ShiftTargetRevision(models.Model):
    """Target in person-minutes; append-only. Never SWU: that number is not given (DEC-113)."""

    id = _pk()
    shift_instance = _fk("platform_core.ShiftInstance")
    revision_no = models.IntegerField()
    target_person_min = models.DecimalField(max_digits=14, decimal_places=4)
    source = _state(TargetSource, size=8)
    reason = models.CharField(max_length=500, null=True, blank=True)
    created_by = _user_fk()
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_shift_target_revision"
        constraints = [
            UniqueConstraint(
                fields=["shift_instance", "revision_no"], name="uq_production_shift_target_revision_no"
            ),
            _at_least("production_shift_target_revision", "revision_no", 1),
            _at_least("production_shift_target_revision", "target_person_min", 0),
            _in("production_shift_target_revision", "source", TargetSource),
            _ck(
                "production_shift_target_revision_adjusted",
                ~Q(source="ADJUSTED")
                | (_reason("reason") & Q(created_by__isnull=False, reason__isnull=False)),
            ),
        ]
        indexes = _ix("pst", "created_by")

    def __str__(self) -> str:
        return f"{self.shift_instance_id} #{self.revision_no}"


class ShiftPresence(AuditColumns):
    id = _pk()
    shift_instance = _fk("platform_core.ShiftInstance")
    member = _fk("platform_core.WorkforceMember")
    present = models.BooleanField()

    class Meta:
        db_table = "production_shift_presence"
        constraints = [
            UniqueConstraint(fields=["shift_instance", "member"], name="uq_production_shift_presence_member"),
            _row_version("production_shift_presence"),
        ]
        indexes = [*_ix("psp", "member"), *_audit_indexes("psp")]

    def __str__(self) -> str:
        return f"{self.member_id} {self.present}"


class HandoverState(StrEnum):
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    DISPUTED = "DISPUTED"


class ShiftHandover(AuditColumns):
    """Snapshot at the end of a shift; its figures never change (P07-INV-10)."""

    id = _pk()
    shift_instance = _fk("platform_core.ShiftInstance")
    status = _state(HandoverState, default=HandoverState.SUBMITTED)
    open_downtime_ids = models.JSONField(default=list, db_default=[])
    open_activity_ids = models.JSONField(default=list, db_default=[])
    open_offline_conflict_count = models.IntegerField(db_default=0)
    line_count = models.IntegerField(db_default=0)  # rows of ShiftHandoverLine; none is added later
    note = models.CharField(max_length=1000, blank=True, db_default="")
    given_by = _user_fk(null=False)
    submitted_at = models.DateTimeField(db_default=Now())
    received_by = _user_fk()
    same_person = models.BooleanField(db_default=False)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=1000, blank=True, db_default="")

    class Meta:
        db_table = "production_shift_handover"
        constraints = [
            UniqueConstraint(fields=["shift_instance"], name="uq_production_shift_handover_one"),
            _in("production_shift_handover", "status", HandoverState),
            _at_least("production_shift_handover", "open_offline_conflict_count", 0),
            _at_least("production_shift_handover", "line_count", 0),
            _ck(
                "production_shift_handover_lists",
                json_array("open_downtime_ids") & json_array("open_activity_ids"),
            ),
            _ck(
                "production_shift_handover_decided",
                Q(status="SUBMITTED", received_by__isnull=True, decided_at__isnull=True)
                | (~Q(status="SUBMITTED") & Q(received_by__isnull=False, decided_at__isnull=False)),
            ),
            _ck(
                "production_shift_handover_same_person",
                Q(received_by__isnull=True, same_person=False)
                | Q(received_by=F("given_by"), same_person=True)
                | (~Q(received_by=F("given_by")) & Q(received_by__isnull=False, same_person=False)),
            ),
            _row_version("production_shift_handover"),
        ]
        indexes = [*_ix("psh", "given_by", "received_by"), *_audit_indexes("psh")]

    def __str__(self) -> str:
        return f"{self.shift_instance_id} [{self.status}]"


class ShiftHandoverLine(models.Model):
    id = _pk()
    handover = _fk("platform_core.ShiftHandover")
    batch_operation = _fk("platform_core.BatchOperation")
    ready_qty = models.IntegerField()
    rework_open_qty = models.IntegerField()
    qc_undecided_qty = models.IntegerField()
    counted_qty = models.IntegerField(null=True, blank=True)  # filled once, by the receiver

    class Meta:
        db_table = "production_shift_handover_line"
        constraints = [
            UniqueConstraint(
                fields=["handover", "batch_operation"], name="uq_production_shift_handover_line_operation"
            ),
            _ck(
                "production_shift_handover_line_figures",
                Q(ready_qty__gte=0, rework_open_qty__gte=0, qc_undecided_qty__gte=0),
            ),
            _ck(
                "production_shift_handover_line_counted", Q(counted_qty__isnull=True) | Q(counted_qty__gte=0)
            ),
        ]
        indexes = _ix("pshl", "batch_operation")

    def __str__(self) -> str:
        return f"{self.handover_id} {self.batch_operation_id}"


# ------------------------------------------------------------------------------------ reasons and stops
class ReasonKind(StrEnum):
    LINE_STOP = "LINE_STOP"
    PAUSE = "PAUSE"
    SCRAP = "SCRAP"
    REWORK = "REWORK"
    MATERIAL_WASTE = "MATERIAL_WASTE"


class ReasonState(StrEnum):
    PROPOSED = "PROPOSED"
    ACTIVE = "ACTIVE"
    RETIRED = "RETIRED"


class ProductionReasonCode(AuditColumns):
    """The factory proposes and approves its own list (DEC-119). What the employer decided himself (F-3: six
    reasons of a line stop, five of a pause) comes with migration 0702 and names the decision instead of two
    people."""

    id = _pk()
    kind = _state(ReasonKind)
    code = models.CharField(max_length=40)
    title_fa = models.CharField(max_length=200)
    outside_operator_control = models.BooleanField(
        null=True, blank=True, db_comment="NULL: not decided yet (only a row that comes from a decision)."
    )
    needs_machine = models.BooleanField()
    status = _state(ReasonState, default=ReasonState.PROPOSED)
    decision_id = models.CharField(max_length=16, blank=True, db_default="")
    proposed_by = _user_fk()
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_reason_code"
        constraints = [
            UniqueConstraint(fields=["kind", "code"], name="uq_production_reason_code"),
            _ck("production_reason_code_code", Q(code__regex=CODE_PATTERN)),
            _ck("production_reason_code_title", trimmed_nonempty("title_fa")),
            _in("production_reason_code", "kind", ReasonKind),
            _in("production_reason_code", "status", ReasonState),
            _ck("production_reason_code_machine_stop", Q(needs_machine=False) | Q(kind="LINE_STOP")),
            _ck(
                "production_reason_code_approved",
                Q(status="PROPOSED", approved_by__isnull=True, approved_at__isnull=True)
                | (
                    ~Q(status="PROPOSED")
                    & Q(approved_at__isnull=False)
                    & (Q(approved_by__isnull=False) | ~Q(decision_id=""))
                ),
            ),
            _ck(
                "production_reason_code_source",
                Q(decision_id="", proposed_by__isnull=False, outside_operator_control__isnull=False)
                | (
                    Q(
                        decision_id__regex=r"^DEC-[0-9]{3}$",
                        proposed_by__isnull=True,
                        approved_by__isnull=True,
                    )
                    & ~Q(status="PROPOSED")
                ),
            ),
            _ck("production_reason_code_approved_by_other", _other("approved_by", "proposed_by")),
            _row_version("production_reason_code"),
        ]
        indexes = [*_ix("prc", "proposed_by", "approved_by"), *_audit_indexes("prc")]

    def __str__(self) -> str:
        return self.code


class StopState(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    CANCELLED = "CANCELLED"
    VOIDED = "VOIDED"  # a finished late stop that was entered wrongly; it keeps its times


# these two are no stops: no figure counts them and nothing overlaps them
STOP_UNDONE: Final = (StopState.CANCELLED, StopState.VOIDED)


class ProductionDowntime(AuditColumns):
    """Stop of a line or a station. The stop of a machine is the row of ``maintenance_downtime`` it names."""

    id = _pk()
    line = _fk("platform_core.LineInstance")
    station = _fk("platform_core.ProductionStation", null=True)
    activity = _fk("platform_core.ProductionActivity", null=True)
    reason_code = _fk("platform_core.ProductionReasonCode")
    machine_downtime = _fk("platform_core.Downtime", null=True)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    status = _state(StopState, default=StopState.OPEN)
    recorded_by = _user_fk(null=False)
    note = models.CharField(max_length=500, blank=True, db_default="")
    # the mark and the reason of a stop recorded after its day (DEC-159)
    late_reason = models.CharField(max_length=500, blank=True, db_default="")
    # a wrong late stop: who voided it, when and why; the first entry stays as it was
    voided_by = _user_fk()
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_downtime"
        constraints = [
            _in("production_downtime", "status", StopState),
            _ck("production_downtime_interval", Q(ended_at__isnull=True) | Q(ended_at__gt=F("started_at"))),
            _ck("production_downtime_ended", _exactly_when("ended_at", Q(status__in=["RESOLVED", "VOIDED"]))),
            _ck("production_downtime_late", Q(late_reason="") | _reason("late_reason")),
            _ck(
                "production_downtime_voided",
                ~Q(status="VOIDED") & Q(voided_by__isnull=True, voided_at__isnull=True, void_reason="")
                | Q(status="VOIDED", voided_by__isnull=False, voided_at__isnull=False)
                & ~Q(late_reason="")
                & _reason("void_reason"),
            ),
            _row_version("production_downtime"),
        ]
        indexes = [
            models.Index(fields=["line", "status"], name="ix_pdt_line_status"),
            *_ix("pdt", "station", "activity", "reason_code", "machine_downtime", "recorded_by", "voided_by"),
            *_audit_indexes("pdt"),
        ]

    def __str__(self) -> str:
        return f"{self.line_id} [{self.status}]"


# ------------------------------------------------------------------------- stations, devices, offline
class StationState(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class ProductionStation(AuditColumns):
    id = _pk()
    line = _fk("platform_core.LineInstance")
    code = models.CharField(max_length=40)
    title_fa = models.CharField(max_length=200)
    status = _state(StationState, default=StationState.ACTIVE)

    class Meta:
        db_table = "production_station"
        constraints = [
            UniqueConstraint(fields=["line", "code"], name="uq_production_station_code"),
            UniqueConstraint(fields=["id", "line"], name="uq_production_station_line"),
            _ck("production_station_code", Q(code__regex=CODE_PATTERN)),
            _ck("production_station_title", trimmed_nonempty("title_fa")),
            _in("production_station", "status", StationState),
            _row_version("production_station"),
        ]
        indexes = _audit_indexes("pstn")

    def __str__(self) -> str:
        return self.code


class StationOperation(models.Model):
    """Kind of work a station does. Only the current list; changes are in the audit log."""

    id = _pk()
    station = _fk("platform_core.ProductionStation")
    operation_template = _fk("platform_core.OperationTemplate")

    class Meta:
        db_table = "production_station_operation"
        constraints = [
            UniqueConstraint(fields=["station", "operation_template"], name="uq_production_station_operation")
        ]
        indexes = _ix("pstno", "operation_template")

    def __str__(self) -> str:
        return str(self.operation_template_id)


class DeviceState(StrEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"


class TerminalDevice(AuditColumns):
    """How a device proves itself is DEC-018 (open): no secret is stored here."""

    id = _pk()
    device_no = models.CharField(max_length=NO_MAX)
    title_fa = models.CharField(max_length=200)
    line = _fk("platform_core.LineInstance", null=True)
    status = _state(DeviceState, default=DeviceState.ACTIVE)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "production_terminal_device"
        constraints = [
            UniqueConstraint(fields=["device_no"], name="uq_production_terminal_device_no"),
            _ck("production_terminal_device_no", trimmed_nonempty("device_no")),
            _ck("production_terminal_device_title", trimmed_nonempty("title_fa")),
            _in("production_terminal_device", "status", DeviceState),
            _row_version("production_terminal_device"),
        ]
        indexes = [*_ix("ptd", "line"), *_audit_indexes("ptd")]

    def __str__(self) -> str:
        return self.device_no


class StoredResult(StrEnum):
    """What is remembered of an event; a refused one is not stored, a duplicate is the first one."""

    APPLIED = "APPLIED"
    CONFLICT = "CONFLICT"


class OfflineEvent(models.Model):
    """What a device recorded without network, exactly as it came (append-only, P07-INV-14)."""

    id = _pk()
    device_event_id = models.UUIDField()
    device = _fk("platform_core.TerminalDevice")
    device_seq = models.BigIntegerField()
    captured_by = _user_fk(null=False)
    kind = _state(EventKind, size=8)
    activity = _fk("platform_core.ProductionActivity")
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    device_time = models.DateTimeField()
    clock_offset_seconds = models.IntegerField()
    corrected_time = models.DateTimeField()
    received_at = models.DateTimeField(db_default=Now())
    result = _state(StoredResult, size=8)
    reason = models.CharField(max_length=40, null=True, blank=True)
    transaction = _fk("platform_core.ProductionPosting", null=True)

    class Meta:
        db_table = "production_offline_event"
        constraints = [
            UniqueConstraint(fields=["device_event_id"], name="uq_production_offline_event_id"),
            # a number that comes again with another event is a CONFLICT and is kept beside the first
            UniqueConstraint(
                fields=["device", "device_seq"],
                condition=Q(result="APPLIED"),
                name="uq_production_offline_event_seq",
            ),
            _at_least("production_offline_event", "device_seq", 1),
            _in("production_offline_event", "kind", EventKind),
            _in("production_offline_event", "result", StoredResult),
            _ck("production_offline_event_payload_hash", Q(payload_hash__regex=SHA256_PATTERN)),
            # a posting belongs to one event; APPLIED output or scrap without one would be a lost quantity
            UniqueConstraint(fields=["transaction"], name="uq_production_offline_event_posting"),
            _ck(
                "production_offline_event_posted",
                _exactly_when("transaction", Q(result="APPLIED", kind__in=["OUTPUT", "SCRAP"])),
            ),
            _ck(
                "production_offline_event_conflict",
                Q(result="APPLIED", reason__isnull=True)
                | Q(
                    result="CONFLICT",
                    reason__isnull=False,
                    reason__regex=CODE_PATTERN,
                    transaction__isnull=True,
                ),
            ),
        ]
        indexes = [
            models.Index(fields=["device", "device_seq"], name="ix_poe_device_seq"),
            *_ix("poe", "captured_by", "activity"),
        ]

    def __str__(self) -> str:
        return str(self.device_event_id)


class ConflictState(StrEnum):
    OPEN = "OPEN"
    APPLIED = "APPLIED"
    DISCARDED = "DISCARDED"


class OfflineConflict(AuditColumns):
    id = _pk()
    offline_event = _fk("platform_core.OfflineEvent")
    status = _state(ConflictState, default=ConflictState.OPEN)
    resolved_by = _user_fk()
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_reason = models.CharField(max_length=500, null=True, blank=True)
    applied_qty = models.IntegerField(null=True, blank=True)
    transaction = _fk("platform_core.ProductionPosting", null=True)

    class Meta:
        db_table = "production_offline_conflict"
        constraints = [
            UniqueConstraint(fields=["offline_event"], name="uq_production_offline_conflict_event"),
            _in("production_offline_conflict", "status", ConflictState),
            _ck(
                "production_offline_conflict_resolved",
                Q(status="OPEN", resolved_by__isnull=True, resolved_at__isnull=True)
                | (
                    ~Q(status="OPEN")
                    & Q(resolved_by__isnull=False, resolved_at__isnull=False, resolution_reason__isnull=False)
                    & _reason("resolution_reason")
                ),
            ),
            _ck(
                "production_offline_conflict_applied",
                Q(status="APPLIED") | Q(applied_qty__isnull=True, transaction__isnull=True),
            ),
            _ck("production_offline_conflict_posted", _both("applied_qty", "transaction")),
            UniqueConstraint(fields=["transaction"], name="uq_production_offline_conflict_posting"),
            _ck("production_offline_conflict_qty", Q(applied_qty__isnull=True) | Q(applied_qty__gte=1)),
            _row_version("production_offline_conflict"),
        ]
        indexes = [
            models.Index(fields=["offline_event"], condition=Q(status="OPEN"), name="ix_poc_open"),
            *_ix("poc", "resolved_by"),
            *_audit_indexes("poc"),
        ]

    def __str__(self) -> str:
        return f"{self.offline_event_id} [{self.status}]"


# ---------------------------------------------------------------------------------------- maintenance
class MaintenanceOrderKind(StrEnum):
    REPAIR = "REPAIR"
    PLANNED_SERVICE = "PLANNED_SERVICE"


class MaintenanceOrderState(StrEnum):
    OPEN = "OPEN"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class MaintenanceCommand(StrEnum):
    OPEN_ORDER = "OPEN_ORDER"
    ADD_SPARE_PART_NEED = "ADD_SPARE_PART_NEED"
    REGISTER_INSTRUMENT = "REGISTER_INSTRUMENT"
    RECORD_CALIBRATION = "RECORD_CALIBRATION"
    ATTACH_CERTIFICATE = "ATTACH_CERTIFICATE"


class MaintenancePosting(models.Model):
    """The permanent key of a command that adds a maintenance record (P07-INV-05). ``ProductionPosting``
    cannot hold it: that one belongs to a work order, and these records belong to none."""

    id = _pk()
    posting_key = models.CharField(max_length=128)
    command = _state(MaintenanceCommand, size=32)
    content_hash = models.CharField(max_length=64)
    record_id = models.UUIDField(
        db_comment="The row the command added, by command: maintenance_order, maintenance_spare_part_need,"
        " maintenance_instrument, maintenance_calibration_record or maintenance_calibration_certificate"
        " (checked by a trigger)."
    )
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "maintenance_posting"
        constraints = [
            UniqueConstraint(fields=["posting_key"], name="uq_maintenance_posting_key"),
            UniqueConstraint(fields=["record_id"], name="uq_maintenance_posting_record"),
            _ck("maintenance_posting_key", trimmed_nonempty("posting_key")),
            _in("maintenance_posting", "command", MaintenanceCommand),
            _ck("maintenance_posting_content_hash", Q(content_hash__regex=SHA256_PATTERN)),
        ]
        indexes = _ix("mpost", "recorded_by")

    def __str__(self) -> str:
        return f"{self.command} {self.id}"


class MaintenanceOrder(AuditColumns):
    id = _pk()
    order_no = models.CharField(max_length=NO_MAX)
    machine = _fk("platform_core.Machine")
    kind = _state(MaintenanceOrderKind)
    machine_downtime = _fk("platform_core.Downtime", null=True)
    due_on = models.DateField(null=True, blank=True)
    description = models.CharField(max_length=1000)
    status = _state(MaintenanceOrderState, default=MaintenanceOrderState.OPEN)
    opened_by = _user_fk(null=False)
    closed_by = _user_fk()
    closed_at = models.DateTimeField(null=True, blank=True)
    result_note = models.CharField(max_length=1000, blank=True, db_default="")

    class Meta:
        db_table = "maintenance_order"
        constraints = [
            UniqueConstraint(fields=["order_no"], name="uq_maintenance_order_no"),
            _ck("maintenance_order_no", trimmed_nonempty("order_no")),
            _ck("maintenance_order_description", _reason("description")),
            _in("maintenance_order", "kind", MaintenanceOrderKind),
            _in("maintenance_order", "status", MaintenanceOrderState),
            _ck(
                "maintenance_order_closed",
                Q(status="OPEN", closed_by__isnull=True, closed_at__isnull=True)
                | (
                    ~Q(status="OPEN")
                    & Q(closed_by__isnull=False, closed_at__isnull=False)
                    & _reason("result_note")
                ),
            ),
            _ck(
                "maintenance_order_closed_after_opened",
                Q(closed_at__isnull=True) | Q(closed_at__gte=F("created_at")),
            ),
            _row_version("maintenance_order"),
        ]
        indexes = [
            models.Index(fields=["machine", "status"], name="ix_mord_machine_status"),
            *_ix("mord", "machine_downtime", "opened_by", "closed_by"),
            *_audit_indexes("mord"),
        ]

    def __str__(self) -> str:
        return self.order_no


class SparePartNeed(AuditColumns):
    """A need only: buying it and its stock belong to Supply and the warehouse."""

    id = _pk()
    maintenance_order = _fk("platform_core.MaintenanceOrder")
    material = _fk("platform_core.MaterialItem", null=True)
    description = models.CharField(max_length=300)
    qty = models.DecimalField(max_digits=24, decimal_places=6)
    uom = _fk("platform_core.MaterialUom")
    supply_reference = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "maintenance_spare_part_need"
        constraints = [
            _ck("maintenance_spare_part_need_qty_pos", Q(qty__gt=0)),
            _ck("maintenance_spare_part_need_description", trimmed_nonempty("description")),
            _row_version("maintenance_spare_part_need"),
        ]
        indexes = [
            *_ix("mspn", "maintenance_order", "material", "uom"),
            *_audit_indexes("mspn"),
        ]

    def __str__(self) -> str:
        return self.description


class InstrumentState(StrEnum):
    ACTIVE = "ACTIVE"
    RETIRED = "RETIRED"


class MeasuringInstrument(AuditColumns):
    id = _pk()
    instrument_no = models.CharField(max_length=NO_MAX)
    title_fa = models.CharField(max_length=200)
    status = _state(InstrumentState, default=InstrumentState.ACTIVE)

    class Meta:
        db_table = "maintenance_instrument"
        constraints = [
            UniqueConstraint(fields=["instrument_no"], name="uq_maintenance_instrument_no"),
            _ck("maintenance_instrument_no", trimmed_nonempty("instrument_no")),
            _ck("maintenance_instrument_title", trimmed_nonempty("title_fa")),
            _in("maintenance_instrument", "status", InstrumentState),
            _row_version("maintenance_instrument"),
        ]
        indexes = _audit_indexes("mins")

    def __str__(self) -> str:
        return self.instrument_no


class CalibrationResult(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"


class CalibrationRecord(models.Model):
    """Append-only; the state of an instrument is derived (``production.calibration``)."""

    id = _pk()
    instrument = _fk("platform_core.MeasuringInstrument")
    calibrated_on = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    certificate_document_revision = _fk("platform_core.DocumentRevision", null=True)
    result = _state(CalibrationResult, size=8)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "maintenance_calibration_record"
        constraints = [
            _in("maintenance_calibration_record", "result", CalibrationResult),
            _ck(
                "maintenance_calibration_record_validity",
                Q(result="PASS", valid_until__isnull=False, valid_until__gte=F("calibrated_on"))
                | Q(result="FAIL", valid_until__isnull=True),
            ),
        ]
        indexes = [
            models.Index(fields=["instrument", "calibrated_on"], name="ix_mcal_instrument_day"),
            *_ix("mcal", "certificate_document_revision", "recorded_by"),
        ]

    def __str__(self) -> str:
        return f"{self.instrument_id} {self.calibrated_on} {self.result}"


class CalibrationCertificate(models.Model):
    """The certificate that came after its calibration (N7-13b, employer 2026-12-24): append-only, so the
    record itself stays as it was written. It counts once the virus scan passed; only after a rejected scan
    does a record take another one (trigger)."""

    id = _pk()
    calibration_record = _fk("platform_core.CalibrationRecord")
    document_revision = _fk("platform_core.DocumentRevision")
    attached_by = _user_fk(null=False)
    attached_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "maintenance_calibration_certificate"
        constraints = [
            UniqueConstraint(
                fields=["document_revision"], name="uq_maintenance_calibration_certificate_document"
            ),
        ]
        indexes = _ix("mcert", "calibration_record", "attached_by")

    def __str__(self) -> str:
        return f"{self.calibration_record_id} {self.document_revision_id}"


# ------------------------------------------------------------------------------ material on the floor (part
# B)
class MaterialReceiptState(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DISPUTED = "DISPUTED"


class ProductionMaterialReceipt(AuditColumns):
    """The production side of one warehouse ISSUE entry (P07-INV-11). Made from the event of the warehouse,
    exactly once, never by a person; material, lot, unit, quantity and who issued it are read from the entry
    and never copied. It is no stock: the stock left the warehouse with the issue.

    The supervisor counts once (DEC-122 (a)). A count other than the issued quantity is DISPUTED; only the
    smaller of the two is usable. A wrong count changes only together with a
    :class:`MaterialCountCorrection`; the issue never does."""

    id = _pk()
    stock_ledger_entry = _fk("platform_core.StockLedgerEntry")
    serial = _fk("platform_core.Serial")
    state = _state(MaterialReceiptState, default=MaterialReceiptState.PENDING, size=12)
    accepted_qty = qty(null=True)
    accepted_by = _user_fk()
    accepted_at = models.DateTimeField(null=True, blank=True)
    difference_note = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_material_receipt"
        constraints = [
            UniqueConstraint(fields=["stock_ledger_entry"], name="uq_production_material_receipt_issue"),
            _in("production_material_receipt", "state", MaterialReceiptState),
            _ck(
                "production_material_receipt_counted",
                (Q(state="PENDING") & Q(accepted_qty__isnull=True, accepted_by__isnull=True))
                | (~Q(state="PENDING") & Q(accepted_qty__isnull=False, accepted_by__isnull=False)),
            ),
            _ck("production_material_receipt_counted_at", _both("accepted_by", "accepted_at")),
            _ck(
                "production_material_receipt_accepted_qty_nonneg",
                Q(accepted_qty__isnull=True) | Q(accepted_qty__gte=0),
            ),
            _ck("production_material_receipt_note", Q(difference_note="") | Q(state="DISPUTED")),
            _row_version("production_material_receipt"),
        ]
        indexes = [
            models.Index(fields=["serial", "state"], name="ix_pmr_serial_state"),
            *_ix("pmr", "accepted_by"),
            *_audit_indexes("pmr"),
        ]

    def __str__(self) -> str:
        return f"{self.stock_ledger_entry_id} [{self.state}]"


class MaterialCountCorrection(models.Model):
    """A wrong count of a delivery was corrected (append-only, in the order of ``correction_no``).
    ``accepted_qty`` of the delivery is always the count in force; ``qty_before`` of number 1 is the first
    count, for good."""

    id = _pk()
    material_receipt = _fk("platform_core.ProductionMaterialReceipt")
    correction_no = models.IntegerField()
    qty_before = qty()
    note_before = models.CharField(max_length=500, blank=True, db_default="")
    qty_after = qty()
    reason = models.CharField(max_length=500)
    corrected_by = _user_fk(null=False)
    corrected_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_material_count_correction"
        constraints = [
            UniqueConstraint(
                fields=["material_receipt", "correction_no"],
                name="uq_production_material_count_correction_no",
            ),
            _at_least("production_material_count_correction", "correction_no", 1),
            _ck(
                "production_material_count_correction_qty",
                Q(qty_before__gte=0, qty_after__gte=0) & ~Q(qty_before=F("qty_after")),
            ),
            _ck("production_material_count_correction_reason", _reason("reason")),
        ]
        indexes = _ix("pmcc", "corrected_by")

    def __str__(self) -> str:
        return f"{self.qty_before} -> {self.qty_after}"


class MaterialReceiptBatch(models.Model):
    """A batch the supervisor named for a counted delivery (append-only). Its parts after a split or merge
    need no line of their own (``BatchLink``)."""

    id = _pk()
    material_receipt = _fk("platform_core.ProductionMaterialReceipt")
    work_batch = _fk("platform_core.WorkBatch")
    added_by = _user_fk(null=False)
    added_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_material_receipt_batch"
        constraints = [
            UniqueConstraint(
                fields=["material_receipt", "work_batch"], name="uq_production_material_receipt_batch"
            ),
        ]
        indexes = _ix("pmrb", "work_batch", "added_by")

    def __str__(self) -> str:
        return f"{self.material_receipt_id} {self.work_batch_id}"


class MeasuredGroup(StrEnum):
    """The three groups the employer named (DEC-122, 2026-12-24)."""

    LEATHER = "LEATHER"
    LINING = "LINING"
    UPPER = "UPPER"


class MeasuredState(StrEnum):
    ACTIVE = "ACTIVE"
    RETIRED = "RETIRED"


class MeasuredMaterial(AuditColumns):
    """An item whose real use and waste are measured, and its group. Per item, because the types of one group
    waste differently. Empty: the material master cannot tell the three groups (it knows no "upper", and its
    kind comes from an optional column of the import), so nothing is guessed from it. No figure stands
    here."""

    id = _pk()
    material = _fk("platform_core.MaterialItem")
    material_group = _state(MeasuredGroup, size=8)
    status = _state(MeasuredState, default=MeasuredState.ACTIVE, size=8)
    reason = models.CharField(max_length=500)

    class Meta:
        db_table = "production_measured_material"
        constraints = [
            UniqueConstraint(
                fields=["material"], condition=Q(status="ACTIVE"), name="uq_production_measured_material_once"
            ),
            _in("production_measured_material", "material_group", MeasuredGroup),
            _in("production_measured_material", "status", MeasuredState),
            _ck("production_measured_material_reason", _reason("reason")),
            _row_version("production_measured_material"),
        ]
        indexes = [*_ix("pmm", "material"), *_audit_indexes("pmm")]

    def __str__(self) -> str:
        return f"{self.material_id} {self.material_group} [{self.status}]"


class ConsumptionKind(StrEnum):
    USED = "USED"
    WASTE = "WASTE"


class MaterialConsumption(models.Model):
    """What was really used or wasted of a counted delivery, at one operation of one batch (append-only).
    Waste names an approved reason. A wrong entry is taken back by its mirror, once. No stock effect."""

    id = _pk()
    material_receipt = _fk("platform_core.ProductionMaterialReceipt")
    batch_operation = _fk("platform_core.BatchOperation")
    kind = _state(ConsumptionKind, size=8)
    qty = qty()
    reason_code = _fk("platform_core.ProductionReasonCode", null=True)
    reverses = _fk("platform_core.MaterialConsumption", null=True)
    reason = models.CharField(max_length=500, blank=True, db_default="")
    transaction = _fk("platform_core.ProductionPosting")
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "production_material_consumption"
        constraints = [
            UniqueConstraint(fields=["transaction"], name="uq_production_material_consumption_posting"),
            UniqueConstraint(
                fields=["reverses"],
                condition=Q(reverses__isnull=False),
                name="uq_production_material_consumption_reverses_once",
            ),
            _in("production_material_consumption", "kind", ConsumptionKind),
            _ck("production_material_consumption_qty_pos", Q(qty__gt=0)),
            _ck("production_material_consumption_waste", _exactly_when("reason_code", Q(kind="WASTE"))),
            _ck(
                "production_material_consumption_reversal_reason",
                (Q(reverses__isnull=True) & Q(reason="")) | (Q(reverses__isnull=False) & _reason("reason")),
            ),
        ]
        indexes = _ix("pmc", "material_receipt", "batch_operation", "reason_code", "reverses", "recorded_by")

    def __str__(self) -> str:
        return f"{self.kind} {self.qty}"


class MaterialReturnState(StrEnum):
    OPEN = "OPEN"
    POSTED = "POSTED"
    CANCELLED = "CANCELLED"


class MaterialReturnRequest(AuditColumns):
    """Production asks the warehouse to take material back; the quantity is no longer free from then on. Only
    the RETURN entry of the warehouse makes it POSTED, and one entry answers one request."""

    id = _pk()
    material_receipt = _fk("platform_core.ProductionMaterialReceipt")
    qty = qty()
    as_remnant = models.BooleanField()
    reason = models.CharField(max_length=500)
    status = _state(MaterialReturnState, default=MaterialReturnState.OPEN, size=12)
    posted_entry = _fk("platform_core.StockLedgerEntry", null=True)
    transaction = _fk("platform_core.ProductionPosting")
    requested_by = _user_fk(null=False)
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "production_material_return_request"
        constraints = [
            UniqueConstraint(fields=["transaction"], name="uq_production_material_return_request_posting"),
            UniqueConstraint(fields=["posted_entry"], name="uq_production_material_return_request_entry"),
            _in("production_material_return_request", "status", MaterialReturnState),
            _ck("production_material_return_request_qty_pos", Q(qty__gt=0)),
            _ck("production_material_return_request_reason", _reason("reason")),
            _ck(
                "production_material_return_request_posted",
                _exactly_when("posted_entry", Q(status="POSTED")),
            ),
            _ck(
                "production_material_return_request_cancelled",
                _exactly_when("cancelled_by", Q(status="CANCELLED")),
            ),
            _ck("production_material_return_request_cancelled_at", _both("cancelled_by", "cancelled_at")),
            _ck(
                "production_material_return_request_cancel_reason",
                (Q(status="CANCELLED") & _reason("cancel_reason"))
                | (~Q(status="CANCELLED") & Q(cancel_reason="")),
            ),
            _row_version("production_material_return_request"),
        ]
        indexes = [
            models.Index(fields=["material_receipt", "status"], name="ix_pmrr_receipt_status"),
            *_ix("pmrr", "requested_by", "cancelled_by"),
            *_audit_indexes("pmrr"),
        ]

    def __str__(self) -> str:
        return f"{self.qty} [{self.status}]"
