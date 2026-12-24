"""The answers of finished goods to Production (``production.ports.FinishedGoodsPort``).

NOT CONNECTED at start-up yet: a test of PHASE_08 with two cases
(``test_refused_goods_for_rework_wait_for_the_port_of_phase_09``) expects that nobody answers. The integration
calls :func:`connect` in ``PlatformCoreConfig.ready`` and changes that test. Until then a receipt is refused
with INTERFACE_NOT_CONNECTED and nothing is written."""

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
