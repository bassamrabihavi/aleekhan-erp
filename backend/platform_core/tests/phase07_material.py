"""Material on the floor in tests: the warehouse reserves, issues and takes back through its own services
(PHASE_06), its events arrive through the dispatcher, Production counts and uses. Synthetic data only."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.db.models import DateTimeField, Func

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.context import Actor, RequestContext
from platform_core.integration import dispatcher
from platform_core.production import batches, materials, ports
from platform_core.production import models as m
from platform_core.production.start import Hold
from platform_core.warehouse import postings, separations
from platform_core.warehouse.models import MaterialReservation, SeparationLine, StockLedgerEntry

from . import phase06_world as w
from .phase07_floor import Doubles, as_owner, key
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN

WHY = "دلیل ساختگی آزمون"
D = Decimal


class StatementNow(Func):
    """The moment the warehouse writes: ``clock_timestamp()``."""

    function, template, output_field = "clock_timestamp", "%(function)s()", DateTimeField()


class MaterialPlant(Plant):
    """``needs``: quantity of each item in one piece. The order has ``quantity`` pieces."""

    def __init__(self, *needs: str, quantity: int = 6, facts: Any = CHAIN) -> None:
        self.items = [w.stock_material()[0] for _ in needs]
        super().__init__(facts, quantity, list(zip(self.items, needs, strict=True)))
        self.who, self.po = holder("warehouse_officer"), holder("planning_officer")
        self.bin = w.bin_()
        self.lots: dict[Any, Any] = {}

    # ---- the warehouse
    def stock(self, item: int = 0, qty: str = "100") -> Any:
        lot, _, _ = f6.received_lot(qty, self.bin, material=self.items[item], by=user())
        self.lots[item] = lot
        return lot

    def separate(self) -> Any:
        self.sep = separations.create_separation(self.po.caller, serial_id=self.serial.pk)
        separations.reserve_separation(self.who.caller, self.sep.pk)
        return self.sep

    def issue(self, item: int = 0, qty: str = "1", deliver: bool = True) -> Any:
        """The warehouse issues; the event arrives at once unless the test wants to wait."""
        res = MaterialReservation.objects.filter(
            separation=self.sep, material=self.items[item], state__in=("RESERVED", "PARTIALLY_ISSUED")
        ).first()
        assert res is not None
        done = separations.issue_separation(
            self.who.caller, self.sep.pk, items=[{"reservation_id": res.pk, "qty": qty}]
        )
        if not deliver:
            return done.entries[0]
        deliver_events()
        return m.ProductionMaterialReceipt.objects.get(stock_ledger_entry=done.entries[0])

    def more(self, item: int = 0, qty: str = "1", deliver: bool = True) -> Any:
        """More than the separation asked for, as the warehouse does for a shortage that is issued again."""
        lot, by = self.lots[item], self.who.user
        line = SeparationLine.objects.filter(separation=self.sep, material=self.items[item]).first()
        assert line is not None
        with as_owner():  # the line was issued in full already
            e = f6.issue(f6.reserve(line, lot, self.bin, qty, by), qty, by)
            StockLedgerEntry.objects.filter(pk=e.pk).update(occurred_at=StatementNow())
        if not deliver:
            return e
        materials.issued(RequestContext(Actor.system()), e.transaction_id)
        return m.ProductionMaterialReceipt.objects.get(stock_ledger_entry=e)

    def give_back(
        self, qty: str, item: int = 0, remnant: bool = False, deliver: bool = True
    ) -> StockLedgerEntry:
        done = postings.post_return(
            self.who.caller,
            lot_id=self.lots[item].pk,
            serial_id=self.serial.pk,
            qty_=qty,
            uom=self.items[item].base_uom_id,
            to_location_id=self.bin.pk,
            as_remnant=remnant,
            reason=WHY,
        )
        if deliver:
            deliver_events()
        entry: StockLedgerEntry = done.entries[0]
        return entry

    # ---- the floor
    def accept(self, r: Any, qty: str, *on: Any, **over: Any) -> m.ProductionMaterialReceipt:
        r.refresh_from_db()
        given: dict[str, Any] = {"accepted_qty": qty, "expected_version": r.row_version}
        given["work_batch_ids"] = [b.pk for b in on or (self.batch(),)]
        return materials.accept_issued_material(over.pop("caller", self.sup), r.pk, **{**given, **over})

    def use(self, r: Any, qty: str, kind: str = "USED", op: Any = None, **over: Any) -> m.MaterialConsumption:
        given: dict[str, Any] = {"qty": qty, "kind": kind, "idempotency_key": key(), "reason_code_id": None}
        given["batch_operation_id"] = (op or self.op("cut")).pk
        return materials.record_material_consumption(over.pop("caller", self.sup), r.pk, **{**given, **over})

    def ask_back(self, r: Any, qty: str, **over: Any) -> m.MaterialReturnRequest:
        given: dict[str, Any] = {"qty": qty, "as_remnant": False, "reason": WHY, "idempotency_key": key()}
        return materials.request_material_return(over.pop("caller", self.sup), r.pk, **{**given, **over})

    def measure(self, *items: int, group: str = "LEATHER") -> None:
        for i in items:
            m.MeasuredMaterial.objects.create(material=self.items[i], material_group=group, reason=WHY)

    def left(self, r: Any) -> Decimal:
        return materials.left([r.pk])[r.pk]


def deliver_events() -> None:
    stats = dispatcher.drain()
    assert not stats.failed and not stats.dead_lettered, stats


def waste_reason() -> m.ProductionReasonCode:
    return f7.reason("MATERIAL_WASTE")


def balances(rows: Iterable[m.ProductionMaterialReceipt]) -> dict[Any, Decimal]:
    return materials.left([r.pk for r in rows])


def real_material(d: Doubles) -> ports.Ports:
    """The doubles of Quality and finished goods, and the real material. Quality holds no lot by itself."""
    d.lot_holds = defaultdict(lambda: Hold.CLEAR, d.lot_holds)
    return ports.Ports(quality=d, finished_goods=d, material=materials.OwnMaterial())


def sql(text: str, *params: Any) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(text, params)
        return list(cur.fetchall()) if cur.description else []


@pytest.fixture
def floor(doubles: Doubles) -> Any:
    """Two items, 2 and 0.5 per piece, an order of 6 pieces in one batch; the first item is measured.
    Everything lies in the warehouse, nothing was issued."""
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("2", "0.5")
        p.running(6)
        p.stock(0)
        p.stock(1)
        p.separate()
        p.measure(0)
        yield p


def more_batches(p: MaterialPlant, n: int) -> m.WorkBatch:
    return batches.create_batch(p.sup, p.order.pk, planned_qty=n, line_id=p.line.pk, idempotency_key=key())
