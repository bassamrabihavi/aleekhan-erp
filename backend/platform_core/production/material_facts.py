"""What lies on the floor for an order, read for many orders at once (07.2 part B, REV-2141 to 2150). Facts
only: which of them stop a start or a closing is said by ``materials.MaterialRules``.

The balance has one definition, ``phase07_material_pool`` of 0701: every ISSUE entry of a serial with its
count, its use, its requests, and what the warehouse took back. :func:`read` takes the same number of
statements for one order and for a whole page (``test_the_number_of_statements_does_not_grow``)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property
from typing import Final

from django.db import connection
from django.db.models import Exists, OuterRef

from platform_core.warehouse.models import LotKind, Separation, SeparationLine, SeparationStatus
from platform_core.warehouse.pure import ZERO

from .models import BatchLink, MaterialConsumption, MaterialReceiptBatch, WipBalance, WorkBatch, WorkOrder

GONE: Final = ("CANCELLED", "MERGED")
type Need = dict[uuid.UUID, tuple[Decimal, str]]


@dataclass(frozen=True)
class Delivery:
    """One ISSUE entry. ``waits``: nobody counted it; ``usable`` is 0 until then. ``gone``: what of the part
    that is not on the floor the warehouse took back. ``lot_back``: what it took from the floor of this lot
    unasked."""

    entry_id: uuid.UUID
    lot_id: uuid.UUID
    receipt_id: uuid.UUID | None
    waits: bool
    issued: Decimal
    usable: Decimal
    used: Decimal
    asked: Decimal
    answered: Decimal
    gone: Decimal
    lot_back: Decimal
    material_id: uuid.UUID
    lot_kind: str

    @property
    def to_count(self) -> bool:
        """A delivery the warehouse took back whole needs no count."""
        return self.waits and self.gone < self.issued


_POOL: Final = """
SELECT s.id, p.entry_id, p.lot_id, p.receipt_id, p.waits, p.issued, p.usable, p.used, p.asked, p.answered,
       p.gone, p.lot_back, l.material_id, l.lot_kind
  FROM unnest(%s::uuid[]) AS s(id) CROSS JOIN LATERAL public.phase07_material_pool(s.id, NULL) p
  JOIN public.warehouse_material_lot l ON l.id = p.lot_id
"""


def deliveries(serial_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, list[Delivery]]:
    out: dict[uuid.UUID, list[Delivery]] = defaultdict(list)
    with connection.cursor() as cur:
        cur.execute(_POOL, [list(serial_ids)])
        for serial, *rest in cur.fetchall():
            out[serial].append(Delivery(*rest))
    return out


def requirements(orders: Iterable[WorkOrder]) -> dict[uuid.UUID, Need]:
    """Order -> material -> (quantity of the whole order, its base unit), from the separation of the
    warehouse: it copied the BOM of the order and converted the units with approved factors. The quantity
    contains the waste rate of the BOM (BOM-02: net x (1 + waste)). An order without a separation of the BOM
    it is pinned to is left out: its quantity is not known."""
    wanted = {(o.serial_id, o.bom_revision_id): o.pk for o in orders if o.bom_revision_id is not None}
    rows = Separation.objects.filter(serial_id__in={s for s, _ in wanted}).exclude(
        status=SeparationStatus.CANCELLED
    )
    chosen: dict[uuid.UUID, uuid.UUID] = {}  # the newest one wins
    for pk, serial, bom in rows.order_by("created_at", "pk").values_list(
        "pk", "serial_id", "bom_revision_id"
    ):
        if (serial, bom) in wanted:
            chosen[wanted[serial, bom]] = pk
    order_of = {sep: order for order, sep in chosen.items()}
    out: dict[uuid.UUID, Need] = {order: {} for order in chosen}
    lines = SeparationLine.objects.filter(separation__in=order_of).order_by("pk")
    for sep, material, n, uom in lines.values_list("separation_id", "material_id", "required_qty", "uom_id"):
        need = out[order_of[sep]]
        need[material] = (need.get(material, (ZERO, uom))[0] + n, uom)
    return out


@dataclass(frozen=True)
class Batch:
    pk: uuid.UUID
    planned: int
    begun: bool  # units stand on one of its operations


@dataclass(frozen=True)
class OrderMaterial:
    """``need``: ``None`` = not known. ``batches``: the live ones of the order quantity (no returned
    goods)."""

    quantity: int
    need: Need | None
    deliveries: list[Delivery]
    batches: dict[uuid.UUID, Batch]
    named: Mapping[uuid.UUID, set[uuid.UUID]] = field(default_factory=dict)  # receipt -> batches
    sources: Mapping[uuid.UUID, set[uuid.UUID]] = field(default_factory=dict)  # split and merge
    used_up: Mapping[uuid.UUID, Decimal] = field(
        default_factory=dict
    )  # material -> recorded by begun batches

    @property
    def uncounted(self) -> bool:
        return any(d.to_count for d in self.deliveries)

    @cached_property
    def _lot(self) -> dict[uuid.UUID, Decimal]:
        """Lot -> what was counted and did not go back. What was used is still in it."""
        out: dict[uuid.UUID, Decimal] = {}
        for d in self.deliveries:
            out[d.lot_id] = out.get(d.lot_id, -d.lot_back) + d.usable - d.answered
        return out

    def went_back(self, d: Delivery) -> bool:
        """Nothing of a counted delivery stayed: nobody can have used it."""
        return not d.waits and (d.usable <= d.answered or self._lot[d.lot_id] <= 0)

    @cached_property
    def _stays(self) -> dict[uuid.UUID, Decimal]:
        """Material -> what is or was here to work with: without what went back or is asked back."""
        out: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
        material = {d.lot_id: d.material_id for d in self.deliveries}
        for lot, n in self._lot.items():
            out[material[lot]] += n
        for d in self.deliveries:
            out[d.material_id] -= d.asked
        return out

    @cached_property
    def _came(self) -> dict[uuid.UUID, Decimal]:
        out: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
        for d in self.deliveries:
            out[d.material_id] += d.usable
        return out

    @cached_property
    def _came_in_whole(self) -> bool:
        return self.need is not None and all(self._came[x] >= n for x, (n, _) in self.need.items())

    @cached_property
    def _share_is_here(self) -> bool:
        """For the pieces nobody began yet their share of every item is still here."""
        waiting = self.quantity - sum(b.planned for b in self.batches.values() if b.begun)
        return all(
            (self._stays[x] - self.used_up.get(x, ZERO)) * self.quantity >= n * max(waiting, 0)
            for x, (n, _) in (self.need or {}).items()
        )

    def enough(self, work_batch_id: uuid.UUID) -> bool:
        """Every item of the BOM was counted in the whole quantity of the order, and while nothing was made of
        the batch the material did not go back. Left-over material that goes back later stops nothing."""
        b = self.batches.get(work_batch_id)
        return self._came_in_whole and ((b is not None and b.begun) or self._share_is_here)

    def of_batch(self, work_batch_id: uuid.UUID) -> list[Delivery]:
        """The counted deliveries that name the batch, or one it came from by a split or a merge
        (``phase07_material_named``)."""
        line, todo = {work_batch_id}, [work_batch_id]
        while todo:
            new = self.sources.get(todo.pop(), set()) - line
            line |= new
            todo += new
        return [
            d
            for d in self.deliveries
            if d.receipt_id and not d.waits and self.named.get(d.receipt_id, set()) & line
        ]

    def at_hand(self, work_batch_id: uuid.UUID) -> list[Delivery]:
        return [d for d in self.of_batch(work_batch_id) if not self.went_back(d)]

    def to_work_with(self, work_batch_id: uuid.UUID) -> list[Delivery]:
        """:meth:`at_hand`; once something was made of the batch also what went back since."""
        b = self.batches.get(work_batch_id)
        begun = b is not None and b.begun
        return self.of_batch(work_batch_id) if begun else self.at_hand(work_batch_id)

    def has_all(self, work_batch_id: uuid.UUID) -> bool:
        """A delivery of every item was counted for the batch."""
        here = {d.material_id for d in self.to_work_with(work_batch_id)}
        return self.need is not None and set(self.need) <= here

    @property
    def traced(self) -> bool:
        """The lots of everything the BOM asks for are known, for every live batch: counted in whole, nothing
        uncounted, no part of it from the opening stock without lots (DEC-095 (c)). Lots that went back whole
        are no material of a batch."""
        if self.uncounted or not self.batches or self.need is None:
            return False
        if not self._came_in_whole or not self._share_is_here:
            return False
        here = [d for d in self.deliveries if not d.waits and not self.went_back(d)]
        if any(d.lot_kind == LotKind.UNLOTTED for d in here):
            return False
        return all(set(self.need) <= {d.material_id for d in self.at_hand(b)} for b in self.batches)


def read(order_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, OrderMaterial]:
    """Eight statements, whatever the number of orders."""
    orders = list(WorkOrder.objects.filter(pk__in=order_ids))
    if not orders:
        return {}
    pks = [o.pk for o in orders]
    need, came = requirements(orders), deliveries({o.serial_id for o in orders})
    units = WipBalance.objects.filter(batch_operation__work_batch=OuterRef("pk"), qty__gt=0)
    batches: dict[uuid.UUID, dict[uuid.UUID, Batch]] = defaultdict(dict)
    live = WorkBatch.objects.filter(work_order__in=pks, batch_kind="STANDARD").exclude(status__in=GONE)
    for order, *row in live.annotate(begun=Exists(units)).values_list(
        "work_order_id", "pk", "planned_qty", "begun"
    ):
        batches[order][row[0]] = Batch(*row)
    named: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for receipt, batch in MaterialReceiptBatch.objects.filter(work_batch__work_order__in=pks).values_list(
        "material_receipt_id", "work_batch_id"
    ):
        named[receipt].add(batch)
    sources: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    links = BatchLink.objects.filter(work_order__in=pks, kind__in=("SPLIT", "MERGE"))
    for a, b in links.values_list("source_batch_id", "target_batch_id"):
        sources[b].add(a)
    begun = {b.pk for rows in batches.values() for b in rows.values() if b.begun}
    used: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    entries = MaterialConsumption.objects.filter(batch_operation__work_batch__in=begun)
    for order, material, mirror, n in entries.values_list(
        "batch_operation__work_batch__work_order_id",
        "material_receipt__stock_ledger_entry__material_id",
        "reverses_id",
        "qty",
    ):
        used[order][material] += n if mirror is None else -n
    return {
        o.pk: OrderMaterial(
            quantity=o.quantity,
            need=need.get(o.pk),
            deliveries=came.get(o.serial_id, []),
            batches=batches[o.pk],
            named=named,
            sources=sources,
            used_up=used[o.pk],
        )
        for o in orders
    }
