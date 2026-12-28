"""The delivery state of a serial and of its order (09.6; DEC-020, C9-6, C9-14).

:func:`set_delivery_status` is the one door for PHASE_09. Nobody takes these steps by hand:

* serial: ``IN_PRODUCTION -> PARTIALLY_DELIVERED``, ``-> DELIVERED -> CLOSED`` and
  ``CLOSED -> PARTIALLY_DELIVERED`` (``product_identity.serials.move_delivery_status``);
* order: ``PARTIAL_FULFILLED`` once anything of it has left, ``FULFILLED`` while every live line is closed. A
  cancelled line does not count. The order is not CLOSED by the system: nobody has decided who closes it. A
  held order keeps its hold; :func:`follow_order` looks again when it is resumed.

A line has no delivery state of its own: that of its serial is the state of the line.

The database proves both (0909): a step that the quantities do not support is refused at once, and a command
that forgets a step is refused at its commit."""

from __future__ import annotations

import uuid

from django.db import connections

from platform_core.engine.dbrules import db_rules
from platform_core.engine.uow import UnitOfWork
from platform_core.product_identity.serials import move_delivery_status

from .models import CustomerOrder, CustomerOrderLine, OrderStatus
from .orders import RESOURCE, assert_order_transition

DELIVERY_EVENT = "commercial.order.delivery_status_changed"


def set_delivery_status(uow: UnitOfWork, serial_id: uuid.UUID, status: str) -> None:
    """``status``: ``PARTIALLY_DELIVERED`` or ``CLOSED``, what the quantities of the serial say. Called at the
    end of every command that may change them; when nothing changes nothing is written. No permission of its
    own: the command has checked its own. Lock order: order, (order line: the caller), serial."""
    order_id = (
        CustomerOrderLine.objects.using(uow.using).values_list("order_id", flat=True).get(serial=serial_id)
    )
    order = CustomerOrder.objects.using(uow.using).select_for_update(no_key=True).get(pk=order_id)
    with db_rules(uow.using):
        move_delivery_status(uow, serial_id, status)
    follow_order(uow, order)


def follow_order(uow: UnitOfWork, order: CustomerOrder) -> bool:
    """The state that the serials give to the order; the caller holds it. ``False`` = nothing to write."""
    if order.status == OrderStatus.ON_HOLD:
        return False
    with connections[uow.using].cursor() as cur:
        cur.execute("SELECT public.phase09_order_delivery(%s)", [order.pk])
        target = cur.fetchone()[0]
    if target is None or target == order.status:
        return False
    assert_order_transition(order, target)
    before = order.status
    with db_rules(uow.using):
        CustomerOrder.objects.using(uow.using).filter(pk=order.pk).update(
            status=target, updated_by_id=uow.ctx.actor.actor_id
        )
    order.refresh_from_db(using=uow.using)
    uow.audit(
        action="commercial.order.delivery_status",
        resource_type=RESOURCE,
        resource_id=str(order.pk),
        resource_version=order.row_version,
        before={"status": before},
        after={"status": order.status},
    )
    uow.emit(
        event_type=DELIVERY_EVENT,
        aggregate_type=RESOURCE,
        aggregate_id=str(order.pk),
        aggregate_version=order.row_version,
        payload={"id": str(order.pk), "status": order.status, "version": order.current_version},
    )
    return True
