"""Synthetic delivery side of the 09.3 engine tests (not a test module). Every value is SYNTHETIC. Goods come
from the PHASE_07 / 08 builders, everything of the store and the delivery goes through its commands, and QC
decides on returns through the services of PHASE_08."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from django.db.models import Sum

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.delivery_models import DispatchReturn, DispatchSerialCloseout
from platform_core.dispatch.models import DispatchShipment, FgLocation
from platform_core.dispatch.services import deliveries, delivery_reads, returns, shipments
from platform_core.dispatch.stock_models import FgStockBalance, FgStockLedgerEntry
from platform_core.engine.context import db_now
from platform_core.engineering.models import TechnicalPackage
from platform_core.quality import product_models as q
from platform_core.quality.services import inspections
from platform_core.quality.services import returns as quality_returns

from . import phase08_world
from .phase08_product_world import Plant
from .phase09_stock_world import Shop
from .phase09_world import NOTE, pairs, seed_permissions

DELIVERY_COMMANDS: dict[str, Callable[..., Outcome]] = {
    "pickShipment": deliveries.pick_shipment,
    "dispatchShipment": deliveries.dispatch_shipment,
    "confirmCustomerReceipt": deliveries.confirm_customer_receipt,
    "correctCustomerReceipt": deliveries.correct_customer_receipt,
    "reconcileShipment": deliveries.reconcile_shipment,
    "returnFgReceipt": returns.return_receipt,
    "returnWronglyGradedStock": returns.return_wrongly_graded_stock,
    "authorizeReturn": returns.authorize_return,
    "receiveReturn": returns.receive_return,
    "closeReturn": returns.close_return,
    "cancelReturn": returns.cancel_return,
}
DELIVERY_READS: dict[str, Callable[..., Any]] = {
    "listReturns": delivery_reads.list_returns,
    "getReturn": delivery_reads.get_return,
    "getSerialCloseout": delivery_reads.get_serial_closeout,
    "getDispatchSummary": delivery_reads.get_dispatch_summary,
}
DUE = dt.date(2030, 3, 15)
Part = tuple[str, int, Any]  # outcome, quantity, release the pieces left with


class Depot(Shop):
    """Ten pieces are ordered, ten of ``rec`` lie in ``a``. ``run`` is ``do`` (the proofs of ``World.do``) or
    ``call``."""

    def __init__(self, stored: int = 10, **goods: Any) -> None:
        self.quality = phase08_world.World()
        super().__init__(**goods)
        if stored:
            self.receive(stored)
        self.ln = self.goods.line
        self.plant = Plant(self.quality, self.goods)

    # --- departure
    def plan(self, qty: int, dl: Any = None, line: Any = None) -> DispatchShipment:
        """Matched with its sales document."""
        line = line or self.ln
        sh = self.shipment((line, qty))
        dl = dl or self.document(line, qty)
        self.call(shipments.match_shipment_document, self.wo, sh, lines=pairs(sh, dl))
        sh.refresh_from_db()
        return sh

    def goods_for(self, sh: DispatchShipment, *picks: tuple[Any, FgLocation, int]) -> list[dict[str, Any]]:
        """The pick request of a shipment of one line."""
        (sl,) = f9.sh_lines(sh)
        chosen = picks or ((self.rec, self.a, sl.qty),)
        rows = [{"qc_release_id": rec.pk, "location_id": loc.pk, "qty": n} for rec, loc, n in chosen]
        return [{"shipment_line_id": sl.pk, "picks": rows}]

    def pick(self, sh: DispatchShipment, *picks: tuple[Any, FgLocation, int], who: Who | None = None) -> Any:
        self.call(deliveries.pick_shipment, who or self.wo, sh, lines=self.goods_for(sh, *picks))
        sh.refresh_from_db()
        return sh

    def depart(self, sh: DispatchShipment, who: Who | None = None, **kw: Any) -> DispatchShipment:
        kw.setdefault("left_at", db_now().isoformat())
        self.call(deliveries.dispatch_shipment, who or self.wo, sh, **kw)
        sh.refresh_from_db()
        return sh

    def gone(self, qty: int, dl: Any = None, *picks: tuple[Any, FgLocation, int]) -> DispatchShipment:
        """From the plan to the departure."""
        return self.depart(self.pick(self.plan(qty, dl), *picks))

    # --- delivery
    def said(
        self, sh: DispatchShipment, received: int = 0, refused: int = 0, lost: int = 0
    ) -> dict[str, Any]:
        """The totals of a shipment of one line."""
        (sl,) = f9.sh_lines(sh)
        row = {"shipment_line_id": sl.pk, "received_qty": received, "refused_qty": refused, "lost_qty": lost}
        return {"received_on": self.today(), "lines": [row]}

    @staticmethod
    def today() -> str:
        return db_now().astimezone(deliveries.TEHRAN).date().isoformat()

    def deliver(self, sh: DispatchShipment, *totals: int, who: Who | None = None, **kw: Any) -> Any:
        given = {**self.said(sh, *totals), **kw}
        out = self.call(deliveries.confirm_customer_receipt, who or self.co, sh, **given)
        sh.refresh_from_db()
        return out

    def correct(self, sh: DispatchShipment, *totals: int, who: Who | None = None, **kw: Any) -> Any:
        given = {**self.said(sh, *totals), "reason": NOTE, **kw}
        out = self.call(deliveries.correct_customer_receipt, who or self.wm, sh, **given)
        sh.refresh_from_db()
        return out

    def reconcile(self, sh: DispatchShipment) -> Any:
        out = self.call(deliveries.reconcile_shipment, self.wm, sh)
        sh.refresh_from_db()
        return out

    # --- returns
    def asked(self, sh: DispatchShipment, qty: int, origin: str = "AFTER_ACCEPTANCE") -> dict[str, Any]:
        (sl,) = f9.sh_lines(sh)
        return {"shipment_line_id": sl.pk, "origin": origin, "qty": qty, "reason": NOTE}

    def back(self, sh: DispatchShipment, qty: int, origin: str = "AFTER_ACCEPTANCE") -> DispatchReturn:
        out = self.call(returns.authorize_return, self.co, **self.asked(sh, qty, origin))
        sh.refresh_from_db()
        return DispatchReturn.objects.get(pk=out.id)

    def refusal(self) -> DispatchReturn:
        """The newest return that the system opened itself."""
        return DispatchReturn.objects.filter(origin="REFUSED").latest("created_at")

    def count_in(self, r: DispatchReturn, qty: int, who: Who | None = None) -> DispatchReturn:
        self.call(returns.receive_return, who or self.wo2, r, counted_qty=qty, location_id=self.q.pk)
        r.refresh_from_db()
        return r

    def judged(self, r: DispatchReturn, *parts: Part) -> list[dict[str, Any]]:
        """QC inspects and decides; the answer is what the store has to post."""
        self.inspected(r)
        return self.decided(r, *parts)

    def inspected(self, r: DispatchReturn) -> None:
        w8, plant = self.quality, self.plant
        req = q.QualityReturnReinspection.objects.get(return_id=r.pk)
        assert self.goods.spec is not None
        out = w8.call(
            inspections.start_return_inspection,
            w8.m,
            return_reinspection_id=req.pk,
            spec_revision_id=self.goods.spec.pk,
        )
        i = q.QualityInspection.objects.get(pk=out.id)
        plant.answer(i)
        w8.call(inspections.submit_inspection, w8.m, i, inspected_quantity=r.counted_qty, note=f8.NOTE)

    def decided(self, r: DispatchReturn, *parts: Part) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for kind, n, rec in parts:
            row: dict[str, Any] = {"outcome": kind, "quantity": n, "original_release_record_id": rec.pk}
            if kind == "RELEASED":
                row["grade_id"] = rec.grade_id
                row["deviation_permit_id"] = rec.deviation_permit_id
            if kind == "SCRAP":
                row["scrap_confirmed"] = True
            rows.append(row)
        req = q.QualityReturnReinspection.objects.get(return_id=r.pk)
        w8 = self.quality
        w8.call(quality_returns.decide_return, w8.a, req, parts=rows, note=f8.NOTE)
        return self.outcomes(r)

    def outcomes(self, r: DispatchReturn, place: FgLocation | None = None) -> list[dict[str, Any]]:
        """The close request, read from the return as a person does."""
        return [
            {**p, "to_location_id": (place or self.a).pk if p["disposition"] == "RELEASED" else None}
            for p in delivery_reads.get_return(self.wo.caller, r.pk)["decided_parts"]
        ]

    def close(self, r: DispatchReturn, who: Who | None = None, **kw: Any) -> DispatchReturn:
        self.call(returns.close_return, who or self.wo, r, **{"outcomes": self.outcomes(r), **kw})
        r.refresh_from_db()
        return r

    def send_back(self, receipt: Any, who: Who | None = None) -> DispatchReturn:
        out = self.call(returns.return_receipt, who or self.wm, receipt, reason=NOTE)
        return DispatchReturn.objects.get(pk=out.id)

    def new_release(self, r: DispatchReturn) -> q.QualityReleaseRecord:
        return q.QualityReleaseRecord.objects.get(customer_return_id=r.pk)

    # --- what is true now
    def quantities(self) -> tuple[int, int, int, int]:
        """In transit, delivered, outstanding, open returns: through the read."""
        got = delivery_reads.get_serial_closeout(self.wo.caller, self.rec.serial_id)
        n = got["quantities"]
        assert n["net_shipped_qty"] == n["in_transit_qty"] + n["delivered_qty"]
        return n["in_transit_qty"], n["delivered_qty"], n["outstanding_qty"], got["open_returns"]

    def history(self) -> list[tuple[str, str]]:
        rows = DispatchSerialCloseout.objects.filter(serial=self.rec.serial_id).order_by("seq")
        return list(rows.values_list("action", "cause"))

    def balances_are_exact(self) -> None:
        for b in FgStockBalance.objects.all():
            if b.qc_release_id:  # RETURN_RELEASED names the new release, but leaves the place of the return
                mine = FgStockLedgerEntry.objects.filter(qc_release=b.qc_release_id)
                out = mine.exclude(kind="RETURN_RELEASED")
            else:
                mine = FgStockLedgerEntry.objects.filter(goods_return=b.goods_return_id, kind="RETURN_IN")
                out = FgStockLedgerEntry.objects.filter(goods_return=b.goods_return_id).exclude(
                    kind="RECEIPT_RETURN"
                )
            into = mine.filter(to_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
            gone = out.filter(from_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
            assert b.on_hand_qty == into - gone >= b.picked_qty >= 0


def depot(**kw: Any) -> Depot:
    phase08_world.seed_permissions()  # one role with every quality permission
    seed_permissions()
    return Depot(**kw)


def ordered(n: int, *, customer: Any = None, one_product: bool = False) -> list[CustomerOrderLine]:
    """``n`` confirmed lines of 10 of one order, each with a style (and so a package) of its own; of one
    product each, or all of the same one."""
    maker = user()
    o = f2.order(customer or f2.customer(), maker, required_quality_requirement="A+")
    first = f2.styled() if one_product else None
    for no in range(1, n + 1):
        *_chain, style, revision = f2.styled() if first is None else first
        if first is not None and no > 1:
            style = f2.style(first[2], first[1], style_no=f"{no:04d}")
            revision = f2.style_revision(style)
        f2.line(o, style, revision, line_no=no, requested_due_date=DUE)
    CustomerOrder.objects.filter(pk=o.pk).update(status="VALIDATED")
    f2.confirm_order(o.pk, user())
    found = CustomerOrderLine.objects.select_related("order", "serial__style_revision").filter(order=o)
    return list(found.order_by("line_no"))


def with_package(ln: CustomerOrderLine) -> tuple[CustomerOrderLine, TechnicalPackage]:
    assert ln.serial is not None
    return ln, f6.released_package(ln.serial.style_revision, user(), user())


def second_goods(w: Depot, ln: CustomerOrderLine) -> tuple[q.QualityReleaseRecord, FgLocation]:
    """Ten pieces of another line of the same order wait in a place of their own."""
    goods = p8.Goods(grades=w.goods.grades, ordered=with_package(ln), standard=False)
    goods.spec = w.goods.spec  # one standard of the customer for both products
    return f9.in_store(f9.shippable(goods), goods.released(10))
