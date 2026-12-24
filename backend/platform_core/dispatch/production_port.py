"""The answers of finished goods to Production (``production.ports.FinishedGoodsPort``).
``PlatformCoreConfig.ready`` connects them."""

from __future__ import annotations

import uuid
from typing import Final

from platform_core.production import ports

from .delivery_models import DispatchReturn

RIGHTS: Final = ports.ReceiptRights(receive="fg.receipt.post", reverse="fg.receipt.return")


class FinishedGoodsOfProduction:
    @property
    def receipt_rights(self) -> ports.ReceiptRights:
        return RIGHTS

    def customer_return(self, return_id: uuid.UUID) -> ports.CustomerReturn | None:
        """Goods of a shipment that came back **and were counted**: the quantity is what the store found. A
        wrong receipt and a wrong grade are no customer return; Production knows them by other sources."""
        found = DispatchReturn.objects.filter(
            pk=return_id, shipment_line__isnull=False, counted_qty__gt=0
        ).first()
        if found is None or found.counted_qty is None:
            return None
        return ports.CustomerReturn(found.pk, found.serial_id, found.counted_qty)


def connect() -> None:
    ports.connect(finished_goods=FinishedGoodsOfProduction())
