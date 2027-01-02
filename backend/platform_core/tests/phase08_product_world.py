"""Synthetic product part of the PHASE_08 engine tests (not a test module). Every value is SYNTHETIC.

:class:`Plant` is one work order of :class:`~platform_core.devtools.phase08_product_factories.Goods` driven
by the **services** of Quality, with Production as its real port (``quality.production_port``). The store
(PHASE_09) is only what its guards ask for: :func:`receive` writes its receipt, :func:`unreceive` the return
that belongs to the reversal. :class:`Store` answers Production for it."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from django.db import transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.dispatch.stock_models import FgReceipt
from platform_core.engine.context import db_now
from platform_core.production import interfaces as production
from platform_core.production import ports
from platform_core.production.models import QcSubmission
from platform_core.quality import ports as store_ports
from platform_core.quality import product_models as q
from platform_core.quality.production_port import QualityOfProduction
from platform_core.quality.services import dispositions, goods, holds, inspections, returns

from .phase07_floor import Doubles
from .phase08_world import NOTE, World

Part = tuple[str, str, int, str | None]  # kind, source, quantity, grade code


def file_for(who: Who) -> list[uuid.UUID]:
    return [f8.clean_file(who.user).pk]


class Plant:
    """``w.m`` inspects, ``w.a`` decides, ``w.a2`` is another quality manager."""

    def __init__(self, w: World, goods: p.Goods | None = None, **kw: Any) -> None:
        self.w, self.g = w, goods or p.Goods(**kw)
        self.case: uuid.UUID | None = None  # the open case that every line names

    def open_case(self, **over: Any) -> uuid.UUID:
        self.case = f8.ncr(self.g.serial, **over).pk
        return self.case

    def inspect(
        self,
        sub: QcSubmission,
        qty: int | None = None,
        *,
        answered: bool = True,
        by: Who | None = None,
        **kw: Any,
    ) -> q.QualityInspection:
        """Started, answered with conforming values and submitted."""
        w, by = self.w, by or self.w.m
        spec = None if self.g.spec is None else self.g.spec.pk
        i = self.start(sub, by, spec_revision_id=spec, **kw)
        if answered and spec:
            self.answer(i, by)
        n = qty if qty is not None else sum(goods_open(sub))
        w.call(inspections.submit_inspection, by, i, inspected_quantity=n, note=NOTE)
        i.refresh_from_db()
        return i

    def start(self, sub: QcSubmission, by: Who | None = None, **kw: Any) -> q.QualityInspection:
        kw.setdefault("spec_revision_id", None if self.g.spec is None else self.g.spec.pk)
        out = self.w.call(inspections.start_product_inspection, by or self.w.m, qc_submission_id=sub.pk, **kw)
        return q.QualityInspection.objects.get(pk=out.id)

    def answer(self, i: q.QualityInspection, by: Who | None = None, **over: Any) -> None:
        """One conforming value for each of the three characteristics of the synthetic standard."""
        values: list[dict[str, Any]] = [{"value": "2.0"}, {"visual_result": "CONFORMING"}, {"value": "1"}]
        for no, row in enumerate(values, 1):
            self.w.call(
                inspections.record_measurement, by or self.w.m, i, characteristic_no=no, sample_no=1, **row
            )
        i.refresh_from_db()

    def lines(self, *parts: Part, permit: Any = None) -> list[dict[str, Any]]:
        out = []
        for kind, source, qty, code in parts:
            row: dict[str, Any] = {"kind": kind, "source": source, "quantity": qty}
            if code:
                row["grade_id"] = self.g.grades[code].pk
                if permit is not None and code == permit.accepted_grade.code:
                    row["deviation_permit_id"] = permit.pk
            if self.case is not None:
                row["ncr_id"] = self.case
            out.append(row)
        return out

    def decide(
        self, i: q.QualityInspection, *parts: Part, by: Who | None = None, permit: Any = None
    ) -> q.QualityDisposition:
        out = self.w.call(
            dispositions.decide, by or self.w.a, i, lines=self.lines(*parts, permit=permit), note=NOTE
        )
        return q.QualityDisposition.objects.get(pk=out.related["disposition_id"])

    def reverse(self, d: q.QualityDisposition, by: Who | None = None) -> Any:
        by = by or self.w.a
        d.inspection.refresh_from_db()
        at = d.inspection.row_version
        files = file_for(by)
        return self.w.call(
            dispositions.reverse,
            by,
            d,
            reason=NOTE,
            evidence_document_revision_ids=files,
            expected_version=at,
        )

    def released(self, qty: int = 10, code: str = "A+", permit: Any = None) -> q.QualityReleaseRecord:
        i = self.inspect(self.g.submission(qty))
        d = self.decide(i, ("RELEASED", "UNDECIDED", qty, code), permit=permit)
        return q.QualityReleaseRecord.objects.get(disposition=d)

    def hold(self, r: q.QualityReleaseRecord, by: Who | None = None) -> q.QualityProductHold:
        out = self.w.call(holds.apply_hold, by or self.w.o, release_record_id=r.pk, reason=NOTE)
        r.refresh_from_db()
        return q.QualityProductHold.objects.get(pk=out.id)

    # --- what PHASE_09 will do
    def came_back(
        self,
        records: list[q.QualityReleaseRecord],
        qty: int,
        origin: str = "REFUSED",
        *,
        receipt: uuid.UUID | None = None,
        taken_back: bool = False,
        port: Doubles | None = None,
        shipped: list[tuple[uuid.UUID, int]] | None = None,
        line: uuid.UUID | None = None,
    ) -> q.QualityReturnReinspection:
        """Notice, count and the submitted inspection of the counted goods. A wrong receipt is taken back
        between notice and count; a wrongly graded record is held before (both are rules of 0805)."""
        back, sent = uuid.uuid4(), origin in ("REFUSED", "AFTER_ACCEPTANCE", "DISPATCH_ENTRY_ERROR")
        if sent and shipped is None:
            shipped = [(r.pk, r.quantity) for r in records]
        w = self.w
        if port is not None:  # what PHASE_09 will answer to Production
            port.returns[back] = ports.CustomerReturn(back, self.g.serial.pk, qty)
        announced = qty
        if receipt is not None and not taken_back:  # a wrong receipt goes back whole; the count may find less
            announced = FgReceipt.objects.get(pk=receipt).counted_qty
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=back, release_record_ids=[r.pk for r in records],
                             received_quantity=announced, receipt_id=receipt)  # fmt: skip
            if receipt is not None and not taken_back:
                unreceive(receipt, back=back)
            pk = returns.request_reinspection(
                w.o.caller, return_id=back, origin=origin, counted_quantity=qty, reason=NOTE,
                received_at=db_now(), shipment_line_id=(line or uuid.uuid4()) if sent else None,
                shipped_quantities=shipped,
            )  # fmt: skip
        spec = None if self.g.spec is None else self.g.spec.pk
        out = w.call(
            inspections.start_return_inspection, w.m, return_reinspection_id=pk, spec_revision_id=spec
        )
        i = q.QualityInspection.objects.get(pk=out.id)
        if spec:
            self.answer(i)
        w.call(inspections.submit_inspection, w.m, i, inspected_quantity=qty, note=NOTE)
        return q.QualityReturnReinspection.objects.get(pk=pk)


def goods_open(sub: QcSubmission) -> tuple[int, int]:
    return goods.open_quantity(sub.pk)


class Store(Doubles):
    """PHASE_09 and the material receipts for a test; Quality is the real port. ``free``: what the store has
    unpicked, None = what Quality counts itself. ``gone``: no piece of a blocked release is there."""

    free: int | None = None
    gone = True

    def free_in_store(self, release_record_id: uuid.UUID) -> int:
        return goods.in_store(release_record_id) if self.free is None else self.free

    def blocked_pieces_gone(self, blocked_goods_disposition_id: uuid.UUID) -> bool:
        return self.gone

    @property
    def ports(self) -> ports.Ports:
        return ports.Ports(quality=QualityOfProduction(), finished_goods=self, material=self)


@contextmanager
def with_store() -> Iterator[Store]:
    s = Store()
    with ports.connected(s.ports), store_ports.connected(s):
        yield s


def receive(r: q.QualityReleaseRecord, qty: int, keeper: Who | None = None, **ids: Any) -> uuid.UUID:
    """A receipt of finished goods through the service of Production, with the receipt of the store. The good
    part of a return has none there: PHASE_09 books it as an outcome of its return."""
    keeper = keeper or holder("warehouse_officer")
    receipt = ids.get("receipt") or uuid.uuid4()
    with transaction.atomic():
        production.apply_fg_receipt(
            keeper.caller,
            receipt_id=receipt,
            work_batch_id=r.work_batch_id,
            qc_submission_id=r.qc_submission_id,
            qc_release_id=r.pk,
            qty=qty,
            idempotency_key=uuid.uuid4().hex,
        )
        if r.customer_return_id is None:
            f9.receipt_entry(f9.receipt_row(r, receipt, qty, by=keeper.user))
            p.settle()  # as its commit: this receipt stood before it is taken back
    return receipt


def unreceive(receipt: uuid.UUID, keeper: Who | None = None, *, back: uuid.UUID | None = None) -> None:
    """The service of Production, and the return that PHASE_09 writes with it (its guard
    ``ck_dispatch_return_follows_reversal``). ``back``: the test gave the notice of this return and goes on
    with it. Otherwise the count finds nothing, so that only the reversal remains, as these tests want it."""
    keeper = keeper or holder("warehouse_officer")
    with transaction.atomic():
        production.reverse_fg_receipt(
            keeper.caller,
            receipt_id=receipt,
            reversal_id=back or uuid.uuid4(),
            reason=NOTE,
            idempotency_key=uuid.uuid4().hex,
        )
        ours, by = FgReceipt.objects.get(pk=receipt), user()
        given = {"id": back} if back else {}
        r = f9.goods_return("RECEIPT_ENTRY_ERROR", ours.counted_qty, by, receipt=ours, **given)
        f9.out_of_store(r, ours.qc_release, by)
        if back is None:
            f9.noticed(r, [ours.qc_release], by)
            f9.count_back(r, 0)
        else:
            p.settle()
