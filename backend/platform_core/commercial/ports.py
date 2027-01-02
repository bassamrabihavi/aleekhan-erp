"""What Commercial asks of the delivery (PHASE_09), whose modules it never imports.
``PlatformCoreConfig.ready`` connects the one port (``dispatch.commercial_port``)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from typing import Protocol

from platform_core.authz.policy import Caller
from platform_core.engine.errors import EngineContractError
from platform_core.engine.uow import UnitOfWork


class DeliveryPort(Protocol):
    def refuse_below_shipped(self, serial_id: uuid.UUID, quantity: int, *, field: str) -> None:
        """Refuse (QTY_BELOW_SHIPPED) a quantity below the pieces that have left and are not owed again.
        The caller holds the order."""

    def quantity_changed(self, caller: Caller, uow: UnitOfWork, serial_ids: Collection[uuid.UUID]) -> None:
        """The ordered quantity of these serials is new: the delivery closes or opens again, in this
        transaction and in the name of the caller. The caller holds the order and its lines."""

    def shipped(self, serial_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Pieces of each serial that have left and are not owed again; serials without any are left out."""


_delivery: DeliveryPort | None = None


def connect(port: DeliveryPort) -> None:
    global _delivery
    _delivery = port


def delivery() -> DeliveryPort:
    if _delivery is None:
        raise EngineContractError("the delivery port of Commercial is not connected")
    return _delivery
