"""The answers of the delivery to Commercial (``commercial.ports.DeliveryPort``).
``PlatformCoreConfig.ready`` connects them."""

from __future__ import annotations

import uuid
from collections.abc import Collection

from platform_core.authz.policy import Caller
from platform_core.commercial import ports
from platform_core.engine.uow import UnitOfWork

from .commands import Command
from .refusals import R9, refuse
from .services.closeout import deliveries, follow


class DeliveryOfCommercial:
    def refuse_below_shipped(self, serial_id: uuid.UUID, quantity: int, *, field: str) -> None:
        found = deliveries([serial_id]).get(serial_id)
        if found is not None and quantity < found.quantities.net_shipped:
            refuse(R9.QTY_BELOW_SHIPPED, field=field, detail="more pieces than that have left the factory")

    def quantity_changed(self, caller: Caller, uow: UnitOfWork, serial_ids: Collection[uuid.UUID]) -> None:
        """INV-09-07: a serial lowered to what has left is closed by the change, with the cause
        ORDER_QTY_CHANGED and the person who applied it."""
        cmd = Command(caller, uow, "applyChangeRequest")
        follow(cmd, serial_ids)
        cmd.settle()

    def shipped(self, serial_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
        found = deliveries(serial_ids)
        return {pk: d.quantities.net_shipped for pk, d in found.items() if d.quantities.net_shipped}


def connect() -> None:
    ports.connect(DeliveryOfCommercial())
