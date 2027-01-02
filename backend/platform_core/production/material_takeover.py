"""Deliveries the warehouse issued before Production listened to its events (REV-2145), or whose event was
given up. Each gets the receipt its event would have made (:func:`materials.issued`), so that it can be
counted. Nothing here touches stock or a count, and a second run finds nothing to do. What waits for an event
that is still on its way is left to that event.

Run by ``manage.py take_over_material_issues`` on the server console; the named user is an active
``owner_admin`` or ``it_ops``, and the run is audited under his name with the reason."""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Final

from django.db.models import CharField, Exists, OuterRef, QuerySet
from django.db.models.functions import Cast

from platform_core.authz.policy import OWNER_ROLE, holds_role
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AccessDenied
from platform_core.engine.uow import unit_of_work
from platform_core.identity.models import User, UserStatus
from platform_core.models import DeliveryStatus, OutboxEvent
from platform_core.warehouse.models import LedgerKind, StockLedgerEntry

from .materials import issued
from .models import ProductionMaterialReceipt, WorkOrder
from .p7common import reason7

ISSUED: Final = "warehouse.stock_transaction.issued"
ALLOWED_ROLES: Final = (OWNER_ROLE, "it_ops")
ON_THE_WAY: Final = (DeliveryStatus.PENDING, DeliveryStatus.FAILED, DeliveryStatus.DISPATCHED)


@dataclass(frozen=True)
class TakeOver:
    """ISSUE entries without a receipt, by the order of their serial. ``on_the_way``: their event comes by
    itself and they are not taken over. ``made``: receipts of this run, 0 for a dry run."""

    open_order: int
    closed_order: int  # nobody counts for it unless it is opened again
    no_order: int  # the order is not released yet
    on_the_way: int
    made: int = 0

    @property
    def to_take_over(self) -> int:
        return self.open_order + self.closed_order + self.no_order

    def as_dict(self) -> dict[str, int]:
        return {
            "to_take_over": self.to_take_over,
            "open_order": self.open_order,
            "closed_order": self.closed_order,
            "no_order": self.no_order,
            "on_the_way": self.on_the_way,
            "made": self.made,
        }


def _missing(*, on_the_way: bool, using: str = "default") -> QuerySet[StockLedgerEntry]:
    have = ProductionMaterialReceipt.objects.using(using).filter(stock_ledger_entry=OuterRef("pk"))
    coming = OutboxEvent.objects.using(using).filter(
        event_type=ISSUED,
        aggregate_id=Cast(OuterRef("transaction_id"), CharField()),
        delivery_status__in=ON_THE_WAY,
    )
    event = Exists(coming) if on_the_way else ~Exists(coming)
    return StockLedgerEntry.objects.using(using).filter(~Exists(have), event, kind=LedgerKind.ISSUE)


def look(*, using: str = "default") -> TakeOver:
    """What a run would do; plain SELECTs."""
    serials = _missing(on_the_way=False, using=using).values_list("serial_id", flat=True)
    orders = WorkOrder.objects.using(using).filter(serial_id__in=serials).exclude(status="CANCELLED")
    status = dict(orders.values_list("serial_id", "status"))
    n = Counter(
        "no_order" if s not in status else "closed_order" if status[s] == "CLOSED" else "open_order"
        for s in serials
        if s is not None
    )
    coming = _missing(on_the_way=True, using=using).count()
    return TakeOver(n["open_order"], n["closed_order"], n["no_order"], coming)


def take_over(*, username: str, reason: str) -> TakeOver:
    """One unit of work per transaction of the warehouse: a run that is broken off keeps what it did, and the
    next one goes on."""
    why = reason7(reason)
    user = User.objects.filter(username=username, status=UserStatus.ACTIVE).first()
    if user is None or not any(holds_role(user.pk, r) for r in ALLOWED_ROLES):
        raise AccessDenied(f"taking over deliveries needs an active role in: {', '.join(ALLOWED_ROLES)}")
    before, made = look(), 0
    run = uuid.uuid4()
    ctx = RequestContext(Actor.user(user.pk), request_id=run, network_zone="INTERNAL")
    todo = _missing(on_the_way=False).order_by("occurred_at", "pk").values_list("transaction_id", flat=True)
    for transaction_id in dict.fromkeys(todo):
        made += len(issued(ctx, transaction_id, tell=False))
    done = TakeOver(before.open_order, before.closed_order, before.no_order, before.on_the_way, made)
    with unit_of_work(ctx, require_event=False) as uow:
        uow.audit(
            action="production.material.take_over",
            resource_type="production.material",
            resource_id=str(run),
            after=done.as_dict(),
            reason=why,
        )
    return done


def health_reasons(h: TakeOver) -> list[str]:
    """For ``job_status``: ``MATERIAL_DELIVERY_MISSING`` (warn), an issue whose delivery Production never got.
    It stops the closing of its order and cannot be counted."""
    return ["MATERIAL_DELIVERY_MISSING"] if h.open_order or h.no_order else []
