"""The one way a test of PHASE_07 takes a receipt of finished goods back.

PHASE_09 lets no reversal commit without the return that brings its goods to QC
(``trg_dispatch_return_follows_reversal``, INV-09-13). Its builder ``send_receipt_back`` writes the return of
a receipt of the store (``FgReceipt``). The receipts here are only Production's side of one: they name a
made-up release and no ``FgReceipt``, and a return cannot name what does not exist. They go back with
``unreceived_alone``, PHASE_09's TEST-ONLY way for a reversal that stands alone. Without PHASE_09 nothing is
added."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from importlib import import_module
from importlib.util import find_spec
from types import SimpleNamespace

from .phase07_floor import settle

PHASE09 = "platform_core.devtools.phase09_factories"


def taken_back[T](act: Callable[[], T], receipt_id: uuid.UUID | None = None) -> T:
    """Runs ``act``, which writes the reversal of one receipt (or of none, then it only runs)."""
    if find_spec(PHASE09) is None:
        return act()
    out: list[T] = []

    def unreceive(_: uuid.UUID | None) -> None:
        out.append(act())
        settle()  # their builder alters the table next, which waits for no trigger

    import_module(PHASE09).unreceived_alone(SimpleNamespace(unreceive=unreceive), receipt_id)
    return out[0]
