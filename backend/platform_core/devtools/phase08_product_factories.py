"""Synthetic PHASE_08 / 08.2b builders: product inspection, QC decision, release and return rows. Every value
is SYNTHETIC. The rows are written directly (use cases, permissions, audit and outbox belong to a later step),
in the order that the triggers ask for. Production's side (batch, submission, receipt) is booked with its own
engine.

:class:`Goods` is one work order with one batch whose pieces wait at a gate. :func:`seed_product_quality` runs
the whole path once, also as the app role (``ops/db/roles_check.sh``)."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any

from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.engineering.bom_models import BomNode
from platform_core.engineering.models import TechnicalPackage
from platform_core.identity.models import User
from platform_core.production import models as m
from platform_core.production import store
from platform_core.production.book import Line, Outcome, Source
from platform_core.production.p7common import lock_rows
from platform_core.quality import product_models as q
from platform_core.quality.models import (
    QualityDeviationPermit,
    QualityGrade,
    QualitySamplePlanRule,
    QualitySpecCharacteristic,
)

from . import phase04_factories as f4
from . import phase05_factories as f5
from . import phase06_factories as f6
from . import phase07_factories as f7
from . import phase08_factories as f8
from .phase01_factories import user

NOTE = f8.NOTE
# kind, source, quantity, grade code, permit
Part = tuple[str, str, int, str | None, QualityDeviationPermit | None]


def _n() -> str:
    return secrets.token_hex(4)


def settle() -> None:
    """Runs the checks that wait for the commit."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


def ordered_goods(required: str | None = "A+") -> tuple[CustomerOrderLine, TechnicalPackage]:
    """The rows that stand before Production: a confirmed order line and the released package of its product.
    The package needs a superuser (``f6.released_package``), so ``roles_check.sh`` makes them beforehand."""
    line: CustomerOrderLine = f5.confirmed_lines(1, required_quality_requirement=required)[0][0]
    assert line.serial is not None
    return line, f6.released_package(line.serial.style_revision, user(), user())


class Goods:
    """An order that asks for ``required``, one batch, one standard of its customer with every product grade.
    Route: cut, optional gate in the middle, final gate, pack."""

    def __init__(
        self,
        required: str | None = "A+",
        quantity: int = 20,
        *,
        grades: dict[str, QualityGrade] | None = None,
        sample: tuple[int, int] | None = None,
        standard: bool = True,
        silent_class: bool = False,
        mid_gate: bool = False,
        ordered: tuple[CustomerOrderLine, TechnicalPackage] | None = None,
    ) -> None:
        self.grades = grades or f8.product_grades()
        self.line, pkg = ordered or ordered_goods(required)
        assert self.line.serial is not None
        self.serial = self.line.serial
        self.spec = self._standard(sample, silent_class) if standard else None
        order = m.WorkOrder.objects.create(
            order_no=f"SYN-WO-{_n()}",
            serial=self.serial,
            quantity=quantity,
            uom_id="PIECE",
            created_by=user(),
        )
        rev, bom = pkg.released_opc_revision, pkg.released_bom_revision
        assert rev is not None and bom is not None
        root = BomNode.objects.filter(bom_revision=bom, parent_node=None).first() or f4.root(bom)
        names = ["cut", *(["mid"] if mid_gate else []), "gate", "pack"]
        self.ops = {
            n: f4.operation(
                rev,
                f"{i:03d}",
                "QC" if n in ("mid", "gate") else "MANUAL",
                quality_gate=n in ("mid", "gate"),
                bom_node=root,
            )
            for i, n in enumerate(names)
        }
        for a, b in pairwise(names):
            f4.edge(self.ops[a], self.ops[b])
        self.facts = store.read_route_facts(rev.pk, bom.pk)
        self.package = pkg
        self.order = f7.release(order, pkg)
        line = f5.line()
        self.book(
            lambda b: b.create_batch(quantity, self.facts), lines={o.pk: line.pk for o in self.ops.values()}
        )
        self.batch = m.WorkBatch.objects.get(work_order=self.order)
        self.packed: set[uuid.UUID] = set()

    def _standard(self, sample: tuple[int, int] | None, silent_class: bool) -> Any:
        """``silent_class``: the table has a row per class, and the second one names no sample size."""
        plan = None
        if sample is not None:  # (upper end of the range, sample size)
            plan = f8.sample_plan_revision()
            rows = [("MAJOR", sample[1]), ("MINOR", None)] if silent_class else [(None, sample[1])]
            for no, (severity, size) in enumerate(rows, 1):
                QualitySamplePlanRule.objects.create(
                    sample_plan_revision=plan,
                    rule_no=no,
                    quantity_from=1,
                    quantity_to=sample[0],
                    severity=severity,
                    sample_size=size,
                    created_by=plan.created_by,
                )
            f8.approve_revision(f8.submit(plan))
        rev = f8.spec_revision(f8.spec(customer=self.serial.customer), sample_plan_revision=plan)
        self.width = f8.characteristic(
            rev, 1, kind="MEASURED", lower=Decimal("1.5"), upper=Decimal("2.5"), uom="mm"
        )
        self.look = f8.characteristic(rev, 2)
        self.tool = f8.characteristic(rev, 3, kind="MEASURED", uom="mm", instrument_required=True)
        for i, g in enumerate(self.grades.values()):
            f8.criterion(rev, g, i + 1)
        return f8.approve_revision(f8.submit(rev))

    # ------------------------------------------------------------------------------- Production
    def book(self, act: Callable[[Any], Any], **info: Any) -> Any:
        return book(self.order, act, **info)

    def at(self) -> int:
        """Place of our batch in the books; batches of returned goods stand beside it."""
        return store.Store(self.order.pk).batch_no(self.batch.pk)

    def _handed_in(self, act: Callable[[Any], Any]) -> m.QcSubmission:
        """The one submission that ``act`` makes, found by its id (REV-1322): the number that the books give
        it is not its place when they are read again."""
        rows = m.QcSubmission.objects.filter(work_batch__work_order=self.order)
        known = set(rows.values_list("pk", flat=True))
        self.book(act)
        return rows.exclude(pk__in=known).get()

    def submission(self, qty: int = 10, gate: str = "gate") -> m.QcSubmission:
        at = self.at()
        if gate != "gate" or "mid" not in self.ops:
            self.book(lambda b: b.output(at, self.ops["cut"].pk, qty, key=_n()))
        return self._handed_in(lambda b: b.submit(at, self.ops[gate].pk, qty, key=_n()))

    def tell(self, d: q.QualityDisposition, *, pack: bool = True, booked_as: Line | None = None) -> None:
        """What ``apply_quality_disposition`` books for our decision; then the pieces are packed."""
        rows = list(q.QualityDispositionLine.objects.filter(disposition=d).order_by("line_no"))
        reason = {"reason_code_id": f7.reason("SCRAP").pk} if any(r.kind == "SCRAP" for r in rows) else {}
        parts = [Line(Outcome(r.kind), Source(r.source), r.quantity, None) for r in rows]
        if booked_as is not None:  # Production is told something else
            parts = [booked_as]

        def act(b: Any) -> None:
            s = store.Store(self.order.pk)
            b.apply_disposition(s.submissions.index(d.qc_submission_id), d.pk, parts)

        if not m.QcDispositionEntry.objects.filter(disposition_id=d.pk).exists():
            self.book(act, **reason)
        good = sum(r.quantity for r in rows if r.kind == "RELEASED")
        ours = d.qc_submission.work_batch_id == self.batch.pk  # returned goods are not packed again
        if pack and good and ours and d.pk not in self.packed:
            at = self.at()
            self.book(lambda b: b.output(at, self.ops["pack"].pk, good, key=_n()))
            self.packed.add(d.pk)

    def rework(self, back: int, no: int = 0) -> m.QcSubmission:
        """``back`` pieces of the rework order ``no`` (in the order of the books) come to the gate again."""
        return self._handed_in(lambda b: b.complete_rework(no, returned=back, key=_n()))

    def receive(self, rec: q.QualityReleaseRecord, qty: int) -> uuid.UUID:
        """A receipt of finished goods under a release record; returns its id."""
        if rec.disposition is not None:
            self.tell(rec.disposition)
        rid = uuid.uuid4()

        def act(b: Any) -> None:
            s = store.Store(self.order.pk)
            at = s.submissions.index(rec.qc_submission_id)
            b.receive(rid, s.batch_no(rec.work_batch_id), at, rec.disposition_id, rec.pk, qty)

        self.book(act)
        return rid

    def unreceive(self, receipt: uuid.UUID) -> None:
        self.book(lambda b: b.reverse_receipt(receipt, uuid.uuid4(), "synthetic"))

    # ------------------------------------------------------------------------------- Quality
    def permit(self, accepted: str = "A", quantity: int = 10, **over: Any) -> QualityDeviationPermit:
        now = datetime.now(UTC)
        assert self.line.order.required_quality_requirement is not None
        data: dict[str, Any] = {
            "serial": self.serial,
            "spec_revision": self.spec,
            "quantity": quantity,
            "valid_from": now - timedelta(days=1),
            "valid_to": now + timedelta(days=30),
        }
        required = self.grades[self.line.order.required_quality_requirement]
        return f8.approve_permit(f8.submit(f8.permit(required, self.grades[accepted], **{**data, **over})))

    def required_columns(self) -> dict[str, Any]:
        order = self.line.order
        text = order.required_quality_requirement or None
        grade = self.grades.get(text or "")
        return {
            "required_grade_text": text,
            "required_grade": grade,
            "required_grade_mapping": "NO_REQUIREMENT"
            if text is None
            else ("EXACT_CODE" if grade else "NOT_MAPPED"),
            "required_order_version": order.current_version,
        }

    def inspection(
        self, subject: m.QcSubmission | q.QualityReturnReinspection, by: User | None = None, **over: Any
    ) -> q.QualityInspection:
        back = isinstance(subject, q.QualityReturnReinspection)
        data: dict[str, Any] = {
            "inspection_no": f"SYN-QI-{_n()}",
            "kind": "RETURN" if back else "PRODUCT",
            "qc_submission": None if back else subject,
            "return_reinspection": subject if back else None,
            "serial": self.serial,
            "spec_revision": self.spec,
            "created_by": by or user(),
            **self.required_columns(),
        }
        data.update(over)
        with transaction.atomic():
            row = q.QualityInspection.objects.create(**data)
            if back:
                f8.step(subject, row.created_by, "IN_INSPECTION")
        return row

    def inspected(self, subject: Any, qty: int, **over: Any) -> q.QualityInspection:
        """Started and submitted by one inspector, ``qty`` pieces."""
        return submit_inspection(self.inspection(subject, **over), qty)

    def decide(
        self,
        insp: q.QualityInspection,
        parts: Sequence[Part],
        by: User | None = None,
        *,
        booked: bool = True,
        booked_as: Line | None = None,
    ) -> q.QualityDisposition:
        """The whole decision: status, final grades, lines, release records and the booking of Production."""
        with transaction.atomic():
            by = self._final(insp, [(p[3], p[2]) for p in parts], by)
            d = disposition(insp, by)
            for i, (kind, source, qty, code, permit) in enumerate(parts):
                line = q.QualityDispositionLine.objects.create(
                    disposition=d,
                    line_no=i + 1,
                    kind=kind,
                    source=source,
                    quantity=qty,
                    grade=self.grades[code] if code else None,
                    deviation_permit=permit,
                )
                if code:
                    self.record(line)
            if booked:
                self.tell(d, pack=False, booked_as=booked_as)
            settle()
        return d

    def _final(
        self, insp: q.QualityInspection, graded: Iterable[tuple[str | None, int]], by: User | None
    ) -> User:
        by = by or user()
        f8.step(insp, by, "DECIDED", decided_by=by, decided_at=Now())
        total: dict[str, int] = {}
        for code, qty in graded:
            if code:
                total[code] = total.get(code, 0) + qty
        for code, qty in total.items():
            grade_result(insp, self.grades[code], qty, by, stage="FINAL")
        return by

    def record(self, line: q.QualityDispositionLine, **over: Any) -> q.QualityReleaseRecord:
        d = line.disposition
        data: dict[str, Any] = {
            "origin": "QC_DISPOSITION",
            "work_batch": self.batch,
            "serial": self.serial,
            "qc_submission": d.qc_submission,
            "inspection": d.inspection,
            "disposition": d,
            "disposition_line": line,
            "grade": line.grade,
            "deviation_permit": line.deviation_permit,
            "quantity": line.quantity,
            "unit_id": "PIECE",
            "released_by": d.decided_by,
            "created_by": d.decided_by,
        }
        data.update(over)
        return q.QualityReleaseRecord.objects.create(**data)

    def released(
        self, qty: int = 10, grade: str = "A+", permit: QualityDeviationPermit | None = None
    ) -> q.QualityReleaseRecord:
        """``qty`` pieces submitted, inspected and released under one record."""
        sub = self.submission(qty)
        d = self.decide(self.inspected(sub, qty), [("RELEASED", "UNDECIDED", qty, grade, permit)])
        return q.QualityReleaseRecord.objects.get(disposition=d)

    def decide_return(
        self,
        insp: q.QualityInspection,
        parts: Sequence[tuple[str, int, q.QualityReleaseRecord, str | None, QualityDeviationPermit | None]],
        by: User | None = None,
        *,
        give_back: bool = True,
    ) -> q.QualityReturnDisposition:
        """outcome, quantity, original record, grade code, permit. The give-back goes first."""
        req = insp.return_reinspection
        assert req is not None
        with transaction.atomic():
            by = self._final(insp, [(p[3], p[1]) for p in parts], by)
            d = q.QualityReturnDisposition.objects.create(
                return_reinspection=req, inspection=insp, note=NOTE, decided_by=by
            )
            rows = [
                q.QualityReturnDispositionPart.objects.create(
                    return_disposition=d,
                    part_no=i + 1,
                    outcome=outcome,
                    quantity=qty,
                    original_release_record=old,
                    grade=self.grades[code] if code else None,
                    deviation_permit=permit,
                    scrap_confirmed=outcome == "SCRAP",
                )
                for i, (outcome, qty, old, code, permit) in enumerate(parts)
            ]
            if give_back and req.origin.endswith("_ERROR"):
                for old in {r.original_release_record for r in rows}:
                    if old.deviation_permit_id:
                        counted = sum(r.quantity for r in rows if r.original_release_record_id == old.pk)
                        permit_entry(old, counted, "GIVE_BACK", return_reinspection=req, booked_by=by)
            for r in rows:
                if r.outcome == "RELEASED":
                    self.return_record(r)
            f8.step(req, by, "DECIDED")
            end_notice(req.notice, "DECIDED", by)
            settle()
        return d

    def return_record(self, part: q.QualityReturnDispositionPart, **over: Any) -> q.QualityReleaseRecord:
        d, old = part.return_disposition, part.original_release_record
        wrong_receipt = d.return_reinspection.origin == "RECEIPT_ENTRY_ERROR"
        data: dict[str, Any] = {
            "origin": "CUSTOMER_RETURN",
            "work_batch": old.work_batch,
            "serial": old.serial,
            "qc_submission": old.qc_submission,
            "inspection": d.inspection,
            "disposition": old.disposition if wrong_receipt else None,
            "return_part": part,
            "customer_return_id": d.return_reinspection.return_id,
            "grade": part.grade,
            "deviation_permit": part.deviation_permit,
            "quantity": part.quantity,
            "unit_id": "PIECE",
            "released_by": d.decided_by,
            "created_by": d.decided_by,
        }
        data.update(over)
        return q.QualityReleaseRecord.objects.create(**data)


# ------------------------------------------------------------------------------------------- single rows
def measurement(insp: q.QualityInspection, char: Any, **over: Any) -> q.QualityMeasurement:
    data: dict[str, Any] = {
        "inspection": insp,
        "characteristic": char,
        "sample_no": 1,
        "uom": char.uom,
        "instrument_calibration": "NOT_REQUIRED",
        "judgement": "WITHIN",
        "recorded_by": insp.created_by,
    }
    data.update(over)
    return q.QualityMeasurement.objects.create(**data)


def found_defect(insp: q.QualityInspection, **over: Any) -> q.QualityInspectionDefect:
    data: dict[str, Any] = {"inspection": insp, "quantity": 1, "recorded_by": insp.created_by}
    data.update(over)
    data.setdefault("defect", None)
    data["defect"] = data["defect"] or f8.defect()
    data.setdefault("severity", data["defect"].severity)
    return q.QualityInspectionDefect.objects.create(**data)


def grade_result(
    insp: q.QualityInspection, grade: QualityGrade, qty: int, by: User, **over: Any
) -> q.QualityGradeResult:
    data: dict[str, Any] = {"stage": "PROPOSED", **over}
    return q.QualityGradeResult.objects.create(
        inspection=insp, grade=grade, quantity=qty, recorded_by=by, **data
    )


def answer(insp: q.QualityInspection) -> None:
    """A conforming synthetic value for every characteristic that has none yet (REV-1297)."""
    if insp.spec_revision_id is None:
        return
    done = q.QualityMeasurement.objects.filter(inspection=insp).values("characteristic")
    rows = QualitySpecCharacteristic.objects.filter(spec_revision_id=insp.spec_revision_id)
    for c in rows.exclude(pk__in=done).order_by("characteristic_no"):
        over: dict[str, Any] = {"visual_result": "CONFORMING"}
        if c.kind == "MEASURED":
            judged = "NOT_JUDGED" if c.lower is None and c.upper is None else "WITHIN"
            over = {"value": c.lower or c.upper or Decimal(1), "judgement": judged}
        if c.instrument_required:
            over["instrument_calibration"] = "NOT_VERIFIED"
        measurement(insp, c, **over)


def submit_inspection(
    insp: q.QualityInspection, qty: int, by: User | None = None, *, answered: bool = True
) -> q.QualityInspection:
    by = by or insp.created_by or user()
    if answered:
        answer(insp)
    q.QualityInspection.objects.filter(pk=insp.pk).update(inspected_quantity=qty, updated_by=by)
    return f8.step(  # type: ignore[no-any-return]
        insp, by, "SUBMITTED", inspected_by=by, submitted_at=Now()
    )


def cancel_inspection(insp: q.QualityInspection, by: User | None = None) -> q.QualityInspection:
    by = by or user()
    return f8.step(  # type: ignore[no-any-return]
        insp, by, "CANCELLED", cancelled_by=by, cancelled_at=Now(), cancel_reason=NOTE
    )


def disposition(insp: q.QualityInspection, by: User, **over: Any) -> q.QualityDisposition:
    earlier = q.QualityDisposition.objects.filter(qc_submission=insp.qc_submission).count()
    data: dict[str, Any] = {
        "inspection": insp,
        "qc_submission": insp.qc_submission,
        "sequence_no": earlier + 1,
        "note": NOTE,
        "decided_by": by,
    }
    data.update(over)
    return q.QualityDisposition.objects.create(**data)


def evidence(by: User | None = None, **owner: Any) -> q.QualityProductEvidence:
    by = by or user()
    return q.QualityProductEvidence.objects.create(
        document_revision=owner.pop("document_revision", None) or f8.clean_file(by), added_by=by, **owner
    )


def withdraw(rec: q.QualityReleaseRecord, by: User | None = None) -> q.QualityReleaseRecord:
    by = by or user()
    f8.step(rec, by, "WITHDRAWN", withdrawn_by=by, withdrawn_at=Now(), withdrawal_reason=NOTE)
    for h in q.QualityProductHold.objects.filter(release_record=rec, status="ACTIVE"):
        f8.step(h, by, "RECORD_WITHDRAWN")
    return rec


def book(order: m.WorkOrder, act: Callable[[Any], Any], **info: Any) -> Any:
    """One action of the engine of Production, stored as its services store it."""
    with transaction.atomic():
        lock_rows(order.pk)
        posting = f7.posting(order)
        s = store.Store(order.pk)
        out = act(s.book)
        s.save(posting, store.Info(**info))
        settle()
    return out


def reverse(
    d: q.QualityDisposition, by: User | None = None, *, booked: bool = True, pk: uuid.UUID | None = None
) -> q.QualityDispositionReversal:
    """The records first (each is locked before it changes), then the reversal with its evidence, then
    Production's reversal of the same decision under the same id."""
    by = by or user()
    with transaction.atomic():
        records = q.QualityReleaseRecord.objects.filter(disposition=d).exclude(state="WITHDRAWN")
        for rec in records.order_by("pk"):
            withdraw(rec, by)
        r = q.QualityDispositionReversal.objects.create(
            id=pk or uuid.uuid4(), disposition=d, reason=NOTE, reversed_by=by
        )
        evidence(disposition_reversal=r)
        if booked:
            book(d.qc_submission.work_batch.work_order, lambda b: b.reverse_disposition(d.pk, r.pk, NOTE))
        settle()
    return r


def replacement(old: q.QualityReleaseRecord, grade: QualityGrade, qty: int, **over: Any) -> Any:
    by = over.pop("by", None) or user()
    data: dict[str, Any] = {
        "origin": "CORRECTION",
        "replaces": old,
        "grade": grade,
        "quantity": qty,
        "released_by": by,
        "created_by": by,
    }
    for name in ("work_batch", "serial", "qc_submission", "inspection", "disposition", "unit"):
        data[name] = getattr(old, name)
    data["customer_return_id"] = old.customer_return_id
    data.update(over)
    return q.QualityReleaseRecord.objects.create(**data)


def hold(rec: q.QualityReleaseRecord, by: User | None = None) -> q.QualityProductHold:
    by = by or user()
    with transaction.atomic():
        f8.step(rec, by, "ON_HOLD")
        h = q.QualityProductHold.objects.create(release_record=rec, reason=NOTE, applied_by=by, created_by=by)
        settle()
    return h


def lift(h: q.QualityProductHold, by: User | None = None) -> q.QualityProductHold:
    by = by or user()
    with transaction.atomic():
        f8.step(h.release_record, by, "ACTIVE")
        f8.step(h, by, "RELEASED", released_by=by, released_at=Now(), release_note=NOTE)
        settle()
    return h


def close_for_receipt(rec: q.QualityReleaseRecord, qty: int, by: User | None = None) -> None:
    q.QualityReleaseRecord.objects.filter(pk=rec.pk).update(
        closed_for_receipt_quantity=qty, updated_by=by or user()
    )
    rec.refresh_from_db()


def permit_entry(
    rec: q.QualityReleaseRecord, qty: int, kind: str = "USE", **over: Any
) -> q.QualityDeviationPermitUse:
    data: dict[str, Any] = {
        "permit": rec.deviation_permit,
        "release_record": rec,
        "entry_kind": kind,
        "quantity": qty,
    }
    if kind == "USE":
        data["shipment_line_id"] = uuid.uuid4()
    data.update(over)
    data.setdefault("booked_by", user())
    return q.QualityDeviationPermitUse.objects.create(**data)


def notice(records: Sequence[q.QualityReleaseRecord], qty: int, **over: Any) -> q.QualityReturnNotice:
    data: dict[str, Any] = {
        "return_id": uuid.uuid4(),
        "serial": records[0].serial,
        "received_quantity": qty,
        "unit_id": "PIECE",
        "created_by": user(),
    }
    data.update(over)
    with transaction.atomic():
        n = q.QualityReturnNotice.objects.create(**data)
        for r in records:
            q.QualityReturnNoticeRecord.objects.create(notice=n, release_record=r)
        settle()
    return n


def end_notice(n: q.QualityReturnNotice, kind: str, by: User | None = None) -> None:
    q.QualityReturnNotice.objects.filter(pk=n.pk).update(
        ended_at=Now(), end_kind=kind, updated_by=by or user()
    )


def request(
    n: q.QualityReturnNotice, qty: int, origin: str = "REFUSED", **over: Any
) -> q.QualityReturnReinspection:
    data: dict[str, Any] = {
        "notice": n,
        "return_id": n.return_id,
        "origin": origin,
        "receipt_id": n.receipt_id,
        "serial": n.serial,
        "counted_quantity": qty,
        "unit_id": "PIECE",
        "reason": NOTE,
        "received_at": Now(),
        "created_by": user(),
    }
    if origin == "GRADE_ERROR" and "graded_release_record" not in over:
        data["graded_release_record"] = q.QualityReturnNoticeRecord.objects.get(notice=n).release_record
    elif origin != "RECEIPT_ENTRY_ERROR":
        data["shipment_line_id"] = uuid.uuid4()
        named = q.QualityReturnNoticeRecord.objects.filter(notice=n).select_related("release_record")
        data["shipped_quantities"] = {str(x.release_record_id): x.release_record.quantity for x in named}
    data.update(over)
    return q.QualityReturnReinspection.objects.create(**data)


def blocked(h: q.QualityProductHold, qty: int, kind: str = "SCRAP", **over: Any) -> Any:
    data: dict[str, Any] = {
        "release_record": h.release_record,
        "product_hold": h,
        "kind": kind,
        "quantity": qty,
        "reason": NOTE,
        "scrap_confirmed": kind == "SCRAP",
        "decided_by": user(),
        "created_by": user(),
    }
    data.update(over)
    return q.QualityBlockedGoodsDisposition.objects.create(**data)


def issue(b: q.QualityBlockedGoodsDisposition, qty: int) -> q.QualityBlockedGoodsDisposition:
    q.QualityBlockedGoodsDisposition.objects.filter(pk=b.pk).update(
        issued_quantity=qty, state="ISSUED" if qty == b.quantity else "OPEN", updated_by=user()
    )
    b.refresh_from_db()
    return b


def seed_product_quality(
    grades: dict[str, QualityGrade] | None = None,
    ordered: tuple[CustomerOrderLine, TechnicalPackage] | None = None,
) -> dict[str, int]:
    """The whole path once: values, a defect, files and a proposal; a decision with a good, a lower (permit),
    a held and a scrapped part; the held part later; a wrong dispatch that comes back; blocked goods; a
    reversal."""
    g = Goods(grades=grades, ordered=ordered)
    dp = g.permit("A", 5)
    sub = g.submission(10)
    insp = g.inspection(sub)
    assert insp.created_by is not None
    measurement(insp, g.width, value=Decimal("2.0"))
    evidence(insp.created_by, inspection_defect=found_defect(insp))
    grade_result(insp, g.grades["A+"], 5, insp.created_by)
    d = g.decide(
        submit_inspection(insp, 10),
        [
            ("RELEASED", "UNDECIDED", 5, "A+", None),
            ("RELEASED", "UNDECIDED", 3, "A", dp),
            ("HOLD", "UNDECIDED", 1, None, None),
            ("SCRAP", "UNDECIDED", 1, None, None),
        ],
    )
    later = g.decide(g.inspected(sub, 1), [("RELEASED", "HELD", 1, "A+", None)])
    reverse(later)
    good, lower = (q.QualityReleaseRecord.objects.get(disposition=d, grade=g.grades[c]) for c in ("A+", "A"))
    g.receive(good, 2)
    issue(blocked(hold(good), 2), 2)
    g.receive(lower, 3)
    permit_entry(lower, 3)
    back = g.inspected(request(notice([lower], 3), 2, "DISPATCH_ENTRY_ERROR"), 2)
    g.decide_return(back, [("RELEASED", 2, lower, "A", dp)])
    return {
        "records": q.QualityReleaseRecord.objects.filter(serial=g.serial).count(),
        "withdrawn": q.QualityReleaseRecord.objects.filter(serial=g.serial, state="WITHDRAWN").count(),
        "given_back": q.QualityDeviationPermitUse.objects.filter(permit=dp, entry_kind="GIVE_BACK").count(),
        "issued": q.QualityBlockedGoodsDisposition.objects.filter(state="ISSUED").count(),
    }
