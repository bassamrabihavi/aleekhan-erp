"""Which goods may leave, and why not (INV-09-04, -05, -06). The commands of the departure ask here under
their locks, the reads without a lock, so both use one rule; the database guard behind the commands is
``phase09_prove_goods``."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Final

from django.db import connection
from django.db.models import Exists, OuterRef

from platform_core.commercial.models import LineStatus

from ..delivery_models import DispatchPick, DispatchReturn
from ..models import DispatchShipment, DispatchShipmentLine, FgLocationKind
from ..refusals import R9
from ..rules import DispatchFacts, ShipmentState, dispatch_refusals
from ..stock_models import FgReceipt, FgStockBalance
from .closeout import deliveries


@dataclass(frozen=True)
class Goods:
    """What decides whether goods of a release may leave now, apart from the shipment itself."""

    release_state: str
    grade: bool
    serial_status: str
    order_status: str
    line_confirmed: bool
    receipts_stand: bool
    free: int


_GOODS_SQL: Final = """
SELECT r.id, r.state, public.phase09_grade_allowed(r), s.status, o.status, l.status = 'CONFIRMED',
       NOT EXISTS (SELECT 1 FROM public.production_fg_receipt m
                    WHERE m.qc_release_id = r.id AND m.reversal_id IS NOT NULL
                      AND NOT EXISTS (SELECT 1 FROM public.dispatch_return WHERE receipt_id = m.receipt_id)),
       public.phase09_free_stock(r.id)
  FROM public.quality_release_record r
  JOIN public.identity_serial s ON s.id = r.serial_id
  JOIN public.commercial_customer_order_line l ON l.serial_id = s.id
  JOIN public.commercial_customer_order o ON o.id = l.order_id
 WHERE r.id = ANY(%s)
"""


def store_goods(release_ids: Iterable[Any]) -> dict[uuid.UUID, Goods]:
    with connection.cursor() as cur:
        cur.execute(_GOODS_SQL, [list(set(release_ids))])
        return {row[0]: Goods(*row[1:]) for row in cur.fetchall()}


def reasons(g: Goods, *, quarantine: bool) -> list[str]:
    """The sales document belongs to a shipment and not to goods, so it is no reason here."""
    facts = DispatchFacts(
        release_state=g.release_state,
        grade_eligible=g.grade,
        serial_status=g.serial_status,
        order_status=g.order_status if g.line_confirmed else "",
        location_in_quarantine=quarantine,
        sales_document_state="MATCHED",
        sales_document_fits=True,
    )
    out = [r.value for r in dispatch_refusals(facts)]
    if not g.receipts_stand or g.free < 0:
        out.append(R9.STOCK_NOT_AVAILABLE.value)
    return out


def goods_alone(g: Goods) -> Goods:
    """The same goods under an order and a serial that stop nothing."""
    return replace(g, serial_status="IN_PRODUCTION", order_status="RELEASED_TO_PLAN", line_confirmed=True)


def blocked(b: FgStockBalance, goods: Mapping[uuid.UUID, Goods]) -> list[str]:
    """Every reason that keeps the goods here, by the rule of the pick (INV-09-04)."""
    if b.qc_release_id is None:
        return [R9.RETURN_NOT_REINSPECTED.value]
    g = goods.get(b.qc_release_id)
    if g is None:
        return [R9.SERIAL_NOT_SHIPPABLE.value]
    return reasons(g, quarantine=b.location.kind == FgLocationKind.QUARANTINE)


def dispatchable(b: FgStockBalance, goods: Mapping[uuid.UUID, Goods], blocked_by: list[str]) -> int:
    if blocked_by or b.qc_release_id is None:
        return 0
    return max(min(b.on_hand_qty - b.picked_qty, goods[b.qc_release_id].free), 0)


def dispatchable_per_release(
    balances: Iterable[FgStockBalance], goods: Mapping[uuid.UUID, Goods]
) -> dict[uuid.UUID, int]:
    """Rows of one release share its free pieces, so they are counted once."""
    unpicked: Counter[uuid.UUID] = Counter()
    for b in balances:
        if b.qc_release_id is not None and not blocked(b, goods):
            unpicked[b.qc_release_id] += b.on_hand_qty - b.picked_qty
    return {pk: max(min(qty, goods[pk].free), 0) for pk, qty in unpicked.items()}


# ------------------------------------------------------------------------------------------- shelf
@dataclass
class Shelf:
    """The goods of one serial in the store."""

    qty: int = 0  # may leave now
    releases: set[uuid.UUID] = field(default_factory=set)  # the releases of ``qty``
    blocked_by: set[str] = field(default_factory=set)  # what keeps the other goods here


def shelves(serial_ids: Iterable[uuid.UUID], *, goods_only: bool = False) -> dict[uuid.UUID, Shelf]:
    """``goods_only``: without the reasons of the order and the serial, which concern the whole line."""
    rows = list(
        FgStockBalance.objects.filter(
            serial__in=set(serial_ids), on_hand_qty__gt=0, qc_release__isnull=False
        ).select_related("location")
    )
    goods = store_goods(b.qc_release_id for b in rows)
    if goods_only:
        goods = {pk: goods_alone(g) for pk, g in goods.items()}
    out: dict[uuid.UUID, Shelf] = defaultdict(Shelf)
    of = {b.qc_release_id: b.serial_id for b in rows}
    for pk, qty in dispatchable_per_release(rows, goods).items():
        if qty:
            out[of[pk]].qty += qty
            out[of[pk]].releases.add(pk)
    for b in rows:
        out[b.serial_id].blocked_by |= set(blocked(b, goods))
    return out


# ------------------------------------------------------------------------------------------- shipment
PLANS: Final = (ShipmentState.DRAFT, ShipmentState.DOCUMENT_MATCHED, ShipmentState.PICKED)


@dataclass(frozen=True)
class Taken:
    """Goods chosen for a line: a pick, or what the pick command is asked for."""

    release_id: uuid.UUID
    quarantine: bool


@dataclass
class Judgement:
    """Per shipment line: every reason that keeps it here, and the releases its goods come from."""

    reasons: dict[uuid.UUID, list[str]] = field(default_factory=dict)
    releases: dict[uuid.UUID, set[uuid.UUID]] = field(default_factory=dict)


def living_picks(shipments: Iterable[DispatchShipment]) -> list[DispatchPick]:
    """In the order in which a departure posts them."""
    rows = DispatchPick.objects.filter(shipment_line__shipment__in=list(shipments), freed_at=None)
    return list(rows.select_related("location", "qc_release__grade").order_by("qc_release", "location", "pk"))


def _line_reasons(sl: DispatchShipmentLine) -> list[str]:
    """Order, serial and sales document; the goods are judged apart."""
    dl = sl.document_line
    facts = DispatchFacts(
        release_state="ACTIVE",
        grade_eligible=True,
        location_in_quarantine=False,
        serial_status=sl.serial.status,
        order_status=sl.order_line.order.status if sl.order_line.status == LineStatus.CONFIRMED else "",
        sales_document_state=dl.sales_document.state if dl else None,
        sales_document_fits=dl is not None
        and dl.serial_id == sl.serial_id
        and dl.sales_document.customer_id == sl.shipment.customer_id,
    )
    return [r.value for r in dispatch_refusals(facts)]


def judge(
    shipments: Iterable[DispatchShipment],
    planned: Mapping[uuid.UUID, int] | None = None,
    chosen: Mapping[uuid.UUID, list[Taken]] | None = None,
) -> Judgement:
    """Every line of these shipments. Goods that are picked, or ``chosen`` by the pick command, are judged one
    by one. For a plan without goods the store is asked whether it could give them. ``planned``: quantity of
    each serial in all plans, for shipments that are not picked."""
    given = {sh.pk: sh for sh in shipments}
    lines = list(
        DispatchShipmentLine.objects.filter(shipment__in=given)
        .select_related("shipment", "serial", "order_line__order", "document_line__sales_document")
        .order_by("shipment", "line_no")
    )
    taken: dict[uuid.UUID, list[Taken]] = defaultdict(list, chosen or {})
    for p in living_picks(given.values()):
        in_quarantine = p.location.kind == FgLocationKind.QUARANTINE
        taken[p.shipment_line_id].append(Taken(p.qc_release_id, in_quarantine))
    goods = store_goods(t.release_id for ts in taken.values() for t in ts)
    plans = [sl for sl in lines if sl.shipment.state in PLANS]
    store = shelves((sl.serial_id for sl in plans if not taken[sl.pk]), goods_only=True)
    left = deliveries(sl.serial_id for sl in plans)
    asked: Counter[tuple[uuid.UUID, uuid.UUID]] = Counter()
    for sl in plans:
        asked[sl.shipment_id, sl.serial_id] += sl.qty

    out = Judgement()
    for sl in lines:
        if sl.shipment.state not in PLANS:
            out.reasons[sl.pk] = [R9.STATE_NOT_ALLOWED.value]
            continue
        why, wanted = _line_reasons(sl), asked[sl.shipment_id, sl.serial_id]
        if taken[sl.pk]:
            for t in taken[sl.pk]:
                why += reasons(goods_alone(goods[t.release_id]), quarantine=t.quarantine)
            out.releases[sl.pk] = {t.release_id for t in taken[sl.pk]}
            too_many = left[sl.serial_id].quantities.outstanding < wanted
        else:
            shelf = store[sl.serial_id]
            if shelf.qty < wanted:
                why += [*sorted(shelf.blocked_by), R9.STOCK_NOT_AVAILABLE.value]
            out.releases[sl.pk] = shelf.releases
            too_many = planned is not None and planned[sl.serial_id] > sl.order_line.quantity
        if too_many:  # the order was lowered after the plan (C9-8)
            why.append(R9.SHIP_EXCEEDS_ORDER.value)
        out.reasons[sl.pk] = list(dict.fromkeys(why))
    return out


def without_rahkaran_receipt(release_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Releases with a standing receipt that has no Rahkaran number yet: a warning, never a block (DEC-107).
    Goods that came back have no receipt of ours."""
    sent_back = DispatchReturn.objects.filter(receipt=OuterRef("pk"))
    rows = FgReceipt.objects.filter(
        ~Exists(sent_back), qc_release__in=set(release_ids), erp_document_ref=None
    )
    return set(rows.values_list("qc_release_id", flat=True))
