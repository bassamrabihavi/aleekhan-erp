"""The conservation run of ``test_phase08_product_rework`` once more, now through the **services** and with
Quality as the real port of Production: no sequence of commands makes pieces out of nothing, and a refusal is
always one of ours, never a bare error of the database (WORK-AHEAD, synthetic values). Every second run has a
gate in the middle; rework of goods that came back is handed in and decided again (REV-1322)."""

from __future__ import annotations

import os
import uuid
from collections import Counter
from typing import Any

import pytest
from django.db import transaction

from platform_core.dispatch.partners import free_in_store
from platform_core.engine.errors import AleekhanError
from platform_core.production import store
from platform_core.production.models import (
    QcDispositionEntry,
    QcDispositionReversal,
    QcSubmission,
    ReworkOrder,
    WorkBatch,
)
from platform_core.quality import product_models as q
from platform_core.quality.services import blocked, dispositions, holds, permit_use, records, returns

from .phase08_product_world import Plant, Store, file_for, receive, unreceive, with_store
from .phase08_world import NOTE, world
from .test_phase08_product_rework import Record, Skip
from .test_phase08_product_rework import World as Rows
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
SEEDS = int(os.environ.get("PHASE08_CONSERVATION_SEEDS", "6"))


class Engine(Rows):
    REFUSAL = (AleekhanError, Skip)

    port: Store

    def __init__(self, seed: int) -> None:
        self.w, self.mid = world(), seed % 2 == 1
        super().__init__(seed)
        self.plant = Plant(self.w, self.g)

    # ---- steps, each one command of the engine
    def decide(self) -> None:
        sub = self.rnd.choice(self.subs)
        undecided, held = self.open_of(sub)
        lines: list[dict[str, Any]] = []
        for source, top in (("UNDECIDED", undecided), ("HELD", held)):
            while top > 0 and self.rnd.random() < 0.8:
                n, kind = self.some(top), self.rnd.choice(("RELEASED", "RELEASED", "HOLD", "SCRAP", "REWORK"))
                graded = kind == "RELEASED" and sub.is_final_gate
                grade, permit = self.graded() if graded else (None, None)
                lines += self.plant.lines((kind, source, n, grade), permit=permit)
                top -= n
        i = self.plant.inspect(sub, undecided + held)
        out = self.w.call(dispositions.decide, self.w.a, i, lines=lines, note=NOTE)
        self.out += sum(x["quantity"] for x in lines if self.gone(sub, x["kind"]))
        self.done["held pieces decided"] += any(x["source"] == "HELD" for x in lines)
        made = Record.objects.filter(disposition_id=out.related["disposition_id"])
        self.new(list(made.select_related("grade")))

    def reverse(self) -> None:
        found = q.QualityDisposition.objects.filter(qc_submission__in=self.subs)
        rows = sorted(found, key=lambda d: (self.subs.index(d.qc_submission), d.sequence_no))
        if not rows:
            raise Skip
        d = self.rnd.choice(rows)
        self.plant.reverse(d)
        lines = q.QualityDispositionLine.objects.filter(disposition=d)
        self.out -= sum(x.quantity for x in lines if self.gone(d.qc_submission, x.kind))

    @staticmethod
    def gone(sub: QcSubmission, kind: str) -> bool:
        """Out of the hands of Quality until they are handed in again. So are the good pieces of the middle
        gate, on their way to the final one."""
        return kind in ("SCRAP", "REWORK") or (kind == "RELEASED" and not sub.is_final_gate)

    def forward(self) -> None:
        """Good pieces of the middle gate, or more than there are, come to the final gate."""
        if not self.mid:
            raise Skip
        n = self.rnd.randint(1, 8)
        self.subs.append(self.g.submission(n))
        self.out -= n

    def rework(self) -> None:
        """Also of goods that came back or were blocked in the store: they have a batch of their own."""
        orders = ReworkOrder.objects.filter(batch_operation__work_batch__work_order=self.g.order)
        todo = [r for r in orders if r.state in ("OPEN", "IN_PROGRESS") and r.qty > r.returned_qty]
        if not todo:
            raise Skip
        r = self.rnd.choice(sorted(todo, key=lambda r: (r.origin, r.qty, r.returned_qty)))
        n = self.rnd.randint(1, r.qty - r.returned_qty)
        self.subs.append(self.g.rework(n, store.Store(self.g.order.pk).reworks.index(r.pk)))
        self.out -= n
        self.done["returned goods handed in"] += r.origin == "RETURNED_GOODS"

    def withdraw(self) -> None:
        self.w.call(records.withdraw, self.w.a, self.record("ACTIVE", "ON_HOLD"), reason=NOTE)

    def correct(self) -> None:
        rec = self.record("ACTIVE", "ON_HOLD", "WITHDRAWN")
        self.replace(rec, rec.quantity)

    def split(self) -> None:
        rec = self.record("ON_HOLD", likely=self.store)
        left = rec.quantity - rec.closed_for_receipt_quantity - max(self.store[rec.pk], 0)
        self.replace(rec, self.some(left))

    def replace(self, rec: q.QualityReleaseRecord, whole: int) -> None:
        cut = self.rnd.randint(1, whole)
        rows = []
        for n in filter(None, (cut, whole - cut)):
            grade, permit = self.graded()
            row = {"grade_id": self.g.grades[grade].pk, "quantity": n}
            rows.append(row if permit is None else {**row, "deviation_permit_id": permit.pk})
        before = set(Record.objects.filter(replaces=rec).values_list("pk", flat=True))
        self.w.call(records.correct, self.w.a, rec, reason=NOTE, replacements=rows,
                    evidence_document_revision_ids=file_for(self.w.a))  # fmt: skip
        made = Record.objects.filter(replaces=rec).exclude(pk__in=before)
        assert sum(r.quantity for r in made) == whole
        self.new(list(made.select_related("grade")))

    def receive(self) -> None:
        """Without asking first how much there is: the engine must know."""
        rec = self.record("ACTIVE", "ON_HOLD", "WITHDRAWN") if self.rnd.random() < 0.2 else self.record()
        n = self.rnd.randint(1, rec.quantity)
        if rec.disposition is not None:
            self.g.tell(rec.disposition)  # packs
        self.receipts.append((receive(rec, n), rec.pk, n))
        self.store[rec.pk] += n

    def unreceive(self) -> None:
        if not self.receipts:
            raise Skip
        row = self.rnd.choice(self.receipts)
        permit = Record.objects.get(pk=row[1]).deviation_permit_id
        if permit is None and self.store[row[1]] < row[2]:
            raise Skip
        if free_in_store(row[1]) < row[2]:  # blocked goods: the store has them no more and sends nothing back
            raise Skip
        unreceive(row[0])
        self.receipts.remove(row)
        self.taken_back.append(row)
        self.store[row[1]] -= row[2]

    def ship(self) -> None:
        rec = self.record(likely=self.store)
        if rec.deviation_permit_id is None:
            if self.store[rec.pk] < 1:
                raise Skip
            n = self.rnd.randint(1, self.store[rec.pk])
        else:
            n = self.some(rec.quantity)
        line = {"shipment_line_id": uuid.uuid4(), "release_record_id": rec.pk, "quantity": n}
        permit_use.book_use(self.w.o.caller, lines=[line])
        self.store[rec.pk] -= n
        self.shipped[rec.pk] += n
        self.left[rec.pk] += n

    def hold(self) -> None:
        self.plant.hold(self.record(likely=self.store))

    def lift(self) -> None:
        self.w.call(holds.release_hold, self.w.a, self.held(self.record("ON_HOLD")), note=NOTE)

    def held(self, rec: q.QualityReleaseRecord) -> q.QualityProductHold:
        return q.QualityProductHold.objects.get(release_record=rec, status="ACTIVE")

    def block(self) -> None:
        rec = self.record("ON_HOLD", likely=self.store)
        n = self.in_store(rec)
        kind = self.rnd.choice(("SCRAP", "REWORK"))
        self.w.call(blocked.decide_blocked, self.w.a, product_hold_id=self.held(rec).pk, kind=kind,
                    quantity=n, reason=NOTE, scrap_confirmed=True)  # fmt: skip
        self.store[rec.pk] -= n
        self.left[rec.pk] += n
        self.out += n

    def issue(self) -> None:
        b = q.QualityBlockedGoodsDisposition.objects.filter(state="OPEN").order_by("quantity", "kind").first()
        if b is None:
            raise Skip
        total = self.rnd.randint(b.issued_quantity, b.quantity + 1)
        blocked.goods_issued(self.w.o.caller, blocked_goods_disposition_id=b.pk, issued_quantity=total)

    def end(self) -> None:
        """Another person ends what is not posted out. Here the pieces are still in the store of the world, so
        they lie there as before: under the hold, not booked anywhere."""
        b = q.QualityBlockedGoodsDisposition.objects.filter(state="OPEN").order_by("quantity", "kind").last()
        if b is None:
            raise Skip
        self.w.call(blocked.end_blocked, self.w.a2, b, reason=NOTE)
        rest = b.quantity - b.issued_quantity
        self.store[b.release_record_id] += rest
        self.left[b.release_record_id] -= rest
        self.out -= rest

    def come_back(self) -> None:
        origin = self.rnd.choice(
            ("REFUSED", "DISPATCH_ENTRY_ERROR", "GRADE_ERROR", "RECEIPT_ENTRY_ERROR", "RECEIPT_ENTRY_ERROR")
        )
        receipt = None
        if origin == "RECEIPT_ENTRY_ERROR":
            if not self.taken_back:
                raise Skip
            receipt, pk, n = self.rnd.choice(self.taken_back)
            rec, n = Record.objects.get(pk=pk), self.some(n)
        elif origin == "GRADE_ERROR":
            rec = self.record("ON_HOLD", likely=self.store)
            n = self.in_store(rec)
        else:
            rec = self.record("ACTIVE", "ON_HOLD", likely=self.shipped)
            n = self.some(rec.quantity)
            if rec.deviation_permit_id is None:
                if self.shipped[rec.pk] < 1:
                    raise Skip
                n = self.rnd.randint(1, self.shipped[rec.pk])
        good = self.rnd.randint(0, n)
        rework = self.rnd.randint(0, n - good)
        grade, permit = self.graded()
        parts: list[dict[str, Any]] = []
        if good:
            parts.append({"outcome": "RELEASED", "quantity": good, "grade_id": self.g.grades[grade].pk})
            if permit is not None:
                parts[0]["deviation_permit_id"] = permit.pk
        if rework:
            parts.append({"outcome": "REWORK", "quantity": rework})
        if n - good - rework:
            parts.append({"outcome": "SCRAP", "quantity": n - good - rework, "scrap_confirmed": True})
        back = self.plant.came_back([rec], n, origin, receipt=receipt, taken_back=True, port=self.port)
        rows = [{**x, "original_release_record_id": rec.pk} for x in parts]
        self.w.call(returns.decide_return, self.w.a, back, parts=rows, note=NOTE)
        if origin == "GRADE_ERROR":
            self.store[rec.pk] -= n
            self.left[rec.pk] += n
        elif origin == "RECEIPT_ENTRY_ERROR":
            self.wrong[rec.pk] += n
        else:
            self.shipped[rec.pk] -= n
        self.out += n - good
        made = Record.objects.filter(return_part__return_disposition__return_reinspection=back)
        self.new(list(made.select_related("grade")))
        for r in made:
            if r.disposition_id is None:  # in the store of PHASE_09 already
                self.store[r.pk] += r.quantity
        self.done[origin] += 1

    def check(self) -> None:
        super().check()
        # Production has booked the same decisions, line by line, and the same reversals (P08-INV-31)
        ours = q.QualityDispositionLine.objects.filter(disposition__qc_submission__in=self.subs)
        theirs = QcDispositionEntry.objects.filter(qc_submission__in=self.subs)
        booked = sorted((x.disposition_id, x.kind, x.source, x.quantity) for x in ours)
        assert booked == sorted((x.disposition_id, x.outcome, x.source, x.qty) for x in theirs)
        gone = q.QualityDispositionReversal.objects.values_list("disposition_id", flat=True)
        assert set(gone) == set(QcDispositionReversal.objects.values_list("disposition_id", flat=True))
        # rework and scrap of returned and blocked goods: exactly the decided pieces, no table checks it
        # (REV-1321)
        want = Counter[uuid.UUID]()
        for x in q.QualityReturnDispositionPart.objects.exclude(outcome="RELEASED"):
            d = x.return_disposition
            back = d.return_reinspection
            want[d.pk if back.origin in ("RECEIPT_ENTRY_ERROR", "GRADE_ERROR") else back.return_id] += (
                x.quantity
            )
        for b in q.QualityBlockedGoodsDisposition.objects.exclude(issued_quantity=0):
            want[b.pk] += b.issued_quantity
        opened = Counter[uuid.UUID]()
        for made in WorkBatch.objects.filter(source_id__isnull=False):
            assert made.source_id is not None
            opened[made.source_id] += made.planned_qty
        assert opened == want


STEPS = {
    "decide": 5, "rework": 3, "reverse": 2, "withdraw": 1, "correct": 2, "split": 12, "receive": 7,
    "unreceive": 2, "ship": 5, "hold": 5, "lift": 2, "block": 3, "issue": 2, "end": 1, "come_back": 7,
    "forward": 6,
}  # fmt: skip


def test_no_sequence_of_commands_makes_pieces_out_of_nothing() -> None:
    done: Counter[str] = Counter()
    for seed in range(SEEDS):
        with transaction.atomic():
            run = Engine(seed)
            names = run.rnd.choices(list(STEPS), weights=list(STEPS.values()), k=160)
            with with_store() as run.port:
                for name in ["decide", "decide", *names]:
                    if sum(run.done.values()) - run.done["skipped"] >= 60:
                        break
                    try:
                        run.step(name)
                    except AssertionError as exc:
                        raise AssertionError(f"seed {seed}, step {name}: {exc}") from exc
            done += run.done
            transaction.set_rollback(True)
    print(dict(done))  # for the log
    # the rare ones need many seeds; every one of them has its own test as well
    rare = {"split", "withdraw", "correct", "issue", "REFUSED", "GRADE_ERROR"}
    rare |= {"DISPATCH_ENTRY_ERROR", "RECEIPT_ENTRY_ERROR", "returned goods handed in", "end"}
    assert {*STEPS, "held pieces decided"} - rare <= set(done), done
    assert SEEDS < 40 or rare <= set(done), done
