"""PHASE_08 / 08.2b (WORK-AHEAD) regression tests of the independent review (REV-1290 - REV-1300) and the
conservation of pieces over random sequences. Synthetic data only.

The refusals of counts above the notice, of a grade without values, of a higher grade by correction and of an
inspector who lifts the hold are interim cautious choices, not employer decisions."""

from __future__ import annotations

import os
import random
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.commercial.models import CustomerOrder
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools import phase08_factories as f
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.errors import AleekhanError
from platform_core.engineering.models import TechnicalPackage
from platform_core.production import interfaces as production
from platform_core.production import ports, store
from platform_core.production.book import Line, Outcome, Source
from platform_core.production.models import (
    FgReceiptMirror,
    QcDispositionReversal,
    QcSubmission,
    ReworkOrder,
)
from platform_core.production.refusals import reason_of
from platform_core.quality import product_models as q
from platform_core.quality.services import releases
from platform_core.tests.phase07_floor import Doubles
from platform_core.tests.test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)
from platform_core.tests.test_phase08_schema import _commit_checks, _rows, _set, refused

pytestmark = pytest.mark.django_db
Record = q.QualityReleaseRecord


@pytest.fixture
def goods() -> p.Goods:
    return p.Goods()


def back(
    g: p.Goods,
    rec: q.QualityReleaseRecord,
    qty: int,
    origin: str = "REFUSED",
    *,
    code: str = "A+",
    permit: Any = None,
    noticed: int | None = None,
    receipt: uuid.UUID | None = None,
) -> q.QualityReleaseRecord:
    """``qty`` pieces come back and all of them are released again."""
    insp = g.inspected(p.request(p.notice([rec], noticed or qty, receipt_id=receipt), qty, origin), qty)
    d = g.decide_return(insp, [("RELEASED", qty, rec, code, permit)])
    rec.refresh_from_db()
    return Record.objects.get(return_part__return_disposition=d)


def corrected(rec: q.QualityReleaseRecord, grade: Any, by: Any = None, **over: Any) -> q.QualityReleaseRecord:
    with transaction.atomic():
        p.evidence(release_record=rec)
        p.withdraw(rec, by)
        new: q.QualityReleaseRecord = p.replacement(rec, grade, rec.quantity, by=by, **over)
        p.settle()
    return new


# ======================================================================================== REV-1290
def test_rev1290_a_record_whose_goods_came_back_is_never_withdrawn(goods: p.Goods) -> None:
    """(a) and (d) of the review, and the record of the return itself."""
    r1 = goods.released(10)
    receipt = goods.receive(r1, 10)
    r2 = back(goods, r1, 10)
    with refused("ck_quality_release_record_receipt_unseen"):  # its goods are in the store already
        p.withdraw(r2)
    r3 = back(goods, r2, 10)
    for rec in (r1, r2):
        rec.refresh_from_db()
        with refused("ck_quality_release_record_"):
            corrected(rec, goods.grades["A+"])
    f9.unreceived_alone(goods, receipt)
    p.end_notice(p.notice([r1], 10, receipt_id=receipt), "COUNT_ZERO")
    with refused("ck_quality_release_record_named"):
        corrected(r1, goods.grades["A+"])
    assert r1.disposition is not None
    with refused("ck_quality_release_record_named"):
        p.reverse(r1.disposition)
    r3.refresh_from_db()
    assert (r3.state, r3.quantity) == ("ACTIVE", 10)


def test_rev1290_a_wrong_grade_that_came_back_blocks_the_correction(goods: p.Goods) -> None:
    rec = goods.released(10)
    receipt = goods.receive(rec, 10)
    p.hold(rec)
    back(goods, rec, 5, "GRADE_ERROR")
    f9.unreceived_alone(goods, receipt)
    p.end_notice(p.notice([rec], 10, receipt_id=receipt), "COUNT_ZERO")
    with refused("ck_quality_release_record_named"):
        corrected(rec, goods.grades["A+"])


def test_rev1290_a_shipped_record_keeps_its_part_of_the_permit(goods: p.Goods) -> None:
    """(b) and (c): what was shipped under a permit stays counted."""
    dp = goods.permit(quantity=10)
    r1 = goods.released(10, "A", dp)
    goods.receive(r1, 10)
    p.permit_entry(r1, 10)
    r2 = back(goods, r1, 10, "DISPATCH_ENTRY_ERROR", code="A", permit=dp)
    p.permit_entry(r2, 10)
    r3 = back(goods, r2, 10, "DISPATCH_ENTRY_ERROR", code="A", permit=dp)
    with refused("ck_quality_release_record_named"):
        p.withdraw(r2)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.released(1, "A", dp)
    p.permit_entry(r3, 10)

    other = p.Goods(grades=goods.grades)
    dp = other.permit(quantity=10)
    first = other.released(5, "A", dp)
    p.permit_entry(first, 5)
    with refused("ck_quality_release_record_named"):
        p.withdraw(first)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        other.released(6, "A", dp)


def test_rev1290_a_record_with_blocked_goods_is_not_withdrawn(goods: p.Goods) -> None:
    rec = goods.released(6)
    receipt = goods.receive(rec, 2)
    h = p.hold(rec)
    with refused("ck_quality_blocked_goods_disposition_quantity"):  # four are not in the store (REV-1332)
        p.blocked(h, 3)
    p.issue(p.blocked(h, 2), 2)
    f9.unreceived_alone(goods, receipt)  # Production takes it back, although the pieces have gone
    with refused("ck_quality_release_record_named"):
        p.withdraw(rec)


# ======================================================================================== REV-1291
def test_rev1291_a_count_stays_within_notice_and_receipt(goods: p.Goods) -> None:
    rec = goods.released(10)
    goods.receive(rec, 3)
    with refused("ck_quality_return_reinspection_noticed"):
        back(goods, rec, 4, noticed=3)
    with refused("ck_quality_return_reinspection_counted"):  # only 3 were received
        back(goods, rec, 4)
    p.hold(rec)
    with refused("ck_quality_return_reinspection_counted"):
        back(goods, rec, 4, "GRADE_ERROR")
    back(goods, rec, 3, "GRADE_ERROR")
    with refused("ck_quality_return_reinspection_counted"):
        back(goods, rec, 1, "GRADE_ERROR")


def test_rev1291_closing_leaves_out_what_came_back(goods: p.Goods) -> None:
    rec = goods.released(10)
    first, second = goods.receive(rec, 3), goods.receive(rec, 2)
    p.hold(rec)
    back(goods, rec, 4, "GRADE_ERROR")
    f9.unreceived_alone(goods, first)  # wrong: these pieces came back; the 4 still count
    assert releases.release_facts(rec.pk).receivable_quantity == 0  # type: ignore[union-attr]

    def close(qty: int) -> None:
        p.evidence(release_record=rec)
        p.close_for_receipt(rec, qty)
        p.replacement(rec, goods.grades["A+"], qty)

    with refused("ck_quality_release_record_closed_for_receipt"):
        close(7)
    rec.refresh_from_db()
    close(6)
    _commit_checks()
    f9.unreceived_alone(goods, second)


def test_rev1291_a_wrong_receipt_comes_back_once(goods: p.Goods) -> None:
    rec = goods.released(10)
    receipt = goods.receive(rec, 5)
    f9.unreceived_alone(goods, receipt)
    back(goods, rec, 4, "RECEIPT_ENTRY_ERROR", receipt=receipt)
    with refused("uq_quality_return_reinspection_receipt"):
        back(goods, rec, 1, "RECEIPT_ENTRY_ERROR", receipt=receipt)


# ======================================================================================== REV-1292
def test_rev1292_blocked_returned_and_shipped_pieces_are_one_sum(goods: p.Goods) -> None:
    dp = goods.permit(quantity=20)
    rec = goods.released(10, "A", dp)
    goods.receive(rec, 10)
    p.permit_entry(rec, 3)
    h = p.hold(rec)
    with refused("ck_quality_blocked_goods_disposition_quantity"):
        p.blocked(h, 8)
    p.issue(p.blocked(h, 4), 4)
    with refused("ck_quality_return_reinspection_counted"):
        back(goods, rec, 4, "GRADE_ERROR", code="A", permit=dp)
    back(goods, rec, 2, "GRADE_ERROR", code="A", permit=dp)
    with refused("ck_quality_blocked_goods_disposition_quantity"):
        p.blocked(h, 2)
    h.refresh_from_db()
    p.lift(h)
    rec.refresh_from_db()
    with refused("ck_quality_deviation_permit_use_quantity"):
        p.permit_entry(rec, 2)
    p.permit_entry(rec, 1)


def test_a_counted_return_keeps_its_room_until_it_is_decided(goods: p.Goods) -> None:
    """Otherwise the parts could never sum to the count and the return would stay open for ever."""
    rec = goods.released(5)
    goods.receive(rec, 5)
    h = p.hold(rec)
    insp = goods.inspected(p.request(p.notice([rec], 4), 4, "GRADE_ERROR"), 4)
    with refused("ck_quality_blocked_goods_disposition_quantity"):
        p.blocked(h, 2)
    with refused("ck_quality_return_reinspection_counted"):
        p.request(p.notice([rec], 2), 2, "GRADE_ERROR")
    p.blocked(h, 1)
    goods.decide_return(insp, [("RELEASED", 4, rec, "A+", None)])


# ======================================================================================== REV-1293
def _order_requires(g: p.Goods, text: str) -> None:
    """The order asks for another grade now (Commercial has no such step yet, so the row is written)."""
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(
            "UPDATE commercial_customer_order SET required_quality_requirement = %s WHERE id = %s",
            [text, CustomerOrder.objects.get(pk=g.line.order_id).pk],
        )
        cur.execute("SET session_replication_role = origin")
    g.line.refresh_from_db()


def test_rev1293_a_shipment_is_compared_with_the_grade_required_now() -> None:
    g = p.Goods(required="A")
    rec = g.released(5, "B", g.permit("B", 10))
    p.permit_entry(rec, 1)
    _order_requires(g, "A+")
    with refused("ck_quality_deviation_permit_use_in_force"):
        p.permit_entry(rec, 1)
    _order_requires(g, "A")
    p.permit_entry(rec, 1)


# ======================================================================================== REV-1294
def test_rev1294_a_sample_decides_at_most_the_quantity_it_was_drawn_for() -> None:
    g = p.Goods(quantity=60, sample=(60, 5))
    assert g.spec is not None
    plan, sub = g.spec.sample_plan_revision, g.submission(50)
    first = g.inspected(sub, 5, sample_plan_revision=plan)
    parts: list[p.Part] = [
        ("RELEASED", "UNDECIDED", 48, "A+", None),
        ("HOLD", "UNDECIDED", 2, None, None),
    ]
    d = g.decide(first, parts)
    later = g.inspected(sub, 2, sample_plan_revision=plan)
    assert (first.open_quantity, later.open_quantity) == (50, 2)
    with refused("ck_quality_inspection_step_columns"):
        _set(later, open_quantity=50)
    p.reverse(d)
    with refused("ck_quality_disposition_line_inspected"):
        g.decide(later, [("RELEASED", "UNDECIDED", 50, "A+", None)])
    g.decide(later, [("RELEASED", "UNDECIDED", 2, "A+", None)])


# ======================================================================================== REV-1295
def test_rev1295_a_permit_names_standard_and_package(goods: p.Goods) -> None:
    """The inspection pinned the revision that was in force when it started; the permit names the next one."""
    assert goods.spec is not None
    insp = goods.inspected(goods.submission(5), 5)
    f.end_revision(goods.spec, "RETIRED")
    after = f.spec_revision(goods.spec.spec, 2)
    for i, code in enumerate(("A+", "A")):
        f.criterion(after, goods.grades[code], i + 1)
    by_standard = goods.permit(spec_revision=f.approve_revision(f.submit(after)))
    second = TechnicalPackage.objects.create(
        package_no="SYN-PK-SECOND",
        style_revision=goods.serial.style_revision,
        revision_no=2,
        created_by=user(),
    )
    by_package = goods.permit(spec_revision=None, technical_package=second)
    for permit in (by_standard, by_package):
        with refused("ck_quality_release_record_permit_matches"):
            goods.decide(insp, [("RELEASED", "UNDECIDED", 5, "A", permit)])


def test_rev1295_no_more_comes_back_than_was_shipped(goods: p.Goods) -> None:
    dp = goods.permit(quantity=20)
    rec = goods.released(10, "A", dp)
    goods.receive(rec, 10)
    p.permit_entry(rec, 4)
    for origin in ("DISPATCH_ENTRY_ERROR", "REFUSED"):
        with refused("ck_quality_return_reinspection_counted"):
            back(goods, rec, 5, origin, code="A", permit=dp)
    back(goods, rec, 4, "DISPATCH_ENTRY_ERROR", code="A", permit=dp)


def test_rev1295_closing_needs_a_receipt_and_no_open_return(goods: p.Goods) -> None:
    rec = goods.released(10)
    p.hold(rec)
    with refused("ck_quality_release_record_closed_for_receipt"):  # nothing received: withdraw and correct
        p.close_for_receipt(rec, 4)
    rec.refresh_from_db()
    goods.receive(rec, 6)  # the tables of Production do not know the hold; the port refuses it (REV-1300)
    n = p.notice([rec], 6)
    with refused("ck_quality_release_record_closed_for_receipt"):
        p.close_for_receipt(rec, 4)
    rec.refresh_from_db()
    p.end_notice(n, "COUNT_ZERO")
    p.close_for_receipt(rec, 4)
    p.evidence(release_record=rec)
    p.replacement(rec, goods.grades["A+"], 4)
    _commit_checks()


def test_rev1295_no_correction_after_the_decision_was_taken_back(goods: p.Goods) -> None:
    """No longer redundant: a record that was withdrawn alone may be corrected later (REV-1299)."""
    rec = goods.released(5)
    assert rec.disposition is not None
    p.reverse(rec.disposition)
    p.evidence(release_record=rec)
    with refused("ck_quality_release_record_correction_same_goods"):
        p.replacement(rec, goods.grades["A+"], 5)


# ======================================================================================== REV-1296
def test_rev1296_who_edited_the_draft_does_not_decide_it(goods: p.Goods) -> None:
    insp, by = goods.inspection(goods.submission(4)), user()
    _set(insp, note="synthetic edit", updated_by=by)
    with refused("ck_quality_inspection_editors_database_only"):
        _set(insp, content_editors=[])
    insp.refresh_from_db()
    assert insp.content_editors == [insp.created_by_id, by.pk]
    p.submit_inspection(insp, 4)
    part: list[p.Part] = [("RELEASED", "UNDECIDED", 4, "A+", None)]
    with refused("ck_quality_inspection_decided_by_outsider"):
        goods.decide(insp, part, by)
    d = goods.decide(insp, part)
    with refused("ck_quality_release_record_by_outsider"):
        p.withdraw(Record.objects.get(disposition=d), by)


def test_rev1296_who_inspected_the_goods_does_not_lift_their_hold(goods: p.Goods) -> None:
    rec = goods.released(4)
    h, inspector = p.hold(rec), rec.inspection.created_by
    with refused("ck_quality_product_hold_released_by_outsider"):
        p.lift(h, inspector)
    h.refresh_from_db()
    p.lift(h)


# ======================================================================================== REV-1297
def test_rev1297_no_final_grade_without_every_value(goods: p.Goods) -> None:
    insp = goods.inspection(goods.submission(5))
    p.measurement(insp, goods.look, visual_result="CONFORMING")
    p.measurement(insp, goods.width, value=Decimal(2))
    p.submit_inspection(insp, 5, answered=False)
    with refused("ck_quality_grade_result_values_complete"):
        goods.decide(insp, [("RELEASED", "UNDECIDED", 5, "A+", None)])
    goods.decide(insp, [("HOLD", "UNDECIDED", 5, None, None)])


def test_rev1297_no_final_grade_while_a_value_is_outside(goods: p.Goods) -> None:
    sub = goods.submission(5)
    insp = goods.inspection(sub)
    with refused("ck_quality_measurement_judgement"):  # NOT_JUDGED only without a limit
        p.measurement(insp, goods.look, visual_result="NON_CONFORMING", judgement="NOT_JUDGED")
    p.measurement(insp, goods.look, visual_result="NON_CONFORMING", judgement="OUTSIDE")
    p.submit_inspection(insp, 5)
    with refused("ck_quality_grade_result_conforming"):
        goods.decide(insp, [("RELEASED", "UNDECIDED", 4, "A+", None)])
    # the way out: the bad piece is decided without a grade, the others are inspected again
    goods.decide(insp, [("SCRAP", "UNDECIDED", 1, None, None), ("HOLD", "UNDECIDED", 4, None, None)])
    again = goods.inspection(sub)
    wrong = p.measurement(again, goods.look, visual_result="NON_CONFORMING", judgement="OUTSIDE")
    p.measurement(again, goods.look, visual_result="CONFORMING", supersedes=wrong)
    goods.decide(p.submit_inspection(again, 4), [("RELEASED", "HELD", 4, "A+", None)])


# ======================================================================================== REV-1299
def test_rev1299_a_record_withdrawn_alone_is_corrected_later(goods: p.Goods) -> None:
    sub = goods.submission(10)
    parts: list[p.Part] = [("RELEASED", "UNDECIDED", n, "A+", None) for n in (6, 4)]
    d = goods.decide(goods.inspected(sub, 10), parts)
    kept, lone = Record.objects.filter(disposition=d).order_by("-quantity")
    goods.receive(kept, 6)
    p.withdraw(lone)
    _commit_checks()
    with refused("ck_quality_release_record_in_use"):  # the decision cannot be taken back any more
        p.reverse(d)
    p.evidence(release_record=lone)
    with refused("ck_quality_release_record_correction_whole"):
        p.replacement(lone, goods.grades["A+"], 3)
    new = p.replacement(lone, goods.grades["A+"], 4)
    _commit_checks()
    with refused("ck_quality_release_record_correction_quantity"):
        p.replacement(lone, goods.grades["A+"], 1)
    goods.receive(new, 4)


def test_a_correction_never_gives_a_higher_grade(goods: p.Goods) -> None:
    dp = goods.permit(quantity=10)
    rec = goods.released(5, "A", dp)
    with refused("ck_quality_release_record_correction_not_higher"):
        corrected(rec, goods.grades["A+"])
    rec.refresh_from_db()
    corrected(rec, goods.grades["A"], deviation_permit=dp)


# ======================================================================================== REV-1300
class _Connected(Doubles):
    """The port of Production answered from the tables of Quality."""

    def qc_release(self, qc_release_id: uuid.UUID) -> ports.QcRelease | None:
        return releases.qc_release(qc_release_id)


def test_rev1300_production_receives_only_what_the_record_still_allows(goods: p.Goods) -> None:
    rec = goods.released(10)
    assert rec.disposition is not None
    goods.tell(rec.disposition)
    keeper = with_role("warehouse_officer")[1]
    doubles = _Connected()

    def receive(rec: q.QualityReleaseRecord, qty: int) -> str | None:
        try:
            with transaction.atomic(), ports.connected(doubles.ports):
                production.apply_fg_receipt(
                    keeper,
                    receipt_id=uuid.uuid4(),
                    work_batch_id=rec.work_batch_id,
                    qc_submission_id=rec.qc_submission_id,
                    qc_release_id=rec.pk,
                    qty=qty,
                    idempotency_key=uuid.uuid4().hex,
                )
        except AleekhanError as exc:
            return str(reason_of(exc))
        return None

    assert receive(rec, 6) is None
    h = p.hold(rec)
    assert receive(rec, 1) == "STATE_NOT_ALLOWED"
    p.evidence(release_record=rec)
    p.close_for_receipt(rec, 3)
    rest = p.replacement(rec, goods.grades["A+"], 3)
    _commit_checks()
    p.lift(h)
    facts = releases.release_facts(rec.pk)
    assert facts is not None
    assert (facts.state, facts.closed_for_receipt_quantity, facts.receivable_quantity) == ("ACTIVE", 3, 1)
    assert receive(rec, 2) == "RECEIPT_EXCEEDS_RELEASED"
    assert receive(rec, 1) is None
    p.withdraw(rest)
    assert receive(rest, 3) == "STATE_NOT_ALLOWED"
    came_back = back(goods, rec, 2)
    assert releases.qc_release(came_back.pk) is None  # Production never receives it
    assert releases.release_facts(came_back.pk, lock=False).receivable_quantity == 0  # type: ignore[union-attr]
    assert releases.release_facts(uuid.uuid4()) is None


class _Withdrawn(_Connected):
    """Quality answers that the release is withdrawn. Its tables refuse that while a receipt stands."""

    def qc_release(self, qc_release_id: uuid.UUID) -> ports.QcRelease | None:
        found = releases.qc_release(qc_release_id)
        return found and replace(found, state="WITHDRAWN", receivable_qty=0)


def _receive(doubles: Doubles, rec: q.QualityReleaseRecord, qty: int, keeper: Any, **ids: Any) -> Any:
    with transaction.atomic(), ports.connected(doubles.ports):
        return production.apply_fg_receipt(
            keeper,
            receipt_id=ids.get("receipt") or uuid.uuid4(),
            work_batch_id=rec.work_batch_id,
            qc_submission_id=rec.qc_submission_id,
            qc_release_id=rec.pk,
            qty=qty,
            idempotency_key=ids.get("key") or uuid.uuid4().hex,
        )


def test_a_booked_receipt_is_repeated_after_the_release_ended(goods: p.Goods) -> None:
    """Asked by PHASE_07. With the same key, and with a new key and the same receipt id."""
    rec = goods.released(10)
    assert rec.disposition is not None
    goods.tell(rec.disposition)
    keeper = with_role("warehouse_officer")[1]
    ids = {"receipt": uuid.uuid4(), "key": uuid.uuid4().hex}
    first = _receive(_Connected(), rec, 6, keeper, **ids)
    with refused("ck_quality_release_record_in_use"):
        p.withdraw(rec)
    p.hold(rec)
    for doubles in (_Connected(), _Withdrawn()):
        assert _receive(doubles, rec, 6, keeper, **ids) == first
        assert _receive(doubles, rec, 6, keeper, receipt=ids["receipt"]) == first
        with pytest.raises(AleekhanError) as exc:
            _receive(doubles, rec, 1, keeper)
        assert str(reason_of(exc.value)) == "STATE_NOT_ALLOWED"
    assert FgReceiptMirror.objects.filter(qc_release_id=rec.pk).count() == 1


LOCKED = ("production_work_order", "production_work_batch", "quality_release_record")


def test_the_receivable_quantity_is_what_is_open_now(goods: p.Goods) -> None:
    """Asked by PHASE_07: an earlier receipt counts once, one that was taken back not at all."""
    rec = goods.released(10)
    assert rec.disposition is not None
    goods.tell(rec.disposition)
    keeper, doubles = with_role("warehouse_officer")[1], _Connected()

    def left() -> int | None:
        found = releases.qc_release(rec.pk)
        assert found is not None
        return found.receivable_qty

    assert left() == 10
    with CaptureQueriesContext(connection) as seen:
        _receive(doubles, rec, 6, keeper)
    sql = [x["sql"] for x in seen.captured_queries]
    locks = [next(i for i, x in enumerate(sql) if f'FROM "{t}"' in x and "FOR " in x) for t in LOCKED]
    told = next(i for i, x in enumerate(sql) if "phase08_receivable" in x)
    assert locks == sorted(locks) and locks[-1] < told  # order, batch, record, and only then the figures
    assert left() == 4
    second = _receive(doubles, rec, 4, keeper)  # exactly the rest
    assert left() == 0
    with pytest.raises(AleekhanError) as exc:
        _receive(doubles, rec, 1, keeper)
    assert str(reason_of(exc.value)) == "RECEIPT_EXCEEDS_RELEASED"
    f9.unreceived_alone(goods, second.receipt_id)
    assert left() == 4


# ======================================================================================== REV-1310
def _reworked(g: p.Goods) -> tuple[q.QualityDisposition, Any, Any]:
    """10 pieces go to rework and come to the gate again."""
    first = g.submission(10)
    d = g.decide(g.inspected(first, 10), [("REWORK", "UNDECIDED", 10, None, None)])
    again = g.rework(10)
    assert again.parent_submission_id == first.pk
    return d, first, again


def _not_reversed(d: q.QualityDisposition, reason: str) -> None:
    """Alone the database refuses; together with Production its engine does."""
    with refused("ck_quality_disposition_reversal_booked"):
        p.reverse(d, booked=False)
    with pytest.raises(AleekhanError) as exc, transaction.atomic():
        p.reverse(d)
    assert str(reason_of(exc.value)) == reason
    assert not q.QualityDispositionReversal.objects.filter(disposition=d).exists()


def test_rev1310_a_decision_stands_once_its_rework_came_back(goods: p.Goods) -> None:
    """(a) of the review."""
    d, first, again = _reworked(goods)
    goods.decide(goods.inspected(again, 10), [("RELEASED", "UNDECIDED", 10, "A+", None)])
    _not_reversed(d, "DISPOSITION_REWORK_STARTED")
    with refused("ck_quality_inspection_quantity"):  # nothing is open under the first submission
        goods.inspected(first, 10)


def test_rev1310_the_same_pieces_are_not_shipped_twice_under_a_permit(goods: p.Goods) -> None:
    """(b) of the review."""
    dp = goods.permit("A", 20)
    d, _first, again = _reworked(goods)
    second = goods.decide(goods.inspected(again, 10), [("RELEASED", "UNDECIDED", 10, "A", dp)])
    p.permit_entry(Record.objects.get(disposition=second), 10)
    _not_reversed(d, "DISPOSITION_REWORK_STARTED")


def test_rev1310_a_middle_gate_stands_once_the_pieces_went_on() -> None:
    """(c) of the review."""
    g = p.Goods(mid_gate=True)
    d = g.decide(g.inspected(g.submission(10, "mid"), 10), [("RELEASED", "UNDECIDED", 10, None, None)])
    final = g.submission(10)
    g.decide(g.inspected(final, 10), [("RELEASED", "UNDECIDED", 10, "A+", None)])
    _not_reversed(d, "REVERSAL_BREAKS_NEXT_OPERATION")


def test_rev1310_both_reversals_in_one_transaction_with_one_id(goods: p.Goods) -> None:
    sub = goods.submission(10)
    parts: list[p.Part] = [
        ("RELEASED", "UNDECIDED", 6, "A+", None),
        ("REWORK", "UNDECIDED", 3, None, None),
        ("SCRAP", "UNDECIDED", 1, None, None),
    ]
    d = goods.decide(goods.inspected(sub, 10), parts)
    with refused("ck_quality_disposition_reversal_booked"):  # another id
        p.book(goods.order, lambda b: b.reverse_disposition(d.pk, uuid.uuid4(), f.NOTE))
        p.reverse(d, booked=False)
    r = p.reverse(d)
    assert QcDispositionReversal.objects.get(disposition_id=d.pk).reversal_id == r.pk
    assert _rows("SELECT * FROM public.phase08_open_quantity(%s)", [sub.pk]) == [(10, 0)]
    goods.decide(goods.inspected(sub, 10), parts)


def test_rev1310_a_decision_is_booked_in_its_own_transaction(goods: p.Goods) -> None:
    """Found by the search for the same class: a decision that was taken back could still be booked later."""
    insp = goods.inspected(goods.submission(5), 5)
    parts: list[p.Part] = [("RELEASED", "UNDECIDED", 5, "A+", None)]
    with refused("ck_quality_disposition_booked"):
        goods.decide(insp, parts, booked=False)

    for outcome, qty in ((Outcome.RELEASED, 4), (Outcome.HOLD, 5)):
        with refused("ck_quality_disposition_booked"):
            goods.decide(insp, parts, booked_as=Line(outcome, Source.UNDECIDED, qty, None))
    goods.decide(insp, parts)


def test_rev1322_the_booking_has_the_same_source_and_the_same_submission(goods: p.Goods) -> None:
    sub, other = goods.submission(10), goods.submission(4)
    goods.decide(goods.inspected(sub, 10), [("HOLD", "UNDECIDED", 5, None, None)])
    insp = goods.inspected(sub, 10)
    parts: list[p.Part] = [("SCRAP", "HELD", 3, None, None)]
    with refused("ck_quality_disposition_booked"):
        goods.decide(insp, parts, booked_as=Line(Outcome.SCRAP, Source.UNDECIDED, 3, None))

    def elsewhere(d: q.QualityDisposition, **_kw: Any) -> None:
        at = store.Store(goods.order.pk).submissions.index(other.pk)
        line = Line(Outcome.REWORK, Source.UNDECIDED, 3, None)
        goods.book(lambda b: b.apply_disposition(at, d.pk, [line]))

    with pytest.MonkeyPatch.context() as patch, refused("ck_quality_disposition_booked"):
        patch.setattr(goods, "tell", elsewhere)
        goods.decide(insp, [("REWORK", "UNDECIDED", 3, None, None)])
    goods.decide(insp, parts)


def _alone(goods: p.Goods, d: q.QualityDisposition, reversal: uuid.UUID) -> None:
    p.book(goods.order, lambda b: b.reverse_disposition(d.pk, reversal, f.NOTE))


def test_rev1320_a_decision_that_production_took_back_is_not_accepted(goods: p.Goods) -> None:
    """C1 of the review: booked and taken back by Production before our decision is complete."""

    def taken_back(d: q.QualityDisposition, **_kw: Any) -> None:
        """Two postings, and no rule that waits for the commit runs between them."""
        line = Line(Outcome.RELEASED, Source.UNDECIDED, 5, None)
        for step in ("apply", "reverse"):
            s = store.Store(goods.order.pk)
            if step == "apply":
                s.book.apply_disposition(s.submissions.index(d.qc_submission_id), d.pk, [line])
            else:
                s.book.reverse_disposition(d.pk, uuid.uuid4(), f.NOTE)
            s.save(f7.posting(goods.order), store.Info())

    insp = goods.inspected(goods.submission(5), 5)
    parts: list[p.Part] = [("RELEASED", "UNDECIDED", 5, "A+", None)]
    with pytest.MonkeyPatch.context() as patch, refused("ck_quality_disposition_booked"):
        patch.setattr(goods, "tell", taken_back)
        goods.decide(insp, parts)
    goods.decide(insp, parts)


def test_rev1320_a_reversal_by_production_alone_is_repaired_with_its_id(goods: p.Goods) -> None:
    """No table of ours sees it: the record stays ACTIVE. Never done by our engine; notes, section 24."""
    d = goods.decide(goods.inspected(goods.submission(5), 5), [("RELEASED", "UNDECIDED", 5, "A+", None)])
    own = uuid.uuid4()
    _alone(goods, d, own)
    assert Record.objects.get(disposition=d).state == "ACTIVE"
    with refused("ck_quality_disposition_reversal_booked"):
        p.reverse(d, booked=False)
    p.reverse(d, booked=False, pk=own)
    assert Record.objects.get(disposition=d).state == "WITHDRAWN"


# ======================================================================================== REV-1313
@pytest.mark.parametrize("origin", ["GRADE_ERROR", "REFUSED"])
def test_rev1313_a_counted_return_is_decided_after_its_receipt_was_taken_back(
    goods: p.Goods, origin: str
) -> None:
    rec = goods.released(10)
    receipt = goods.receive(rec, 10)
    h = p.hold(rec) if origin == "GRADE_ERROR" else None
    insp = goods.inspected(p.request(p.notice([rec], 6), 6, origin), 6)
    f9.unreceived_alone(goods, receipt)
    with refused("ck_quality_return_disposition_part_of_record"):
        goods.decide_return(insp, [("SCRAP", 11, rec, None, None)])
    goods.decide_return(insp, [("RELEASED", 6, rec, "A+", None)])
    if h is not None:
        h.refresh_from_db()
        p.lift(h)
    facts = releases.release_facts(rec.pk)
    assert facts is not None and facts.receivable_quantity == 4  # 6 came back, 4 were never received
    with refused("ck_quality_return_reinspection_counted"):  # taken back before this count
        back(goods, rec, 1)


def test_rev1313_a_shipment_is_booked_when_the_order_needs_no_permit_any_more() -> None:
    g = p.Goods()
    rec = g.released(5, "A", g.permit("A", 10))
    g.receive(rec, 5)
    _order_requires(g, "A")
    p.permit_entry(rec, 4)
    with refused("ck_quality_deviation_permit_use_quantity"):
        p.permit_entry(rec, 2)
    back(g, rec, 4)  # the customer sends them back
    _order_requires(g, "SYN-NO-GRADE")  # nothing can be compared
    with refused("ck_quality_deviation_permit_use_in_force"):
        p.permit_entry(rec, 1)


# ======================================================================================== conservation
class Skip(Exception):
    """Nothing to do for this step now."""


class World:
    """Random steps, most of them with quantities nobody checked. The world counts the pieces itself: where
    they lie, what was shipped, what is out of the good stock. A step that the database refuses changes
    nothing. Shipping without a permit is not in our tables: there the world plays the store of PHASE_09."""

    SUBMITTED = 24
    mid = False  # a gate in the middle as well; only the run through the engine uses it
    REFUSAL: tuple[type[Exception], ...] = (IntegrityError, AleekhanError, Skip)

    def __init__(self, seed: int) -> None:
        self.rnd = random.Random(seed)  # noqa: S311 - a repeatable test, no secret
        self.g = p.Goods(quantity=self.SUBMITTED, mid_gate=self.mid)
        self.permits = [self.g.permit("A", n) for n in (9, 14)]
        self.records: list[uuid.UUID] = []
        self.store: Counter[uuid.UUID] = Counter()
        self.shipped: Counter[uuid.UUID] = Counter()
        self.left: Counter[uuid.UUID] = Counter()  # its good stock: shipped, blocked, regraded
        self.wrong: Counter[uuid.UUID] = Counter()  # never received: returned after a wrong receipt
        self.out = 0
        self.receipts: list[tuple[uuid.UUID, uuid.UUID, int]] = []
        self.taken_back: list[tuple[uuid.UUID, uuid.UUID, int]] = []
        self.done: Counter[str] = Counter()
        self.subs = [self.g.submission(n, "mid" if self.mid else "gate") for n in (14, 10)]

    # ---- helpers
    def record(self, *states: str, likely: Counter[uuid.UUID] | None = None) -> q.QualityReleaseRecord:
        """One of the last records in one of ``states``, mostly one with pieces in ``likely``."""
        found = {r.pk: r for r in Record.objects.filter(pk__in=self.records, state__in=states or ["ACTIVE"])}
        pks = [pk for pk in self.records if pk in found]
        if likely is not None and self.rnd.random() < 0.8:
            pks = [pk for pk in pks if likely[pk] > 0]
        if not pks:
            raise Skip
        return found[self.rnd.choice(pks[-6:])]

    def some(self, top: int) -> int:
        """1 to ``top``, now and then one more."""
        return self.rnd.randint(1, max(1, top + (self.rnd.random() < 0.3)))

    def graded(self) -> tuple[str, Any]:
        return ("A", self.rnd.choice(self.permits)) if self.rnd.random() < 0.6 else ("A+", None)

    def new(self, rows: Sequence[q.QualityReleaseRecord]) -> None:
        self.records += [r.pk for r in sorted(rows, key=_same_order)]

    # ---- steps
    def decide(self) -> None:
        sub = self.rnd.choice(self.subs)
        undecided, held = self.open_of(sub)
        parts: list[p.Part] = []
        for source, top in (("UNDECIDED", undecided), ("HELD", held)):
            while top > 0 and self.rnd.random() < 0.8:
                n, kind = self.some(top), self.rnd.choice(("RELEASED", "RELEASED", "HOLD", "SCRAP", "REWORK"))
                grade, permit = self.graded() if kind == "RELEASED" else (None, None)
                parts.append((kind, source, n, grade, permit))
                top -= n
        d = self.g.decide(self.g.inspected(sub, undecided + held), parts)
        self.out += sum(x[2] for x in parts if x[0] in ("SCRAP", "REWORK"))
        self.new(list(Record.objects.filter(disposition=d).select_related("grade")))

    def open_of(self, sub: QcSubmission) -> tuple[int, int]:
        """Undecided and held, counted from the lines and not by the function under test."""
        gone = q.QualityDispositionReversal.objects.values("disposition_id")
        lines = q.QualityDispositionLine.objects.filter(disposition__qc_submission=sub)
        kept = list(lines.exclude(disposition_id__in=gone))
        held = sum(x.quantity for x in kept if x.kind == "HOLD")
        held -= sum(x.quantity for x in kept if x.source == "HELD")
        undecided = sub.submitted_qty - sum(x.quantity for x in kept if x.source == "UNDECIDED")
        assert undecided >= 0 and held >= 0
        return undecided, held

    def rework(self) -> None:
        """Some pieces of a rework order come to the gate again and wait there for a new decision."""
        orders = list(ReworkOrder.objects.filter(batch_operation__work_batch=self.g.batch))
        todo = [(r.qty - r.returned_qty, r.pk) for r in orders if r.state in ("OPEN", "IN_PROGRESS")]
        if not todo:
            raise Skip
        rest, pk = max(todo, key=lambda x: x[0])
        n = self.rnd.randint(1, rest)
        self.subs.append(self.g.rework(n, store.Store(self.g.order.pk).reworks.index(pk)))
        self.out -= n

    def reverse(self) -> None:
        """Any decision, also one without a release. Often without Production: always refused."""
        found = q.QualityDisposition.objects.filter(qc_submission__in=self.subs)
        rows = sorted(found, key=lambda d: (self.subs.index(d.qc_submission), d.sequence_no))
        if not rows:
            raise Skip
        d, booked = self.rnd.choice(rows), self.rnd.random() < 0.6
        p.reverse(d, booked=booked)
        self.done["reverse alone"] += not booked
        lines = q.QualityDispositionLine.objects.filter(disposition=d, kind__in=("SCRAP", "REWORK"))
        self.out -= sum(x.quantity for x in lines)

    def withdraw(self) -> None:
        p.withdraw(self.record("ACTIVE", "ON_HOLD"))

    def correct(self) -> None:
        rec = self.record("ACTIVE", "ON_HOLD", "WITHDRAWN")
        if rec.state != "WITHDRAWN":
            p.withdraw(rec)
        self.replace(rec, rec.quantity)

    def split(self) -> None:
        rec = self.record("ON_HOLD", likely=self.store)
        left = rec.quantity - rec.closed_for_receipt_quantity - max(self.store[rec.pk], 0)
        more = self.some(left)
        p.close_for_receipt(rec, rec.closed_for_receipt_quantity + more)
        self.replace(rec, more)

    def replace(self, rec: q.QualityReleaseRecord, whole: int) -> None:
        p.evidence(release_record=rec)
        cut = self.rnd.randint(1, whole)
        rows = []
        for n in filter(None, (cut, whole - cut)):
            grade, permit = self.graded()
            rows.append(p.replacement(rec, self.g.grades[grade], n, deviation_permit=permit))
        self.new(rows)

    def receive(self) -> None:
        """As the port of Production: only what the record still allows."""
        rec = self.record()
        room = releases.release_facts(rec.pk).receivable_quantity  # type: ignore[union-attr]
        if not room:
            raise Skip
        n = self.rnd.randint(1, room)
        self.receipts.append((self.g.receive(rec, n), rec.pk, n))
        self.store[rec.pk] += n

    def unreceive(self) -> None:
        """Under a permit also when the pieces left the store already. Otherwise only PHASE_09
        can see that, and takes a receipt back only while its goods are in the store."""
        if not self.receipts:
            raise Skip
        row = self.rnd.choice(self.receipts)
        permit = Record.objects.get(pk=row[1]).deviation_permit_id
        if permit is None and self.store[row[1]] < row[2]:
            raise Skip
        f9.unreceived_alone(self.g, row[0])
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
            p.permit_entry(rec, n)
        self.store[rec.pk] -= n
        self.shipped[rec.pk] += n
        self.left[rec.pk] += n

    def hold(self) -> None:
        p.hold(self.record(likely=self.store))

    def lift(self) -> None:
        rec = self.record("ON_HOLD")
        p.lift(q.QualityProductHold.objects.get(release_record=rec, status="ACTIVE"))

    def block(self) -> None:
        rec = self.record("ON_HOLD", likely=self.store)
        n = self.in_store(rec)
        kind = self.rnd.choice(("SCRAP", "REWORK"))
        b = p.blocked(q.QualityProductHold.objects.get(release_record=rec, status="ACTIVE"), n, kind)
        if self.rnd.random() < 0.4:
            p.issue(b, n)
        self.store[rec.pk] -= n
        self.left[rec.pk] += n
        self.out += n

    def issue(self) -> None:
        b = q.QualityBlockedGoodsDisposition.objects.filter(state="OPEN").order_by("quantity", "kind").first()
        if b is None:
            raise Skip
        p.issue(b, b.quantity)

    def in_store(self, rec: q.QualityReleaseRecord) -> int:
        """Under a permit any number: our tables must refuse. Otherwise what the store has."""
        if rec.deviation_permit_id is not None:
            return self.some(rec.quantity)
        if self.store[rec.pk] < 1:
            raise Skip
        return self.rnd.randint(1, self.store[rec.pk])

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
        parts = [
            ("RELEASED", good, rec, grade, permit),
            ("REWORK", rework, rec, None, None),
            ("SCRAP", n - good - rework, rec, None, None),
        ]
        insp = self.g.inspected(p.request(p.notice([rec], n, receipt_id=receipt), n, origin), n)
        d = self.g.decide_return(insp, [x for x in parts if x[1]])
        if origin == "GRADE_ERROR":
            self.store[rec.pk] -= n
            self.left[rec.pk] += n
        elif origin == "RECEIPT_ENTRY_ERROR":
            self.wrong[rec.pk] += n
        else:
            self.shipped[rec.pk] -= n
        self.out += n - good
        rows = list(Record.objects.filter(return_part__return_disposition=d).select_related("grade"))
        self.new(rows)
        for r in rows:
            if r.disposition_id is None:  # in the store of PHASE_09 already
                self.store[r.pk] += r.quantity
        self.done[origin] += 1

    # ---- the invariant
    def check(self) -> None:
        """Counted from the rows and from what the world did itself, never by a function of 0805."""
        opened = sum(sum(self.open_of(s)) for s in self.subs)
        usable = 0
        for r in Record.objects.filter(pk__in=self.records):
            if r.state == "WITHDRAWN":
                assert max(self.store[r.pk], 0) == self.shipped[r.pk] == self.left[r.pk] == 0
                continue
            # everything that did not leave: in the store, or to be received one day (a hold may be lifted)
            rest = r.quantity - r.closed_for_receipt_quantity - self.wrong[r.pk] - self.left[r.pk]
            assert rest >= 0, (r.quantity, r.closed_for_receipt_quantity, self.wrong[r.pk], self.left[r.pk])
            usable += max(rest, self.store[r.pk])
        shipped = sum(self.shipped.values())
        assert opened + usable + shipped + self.out <= self.SUBMITTED, (opened, usable, shipped, self.out)
        for permit in self.permits:
            rows = q.QualityDeviationPermitUse.objects.filter(permit=permit)
            used = sum(x.quantity for x in rows if x.entry_kind == "USE")
            wrong = rows.filter(return_reinspection__origin="DISPATCH_ENTRY_ERROR")
            assert used - sum(x.quantity for x in wrong) <= permit.quantity

    def step(self, name: str) -> None:
        kept = (list(self.records), Counter(self.store), Counter(self.shipped), self.out)
        lists = list(self.receipts), list(self.taken_back), list(self.subs), set(self.g.packed)
        counts = Counter(self.left), Counter(self.wrong), Counter(self.done)
        act: Callable[[], None] = getattr(self, name)
        try:
            with transaction.atomic():
                act()
                p.settle()
        except self.REFUSAL as exc:
            self.records, self.store, self.shipped, self.out = kept
            self.receipts, self.taken_back, self.subs, self.g.packed = lists
            self.left, self.wrong, self.done = counts
            assert not str(getattr(exc, "errors", "")).count("code='CK_"), (
                exc
            )  # a reason, not a name of a rule
            self.done["skipped" if isinstance(exc, Skip) else "refused"] += 1
            return
        self.done[name] += 1
        self.check()


def _same_order(r: q.QualityReleaseRecord) -> tuple[int, str, int]:
    """New ids are random; the order of the records must not be."""
    return r.quantity, r.grade.code, r.deviation_permit.quantity if r.deviation_permit else 0


STEPS = {
    "decide": 4, "rework": 3, "reverse": 3, "withdraw": 1, "correct": 2, "split": 3, "receive": 6,
    "unreceive": 2,    "ship": 5, "hold": 5, "lift": 2, "block": 2, "issue": 1, "come_back": 6,
}  # fmt: skip


def test_no_sequence_makes_pieces_out_of_nothing() -> None:
    """usable + shipped + scrapped (or sent to rework) + not decided never exceeds what was submitted, and no
    permit covers more than its quantity."""
    done: Counter[str] = Counter()
    for seed in range(SEEDS):
        with transaction.atomic():
            world = World(seed)
            names = world.rnd.choices(list(STEPS), weights=list(STEPS.values()), k=160)
            for name in ["decide", "decide", *names]:
                if sum(world.done.values()) - world.done["skipped"] >= 60:
                    break
                try:
                    world.step(name)
                except AssertionError as exc:
                    raise AssertionError(f"seed {seed}, step {name}: {exc}") from exc
            done += world.done
            transaction.set_rollback(True)
    origins = {"REFUSED", "DISPATCH_ENTRY_ERROR", "GRADE_ERROR", "RECEIPT_ENTRY_ERROR"}
    assert not done["reverse alone"], done
    assert {*STEPS, *origins, "refused"} <= set(done), done  # every step was accepted at least once


SEEDS = int(os.environ.get("PHASE08_CONSERVATION_SEEDS", "14"))
