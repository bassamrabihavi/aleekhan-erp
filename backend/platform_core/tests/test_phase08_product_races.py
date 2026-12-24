"""PHASE_08 / 08.2b (WORK-AHEAD) concurrency of release, permit and return on PostgreSQL: two transactions on
separate connections. The second one waits for a row lock and re-checks against the committed result (READ
COMMITTED). Locks: work order, work batch, QC release record, deviation permit. Synthetic data, raw rows."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.devtools import phase08_factories as f
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.errors import AleekhanError
from platform_core.production.models import WorkBatch, WorkOrder
from platform_core.production.refusals import reason_of
from platform_core.quality import product_models as q
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from platform_core.tests.test_phase08_db_races import _refused
from platform_core.tests.test_phase08_db_races import phase08_race as phase08_race  # pytest fixture
from platform_core.tests.test_phase08_product_rework import _Connected, _receive

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]


def test_two_releases_of_one_permit_never_exceed_it() -> None:
    """A permit belongs to one serial, so its releases already wait on the work order; the permit row is
    locked last."""
    g = p.Goods()
    dp, by, other = g.permit(quantity=10), user(), user()
    subs = [g.submission(6), g.submission(6)]
    one, two = (g.inspected(s, 6) for s in subs)
    result = _second_session_waits_for_first(
        lambda: g.decide(two, [("RELEASED", "UNDECIDED", 6, "A", dp)], other),
        lambda: g.decide(one, [("RELEASED", "UNDECIDED", 6, "A", dp)], by),
    )
    _refused(result, "DEVIATION_QUANTITY_EXCEEDED")
    held = q.QualityReleaseRecord.objects.filter(deviation_permit=dp).exclude(state="WITHDRAWN")
    assert held.aggregate(n=Sum("quantity"))["n"] == 6


def test_a_hold_stops_a_shipment_that_waits_and_the_other_way_round() -> None:
    g = p.Goods()
    dp, by = g.permit(quantity=10), user()
    rec = g.released(5, "A", dp)
    result = _second_session_waits_for_first(
        lambda: p.permit_entry(rec, 5, booked_by=by), lambda: p.hold(rec)
    )
    _refused(result, "ck_quality_deviation_permit_use_in_force")
    p.lift(q.QualityProductHold.objects.get(release_record=rec))
    result = _second_session_waits_for_first(lambda: p.hold(rec, by), lambda: p.permit_entry(rec, 5))
    assert isinstance(result, q.QualityProductHold), result  # the goods left before the hold


def test_rev1290_a_withdrawal_and_a_shipment_wait_for_each_other() -> None:
    g = p.Goods()
    dp, by = g.permit(quantity=10), user()
    first, second = g.released(5, "A", dp), g.released(5, "A", dp)
    result = _second_session_waits_for_first(lambda: p.withdraw(first, by), lambda: p.permit_entry(first, 5))
    _refused(result, "ck_quality_release_record_named")
    result = _second_session_waits_for_first(
        lambda: p.permit_entry(second, 5, booked_by=by), lambda: p.withdraw(second)
    )
    _refused(result, "ck_quality_deviation_permit_use_in_force")


def test_rev1291_two_counts_of_one_record_wait_for_each_other() -> None:
    g = p.Goods()
    rec, by = g.released(5), user()
    g.receive(rec, 5)
    one, two = p.notice([rec], 3), p.notice([rec], 3)
    result = _second_session_waits_for_first(
        lambda: p.request(one, 3, created_by=by), lambda: p.request(two, 3)
    )
    _refused(result, "ck_quality_return_reinspection_counted")


def test_rev1298_all_orders_are_locked_before_the_first_batch() -> None:
    """While the second order is not free, no batch is locked yet: nobody who follows the agreed order can
    meet the waiting session half way."""
    one = p.Goods()
    low, high = sorted((one.batch, p.Goods(grades=one.grades).batch), key=lambda b: b.pk)
    waiting = threading.Event()

    def lock() -> None:
        try:
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute("SET LOCAL application_name = 'syn_rev1298'")
                waiting.set()
                cur.execute("SELECT public.phase08_lock_batches(%s::uuid[])", [[low.pk, high.pk]])
        finally:
            connection.close()

    other = threading.Thread(target=lock)
    try:
        with transaction.atomic(), connection.cursor() as cur:
            WorkOrder.objects.select_for_update().get(pk=high.work_order_id)
            other.start()
            assert waiting.wait(10)
            for _ in range(200):
                cur.execute(
                    "SELECT pg_stat_clear_snapshot(), count(*) FROM pg_stat_activity "
                    "WHERE application_name = 'syn_rev1298' AND wait_event_type = 'Lock'"
                )
                if cur.fetchone()[1]:
                    break
                time.sleep(0.02)
            else:
                pytest.fail("the other session did not wait")
            assert WorkBatch.objects.select_for_update(nowait=True).get(pk=low.pk)
    finally:
        other.join(20)
    assert not other.is_alive()


def test_two_shipments_never_exceed_the_record() -> None:
    g = p.Goods()
    rec, by = g.released(5, "A", g.permit(quantity=10)), user()
    result = _second_session_waits_for_first(
        lambda: p.permit_entry(rec, 3, booked_by=by), lambda: p.permit_entry(rec, 3)
    )
    _refused(result, "ck_quality_deviation_permit_use_quantity")


def test_a_revoked_permit_stops_a_release_that_waits() -> None:
    g = p.Goods()
    dp, by, other = g.permit(quantity=10), user(), user()
    insp = g.inspected(g.submission(5), 5)
    result = _second_session_waits_for_first(
        lambda: g.decide(insp, [("RELEASED", "UNDECIDED", 5, "A", dp)], other),
        lambda: f.step(dp, by, "REVOKED", revoked_by=by, revoked_at=Now(), revoke_reason=f.NOTE),
    )
    _refused(result, "ck_quality_release_record_permit_matches")


def test_a_withdrawal_and_a_receipt_wait_for_each_other_on_the_batch() -> None:
    g = p.Goods()
    rec, by = g.released(5), user()
    assert rec.disposition is not None
    g.tell(rec.disposition)
    result = _second_session_waits_for_first(lambda: p.withdraw(rec, by), lambda: g.receive(rec, 5))
    _refused(result, "ck_quality_release_record_in_use")
    assert q.QualityReleaseRecord.objects.get(pk=rec.pk).state == "ACTIVE"


def test_a_notice_and_a_withdrawal_wait_for_each_other_on_the_record() -> None:
    g = p.Goods()
    first, second = g.released(5), g.released(5)
    by, key = user(), uuid.uuid4()
    result = _second_session_waits_for_first(lambda: p.withdraw(first, by), lambda: p.notice([first], 2))
    _refused(result, "ck_quality_release_record_in_use")
    result = _second_session_waits_for_first(
        lambda: p.notice([second], 2, return_id=key, created_by=by), lambda: p.withdraw(second)
    )
    _refused(result, "ck_quality_return_notice_record_fits")


def test_a_hold_is_not_lifted_over_a_decision_on_blocked_goods() -> None:
    g = p.Goods()
    rec = g.released(5)
    g.receive(rec, 5)
    h, by = p.hold(rec), user()
    result = _second_session_waits_for_first(lambda: p.lift(h, by), lambda: p.blocked(h, 2))
    _refused(result, "BLOCKED_GOODS_STILL_OPEN")
    result = _second_session_waits_for_first(
        lambda: p.blocked(h, 3, decided_by=by, created_by=by), lambda: p.blocked(h, 1)
    )
    _refused(result, "ck_quality_blocked_goods_disposition_quantity")


def test_a_second_open_inspection_waits_and_is_refused() -> None:
    g, by = p.Goods(), user()
    sub = g.submission(5)
    result = _second_session_waits_for_first(lambda: g.inspection(sub, by), lambda: g.inspection(sub))
    _refused(result, "uq_quality_inspection_one_open_submission")


def test_a_value_recorded_during_the_submission_waits_and_is_refused() -> None:
    g = p.Goods()
    insp = g.inspection(g.submission(5))
    result = _second_session_waits_for_first(
        lambda: p.measurement(insp, g.look, visual_result="CONFORMING"),
        lambda: p.submit_inspection(q.QualityInspection.objects.get(pk=insp.pk), 5),
    )
    _refused(result, "ck_quality_measurement_draft_only")


def test_a_proposal_during_the_decision_waits_and_is_refused() -> None:
    """Otherwise a person could become a worker of the inspection that he is deciding."""
    g = p.Goods()
    insp, by = g.inspected(g.submission(5), 5), user()
    result = _second_session_waits_for_first(
        lambda: p.grade_result(insp, g.grades["A+"], 5, by),
        lambda: g.decide(
            q.QualityInspection.objects.get(pk=insp.pk), [("RELEASED", "UNDECIDED", 5, "A+", None)], by
        ),
    )
    _refused(result, "ck_quality_grade_result_stage")


def test_a_decision_is_written_whole_in_one_transaction() -> None:
    """Outside its transaction nothing is added to a decision, a return decision or a correction."""
    g = p.Goods()
    rec = g.released(5)
    d = rec.disposition
    assert d is not None
    with pytest.raises(IntegrityError, match="ck_quality_disposition_line_whole"):
        q.QualityDispositionLine.objects.create(
            disposition=d, line_no=2, kind="SCRAP", source="UNDECIDED", quantity=1
        )
    g.receive(rec, 5)
    insp = g.inspected(p.request(p.notice([rec], 2), 2), 2)
    r = g.decide_return(insp, [("REWORK", 2, rec, None, None)])
    with pytest.raises(IntegrityError, match="ck_quality_return_disposition_part_whole"):
        q.QualityReturnDispositionPart.objects.create(
            return_disposition=r, part_no=2, outcome="REWORK", quantity=1, original_release_record=rec
        )
    second = g.released(5)
    p.evidence(release_record=second)
    p.withdraw(second)
    with transaction.atomic():
        p.replacement(second, g.grades["A+"], 5)  # later, but whole (REV-1299)
    with pytest.raises(IntegrityError, match="ck_quality_release_record_correction_quantity"):
        p.replacement(second, g.grades["A+"], 1)


def test_a_reversal_and_a_decision_on_its_held_pieces_wait_for_each_other() -> None:
    g, by = p.Goods(), user()
    sub = g.submission(5)
    d = g.decide(g.inspected(sub, 5), [("HOLD", "UNDECIDED", 5, None, None)])
    insp = g.inspected(sub, 5)

    def scrap() -> Any:
        return g.decide(insp, [("SCRAP", "HELD", 5, None, None)])

    result = _second_session_waits_for_first(lambda: p.reverse(d, by), scrap)
    _refused(result, "ck_quality_disposition_reversal_held_decided")
    with transaction.atomic():
        assert not q.QualityDispositionReversal.objects.exists()


def test_rev1310_a_reversal_and_the_returning_rework_wait_for_each_other() -> None:
    g, by = p.Goods(), user()

    def to_rework() -> q.QualityDisposition:
        insp = g.inspected(g.submission(5), 5)
        return g.decide(insp, [("REWORK", "UNDECIDED", 5, None, None)], by)

    d = to_rework()
    result = _second_session_waits_for_first(lambda: p.reverse(d), lambda: g.rework(5))
    assert isinstance(result, AleekhanError), result
    assert str(reason_of(result)) == "DISPOSITION_REWORK_STARTED"
    d = to_rework()
    result = _second_session_waits_for_first(lambda: g.rework(5, 1), lambda: p.reverse(d))
    assert isinstance(result, AleekhanError), result
    assert str(reason_of(result)) == "REWORK_EXCEEDS_OPEN"
    assert q.QualityDispositionReversal.objects.count() == 1


def test_rev1310_a_reversal_without_production_is_refused_behind_the_returning_rework() -> None:
    g = p.Goods()
    d = g.decide(g.inspected(g.submission(5), 5), [("REWORK", "UNDECIDED", 5, None, None)])
    result = _second_session_waits_for_first(lambda: p.reverse(d, booked=False), lambda: g.rework(5))
    _refused(result, "ck_quality_disposition_reversal_booked")


def test_a_count_and_a_decision_on_blocked_goods_wait_for_each_other_on_the_record() -> None:
    """Two counts wait on the batch already (REV-1313); a decision on blocked goods locks only the record."""
    g, by = p.Goods(), user()
    rec = g.released(5)
    g.receive(rec, 5)
    h, n = p.hold(rec), p.notice([rec], 3)
    result = _second_session_waits_for_first(
        lambda: p.request(n, 3, "GRADE_ERROR", created_by=by), lambda: p.blocked(h, 3)
    )
    _refused(result, "ck_quality_return_reinspection_counted")


def test_rev1313_a_count_waits_for_the_receipt_that_is_taken_back() -> None:
    g, by = p.Goods(), user()
    rec = g.released(5)
    receipt = f9.receive(g, rec, 5)
    n = p.notice([rec], 3)
    result = _second_session_waits_for_first(
        lambda: p.request(n, 3, created_by=by), lambda: f9.send_receipt_back(g, receipt)
    )
    _refused(result, "ck_quality_return_reinspection_counted")


def test_a_receipt_waits_for_a_withdrawal_and_reads_the_new_state() -> None:
    """Asked by PHASE_07: the port answers under the lock of the record, behind work order and batch."""
    g = p.Goods()
    rec = g.released(5)
    assert rec.disposition is not None
    g.tell(rec.disposition)
    keeper = with_role("warehouse_officer")[1]
    result = _second_session_waits_for_first(
        lambda: _receive(_Connected(), rec, 5, keeper), lambda: p.withdraw(rec)
    )
    assert isinstance(result, AleekhanError), result
    assert str(reason_of(result)) == "STATE_NOT_ALLOWED"
