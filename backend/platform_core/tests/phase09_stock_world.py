"""Synthetic stock side of the 09.3 engine tests (not a test module). Every value is SYNTHETIC. The goods
come from the PHASE_07 / 08 builders; receipts go through the real ports of Production and Quality."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest

from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.production_port import FinishedGoodsOfProduction
from platform_core.dispatch.services import counts, receipts, stock
from platform_core.dispatch.stock_models import FgCount, FgReceipt, FgReceiptDiscrepancy
from platform_core.production import ports
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.quality.production_port import QualityOfProduction

from .phase09_world import NOTE, World, grant, permission, seed_permissions

DECIDE = "quality.qc_disposition.decide"
STOCK_COMMANDS: dict[str, Callable[..., Outcome]] = {
    "postFgReceipt": receipts.post_receipt,
    "matchReceiptDocument": receipts.match_receipt_document,
    "resolveFgDiscrepancy": receipts.resolve_discrepancy,
    "moveFgStock": stock.move_stock,
    "issueBlockedStock": stock.issue_blocked_stock,
    "startFgCount": counts.start_count,
    "recordFgCountLine": counts.record_count_line,
    "submitFgCount": counts.submit_count,
    "approveFgCount": counts.approve_count,
    "rejectFgCount": counts.reject_count,
}


@pytest.fixture
def store_port() -> Iterator[None]:
    """The real port of the store beside the real port of Quality, as after the integration."""
    given = ports.Ports(quality=QualityOfProduction(), finished_goods=FinishedGoodsOfProduction())
    with ports.connected(given):
        yield


class Shop(World):
    """Ten released pieces ``rec`` of one batch of 20, storages ``a`` and ``b``, quarantine ``q``. ``wm2`` a
    second warehouse manager, ``wq`` a warehouse officer who may also decide for Quality (the only one who
    can issue blocked goods today), ``all`` officer and manager."""

    def __init__(self, qty: int = 10, **goods: Any) -> None:
        super().__init__()
        self.wm2, self.wq = holder("warehouse_manager"), holder("warehouse_officer", "quality_manager")
        self.all = holder("warehouse_officer", "warehouse_manager")
        self.goods = f9.shippable(p8.Goods(**goods))
        self.rec: QualityReleaseRecord = self.release(qty)
        self.a, self.b, self.q = f9.location(), f9.location(), f9.location(kind="QUARANTINE")

    def release(self, qty: int, grade: str = "A+", *, pack: bool = True) -> QualityReleaseRecord:
        """Released by QC and booked by Production; ``pack=False``: not given by the last operation yet."""
        rec = self.goods.released(qty, grade)
        assert rec.disposition is not None
        self.goods.tell(rec.disposition, pack=pack)
        return rec

    # --- short forms, each through the engine
    def receive(
        self, qty: int, who: Who | None = None, *, final: bool = False, rec: Any = None, loc: Any = None
    ) -> FgReceipt:
        out = self.call(
            receipts.post_receipt, who or self.wo, **self.receipt(qty, final=final, rec=rec, loc=loc)
        )
        return FgReceipt.objects.get(pk=out.id)

    def receipt(self, qty: int, *, final: bool = False, rec: Any = None, loc: Any = None) -> dict[str, Any]:
        return {
            "qc_release_id": (rec or self.rec).pk,
            "counted_qty": qty,
            "location_id": (loc or self.a).pk,
            "final_count": final,
        }

    def moving(self, qty: int, src: FgLocation, dst: FgLocation, **over: Any) -> dict[str, Any]:
        return {
            "serial_id": self.rec.serial_id,
            "qc_release_id": self.rec.pk,
            "from_location_id": src.pk,
            "to_location_id": dst.pk,
            "qty": qty,
            "reason": NOTE,
            **over,
        }

    def move(self, qty: int, src: FgLocation, dst: FgLocation) -> Outcome:
        return self.call(stock.move_stock, self.wo, **self.moving(qty, src, dst))

    def line(self, qty: int, rec: Any = None) -> dict[str, Any]:
        rec = rec or self.rec
        return {"serial_id": rec.serial_id, "qc_release_id": rec.pk, "counted_qty": qty}

    def count(self, loc: FgLocation | None = None) -> FgCount:
        out = self.call(counts.start_count, self.wo, location_id=(loc or self.a).pk)
        return FgCount.objects.get(pk=out.id)

    def counted(self, qty: int, loc: FgLocation | None = None) -> FgCount:
        """A submitted count of ``rec``: started by ``wo``, counted and submitted by ``wo2``."""
        c = self.count(loc)
        self.call(counts.record_count_line, self.wo2, c, **self.line(qty))
        c.refresh_from_db()
        self.call(counts.submit_count, self.wo2, c)
        c.refresh_from_db()
        return c

    def correct_stock(self, qty: int, loc: FgLocation | None = None) -> FgCount:
        """The whole count, approved by the manager."""
        c = self.counted(qty, loc)
        self.call(counts.approve_count, self.wm, c, reason=NOTE)
        c.refresh_from_db()
        return c

    def short(self, qty: int = 7) -> FgReceiptDiscrepancy:
        self.receive(qty, final=True)
        return FgReceiptDiscrepancy.objects.get(qc_release=self.rec)

    def on_hand(self, loc: FgLocation, rec: Any = None) -> int:
        return f9.on_hand(rec or self.rec, loc)


def shop(**kw: Any) -> Shop:
    seed_permissions()
    # planned by PHASE_08 and not seeded yet: Production asks for it when blocked goods are handed over
    permission(DECIDE)
    grant({DECIDE: ["quality_manager"]})
    return Shop(**kw)
